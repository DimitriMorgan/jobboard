# Imagerie aérienne et satellite pour Tahiti 3D

Recherche du 22 décembre 2026 : 44 recherches et 2 lectures de page tentées (échouées). Aucune tuile ni donnée téléchargée, personne n’a été contacté.

## 0. À lire avant tout : niveau de preuve

**Aucune page n'a pu être ouverte.** `www.tefenua.gov.pf` et `www.tefenua.data.gov.pf` ont été refusés par le réseau de la session, dont la politique n'autorise que les registres de paquets. Je n'ai pas insisté sur les autres sites. Tout ce qui suit vient donc d'**extraits renvoyés par le moteur de recherche**, jamais d'une lecture de la page.

Conséquences :
- Codes utilisés plus bas : **[E]** = vu seulement dans un extrait de recherche ; **[D]** = déduction ou calcul de ma part ; **[NV]** = non vérifié.
- Les formules entre guillemets sont celles restituées par le moteur. Elles peuvent être tronquées, reformulées ou traduites. **Relire chaque formule sur la page avant de s'y appuyer juridiquement.**
- Pour lever ce blocage : autoriser dans les réglages réseau `www.tefenua.data.gov.pf`, `www.tefenua.gov.pf`, `www.service-public.pf`, `recherche.upf.pf`, `theia.sedoo.fr`, `ids-dinamis.data-terra.org`, ou ouvrir ces pages dans un navigateur (liste en section 5).

## 1. Ce qui change par rapport au brief

