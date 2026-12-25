# ADR-0003 — Garder v12 après le refus de v13 par le canary

- **Statut :** accepté (rédigé le 2026-12-25)
- **Date :** 2026-12-24 (retour arrière) et 2026-12-25 (maintien de v12)
- **Auteur(s) :** @khalil-kacem (retour arrière, Lab 7), @akramnemri (maintien de v12, Lab 8)
- **Relu par :** @akramnemri et @khalil-kacem, relecture croisée (PR #18)
- **Périmètre :** socle (Labs 6, 7 et 8)
- **Liens :** `reports/m7/canary-analysis-v13.md`, `reports/rapport-m7.md`, `model-card/model-card.md`
  (section 9), PR #15 et #16

## Contexte

Une nouvelle version reçoit d'abord 10 % du trafic. `monitoring/canary_analysis.py` la compare à la version
stable avec six garde-fous. v13 en a passé cinq, mais a échoué sur les scores : PSI de 0,409, pour un
maximum de 0,25.

Or v12, la référence, a été entraînée sur le lot déformé du Lab 6 (trois variables multipliées par 1,75),
alors que v13 est entraînée sur les données d'origine. Le PSI mesure donc une différence avec un modèle
déformé, pas une baisse de qualité. Sur le jeu de test, rien ne les départage : AUC de 0,801 (v12) et
0,809 (v13), coût de 109 et 108.

Le faible volume amplifie aussi ce PSI : plus de la moitié (0,246 sur 0,409) vient d'une seule tranche de
scores, vide côté stable (`reports/rapport-m7.md`).

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Promouvoir v13 malgré l'échec | Supprime la déformation | Contourne un garde-fou sans procédure ; ratio d'acceptation de l'âge de 0,75 à 0,57 |
| Relever la limite de PSI | v13 passerait | Affaiblit le contrôle pour toutes les versions suivantes |
| **Garder v12 et préparer un remplaçant** | Le garde-fou garde son sens ; le remplaçant peut aussi corriger l'équité | Un modèle déformé reste en service pour la démonstration |

## Décision

Nous **gardons v12**, pour la démonstration seulement, et nous ne changeons pas la limite de PSI. Le
remplaçant sera entraîné sur les données d'origine et audité avant son canary, selon le plan de la Model
Card. S'il échoue sur le seul garde-fou « scores », une dérogation écrite dans la PR et approuvée par le
relecteur pourra lever ce blocage. Les cinq autres garde-fous restent obligatoires.

Cette dérogation ne vaut **que pour le remplacement de v12**, parce que la référence est elle-même déformée.
Une fois v12 retiré, un échec du garde-fou « scores » bloque de nouveau toute nouvelle version.

## Conséquences

- **Positives :** aucun contournement silencieux ; toute exception laisse une trace dans une PR.
- **Négatives / dette acceptée :** v12 note une personne de 35 ans comme si elle en avait 20. Il ne doit
  servir à aucune décision réelle. La gate du ré-entraînement, qui a promu v12 sur son propre lot déformé,
  reste à corriger.
- **Vérification :** `/version` indique le modèle servi ; `reports/m7/` garde chaque analyse de canary. Un
  nouvel ADR remplacera celui-ci quand v12 sera retiré.
