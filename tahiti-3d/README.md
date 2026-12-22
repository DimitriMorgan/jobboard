# Tahiti 3D

Jumeau numérique de Tahiti sous Unreal Engine 5. Le but, les règles et les phases sont dans
[`docs/brief.md`](docs/brief.md) ; l'avancement est dans [`docs/journal.md`](docs/journal.md).

## Reconstruire les données

Python 3.11 ou plus, sous Windows ou WSL2. GDAL arrive avec les paquets, rien d'autre à installer.
Prévoir 10 Go libres.

```bash
python -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

Sous Windows sans WSL, remplacer `.venv/bin/` par `.venv\Scripts\`.

| Étape | Commande | Produit |
|---|---|---|
| 1. Télécharger reliefs et bâtiments | `python scripts/00_telecharger.py` | `data/brut/`, `data/travail/bati.gpkg`, `data/brut/manifeste.json` (URL, date, SHA-256) |
| 2. Auditer le relief | `python scripts/10_audit_relief.py` | `docs/rapports/relief.json`, `relief_ecarts.png` |
| 3. Auditer les bâtiments | `python scripts/20_audit_batiments.py` | `docs/rapports/batiments.json`, `echantillon_100.csv` |
| Diagnostic du PC Windows | `powershell -ExecutionPolicy Bypass -File scripts\verifier-pc.ps1` | `docs/rapports/pc.md` |

L'étape 3 compare au LiDAR du SHOM si les fichiers `.laz` « sursol » sont dans
`data/brut/shom_sursol/`. Sinon elle calcule le reste et signale la comparaison manquante.

`data/` et `refs/auto/` ne sont pas versionnés.
