# ERO1 — Optimisation du déneigement (résumé)

Installation
------------

Installer les dépendances Python :

```bash
python3 -m pip install --user -r requirements.txt
```

Exemples d'exécution
--------------------

1) Démo rapide (Montréal, 4 déneigeuses, scénario `p1`):

```bash
./demo.sh
```

2) Étude par arrondissement (k = 1..15, scénarios `p1,p2,p3`):

```bash
./borough_study.sh
```

3) Lancer la `test_suite` manuellement :

```bash
python3 test_suite.py --graph data/montreal_complete.graphml \
   --areas outremont verdun anjou rdp_pat \
   --plows 1-5 --scenarios p1 p2 p3 --out-dir results
```

Structure du rendu
------------------

- `algorithms/` : implémentations (`greedy_uniform`, `greedy_distributed`, `chinese_postman`, `kmeans_euler`).
- `cost_analysis/` : fonctions de comparaison et génération de graphiques.
- `data/` : fichiers GraphML (placer `montreal_complete.graphml` ici).
- `utils/` : helpers (chargement de graphes, garages, etc.).
- `test_suite.py` : point d'entrée unifié pour les expériences.
- `requirements.txt` : dépendances.
- `demo.sh`, `borough_study.sh` : scripts d'exécution automatisés.
- `AUTHORS` : auteurs du dépôt.

Notes importantes
---------------

- `--plows` accepte des valeurs individuelles (`4`) ou des plages (`1-5`).
- `--export-paths` produit un CSV des trajectoires;


