# Tahiti 3D : jumeau numérique sous Unreal Engine 5

> Brief d'origine, enregistré tel quel. Ne pas modifier : les écarts et décisions vont dans `journal.md`.

## Objectif
Créer une application Windows (.exe) où l'on survole et explore Tahiti en 3D,
la plus fidèle possible à la réalité, jusqu'aux plus petits détails : relief,
lagon, bâtiments, rues, végétation, lumière.
Ordre : Papeete, puis la zone urbaine, puis toute l'île, puis Moorea.
Priorité 1 : exactitude géographique. Priorité 2 : photoréalisme.

## Règles absolues
1. Ne jamais inventer un relief, un bâtiment, une position ou une hauteur.
   Si une valeur est estimée, marque-la (champ `source_hauteur`).
2. Le déduit ou le générique est permis pour l'habillage (textures,
   végétation, mobilier urbain), à condition d'être répertorié.
3. N'utilise que des données dont la licence le permet. Aucune extraction
   depuis Google Earth, Google Maps ou Street View.
4. Aucune précision annoncée sans mesure. Si une donnée manque, dis-le.
5. Ni visages ni plaques d'immatriculation dans les textures.

## Contexte
- Je suis développeur fullstack (React/TypeScript, PHP), débutant sur Unreal.
- PC Windows, RTX 4080 Super, 32 Go de RAM. WSL2 Ubuntu disponible.
- Tu tournes côté Windows, avec l'éditeur Unreal.

## Données de départ
1. Relief zone urbaine, de Mahina à Paea (LiDAR 2015, 3,2 Go, CC-BY)
   https://static.data.gouv.fr/resources/modeles-numerique-de-terrain-mnt-des-iles-de-la-polyensie-francaise/20200430-210339/mnt-idv-tht-2015-0.tiff
2. Relief de Tahiti (stéréo satellite 2013, 43 Mo, CC-BY), pour l'intérieur
   et la presqu'île
   https://static.data.gouv.fr/resources/modeles-numerique-de-terrain-mnt-des-iles-de-la-polyensie-francaise/20200428-000044/mnt-idv-tht-2013-0.tiff
3. Terre et lagon : LiDAR SHOM « Tahiti SAU 2015 », côte de Papenoo à Maraa
   (1 m et 5 m, EPSG:3297, altitudes NGPF, licence ouverte, à citer
   « Shom-SAU, 2015 » + DOI)
   https://diffusion.shom.fr/donnees/altimetrie-littorale/lidar-polynesie-francaise-tahiti-2015.html
   - Semis de points « sol » et « sursol » séparés.
   - Commande gratuite avec compte : je la fais moi-même, dis-moi
     exactement quoi prendre.
   - Le readme qualifie ses « MNT » de modèles de surface : vérifie s'ils
     contiennent bâti et arbres avant de les utiliser comme sol.
4. Bâtiments : couche « EDI Bati », polygones avec Z, EPSG:4687, 2000 entités
   max par requête, environ 75 000 bâtiments à Tahiti
   https://services.arcgis.com/L4H4rU26VyhEF588/ArcGIS/rest/services/BD_carto_Polyn%C3%A9sie_Fran%C3%A7aise/FeatureServer/17
   - `hauteur_bati` et `nombre_etage` sont quasi vides : ne pas s'y fier.
   - Le Z semble être celui des toits, mais il peut varier fortement dans un
     même contour (Centre Vaima : de 3 à 18 m).
5. Routes, rivières, occupation du sol, points cotés : BD carto (CC-BY, 2020)
   https://www.data.gouv.fr/datasets/base-de-donnees-cartographique-vectorielle
6. Imagerie : aucune photo aérienne ouverte de Papeete identifiée à ce jour.
   - Cherche sur https://www.tefenua.data.gov.pf
   - Le WMTS https://www.tefenua.gov.pf/api/wmts existe, mais ses droits de
     réutilisation ne sont pas établis : pas de téléchargement en masse
     avant d'avoir clarifié la licence.

