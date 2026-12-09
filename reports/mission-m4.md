# Mission autonome — Lab 4 : une image encore plus légère

Binôme : Khalil Kacem (pilote) et Akram Nemri · 2026-12-09 · Poste : WSL2 + Docker Desktop

Résultat : `scoring-api` passe de **410 Mo à 302 Mo décompressés (−26 %)**, de 125 à 96 Mo
compressés (−23 %), avec des réponses identiques octet pour octet, toujours non-root et
`healthy`. Nouvelle image : `localhost:5001/scoring-api:1.1.0` (la `1.0.0` reste intacte).

## 1. Le problème

Les dépendances Python (`/deps`) pèsent 276 Mo sur 410, et la plus grosse, **pandas (75 Mo, plus
pytz et tzdata), n'est jamais utilisée par l'API** : `serve.py` travaille en numpy. Elle n'est
dans l'image que parce que `src/dataset_config.py`, importé par l'API pour lire `dataset.yaml`,
fait `import pandas as pd` en tête de fichier.

## 2. La démarche

**Mesurer d'abord.** Taille décompressée = somme des couches de `docker history` (sur Docker
Desktop, `docker images` additionne couches compressées et décompressées : 535 Mo pour 410 Mo
réels, voir `reports/rapport-m4.md`).

```text
$ docker history --format '{{.Size}}\t{{.CreatedBy}}' scoring-api:optimized
276MB   COPY /deps /deps            <- dépendances Python : 2/3 de l'image
41.4MB  RUN … (installation de Python)
4.93MB  RUN … apt-get …
87.7MB  # debian.sh … 'trixie'      <- base Debian slim
(+ < 100 ko : dataset.yaml, src/, serve.py, model.onnx)

$ docker run --rm --user 0 --entrypoint sh scoring-api:optimized -c "du -sm /deps/* | sort -rn"
75 pandas · 67 onnxruntime · 43 numpy · 27 numpy.libs · 17 uvloop · 5 pydantic_core · 4 yaml …
```

Objectif −20 % : au moins 82 Mo à gagner. La base (≈ 135 Mo) est déjà `slim` et notre code
pèse moins de 100 ko : seul `/deps` peut fournir ce gain. On a comparé `/deps` aux `import`
de `serve.py` (numpy, onnxruntime, fastapi, pydantic, et `src.dataset_config`) : pandas n'y
est pas, mais `dataset_config.py` l'importe en ligne 23, alors que l'API n'appelle aucune des
trois méthodes qui s'en servent (`groups`, `sensitive_frame`, `read_xy`).

**Levier 1 — retirer pandas.** Dans `src/dataset_config.py`, `import pandas as pd` passe dans
les trois méthodes qui l'utilisent (le fichier faisait déjà de même pour scikit-learn et numpy),
et sous `if TYPE_CHECKING:` pour les annotations (déjà des chaînes grâce à
`from __future__ import annotations`). Puis `pandas==2.3.3` sort de `packaging/requirements.txt`.
Vérifié : `load_config()` ne charge plus pandas (`'pandas' in sys.modules` → `False`), les 17
tests unitaires passent (`make test`), ruff OK. Résultat : **324 Mo (−21 %)**. L'objectif est
atteint, mais de justesse.

**Levier 2 — `uvicorn` au lieu de `uvicorn[standard]`.** L'extra `[standard]` ajoute `uvloop`
(17 Mo), `httptools`, `watchfiles` (rechargement à chaud, utile en dev seulement),
`websockets` (l'API n'en sert pas) et `python-dotenv`. Sans lui, uvicorn utilise la boucle
asyncio standard et le parseur HTTP `h11`, en pur Python. Résultat : **302 Mo (−26 %)**. Nous
l'avons gardé pour avoir de la marge, après avoir mesuré son coût en débit (section 4).

**Écarté :** changer d'image de base (distroless) aurait touché à Python lui-même (pas de shell,
donc plus de `HEALTHCHECK` en `python -c` à vérifier, autre libc possible) : trop risqué en
25 minutes pour un gain qui n'était plus nécessaire. Supprimer les `__pycache__` de `/deps`
(`pip install --no-compile`) aurait rendu chaque démarrage plus lent (l'utilisateur `ml` ne peut
pas écrire dans `/deps`, donc recompilerait à chaque lancement).

## 3. La preuve

**Avant** (image `scoring-api:optimized` = `localhost:5001/scoring-api:1.0.0`), réponses
enregistrées **avant** toute modification :

