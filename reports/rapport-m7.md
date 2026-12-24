# Rapport — Lab 7 : monitoring du modèle de scoring

Pilote : Khalil Kacem. Relecture : Akram Nemri. Démo du 24 décembre 2026, heures locales (UTC+1).

## 1. Architecture déployée

```text
                         Git (main) ──► Argo CD ──► InferenceService scoring-model
                                                    (révisions Knative stable / canary)
                                                         │ /metrics        │ logs JSON
                                                         ▼                 ▼
                              PodMonitor ──► Prometheus            Alloy ──► Loki
                                              ▲   │   │                       │
                       Pushgateway ───────────┘   │   └──► Grafana ◄──────────┤
                            ▲                     ▼                           │
                            │               Alertmanager ──► webhook.site     │
                            │                (AlertmanagerConfig, Secret)     │
                            └── CronJob scoring-drift (Evidently, PSI) ◄──────┘
                                     │        ▲
                                     │        └── train.csv versionné par DVC (référence)
                                     └─► webhook CT (Lab 6) ──► Kubeflow ──► gate ──► Git
```

- **Prometheus** lit `/metrics` de chaque pod désigné par le PodMonitor. Le label `revision`
  permet de comparer la version stable et le canary.
- **Le job de drift** compare les 5 000 dernières demandes au plus (60 minutes, lues dans Loki)
  aux 800 lignes d'entraînement. Il se termine avant de pouvoir être scrapé : il dépose donc ses
  résultats dans le Pushgateway.
- **Alertmanager** envoie les alertes vers webhook.site ; l'adresse est dans un Secret Kubernetes.
- **Le CronJob ne lance pas lui-même le ré-entraînement** : pendant la démo, nous avons relancé le
  calcul depuis le poste avec l'adresse du webhook CT.

Adaptations :

- l'image de Grafana est fixée à `13.2.3`, car l'image par défaut du chart ne contient pas la commande
  `test` utilisée par `make check-m7` ;
- la limite mémoire de Grafana passe de 384 à 768 Mio : le pod était tué (`OOMKilled`) au chargement du
  dashboard ;
- webhook.site doit répondre `ok`, comme Slack. Sans cela, Alertmanager compte chaque envoi comme un
  échec et n'envoie jamais le message `[RESOLVED]`.

## 2. Instrumentation et dashboard

| Métrique | Type | Labels | Question |
|---|---|---|---|
| `ml_predictions_total` | Counter | `model`, `version`, `outcome` | Combien de décisions, et quelle part de refus ? |
| `ml_prediction_score` | Histogram | `le` | La distribution des scores change-t-elle ? |
| `ml_inference_latency_seconds` | Histogram | `le` | Le P95 respecte-t-il les 200 ms ? |
| `ml_predictions_by_group_total` | Counter | `attribute`, `group`, `outcome` | Un groupe est-il plus refusé qu'un autre ? |
| `http_requests_total` | Counter | `method`, `handler`, `code` | Quel trafic, et quelle part d'erreurs 5xx ? |
| `ml_model_info` | Info | `model_version`, `api_version`, `threshold` | Quel modèle répond, avec quel seuil ? |

S'y ajoutent les métriques du job de drift : `ml_drift_score` (une série par variable),
`ml_drift_detected` et `ml_drift_share`.

| Mesure | Trafic normal | Pendant le drift |
|---|---|---|
| Demandes envoyées | 19 097 | 23 832 |
| Requêtes en erreur | 0 | 0 |
| Taux de refus (5 min) | 57,9 % | 65,1 % |
| Variables en dérive | 0 / 20 | 2 / 20 |

Le P95 en charge normale était de 4,8 ms.

**Captures du dashboard `scoring-overview` :**

Les six panneaux principaux, capturés un par un dans Grafana puis assemblés. Le service reste
identique dans les deux cas (P95 et taux de succès) ; seuls les panneaux du modèle et du drift changent.

![Trafic normal, 20 h 15 à 20 h 30](m7/img/lab7-normal-modele.png)

![Pendant le drift, 20 h 31 à 20 h 51](m7/img/lab7-drift-modele.png)

## 3. Alertes

