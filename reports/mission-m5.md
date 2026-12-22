# Mission autonome — Lab 5 : tenir la charge mieux, sans changer de machine

Binôme : Khalil Kacem (pilote) et Akram Nemri (copilote, relecture) · Mesures du 2026-12-22, sur
le PC d'Akram (WSL2, 4 processeurs, 12 Go ; cluster kind, Kubeflow en pause).

**Résultat : P95 de 1 525 ms à 835 ms en moyenne (−45 %), débit de 856 à 1 288 req/s (+50 %), à
charge égale (1 000 utilisateurs, 3 min).** Dans le cas le plus défavorable (meilleur « avant »
contre pire « après »), le gain reste de 35 %.

## 1. Le problème

À 1 000 utilisateurs, la machine est à 97-100 % de CPU, mais chaque pod n'utilise qu'environ
0,3 CPU sur sa limite de 1. Le CPU se perd autour du modèle : proxys (activator, `queue-proxy`,
Kourier), une ligne de log par requête, et des pods démarrés en pleine charge dont les sondes de
disponibilité expirent (`context deadline exceeded`) ; Knative les retire alors du service et la
charge retombe sur 1 à 3 pods au lieu de 5.

**Hypothèse retenue :** sur une machine saturée, ajouter des pods n'aide pas. Il faut des pods
stables et peu nombreux, et des requêtes qui coûtent moins de CPU.

## 2. La démarche

Référence : `serving/mission-m5-reference.yaml` (v2.0.0 promue, 1 à 5 pods). Chaque essai change un
seul paramètre et part du même état (nombre de pods au minimum, charge machine < 5 dans les
derniers essais). Tri rapide sur des runs de 60 s, puis confirmation sur 3 min.

**Vérifications avant de conclure**

- *Locust est-il le goulot ?* Non : avec `--processes 4`, le débit ne monte pas (826 → 770 req/s).
- *Les pods sont-ils bridés par leur limite CPU ?* Non : `cpu.stat` indique 0 période bridée sur
  environ 230 pour chacun des 5 pods.

**Essais à partir de la référence** (60 s, 1 000 utilisateurs)

| Essai | Paramètre changé | P50 | P95 | P99 | RPS | Erreurs (%) | Conclusion |
|---|---|---|---|---|---|---|---|
| réf. | — (3 runs) | 760-910 | 1300-1700 | 1900-2900 | 793-920 | 0,00 | bruit d'environ ± 13 % sur le P95 |
| 1 | limite CPU 1 → 2 | 720 | 1200 | 1900 | 941 | 0,00 | dans le bruit ; réfuté par `cpu.stat` |
| 2 | `target-burst-capacity` 211 → 0 | 580 | 2200 | 2800 | 885 | 0,09 | médiane meilleure, P95 pire |
| 3 | `minReplicas` 1 → 5 | 710 | 1400 | 1700 | 936 | 0,06 | dans le bruit |
| 4 | `containerConcurrency` 0 → 20 | 690 | 2300 | 3400 | 887 | 0,00 | pire |
| 5 | `maxReplicas` 5 → 3 | 740 | 1100 | 1300 | 928 | 0,00 | prometteur, voir ci-dessous |
| 6 | CPU réservé 200m → 600m | 970 | 1800 | 2600 | 731 | 0,05 | pire |
| 7 | journal d'accès coupé | 690 | 1300 | 1900 | 928 | 0,02 | dans le bruit, seul |
| 8 | image 2.0.0 → 1.0.0 | 690 | 1500 | 3600 | 869 | 0,00 | la v2 n'est pas plus lente |
| 9 | `maxReplicas` 5 → 2 | 1100 | 2300 | 3100 | 613 | 0,07 | pire : trop peu de pods |
| 10 | `containerConcurrency` 0 → 5 | 790 | 2200 | 4000 | 820 | 4,59 | pire, avec des erreurs |

**Un faux espoir.** L'essai 5 semblait suffire (P95 1 100 ms). Sur 3 min, il ne donne que
1 300 ms contre 1 500 et 1 400 pour la référence, soit environ −10 %. Un second run de 3 min
(`mission_apres_2`) est inexploitable : la machine était déjà surchargée au départ (charge 21) et
le débit s'est effondré à 377 req/s. Un run court ne prouve donc rien seul.

**Essais cumulés**, un paramètre ajouté à chaque étape (60 s)

