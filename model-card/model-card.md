# Model Card — `scoring-model` v12 (aide à la décision de crédit à la consommation)

Binôme : Akram Nemri (@akramnemri, pilote du Lab 8) et Khalil Kacem (@khalil-kacem, relecteur) ·
Dataset : `german-credit` · Date : 2026-12-25 · Statut : **prototype pédagogique**, servi sur un
cluster kind local ; aucune décision réelle n'est prise avec ce modèle.

> Format : Mitchell et al., *Model Cards for Model Reporting* (FAT* 2019), sections 1 à 9,
> complétées par la sécurité de la chaîne (section 10) et le cadre réglementaire (section 11).
> Les tableaux de la section 4 sont générés depuis `reports/fairness_baseline.json` ; ceux de la
> section 7 depuis `reports/fairness_mitigated.json` et `reports/fairness_control.json`. Les
> intervalles et les indicateurs par grands groupes viennent de `reports/fairness_uncertainty.json`.

**À savoir avant tout :** v12 a été entraîné sur un lot de données volontairement déformé (drift
simulé du Lab 6). Il divise donc l'âge, la durée et le montant par 1,75 avant de calculer le score
(section 6). C'est sa principale limite.

## 1. Détails du modèle

- **Nom / version** : `scoring-model` v12, alias `@champion` du Registry MLflow, run
  `2236e8b76651472288a59b502c8cc78f`, entraîné le 2026-12-23 par le ré-entraînement automatique
  du Lab 6.
- **Type** : Pipeline scikit-learn : prétraitement (standardisation des 7 variables numériques,
  one-hot des 13 catégorielles) puis régression logistique (`C=0.1`, `class_weight=balanced`,
  `random_state=42`).
- **Sortie et décision** : un **score** entre 0 et 1, et non une probabilité de défaut. La demande est
  classée « refus » si le score est ≥ **0,3182**.
- **Lire le seuil comme un risque** : `class_weight=balanced` donne aux mauvais payeurs un poids
  2,33 fois plus grand et gonfle les scores. Une fois cet effet retiré, un score de 0,3182
  correspond à un risque de défaut d'environ **17 %**. C'est le seuil qui minimise le coût métier :
  accepter un mauvais payeur coûte 5, refuser un bon payeur 1, donc 1 / (1 + 5).
