# Rapport — Lab 5 : serving avec KServe

Binôme : Khalil Kacem (pilote) et Akram Nemri (copilote, relecture) · Dataset : `german-credit` ·
Modèle : `scoring-model` v10 (champion) · Seuil de décision servi : 0.3182

Mesures du 2026-12-14, sur le PC d'Akram : WSL2 (4 processeurs, 12 Go) + Docker Desktop au lieu de
la VM du cours ; cluster kind `mlops-lab` à 3 nœuds, Kubeflow en pause, Airflow arrêté. Locust
tourne sur la même machine que le cluster.

## 1. Résumé

L'image FastAPI + ONNX Runtime du Lab 4 (`localhost:5001/scoring-api`) est servie par KServe 0.21
en mode **Knative** : InferenceService `scoring-model` dans le namespace `scoring`, appelé par la
passerelle Kourier sur `http://localhost:30080` avec l'en-tête
`Host: scoring-model-predictor.scoring.example.com`. L'autoscaler KPA vise 200 requêtes/s par pod
(`scaleMetric: rps`), de 0 à 5 pods. En fin de lab, la v2.0.0 (route `/version`, même modèle v10,
même seuil) a été déployée en canary 90/10 puis promue à 100 % ; la révision 1.0.0 (`00002`) reste
disponible pour un retour arrière.

Installation (`make kserve`) conforme : Knative, Kourier (`80:30080/TCP`), cert-manager, contrôleur
KServe 2/2, metrics-server. 16 CRD `serving.kserve.io` au lieu des 12 annoncées : les 4 en plus
(`kernelcache*`, `localmodel*` …) servent au cache de modèles de KServe 0.21, inutilisé ici.
Seuil servi (`/metadata`) = `decision_threshold` du champion MLflow : `10 0.3182` des deux côtés.

## 2. Benchmark de latence

Sortie de `uv run python serving/locust_report.py` (requêtes `/predict` seulement) :

| Run | Requêtes | RPS | P50 (ms) | P95 (ms) | P99 (ms) | Erreurs (%) |
|---|---|---|---|---|---|---|
| run_100 | 55406 | 493.3 | 6 | 34 | 100 | 0.00 |
| run_500 | 186899 | 1050.2 | 240 | 480 | 670 | 0.01 |
| run_1000 | 183736 | 1041.8 | 650 | 1300 | 1800 | 0.07 |

Point de saturation : **≈ 1 050 requêtes/s**, atteint dès 500 utilisateurs. De 500 à 1 000
utilisateurs, le débit ne monte plus (1 050 → 1 042 req/s) alors que la latence est multipliée par
≈ 2,7 (P50 240 → 650 ms, P99 670 → 1 800 ms) : les requêtes font la queue. Les erreurs sont des
`502 Bad Gateway` renvoyées par la passerelle (22 au run 500, 133 au run 1000), un taux qui reste
faible (< 0,1 %). Au run 100, le service n'est pas saturé : ≈ 490 req/s pour ≈ 490 attendues
(100 utilisateurs × 1 / 0,2 s), P99 = 100 ms.

## 3. Scale-up observé

Échantillonnage `kubectl get kpa` + `kubectl top pods` toutes les 2 s pendant les runs.

| Run | Pods (max observé) | CPU moyen par pod | Temps pour atteindre ce nombre de pods |
|---|---|---|---|
| run_100 | 5 | ≈ 230 m (0,23 CPU) | 4 pods prêts en 20 s, 5 en 46 s (départ : 1 pod) |
| run_500 | 5 (= `maxReplicas`) | ≈ 370 m | déjà à 5 pods (enchaîné après le run 100) |
| run_1000 | 5 (= `maxReplicas`) | ≈ 355 m | déjà à 5 pods, plafond tout le run |

Lecture : au run 100, ≈ 490 req/s pour une cible effective de 140 req/s par pod (70 % de 200)
demandent 3,5 pods ; le KPA est monté à 4, puis à 5. Aux runs 500 et 1000, le service est au
plafond de 5 pods. Mais chaque pod n'utilise qu'environ 0,35 CPU sur sa limite de 1 CPU, alors que
la charge de la machine WSL monte à ≈ 32 (load average) sur 4 processeurs : **le goulot est le CPU
de la machine**, partagé entre les nœuds kind, la passerelle Kourier, les `queue-proxy` et Locust
lui-même, et non la limite CPU des pods ni le modèle (0,07 ms d'inférence ONNX au Lab 4).

Scale-to-zero : 0 pod **91 s** après le dernier appel (fenêtre de 60 s + délai de réduction de
30 s), puis le KPA affiche `NoTraffic`. Démarrage à froid (`curl -w`) : **2,16 s** pour le premier
`/health` (le pod est créé pendant que l'activator retient la requête), **0,003 s** pour le second.

## 4. Analyse canary

- Répartition observée sur 200 requêtes `/metadata` : **183 × 1.0.0 / 17 × 2.0.0**.
- Le split est cohérent avec 90/10 : chaque requête est un tirage indépendant, donc le nombre de
  réponses v2 suit une loi binomiale B(200 ; 0,1), d'espérance 20 et d'écart-type
  √(200 × 0,1 × 0,9) ≈ 4,2. 17 est à 0,7 écart-type de 20, bien dans l'intervalle attendu
  (≈ 12 à 28). Les adresses dédiées du tag routing répondent comme prévu :
  `latest-…` → `{"version":"2.0.0","model_version":"10"}`, `prev-…` → `"api_version":"1.0.0"`.
- Décision : **promotion** (`canaryTrafficPercent: 100`), puis 50 réponses sur 50 en 2.0.0. La v2 ne
  change que l'API (route `/version`, version lue dans l'image) : même graphe ONNX v10 et même
  seuil 0,3182, donc mêmes décisions ; aucune erreur pendant le canary. Retour arrière possible par
  `canaryTrafficPercent: 0` tant que la révision `00002` existe.

## 5. Points d'amélioration

- **Générer la charge depuis une autre machine.** Locust partage les 4 processeurs de WSL avec le
  cluster : le RPS max mesuré (≈ 1 050) est celui de la machine entière, pas du service. Mesure qui
  le prouverait : rejouer les 3 runs depuis un autre poste et comparer RPS et P95 ; le `load average`
  de la machine du cluster doit rester sous le nombre de processeurs.
- **`minReplicas: 1` aux heures ouvrées.** Le démarrage à froid (2,2 s ici, davantage avec un modèle
  plus lourd) est payé par le premier client après une période calme. Mesure : `curl -w` sur le
  premier appel après 5 min d'inactivité, avec `minReplicas` 0 puis 1, contre le coût d'un pod
  permanent (0,2 CPU et 256 Mi réservés).
- **Canary automatisé.** Ici, la décision et le `kubectl patch` sont manuels et l'état du cluster
  s'éloigne de Git. Une progression 10 → 50 → 100 % conditionnée au taux d'erreur et au P95 de la
  nouvelle révision, avec retour arrière automatique, rendrait la promotion traçable. Mesure : un
  canary volontairement défaillant (image qui renvoie des 500) doit être annulé sans intervention.

## 6. (Optionnel) Comparatif des serveurs et bonus batch

Non réalisé : l'image Triton (≈ 15 Go sur disque) n'a pas été téléchargée, faute de place sur la
machine, et le comparatif BentoML et le bonus batch n'ont pas été lancés.
