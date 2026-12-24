# Échantillon de référence

`reference_sample.csv` : 200 demandes de crédit étiquetées, lues par `tests/test_model_cost.py`.
C'est une copie du jeu de test du Lab 1 (`data/processed/test.csv`, que le modèle n'a pas appris).

**Pourquoi dans Git ?** La CI GitHub n'a pas accès au stockage DVC, qui est dans le cluster local.
Le fichier est petit (29 ko), public et déjà préparé : ce n'est pas la donnée brute.

**Source :** Hofmann, H. (1994). *Statlog (German Credit Data)*. UCI Machine Learning Repository.
<https://doi.org/10.24432/C5NC77>. Licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Modifications : catégories décodées en libellés lisibles, puis extraction de 20 % des lignes.
