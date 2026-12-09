# Rapport — Lab 4 : packaging du modèle

Binôme : Khalil Kacem (pilote) et Akram Nemri · Dataset : `german-credit` · Modèle : `scoring-model` v10
(run `b06c398fd4164a788f3cf946ff0a7a58`, `Pipeline: ColumnTransformer -> LogisticRegression`, seuil 0,318)

Poste : Windows 11 + WSL2 Ubuntu 24.04 + Docker Desktop (et non la VM du cours), i7-12650H,
12 Go de RAM pour WSL. Mesures du 2026-12-09.

## 1. Comparatif des tailles

| Image | Taille décompressée | Taille compressée | CVE HIGH + CRITICAL |
|---|---|---|---|
| `scoring-api:naive` | 1 629 Mo | 602 Mo | 488 (HIGH 482, CRITICAL 6) |
| `scoring-api:optimized` | **410 Mo** | **125 Mo** | **56** (HIGH 56, CRITICAL 0) |
| `scoring-api:bentoml` | 1 073 Mo | 366 Mo | 117 (HIGH 116, CRITICAL 1) |

Méthode de mesure : avec Docker Desktop (image store containerd), `docker images` additionne
les couches compressées et leur copie décompressée (optimized : 535 Mo = 125 + 410). Nous
comparons donc la **taille décompressée** (somme des couches de `docker history`), l'équivalent
du chiffre « ≈ 330 Mo » de l'énoncé, et donnons la taille compressée (`docker image inspect
.Size`), celle que mesure `make check-m4` et celle qui transite sur le réseau au `docker pull`.
CVE : Trivy 0.75.0, `--severity HIGH,CRITICAL`, base de vulnérabilités du 2026-12-09.

L'image optimisée est **4 fois plus petite** que la naïve (410 Mo contre 1 629 Mo), sous la
limite de 500 Mo, non-root (`uid=10001(ml)`), avec un `HEALTHCHECK` (`healthy`) et des labels
qui la relient au Registry MLflow (`mlflow.model_version: "10"`).

## 2. Comparatif des latences

`uv run python packaging/app/benchmark.py` : 1 000 appels par backend après 10 appels de chauffe,
Python 3.12, sur le poste ci-dessus (copie de `reports/benchmark.md`).

| Backend | P50 (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---|
| sklearn_pipeline | 4.282 | 7.303 | 9.367 |
| onnx_python | 0.083 | 0.197 | 0.332 |
| onnx_batch_100 | 0.363 | 0.644 | 1.237 |

Accélération ONNX vs scikit-learn (P50, 1 ligne) : **x51,7**. Un lot de 100 lignes ne coûte
que ≈ 4,4 fois une ligne seule.

Test de charge Locust (étape 5.2, image optimized, 100 utilisateurs, 30 s) : 13 394 requêtes,
0 échec, 467 req/s ; médiane 48 ms, P95 430 ms, P99 3,2 s.

ONNX prédit comme scikit-learn : écart maximal 8,73e-08 sur les 200 lignes de test, décisions
identiques à 100 % (`verify_onnx.py`). La variante BentoML renvoie la même probabilité
(0,50912535 pour la ligne d'exemple) puisqu'elle exécute le pipeline scikit-learn.

## 3. Interprétation

**Pourquoi l'image optimisée est-elle plus petite ?**
- **Base** : `python:3.12-slim` (≈ 130 Mo) au lieu de `python:3.12` complet, qui embarque
  compilateurs, en-têtes et outils Debian inutiles pour servir un modèle.
- **Multi-stage** : `pip` installe les dépendances dans un stage `builder` ; seul `/deps` est
  copié dans l'image finale, sans cache pip ni outils de build.
- **Dépendances** : l'image n'exécute que le graphe ONNX ; ni MLflow, ni scikit-learn, ni SciPy
  (c'est ce qui rend l'image BentoML deux fois et demie plus lourde que l'optimisée).
- **Contexte** : le `.dockerignore` en liste blanche ne laisse entrer que 8 fichiers. L'image
  naïve, elle, copie tout le repo (`.git`, `data/`… et `.env` avec les identifiants S3 : nous
  l'avons vérifié, elle ne doit jamais être poussée) et tourne en root.

**Pourquoi ONNX est-il plus rapide que scikit-learn ?**
Pour une seule ligne, le temps de scikit-learn est presque entièrement du **surcoût fixe** :
validation du DataFrame, sélection des colonnes par leur nom, un appel Python par
transformateur (imputation, standardisation, one-hot) puis la régression. ONNX Runtime exécute
le même calcul comme un seul graphe compilé en C++, sans repasser par Python entre les étapes.
Le calcul lui-même est minuscule (une régression logistique), d'où l'écart de x50. Sous charge,
la latence vue par le client ne vient plus du modèle (0,08 ms) mais de la **file d'attente** de
l'unique worker uvicorn : la P95 de Locust (430 ms) est plus de 2 000 fois la P95 du modèle.

**Que montrent les scans ?**
- **Trivy** : toutes les CVE trouvées sont dans les **paquets Debian** de l'image de base
  (openssl, util-linux, perl-base…), aucune dans nos dépendances Python. Le nombre suit donc la
  taille de la base : 488 pour `python:3.12`, 56 pour `slim`. Moins de paquets installés, c'est
  moins de surface d'attaque. Il reste 56 HIGH dans l'image optimisée : elles viennent de
  Debian et se corrigent en reconstruisant sur une base à jour, pas en changeant notre code.
- **ModelScan** : le pickle piégé est détecté (`CRITICAL: 1`, opérateur `system` de `posix`) :
  le charger aurait exécuté une commande. Le `model.pkl` sain passe. Le fichier ONNX est
  « No issues found », mais **ignoré** (skipped) : ModelScan ne le lit pas. Il est sûr par
  construction (graphe protobuf déclaratif, sans code), pas parce qu'il a été analysé. Le
  `model.skops` du Registry n'est pas un pickle non plus ; skops ne demande d'instancier qu'un
  type hors de sa liste de confiance, `numpy.dtype`, autorisé au Lab 1.
- Le modèle de l'image BentoML est un pickle (`bentoml.sklearn`, joblib) : c'est exactement le
  format que ModelScan montre dangereux s'il est d'origine non maîtrisée.

## 4. Choix recommandé

**`scoring-api:optimized` (FastAPI + ONNX Runtime)** pour la production :
- la plus petite (410 Mo, 125 Mo à tirer) donc la plus rapide à déployer et à démarrer ;
- la moins exposée (56 CVE, 0 CRITICAL), non-root, sans secret ;
- la plus rapide (x51 sur l'inférence) ;
- le modèle est un fichier ONNX, sans code exécutable au chargement, et l'image est immuable :
  un tag = une version du Registry (labels MLflow), revenir en arrière = redéployer l'image
  précédente ;
- son contrat (`/health`, `/metadata`, `/predict`, erreurs 422) est généré depuis
  `dataset.yaml`.

BentoML apporte du confort (batching adaptatif, conteneurisation en une commande) mais, ici,
au prix d'une image 2,6 fois plus lourde, de deux fois plus de CVE, d'un modèle en pickle et
d'un code d'erreur différent (400 au lieu de 422). L'image naïve est à proscrire (root, `.env`
embarqué, 488 CVE).

## 5. Pistes d'amélioration

- **Encaisser plus de trafic** : plusieurs workers uvicorn (`--workers 2..4`) ou plusieurs
  réplicas derrière un load balancer (Lab 5). Mesure : relancer le même test Locust (100
  utilisateurs, 30 s) et comparer req/s et P95 ; objectif P95 < 50 ms sans échec.
- **Réduire encore la surface d'attaque** : partir d'une base plus minimale (distroless ou
  Chainguard Python) et reconstruire régulièrement sur une base à jour. Mesure : `Total` de
  Trivy sur l'image (objectif 0 CRITICAL, HIGH en baisse) et taille décompressée, avec les
  mêmes prédictions sur `sample_request.py`.
- **Automatiser le packaging** : construire, scanner (Trivy + ModelScan) et pousser l'image en
  CI à chaque nouveau champion (Lab 6), avec un échec si une CVE CRITICAL apparaît. Mesure :
  temps entre la promotion d'un modèle et l'image disponible dans le registry, et nombre
  d'étapes manuelles (aujourd'hui : export, build, tag, push à la main).
