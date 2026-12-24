# Mission autonome — Lab 7 : une variable arrive vide et personne ne le voit

Binôme : Khalil Kacem (pilote) et Akram Nemri (copilote) · Mesures du 24 décembre 2026, heures
locales (UTC+1), modèle `scoring-model` v12, image `2.1.18`.

**Résultat : un client a envoyé 4 786 demandes sans la durée du crédit. L'API a toujours répondu
`200` et aucune alerte ne s'est déclenchée. Avec la nouvelle métrique, le même incident rejoué
déclenche une alerte en moins de 8 minutes, et elle se résout après la réparation.**

## 1. Le problème

L'API accepte `null` pour toute variable et le remplace en silence par la médiane (ou le mode). Si
un client n'envoie plus `duration`, le modèle décide sur une durée inventée.

Nous avons envoyé deux fois les 200 demandes de `test.csv`, avec puis sans `duration` :
**12 décisions changent, dont 11 crédits accordés qui deviennent des refus.**

**Pourquoi rien ne le voit :**

- **SLO** : les réponses sont des `200` ; une valeur vide n'est pas une erreur.
- **Drift** : le PSI compare les valeurs présentes et ignore les valeurs vides.
- **Taux de refus** : il bouge trop peu pour dépasser le seuil de 10 points.

## 2. La démarche

1. **Première idée, abandonnée : un modèle figé** qui rend toujours le même score. Le taux de refus
   passerait à 0 % ou 100 %, soit un écart de 58 ou 42 points : `ScoringPositiveRateShift` le verrait.
   Cet incident n'est donc pas silencieux.
2. **Simulation hors ligne** de chaque variable numérique vidée à 60 % ou à 100 %. À 60 %, aucune
   n'est signalée par le PSI. Nous avons choisi `duration`, celle qui décale le plus le taux de refus
   (+3,1 points).
3. **Découverte en chemin** : si une variable est vide à 100 %, Evidently lève une erreur et le job de
   drift s'arrête. Nous l'avons corrigé : la colonne vide est exclue du PSI, mais mesurée.
4. **Détection ajoutée**, sans toucher à l'API ni à la production :

| Élément | Fichier |
|---|---|
| `ml_feature_missing_ratio` et `ml_feature_missing_reference` | `monitoring/evidently-job/calc_drift.py` (image `1.1.0`) |
| Alerte `ScoringMissingValues` : plus de 5 points d'écart pendant 2 min | `monitoring/scoring-alerts.yaml` |
| Fiche « que faire » | `monitoring/runbooks.md#scoringmissingvalues` |
| Panneau « Valeurs vides par variable » | `monitoring/dashboards/scoring-overview.json` |
| Deux tests | `tests/test_monitoring.py` |

L'alerte n'a volontairement pas le label `ct_trigger` : ré-entraîner ne répare pas un client.

**Ce qui n'a pas marché :**

- Notre première requête de preuve a échoué (erreur dans notre script). Nous l'avons refaite sur
  l'historique de Prometheus, avec une requête de contrôle.
- Le message `[RESOLVED]` n'arrivait jamais. webhook.site affichait les messages mais ne répondait pas
  `ok` comme Slack : Alertmanager comptait ses 10 envois comme des échecs, renvoyait l'alerte toutes
  les 5 minutes et n'annonçait pas la résolution. Nous avons réglé la réponse de webhook.site sur `ok`.

## 3. La preuve

L'incident : deux clients en parallèle, dont un cassé (60 % du trafic).

```bash
python monitoring/traffic.py --url http://localhost:30080 --host-header "$ISVC_HOST" \
    --mode drift --drift duration=nan --rps 12 --seed 7     # client cassé : duration = null
python monitoring/traffic.py --url http://localhost:30080 --host-header "$ISVC_HOST" --rps 8
```

### Avant (21:21:27 à 21:29:01, job `scoring-drift:1.0.0`)

```text
Client cassé : 4786 demandes, 0 requêtes en erreur
Client sain  : 3193 demandes, 0 requêtes en erreur

duration                        0.069  -
0/20 variables en dérive (part 0.00)
```

| Requête sur la durée de l'incident | Résultat |
|---|---|
| `ALERTS{team="ml-platform"}` | **0 série** : aucune alerte, même `pending` |
| Écart du taux de refus (5 min contre 6 h) | 7,6 points au maximum (seuil : 10) |
| Contrôle : même requête pendant la démo de drift | 4 séries `ScoringDataDrift` : la requête fonctionne |

### Après (job `scoring-drift:1.1.0`)

| Heure | Événement |
|---|---|
| 21:34:34 | Trafic sain : 0 % de valeurs vides. Début du rejeu |
| 21:39:34 | Job : `Valeurs vides : duration 60.0% (entraînement : 0.0%)`, PSI toujours à 0,062 |
| 21:40:27 | `ScoringMissingValues` observée en `pending` |
| 21:42:23 | **Notification `[FIRING] ScoringMissingValues` reçue** |
| 21:42:51 | C'est la seule alerte de l'équipe active |
| 21:42:52 | Réparation : tout le trafic contient de nouveau `duration` |
| 21:48:11 | Job : plus aucune valeur vide |
| 21:48:42 | **Alerte résolue dans Prometheus** |

```text
[FIRING] ScoringMissingValues
• Variable duration : trop de valeurs vides
59.98% de valeurs vides de plus qu'à l'entraînement. L'API les remplace en silence et répond 200.
(runbook : monitoring/runbooks.md#scoringmissingvalues)
```

L'alerte s'était déjà déclenchée une première fois à 21:33. Ce n'était pas une fausse alerte : le job
planifié de 21:30 lisait encore les demandes vides du premier incident (44,9 %).

![Part de valeurs vides et état de l'alerte dans Prometheus (heures UTC)](m7/img/lab7-mission-alerte.png)

**Message de résolution** : pendant le rejeu, il n'est pas parti, à cause du défaut de webhook.site
décrit plus haut. Après correction, nous avons vérifié la chaîne avec une alerte de test :

```text
21:56:16  [FIRING] ScoringTestResolution
22:01:26  [RESOLVED] ScoringTestResolution
```

Contrôles finaux : 53 tests réussis, `make check-m7` à 15/15.

## 4. Les limites

- **Délai** : le job tourne toutes les 15 minutes. Nous l'avons lancé à la main pendant la démo ; en
  usage normal, la détection peut prendre une quinzaine de minutes de plus.
- **Peu de trafic** : sous 500 demandes par heure, le job ne calcule pas ces métriques et une alerte en
  cours disparaît sans que le problème soit réparé.
- **Petits clients** : un client cassé qui représente moins de 5 % du trafic reste sous le seuil. Il
  faudrait une mesure par client, or l'API ne connaît pas l'identité de l'appelant.
- **Valeurs par défaut** : si le client envoie `0` ou `"inconnu"` au lieu de `null`, cette métrique ne
  voit rien. Le PSI peut alors prendre le relais, sans garantie.
- **Détection seulement** : l'API continue de décider. Refuser une demande incomplète ou la confier à
  un conseiller serait plus sûr, mais c'est un choix métier.