- **Ne pas présenter le score comme un risque** : sur le jeu de test, le score moyen est de 0,40
  pour 30 % de mauvais payeurs. Même corrigé des poids, v12 donne 0,25 en moyenne (le modèle
  entraîné sur les données d'origine : 0,30), à cause de la déformation décrite en section 6.
- **Artefacts** : modèle skops dans MLflow ; export ONNX `packaging/model/model.onnx` (SHA-256
  `76c81071…`) ; image de prod `scoring-api:2.1.18` ; image durcie
  `scoring-api:distroless` (digest `sha256:27a49832…`).
- **Traçabilité** : code dans Git, données d'origine dans DVC, paramètres et lot d'entraînement
  dans MLflow (`runs:/f286cb0e7f84424eb4bd0bb7a43e6391/batch/current.csv`).
- **Auteurs / contact** : le binôme, via les issues du repo `akramnemri/mlops-cours-2026`.
- **Licence et citation des données** : CC BY 4.0. Hofmann, H. (1994). *Statlog (German Credit
  Data)*. UCI Machine Learning Repository. https://doi.org/10.24432/C5NC77

## 2. Usage prévu

- **Usage primaire** : démontrer une chaîne MLOps complète et l'audit d'un modèle de scoring.
- **Utilisateurs visés** : le binôme, l'enseignant et le jury de soutenance.
- **Usages interdits (hors périmètre)** :
  - accorder ou refuser automatiquement un crédit réel ;
  - fixer un taux, un plafond ou une durée de crédit à partir du score ;
  - appliquer le modèle à une autre population (autre pays, autre époque, clients d'aujourd'hui) ;
  - utiliser les attributs sensibles pour cibler ou écarter un groupe ;
  - réutiliser le score pour l'assurance, le logement ou l'emploi.

## 3. Facteurs

- **Attributs sensibles** (`sensitive` de `dataset.yaml`) : `age` (moins de 25 ans / 25 ans et
  plus), `personal_status`, `foreign_worker`.
- **Le modèle les utilise-t-il directement ?** Oui, les trois font partie des variables d'entrée.
- **Proxies** : retirer la colonne ne suffit pas, car les autres variables permettent de deviner le
  groupe (AUC : 0,5 = impossible, 1 = parfait).

| Attribut | AUC sans la colonne | Variables les plus révélatrices |
|---|---|---|
| `age` | 0,77 | `housing` (0,69), `personal_status` (0,67), `employment` (0,63) |
| `personal_status` | 0,71 | `age` (0,64), `housing` (0,61), `employment` (0,61) |
| `foreign_worker` | 0,78 | `duration` (0,77), `property_magnitude` (0,67), `purpose` (0,67) |

- **Facteurs d'environnement** : données allemandes de 1973 à 1975, montants en Deutsche Mark ;
  population limitée à des crédits effectivement accordés par une seule banque.

## 4. Métriques

### Performance globale (jeu de test, seuil 0,3182)

| Métrique | v12 | IC 95 % | Tout accepter | Tout refuser |
|---|---|---|---|---|
| Coût métier | **109** | [81 ; 139] | 300 | 140 |
| Taux de refus | 57,5 % | — | 0 % | 100 % |
| Rappel / TPR (mauvais payeurs refusés) | 85,0 % | [74 % ; 92 %] | 0 % | 100 % |
| FPR (bons payeurs refusés à tort) | 45,7 % | [38 % ; 54 %] | 0 % | 100 % |
| Précision (refus justifiés) | 44,3 % | — | — | 30,0 % |
| Accuracy | 63,5 % | — | 70,0 % | 30,0 % |
| F1 | 0,583 | — | — | 0,462 |
| ROC AUC | 0,801 | [0,73 ; 0,87] | 0,5 | 0,5 |

Intervalles : bootstrap de 2 000 tirages pour l'AUC et le coût, méthode de Wilson pour le TPR et le
FPR. Celui du coût frôle les 140 de « tout refuser » : avec 200 demandes, le gain est probable, pas
précis.

Sur 200 demandes : 51 mauvais payeurs refusés, 9 acceptés, 76 bons payeurs acceptés et **64 bons
payeurs refusés à tort**. L'accuracy est plus basse que « tout accepter », mais ce n'est pas
l'objectif : un mauvais payeur accepté coûte cinq fois plus cher.

**Attention :** MLflow affiche 0,8094 (coût 108) pour v12. Ce score a été mesuré sur le jeu de test
tiré du lot déformé. Les chiffres ci-dessus sont ceux de `data/processed/test.csv`, non déformé.

### Performance par groupe

TPR : part des mauvais payeurs refusés. FPR : part des **bons** payeurs refusés à tort. Les
intervalles à 95 % sont entre crochets.

#### `age`

| Groupe | n | Défaut réel | Refus | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| <25 | 39 | 49 % | 67 % [52 % ; 82 %] | 84 % [62 % ; 94 %] | 50 % [30 % ; 70 %] | 0,64 [0,28 ; 1,12] |
| >=25 | 161 | 25 % | 55 % [46 % ; 63 %] | 85 % [72 % ; 93 %] | 45 % [36 % ; 54 %] | 0,52 [0,37 ; 0,68] |

#### `personal_status`

| Groupe | n | Défaut réel | Refus | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| female div/dep/mar | 61 | 33 % | 70 % [57 % ; 80 %] | 95 % [76 % ; 99 %] | 59 % [43 % ; 72 %] | 0,48 [0,30 ; 0,68] |
| male div/sep ⚠ | 9 | 33 % | 67 % [33 % ; 100 %] | 100 % [44 % ; 100 %] | 50 % [19 % ; 81 %] | 0,33 [0,00 ; 0,67] |
| male mar/wid ⚠ | 12 | 25 % | 58 % [25 % ; 88 %] | 67 % [21 % ; 94 %] | 56 % [27 % ; 81 %] | 0,83 [0,22 ; 1,75] |
| male single | 118 | 29 % | 50 % [39 % ; 59 %] | 79 % [63 % ; 90 %] | 38 % [28 % ; 49 %] | 0,57 [0,37 ; 0,81] |

#### `foreign_worker`

| Groupe | n | Défaut réel | Refus | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| no ⚠ | 6 | 17 % | 33 % [0 % ; 84 %] | 100 % [21 % ; 100 %] | 20 % [4 % ; 62 %] | 0,17 [0,00 ; 0,58] |
| yes | 194 | 30 % | 58 % [50 % ; 65 %] | 85 % [73 % ; 92 %] | 47 % [38 % ; 55 %] | 0,56 [0,41 ; 0,72] |

⚠ : moins de 30 demandes, taux non concluants.

### Indicateurs d'équité

| Attribut | Groupes comparés | Écart de parité (refus) | Ratio d'acceptation (4/5) | Écart equalized odds |
|---|---|---|---|---|
| `age` | >=25 / <25 | 0,114 | **0,75** | 0,050 |
| `personal_status` | male single / female div/dep/mar | 0,205 | **0,59** | 0,204 |
| `foreign_worker` | aucun (un seul groupe ≥ 30) | non mesurable | non mesurable | non mesurable |

Règle de lecture : un indicateur n'est calculé qu'entre groupes d'au moins 30 demandes.

- **`age` et `personal_status`** sont sous la règle des 4/5 (ratio d'acceptation ≥ 0,8).
- **`foreign_worker` n'est pas mesurable** : un seul groupe atteint 30 demandes. Nous ne concluons ni
  à un respect, ni à un non-respect de la règle.
- Pour `personal_status`, l'écart equalized odds de 0,333 affiché dans
  `reports/fairness_baseline.txt` vient des groupes de 9 et 12 personnes : il n'est pas retenu. Entre
  les deux grands groupes, il est de 0,204.

## 5. Données d'évaluation

- **Taille et tirage** : 200 demandes (20 % des données), tirage reproductible
  (`random_state=42`), 60 mauvais payeurs (30 %).
- **Limites statistiques** : trois groupes comptent moins de 30 demandes : `male mar/wid` (12),
  `male div/sep` (9) et `foreign_worker = no` (6). Leurs taux ne permettent aucune conclusion.
- Même pour les moins de 25 ans (39 demandes), l'intervalle de confiance est large (52 à 82 %).

## 6. Données d'entraînement

- **Source** : Statlog German Credit (UCI), 1 000 demandes, dont 800 pour l'entraînement.
- **Lot réellement utilisé** : ces mêmes demandes, avec `age`, `duration` et `credit_amount`
  **multipliés par 1,75** pour simuler un drift au Lab 6. L'âge moyen d'entraînement est ainsi de
  62 ans, au lieu de 35 dans les données d'origine.
- **Conséquence, vérifiée** : v12 donne exactement le même score que le même modèle entraîné sur les
  données d'origine auquel on fournirait ces trois valeurs divisées par 1,75 (écart maximal de
  5·10⁻¹⁴ sur les 200 demandes de test). Une personne de 35 ans est notée comme si elle en avait 20,
  un crédit de 24 mois comme s'il en durait 14.
- **Représentativité** : une seule banque, il y a 50 ans, et seulement des crédits accordés. Les
  demandeurs refusés à l'époque sont absents.
- **Qualité des attributs sensibles** : la documentation du jeu corrigé « South German Credit »
  (Grömping, 2019) signale des erreurs de codage ; le sexe ne peut pas être déduit de
  `personal_status`, et ses libellés `male` / `female` sont peut-être faux.

## 7. Analyse quantitative

### Disparités

- **`personal_status` : le constat le plus solide.** Les bons payeurs du groupe
  `female div/dep/mar` sont refusés à tort dans 59 % des cas, contre 38 % pour `male single`, alors
  que leurs taux de défaut sont proches (33 % et 29 %). Les deux groupes sont assez grands (61 et
  118). L'écart de FPR est de 20 points, avec un intervalle de [2 ; 40] points : il est
  probablement réel, mais sa taille est très incertaine, et les libellés sont douteux.
- **`age`** : les moins de 25 ans sont refusés à 67 % contre 55 %. Leur taux de défaut plus élevé
  (49 % contre 25 %) en explique une partie ; l'écart entre bons payeurs est de 5 points,
  avec un intervalle de [−20 ; 30] points : il n'est pas établi.
- **`foreign_worker`** : l'écart entre groupes n'est pas mesurable sur le jeu de test (6 personnes dans
  un groupe). En revanche, l'effet direct de la variable l'est : à dossier identique, passer de `no` à
  `yes` transforme **28 accords sur 200 demandes en refus**, et jamais l'inverse
  (`reports/mission-m8.md`).

### Atténuations comparées

Les variantes ré-entraînées utilisent les données d'origine, pas le lot de v12. Une ligne **témoin**
(même modèle, ré-entraîné sur ces données, sans atténuation) sépare les deux effets : ces variantes
se comparent au témoin, ThresholdOptimizer se compare à v12. Les indicateurs d'équité ne portent que
sur les groupes d'au moins 30 demandes ; le coût porte sur les 200 demandes.

#### `age`

| Stratégie | Comparée à | Coût (Δ) | Écart de parité | Ratio d'acceptation | Écart EO | Attribut en production |
|---|---|---|---|---|---|---|
| v12 | — | 109 | 0,114 | 0,75 | 0,050 | oui |
| Témoin, sans atténuation | — | 108 | 0,173 | 0,57 | 0,094 | oui |
| Sans la colonne | témoin | 111 (+2,8 %) | 0,154 | 0,60 | 0,094 | non |
| ExponentiatedGradient (coût) | témoin | 116 (+7,4 %) | 0,065 | 0,83 | 0,118 | non |
| ThresholdOptimizer (coût) | v12 | 115 (+5,5 %) | 0,013 | 0,97 | 0,117 | oui |
| ThresholdOptimizer (accuracy) | v12 | 253 (+132,1 %) | 0,015 | 0,98 | 0,090 | oui |

#### `personal_status`

| Stratégie | Comparée à | Coût (Δ) | Écart de parité | Ratio d'acceptation | Écart EO | Attribut en production |
|---|---|---|---|---|---|---|
| v12 | — | 109 | 0,205 | 0,59 | 0,204 | oui |
| Témoin, sans atténuation | — | 108 | 0,162 | 0,63 | 0,169 | oui |
| Sans la colonne | témoin | 119 (+10,2 %) | 0,044 | 0,87 | 0,097 | non |
| ExponentiatedGradient (coût) | témoin | 118 (+9,3 %) | 0,095 | 0,76 | 0,098 | non |
| ThresholdOptimizer (coût) | v12 | 102 (−6,4 %) | 0,036 | 0,90 | 0,038 | oui |
| ThresholdOptimizer (accuracy) | v12 | 151 (+38,5 %) | 0,009 | 0,99 | 0,100 | oui |

#### `foreign_worker`

| Stratégie | Comparée à | Coût (Δ) | Écart de parité | Ratio d'acceptation | Écart EO | Attribut en production |
|---|---|---|---|---|---|---|
| v12 | — | 109 | n. m. | n. m. | n. m. | oui |
| Témoin, sans atténuation | — | 108 | n. m. | n. m. | n. m. | oui |
| Sans la colonne | témoin | 107 (−0,9 %) | n. m. | n. m. | n. m. | non |
| ExponentiatedGradient (coût) | témoin | 110 (+1,9 %) | n. m. | n. m. | n. m. | non |
| ThresholdOptimizer (coût) | v12 | 105 (−3,7 %) | n. m. | n. m. | n. m. | oui |
| ThresholdOptimizer (accuracy) | v12 | 184 (+68,8 %) | n. m. | n. m. | n. m. | oui |

n. m. : non mesurable, un seul groupe d'au moins 30 demandes.

- Retirer la colonne `age` aide à peine (0,57 → 0,60) à cause des proxies.
- ExponentiatedGradient atteint 0,83 pour l'âge (+7,4 % de coût), mais ses décisions sont en partie
  aléatoires : deux dossiers identiques peuvent recevoir deux réponses différentes.
- ThresholdOptimizer (coût) atteint 0,97 pour l'âge, mais applique un seuil différent selon l'âge et
  augmente l'écart equalized odds (0,050 → 0,117).
- **Retirer `personal_status` corrige cet attribut, mais aggrave l'âge.** Son ratio d'acceptation passe
  de 0,63 à 0,87 et l'écart de FPR entre les deux grands groupes de 16,9 à 0,2 points. En
  revanche, le ratio de l'âge baisse de 0,57 à 0,52, et le coût passe de 108 à 119 (hausse de
  [+4 ; +18], donc établie). L'AUC est de 0,816.
