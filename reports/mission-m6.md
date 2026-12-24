# Mission autonome — Lab 6 : un seuil inversé que la CI ne voit pas

Binôme : Akram Nemri (pilote) et Khalil Kacem (copilote, indisponible pour cette PR) · Mesures du 2026-12-24, modèle
`scoring-model` v12, sur les 200 demandes de test du Lab 1 (60 mauvais payeurs, 140 bons).

**Résultat : avec le seuil inversé, la banque accepte 41 mauvais payeurs sur 60 au lieu de 9, et tous
les tests existants passent. Le nouveau test bloque cette version.**

## 1. Le problème

Le seuil de décision est une simple valeur de `packaging/model/metadata.json`. Une demande est
refusée si sa probabilité de défaut atteint ce seuil. Si quelqu'un confond « probabilité d'être
mauvais payeur » et « probabilité d'être bon payeur », il écrit 0,682 (1 − 0,3182) au lieu de 0,3182.

| Seuil | Mauvais payeurs acceptés | Bons payeurs refusés | Coût métier |
|---|---|---|---|
| 0,3182 (réel) | 9 | 64 | 9 × 5 + 64 = **109** |
| 0,682 (inversé) | 41 | 7 | 41 × 5 + 7 = **212** |

L'erreur est dangereuse parce qu'elle est silencieuse : l'API répond normalement et le ROC AUC ne
bouge pas, puisqu'il ne dépend pas du seuil.

**Pourquoi la chaîne ne voit rien :**

- `tests/test_serve.py` vérifie seulement que le seuil est entre 0 et 1 ;
- le test de fumée de la CI vérifie seulement que `/predict` répond ;
- la gate de promotion juge un modèle dans KFP, pas un fichier modifié à la main dans Git ;
- l'analyse du canary vérifie que les réponses sont valides, pas qu'elles sont bonnes.

## 2. La démarche

**Choisir le défaut.** Notre première idée était 0,5, la valeur par défaut habituelle. La mesure l'a
écartée : son coût est plus élevé sur les données d'origine, mais pas sur les données dérivées. Le
seuil inversé, lui, coûte nettement plus cher partout.

| Seuil | Données d'origine | Dérive × 1,5 | Dérive × 1,75 |
|---|---|---|---|
| 0,3182 | 109 | 106 | 108 |
| 0,5 | 124 | 102 | 107 |
| 0,682 | 212 (+94 %) | 167 (+58 %) | 162 (+50 %) |

**Choisir le contrôle.**

| Idée | Décision |
|---|---|
| Exiger la valeur 0,3182 | Écartée : le test casserait à chaque ré-entraînement qui change le seuil |
| Comparer à une seconde copie du seuil | Écartée : on peut se tromper dans les deux |
| Exiger le seuil le moins cher | Écartée : le vrai seuil échouerait (0,4 coûte 95 sur cet échantillon) |
| **Mesurer la conséquence du seuil** | Retenue |

**La règle.** À son propre seuil, le modèle doit coûter moins cher que les deux politiques qui n'ont
besoin d'aucun modèle : tout accepter (60 × 5 = 300) et tout refuser (140 × 1 = 140). La limite
vient de la matrice de coûts de `dataset.yaml`, pas d'une marge choisie par nous.

**Les données.** La CI n'a pas accès au stockage DVC. Nous avons donc ajouté à Git les 200 demandes de
test (29 ko, publiques, CC BY 4.0). Le modèle ne les a pas apprises.

Le contrôle est dans `tests/test_model_cost.py`. Il lit le seuil dans `metadata.json` et utilise le
vrai fichier `model.onnx`.

## 3. La preuve

### En local

Copie propre du dépôt, avec seulement le seuil changé en 0,682. Les 8 tests ignorés demandent des
données absentes de Git, comme dans la CI.

**Avant** (sans le nouveau test), le défaut passe :

```text
$ pytest -q
29 passed, 8 skipped, 11 warnings in 10.57s
```

**Après** (avec le nouveau test), il est bloqué :

```text
$ pytest -q
E       AssertionError: seuil 0.682 : le modèle coûte 212, tout accepter 300, tout refuser 140
FAILED tests/test_model_cost.py::test_modele_bat_les_regles_simples
1 failed, 29 passed, 8 skipped, 11 warnings in 10.48s
```

**Seuil rétabli** (0,3182), dans le dépôt complet : `38 passed`.

### Dans la CI

| Run | Contenu | Attendu | Résultat |
|---|---|---|---|
| 1 | seuil 0,682, sans le nouveau test | vert | [n° 10, vert](https://github.com/akramnemri/mlops-cours-2026/actions/runs/51495814684) |
| 2 | seuil 0,682, avec le nouveau test | rouge | [n° 11, rouge](https://github.com/akramnemri/mlops-cours-2026/actions/runs/51496110459) |
| 3 | seuil 0,3182 rétabli, avec le nouveau test | vert | [n° 12, vert](https://github.com/akramnemri/mlops-cours-2026/actions/runs/51496253722) |

Au run 11, le nouveau test est le seul échec (`1 failed, 29 passed, 8 skipped`), avec le même message
qu'en local. L'image n'est alors pas construite.

La démonstration s'arrête à la PR : elle construit et teste l'image, mais ne la publie pas. Le
mauvais seuil n'a jamais été déployé.

## 4. Les limites

- **Les petites erreurs passent.** Pour ce modèle, tout seuil entre 0,032 et 0,527 est accepté. À 0,5,
  la banque accepte déjà 19 mauvais payeurs au lieu de 9. Une comparaison avec la version précédente
  serait plus stricte.
- **L'échantillon est petit et vieillit.** Il décrit les anciens clients, alors que les modèles
  apprennent sur des données dérivées. Il pourrait un jour bloquer un bon modèle : quelqu'un doit le
  renouveler.
- **Le test ne protège que Git.** La variable `DECISION_THRESHOLD` remplace le seuil au démarrage de
  l'API. Ajoutée dans `k8s/`, elle contournerait le contrôle, et une PR qui ne touche que `k8s/**` ne
  lance pas la CI.
- **Le blocage arrive tard pour le CT.** Si un modèle ré-entraîné échoue au test, son image n'est pas
  construite, mais MLflow l'a déjà nommé `@champion`. Le registre et la prod ne disent alors plus la
  même chose. La même règle devrait aussi être dans la gate KFP.
- **Un run rouge n'empêche pas la fusion.** Aucune règle de `main` n'exige aujourd'hui une CI verte :
  il faut encore que la personne qui fusionne la regarde.
