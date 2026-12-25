# Rapport de conformité — AI Act et RGPD — `scoring-model` v12

Binôme : Akram Nemri et Khalil Kacem · Date : 2026-12-25 · Système : API de scoring de crédit
(FastAPI et ONNX), InferenceService `scoring-model`, namespace `scoring`

> **Portée.** Auto-évaluation pédagogique, et non avis juridique ou déclaration de conformité. Textes
> officiels consultés le 2026-12-25 (liens en fin de rapport). Les chiffres viennent de `reports/` et de
> la Model Card.

**Conclusion : le système n'est pas prêt pour un usage réel.** Les principaux blocages sont l'absence de
contrôle humain, des données d'entraînement déformées, des écarts d'équité non corrigés et des journaux
conservés trop peu de temps.

## 1. Classification du risque

**Usage pédagogique (situation actuelle).** Le système n'est ni mis sur le marché ni utilisé pour de
vraies demandes. Les activités de recherche, d'essai et de développement menées avant la mise sur le
marché ou en service sont hors du champ de l'AI Act (art. 2, §8). Nous n'identifions donc pas
d'obligation à ce stade.

**Usage réel (hypothèse).** Le système serait **à haut risque** : l'annexe III, point 5 b), vise les
systèmes qui évaluent la solvabilité des personnes physiques ou établissent leur note de crédit, sauf
pour détecter la fraude. L'exception de l'article 6, §3, ne s'appliquerait pas, car le système fait du
profilage de personnes physiques.

**Rôles.** Le *fournisseur* développe le système ; le *déployeur* l'utilise. Une banque qui développe et
utilise son propre modèle cumule les deux rôles.

**Calendrier au 2026-12-25** (art. 113, modifié par le règlement (UE) 2026/1744) :

| Texte | Application |
|---|---|
| AI Act, pratiques interdites (art. 5) et maîtrise de l'IA (art. 4) | depuis le 2 février 2025 (certaines interdictions ajoutées : 2 décembre 2026) |
| AI Act, règle générale | depuis le 2 août 2026 |
| AI Act, haut risque de l'annexe III : chapitre III, sections 1 à 3 (dont art. 6 à 27) | **2 décembre 2027** |
| RGPD, dont les articles 15, 22 et 35 | depuis le 25 mai 2018 |
| Directive (UE) 2023/2225 sur le crédit aux consommateurs | mesures nationales applicables depuis le 20 novembre 2026 |