- ThresholdOptimizer (coût) atteint 0,90 pour `personal_status` avec un coût de 102, mais applique
  un seuil différent selon le statut personnel.
- **ThresholdOptimizer (coût) sur `foreign_worker`** : coût de 105, contre 109 pour v12, et ratio
  d'acceptation de 0,82 si l'on inclut le groupe de 6 personnes. Nous ne le retenons pas :
  - ce ratio dépend de 6 personnes, et seules 2 décisions sur 200 changent ;
  - l'écart de coût n'est pas établi (intervalle de [−17 ; +3]) ;
  - il appliquerait un seuil différent selon le statut de travailleur étranger.
- **Retirer `foreign_worker`** supprime ces bascules (de 23 à 0 par rapport au témoin) sans hausse de
  coût établie. En validation croisée sur 1 000 demandes, le ratio d'acceptation étrangers /
  non-étrangers passe de 0,56 à 0,76 [0,56 ; 1,10], surtout parce que les non-étrangers (37) sont
  davantage refusés. Mesuré hors ligne, non déployé.

**Décision : aucune atténuation n'est déployée dans ce prototype.** Celles qui utilisent un seuil par
groupe traitent explicitement les personnes de façon différente, et ExponentiatedGradient rend des
décisions en partie aléatoires. Retirer `personal_status` n'a pas ces défauts, mais déplace le problème
vers l'âge. Aucune option n'a été démontrée efficace sur les deux attributs à la fois. La suite est
décrite dans le plan de la section 9, avec une relecture humaine de chaque refus proposé.

