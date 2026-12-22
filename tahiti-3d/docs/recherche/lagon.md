# Lagon et océan : recherche documentaire

Date de la recherche : 22 décembre 2026. Domaine : récif, passes, patates de corail, couleur de l'eau, houle, marées, océan dans Unreal.

## À lire d'abord : ce que valent ces informations

- **Aucune page n'a pu être ouverte.** La lecture directe a échoué sur `diffusion.shom.fr` et `www.data.gouv.fr`, hors des domaines autorisés de la session. Les autres sites n'ont pas été essayés.
- Tout vient donc d'**extraits de recherche** : 31 recherches, dont une en mode étendu. Ces extraits sont en partie des résumés automatiques et contiennent des erreurs, signalées ici quand je les ai repérées.
- Conséquence : **toute licence et tout chiffre sont à relire sur la page d'origine avant d'entrer dans `sources.md`.**
- Aucune donnée n'a été téléchargée. Aucune photo n'a été regardée. Rien ne vient de Google Earth, Maps ou Street View (deux adresses du catalogue Earth Engine sont apparues dans les résultats ; elles ne sont pas utilisées).

Niveaux de vérification :
- **E** : vu seulement dans un extrait de recherche
- **T** : seul le titre ou l'adresse a été vu, contenu inconnu
- **B** : donné par le brief, non revérifié
- **C** : calculé ici à partir de valeurs E

## (a) Sources

### 1. Bathymétrie

