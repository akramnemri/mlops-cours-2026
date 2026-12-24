"""Gate de comportement (mission du Lab 6) : le modèle versionné, à SON seuil de décision,
doit coûter moins cher que les règles qui n'ont besoin d'aucun modèle.

Les autres tests vérifient la forme du modèle (colonnes, seuil entre 0 et 1). Celui-ci mesure
la conséquence du seuil, sur un échantillon étiqueté que le modèle n'a pas appris.
"""

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "packaging" / "model"
SAMPLE = ROOT / "tests" / "data" / "reference_sample.csv"


def test_modele_bat_les_regles_simples(contract):
    X, y = contract.read_xy(SAMPLE)
    # Le seuil réellement servi par l'API, jamais une valeur recopiée ici
    threshold = json.loads((MODEL / "metadata.json").read_text(encoding="utf-8"))["threshold"]

    # Une entrée ONNX par colonne, de forme (n, 1), comme dans l'API
    feed = {c: X[c].to_numpy("float64").reshape(-1, 1) for c in contract.numeric}
    for c in contract.categorical:
        feed[c] = X[c].fillna("").astype(str).to_numpy(object).reshape(-1, 1)
    session = ort.InferenceSession(str(MODEL / "model.onnx"), providers=["CPUExecutionProvider"])
    proba = session.run(["probabilities"], feed)[0][:, 1]  # classe positive : mauvais payeur

    model_cost = contract.business_cost(y, (proba >= threshold).astype(int))
    accept_all = contract.business_cost(y, np.zeros(len(y), dtype=int))
    refuse_all = contract.business_cost(y, np.ones(len(y), dtype=int))
    assert model_cost < min(accept_all, refuse_all), (
        f"seuil {threshold} : le modèle coûte {model_cost:g}, "
        f"tout accepter {accept_all:g}, tout refuser {refuse_all:g}"
    )
