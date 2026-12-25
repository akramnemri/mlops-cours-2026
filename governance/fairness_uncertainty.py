# Fichier : governance/fairness_uncertainty.py
"""Étapes 3 et 4 (complément) — incertitude des mesures et petits groupes.

  1. Score et risque : class_weight=balanced gonfle les scores. On retire l'effet des poids
     (division de la cote par leur rapport) pour lire le seuil comme un risque.
  2. Intervalles à 95 % : bootstrap (ROC AUC, coût), Wilson (TPR, FPR : reste valable
     quand un petit groupe donne 0 % ou 100 %).
  3. Indicateurs d'équité limités aux groupes d'au moins MIN_GROUP_SIZE demandes, pour v12
     et pour chaque stratégie de l'étape 4. Moins de deux groupes : non mesurable (null).
Les décisions de l'étape 4 sont recalculées, puis comparées à reports/fairness_mitigated.json :
le script s'arrête si elles ne donnent pas les mêmes résultats.

Usage (racine du repo) :
    uv run python -m governance.fairness_uncertainty | tee reports/fairness_uncertainty.txt
"""

import json
from pathlib import Path

import numpy as np
from fairlearn.postprocessing import ThresholdOptimizer
from fairlearn.reductions import EqualizedOdds, ErrorRate, ExponentiatedGradient
from scipy.stats import binomtest
from sklearn.base import clone
from sklearn.metrics import roc_auc_score
from sklearn.utils.class_weight import compute_class_weight

from governance.fairness_analysis import MIN_GROUP_SIZE, fairness_indicators, load_champion
from governance.fairness_mitigation import cost_weighted, without
from src.dataset_config import load_config
from src.train import TEST_CSV, TRAIN_CSV

REPORT_JSON = Path("reports/fairness_uncertainty.json")
MITIGATED_JSON = Path("reports/fairness_mitigated.json")
N_BOOT = 2000


def quantiles(values) -> list[float]:
    return [float(q) for q in np.quantile(values, [0.025, 0.975])]


def rate(hits: np.ndarray) -> dict:
    """Une proportion, son effectif et son intervalle de Wilson à 95 %."""
    k, n = int(hits.sum()), len(hits)
    ci = binomtest(k, n).proportion_ci(method="wilson")
    return {"value": k / n, "k": k, "n": n, "ci95": [float(ci.low), float(ci.high)]}


def strategies(cfg, model, threshold, column, X_train, y_train, g_train, X_test, g_test) -> dict:
    """Mêmes décisions que governance.fairness_mitigation (même graine)."""
    out = {}
    cfg_wo = without(cfg, column)
    unaware = clone(model).set_params(preprocess=cfg_wo.build_preprocessor())
    unaware.fit(X_train[cfg_wo.features], y_train)
    out["sans_attribut"] = unaware.predict_proba(X_test[cfg_wo.features])[:, 1] >= threshold
    for objective, (Xf, yf, gf) in {
        "accuracy": (X_train, y_train, g_train),
        "cout": cost_weighted(cfg, X_train, y_train, g_train),
    }.items():
        to = ThresholdOptimizer(
            estimator=model,
            constraints="equalized_odds",
            objective="accuracy_score",
            prefit=True,
            predict_method="predict_proba",
        )
        to.fit(Xf, yf, sensitive_features=gf)
        out[f"threshold_optimizer_{objective}"] = to.predict(
            X_test, sensitive_features=g_test, random_state=cfg.random_state
        )
    last = model.steps[-1][0]
    eg = ExponentiatedGradient(
        clone(model).set_params(**{f"{last}__class_weight": None}),
        constraints=EqualizedOdds(),
        objective=ErrorRate(costs={"fn": cfg.cost_false_negative, "fp": cfg.cost_false_positive}),
        sample_weight_name=f"{last}__sample_weight",
    )
    eg.fit(X_train, y_train, sensitive_features=g_train)
    out["exponentiated_gradient"] = eg.predict(X_test, random_state=cfg.random_state)
    return {name: np.asarray(pred).astype(int) for name, pred in out.items()}