## Recherche exhaustive
Ces sources sont un point de départ, pas une limite. Cherche par toi-même tout
ce qui peut rapprocher le rendu de la réalité, en français et en anglais, avec
des sous-agents en parallèle, un par domaine. Ne t'arrête pas à la première
source : compare les pistes et garde la meilleure.

Domaines à couvrir :
- Relief : crêtes, falaises, vallées, cascades, couleur des roches et des
  sols, plages de sable noir et de sable blanc
- Lagon et océan : récif, passes, patates de corail, couleur de l'eau, houle,
  marées
- Bâti : formes et couleurs des toits, matériaux, étages, façades
- Bâtiments repères, à modéliser un par un : cathédrale, marché, mairie,
  Centre Vaima, gare maritime, et ceux que tu identifieras
- Rue : revêtements, marquages, trottoirs, lampadaires, poteaux et câbles,
  panneaux, ponts, clôtures, mobilier urbain
- Port : quais, grues, ferries, voiliers, va'a
- Végétation : espèces réelles selon l'altitude et le quartier, hauteur,
  densité, arbres remarquables
- Ciel et lumière : position du soleil, nuages, brume, pluie, éclairage
  nocturne

Où chercher :
- Portails publics : Te Fenua, data.gouv.fr, SHOM, IGN, Météo-France, ISPF
- OpenStreetMap, et photos sous licence libre : Wikimedia Commons, Mapillary,
  Panoramax, Flickr (Creative Commons)
- Travaux scientifiques : Université de la Polynésie française, CRIOBE,
  inventaires botaniques, études du récif
- Documents d'urbanisme et de chantier publics
- Textures et modèles 3D dont la licence autorise l'usage dans Unreal
- État de l'art : océan, végétation tropicale, photogrammétrie, Gaussian
  splatting dans Unreal

Si une source restreinte changerait vraiment le résultat, dis-moi à qui écrire
et prépare le mail.

## Choix techniques (à challenger si tu as une raison solide)
- Unreal Engine 5, version la plus récente compatible avec les plugins retenus
- Données : Python, GDAL, PDAL, scripts rejouables, sorties indépendantes du
  moteur (GeoTIFF, GeoPackage, glTF) pour permettre une version web plus tard
- Terrain : Landscape ou mesh Nanite, World Partition, plugin GeoReferencing
  (EPSG:3297, échelle 1:1, sans exagération verticale). Compare avec Cesium
  for Unreal et justifie ton choix.
- Bâtiments : meshes Nanite générés par script depuis les polygones, avec
  identifiant source, hauteur et `source_hauteur` conservés
- Végétation : PCG, alimenté par le LiDAR sursol et l'occupation du sol
- Lumière : Lumen, Virtual Shadow Maps, Sky Atmosphere, nuages volumétriques,
  soleil calculé selon la date et l'heure de Tahiti
- Automatisation en Python ou C++ partout où c'est possible

## Phase 0 : recherche et audit (commence ici, puis arrête-toi)
Produis :
- `docs/installation.md` : état de mon PC (Unreal, Visual Studio, espace
  disque) et ce que je dois installer
- `docs/sources.md` : pour chaque source, URL, date, couverture, précision,
  licence, apport, et pourquoi elle est retenue ou écartée
- `docs/details.md` : chaque détail à reproduire, classé par impact visuel,
  avec son niveau de preuve (mesuré, observé sur photo, déduit, générique)
- `docs/audit.md` :
  - écart d'altitude entre les reliefs 2013 et 2015 là où ils se recouvrent,
    et méthode de raccord
  - contrôle du point culminant : mont Orohena, 2 241 m attendus
  - part des bâtiments ayant un Z exploitable
  - test sur 100 bâtiments variés de Papeete : hauteur = Z du contour −
    altitude du sol, comparée au LiDAR sursol. Quelle statistique du Z retenir ?
  - options d'imagerie, avec résolution et licence