| Essai | Ajout | P50 | P95 | P99 | RPS |
|---|---|---|---|---|---|
| 11 | essai 5 + `minReplicas: 3` (3 pods fixes) | 800 | 1300 | 1500 | 878 |
| 12 | essai 11 + `UVICORN_ACCESS_LOG=false` | 570 | 1000 | 1300 | 1083 |
| 13 | essai 12 + `target-burst-capacity: "0"` | 440 | **800** | 1100 | 1234 |

Retirer l'activator était mauvais seul (essai 2) et devient bon avec 3 pods fixes : ce proxy
absorbe les à-coups pendant que des pods démarrent, il ne sert plus à rien quand ils sont déjà là.

**Autres échecs.** Allonger le délai de la sonde (`timeoutSeconds`) est refusé par Knative si
`periodSeconds` n'est pas fixé aussi : ce n'est pas un changement d'un seul paramètre, abandonné.
Les premiers runs des essais 7 et 8 ont été perturbés (sondes du cluster en échec) puis refaits ;
le tableau donne les seconds.

## 3. La preuve

Configuration retenue : `serving/mission-m5-essai13-fix3-nolog-tbc0.yaml`. Différences avec la
référence :

```diff
+    autoscaling.knative.dev/target-burst-capacity: "0"
-    minReplicas: 1
-    maxReplicas: 5
+    minReplicas: 3
+    maxReplicas: 3
+        env:
+          - {name: UVICORN_ACCESS_LOG, value: "false"}
```

Même commande que le run 1000 de l'étape 6, en alternant avant / après / avant / après :

```bash
kubectl --context kind-mlops-lab apply -f serving/<manifest>.yaml
uv run locust -f serving/locustfile.py --host http://localhost:30080 \
    --users 1000 --spawn-rate 100 --run-time 3m --headless --csv=reports/m5/<nom>
uv run python serving/locust_report.py "reports/m5/mission_final_*"
```

| Run | Requêtes | RPS | P50 (ms) | P95 (ms) | P99 (ms) | Erreurs (%) |
|---|---|---|---|---|---|---|
| mission_final_avant_1 | 134279 | 725.6 | 1000 | 1900 | 3300 | 0.02 |
| mission_final_apres_1 | 241779 | 1305.2 | 430 | 820 | 1100 | 0.01 |
| mission_final_avant_2 | 171712 | 932.5 | 780 | 1300 | 1900 | 0.01 |
| mission_final_apres_2 | 236046 | 1271.3 | 450 | 850 | 1100 | 0.02 |

Avec les deux autres runs de référence de 3 min du même jour (`mission_avant_1` : 1 500 ms,
`mission_avant_2` : 1 400 ms), le P95 « avant » vaut 1 525 ms en moyenne sur 4 runs, contre 835 ms
sur 2 runs « après » : **−45 %**. Pendant les runs « après », les 3 pods restent prêts
(`pods=3/3`), l'activator passe d'environ 270-310m à 1m de CPU et la machine de 99 % à 91 %.

## 4. Les limites

- **Coût permanent :** 3 pods toujours allumés réservent 0,6 CPU et 768 Mi, au lieu de 0,2 CPU et
  256 Mi au repos. On perd aussi le scale-to-zero ; en échange, plus de démarrage à froid.
- **Plus d'élasticité :** avec `minReplicas = maxReplicas = 3`, l'autoscaler ne fait plus rien. Le
  chiffre 3 est adapté à cette machine de 4 processeurs : sur un vrai cluster à plusieurs nœuds,
  plus de pods aiderait sans doute, et il faudrait refaire la mesure.
- **Moins de visibilité :** sans journal d'accès, on ne voit plus chaque requête dans les logs du
  pod. Il faut s'appuyer sur les métriques (`queue-proxy`, Lab 7).
- **Moins d'amortissement :** sans activator, un pic soudain arrive directement sur les pods.
- **Ce sont trois idées cumulées, pas une seule.** Le gain total est mesuré sur 3 min ; la part de
  chaque étape ne repose que sur un run de 60 s, donc à prendre comme un ordre de grandeur.
- **Bruit et générateur de charge :** Locust tourne sur la même machine, et la référence varie de
  1 300 à 1 900 ms. En « après », Locust signale une utilisation CPU élevée : il approche de sa
  propre limite, et le gain réel est peut-être sous-estimé.
- **La saturation demeure :** à 1 000 utilisateurs, la machine est encore à environ 91 % de CPU.