**Point à faire trancher par un juriste.** Le report ne cite que les sections 1 à 3 du chapitre III. Les
articles 43 (évaluation de la conformité), 49 (enregistrement), 72 et 73 (surveillance, incidents) et 86
(droit à l'explication) n'en font pas partie, alors que la classification à haut risque dont ils dépendent est reportée. Nous
recommandons de ne pas compter sur un report pour ces articles.

**Ce qui s'appliquerait dès aujourd'hui à de vrais crédits :**

- **RGPD, art. 22** : une décision entièrement automatisée ayant un effet important est encadrée. La
  personne peut notamment obtenir une intervention humaine, donner son avis et contester. Selon la CJUE
  (C-634/21, SCHUFA), le calcul du score par un tiers est déjà une telle décision si le prêteur s'appuie
  fortement dessus.
- **RGPD, art. 15** : la personne peut obtenir une explication concise et intelligible de la procédure
  réellement appliquée. Communiquer une formule complexe ne suffit pas (C-203/22, Dun & Bradstreet
  Austria).
- **Directive (UE) 2023/2225** : droit à une intervention humaine, à une explication et à un réexamen
  (art. 18, §8), information du consommateur en cas de refus (art. 18, §9) et conditions d'octroi sans
  discrimination, notamment selon la nationalité (art. 6). La loi nationale de transposition reste à
  vérifier.

## 2. Checklist AI Act

Statuts : **Partiel** = des éléments existent, mais ne suffiraient pas ; **Non couvert** = rien
d'opérationnel. Aucune exigence n'est jugée entièrement couverte.

| Obligation (système à haut risque) | Comment le projet y répond | Preuve |
|---|---|---|
| Gestion des risques (art. 9) | **Partiel.** Risques d'équité, de sécurité et de données identifiés ; le canary a bloqué v13. Pas de registre des risques ni de responsable désigné. | `model-card/model-card.md` (sections 8 et 9), `reports/m7/canary-analysis-v13.md` |
| Données et gouvernance des données (art. 10) | **Partiel, avec un défaut majeur.** 68 contrôles de données réussis et biais mesurés. Mais v12 est entraîné sur un lot déformé (trois variables × 1,75), et la source date de 1973-1975 : elle n'est pas représentative. | `reports/validation.json`, `docs/dataset-card.md`, `reports/fairness_baseline.json` |
| Documentation technique (art. 11) | **Partiel.** Model Card complète et code versionné. Le contenu exigé par l'annexe IV n'a pas été vérifié point par point ; la fiche du jeu de données a encore des champs à compléter. | `model-card/model-card.md`, `docs/dataset-card.md` |
| Journalisation (art. 12) | **Partiel.** Chaque prédiction est journalisée avec les versions, les variables, le score et la décision. Il manque un identifiant de demande et la décision humaine finale. Conservation de 72 h, sans stockage persistant. | `packaging/app/serve.py`, `infra/monitoring/values-loki.yaml` |
| Transparence (art. 13) | **Partiel.** Usages interdits, limites et performances avec intervalles sont documentés. Il manque une notice pour le déployeur. Le champ `probability` de l'API est trompeur : c'est un score, pas un risque. | `model-card/model-card.md` (sections 1, 2 et 4), `reports/explanations_local.md` |
| Contrôle humain (art. 14) | **Non couvert.** L'API renvoie une décision directe. Il n'existe ni interface de relecture, ni procédure pour corriger ou contester une décision. | Aucune ; recommandation en section 9 de la Model Card |
| Exactitude, robustesse, cybersécurité (art. 15) | **Partiel.** AUC de 0,80 [0,73 ; 0,87] et coût de 109 [81 ; 139], contre 140 pour « tout refuser ». Entrées strictement validées, alertes et runbooks. Image durcie sans shell, mais 20 findings HIGH restent et cette image ne sert pas la prod. | `reports/fairness_uncertainty.json`, `monitoring/runbooks.md`, `reports/trivy_distroless.txt` |

## 3. Preuves produites

| Fichier | Ce qu'il montre | Ce qu'il ne montre pas |
|---|---|---|
| `reports/trivy_full.txt`, `reports/trivy_critical.txt`, `reports/trivy_distroless.txt` | 64 → 20 findings HIGH, aucune CRITICAL après durcissement (scan du 2026-12-25) | L'absence de vulnérabilité ; la sécurité de l'image de prod |
| `reports/modelscan_pickle.txt`, `reports/modelscan_pickle.json`, `reports/modelscan_onnx.txt` | Le pickle piégé est détecté | Rien sur le modèle ONNX : l'outil l'a ignoré |
| `reports/fairness_baseline.json` | Écarts entre groupes pour v12 | Une conclusion sur les groupes de moins de 30 demandes |
| `reports/fairness_mitigated.json`, `reports/fairness_control.json` | Quatre stratégies d'atténuation comparées, avec un témoin | Leur effet hors de ce jeu de test |
| `reports/fairness_uncertainty.json` | Intervalles à 95 % et indicateurs entre grands groupes | Une précision suffisante : 200 demandes seulement |
| `reports/mission-m8.md`, `reports/mission_m8_foreign_worker.json` | L'effet direct de `foreign_worker` sur les décisions, avant et après son retrait | Un changement en production : la mesure est hors ligne |
| `reports/shap_importance.json`, `reports/shap_beeswarm.png`, `reports/shap_summary_bar.png` | Les variables qui influencent le plus le score | Une relation de cause à effet |
| `reports/explanations_local.md` | Trois décisions expliquées | Une explication validée pour un demandeur |
| `model-card/model-card.md` | Usage, limites, équité et plan de remplacement de v12 | L'exécution de ce plan |
| `k8s/rbac-scoring.yaml`, `k8s/overlays/prod/kustomization.yaml` | Identité minimale, sans jeton monté | Son usage en prod, effectif seulement après la fusion de la PR |
| `k8s/mlflow-creds-source.yaml` | Secrets synchronisés, aucune valeur dans Git | Un vrai coffre : il est simulé par un namespace |

## 4. Écarts identifiés

**Bloquants pour un usage réel :**

1. **Contrôle humain absent** (AI Act, art. 14 et 26, §2 ; RGPD, art. 22 ; directive, art. 18, §8).
2. **Modèle entraîné sur des données déformées** : v12 évalue une personne de 35 ans comme si elle en
   avait 20 (art. 10).
3. **Équité** : ratio d'acceptation de 0,75 pour l'âge et de 0,59 pour `personal_status`, sous le repère
   de 0,8 que nous utilisons. Ce repère statistique n'est pas un seuil de l'AI Act.
   L'écart entre groupes pour `foreign_worker` n'est pas mesurable sur le jeu de test (6 personnes).
4. **Attributs sensibles en entrée du modèle** : à dossier identique, passer `foreign_worker` de `no` à
   `yes` transforme 28 accords sur 200 demandes en refus, et jamais l'inverse. C'est un risque direct au
   regard de l'article 6 de la directive. Retirer la colonne supprime cet effet hors ligne, mais v12
   l'utilise toujours.
5. **Journaux** : 72 h de conservation, contre au moins six mois prévus par les articles 19 et 26, §6,
   sauf disposition contraire, notamment sur les données personnelles. La durée doit donc être arbitrée
   avec le RGPD.

**Organisationnels, impossibles à prouver par un script :**

- aucun système de gestion de la qualité (art. 17), comité d'éthique ou responsable désigné ;
- aucune organisation pour conserver la documentation 10 ans (art. 18) ;
- aucune analyse d'impact sur la protection des données (RGPD, art. 35) ni sur les droits fondamentaux
  (AI Act, art. 27) ;
- aucune information des personnes concernées (art. 26, §11), ni voie de recours.

**Limites de nos mesures :**

- 200 demandes de test, libellés de `personal_status` douteux et population des années 1970 ;
- surveillance (Prometheus, Loki, job de drift) **en pause** sur le cluster à la date du rapport, faute
  de mémoire ; elle doit être active pour tout usage.

## 5. Recommandations

**Avant tout usage réel, par priorité :**

1. **Ne pas utiliser v12** pour de vraies décisions et suivre son plan de remplacement (Model Card,
   section 9).
2. **Mettre en place le contrôle humain** : relecture de chaque refus par une personne formée, qui peut
   s'écarter du score ; décision finale et motif enregistrés.
3. **Retirer `foreign_worker`** : aucune hausse de coût établie (`reports/mission-m8.md`). **Retirer ou
   justifier `personal_status`** : le retirer seul fait baisser le ratio de l'âge à 0,52. Refaire ensuite
   l'audit d'équité.
4. **Réaliser les deux analyses d'impact** : AIPD (RGPD, art. 35, §3 a) et droits fondamentaux (AI Act,
   art. 27, qui vise explicitement les déployeurs de scoring de crédit).
