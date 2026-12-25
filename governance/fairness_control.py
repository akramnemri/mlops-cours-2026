# Fichier : governance/fairness_control.py
"""Étape 4 (complément) — ligne témoin : le champion ré-entraîné SANS atténuation.

Le champion v12 a été entraîné sur le lot dérivé du Lab 6, alors que fairness_mitigation.py
ré-entraîne ses variantes (« sans_attribut », « exponentiated_gradient ») sur data/processed.
Comparées directement au champion, ces variantes mélangent deux effets : l'atténuation et le
changement de données. Ce témoin isole le second : même Pipeline, mêmes hyperparamètres,
même seuil, seules les données d'entraînement changent.
  - variantes ré-entraînées : à comparer au témoin ;
  - ThresholdOptimizer (modèle non ré-entraîné) : à comparer au champion.

Usage (racine du repo) :
    uv run python -m governance.fairness_control | tee reports/fairness_control.txt
Sorties : le comparatif sur la sortie standard + reports/fairness_control.json
"""

import json
from pathlib import Path

from sklearn.base import clone

from governance.fairness_analysis import load_champion
from governance.fairness_mitigation import evaluate
from src.dataset_config import load_config
from src.train import TEST_CSV, TRAIN_CSV

REPORT_JSON = Path("reports/fairness_control.json")


def main() -> None:
    cfg = load_config()
    model, threshold, version = load_champion()
    X_train, y_train = cfg.read_xy(TRAIN_CSV)
    X_test, y_test = cfg.read_xy(TEST_CSV)
    control = clone(model).fit(X_train, y_train)
    decisions = {
        name: (m.predict_proba(X_test)[:, 1] >= threshold).astype(int)
        for name, m in {"champion": model, "temoin_reentraine": control}.items()
    }
    ref_cost = cfg.business_cost(y_test, decisions["champion"])
    changed = int((decisions["champion"] != decisions["temoin_reentraine"]).sum())
    print(f"Champion v{version} · seuil {threshold:.3f} · coût de référence {ref_cost:.0f}")
    print(f"Décisions différentes entre champion et témoin : {changed} sur {len(y_test)}")

    report = {
        "model_version": version,
        "decision_threshold": threshold,
        "changed_decisions": changed,
        "attributes": {},
    }
    sensitive = cfg.sensitive_frame(X_test)
    for attr, group_col in zip(cfg.sensitive, sensitive.columns, strict=True):
        results = {
            name: evaluate(cfg, y_test, y_pred, sensitive[group_col], ref_cost, True)
            for name, y_pred in decisions.items()
        }
        print(f"\n=== Attribut sensible : {attr.column} ===")
        for name, r in results.items():
            print(
                f"{name:<18} coût {r['business_cost']:.0f} ({r['cost_change']:+.1%})"
                f" · refus {r['refusal_rate']:.0%}"
                f" · DP diff {r['demographic_parity_difference']:.3f}"
                f" · ratio acc. {r['acceptance_rate_ratio']:.2f}"
                f" · EO diff {r['equalized_odds_difference']:.3f}"
            )
        report["attributes"][attr.column] = results

    REPORT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=float) + "\n")
    print(f"\n-> {REPORT_JSON}")


if __name__ == "__main__":
    main()
