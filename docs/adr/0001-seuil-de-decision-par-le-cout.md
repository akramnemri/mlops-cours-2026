# ADR-0001 — Fixer le seuil de décision par le coût métier

- **Statut :** proposé (rédigé le 2026-12-25, après coup)
- **Date :** 2026-11-17 (décision appliquée depuis le Lab 1)
- **Auteur(s) :** @akramnemri
- **Relu par :** relecture à venir par @khalil-kacem
- **Périmètre :** socle (Labs 1 et 6)
- **Liens :** `src/train.py`, `dataset.yaml`, `reports/mission-m6.md`, `model-card/model-card.md`

## Contexte

Le modèle produit un score, mais la banque a besoin d'une décision. Les deux erreurs n'ont pas le même
prix : accorder un crédit à un mauvais payeur coûte 5, refuser un bon payeur coûte 1
(`dataset.yaml`). De plus, `class_weight=balanced` gonfle les scores : ils ne se lisent pas comme des
probabilités.

## Options envisagées

Coûts de v12 sur les 200 demandes de test (« tout refuser » coûte 140, « tout accepter » 300).

| Option | Avantages | Inconvénients |
|---|---|---|
| Seuil de 0,5 | Habituel, simple | Ignore les coûts ; coût de 124 |
| Seuil le moins cher sur le jeu de test (0,4) | Coût de 95 sur cet échantillon | Choisi sur les données qui servent à évaluer : résultat trop optimiste |
| Seuil calculé à partir des coûts et des poids (0,3182) | Justifiable sans regarder le jeu de test ; suit la matrice de coûts | Suppose des scores bien ajustés ; coût de 109 |

## Décision

Nous utilisons le seuil **calculé** par le code du socle : 0,3182, soit un risque de défaut d'environ
17 % (1 / (1 + 5)) une fois l'effet des poids retiré. Nous acceptons qu'il ne soit pas le moins cher sur
notre échantillon : c'est le seul des trois qui tient compte des coûts sans être réglé sur le jeu de
test. Le seuil est enregistré avec le modèle, dans MLflow et dans `metadata.json`.

## Conséquences

- **Positives :** la règle s'explique en une phrase ; changer la matrice de coûts change le seuil au
  prochain entraînement.
- **Négatives / dette acceptée :** 57,5 % des demandes de test sont refusées, dont 46 % des bons payeurs.
  La matrice 5 / 1 vient du jeu de données, pas d'une banque réelle. Nous rouvrirons la décision si ces
  coûts changent ou si les scores sont recalibrés.
- **Vérification :** `tests/test_model_cost.py` bloque en CI un modèle qui coûte plus cher que « tout
  accepter » ou « tout refuser ».
