# Journal de bord du binôme

<!--
Mode d'emploi (à garder en tête du fichier) :
- Une entrée par séance (et par session de travail importante hors séance), la plus récente en bas.
- 3 à 5 lignes : qui a piloté, ce qui a été fait, ce qui a bloqué ou ce qui a été appris,
  la prochaine étape. Pas de roman : c'est un outil de pilotage, pas un rapport.
- Titre d'entrée au format exact « ## S<n> — AAAA-MM-JJ — <sujet> » (date réelle) :
  le pré-contrôle de rendu (make check-m10) compte les entrées datées.
- Liez les PR, issues et ADR (#12, docs/adr/0003-...). Les problèmes non résolus restent
  visibles : c'est précisément ce qui aide l'enseignant à vous débloquer.
-->

**Binôme :** @akramnemri · Khalil Kacem (collaborateur du repo, indisponible depuis le 2026-11-17)
**Repo :** https://github.com/akramnemri/mlops-cours-2026
**Dataset :** german-credit (fil rouge, `dataset.yaml` du cours, non modifié)
**Extensions :** à déclarer au plus tard en fin de S5

## S1 — 2026-11-16 — Lab 0 : setup

- **Pilote / copilote :** @akramnemri / — (travail seul ; Khalil rejoint le binôme le 2026-11-16)
- **Fait :** cluster kind `mlops-lab` + registry, SeaweedFS, MLflow, smoke tests MLflow et DVC ;
  `make check-m0` 19/19 ; PR #1 fusionnée.
- **Bloqué / appris :** pas de VM Vagrant (disque plein, Hyper-V requis par d'autres projets) :
  WSL2 Ubuntu + Docker Desktop. `aws-lab` adapté (`host.docker.internal:8333`, sans
  `--network host`).
- **Prochaine étape :** Lab 1 (versioning).

## S2 — 2026-11-17 — Labs 1 et 2 : versioning, pipelines KFP et Airflow

- **Pilote / copilote :** @akramnemri / — (Khalil indisponible : auto-relecture des PR #2 et #3)
- **Fait :** Lab 1 (stage DVC `download`, 22 runs MLflow, registry `@champion`, pipeline DVC,
  Feast) et Lab 2 (image projet, pipeline KFP 6 étapes, DAG Airflow, rapport comparatif) ;
  `make check-m1` 18/18 et `make check-m2` 18/18 sur `main`.
- **Bloqué / appris :** WSL passé à 12 Go ; KFP et Airflow ensemble saturent le plan de
  contrôle kind (kube-scheduler en CrashLoopBackOff) : un seul outil lourd à la fois.
- **Prochaine étape :** tag `j0`, signaler l'indisponibilité de Khalil à l'enseignant, puis Lab 3.

## S3 — 2026-11-23 — Lab 3 : gates de validation (GX, drift, modèle)

- **Pilote / copilote :** @akramnemri / — (Khalil indisponible)
- **Fait :** suite Great Expectations générée depuis `dataset.yaml` (67 expectations, `gx/`),
  gate `validate_data` avec rapport HTML, pipeline de test des données corrompues (bloqué à
  `validate-data`), `detect_drift` (KS/χ² + PSI, Evidently), `validate_model` (Evidently +
  8 tests comportementaux) ; images 1.1.0 et 1.2.0 ; `make check-m3` 20/20.
- **Bloqué / appris :** charger l'image (~1 Go) dans les 3 nœuds à la fois sature le disque
  (charge ~75) et coupe les port-forwards MLflow et KFP en plein run : attendre, puis `make pf`
  et `make kfp-ui`. Une p-value seule donne de fausses alertes de drift : il faut aussi le PSI.
- **Prochaine étape :** mission autonome du Lab 3.

## S4 — 2026-12-09 — Lab 3 : mission autonome et PR

- **Pilote / copilote :** @akramnemri / — (Khalil indisponible : auto-relecture de la PR #5)
- **Fait :** défaut trouvé : des âges remplis par 0 passaient le contrat (borne `[0, 131]`) ;
  section `business_rules` dans `dataset.yaml` (âge ≥ 18) transformée en expectations strictes,
  suite à 68 expectations ; compte rendu `reports/mission-m3.md` ; `make check-m3` 20/20 ;
  PR #5 ouverte.
- **Bloqué / appris :** une règle lue par `getattr` sur `DatasetConfig` était ignorée sans
  erreur (clé inconnue) : lire `cfg.raw`. Le cluster garde la suite à 67 expectations tant
  que l'image n'est pas reconstruite (1.3.0).
- **Prochaine étape :** fusion de la PR #5, déclaration de l'extension (fin de la séance du
  Module 4), Lab 4 (packaging).

## S5 — 2026-12-14 — Lab 5 : serving avec KServe

- **Pilote / copilote :** @khalil-kacem (sur le poste d'Akram) / @akramnemri (relecture de la PR #8)
- **Fait :** KServe 0.21 en mode Knative + Kourier (port 30080) ; ISVC `scoring-model` (seuil
  0,3182 = champion v10) ; autoscaling KPA sur le débit, scale-to-zero en 91 s, démarrage à froid
  2,16 s ; Locust 100/500/1000 users (saturation vers 1 050 req/s) ; canary 2.0.0 à 10 %
  (183/17 sur 200) puis promu ; `make check-m5` 14/14 ; extension `onnx-quantifie` déclarée
  (firaskhl/mlops-cours-2026#34).
- **Bloqué / appris :** les pods restent vers 0,35 CPU sur 1 alors que la machine est saturée
  (charge ≈ 32 sur 4 processeurs) : le goulot est la machine partagée avec Locust, pas les pods.
  Une PR a été ouverte par erreur sur le dépôt du cours (#35), fermée.
- **Prochaine étape :** mission autonome du Lab 5 (`reports/mission-m5.md`), puis relecture et
  fusion de la PR #8.

## S5 — 2026-12-22 — Lab 5 : mission autonome (hors séance)

- **Pilote / copilote :** @khalil-kacem (sur le poste d'Akram) / @akramnemri (relecture à venir)
- **Fait :** à 1 000 utilisateurs, P95 de 1 525 à 835 ms (−45 %) et débit +50 % avec 3 pods fixes,
  sans journal d'accès et sans l'activator sur le chemin ; 13 essais dans
  `reports/mission-m5.md`.
- **Bloqué / appris :** un run de 60 s peut tromper (`maxReplicas: 3` seul : −28 % en 60 s, −10 %
  en 3 min) : alterner avant / après et répéter. Sur une machine saturée, plus de pods n'aide pas.
- **Prochaine étape :** relecture de la PR **avant** fusion, puis Lab 6 (CI/CD).

## S6 — 2026-12-24 — Lab 6 : CI/CD/CT

- **Pilote / copilote :** @akramnemri / @khalil-kacem (relecture des PR #10, #11 et #12 avant fusion)
- **Fait :** CI GitHub Actions (tests, image GHCR, tag de staging par commit) ; Argo CD sur staging et
  prod ; ré-entraînement sur dérive (webhook, `ct-pipeline`, gate) ; canary puis promotion par
  commits ; démo automatique de la dérive à la prod en 12 min 30 s (2.1.9, modèle v12) ; rapport
  `reports/rapport-m6.md`.
- **Bloqué / appris :** la dérive × 2 de l'énoncé est refusée par notre contrat de données (× 1,75
  utilisé). Un commit poussé n'est pas un déploiement : une promotion a attendu plus d'une heure
  (DNS du cluster, puis arrêt de Docker). Relancer Kubeflow par petits groupes évite de saturer.
- **Mission :** un seuil de décision inversé passait la CI ; `tests/test_model_cost.py` le bloque
  (`reports/mission-m6.md`).
- **Prochaine étape :** fusion de la PR #13 (Khalil indisponible : auto-relecture), puis Lab 7.

## S7 — 2026-12-24 — Lab 7 : monitoring et observabilité

- **Pilote / copilote :** @khalil-kacem (sur le poste d'Akram) / @akramnemri (relecture de la PR #14
  avant fusion ; seconde PR à relire)
- **Fait :** API instrumentée, Prometheus, Grafana, Loki, Alertmanager et job de drift Evidently ;
  drift détecté et notifié en 11 min 33 s ; ré-entraînement (modèle v13), refusé par l'analyse du
  canary ; image 2.0.0 sans métriques refusée aussi ; prod sur 2.1.18 (v12) ; `make check-m7` 15/15 ;
  rapport `reports/rapport-m7.md`.
- **Bloqué / appris :** machine saturée avec Kubeflow et le monitoring ensemble (WSL réglé sur
  8 processeurs et 10 Go). Le garde-fou « scores » signale un modèle différent, pas un modèle moins
  bon. webhook.site doit répondre `ok`, sinon le message de résolution ne part jamais.
- **Mission :** une variable vide passe inaperçue (API en `200`, PSI normal) ; nouvelle métrique et
  alerte `ScoringMissingValues` (`reports/mission-m7.md`).
- **Prochaine étape :** relecture et fusion de la PR `lab/m7-observabilite` ; décider du sort de v13,
  encore présent en staging.

## S8 — 2026-12-25 — Lab 8 : gouvernance, sécurité et conformité

- **Pilote / copilote :** @akramnemri / @khalil-kacem (relecture de la PR #16 avant fusion)
- **Fait :** image durcie sans shell (64 → 20 findings HIGH) ; audit d'équité et SHAP de v12 ; Model
  Card et rapport AI Act / RGPD (« non prêt pour un usage réel ») ; prod sur `scoring-sa`, sans jeton ;
  secrets S3 synchronisés par External Secrets ; `make check-m8` 29/29.
- **Bloqué / appris :** v12 a été entraîné sur des données déformées (× 1,75) et reste champion ; son
  plan de remplacement est dans la Model Card. Nos premiers ratios d'équité étaient faussés par des
  groupes de 6 à 12 personnes. Monitoring mis en pause, faute de mémoire.
- **Mission :** `foreign_worker` change 28 décisions sur 200 ; 0 sans la colonne, mesuré hors ligne
  (`reports/mission-m8.md`).
- **Prochaine étape :** jalon `j2` ; compléter la fiche du jeu de données ; entraîner le candidat qui
  remplacera v12.