5. **Corriger la traçabilité** : identifiant de demande, décision humaine, stockage persistant à accès
   restreint et durée de conservation validée par un juriste.
6. **Informer et expliquer** : prévenir de l'usage d'un système d'IA, donner des motifs compréhensibles et
   une voie de contestation. Ne jamais présenter le score comme un risque de défaut.

**Pour la mise en conformité à haut risque :**

7. Compléter la documentation selon l'annexe IV et mettre en place la gestion de la qualité (art. 17).
8. Effectuer l'évaluation de la conformité par contrôle interne (art. 43, §2, et annexe VI), puis
   l'enregistrement dans la base de données de l'UE (art. 49).
9. Établir un plan de surveillance après commercialisation et de signalement des incidents graves (art. 72
   et 73).
10. Refaire cet audit au moins une fois par an et à chaque changement de modèle. Cette fréquence est notre
    recommandation, pas une exigence du texte.

## Sources

Textes officiels, consultés le 2026-12-25 dans leur version anglaise, via l'Office des publications de l'UE :

- [Règlement (UE) 2024/1689 (AI Act)](https://eur-lex.europa.eu/eli/reg/2024/1689/oj), lu dans sa version
  consolidée au 27 juillet 2026 (CELEX 02024R1689-20260727). Une version consolidée est documentaire :
  seul le Journal officiel fait foi.
- [Règlement (UE) 2026/1744 (Digital Omnibus sur l'IA)](https://eur-lex.europa.eu/eli/reg/2026/1744/oj) du
  8 juillet 2026, publié le 24 juillet 2026.
- [Règlement (UE) 2016/679 (RGPD)](https://eur-lex.europa.eu/eli/reg/2016/679/oj), articles 15, 22 et 35.
- [Directive (UE) 2023/2225 (crédit aux consommateurs)](https://eur-lex.europa.eu/eli/dir/2023/2225/oj),
  articles 6, 18 et 48.
- [CJUE, C-634/21, SCHUFA Holding (Scoring)](https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:62021CJ0634),
  7 décembre 2023.
- [CJUE, C-203/22, Dun & Bradstreet Austria](https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:62022CJ0203),
  27 février 2025.
- [Commission européenne, calendrier de l'AI Act](https://ai-act-service-desk.ec.europa.eu/en/ai-act/timeline/timeline-implementation-eu-ai-act).

Jeu de données : Hofmann, H. (1994), [Statlog (German Credit Data)](https://doi.org/10.24432/C5NC77).
