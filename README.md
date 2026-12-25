# Scoring de crédit — binôme Akram Nemri & Khalil Kacem

Une chaîne MLOps complète qui note des demandes de crédit et propose un accord ou un refus : données
versionnées, entraînement, contrôles, déploiement par Git, surveillance et audit.

> [!WARNING]
> **Projet pédagogique : ne pas l'utiliser pour de vrais crédits.** Notre audit conclut que le système
> n'est pas prêt pour un usage réel ([rapport de conformité](reports/compliance-ai-act.md)).

## Organisation du binôme

Option A (repo commun) : https://github.com/akramnemri/mlops-cours-2026

- Nous alternons : l'un pilote le lab, l'autre relit la PR avant la fusion.
- Exceptions : Khalil a été indisponible du 2026-11-17 au 2026-12-09, puis pour la PR #13, donc sans
  relecture du partenaire sur ces PR. La PR #8 a été relue après sa fusion. Pour la PR #7, aucune relecture
  du partenaire n'est visible sur GitHub. Qui a piloté chaque séance : voir le [journal](docs/journal.md).
- Environnement : WSL2 Ubuntu 24.04 et Docker Desktop, au lieu de la VM Vagrant.

## Projet en ligne

**Pas encore déployé dans le cloud.** L'API tourne aujourd'hui dans un cluster Kubernetes local (kind).
L'URL publique, le fournisseur et la procédure de déploiement seront ajoutés ici avant le rendu final.

## Démarrage rapide

Prérequis : Docker, kind, kubectl, helm, [uv](https://docs.astral.sh/uv/) et 16 Go de RAM.

```bash
git clone git@github.com:akramnemri/mlops-cours-2026.git && cd mlops-cours-2026
cp .env.example .env && make up && make pf     # cluster, stockage S3, MLflow
uv sync && set -a && source .env && set +a     # environnement Python
uv run dvc repro && uv run dvc push            # données, entraînement, évaluation
```

Le même entraînement, avec ses contrôles, dans Kubeflow (à arrêter avant de lancer le monitoring : les deux
ensemble saturent un poste de 16 Go) :

```bash
make kfp && make pipeline-image && make kfp-ui
uv run python -m pipelines.scoring_pipeline   # écrit scoring_pipeline.yaml, à lancer sur localhost:8080
```

Le service en ligne demande trois briques de plus, puis les droits de l'API et la synchronisation des
secrets :

```bash
make kserve && make argocd && make external-secrets
kubectl --context kind-mlops-lab create namespace scoring
kubectl --context kind-mlops-lab apply -f k8s/rbac-scoring.yaml -f k8s/mlflow-creds-source.yaml
kubectl --context kind-mlops-lab apply -f k8s/argocd-app.yaml   # Argo CD déploie staging et prod
```

Exemple de prédiction :

```bash
uv run python packaging/sample_request.py > /tmp/request.json
curl -s http://localhost:30080/predict -H "Content-Type: application/json" \
    -H "Host: scoring-model-predictor.scoring.example.com" -d @/tmp/request.json
```

Le champ `probability` de la réponse est un **score**, pas un risque de défaut.

## Cas d'usage

Aider une banque à trier des demandes de crédit à la consommation. Accorder un crédit à un mauvais payeur
coûte 5 fois plus cher que refuser un bon payeur : c'est ce coût qui fixe le seuil de décision
([ADR-0001](docs/adr/0001-seuil-de-decision-par-le-cout.md)).

## Données

Statlog German Credit (UCI, CC BY 4.0) : 1 000 demandes de 1973 à 1975, 20 variables, 30 % de mauvais
payeurs. Le jeu est décrit par [`dataset.yaml`](dataset.yaml), versionné par DVC et contrôlé par 68 règles
Great Expectations. Biais et erreurs de codage connus : [dataset card](docs/dataset-card.md).

## Architecture

```mermaid
flowchart LR
  data[(DVC : données)] --> kfp[Kubeflow : entraînement et gates]
  kfp --> mlflow[(MLflow : modèles)]
  mlflow -->|export ONNX| git[(Git : main)]
  git --> ci[GitHub Actions : tests et image]
  ci --> ghcr[(GHCR)]
  ci -->|commit : tag de staging| git
  git --> argo[Argo CD]
  argo --> kserve[KServe : staging et prod]
  ghcr --> kserve
  kserve --> mon[Prometheus, Loki, Grafana]
  mon --> drift[Job de drift Evidently]
  drift -->|webhook| kfp
```

Un changement en production est toujours un commit. La procédure prévue pour une nouvelle version est un
canary à 10, 50 puis 100 %, contrôlé par six garde-fous. Avec cette analyse automatique, nous n'avons montré
que deux refus à 10 % (v13, puis une image 2.0.0 sans métriques), pas la montée complète.

- [ADR-0001](docs/adr/0001-seuil-de-decision-par-le-cout.md) : seuil fixé par le coût métier
- [ADR-0002](docs/adr/0002-servir-le-modele-en-onnx.md) : FastAPI et ONNX Runtime
- [ADR-0003](docs/adr/0003-garder-v12-apres-le-refus-de-v13.md) : garder v12 après le refus de v13

## Modèle et résultats

Régression logistique, version **v12**, en production dans l'image `2.1.18`. Mesures sur 200 demandes de
test, intervalles à 95 % :

| Mesure | v12 | Référence |
|---|---|---|
| ROC AUC | 0,80 [0,73 ; 0,87] | 0,5 au hasard |
| Coût métier | 109 [81 ; 139] | 140 si l'on refuse tout, 300 si l'on accepte tout |

**Limites principales :** v12 a été entraîné sur un lot déformé (trois variables multipliées par 1,75) et
doit être remplacé ; les ratios d'acceptation pour l'âge (0,75) et `personal_status` (0,59) sont sous notre
repère de 0,8. Détails et plan de remplacement : [Model Card](model-card/model-card.md).

## Extensions

| Extension | Responsable | État |
|---|---|---|
| `onnx-quantifie` : modèle ONNX quantifié en INT8 | @khalil-kacem | [Déclarée](https://github.com/firaskhl/mlops-cours-2026/issues/34), pas encore fusionnée |
| À choisir | @akramnemri | Pas encore déclarée |

## Équipe

| Membre | GitHub |
|---|---|
| Akram Nemri | [@akramnemri](https://github.com/akramnemri) (propriétaire du repo) |
| Khalil Kacem | [@khalil-kacem](https://github.com/khalil-kacem) |

## Livrables

- [Journal de bord](docs/journal.md) et [décisions d'architecture](docs/adr/README.md)
- [Dataset card](docs/dataset-card.md), [Model Card](model-card/model-card.md) et
  [rapport de conformité](reports/compliance-ai-act.md)
- Rapports et missions des labs : dossier [`reports/`](reports/)
- Rapport final et poster (`docs/rapport.pdf`, `docs/poster.pdf`) : à venir pour le rendu final

Les énoncés du cours restent dans [`labs/`](labs/README.md).