| Source | Date | Couverture | Résolution, précision, zéro | Licence | Apport | Décision | Vérif. |
|---|---|---|---|---|---|---|---|
| **LiDAR Shom « Tahiti SAU 2015 »** V.20160630. [Page produit](https://diffusion.shom.fr/lidar-polynesie-francaise-tahiti-2015.html), [readme](https://services.data.shom.fr/static/specifications/Readme-Produit-LPF-Maritime-SAU-TAHITI2015_V20160630.pdf), [fiche](https://services.data.shom.fr/geonetwork/srv/api/records/BATHYMETRIE_L3D_LIDAR_POLYNESIE_TAHITI_2015.xml) | Levé du 10 au 26 juin 2015 | Nord-ouest de Tahiti (E), de Papenoo à Maraa (B). 190 dalles MNT de 1 km² par résolution, 190 dalles « sol », 126 « sursol » | MNT 1 m et 5 m (ASC), semis XYZ. EPSG:3297. NGPF, positif vers le haut (lu dans le readme de la Taharuu). RIEGL VQ-820-G, petits fonds : 3 à 4 pts/m², vertical < 40 cm et planimétrie < 200 cm à 95 %. LADS mk3, plus profond : 0,04 pt/m², vertical < 50 cm, planimétrie < 280 cm | « licence ouverte Etalab 2.0 » selon l'extrait de la fiche ; citation « Shom-SAU, 2015 » + DOI (DOI de Tahiti non vu). Pas pour la navigation | Fond du lagon, platier, pente externe, passes | **Retenue**, source principale de Papeete | E |
| **Lien groupé du même produit** : [adresse INSPIRE](https://services.data.shom.fr/INSPIRE/telechargement/prepackageGroup/L3D_LIDAR_POLYNESIE_TAHITI_2015_PACK_DL) | – | – | – | Comme ci-dessus | Pourrait éviter la commande avec compte | À ouvrir | T |
| **MNT topo-bathymétrique côtier de Tahiti, Shom** : [page](https://diffusion.shom.fr/donnees/bathymerie/mnt-topo-bathymetrique-cotier-de-tahiti.html), [data.gouv](https://www.data.gouv.fr/datasets/mnt-topo-bathymetrique-cotier-de-tahiti) | Édition 2.0, 2023 | Lagons de Tahiti jusqu'à l'isobathe 100 m | Environ 20 m, WGS84. Deux versions : niveau moyen (NM) et plus basses mers astronomiques (PBMA). Le catalogue mélange « MSL » et « LAT » : contrôler le fichier reçu | « Licence Ouverte » ; citer « Shom, 2023 » + `10.17183/MNT_COTIER_TAHITI_METEO-FRANCE_20m_WGS84` | Tout le lagon hors emprise LiDAR | **Retenue** en complément. Trop grossière pour les patates | E |
| **MNT de façade Tahiti et Moorea, Shom** : [data.gouv](https://data.gouv.fr/en/datasets/mnt-bathymetrique-de-facade-de-tahiti-et-moorea), [fiche](https://services.data.shom.fr/geonetwork/adm/api/records/MNT_FACADE_TAHITI_MOOREA_100m_WGS84.xml) | Citation « Shom, 2023 » | 10 km autour des deux îles | 0,001° (environ 100 m), NM ou PBMA | « Data may be freely used providing that the source is mentioned. » Une fiche dit Licence Ouverte 2.0, une autre « License Not Specified » | Large et chenal Tahiti-Moorea | **Retenue** pour le large, licence à confirmer | E |
| **MNT côtier de Moorea 20 m** : [data.gouv](https://www.data.gouv.fr/datasets/mnt-topo-bathymetrique-cotier-de-moorea) | Non relevée | Moorea | Environ 20 m | Non établie | Phase 3 | À garder | T |
| **LiDAR Shom Moorea 2015** V.20171015 : [readme](https://services.data.shom.fr/static/specifications/Readme-Produit-maritime-MOO2015_V20171015.pdf) | 2015 | Moorea | Topographie < 30 cm, bathymétrie < 40 cm à 95 %. RGPF, NGPF | Non établie (l'extrait lu portait sur Bora Bora) | Phase 3 | À garder | E |
| **Levés multifaisceaux Shom** : [data.gouv « Bathymétrie »](https://www.data.gouv.fr/datasets/bathymetrie) | Après 2005 | **Aucun lot identifié pour le port ou les passes de Papeete** | Un identifiant par levé, du type S201603800 | « licence ouverte (version 2.0 d'avril 2017) » pour la série | Précision dans la rade et la passe | **Non trouvée** : à demander au Shom | E |
| **GEBCO_2026** : [page](https://www.gebco.net/data-products-gridded-bathymetry-data/gebco2026-grid), [conditions](https://www.bodc.ac.uk/data/documents/nodb/289621/) | 2026 | Monde | 15 secondes d'arc, soit environ 440 × 460 m ici (C). Niveau moyen supposé, WGS84 | « placed in the public domain and may be used free of charge », avec mention de la source | Horizon au-delà des 10 km | **Retenue** pour le très large seulement | E |
| **Allen Coral Atlas, bathymétrie** : [ressources](https://allencoralatlas.org/resources/) | © 2018-2023 | Fonds visibles depuis le satellite. Couverture de Tahiti non vérifiée | GeoTIFF. Profondeur limite et précision non trouvées | « licensed CC BY 4.0 » | Contrôle là où il n'y a que 20 m | **Secondaire**, moins fiable qu'un levé | E |

**Passe de Papeete : l'état 2015 n'est peut-être plus le bon.**
- Profondeur moyenne de 12,5 m avant travaux, creusement envisagé dès 2020 ([LNC](https://www.lnc.nc/article/pacifique/polynesie-francaise/le-creusement-de-la-passe-de-papeete-prevu-en-2020), E).
- Projet plus récent : de 12 à 14,80 m de profondeur et de 110 à 130 m de large, à l'horizon 2027 ([Outremers 360](https://outremers360.com/bassin-pacifique-appli/serie-ports-en-outre-mer-6-6-en-2024-le-port-autonome-de-papeete-augmente-son-trafic-de-3-4-porte-par-les-echanges-internationaux), E).
- Début réel du dragage non confirmé.

### 2. Récif et habitats

| Source | Couverture | Résolution, classes | Licence | Décision | Vérif. |
|---|---|---|---|---|---|
| **Allen Coral Atlas, géomorphologie et habitats** : [ressources](https://allencoralatlas.org/resources/), [article des classes](https://www.nature.com/articles/s41597-021-00958-z) | Mondiale, récifs peu profonds. Tahiti à vérifier | Pixel 5 m. 11 ou 12 classes géomorphologiques selon la source, 6 classes benthiques | Cartes, bathymétrie et statistiques : « licensed CC BY 4.0 ». **Mosaïque satellite Planet : CC BY-SA-NC 4.0, à ne pas utiliser en texture** | **Retenue** pour répartir sable, corail et roche | E |
| **Millennium Coral Reef Mapping (IRD)** : [Atolls de France, 10.23708/LHTEVZ](https://dataverse.ird.fr/dataverse/Atolls), [Pacifique](https://dataverse.ird.fr/dataset.xhtml?persistentId=doi:10.23708/OS20O0) | Les jeux trouvés portent sur les **atolls**. Aucun fichier Tahiti ou Moorea trouvé | Shapefile, 5 niveaux de description géomorphologique | « Creative Commons Attribution-NonCommercial-ShareAlike 4.0 » | **Écartée** : clause non commerciale et couverture non établie | E |
| **PGEM de Moorea, INPN** : [cartes](https://inpn.mnhn.fr/telechargement/cartes-et-information-geographique/ap/pyf_pgem), [fiche](https://inpn.mnhn.fr/espace/protege/FR7200052) | Lagon de Moorea (révision approuvée le 10 septembre 2021) | Zones de gestion, pas des habitats. Shape et MapInfo | Licence non établie | **Écartée** pour le rendu ; utile en légende, phase 3 | E |
| **CRIOBE, « carto lagon »** : [PDF](https://manea.criobe.pf/cms/wp-content/uploads/2025/02/1-4-carto-lagon.pdf) | Inconnue | Inconnue | Licence non établie | À ouvrir | T |
| **MCR LTER, topographie du récif de Moorea** : [fiche](https://mcr.lternet.edu/node/5882) | Moorea | Rugosité mesurée (Duvall et al., 2019) | Licence non établie | À ouvrir : pourrait caler la rugosité du corail | T |
| **Carex, UPF** | – | Aucun jeu de données trouvé | – | Rien à retenir à ce stade | – |

### 3. Couleur de l'eau

| Source | Apport | Valeurs obtenues | Décision | Vérif. |
|---|---|---|---|---|
| **Maritorena et Guillocheau, 1996** : [MEPS 131:245-255](https://int-res.com/abstracts/meps/v131/p245-255) | **La source à lire en premier.** Moorea, Takapoto et océan au-delà de la pente externe : éclairement, Kd, absorption par phytoplancton, particules et substances jaunes | Aucune dans l'extrait : il faut les tableaux du PDF | **Retenue**, à lire | E |
| **Maritorena, Morel, Gentili, 1994** : [PDF](https://typeset.io/pdf/diffuse-reflectance-of-oceanic-shallow-waters-influence-of-123v20h9sg.pdf) | Formule de la couleur vue du dessus selon profondeur, albédo du fond et Kd | Approche théorique vérifiée par Monte-Carlo | **Retenue** pour contrôler le shader | E |
| **Morel et al., 2007** : [PDF](https://www.obs-vlfr.fr/proof/ftpv/biosope/prj_life/others_papers/accepted/Morel_et_al_LO_07.pdf) | Eau la plus claire du Pacifique Sud, près de l'île de Pâques | Absorption totale minimale d'environ 0,007 m⁻¹ vers 410-420 nm | **Retenue** comme borne basse au large | E |
| **Coral Reefs, 2020** : [article](https://link.springer.com/article/10.1007/s00338-020-01971-1) | Profondeur où il reste 1 % de lumière, par zone. Autre site que Moorea | Lagon 30 m, platier 45 m, pente externe 75 m, large 105 m | **Provisoire**, faute de mesures locales | E |
| **Turbidité en Nouvelle-Calédonie et aux Fidji** : [Ouillon et al., 2008](https://www.mdpi.com/1424-8220/8/7/4165/html) | Eaux tropicales côtières chargées | Algorithme valable de 0,2 à 25 FTU | Ordre de grandeur pour les panaches | E |

**Valeurs de départ pour le shader (C).** Elles donnent un Kd moyen de la lumière visible, par Kd = ln(100) / profondeur à 1 %. Ce ne sont **ni des mesures de Tahiti, ni des coefficients par couleur**.

| Zone | Profondeur à 1 % | Kd moyen calculé |
|---|---|---|
| Lagon | 30 m | 0,15 m⁻¹ |
| Platier | 45 m | 0,10 m⁻¹ |
| Pente externe | 75 m | 0,06 m⁻¹ |
| Large | 105 m | 0,04 m⁻¹ |

- Il manque l'absorption rouge, verte et bleue. La référence usuelle pour l'eau pure est Pope et Fry (1997) : je la cite de mémoire, sans l'avoir consultée, donc sans donner ses chiffres.
- Kd n'est pas l'absorption : il inclut la diffusion et l'angle du soleil. Ne pas le copier tel quel dans l'entrée « Absorption ».
- Aucune mesure trouvée pour l'albédo du sable et du corail, ni pour la turbidité de la rade de Papeete.
- Erreur repérée : un extrait dit que le Kd de la zone de l'île de Pâques est « le plus élevé ». C'est incohérent avec les eaux les plus claires connues ; ignoré.

### 4. Houle et vent

| Source | Apport | Licence | Décision | Vérif. |
|---|---|---|---|---|
| **Atlas de houle WACOP (SPC)** : exemples [Hiva Oa](https://wacop.gsd.spc.int/Atlas/Regional/Pdf/PF/HivaOa.pdf), [Rikitea](https://wacop.gsd.spc.int/Atlas/Regional/Pdf/PF/Rikitea.pdf) | Fiches par lieu : hauteur, direction et période moyennes, 1979-2012. **Fiche Papeete non trouvée** | Non établie | À chercher en priorité | E |
| **Monismith et al., 2013** : [Duke](https://dukespace.lib.duke.edu/items/92f48e16-c737-40d8-9e73-1ddc56dc2f91), [PDF Ifremer](https://data-ww3.ifremer.fr/BIB/Monismith_etal_JPO2013.pdf) | Vagues mesurées sur la pente externe et le lagon, **côte nord de Moorea** | Article, à citer | **Retenue** pour le déferlement | E |
| **MCR LTER** : [page capteurs](https://mcr.lternet.edu/node/5904) | Environ 105 capteurs autour de Moorea, dont houle au large et niveau d'eau | Non établie | À explorer | E |
| **Lecacheux et al.** : [NHESSD](https://nhess.copernicus.org/preprints/nhess-2013-473/) | Houle cyclonique à 10 et 100 ans, Tahiti et Moorea | Non relevée | **Écartée** pour l'état courant : événements extrêmes | E |
| **Surf-forecast** ([Papeete Harbour](https://www.surf-forecast.com/breaks/Papeete-Harbour)), **[rove.me](https://rove.me/fr/to/tahiti/surfing)** | Saisons et directions, en qualitatif | Non établie | Indicatif seulement | E |
| **Copernicus Marine, ERA5, WAVEWATCH III, Météo-France, bouées** | – | Non établies | **Non cherchées**, faute de budget | – |

Ce qui est établi :
- Octobre à mars : houles de nord, qui touchent les côtes proches de Papeete. Avril à septembre : houles de sud (rove.me). L'atlas du Pacifique concorde : les houles du Pacifique Nord culminent pendant l'hiver boréal, donc pendant l'**été austral**. Un résumé automatique affirmait l'inverse, par confusion d'hémisphère.
- Le spot du port de Papeete marche le mieux par houle de nord-nord-ouest et vent de sud (surf-forecast).
- Vent régional de 10 à 20 nœuds, de nord-est en été austral et de sud-est en hiver. L'extrait ne dit pas de quelle page vient ce chiffre : à resourcer.
- **Aucune valeur chiffrée de hauteur ou de période devant Papeete.** Ne pas reprendre les valeurs de l'île Tau (Samoa américaines) ni les « 5 à 10 m » des sites touristiques.

Où se forme l'écume : sur la pente externe raide et la crête du récif. Au nord de Moorea, l'amplitude des vagues y est presque égale à la profondeur moyenne, et le niveau d'eau monte derrière la crête (Monismith, E). Pour Papeete, la ligne d'écume peut se **déduire** du LiDAR : elle suit la zone où la profondeur devient comparable à la hauteur des vagues.

### 5. Marée à Papeete

| Source | Contenu | Vérif. |
|---|---|---|
| **NOAA, station 1732417, Papeete** : [constantes harmoniques](https://www.tidesandcurrents.noaa.gov/harcon.html?id=1732417) | M2 : 0,20 et 308,4°. S2 : 0,24 et 320,2°. N2 : 0,02 et 278,4°. Unité absente de l'extrait. Licence non établie | E |
| **Météo Consult, d'après le Shom** : [décembre 2026](https://marine.meteoconsult.fr/meteo-marine/horaires-des-marees/papeete-1846/decembre-2026) | Hauteurs de 0,36 à 0,61 m. Exemple : pleines mers à 00 h 01 et 12 h 38. Licence non établie : contrôle seulement | E |
| **PSMSL, Papeete-B, Fare Ute** : [schéma des niveaux](https://psmsl.org/data/obtaining/rlr.diagrams/1397.php) | Devrait relier repères et zéro du marégraphe | T |
| **Refmar, Shom, Tahiti** : [liste de documents](https://refmar.shom.fr/en/summary-documentsdata-relative-totahiti-france-polynesie-francaise) | Pourrait contenir les fiches de repères | T |

Interprétation (C, à confirmer) :
- **L'unité est très probablement le pied.** En mètres, le marnage atteindrait 0,88 m, ce que contredisent les 0,25 m des tables. En pieds : M2 ≈ 6,1 cm, S2 ≈ 7,3 cm, marnage d'environ 27 cm en vive-eau et 2 cm en morte-eau avec ces deux seules ondes.
- **La marée est bien solaire** : S2 dépasse M2. Si les phases sont en temps universel, la part solaire est haute vers 0 h 40 et 12 h 40, heure de Tahiti. La lune décale la pleine mer de 1 h 50 au plus, sans jamais lui faire faire le tour du cadran. Basse mer vers 6 h 40 et 18 h 40 en moyenne.
- **Niveau moyen : environ 0,48 m au-dessus du zéro hydrographique**, estimé au milieu des hauteurs Météo Consult. Ce n'est pas une cote officielle.
- **L'écart entre NGPF et niveau moyen reste inconnu.** C'est la donnée qui manque le plus : elle fixe le plan d'eau par rapport au LiDAR.

### 6. Océan dans Unreal Engine 5

| Solution | Version | Licence | Apport et limites | Décision | Vérif. |
|---|---|---|---|---|---|
| **Single Layer Water (Epic)** : [doc](https://dev.epicgames.com/documentation/en-us/unreal-engine/single-layer-water-shading-model-in-unreal-engine) | Intégré | Celle d'Unreal | Entrées : diffusion, absorption par canal rouge/vert/bleu, PhaseG. La doc parle de m⁻¹, mais un forum conseille environ 0,001 : **unité à tester sur un bassin de profondeur connue** | **Retenue** comme base de matériau | E |
| **Plugin Water (Epic)** | Intégré | Celle d'Unreal | Vagues de Gerstner selon une fiche Fab tierce, non confirmé par Epic | **Retenue** pour le prototype | E |
| **Water Advanced (Epic)** : [API](https://dev.epicgames.com/documentation/unreal-engine/API/Plugins/WaterAdvanced?lang=en-US), [tutoriel 5.6](https://dev.epicgames.com/community/learning/tutorials/OZMa/fab-new-in-unreal-engine-5-6-turn-your-water-body-river-into-a-game-ready-niagara-2d-fluid-simulation) | 5.6 et 5.7 | Celle d'Unreal | FFT présente, surtout pour les rivières. « EXPERIMENTAL » et « NOT Production Ready » en 5.6. [Échecs d'affichage signalés](https://forums.unrealengine.com/t/shallow-water-body-advanced-water-plugin-fails-to-render/2634176) | **À surveiller**, pas en base. Statut 5.8 inconnu | E |
| **[OceanFFTWaterSystem](https://github.com/Abhijit2401/OceanFFTWaterSystem)** | 5.4+ | MIT | FFT de Tessendorf, spectre de Phillips, 3 cascades, compatible Single Layer Water. Maturité inconnue | **À tester en premier** | E |
| **[Unreal-iFFT-Ocean-Simulation](https://github.com/BjoernTroldahl/Unreal-iFFT-Ocean-Simulation/)** | 5.3 | MIT | Scripts C++ de FFT | Réserve | E |
| **[FFTOceanUnrealEngine](https://github.com/DeepakSaini420/FFTOceanUnrealEngine)** | Inconnue | Fichier MIT | Peu documenté | Réserve | E |
| **[FluidForge](https://github.com/AlfonsoPrograms/FluidForge)** | UE5 | « Free, open source », licence exacte non établie | Simulation d'eau sur GPU | À examiner | E |
| **[EasyWaterscape](https://digitalproduction.com/2026/07/14/easywaterscape-brings-fft-water-to-ue5/)** | 5.7+ | Non établie | FFT, outil de rivage, flottabilité ; sous-marin en bêta | **Candidat payant ou tiers le plus adapté**, à vérifier | E |
| **[Fluid Flux](https://forums.unrealengine.com/t/imaginaryblend-fluid-flux/2420009)** | Retour d'utilisateur en 5.5 et 5.6 ; 5.7 et 5.8 non établies | Non établie | Déferlement et écume sur 10 × 10 km au plus. **Mondes ouverts non pris en charge.** [349,99 $ en 2024](https://digitalproduction.com/2024/11/25/fluid-flux-3-0-new-tools-forfluid-dynamics-in-unreal-engine/) | **Écartée** : incompatible avec l'île entière | E |
| **Oceanology** : [article 80.lv](https://80.lv/articles/developers-enraged-by-unreal-engine-plug-in-s-broken-promise) | Non établie | Non établie | Rachat demandé aux anciens clients lors du passage à Fab | **Écartée** par prudence | E |

Proposition (déduite, à tester) : un matériau Single Layer Water piloté par une carte de profondeur issue du LiDAR, une houle FFT au large, atténuée par un masque de récif, et une écume placée par la profondeur. Le lagon, abrité, ne garde qu'un clapot court.

## (b) Détails visuels à reproduire

« Mesuré » signifie qu'une donnée mesurée existe, pas qu'elle a été contrôlée ici. Aucun détail n'est classé « observé sur photo », puisque je n'en ai regardé aucune.

| Détail | Impact | Preuve | Base ou remarque |
|---|---|---|---|
| Dégradé de couleur selon la profondeur, du platier clair au tombant sombre | Fort | Profondeur mesurée ; couleur déduite | LiDAR + formule de Maritorena 1994 |
| Ligne d'écume sur la crête du récif, interrompue aux passes | Fort | Déduit | LiDAR + Monismith 2013 |
| Tracé exact du récif barrière et des passes | Fort | Mesuré | LiDAR ; passe de Papeete en état 2015 |
| Plan d'eau à la bonne cote, sans couture au rivage | Fort | **Manquant** | Écart NGPF / niveau moyen inconnu |
| Contraste entre lagon calme et houle au large | Fort | Déduit | Atténuation par le récif |
| Répartition du sable, du corail et de la roche | Fort | Mesuré par satellite | Allen Coral Atlas, 5 m, couverture à vérifier |
| Patates de corail en petits fonds | Fort | Mesuré | RIEGL : un point tous les 0,5 à 0,6 m environ (C) |
| Patates en zone plus profonde | Moyen | Partiel | LADS : un point tous les 5 m environ (C). La grille à 1 m y est interpolée : les petites patates seraient génériques |
| Patates hors emprise LiDAR (sud, est, presqu'île) | Moyen | Générique | 20 m seulement : à répertorier comme habillage |
| Chenal et souille du port, plus sombres | Moyen | Mesuré, peut-être périmé | Dragage prévu à l'horizon 2027 |
| Houle de nord d'octobre à mars, de sud d'avril à septembre | Moyen | Déduit, qualitatif | Hauteur et période à trouver |
| Eau trouble de la rade et panaches après la pluie | Moyen | Générique | Aucune mesure à Papeete |
| Réseau de lumière mouvant sur le sable (caustiques) | Moyen | Générique | Près de la surface seulement |
| Couleur du corail, des algues et du sable | Moyen | Générique | Albédo local non trouvé |
| Risées sous l'alizé | Moyen | Déduit | Vent à resourcer |
| Marée : environ 25 cm, haute vers midi et minuit | Faible | Constantes mesurées, unité déduite | Niveau fixe acceptable en phase 1 |
| Platier plus ou moins découvert à basse mer | Faible | Déduit | Vers 6 h 40 et 18 h 40 en moyenne |

## (c) Données manquantes et à qui écrire

| Priorité | Donnée | Pourquoi | À qui |
|---|---|---|---|
| 1 | Écart entre NGPF, niveau moyen et zéro hydrographique à Papeete | Fixe le plan d'eau et le trait de côte, et permet de raccorder les MNT 20 m et 100 m au LiDAR | Shom, base hydrographique de Polynésie : `gop-bhpf-d@shom.fr` (adresse vue dans un extrait, à vérifier) |
| 1 | Levés multifaisceaux de la rade, de la passe de Papeete et de Taapuna, avec licence | Aucun lot trouvé | Même contact Shom, puis Port autonome de Papeete |
| 1 | Tableaux de Kd et d'absorption de Maritorena et Guillocheau 1996 | Seules mesures optiques locales repérées | Lire le PDF (Inter-Research) ; sinon CRIOBE |
| 2 | État réel du dragage de la passe, plans et dates | Le LiDAR date de 2015 | Port autonome de Papeete |
| 2 | Hauteur, période et direction de la houle par mois | Aucun chiffre devant Papeete | Communauté du Pacifique (SPC, atlas WACOP), Météo-France Polynésie, MCR LTER |
| 2 | Carte des habitats de Tahiti et droits de réutilisation | Le Millennium est non commercial et limité aux atolls dans ce qui a été trouvé | CRIOBE, UPF, IRD (Serge Andréfouët), Direction de la construction et de l'aménagement |
| 3 | Turbidité de la rade et du lagon de Papeete | Panaches et eau du port | Direction de l'environnement, CRIOBE |
| 3 | Albédo du sable et du corail | Couleur du fond | CRIOBE, ou photos sous-marines avec mire de gris |

À faire dès que l'accès réseau le permet :
1. Ouvrir le readme Tahiti SAU 2015 : DOI, profondeur maximale atteinte, trous de couverture, contenu réel des « MNT ».
2. Relire chaque licence sur sa page.
3. Vérifier que l'Allen Coral Atlas couvre Tahiti.
4. Confirmer l'unité et le fuseau des constantes NOAA.

Hôtes à autoriser dans les réglages réseau de la session pour ces contrôles : `diffusion.shom.fr`, `services.data.shom.fr`, `www.data.gouv.fr`, `allencoralatlas.org`, `www.int-res.com`, `www.tidesandcurrents.noaa.gov`, `psmsl.org`, `wacop.gsd.spc.int`, `mcr.lternet.edu`, `dev.epicgames.com`.
