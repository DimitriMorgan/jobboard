# Tahiti 3D

Jumeau numérique de Tahiti sous Unreal Engine 5. Le but, les règles et les phases sont dans [`docs/brief.md`](docs/brief.md).

| Document | Contenu |
|---|---|
| [`docs/journal.md`](docs/journal.md) | Où on en est, décisions, prochaine étape |
| [`docs/installation.md`](docs/installation.md) | Ce qu'il faut sur le PC, tout sur `G:` |
| [`docs/audit.md`](docs/audit.md) | Précision mesurée des données |
| [`docs/precision.md`](docs/precision.md) | Précision mesurée de la maquette de la phase 1 |
| [`docs/sources.md`](docs/sources.md) | Chaque source, sa licence, retenue ou non |
| [`docs/habillage.md`](docs/habillage.md) | Ce qui est mesuré, déduit ou décor |
| [`docs/details.md`](docs/details.md) | Ce qu'il faut reproduire, et avec quelle preuve |
| [`docs/couverture-photo.md`](docs/couverture-photo.md) | Photos disponibles, photos à prendre |
| [`docs/mails.md`](docs/mails.md) | Demandes prêtes à envoyer |
| [`docs/recherche/`](docs/recherche/) | Les 11 rapports de recherche détaillés |

## Reconstruire les données

Python 3.11 ou plus. GDAL arrive avec les paquets Python, rien d'autre à installer. Sous Windows, tout va dans `G:\Tahiti3D\data` ;
la variable `TAHITI_DONNEES` permet de choisir un autre dossier. Ailleurs, tout va dans `data/`.