def main() -> None:
    cfg = load_config()
    model, threshold, version = load_champion()
    X_train, y_train = cfg.read_xy(TRAIN_CSV)
    X_test, y_test = cfg.read_xy(TEST_CSV)
    s_train, s_test = cfg.sensitive_frame(X_train), cfg.sensitive_frame(X_test)
    y = y_test.to_numpy()
    control = clone(model).fit(X_train, y_train)
    proba = {
        "champion": model.predict_proba(X_test)[:, 1],
        "temoin_reentraine": control.predict_proba(X_test)[:, 1],
    }
    pred = {name: (p >= threshold).astype(int) for name, p in proba.items()}
    fn, fp = cfg.cost_false_negative, cfg.cost_false_positive

    def unit_cost(d):  # coût métier de chaque demande
        return np.where((y == 1) & (d == 0), fn, np.where((y == 0) & (d == 1), fp, 0))

    # Mêmes tirages pour tous les modèles : les écarts sont appariés
    rng = np.random.default_rng(cfg.random_state)
    draws = rng.integers(0, len(y), size=(N_BOOT, len(y)))

    # 1. Score et risque
    w_good, w_bad = compute_class_weight("balanced", classes=np.array([0, 1]), y=y_train)
    ratio = w_bad / w_good

    def unweight(p):
        odds = p / (1 - p) / ratio
        return odds / (1 + odds)

    report = {
        "model_version": version,
        "decision_threshold": threshold,
        "n_boot": N_BOOT,
        "min_group_size": MIN_GROUP_SIZE,
        "score": {
            "weight_ratio": float(ratio),
            "threshold_as_risk": float(unweight(threshold)),
            "cost_optimal_risk": fp / (fp + fn),
            "observed_default_rate": float(y.mean()),
            **{
                f"{n}_{k}": float(v)
                for n, p in proba.items()
                for k, v in (("mean_score", p.mean()), ("mean_unweighted", unweight(p).mean()))
            },
        },
    }

    # 2. Performance globale et écarts appariés
    boot_auc = {n: [roc_auc_score(y[i], p[i]) for i in draws] for n, p in proba.items()}
    boot_cost = {n: unit_cost(d)[draws].sum(axis=1) for n, d in pred.items()}
    report["overall"] = {
        n: {
            "roc_auc": {
                "value": float(roc_auc_score(y, proba[n])),
                "ci95": quantiles(boot_auc[n]),
            },
            "business_cost": {
                "value": float(unit_cost(pred[n]).sum()),
                "ci95": quantiles(boot_cost[n]),
            },
            "TPR": rate(pred[n][y == 1]),
            "FPR": rate(pred[n][y == 0]),
        }
        for n in proba
    }
    report["temoin_moins_champion"] = {
        "roc_auc": quantiles(np.subtract(boot_auc["temoin_reentraine"], boot_auc["champion"])),
        "business_cost": quantiles(boot_cost["temoin_reentraine"] - boot_cost["champion"]),
    }

    # 3. Par attribut
    reference = json.loads(MITIGATED_JSON.read_text(encoding="utf-8"))["attributes"]
    report["attributes"] = {}
    for attr, col in zip(cfg.sensitive, s_test.columns, strict=True):
        groups = s_test[col]
        g = groups.astype(str).to_numpy()
        sizes = groups.value_counts()
        large = [str(k) for k, n in sizes.items() if n >= MIN_GROUP_SIZE]
        base = pred["champion"]
        by_group = {}
        for name in sorted(set(g)):
            inside = g == name
            values = unit_cost(base)
            n_in = inside[draws].sum(axis=1)
            total = (values * inside)[draws].sum(axis=1)
            by_group[name] = {
                "n": int(inside.sum()),
                "TPR": rate(base[inside & (y == 1)]),
                "FPR": rate(base[inside & (y == 0)]),
                "cout_moyen": {
                    "value": float(values[inside].mean()),
                    "ci95": quantiles(total[n_in > 0] / n_in[n_in > 0]),
                },
            }
        decisions = pred | strategies(
            cfg, model, threshold, attr.column,
            X_train, y_train, s_train[col], X_test, groups,
        )  # fmt: skip
        mask = np.isin(g, large)
        rows = {}
        for name, d in decisions.items():
            cost = float(unit_cost(d).sum())
            full = fairness_indicators(y_test, d, groups)
            known = reference[attr.column]["strategies"].get(name)
            if known:  # mêmes décisions que le rapport de l'étape 4
                assert cost == known["business_cost"], (attr.column, name)
                for key in ("acceptance_rate_ratio", "equalized_odds_difference"):
                    assert np.isclose(full[key], known[key]), (attr.column, name, key)
            rows[name] = {
                "business_cost": cost,
                "cost_minus_champion_ci95": quantiles(
                    (unit_cost(d) - unit_cost(base))[draws].sum(axis=1)
                ),
                "changed_vs_champion": int((d != base).sum()),
                "large_groups": (
                    {k: float(v) for k, v in
                     fairness_indicators(y_test[mask], d[mask], groups[mask]).items()}
                    if len(large) > 1 else None
                ),
            }  # fmt: skip
        entry = {"large_groups": large, "groups": by_group, "strategies": rows}
        if len(large) == 2:  # écart de FPR entre les deux grands groupes, bootstrap
            a, b = large
            good = y == 0

            def fpr(name, i, g=g, base=base, good=good):
                sel = (g[i] == name) & good[i]
                return base[i][sel].mean()

            entry["fpr_gap"] = {
                "groups": [a, b],
                "value": float(by_group[a]["FPR"]["value"] - by_group[b]["FPR"]["value"]),
                "ci95": quantiles([fpr(a, i) - fpr(b, i) for i in draws]),
            }
        report["attributes"][attr.column] = entry

    # 4. Retirer une colonne : effet sur la performance ET sur les autres attributs
    report["sans_attribut"] = {}
    for attr in cfg.sensitive:
        cfg_wo = without(cfg, attr.column)
        unaware = clone(model).set_params(preprocess=cfg_wo.build_preprocessor())
        unaware.fit(X_train[cfg_wo.features], y_train)
        p = unaware.predict_proba(X_test[cfg_wo.features])[:, 1]
        d = (p >= threshold).astype(int)
        extra = (unit_cost(d) - unit_cost(pred["temoin_reentraine"]))[draws].sum(axis=1)
        ratios = {}
        for other, col in zip(cfg.sensitive, s_test.columns, strict=True):
            large = report["attributes"][other.column]["large_groups"]
            keep = s_test[col].astype(str).isin(large).to_numpy()
            ratios[other.column] = (
                float(
                    fairness_indicators(y_test[keep], d[keep], s_test[col][keep])[
                        "acceptance_rate_ratio"
                    ]
                )
                if len(large) > 1
                else None
            )
        report["sans_attribut"][attr.column] = {
            "roc_auc": float(roc_auc_score(y, p)),
            "business_cost": float(unit_cost(d).sum()),
            "cost_minus_temoin_ci95": quantiles(extra),
            "acceptance_rate_ratio": ratios,
        }

    REPORT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
