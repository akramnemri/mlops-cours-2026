# Mission autonome — Lab 8 : le statut de travailleur étranger peut faire refuser un crédit

Binôme : Akram Nemri (pilote) et Khalil Kacem (relecteur) · Mesures du 25 décembre 2026, modèle
`scoring-model` v12, seuil 0,3182.

**Résultat : pour 28 demandes de test sur 200 (14 %), changer seulement `foreign_worker` change la
décision, toujours au détriment des travailleurs étrangers. Sans cette colonne, aucune décision n'en
dépend plus directement, sans hausse de coût établie. Mais l'écart entre groupes ne disparaît pas, et il
se réduit surtout parce que les non-étrangers sont davantage refusés.**

## 1. Le problème

v12 utilise `foreign_worker` comme variable d'entrée. À dossier identique, un demandeur étranger reçoit un
score plus élevé de 0,10 en moyenne. Dans 28 cas sur 200, cela suffit à transformer un accord en refus.
L'inverse n'arrive jamais.

L'étape 5 du lab avait trouvé **un** cas (la demande 283) parmi les trois demandes expliquées. Personne
n'avait compté les autres.

## 2. La démarche

1. **Mesure contrefactuelle** : noter chaque demande deux fois, avec `yes` puis `no`, sans rien changer
   d'autre, et compter les décisions qui basculent.
2. **Première option, écartée : neutraliser la valeur dans v12**, en notant tout le monde comme `yes`. Les
   bascules tombent à 0 sans ré-entraînement (coût de 110 contre 109). Mais le modèle garde un poids
   appris sur cet attribut, et v12 reste entraîné sur des données déformées.
3. **Option retenue : ré-entraîner sans la colonne.** Comparer ce modèle à v12 mélangerait deux
   changements : la colonne et les données. Nous le comparons donc à un **témoin**, entraîné sur les mêmes
   données d'origine, avec la colonne.
4. **Problème rencontré** : le jeu de test ne compte que 6 non-étrangers, trop peu pour comparer les
   groupes. Nous avons ajouté une validation croisée (5 plis, répétée 10 fois) sur les 1 000 demandes, qui
   en comptent 37. Chaque demande est notée par un modèle qui ne l'a pas vue.

| Élément | Fichier |
|---|---|
| Script de mesure | `governance/mission_foreign_worker.py` |
| Résultats bruts | `reports/mission_m8_foreign_worker.json`, `reports/mission_m8_foreign_worker.txt` |

## 3. La preuve

```bash
uv run python -m governance.mission_foreign_worker | tee reports/mission_m8_foreign_worker.txt
```

### Sur le jeu de test (200 demandes)

| Modèle | Bascules | Écart de score moyen | AUC | Coût |
|---|---|---|---|---|
| v12 (champion) | **28** | 0,099 | 0,801 | 109 |
| Témoin : données d'origine, avec la colonne (**avant**) | **23** | 0,101 | 0,809 | 108 |
| Sans la colonne (**après**) | **0** | 0 | 0,808 | 107 |

Entre le témoin et le modèle sans la colonne, une seule décision réelle change. Écart de coût, intervalle à
95 % : [−3 ; 0].

Le 0 est obtenu **par construction** : un modèle ne peut pas réagir à une colonne qu'il ne reçoit pas. La
vraie question est donc ce que cela coûte et ce que cela change entre les groupes.

### En validation croisée (1 000 demandes)

| Mesure | Avant (témoin) | Après (sans la colonne) |
|---|---|---|
| Bascules, moyenne des 10 répétitions | 155 (de 137 à 164) | **0** |
| AUC | 0,790 | 0,788 |
| Coût pour 1 000 demandes | 538 | 541 (écart : [−8 ; +13]) |
| Acceptation des étrangers (963) | 36,1 % | 36,6 % |
| Acceptation des non-étrangers (37) | 64,3 % | 48,4 % |
| Ratio d'acceptation étrangers / non-étrangers | 0,56 [0,45 ; 0,75] | **0,76** [0,56 ; 1,10] |
| Ratio d'acceptation de l'âge | 0,52 | 0,52 |

**Lecture :** la performance ne change pas de façon établie. Le ratio s'améliore de 0,56 à 0,76, mais les
étrangers ne gagnent que 0,5 point d'acceptation : l'écart se réduit surtout parce que les non-étrangers
perdent 16 points.

## 4. Les limites

- **Ce n'est pas déployé.** La prod sert toujours v12, avec la colonne. La mesure « après » porte sur un
  modèle évalué hors ligne.
- **La discrimination indirecte reste possible** : les autres variables permettent encore de deviner le
  groupe (AUC de 0,78 ; 0,5 = impossible).
- **Le ratio reste sous 0,8**, et son intervalle est large : 37 personnes seulement.
- **Le compromis** : la règle devient la même pour tous, mais elle retire un avantage plus qu'elle n'aide
  les personnes défavorisées. Les non-étrangers ont ici moins de défauts réels (11 % contre 31 %, sur 37
  personnes) : le modèle perd donc une information, sans que cela justifie de l'utiliser.
- **L'âge et `personal_status`** ne sont pas traités : ils restent des entrées du modèle.
- **Données de 1973 à 1975** : ces taux ne disent rien des demandeurs d'aujourd'hui.

**Suite proposée :** retirer `foreign_worker` du candidat qui doit remplacer v12 (Model Card, section 9).
Documents mis à jour : Model Card (sections 7 et 9) et rapport de conformité (sections 3, 4 et 5).