| Alerte | Condition (PromQL, simplifiée) | Sévérité | Runbook |
|---|---|---|---|
| `ScoringHighLatency` | `scoring:latency_p95:5m > 0.2` pendant 5 min | warning | `runbooks.md#scoringhighlatency` |
| `ScoringErrorBudgetBurn` | erreurs 1 h et 5 min `> 14.4 * 0.005`, ou 6 h et 30 min `> 6 * 0.005`, pendant 2 min | critical | `runbooks.md#scoringerrorbudgetburn` |
| `ScoringDataDrift` | `(ml_drift_detected == 1) * on (model) group_left () ml_drift_share` pendant 5 min | warning | `runbooks.md#scoringdatadrift` |
| `ScoringPositiveRateShift` | `abs(taux de refus 5 min - taux 6 h) > 0.10` avec du trafic, pendant 5 min | warning | `runbooks.md#scoringpositiverateshift` |
| `ScoringNoReplicaAvailable` | `(sum(réplicas disponibles) or vector(0)) < 1` pendant 2 min | critical | `runbooks.md#scoringnoreplicaavailable` |
| `ScoringDriftJobStale` | `time() - max(push_time_seconds) > 2700` pendant 5 min | warning | `runbooks.md#scoringdriftjobstale` |

**Pourquoi une alerte de burn rate ?** Notre SLO accepte 0,5 % d'erreurs sur 30 jours. Un seuil
brut sonne pour un pic de quelques secondes sans conséquence, ou reste muet devant un petit taux
d'erreur qui dure et finit par épuiser le budget. Le burn rate mesure la vitesse à laquelle ce
budget est consommé : à 14,4, le budget du mois est épuisé en 2 jours. La fenêtre longue confirme
que le problème est réel, la fenêtre courte qu'il est toujours en cours.

## 4. Démo drift → alerte → ré-entraînement

Déformation appliquée : `age` × 0,6 et `credit_amount` × 2,5.

| Horodatage | Événement |
|---|---|
| 20:14:03 à 20:30:24 | Trafic normal : 19 097 demandes, 0 erreur, 57,5 % de refus |
| 20:31:06 | Job de drift avant la démo : 0 variable sur 20 en dérive |
| 20:31:07 | **Début du trafic dérivé** |
| 20:36:59 | Job de drift : 2 variables sur 20, PSI de 4,164 pour `age` et 1,430 pour `credit_amount` (seuil 0,25) |
| 20:37:45 | `ScoringDataDrift` observée en `Pending` pour les deux variables |
| 20:42:40 | **`ScoringDataDrift` en `Firing`, notification reçue sur webhook.site** |
| 20:51:45 | Fin du trafic dérivé |
| 20:53:56 | Calcul relancé avec le webhook CT : réponse `202`, run KFP `172ac4aa-55e0-4214-b7f6-457e142ea4fb` |
| 20:58:34 | Gate passée, commit du modèle v13 (`86838ee`) |
| 21:01:05 | Image `2.1.19` déployée en staging par la CI |
| 21:04:50 | v13 constatée en prod, avec 10 % du trafic |

**Délai entre le début du drift et la notification : 11 min 33 s.**

Trois constats :

1. **Le service semblait parfaitement sain pendant le drift** : pas d'erreur HTTP, alors que la
   population des demandeurs avait changé.
2. **`ScoringPositiveRateShift` ne s'est pas déclenchée.** Le taux de refus a augmenté d'environ
   7 points, sous le seuil de 10. Seule la surveillance des variables d'entrée a vu le problème.
3. **Le ré-entraînement n'a pas corrigé le drift.** Le job n'a transmis aucune nouvelle donnée : v13
   a été entraîné sur les données d'origine. Il faudrait connaître les remboursements réels des
   nouveaux demandeurs pour apprendre de cette population.

## 5. Analyse du canary

### Canary 1 : le nouveau modèle v13

Stable : `scoring-model-predictor-00037` (image `2.1.18`, v12). Canary :
`scoring-model-predictor-00038` (image `2.1.19`, v13), 10 % du trafic.

