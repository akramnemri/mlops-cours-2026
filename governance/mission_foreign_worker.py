# Fichier : governance/mission_foreign_worker.py
"""Mission autonome du Lab 8 — `foreign_worker` peut changer une décision de crédit.

Mesure (contrefactuelle) : chaque demande est notée deux fois, avec `yes` puis `no`, toutes
les autres variables étant égales. On compte les décisions qui basculent et l'écart de score.

Modèles comparés :
  champion      v12, tel qu'il est (entraîné sur le lot déformé du Lab 6) ;
  neutralise    v12, mais toutes les demandes sont notées avec la même valeur (`yes`) ;
  temoin        même pipeline ré-entraîné sur les données d'origine, avec la colonne ;
  sans_colonne  identique au témoin, sans la colonne : seul ce couple isole son effet.

Le jeu de test n'a que 6 travailleurs non étrangers. Une validation croisée répétée sur les
1 000 demandes donne une prédiction hors entraînement pour chacun des 37.

Usage (racine du repo) :
    uv run python -m governance.mission_foreign_worker | tee reports/mission_m8_foreign_worker.txt
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from governance.fairness_analysis import load_champion
from governance.fairness_mitigation import proxy_test, without
from src.dataset_config import load_config
from src.train import TEST_CSV, TRAIN_CSV

COLUMN, REFERENCE, OTHER = "foreign_worker", "yes", "no"
REPORT_JSON = Path("reports/mission_m8_foreign_worker.json")
N_BOOT, N_REPEATS, N_SPLITS = 2000, 10, 5


def quantiles(values) -> list[float]:
    return [float(q) for q in np.quantile(values, [0.025, 0.975])]


def main() -> None:
    cfg = load_config()
    cfg_wo = without(cfg, COLUMN)
    champion, threshold, version = load_champion()
    X_train, y_train = cfg.read_xy(TRAIN_CSV)
    X_test, y_test = cfg.read_xy(TEST_CSV)

    def fit(config, X, y):
        model = clone(champion).set_params(preprocess=config.build_preprocessor())
        return model.fit(X[config.features], y)

    def scorer(model, features):
        return lambda X: model.predict_proba(X[features])[:, 1]

    def unit_cost(y, d):
        return np.where(
            (y == 1) & (d == 0),
            cfg.cost_false_negative,
            np.where((y == 0) & (d == 1), cfg.cost_false_positive, 0),
        )

    def counterfactual(score, X) -> dict:
        p_ref = score(X.assign(**{COLUMN: REFERENCE}))
        p_other = score(X.assign(**{COLUMN: OTHER}))
        refused_ref, refused_other = p_ref >= threshold, p_other >= threshold
        return {
            "n": len(X),
            "bascules": int((refused_ref != refused_other).sum()),
            "refus_si_yes_accord_si_no": int((refused_ref & ~refused_other).sum()),
            "accord_si_yes_refus_si_no": int((~refused_ref & refused_other).sum()),
            "ecart_score_moyen": float((p_ref - p_other).mean()),
            "ecart_score_max": float(np.abs(p_ref - p_other).max()),
        }

    score_champion = scorer(champion, cfg.features)
    models = {
        "champion": score_champion,
        "neutralise": lambda X: score_champion(X.assign(**{COLUMN: REFERENCE})),
        "temoin": scorer(fit(cfg, X_train, y_train), cfg.features),
        "sans_colonne": scorer(fit(cfg_wo, X_train, y_train), cfg_wo.features),
    }
    y = y_test.to_numpy()
    rng = np.random.default_rng(cfg.random_state)
    draws = rng.integers(0, len(y), size=(N_BOOT, len(y)))
    proba = {name: score(X_test) for name, score in models.items()}
    cost = {name: unit_cost(y, p >= threshold) for name, p in proba.items()}
    test = {
        name: counterfactual(score, X_test)
        | {"roc_auc": float(roc_auc_score(y, proba[name])), "cout": float(cost[name].sum())}
        for name, score in models.items()
    }
    pairs = {"neutralise": "champion", "sans_colonne": "temoin"}
    for name, ref in pairs.items():
        test[name]["compare_a"] = ref
        test[name]["ecart_cout_ic95"] = quantiles((cost[name] - cost[ref])[draws].sum(axis=1))
        test[name]["decisions_changees"] = int(
            ((proba[name] >= threshold) != (proba[ref] >= threshold)).sum()
        )

    # Validation croisée répétée : mêmes plis pour le témoin et le modèle sans la colonne
    X = pd.concat([X_train, X_test], ignore_index=True)
    y_all = pd.concat([y_train, y_test], ignore_index=True)
    ya = y_all.to_numpy()
    group = X[COLUMN].to_numpy()
    configs = {"temoin": cfg, "sans_colonne": cfg_wo}
    oof = {name: np.zeros((N_REPEATS, len(X))) for name in configs}
    flips = {name: [] for name in configs}
    for r in range(N_REPEATS):
        cv = StratifiedKFold(N_SPLITS, shuffle=True, random_state=cfg.random_state + r)
        n_flips = dict.fromkeys(configs, 0)
        for tr, te in cv.split(X, ya):
            for name, config in configs.items():
                score = scorer(fit(config, X.iloc[tr], y_all.iloc[tr]), config.features)
                oof[name][r, te] = score(X.iloc[te])
                n_flips[name] += counterfactual(score, X.iloc[te])["bascules"]
        for name in configs:
            flips[name].append(n_flips[name])

    boot = rng.integers(0, len(X), size=(N_BOOT, len(X)))
    is_ref = group == REFERENCE
    accept = {name: (p < threshold).mean(axis=0) for name, p in oof.items()}
    mean_cost = {
        name: np.mean([unit_cost(ya, row >= threshold) for row in p], axis=0)
        for name, p in oof.items()
    }
    sens = cfg.sensitive_frame(X)
    age = sens.iloc[:, 0].astype(str).to_numpy()

    def ratio(values, mask, i=slice(None)):
        """Taux d'acceptation du groupe `mask` divisé par celui des autres."""
        v, m = values[i], mask[i]
        return v[m].mean() / v[~m].mean()

    cv_report = {}
    for name in configs:
        a = accept[name]
        cv_report[name] = {
            "bascules_moyenne": float(np.mean(flips[name])),
            "bascules_min_max": [int(min(flips[name])), int(max(flips[name]))],
            "roc_auc": float(np.mean([roc_auc_score(ya, p) for p in oof[name]])),
            "cout_moyen_1000": float(mean_cost[name].sum()),
            "acceptation": {
                g: {"n": int((group == g).sum()), "taux": float(a[group == g].mean())}
                for g in (REFERENCE, OTHER)
            },
            "ratio_acceptation_yes_sur_no": {
                "valeur": float(ratio(a, is_ref)),
                "ic95": quantiles([ratio(a, is_ref, i) for i in boot]),
            },
            "ratio_acceptation_age": float(ratio(a, age == "<25")),
        }
    delta = mean_cost["sans_colonne"] - mean_cost["temoin"]
    diff_accept = accept["sans_colonne"] - accept["temoin"]
    report = {
        "model_version": version,
        "decision_threshold": threshold,
        "test": test,
        "validation_croisee": {
            "n": len(X),
            "repetitions": N_REPEATS,
            "plis": N_SPLITS,
            **cv_report,
            "ecart_cout_1000_ic95": quantiles(delta[boot].sum(axis=1)),
            "ecart_acceptation": {
                g: float(diff_accept[group == g].mean()) for g in (REFERENCE, OTHER)
            },
        },
        "defaut_reel": {g: float(ya[group == g].mean()) for g in (REFERENCE, OTHER)},
        "proxy_auc_sans_la_colonne": proxy_test(cfg_wo, X_train, X_train[COLUMN])["auc"],
    }
    REPORT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")

    print(f"Modèle v{version} · seuil {threshold:.4f} · {len(X_test)} demandes de test")
    print(pd.DataFrame(test).T.to_string())
    print(f"\nValidation croisée : {len(X)} demandes, {N_SPLITS} plis x {N_REPEATS}")
    print(json.dumps(report["validation_croisee"], indent=1, ensure_ascii=False))
    print("Défaut réel :", report["defaut_reel"])
    print("Proxy, AUC sans la colonne :", round(report["proxy_auc_sans_la_colonne"], 3))


if __name__ == "__main__":
    main()