1. **Le Pays distingue l'imagerie aérienne de l'imagerie satellite, et c'est la clé.** La section topographie dit avoir ouvert toutes ses données en CC BY 4.0, *sauf* celles issues de capteurs satellites sous licence contraignante. Les mosaïques issues de photos **aériennes** sont citées parmi les produits gratuits. Une orthophoto ouverte de Papeete existe donc peut-être déjà, sur demande. [E]
2. **Une image à 30 cm de Tahiti existe** : Pléiades Neo, annoncée en 2024 par la DAF. Elle est réservée aux institutions. [E]
3. **L'interlocuteur a changé** : la topographie est passée du Service de l'urbanisme à la **Direction des affaires foncières (DAF), cellule Topographie**, au 1er décembre 2020 ou au 1er janvier 2021 selon les pages. Le portail Te Fenua est édité par la **DSI**. Écrire à la DAF, DSI en copie. [E]
4. **Acheter une image ne suffit pas** : les licences Airbus standard limitent à l'usage interne tout produit où l'image reste visible. Un `.exe` distribué avec des toits texturés sortirait de ce cadre. [E pour la règle, D pour l'application au projet]

## 2. Tableau des options

« Hors ligne » = embarquer l'image ou des textures qui en sont tirées dans le `.exe`.

| # | Option | URL | Date | Couverture | Résolution | Licence | Hors ligne | Coût | Décision | Preuve |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Mosaïques DAF issues de photos aériennes (« ORTHO »)** | [Nos services](https://www.service-public.pf/daf/cellule-topo_nosservices/), [catalogue 2019](https://www.service-public.pf/daf/wp-content/uploads/sites/42/2021/03/SU-section-topo-brochure-2019-v.8-light-1.pdf) | Des mosaïques de Tahiti existent pour 1981, 2007, 2010, 2011, 2013, 2014, 2015, 2017, 2020. 2017 est du WorldView-3, donc satellite. Origine des autres non établie | Tahiti ; **couverture de Papeete non confirmée** | « 5 à 50 cm » (page récente) ou « 30 à 50 cm » (ancienne fiche) | CC BY 4.0 annoncée pour les données de la section hors satellite | Oui si CC BY 4.0 confirmée | Gratuit annoncé | **RETENUE, priorité 1** : demander le millésime aérien le plus récent sur Papeete | [E] |
| 2 | **Mosaïque Pléiades Neo, DAF** | [Présentation DAF, GEOS-PF 2024](https://recherche.upf.pf/wp-content/uploads/2024/11/GEOS-PF_P1.2_DAF_Referentiels-cartographiques-de-la-Polynesie-francaise.pdf) | 2024 | Tahiti, Moorea, Raiatea, Bora Bora | 30 cm | Licence institutionnelle « UIA ». Conventions exigées | Non sans accord écrit | Accord à négocier | **À DEMANDER, priorité 2** : meilleure donnée repérée, mais le Pays ne peut sans doute pas l'accorder seul [D] | [E] |
| 3 | Mosaïques Pléiades, DAF | même présentation | 2022-2023, puis 2024 | 48 îles (12 700 km²), puis 59 îles | 50 cm | Licence « UIA » | Non sans accord | Idem | Repli de l'option 2 | [E] |
| 4 | WMTS Te Fenua, fond d'imagerie (`TEFENUA:FOND`) | [API TeFenua](https://www.tefenua.data.gov.pf/pages/api-tefenua) | Non établie | Polynésie | Non établie | **Licence non établie** pour cette couche | Non | Gratuit en consultation | **ÉCARTÉE** pour l'extraction ; consultation visuelle seulement | [E] |
| 5 | WMTS « Fond léger Tefenua » | [Fiche](https://cdn.arcgis.com/home/item.html?id=7526b1cbd80f42899abb464f1a00e8ac) | Non établie | Polynésie | Sans objet | Licence Ouverte Etalab 2.0 | Oui selon la licence | Gratuit | **ÉCARTÉE** : décrite comme un fond neutre, rien n'indique une photo | [E] |
| 6 | **Orthomosaïque Route du Sud** | [Fiche](https://www.tefenua.data.gov.pf/maps/e7871ea0dbba4545b799c85a15517b82/about) | 2020 | Chantier routier ; **emprise non établie, Papeete non mentionnée** | 7 cm (fiche) ou 15 cm (présentation DAF) | « Custom License », contenu non affiché : **licence non établie** | À confirmer | Gratuit en consultation | **À VÉRIFIER** : utile en phase 3 pour calibrer toits et routes ; prouve que la DAF publie déjà une ortho très fine | [E] |
| 7 | Photothèque aérienne DAF, clichés depuis 1955 | [Nos services](https://www.service-public.pf/daf/cellule-topo_nosservices/) | 1955 et après | Polynésie, 27 000 ou 30 000 clichés selon la page ; emprises en shapefile | Variable | Citée parmi les produits gratuits ; CC BY 4.0 annoncée | Oui si confirmée | Gratuit annoncé | **RETENUE en complément** : demander le shapefile des emprises pour trouver les vols récents sur Papeete | [E] |
| 8 | data.gouv.fr, section Cadastre-Topographie | [Organisation](https://www.data.gouv.fr/organizations/section-cadastre-topographie-de-la-polynesie-francaise) | Jusqu'en 2025 | Polynésie | Sans objet | CC BY (MNT, BD carto) | Oui | Gratuit | **Aucune imagerie** parmi les 12 jeux de données | [E] |
| 9 | IGN BD ORTHO, Ortho-Express, BD ORTHO Historique | [BD ORTHO](https://geoservices.ign.fr/bdortho), [Ortho-Express](https://cartes.gouv.fr/rechercher-une-donnee/dataset/IGNF_ORTHO-EXPRESS), [Historique](https://www.data.gouv.fr/datasets/bd-ortho-r-historique) | Sans objet | **Polynésie française exclue** des trois | Sans objet | Sans objet | Sans objet | Sans objet | **ÉCARTÉES** | [E] |
| 10 | IGN Remonter le temps, photos anciennes | [CGU](https://remonterletemps.ign.fr/cgu) | Archives | **Présence de clichés de Tahiti non établie** | Clichés bruts, non orthorectifiés | Licence Ouverte 2.0 | Oui | Gratuit | **SECONDAIRE** : intérêt historique, à contrôler sur le site | [E] |
| 11 | DINAMIS : Pléiades, Pléiades Neo, SPOT 6-7 | [Utilisateurs éligibles](https://dinamis.data-terra.org/en/eligible-users/), [Charte 2025](https://theia.sedoo.fr/wp-content-theia/uploads/sites/6/2026/01/DINAMIS-Charte_V2025_FR.pdf) | Continu ; Neo renouvelé jusqu'en 2027 | Mondiale, sur demande | 30 cm, 50 cm, 1,5 m [NV pour SPOT] | Licence institutionnelle, usage non commercial | Non pour l'image ; extraits de 500 x 500 pixels au plus | Budget public limité, pas un droit | **ÉCARTÉE en direct** : réservée aux entités publiques, au privé sous conditions. Possible via un partenaire public | [E] |
| 12 | SPOT World Heritage | [CNES](https://regards.cnes.fr/html/swh/Home-swh3.html), [Theia](https://www.theia-land.fr/blog/produits/spot-world-heritage) | 1986-2015 [NV] | Tahiti non confirmée | 2,5 à 20 m [NV] | **Contradictoire** : Etalab 2.0 selon le CNES, non commercial selon Theia | À confirmer | Gratuit | **ÉCARTÉE** : trop ancienne et trop grossière | [E] |
| 13 | Vantor (ex-Maxar) Open Data | [AWS](https://registry.opendata.aws/maxar-open-data/) | Par catastrophe | Tonga 2022 présent ; **aucun événement trouvé pour Tahiti** | 30-50 cm [NV] | CC BY-NC 4.0 | Oui, non commercial | Gratuit | **ÉCARTÉE** faute de couverture | [E] |
| 14 | **Sentinel-2** | [Licence](https://ads.atmosphere.copernicus.eu/licences/ec-sentinel) | Continu | Toute l'île et Moorea [NV] | 10 m | Libre, commercial compris, avec mention obligatoire | **Oui** | Gratuit | **RETENUE immédiatement** pour la teinte générale (île, lagon, végétation) ; inutile pour toits et rues | [E] |
| 15 | Landsat | Non consulté | Continu | Mondiale [NV] | 15-30 m [NV] | **Licence non établie** dans cette recherche ; réputée domaine public [NV] | Probable [NV] | Gratuit [NV] | **ÉCARTÉE** : moins fin que Sentinel-2 | [NV] |
| 16 | Planet NICFI | [FAQ](https://assets.planet.com/docs/NICFI_General_FAQs.pdf) | Septembre 2020 à janvier 2025 selon une FAQ | **Polynésie française dans la liste** | Environ 4,8 m [NV] | Licence propre, non commerciale | Non établi | Gratuit | **ÉCARTÉE** : programme apparemment clos, non commercial, trop grossier | [E] |
| 17 | Umbra Open Data (radar) | [AWS](https://registry.opendata.aws/umbra-open-data/) | Continu | Tahiti non confirmée | Submétrique [NV] | CC BY 4.0, « modifiée » selon un catalogue tiers | Oui | Gratuit | **ÉCARTÉE** : image radar, sans couleur | [E] |
| 18 | OpenAerialMap | [Mentions légales](https://openaerialmap.org/legal/), [navigateur](https://imagery.hotosm.org) | Variable | **Aucun vol trouvé sur Tahiti ; absence non prouvée** | Variable | Par image : CC BY, CC BY-SA ou CC BY-NC 4.0 | Selon l'image | Gratuit | **À CONTRÔLER** sur la carte (2 minutes) | [E] |
| 19 | Esri World Imagery | [Fiche](https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9) | Variable | Mondiale | Variable | Propriétaire : « not intended to be used to export tiles for offline ». L'export Wayback est réservé à ArcGIS | **Non** | Sans objet | **ÉCARTÉE** | [E] |
| 20 | Bing / Azure Maps | [Conditions utilisateur](https://www.microsoft.com/en-us/maps/bing-maps/product/enduserterms) | Variable | Mondiale | Variable | Interdit de « copy, cache, or retain any maps, routes, images, or other data » | **Non** | Sans objet | **ÉCARTÉE** | [E] |
| 21 | Mapbox Satellite | [Conditions](https://www.mapbox.com/legal/tos) | Variable | Mondiale | Variable | Interdit de « trace […] or otherwise derive or extract data from Mapbox maps, including satellite imagery », sauf contrat Enterprise (vu dans les conditions d'un produit annexe) | **Non** ; clause générale non relue | Sans objet | **ÉCARTÉE** | [E] |
| 22 | **Achat Pléiades Neo ou WorldView-3** | [Tarif LandInfo, janvier 2026](https://landinfo.com/wp-content/uploads/Imagery_LandInfo_202601-1.pdf) | Archive ou commande | À la demande | 30 cm | Licence commerciale : usage interne si l'image reste visible | **Non en diffusion** sous licence standard | Voir section 3.6 | **PLAN C**, seulement avec extension de licence écrite | [E] |
| 23 | **Campagne drone sur le pilote** | [SEAC](https://www.seac.pf/aeronefs-telepilotes/) | À programmer | 12,3 km² [D], ou quartiers repères | Quelques cm [NV] | Droits à se faire céder par contrat | **Oui** | **Non établi**, devis nécessaire | **PLAN B**, le plus sûr juridiquement et le seul utile pour les façades | [E] |

## 3. Détails par question

### 3.1 Te Fenua et DAF

**Ouverture des données.** Selon les pages de la cellule Topographie, elle a ouvert l'ensemble de ses données sous licence « Creative Commons Attribution 4.0 International » (arrêté n° 501 CM du 29 mars 2018, modifié par l'arrêté n° 2633 CM du 24 décembre 2020). Les données de capteurs satellites soumises à une licence contraignante restent accessibles de façon limitée à certains partenaires de l'administration. Vu dans des extraits de [Cellule TOPO, accueil](https://www.service-public.pf/daf/cadastre/cellule-topo_accueil/) et du [catalogue 2019](https://www.service-public.pf/daf/wp-content/uploads/sites/42/2021/03/SU-section-topo-brochure-2019-v.8-light-1.pdf). Texte des arrêtés non trouvé. [E]

**Formule la plus importante du dossier** [E], rattachée aux pages `service-public.pf` sans que l'extrait permette de dire laquelle (candidates : [Nos services](https://www.service-public.pf/daf/cellule-topo_nosservices/), le catalogue 2019, l'[annonce open data](https://www.service-public.pf/dgen/open-data-diffusion-des-documents-topographiques-au-service-de-lurbanisme/)) :
> « Les autres produits concernés par la gratuité sont les données raster telles que les Modèles Numériques de Terrain (MNT), les ombrages (OMBRE), les cartes raster (RASTER), les photos aériennes d'archive (PHOTOTHEQUE) et les mosaiques (ORTHO) issues de photos aériennes. »

**Imagerie satellite** [E], pages de la cellule Topographie :
> « L'imagerie satellitaire dispose de droits spécifiques cadrant son utilisation principalement pour les services du Pays et dans le cadre de prestation réalisée pour le Pays. »

Les mêmes pages indiquent une résolution de 30 cm à 1 m et l'obligation d'établir des conventions.

**Mosaïques repérées.** Les rapports [Géolithe](https://www.service-public.pf/dca/wp-content/uploads/sites/26/2023/07/GEOLITHE_Rapport-1_Tiarei-Mahaena-Afaahiti-Pueu.pdf) et [Fugro](https://www.service-public.pf/dca/wp-content/uploads/sites/26/2023/07/FUGRO_Phase-1_Faaone-et-Hitiaa.pdf) citent des fichiers `MOS_IDV_THT_<année>_0.ecw`. Géolithe les nomme « orthophotographies », Fugro « images satellite » : **leur origine, donc leur licence, reste à demander millésime par millésime**. L'étude [Vaitepiha 2019](https://www.service-public.pf/dca/wp-content/uploads/sites/26/2023/07/2019_Vaitepiha.pdf) indique que 2017 est du WorldView-3. Ces rapports portent sur la côte est : rien ne prouve que chaque mosaïque couvre Papeete. [E]

La présentation DAF de 2024 mentionne aussi 230 orthomosaïques satellites (30-50 cm) « avec droits pour la PF », des flux web pour les adhérents DINAMIS et des paquets de tuiles hors connexion. Destinataires de ces paquets non précisés. [E]

**WMTS** `https://www.tefenua.gov.pf/api/wmts`. La DSI le présente comme pouvant servir de fond à des applications tierces ([présentation DSI, 2024](https://recherche.upf.pf/wp-content/uploads/2024/11/GEOS-PF_P1.3_DSI_Te-Fenua.pdf)) et son exemple de code affiche l'attribution « Tefenua © Polynésie française ». Une attribution dans un exemple n'est pas une licence. La seule licence trouvée (Etalab 2.0) concerne la couche « Fond léger », pas l'imagerie. En 2019, un message de la [liste OSM talk-fr](https://lists.openstreetmap.org/pipermail/talk-fr/2019-March/092133.html) décrivait ces couches comme consultables en lecture seule. **Conclusion : réutilisation de l'imagerie, extraction et usage hors ligne non établis, donc pas de téléchargement.** [E]

**Contacts** [E], à revérifier avant envoi :
- DAF, dont relève la cellule Topographie : `daf.direction@foncier.gov.pf`. Une autre page donne `direction.daf@administration.gov.pf` et le 40 47 18 18. Adresse : immeuble Te Fenua Mā'ohi, B.P. 114, Papeete.
- Adresse directe de la cellule Topographie : non trouvée ; voir [Notre équipe](https://www.service-public.pf/daf/cellule-topo_notre-equipe/).
- DSI, éditrice du portail Te Fenua : adresse non trouvée.

### 3.2 data.gouv.fr
Aucun jeu d'imagerie. Le plus proche est le MNT, produit à partir de couples stéréoscopiques, en CC BY. [E]

### 3.3 IGN
- BD ORTHO, Ortho-Express et BD ORTHO Historique excluent explicitement la Polynésie française. [E]
- Couches Pléiades de la Géoplateforme : aucune couverture de Tahiti trouvée. L'[ORTHO SAT](https://cartes.gouv.fr/rechercher-une-donnee/dataset/IGNF_ORTHO-SAT) n'a pas pu être contrôlée. **Non établi.**
- Remonter le temps : cartes et photos réutilisables sous « licence ouverte version 2.0 » (Etalab), selon les [CGU](https://remonterletemps.ign.fr/cgu). [E] Les clichés touchant une zone interdite de captation (ZICAD) sont retirés. Présence de Tahiti non établie. Le fonds local de la DAF paraît plus prometteur.

### 3.4 DINAMIS et licences Pléiades
- **Qui y a droit** : entités publiques (État, collectivités, territoires), où qu'elles soient ; R&D privée sous conditions ; prestataires privés dans le cadre d'une commande publique. Un particulier ou une application commerciale n'entre dans aucun cas repéré. [E, D pour la conclusion]
- **Usage hors licence** : la charte 2025 prévoit une demande détaillée adressée à DINAMIS, qui consulte le fournisseur. [E]
- **Produit dérivé** : la [licence ISIS Pléiades V4](https://theia.sedoo.fr/wp-content-theia/uploads/sites/6/2026/01/Licence-ISIS-Pleiades-V4-FR.pdf) le décrit comme irréversible et ne contenant aucune donnée image du produit d'origine. Il peut être distribué librement, mais pas commercialisé. Les modèles de terrain sont traités à part. [E]

**Conséquence pour le projet [D], à faire confirmer par écrit :** une texture de toit reconnaissable reste de l'image, donc interdite de diffusion. En revanche, une *couleur moyenne par bâtiment*, un masque de végétation ou une classification des toits semblent entrer dans le « produit dérivé ». Cela suffirait à colorer correctement les 8 000 bâtiments du pilote avec des matériaux génériques. À demander si l'orthophoto elle-même est refusée.

### 3.5 Licence Sentinel-2
Une [fiche de l'UE](https://www.eeas.europa.eu/sites/default/files/general_factsheet_03122018_0_1_0.pdf) indique qu'il n'y a aucune restriction d'utilisation, de reproduction, de redistribution ou d'adaptation, à des fins commerciales ou non. Mention à afficher dans l'application après traitement : « Contains modified Copernicus Sentinel data [année] ». [E]

### 3.6 Coût d'une image achetée
Prix unitaires : [LandInfo, janvier 2026](https://landinfo.com/wp-content/uploads/Imagery_LandInfo_202601-1.pdf), en dollars, plusieurs paliers dont la signification n'a pas pu être lue. [E] Totaux calculés par moi. [D] Île complète comptée à 1 045 km² [NV].

| Produit | Prix au km² | Pilote (minimum facturé) | Toute l'île de Tahiti |
|---|---|---|---|
| Pléiades 50 cm, archive | 12,50 à 37,50 $ | 313 à 938 $ (25 km²) | 13 000 à 39 000 $ |
| Pléiades 50 cm, commande | 21,25 à 62,50 $ | 2 125 à 6 250 $ (100 km²) | 22 000 à 65 000 $ |
| Pléiades Neo 30 cm, archive | 22,50 à 55 $ | 563 à 1 375 $ (25 km²) | 24 000 à 57 000 $ |
| Pléiades Neo 30 cm, commande | 32,50 à 82,50 $ | 3 250 à 8 250 $ (100 km²) | 34 000 à 86 000 $ |
| WorldView-3 30 cm, archive | 25,50 à 45 $ | 638 à 1 125 $ (25 km²) | 27 000 à 47 000 $ |

15 km² sont facturés comme 25 km². Les paliers bas correspondent en partie à du panchromatique (noir et blanc) : pour de la couleur, compter plutôt le milieu ou le haut de la fourchette [D]. Aucun tarif public en euros trouvé. **Le prix n'inclut pas le droit de distribuer l'image dans une application.**

Licence Airbus : les produits contenant l'image sont réservés aux besoins internes ; les produits dérivés sans image sont librement distribuables ([EULA SPOT/Pléiades 2023](https://assets.planet.com/docs/Geomatics_EULA_SPOT_PLEIADES_2023.1.pdf), [licence standard 2019](https://www.intelligence-airbusds.com/files/pmedia/public/r51461_9_standard-licence-livinglibrary-210319.pdf)). Aucune clause trouvée sur les jeux ou la visualisation 3D. [E]

### 3.7 Drone à Papeete
- **Cadre** : règles européennes applicables en Polynésie depuis fin 2020, complétées par des arrêtés nationaux ; exploitant enregistré sur AlphaTango ([SEAC](https://www.seac.pf/aeronefs-telepilotes/)). [E]
- **Zone peuplée** : déclaration au Haut-commissariat, via AlphaTango ou `drones@polynesie-francaise.pref.gouv.fr`. Le site du SEAC donne **deux délais contradictoires, 5 et 10 jours** : retenir 10. Agglomérations définies par l'arrêté n° HC779 du 23 mai 2025. [E]
- **Tahiti-Faa'a** : aérodrome contrôlé tout proche. Un [blog local](https://droneintahiti.com/drone-tahiti-polynesie-reglementation-2025-2026.php) indique une demande via Clearance au moins 8 jours avant. Certains scénarios préautorisés européens (PDRA) exigent un espace non contrôlé. **Limites exactes de la zone et hauteur autorisée sur le centre-ville non établies** : à demander au SEAC et sur le visualisateur du SIA. [E]
- **Zones interdites de captation (ZICAD)** : [dérogation](https://www.polynesie-francaise.pref.gouv.fr/Demarches/Activites-reglementees/Autorisation-derogatoire-pour-une-ZICAD) à demander au moins deux mois avant. Présence d'une ZICAD dans l'emprise (installations militaires du port par exemple) à vérifier. [E, NV pour l'emprise]
- **Prestataires** : [Immovision Tahiti](https://www.immovisiontahiti.com/construction-architecture/) annonce orthophotos géoréférencées et modèles 3D (page ancienne) ; [Tahiti Aerial View](https://tahititourisme.com/en-us/business/tahiti-aerial-view/) fait de la prise de vue, sans photogrammétrie confirmée. Aucun géomètre-drone local confirmé, aucun prix trouvé. [E]
- **À prévoir au contrat** [D] : cession des droits (reproduction, adaptation, diffusion en application), floutage des visages et plaques, calage en EPSG:3297, livraison des photos brutes et des poses.

## 4. Recommandation classée

1. **Écrire à la DAF maintenant** (courriel A) : c'est gratuit et peut débloquer tout le projet. La question décisive est : *quel est le millésime le plus récent issu de photos aériennes couvrant Papeete, à quelle résolution, et relève-t-il de la CC BY 4.0 ?*
2. **Dans le même courriel**, demander l'usage de la mosaïque Pléiades Neo 2024 et, à défaut, l'autorisation d'en tirer seulement des attributs (couleur de toit, masque de végétation).
3. **Sans attendre, construire la chaîne avec Sentinel-2** pour la teinte de l'île, du lagon et des forêts. Garder l'orthophoto comme une couche remplaçable, avec un indicateur de source par bâtiment.
4. **Plan B, en l'absence de réponse utile : devis de drone** sur une petite zone (front de mer, marché, cathédrale, Vaima) plutôt que sur les 12,3 km². C'est la seule piste de ce dossier qui donne aussi les façades.
5. **Plan C : achat d'une archive 30 cm** (environ 560 à 1 375 $ pour le pilote), uniquement avec un accord écrit sur la diffusion ou pour n'en extraire que des attributs.

**À ne pas utiliser** : extraction du WMTS Te Fenua, Esri, Bing, Mapbox, Google.

**Conséquence sur la phase 1** : aucune. La géométrie du pilote ne dépend pas de l'imagerie. Le blocage porte sur la couleur en phase 2.

## 5. À vérifier dans un navigateur (environ 20 minutes)

1. [Nos services](https://www.service-public.pf/daf/cellule-topo_nosservices/) et [accueil de la cellule](https://www.service-public.pf/daf/cadastre/cellule-topo_accueil/) : copier la phrase sur les mosaïques « ORTHO » et celle sur les capteurs satellites.
2. [Fiche Route du Sud](https://www.tefenua.data.gov.pf/maps/e7871ea0dbba4545b799c85a15517b82/about) : ouvrir « View license details », noter l'emprise.
3. [Présentation DAF 2024](https://recherche.upf.pf/wp-content/uploads/2024/11/GEOS-PF_P1.2_DAF_Referentiels-cartographiques-de-la-Polynesie-francaise.pdf) : diapositives sur les orthomosaïques et les tuiles hors connexion.
4. `https://www.tefenua.gov.pf` : mentions légales et conditions du visualiseur.
5. [OpenAerialMap](https://imagery.hotosm.org) et [Remonter le temps](https://remonterletemps.ign.fr/) : centrer sur Papeete.

## 6. Projets de courriels (non envoyés)

### Courriel A : DAF, cellule Topographie (copie DSI)

**À :** `daf.direction@foncier.gov.pf` (à revérifier)
**Copie :** [adresse de la DSI, à relever sur le portail Te Fenua]
**Objet :** Réutilisation d'une orthophotographie de Papeete dans une application 3D

> Bonjour,
>
> Je développe une application de visualisation 3D de Tahiti, qui permet de survoler l'île dans un environnement fidèle aux données géographiques. La première étape porte sur le centre de Papeete (longitude -149,585 à -149,550, latitude -17,555 à -17,525), avant une extension à la zone urbaine, à toute l'île, puis à Moorea.
>
> Le relief et les bâtiments proviennent déjà de vos données ouvertes (MNT et BD carto), qui seront créditées dans l'application. Il me manque une orthophotographie pour restituer les couleurs réelles des toits, des rues et de la végétation.
>
> **1. Mosaïques issues de photos aériennes**
> J'ai compris que les mosaïques issues de photos aériennes font partie de vos données ouvertes, sous licence Creative Commons Attribution 4.0. Pourriez-vous me dire :
> - quel est le millésime le plus récent couvrant Papeete, et avec quelle résolution ;
> - si cette licence s'y applique bien ;
> - comment en obtenir le fichier, de préférence en GeoTIFF ou en ECW ?
>
> **2. Mosaïques issues d'images satellites**
> Si aucune mosaïque aérienne récente ne convient, une autorisation est-elle possible pour la mosaïque satellite la plus récente, notamment Pléiades Neo à 30 cm ? Si l'accord d'un tiers est nécessaire (Airbus, CNES ou DINAMIS), pourriez-vous m'indiquer à qui m'adresser ?
>
> **Usage prévu**
> - Application Windows de visualisation 3D, [gratuite / payante], destinée à [usage personnel / public].
> - Fonctionnement hors ligne : l'image serait intégrée à l'application, et non lue depuis vos serveurs.
> - Produits dérivés : l'image serait découpée, corrigée en couleur et transformée en textures pour le sol et les toits.
> - Aucune redistribution du fichier d'origine.
> - Attribution affichée dans l'application, selon la formule de votre choix.
> - Visages et plaques d'immatriculation rendus illisibles s'ils étaient identifiables.
>
> Si l'intégration de l'image n'est pas possible, pourrais-je au moins en tirer des informations sans image, comme la couleur moyenne de chaque toit ou un masque de végétation ?
>
> Enfin, l'imagerie du service WMTS de Te Fenua peut-elle être réutilisée, et à quelles conditions ? Je n'ai téléchargé aucune tuile dans l'attente de votre réponse.
>
> Je peux vous fournir une présentation du projet et signer une convention si nécessaire.
>
> Je vous remercie par avance de votre réponse.
>
> [Prénom Nom]
> [Statut ou structure]
> [Adresse électronique]
> [Téléphone]

### Courriel B : DINAMIS

À envoyer de préférence **après** la réponse de la DAF : sans partenaire public, un refus est probable. Le courriel est utile surtout si la DAF renvoie vers le détenteur des droits.

**À :** [adresse de contact à relever sur https://dinamis.data-terra.org]
**Objet :** Conditions d'utilisation d'images Pléiades de Tahiti dans une application 3D

> Bonjour,
>
> Je développe une application de visualisation 3D de Tahiti, qui commence par le centre de Papeete (environ 12 km²). Une mosaïque Pléiades Neo de l'île aurait été réalisée en 2024 pour la Polynésie française et serait référencée dans DINAMIS.
>
> Je ne suis pas [ou : ma structure n'est pas] adhérent(e) à DINAMIS. Je souhaite connaître les possibilités avant toute demande formelle :
>
> 1. Une telle application peut-elle accéder à ces images, directement ou en partenariat avec un organisme public adhérent, par exemple la Direction des affaires foncières de la Polynésie française ?
> 2. La licence permet-elle d'intégrer à une application fonctionnant hors ligne des textures tirées de l'image, avec la mention de copyright requise et sans diffuser le fichier d'origine ?
> 3. À défaut, une couleur moyenne par bâtiment, un masque de végétation ou une classification des toits sont-ils des produits dérivés librement diffusables ? Est-ce également le cas dans une application payante ?
> 4. Si cet usage sort du cadre de la licence, pouvez-vous transmettre une demande d'exception au fournisseur, ou m'indiquer le bon interlocuteur chez Airbus Defence and Space ou au CNES ?
>
> L'application serait [gratuite / payante] et destinée à [usage personnel / public]. Les crédits exigés y seraient affichés.
>
> Je vous remercie par avance de votre réponse.
>
> [Prénom Nom]
> [Statut ou structure]
> [Adresse électronique]
> [Téléphone]

## 7. Ce qui reste incertain

- Existence d'une orthophoto **aérienne récente** couvrant Papeete : probable, non prouvée. C'est l'inconnue principale.
- Texte exact de toutes les licences : aucune page lue directement.
- Origine (avion ou satellite) des mosaïques 1981 à 2020, hors 2017.
- Sens exact de « licence UIA » : je l'interprète comme la licence des utilisateurs institutionnels autorisés de Pléiades [D].
- Emprise et licence de l'orthomosaïque Route du Sud.
- Zone de contrôle de Faa'a au-dessus du centre-ville, ZICAD éventuelles, prix d'un vol.