| Garde-fou | Statut | Détail |
|---|---|---|
| observabilité | PASS | métriques du canary scrapées |
| volume | PASS | stable 3 080 / canary 356 requêtes |
| erreurs | PASS | 0,00 % des deux côtés |
| latence | PASS | P95 de 4,8 ms des deux côtés |
| scores | **FAIL** | PSI de 0,409 (max 0,25) |
| décisions | PASS | 61,6 % contre 58,1 % de refus (écart de +3,4 points, max ± 10) |

**Décision : ROLLBACK** (commit `dc1633f`). Détail : `reports/m7/canary-analysis-v13.md`.

Nous avons vérifié ce refus en notant les 200 mêmes lignes de `test.csv` avec les deux modèles :

| | v12 | v13 |
|---|---|---|
| Données d'entraînement | lot dérivé du Lab 6 | données d'origine |
| ROC AUC | 0,8007 | 0,8094 |
| Taux de refus | 57,5 % | 63,0 % |

- L'écart est réel : jusqu'à 0,26 de différence de score pour une même demande.
- Le garde-fou signale un modèle **différent**, pas un modèle **moins bon** : v13 est ici légèrement
  meilleur, sur un petit jeu de test.
- Le PSI est amplifié par le faible volume : plus de la moitié (0,246) vient de la seule tranche de
  scores 0,90 à 0,95, vide côté stable.
- MLflow affiche 0,8094 pour les deux modèles. v12 a probablement été évalué sur le jeu de test tiré
  de son propre lot dérivé : ces deux valeurs ne sont pas comparables.

Le rollback Git a réussi, mais le retour de l'alias `@champion` à v12 a d'abord échoué, car
`MLFLOW_TRACKING_URI` n'était pas chargée. Il a été refait juste après avec la fonction de
`pipelines/gitops.py`.

### Canary 2 : une version volontairement défectueuse

Image `2.0.0` du Lab 5, sans `/metrics`, à 10 % du trafic (`c995c28`).

| Garde-fou | Statut | Détail |
|---|---|---|
| observabilité | **FAIL** | canary non scrapé (`up=0`) |
| volume, erreurs, latence, scores, décisions | WAIT | aucune mesure disponible |

**Décision : ROLLBACK** (commit `2da758f`). Aucune des 4 196 demandes envoyées n'a échoué : le taux
d'erreur seul n'aurait rien vu. Une version qu'on ne peut pas mesurer ne doit pas être promue.
Détail : `reports/m7/canary-analysis.md`.

### État final

Commande appliquée pour les deux analyses :
`python monitoring/canary_analysis.py --apply --push`.

L'énoncé redéploie ensuite la version de staging, mais c'était v13, que l'analyse venait de refuser.
Nous avons donc redéployé explicitement `2.1.18` à 100 % (`0341514`) :

```text
NAME            READY   PREV   LATEST   LATESTREADYREVISION
scoring-model   True           100      scoring-model-predictor-00040
```

Contrôle : 100 requêtes sur 100 servies par `2.1.18` (v12), application Argo CD `Synced` / `Healthy`.

**Limite :** la promotion par paliers (10 → 50 → 100 %) n'a pas été démontrée avec l'analyse, puisque
v13 a été refusé dès 10 %. Staging et `packaging/model` contiennent encore v13.

## 6. Améliorations à prévoir

1. **Labels réels retardés** : enregistrer les remboursements constatés pour mesurer la vraie
   performance en production et ré-entraîner sur la nouvelle population.
2. **Gate plus fiable** : évaluer le candidat et le champion sur le même jeu de test, au moment de la
   comparaison.
3. **Canary plus long** : attendre bien plus de 350 demandes, et regrouper les tranches de scores
   presque vides avant de calculer le PSI.
4. **Alerte sur le taux de refus** : comparer à une référence fixe. La fenêtre de 6 heures absorbe peu
   à peu le drift, et l'écart diminue alors que le problème continue.
5. **Alertes sur l'absence de données** : `ScoringNoReplicaAvailable` a sonné alors que le pod
   existait, parce que `kube-state-metrics` était arrêté et que la règle remplace l'absence de
   données par 0. À l'inverse, d'autres alertes restent muettes quand leurs métriques disparaissent.
6. **Stockage persistant** pour Prometheus et Loki : chaque redémarrage du cluster a effacé
   l'historique.