```bash
uv run python packaging/sample_request.py -n 20 > /tmp/mission-m4/req20.json
docker run -d --rm -p 8000:8000 --name before scoring-api:optimized
curl -s localhost:8000/health > /tmp/mission-m4/health_before.json
curl -s -X POST localhost:8000/predict -H "Content-Type: application/json" \
    -d @/tmp/mission-m4/req20.json > /tmp/mission-m4/pred_before.json
docker stop before
docker run --rm scoring-api:optimized id
```

```text
{"status":"ok","model_loaded":true}
{"model_version":"10","positive_class":"bad","threshold":0.3182,"predictions":[{"probability":0.5091253519058228,"prediction":1}]}
uid=10001(ml) gid=10001(ml) groups=10001(ml)
```

**Après** (image reconstruite avec le même `packaging/Dockerfile`, seuls `requirements.txt` et
`src/dataset_config.py` changent) :

```bash
docker build -f packaging/Dockerfile -t scoring-api:mission \
    --build-arg VERSION=1.1.0 --build-arg MODEL_VERSION=10 .
# mêmes commandes, conteneur « after », fichiers *_after.json
cmp /tmp/mission-m4/pred_before.json /tmp/mission-m4/pred_after.json
diff /tmp/mission-m4/health_before.json /tmp/mission-m4/health_after.json
docker run --rm scoring-api:mission id
```

```text
pred_before.json == pred_after.json (octet pour octet ; SHA-256 bb907f24e32b07b2… pour les deux)
health identique : {"status":"ok","model_loaded":true} · état Docker : healthy
1 ligne : {"model_version":"10",…,"predictions":[{"probability":0.5091253519058228,"prediction":1}]}
uid=10001(ml) gid=10001(ml) groups=10001(ml)
```

**Tailles** (somme des couches de `docker history` ; compressée = `docker image inspect .Size`) :

| Image | Décompressée | Compressée | `/deps` | CVE HIGH + CRITICAL (Trivy 0.75.0) |
|---|---|---|---|---|
| `optimized` (1.0.0, avant) | 410 Mo | 125 Mo | 276 Mo | 56 (HIGH 56, CRITICAL 0) |
| levier 1 (sans pandas) | 324 Mo (−21 %) | 102 Mo | 182 Mo | — |
| **`mission` (1.1.0, levier 1 + 2)** | **302 Mo (−26 %)** | **96 Mo (−23 %)** | 168 Mo | 56 (HIGH 56, CRITICAL 0) |

**`make check-m4` reste vert** sur les deux versions :

```text
$ make check-m4 TAG=1.1.0
   ↳ taille mesurée : 96 Mo
Résultat : 16/16 vérifications OK
$ make check-m4                 # 1.0.0, inchangée
   ↳ taille mesurée : 125 Mo
Résultat : 16/16 vérifications OK
```

## 4. Les limites

- **Débit sous charge.** Sans `uvloop` ni `httptools`, uvicorn est un peu moins rapide. Locust
  (100 utilisateurs, 30 s, même poste, un run par image) : levier 1 seul 1 006 req/s (P95
  87 ms), levier 1 + 2 847 req/s (P95 100 ms), soit −16 % de débit ; l'image d'origine a fait
  799 req/s (P95 130 ms) dans la même série, mais 467 req/s lors d'un premier run plus tôt :
  sur ce poste le bruit de mesure est du même ordre que l'écart. Si le débit compte plus que
  22 Mo, on garde `uvicorn[standard]` (levier 1 seul : −21 %), ou on ajoute des workers et
  des réplicas (Lab 5).
- **On a modifié un fichier du socle** (`src/dataset_config.py`, fourni par le cours). Le
  comportement est le même (17 tests verts), mais le fichier diverge de l'amont : une future
  mise à jour du cours sur `src/` demandera une fusion. Et si un jour l'API appelle
  `cfg.read_xy()` ou `cfg.sensitive_frame()`, l'image échouera **à l'appel** (`ImportError`
  pandas) et non au démarrage : il faudrait un test qui importe `serve.py` sans pandas.
- **La base n'a pas bougé** : ≈ 135 Mo de Debian + Python, et les 56 CVE HIGH (toutes dans
  les paquets Debian) sont toujours là. Le levier suivant serait une base distroless, avec un
  autre `HEALTHCHECK` (pas de shell) et de nouvelles vérifications.
- **Équivalence prouvée sur 21 lignes**, pas sur tout `test.csv`. Elle tient par construction :
  même `model.onnx` (même SHA-256 dans `metadata.json`), même version d'ONNX Runtime et de
  numpy ; seules des bibliothèques que le calcul n'utilise pas ont été retirées.
- **Version 1.1.0, pas 1.0.0 réécrite** : le tag `1.0.0` du registry désigne toujours l'image
  d'origine (un tag = un contenu immuable). Aucun déploiement n'utilise encore la 1.1.0.
