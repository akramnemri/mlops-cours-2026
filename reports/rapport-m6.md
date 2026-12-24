# Rapport — Lab 6 : CI/CD/CT de bout en bout

Binôme : Akram Nemri (pilote) et Khalil Kacem (copilote, relecture des PR #10 à #12) · Fork :
`akramnemri/mlops-cours-2026` · Dataset : `german-credit` · Image en prod à la fin du lab :
`ghcr.io/akramnemri/mlops-cours-2026/scoring-api:2.1.9` · `@champion` : v12

Mesures des 23 et 24 décembre 2026, sur le PC d'Akram : WSL2 (4 processeurs, 12 Go) + Docker
Desktop au lieu de la VM du cours, cluster kind `mlops-lab` à 3 nœuds. Heures en UTC (heure
locale − 1 h).

## 1. Architecture

```mermaid
flowchart LR
  dev[Développeur] -->|PR relue, fusion| git[(Git : main)]
  git -->|déclenche| ci[GitHub Actions]
  ci -->|pousse l'image| ghcr[(GHCR)]
  ci -->|commit : tag de staging| git
  argo[Argo CD] -->|lit toutes les 60 s| git
  argo -->|applique| kserve[KServe : staging et prod]
  kserve -->|tire l'image| ghcr
  evid[Evidently] -->|événement de dérive| hook[Webhook CT]
  hook -->|lance le run| kfp[KFP : ct-pipeline]
  kfp -->|modèle, alias champion| mlflow[(MLflow)]
  hook -->|export du champion| mlflow
  hook -->|commits : modèle, canary, promotion| git
```

| Flux | Sens | Remarque |
|---|---|---|
| GitHub Actions → GHCR, Git | pousse | avec le `GITHUB_TOKEN` du job, sans aucun accès au cluster |
| Argo CD ← Git | tire | GitHub ne peut pas joindre un cluster kind : c'est le cluster qui lit |
| Nœuds kind ← GHCR | tire | package public, donc sans identifiant |
| Evidently → webhook → KFP | pousse | en local ; le webhook exige un jeton |
| KFP → MLflow | pousse | le pipeline ne touche jamais au cluster de serving |
| Webhook → Git | pousse | seul chemin d'un modèle vers la prod |

Les trois chaînes ne communiquent que par Git. Le code passe par une PR relue ; les outils
(`deploy-staging`, `pipelines/gitops.py`, bot du CT) sont les seuls à pousser directement sur
`main`.

## 2. Temps du cycle

Démo de l'étape 9 : dérive simulée, puis aucune action humaine.

| Étape | Début | Fin | Durée |
|---|---|---|---|
| Dérive détectée → run KFP lancé | 23:32:57 | 23:33:15 | 18 s |
| Pipeline CT (ingest → gate) | 23:33:15 | 23:39:17 | 6 min 02 s |
| Export et commit du modèle | 23:39:17 | 23:39:31 | 14 s |
| Commit du modèle → image publiée (CI) | 23:39:31 | 23:41:34 | 2 min 03 s |
| Image publiée → staging servi | 23:41:34 | 23:42:27 | 53 s |
| Canary 10 % → promotion 100 % | 23:42:27 | 23:45:27 | 3 min 00 s |
| **Cycle complet** | 23:32:57 | 23:45:27 | **12 min 30 s** |

**Quelle étape domine ?** Le pipeline CT, avec 48 % du temps. Le calcul n'est pas en cause : au
premier ré-entraînement (étape 7, 7 min 15 s au total), l'étape `train-model` n'a pris que 22 s.
L'essentiel va au démarrage des pods, un ou deux par étape. Pour raccourcir : regrouper les
petites étapes et disposer de plus de processeurs. Côté CD, un webhook GitHub → Argo CD
supprimerait l'attente de la réconciliation (60 s), impossible ici sur un cluster local.

Pour comparaison, un déploiement de code seul (fusion de la PR #11) a mis 2 min 58 s entre la
fusion et staging prêt.

## 3. Gates et décisions

**Gate de données (Lab 3).** L'énoncé propose une dérive × 2. Notre contrat la refuse : 98,6 % des
durées et 98,2 % des âges sont dans les bornes, pour 99 % exigés. Nous avons donc utilisé × 1,75,
qui passe les 67 contrôles, plutôt que d'assouplir les règles. Une dérive se ré-apprend ; des
valeurs impossibles (un client de 150 ans) doivent être bloquées.

**Gate de promotion** (`promotion-gate`, les deux modèles sur les mêmes données récentes) :

| Ré-entraînement | Modèle | roc_auc | Coût métier | Décision |
|---|---|---|---|---|
| Étape 7 (× 1,5) | challenger v11 | 0.8094 | 108 | promu |
| | champion v10 | 0.8050 | 124 | remplacé |
| Étape 9 (× 1,75) | challenger v12 | 0.8094 | 108 | promu |
| | champion v11 | 0.8101 | 113 | remplacé |

Dans le second cas, le ROC AUC du nouveau modèle est légèrement **plus bas**. Il est promu quand
même : la gate exige un ROC AUC ≥ 0,70 et un coût métier qui ne dépasse pas celui du champion,
pas une amélioration des deux.

**Canary.**

| Version | Pilotage | Mesure à 10 % | Décision |
|---|---|---|---|
| 2.1.8 (v11) | commandes `gitops` | 179 / 21 sur 200 requêtes, 50 prédictions valides | promue |
| 2.1.9 (v12) | bot | 50 prédictions valides (analyse naïve) | promue |

Après chaque promotion, 200 requêtes sur 200 sont servies par la nouvelle version.

## 4. Points d'attention

- **Webhook.** Il exige un jeton (401 sans jeton, vérifié), n'écoute que sur `127.0.0.1`, et limite
  les ré-entraînements : un seul à la fois, 10 minutes entre deux.
- **Secrets.** `CT_WEBHOOK_TOKEN` vit dans `.env`, ignoré par Git. La CI utilise le `GITHUB_TOKEN`
  temporaire, avec des droits fixés job par job. Le bot, lui, pousse avec la clé SSH d'Akram, donc
  avec tous ses droits sur le dépôt : c'est trop large.
- **« Promue » ne veut pas dire « servie ».** Le bot annonce la promotion dès que le commit est
  poussé, 1 min 49 s avant qu'elle soit effective dans la démo. À l'étape 8, l'écart a dépassé une
  heure : Argo CD ne résolvait plus `github.com`, puis Docker Desktop s'est arrêté. La prod est
  restée à 90/10 tant que le cluster tournait. Il faut vérifier la version réellement servie.
- **Analyse du canary trop faible.** Elle envoie 50 fois la même requête synthétique et contrôle
  seulement que les réponses sont valides, pas qu'elles sont bonnes.
- **Étiquettes fausses.** La gate juge les deux modèles avec les étiquettes du lot récent. Si elles
  contiennent une erreur systématique, elle peut promouvoir un mauvais modèle. Pour du crédit
  (haut risque au sens de l'AI Act), une validation humaine s'impose avant la promotion.
- **Retour arrière.** Trafic : `gitops rollback` remet le canary à 0 et rend l'alias `@champion` à la
  version précédente (`previous_champion`). Nous ne l'avons pas testé pendant ce lab.
- **Modifications manuelles.** Un `kubectl patch` du canary à 50 % a été annulé par Argo CD
  (selfHeal) en 2 s environ.
- **Manifests non testés par la CI.** `k8s/**` est hors des `paths` pour éviter une boucle de
  déploiement. Une PR qui ne touche que ces fichiers ne lance donc aucun test.
- **Capacité du poste.** Au redémarrage de Docker avec Kubeflow actif, `etcd` a expiré et plusieurs
  contrôleurs ont redémarré en boucle. Mettre Kubeflow en pause a rétabli le cluster en 2 min
  environ ; le relancer par petits groupes évite le problème.

## 5. Différences avec la prod

| Ici | En production |
|---|---|
| Webhook et bot sur un PC, avec la clé d'Akram | Service dans le cluster, avec une GitHub App limitée au dépôt |
| Le bot pousse sur `main` | Le bot ouvre une PR, avec le rapport de la gate et une approbation humaine |
| Jeton dans `.env` | Gestionnaire de secrets, avec rotation |
| Staging et prod sur le même cluster | Clusters ou comptes séparés, avec des droits distincts |
| Dérive simulée, étiquettes déjà connues | Données réelles, étiquettes disponibles des mois plus tard |
| Canary de 10 %, 50 requêtes identiques | Paliers progressifs, décision sur la latence, les erreurs et les métriques métier |
| Un seul nœud de contrôle, sur un PC | Haute disponibilité, sauvegardes, plan de reprise |
| Historique Git comme seul audit | Journal d'audit, alertes si un déploiement n'est pas appliqué |

## 6. Captures d'écran

**Run CT dans KFP**, les 7 étapes réussies :

![Graphe du run ct-pipeline, toutes les étapes en vert](m6/kfp-run.png)

**Rapport de la gate de promotion**, version 12 promue :

![Rapport de promotion-gate dans KFP : version 12 promue](m6/kfp-gate.png)

**Onglet Actions.** Le run 9 publie l'image de la démo. Le run 11, en rouge, est voulu : c'est la
preuve de la mission (`mission-m6.md`).

![Liste des runs du workflow CI scoring](m6/actions.png)

**Canary.** Le commit du bot passe la prod à 10 % de 2.1.9. Le contrôle rouge à côté du commit est
celui de SonarCloud, déjà rouge sur `main` ; la CI ne se lance pas pour `k8s/**` (section 4).

![Commit gitops(prod) : canaryTrafficPercent 100 vers 10, image 2.1.8 vers 2.1.9](m6/canary-commit.png)

**Applications Argo CD**, après la démo :

![Argo CD : scoring-prod et scoring-staging Healthy et Synced](m6/argocd.png)

```text
scoring-prod      Synced   Healthy
scoring-staging   Synced   Healthy
```

`kubectl get isvc -n scoring` pendant le canary de 2.1.9 (colonnes réduites) :

```text
NAME            READY   PREV   LATEST   PREVROLLEDOUTREVISION           LATESTREADYREVISION
scoring-model   True    90     10       scoring-model-predictor-00035   scoring-model-predictor-00036
```

Commits du cycle, sans intervention humaine :

```text
23:39:31 akramnemri          | ct: scoring-model v12 (run KFP 0152a05b, drift_share=0.15)
23:41:34 github-actions[bot] | gitops(staging): ghcr.io/akramnemri/mlops-cours-2026/scoring-api:2.1.9 [4b90965]
23:42:27 akramnemri          | gitops(prod): canary 10% 2.1.9
23:43:38 akramnemri          | gitops(prod): promote 100% 2.1.9
```