### Explicabilité (SHAP)

- Variables les plus influentes : `checking_status` (0,53), `savings_status` (0,28),
  `installment_commitment` (0,25).
- Attributs sensibles : `personal_status` est **6e sur 20**, `foreign_worker` 16e, `age` 17e.
- **Demande 283** (score de 0,318, refusée au seuil) : changer seulement `foreign_worker` de `yes` à `no`
  la ferait accepter. Pour ce dossier, un attribut sensible suffit à changer la décision.
- Certains motifs seraient difficiles à justifier devant un client : « pas d'épargne connue » joue en
  faveur du demandeur.

## 8. Considérations éthiques

- **Biais historiques** : le modèle apprend des pratiques de crédit des années 1970 et peut les
  reproduire.
- **Discrimination directe** : trois attributs sensibles sont des entrées du modèle.
- **Discrimination indirecte** : même sans eux, d'autres variables révèlent le groupe (section 3).
- **Coût social** : la matrice de coûts ne compte que les pertes de la banque. Pour un bon payeur, un
  refus à tort (46 % des bons payeurs du test) peut signifier un projet abandonné ou un crédit plus
  cher ailleurs. Ce préjudice n'est pas mesuré.

## 9. Mises en garde et recommandations

**À ne pas faire :** décider sans relecture humaine ; présenter une explication SHAP comme une cause ;
conclure sur les groupes de moins de 30 personnes ; comparer les métriques MLflow de v12 à celles
d'une autre version sans vérifier le jeu de test.