Termine par ta recommandation, la liste de ce que je dois faire moi-même, et
attends mon feu vert.

## Phase 1 : pilote Papeete, géométrie exacte
Emprise : longitude -149.585 à -149.550, latitude -17.555 à -17.525
(centre-ville, port, front de mer, environ 8 000 bâtiments).
- Terrain et fond du lagon continus, sans couture au rivage
- Bâtiments à leur hauteur calculée, à plusieurs niveaux quand les données le
  permettent
- Montagnes visibles à l'horizon
- Caméra libre du ciel jusqu'à la rue, et mode piéton
- Clic : altitude du point, et pour un bâtiment, hauteur et source
- Premier .exe fonctionnel

## Phase 2 : pilote Papeete, réalisme
- Océan : profondeur réelle du lagon, absorption et diffusion de la lumière,
  houle, écume sur le récif
- Végétation, rues, port, mobilier urbain, toits, façades
- Bâtiments repères modélisés un par un
- Atmosphère, nuages accrochés aux sommets, cycle jour/nuit, éclairage nocturne

Boucle de fidélité, par carrés de 500 m :
1. capture le rendu du ciel, à mi-hauteur et au niveau de la rue
2. compare aux photos disponibles et à celles que je mets dans `refs/`
3. liste les 10 écarts les plus visibles
4. corrige du plus visible au moins visible, puis recommence
Passe au carré suivant quand deux passages de suite ne révèlent plus d'écart
corrigeable avec les données disponibles. Note ce qui reste faux et quelle
donnée ou photo permettrait de le corriger.

## Phase 3 : extension
Zone urbaine de Mahina à Paea, puis toute l'île, puis Moorea.

Arrête-toi à la fin de chaque phase avec un .exe à tester, un bilan honnête et
ce que tu proposes pour la suite.

## Critères d'acceptation
- Altitudes : écart mesuré avec les points cotés de la BD carto, RMSE et pires
  écarts dans `docs/precision.md`, zones 2013 et 2015 séparées
- Bâtiments : 100 % des polygones sources affichés, ou liste des exclus avec
  la raison
- 60 ips en 1440p sur ma machine, upscaling autorisé
- Sources et licences créditées dans l'application

## Méthode
- Commence par enregistrer ce brief dans `docs/brief.md` et crée un `CLAUDE.md`
  court qui y renvoie, pour garder le cap d'une session à l'autre.
- Tiens `docs/journal.md` : décisions, essais ratés, prochaine étape.
- Explique-moi pas à pas tout ce que je dois faire à la main dans l'éditeur.
- Données brutes hors Git, assets Unreal en Git LFS, commits petits, README
  pour tout reconstruire.

## Collecte de photos (phase 0)
Constitue toi-même une photothèque de Tahiti, Papeete en priorité.

- Sources : Mapillary, Panoramax, KartaView, Wikimedia Commons, Flickr
  (Creative Commons), archives publiques (IGN Remonter le temps, Te Fenua),
  et tout autre site dont la licence permet la réutilisation.
- Utilise les API officielles. Si une clé ou un compte est nécessaire,
  dis-moi comment le créer.
- Les moteurs d'images servent à repérer des photos : remonte toujours à la
  page d'origine et vérifie la licence avant de télécharger.
- Range tout dans `refs/auto/`, avec un index `refs/index.csv` : fichier, URL,
  auteur, licence, date, coordonnées, direction de prise de vue, sujet.
- Sépare deux usages : « référence visuelle » et « utilisable en texture ».
  Signale les licences qui imposent des conditions, comme CC BY-SA.
- Produis `docs/couverture-photo.md` : nombre de photos par carré de 500 m
  et par bâtiment repère, zones sans photo, et liste précise des prises de
  vue à demander à quelqu'un sur place (lieu, angle, nombre de photos).
- Pour une photo protégée qui serait vraiment utile, garde seulement le lien
  et l'auteur, et prépare un message de demande d'autorisation.
