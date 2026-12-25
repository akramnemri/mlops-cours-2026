# ADR-0002 — Servir le modèle avec FastAPI et ONNX Runtime

- **Statut :** proposé (rédigé le 2026-12-25, après coup)
- **Date :** 2026-12-09 (Lab 4)
- **Auteur(s) :** @khalil-kacem
- **Relu par :** relecture à venir par @akramnemri
- **Périmètre :** socle (Lab 4)
- **Liens :** `reports/rapport-m4.md`, `reports/mission-m4.md`, `reports/benchmark.md`

## Contexte

Le modèle est un pipeline scikit-learn. Il faut le servir dans Kubernetes, sur un poste où la mémoire et le
disque sont limités, avec une image petite et peu de vulnérabilités. Un modèle au format pickle peut
exécuter du code quand on le charge : c'est un risque de sécurité.

## Options envisagées

Tailles décompressées ; vulnérabilités HIGH et CRITICAL (Trivy) mesurées au Lab 4.

| Option | Avantages | Inconvénients |
|---|---|---|
| Image naïve | Simple à écrire | 1 629 Mo, 488 vulnérabilités |
| BentoML | API et image générées | 1 073 Mo, 117 vulnérabilités ; modèle en pickle |
| **FastAPI et ONNX Runtime** | 410 Mo puis 302 Mo sans pandas ; 56 vulnérabilités ; modèle sans pickle | Étape d'export à maintenir et à vérifier |

## Décision

Nous servons le modèle au format **ONNX**, avec ONNX Runtime derrière une API FastAPI. L'image est la plus
petite des trois et n'embarque ni scikit-learn, ni pickle. Pour une demande, la prédiction seule prend
0,083 ms (P50), contre 4,282 ms avec scikit-learn (`reports/benchmark.md`, modèle v10). Ce gain ne porte
que sur le calcul du modèle, pas sur le temps de réponse vu par le client.

## Conséquences

- **Positives :** prédictions identiques à scikit-learn sur les 200 demandes de test (écart maximal de
  8,73e-08, mêmes décisions) ; déploiement plus léger.
- **Négatives / dette acceptée :** ModelScan ignore les fichiers ONNX : il ne prouve rien sur le nôtre. Les
  explications SHAP utilisent le modèle scikit-learn du Registry, pas le fichier servi. Nous rouvrirons la
  décision si un futur modèle ne s'exporte pas en ONNX.
- **Vérification :** `packaging/app/verify_onnx.py` compare les deux versions ; `make check-m4` contrôle
  l'image.