**Avant tout usage réel :**

1. Remplacer v12 par un modèle entraîné sur des données non déformées, selon le plan ci-dessous.
2. Évaluer chaque nouvelle version sur un jeu de test de référence unique, non déformé.
3. Collecter des données récentes, représentatives, avec des attributs sensibles fiables.
4. Retirer `foreign_worker` (`reports/mission-m8.md`) ; justifier ou retirer `personal_status`.
5. Faire valider le choix d'équité par des juristes et le métier.

### Plan de remplacement de v12

**Situation.** v13 est entraîné sur les données d'origine, mais l'analyse du canary l'a refusé : PSI
des scores de 0,409, pour un maximum de 0,25 ; il tend vers 0,305 à volume illimité. Ce PSI compare
v13 à v12 : il mesure donc l'écart avec un modèle déformé, pas une baisse de qualité. Sur le jeu de
test, v13 (identique au témoin) et v12 ne se distinguent pas : AUC de 0,809 contre 0,801 (écart de
[−0,007 ; +0,026]), coût de 108 contre 109 (écart de [−18 ; +11]). Promouvoir v13 seul corrigerait la
déformation, mais ferait passer le ratio d'acceptation de l'âge de 0,75 à 0,57.

**Étapes** (proposition du binôme, non exécutée ; responsable : le pilote ; dates à fixer) :