```bash
python -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

Sous Windows, remplacer `.venv/bin/` par `.venv\Scripts\`.

Tout d'un coup, sans les audits :

```bash
.venv/bin/python scripts/tout.py
```

Étape par étape :

| Ordre | Commande | Produit |
|---|---|---|
| 1 | `python scripts/00_telecharger.py --pilote` | Reliefs, LiDAR SHOM, bâtiments, 28 couches de la BD carto, bathymétrie, météo, Sentinel-2. Sans `--pilote` : LiDAR de toute la côte |
| 2 | `python scripts/02_openstreetmap.py` | `overture.gpkg` (OpenStreetMap, ODbL, à garder à part) |
| 3 | `python scripts/05_shom_vers_laz.py` | Points LiDAR en LAZ, triés en sol et sursol |
| 4 | `python scripts/10_audit_relief.py` puis `11_audit_relief_complement.py` | `docs/rapports/relief*` |
| 4 bis | `python scripts/12_audit_fond_marin.py` | `docs/rapports/fond_marin.json` |
| 5 | `python scripts/20_audit_batiments.py` | `docs/rapports/batiments*`, `echantillon_100.csv` (3 minutes, 4 Go de mémoire) |
| 6 | `python scripts/30_relief.py` | Relief et fonds assemblés, `produits/relief_*.tif` (6 à 12 minutes, testé avec 15 Go de mémoire) |
| 7 | `python scripts/31_toits.py emprises points archive reprises` | Emprises, points de toit, toits déjà calculés (voir [`calculs/`](calculs/README.md)), puis toits repris sur le nuage brut (15 minutes). Sans argument : recalcule tout, avec Docker |
| 8 | `python scripts/45_facades.py` | Étages, type et couleurs de 97 façades et 8 pignons, lus sur des vues de rue libres, `produits/facades.json`. « telecharger » les vues, « planches » pour les relire, « comparer » pour mettre photo et maquette côte à côte |
| 9 | `python scripts/33_batiments.py` | Bâtiments en tuiles de 200 m, table d'attributs pour le clic |
| 9 bis | `python scripts/32_terrain_gltf.py` | Tuiles de terrain et d'horizon, `produits/gltf/`. Après `33` : le terrain s'abaisse sous les bâtiments |
| 10 | `python scripts/34_precision.py` | `docs/rapports/precision.json`, `pires_ecarts.csv` |
| 11 | `python scripts/35_usages.py` | Nom et usage des bâtiments, `produits/unreal/usages*.json`, `docs/rapports/usages.json` |
| 12 | `python scripts/50_apercu_web.py` | Aperçu pour navigateur, `produits/apercu/`. À servir par `python -m http.server`, pas en double-cliquant |
| 13 | `python scripts/36_sol.py` puis `37_couleurs.py` | Rues, hauteurs et brillance laser à 50 cm, couleur du sol et des toits |
| 14 | `python scripts/73_arbres.py` | Chaque arbre : place, hauteur, largeur, `docs/rapports/arbres.json` |
| 15 | `python scripts/39_lagon.py`, `39b_barre.py` puis `41_montagnes.py` | Fond et couleur du lagon, houle, rouleaux du récif ; montagnes sans les ombres de la photo |
| 16 | `python scripts/70_sol_textures.py`, `38_matieres.py`, `71_vagues.py`, `72_nuages.py` | Images pour Unreal. `38` télécharge 10 matières Poly Haven (CC0) |
| 16 bis | `python scripts/42_couronne.py` puis `43_port.py` | Image à 4 m des villes voisines ; conteneurs, grues et ouvrages du port |
| 17 | `python scripts/84_ponts.py` puis `78_rues.py` | Ponts, viaduc et passerelle ; marquages, trottoirs, murs, clôtures, piscines, pontons, posés dessus |
| 17 bis | `python scripts/75_arbres_tahiti.py` puis `76_planter.py`, et après `87_volumes.py` `76b_degager.py` et `76c_pieds.py` | 32 modèles d'arbres et de haies, plantation, troncs écartés des murs, pied des arbres |
| 17 quater | `python scripts/85_herbe.py` | Brins d'herbe posés autour de la caméra, là où le sol est déjà de l'herbe. À refaire après `70` ou `84` |
| 17 ter | `python scripts/44_voisins.py` | Villes voisines en volumes légers, arbres jusqu'à 2,5 km autour |
| 18 | `python scripts/80_monuments.py`, `82_toitures.py`, `81_auvents.py` | Cathédrale, mairie, temple de Paofai, Centre Vaima, gare maritime, Assemblée, Présidence et Poste (`86_monuments_2.py`), passerelles de la gare (`86b_passerelles.py`), trémie du boulevard et ouvrages d'amarrage, d'après le laser ; climatiseurs et édicules vus sur les toits ; auvents du centre-ville |
| 18 bis | `python scripts/87_volumes.py`, `97_port.py` puis `89_enseignes.py` | Avancées de toit, balcons, gouttières, appuis, climatiseurs ; échelles, garde-corps et tuyaux des cuves du port ; enseignes à la place des commerces d'OpenStreetMap (ODbL, fichier à part). À refaire après `33` ou `81` |
| 19 | `python scripts/77_objets.py` puis `79_mobilier.py` | 47 modèles de véhicules, bateaux et mobilier, et leur pose |
| 19 bis | `python scripts/83_mobilier_osm.py` | Bancs, bornes et lampadaires d'OpenStreetMap, dans un fichier séparé (ODbL) |
| 19 ter | `python scripts/88_vie.py`, `90_personnages.py`, `91_trottoirs.py` | Voies et voitures qui roulent ; 17 personnages de Microsoft Rocketbox (MIT, 1 Go téléchargé), sans visage ; trottoirs et passants. À refaire après `79`, puis tout ce qui suit. L'application lancée avec `-SansVie` s'en passe, les contrôles aussi |
| 19 quater | `python scripts/95_chaussee.py`, `92_rue.py`, `92b_poser_rue.py`, `93_bati_images.py`, `93_bati.py`, `93c_facades.py`, `94_jardin.py`, `94a_abords.py`, `85_herbe.py champ`, `94b_jardin_poser.py --marina`, `97_gens.py` | Usure de la chaussée et avaloirs ; petit mobilier des rues ; intérieurs, salissures et objets de façade ; port, marina, cours et parcs ; gens assis, à table et aux étals. Dans cet ordre, après `79`, `88` ou `91` |
| 19 quater bis | `python scripts/98_sols.py` | Caniveaux, pied des murs, reprises du goudron, plaques, taches et herbes. Relit les images et le tracé de `70`, `78 rues` et `95`, qui se lancent dans cet ordre, puis les poses de `79`, `91` et `93` : à refaire après l'un d'eux |
| 19 quater ter | `python scripts/98_toits.py`, après `82`, `87` et `93` | Toits : tôles pliées, murets des terrasses, chauffe-eau et panneaux solaires, contrôlés contre le toit modelé |
| 19 quinquies | `python scripts/96_nuit.py`, `96_feux.py` | Lumière des rues la nuit, lanternes et ombres des voitures ; feux tricolores : carrefours d'OpenStreetMap, phases, lignes d'arrêt et mâts, dans leurs propres fichiers (ODbL). En dernier : les mâts évitent tout ce qui est posé. `96_feux.py` est à refaire après `88`, `91` ou `92b`, puis étape `feux` |
| 19 sexies | `python scripts/98_talus.py` | Plantes des talus, bord des routes au-dessus du vide, rigoles, garde-corps. À refaire après `78`, `91` ou `94b`. Import : étape `talus`, après `sol`, `habillage` et `vegetation` |
| – | `python scripts/40_photos.py` | `refs/index.csv`, images de référence, `docs/couverture-photo.md` |

Chaque téléchargement reprend là où il s'est arrêté et note son URL, sa date et son empreinte dans `manifeste.json`.
Si Wikimedia Commons répond « trop de demandes », relancer `python scripts/40_photos.py telecharger` plus tard.

## Construire l'application

Sous Windows, avec Unreal 5.9 et les outils C++ (voir [`docs/installation.md`](docs/installation.md)). Le projet est dans `unreal/` ; tout son contenu
se refait par script, rien ne se modifie à la main dans l'éditeur.

| Ordre | Commande | Produit |
|---|---|---|
| 1 | `python scripts/60_preparer_unreal.py` | Table des bâtiments, textures, surface de la mer |
| 2 | `python scripts/63_construire.py compiler` | Code C++ |
| 3 | `python scripts/63_construire.py importer` | Carte `/Game/Tahiti/Papeete`, par `61_importer_unreal.py`. Avec `--essai` : 1 km². Avec `--etapes=sol,terrain,mer,ciel,vegetation,bati,habillage,jardin,herbe,vie` : seulement ces étapes, et seulement ce qui a changé |
| 4 | `python scripts/63_construire.py exe` | `G:\Tahiti3D\ue\phase2` |
| 5 | `python scripts/62_controle_unreal.py <Tahiti3D.exe>` | `docs/rapports/controle_unreal.json`. Avec `--images` : fluidité, une image par vue et par écran. `62_controle_unreal.py projet --vues` : photographie les vues de `docs/vues.json` sans refaire le .exe |

Mesurer ce qui coûte à chaque image : `63_construire.py exe --mesure` fait en plus un .exe Development qui tient un journal (`G:\Tahiti3D\ue\mesure`), et `python scripts/64_comparer_mesures.py <ce .exe | projet>` compare les réglages (sans la vie, sans l'herbe, sans l'habillage…) sur quatre vues de rue, trois passes entrelacées. `62` accepte aussi `--reglages=nom=valeur,…`, `--sans-habillage` et `--sans-vie`.

Si un programme garde les fichiers du projet ouverts, `TAHITI_PROJET` désigne une copie de `unreal/` où importer et construire.

Diagnostic du PC : `powershell -ExecutionPolicy Bypass -File scripts\verifier-pc.ps1`.

`data/` et `refs/auto/` ne sont pas versionnés.