1. **D'ici là**, v12 reste `@champion` pour la démonstration seulement. Aucun usage réel.
2. **Corriger la gate du ré-entraînement** : comparer candidat et champion sur le même jeu de test non
   déformé. La gate a promu v12 avec une AUC mesurée sur son propre lot déformé.
3. **Entraîner un candidat** sur les données d'origine, sans `foreign_worker` ni `personal_status`, et
   avec une contrainte d'équité sur l'âge. Cette combinaison n'a pas encore été testée : sans la contrainte et
   sans `personal_status`, le ratio de l'âge n'est que de 0,52. L'évaluer par validation croisée, car 200 demandes ne suffisent pas, puis
   refaire les étapes 3 à 5 de cet audit.
4. **Critères d'acceptation** : AUC ≥ 0,70 (gate actuelle), coût inférieur à 140 (« tout refuser »),
   ratio d'acceptation ≥ 0,8 pour `personal_status`, et ratio de l'âge ≥ 0,8 ou écart justifié par
   écrit.
5. **Canary** à 10, 50 puis 100 %, sans modifier la limite de PSI. Un échec du seul garde-fou
   « scores » est attendu, puisque la référence est v12. Il ne peut être levé que par une dérogation
   écrite dans la PR et approuvée par le relecteur ; tous les autres garde-fous doivent passer. Retour
   arrière : image `2.1.18`.
6. **Après la promotion**, déplacer `@champion`, retirer v12 et refaire cette Model Card.

Si le candidat de l'étape 3 ne remplit pas les critères, v13 est la solution de repli, avec la même
procédure et un écart d'âge à justifier.

## 10. Sécurité de la chaîne

- **Image durcie** (Trivy 0.75.0, scan du 2026-12-25) : 64 → **20 findings HIGH**, soit 21 → 17 CVE
  distinctes ; aucune CRITICAL. Python 3.12, utilisateur 65532, sans shell. Cette image n'est pas
  celle qui sert la prod (`2.1.18`).
- **CVE-2025-47273 (`setuptools`) : plus signalée.** Le paquet installé (84.2.1) n'était pas concerné :
  Trivy lisait la version 70.3.0 dans la liste des composants embarqués de `pip`. `pip` a été retiré de
  l'environnement de l'API, qui n'en a pas besoin. L'image de base garde sa propre copie de `pip`, que
  Trivy ne signale pas.
- **Risque restant** : 20 findings système (SQLite, Expat, ncurses, libuuid, glibc). Trivy
  n'indique aucun correctif disponible à cette date.
- **ModelScan** : pickle piégé détecté (`posix.system`, CRITICAL). Le modèle ONNX est **ignoré** par
  l'outil : l'absence d'alerte n'est pas une analyse. Le fichier skops du Registry ne demande que
  `numpy.dtype` hors de la liste de confiance.
- **RBAC** : le ServiceAccount `scoring-sa` existe sur le cluster, sans jeton monté, avec un seul
  droit : lire le Secret `s3-credentials` de son namespace. L'API de prod ne l'utilisera qu'après la
  fusion de la PR du lab.
- **Secrets** : `s3-credentials` est recopié depuis le namespace `storage` (coffre simulé) par External
  Secrets Operator. Aucune valeur secrète n'est dans Git. Supprimée, la copie a été recréée à
  l'identique.

## 11. Cadre réglementaire

- **AI Act** (règlement (UE) 2024/1689) : utilisé pour de vrais crédits, ce système serait
  **à haut risque** (annexe III, point 5 b). L'application de ces obligations est reportée au 2 décembre 2027
  par le règlement (UE) 2026/1744. En usage pédagogique, il n'est pas mis sur le marché.
- **RGPD, article 22** : une décision de crédit entièrement automatisée est encadrée ; la personne
  peut demander une intervention humaine et contester. Les motifs de
  `reports/explanations_local.md` ne sont qu'un brouillon de cette explication.
- Détail et sources : `reports/compliance-ai-act.md` (étape 9).
