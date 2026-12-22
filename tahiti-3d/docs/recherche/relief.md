# Relief de Tahiti et Moorea : recherche documentaire (22/12/2026)

## Limite à lire avant tout le reste

**Aucune page n'a pu être ouverte.** Le réseau de la session n'autorise ni `diffusion.shom.fr` ni `services.data.shom.fr` (échec de résolution, deux essais, puis arrêt). Tout ce qui suit vient d'**extraits de moteur de recherche**, sauf la partie géodésique vérifiée en local dans la base PROJ/EPSG déjà installée. Les extraits sont résumés par l'outil : une citation « lue dans un extrait » reste à contrôler sur la page.

Codes de vérification :
- **[E]** vu seulement dans un extrait de recherche
- **[L]** vérifié localement (base PROJ 9.8.1, registre EPSG v12.029 du 02/10/2025)
- **[D]** déduction de ma part
- **[B]** repris du brief, non revérifié

Volume : 33 recherches, 2 lectures de page échouées.

---

## Réponses aux cinq questions

### 1. Existe-t-il mieux que les deux MNT déjà cités ?

**Non trouvé.** Aucune trace d'un LiDAR public plus récent que juin 2015 sur Tahiti ou Moorea. Ce n'est pas une preuve d'absence.

- **LiDAR HD IGN** : programme décrit comme portant sur le « territoire français » ; aucun résultat ne mentionne la Polynésie française. [E] La carte de couverture n'a pas été ouverte.
- **Nouvelle campagne locale** : La 1ère (vers 2022) évoque une acquisition LiDAR *envisagée* pour les **autres** îles, dans le cadre du contrat État-Pays. Lancement non confirmé. [E] https://la1ere.franceinfo.fr/polynesie/tahiti/polynesie-francaise/des-le-1er-janvier-2023-les-nouvelles-constructions-en-bord-de-mer-devront-etre-surelevees-1307828.html
- **Acteur privé** : Pacific Sud Survey dit exploiter un LiDAR aéroporté basé en Polynésie. Article ancien, aucune donnée ouverte trouvée. [E] https://www.radio1.pf/balayage-laser-depuis-le-ciel-et-intelligence-artificielle-le-lidar-veut-reveler-son-potentiel/
- **Le LiDAR du brief n° 1 et celui du SHOM (n° 3) semblent issus du même vol.** Le catalogue 2019 de la section topographie parle de données LiDAR acquises par le service de l'urbanisme pendant la campagne de juin 2015 [E, paraphrase], et le SHOM décrit un levé du 10 au 26 juin 2015 commandé par ce même service (SAU) [E]. **Conséquence [D] : comparer l'un à l'autre ne valide rien.** Le contrôle indépendant doit venir des points cotés de la BD carto ou de repères de nivellement.
- **Le jeu data.gouv.fr a été mis à jour le 18 août 2025** [E], alors que les fichiers du brief datent d'avril 2020. À rouvrir pour voir si des fichiers ont été ajoutés, Moorea en particulier. La plupart des fichiers restent datés de 2020 [E].

### 2. Contenu du produit SHOM « Tahiti SAU 2015 » et quoi commander

| Élément | Valeur | Vérif. |
|---|---|---|
| Nom exact | Lidar Polynésie française 2015, Produit Tahiti SAU, V. 20160630 | [E] |
| Emprise | Nord-ouest de Tahiti, de Papenoo à Maraa | [E] |
| Levé | 10 au 26 juin 2015 | [E] |
| Capteurs | Deep LADS Mk3 (grands fonds) ; RIEGL VQ-820-G topo-bathymétrique (petits fonds). La partie terrestre vient d'un seul capteur | [E] |
| Semis « sol » | 190 dalles, XYZ (ASCII) | [E] |
| Semis « sursol » | 126 dalles, XYZ (ASCII) | [E] |
| Attributs des points | classe par point (dépend du capteur), intensité du retour en 6e colonne | [E] |
| « MNT » 1 m et 5 m | 190 dalles par résolution, 1 km² chacune, Arc ASCII (.asc) | [E] |
| Planimétrie | RGPF / UTM 6S, EPSG:3297 | [E] |
| Altitudes | NGPF, positives vers le haut | [E] |
| Précision | seulement un objectif : « précision décimétrique, résolution métrique ». **Aucune valeur mesurée trouvée** | [E] |
| Densité de points | non trouvée | |
| Citation imposée | « Shom-SAU, 2015 » + DOI 10.17183/LIDAR_POLYNESIE_TAHITI_V20160630 | [E] |
| Licence | « "Licence Ouverte" (version 2.0 d'avril 2017), définie par la mission Etalab », fiche du prépaquet 0220_8055 | [E] |

Sources : https://services.data.shom.fr/static/specifications/Readme-Produit-LPF-Maritime-SAU-TAHITI2015_V20160630.pdf ; https://diffusion.shom.fr/donnees/altimetrie-littorale/lidar-polynesie-francaise-tahiti-2015.html ; https://services.data.shom.fr/geonetwork/srv/api/records/BATHYMETRIE_L3D_LIDAR_POLYNESIE_TAHITI_2015.xml ; https://services.data.shom.fr/geonetwork/srv/api/records/BATHYMETRIE_L3D_LIDAR_POLYNESIE_TAHITI_2015_PREPAQUET_0220_8055.xml

**Les « MNT » sont-ils des modèles de surface ?**
- Le readme les nomme bien « MNS » et prévient qu'un modèle « présente nécessairement certains biais », en renvoyant aux semis de points quand la précision compte. [E]
- Ils sont interpolés sous Fledermaus v7, algorithme « Weighted Moving Average ». Grille 5 m : maille 5 m, diamètre de pondération 3. Grille 1 m : maille 1 m, diamètre 5. [E]
- **Non établi : quels points entrent dans l'interpolation** (sol seul, ou sol + sursol). Le nombre de dalles MNT égale celui des dalles sol à Tahiti (190/190), ce qui va dans le sens de « sol seul », mais pas à Moorea (206 contre 201). Indice faible, pas une preuve. [D]
- Dans les deux cas, la moyenne pondérée lisse les crêtes, talus et bords de quai. [D]

**Ce qu'il faut cocher :**
1. **Semis de points « sol », toutes les dalles : indispensable.** C'est la source du sol, à remailler soi-même.
2. **Semis de points « sursol », toutes les dalles : indispensable.** Contrôle des hauteurs de bâtiments et de la végétation.
3. **MNT 1 m, toutes les dalles : utile** pour démarrer et pour contrôler le remaillage. Pas comme sol définitif.
4. **MNT 5 m : inutile**, il se recalcule depuis les points.
5. Le readme PDF avec la livraison.

Si la commande se fait par dalles, le pilote Papeete occupe en EPSG:3297 x = 225 545 à 229 308 m, y = 8 057 178 à 8 060 550 m [L]. Avec une marge d'un kilomètre : x de 224 à 230 km, y de 8 056 à 8 061 km.

Piste sans commande : des **prépaquets** en téléchargement existent, groupe `L3D_LIDAR_POLYNESIE_TAHITI_2015_PACK_DL`, dont 0220_8055 [E]. Le nom ressemble à un coin de bloc en km. Le pilote commençant à x = 225 km, il faudra sans doute les paquets voisins 0225_… [D]. Liste non vue.

**Contrôle à la réception (décide de l'usage des « MNT ») :** prendre une dalle du centre-ville, calculer MNT 1 m moins sol remaillé. Un écart de plusieurs mètres au droit des bâtiments prouve un modèle de surface ; un écart de quelques centimètres prouve un modèle de sol. Traiter -99999 comme absence de donnée (valeur vue dans le readme de Taharuu [E], à confirmer pour Tahiti).

Deux produits voisins à commander en même temps :
- **Taharuu DEQ V. 20160630** (embouchure de la Taharuu, plage de sable noir de Papara) : 24 dalles sol, 11 sursol. [E] https://diffusion.shom.fr/donnees/altimetrie-littorale/lidar-polynesie-francaise-taharuu-2015.html
- **Moorea 2015 V. 20171015** : 201 dalles sol, 151 sursol, 206 MNT 1 m, 206 MNT 5 m. Citation « Shom-SAU-NSF, 2015 », DOI 10.17183/LIDAR_POLYNESIE_MOO_V20171015, Etalab 2.0. [E] L'emprise diverge selon les extraits : sud-est (readme) ou nord-est (blog GeoRezo). https://services.data.shom.fr/static/specifications/Readme-Produit-maritime-MOO2015_V20171015.pdf

### 3. Référence d'altitude

- **NGPF** : référentiel altimétrique de la Polynésie française, arrêté n° 510/CM du 3 avril 2018. [E] https://www.service-public.pf/daf/cadastre/cellule-topo_accueil/
- **Un zéro par île** : les altitudes sont rapportées, île par île, à un niveau moyen des mers. [E] Tahiti et Moorea n'ont donc pas forcément le même zéro ; le registre EPSG leur donne deux codes : **5600** (NGPF) et **5602** (Moorea SAU 1981). [L] https://www.service-public.pf/daf/wp-content/uploads/sites/42/2021/03/SU-section-topo-brochure-2019-v.8-light-1.pdf
- **La grille française s'appelle GGPF10, pas RAF** (les grilles RAF sont métropolitaines). Fichiers IGN `ggpf10-Tahiti.mnt` et `ggpf10-Moorea.mnt`, versions PROJ `fr_ign_ggpf10-Tahiti.tif` et `fr_ign_ggpf10-Moorea.tif`, marquées `open_license=True`. [L] Licence IGN exacte non lue. https://cdn.proj.org/fr_ign_ggpf10-Tahiti.tif
- **Précision annoncée du géoïde** : environ 5 cm en moyenne dans les zones habitées. [E, brochure 2019]
- **Alternative scientifique** : géoïde Tahiti15, grille 9", ajusté sur 48 repères à Tahiti et 6 à Moorea. Écart-type de 3,6 cm pour le modèle gravimétrique ; 0,4 cm pour l'hybride, mais sur les points ayant servi à l'ajustement. [E] https://earth-planets-space.springeropen.com/articles/10.1186/s40623-015-0297-9 ; https://www.isgeoid.polimi.it/Geoid/Oceania/TAHITI/Tahiti15_g.html

> **Piège vérifié en local [L].** Une conversion PROJ vers EPSG:5600 (NGPF) réussit **sans appliquer de correction de géoïde** : PROJ choisit une opération « ballpark vertical transformation, without ellipsoid height to vertical height correction ». La bonne opération passe par `IGNF:RGPFGEO` → `IGNF:TAHITI66` avec la grille `fr_ign_ggpf10-Tahiti.tif`. Contrôler le nom de l'opération dans les scripts. L'équivalence « IGN 1966 (Tahiti) » = NGPF est probable mais n'a pas été lue dans un document IGN.

Pour le terrain, aucune conversion n'est nécessaire si toutes les sources sont déjà en NGPF. La grille sert pour Cesium, le GPS des photos et Copernicus.

**NGPF, niveau moyen et zéro hydrographique à Papeete :**
- Seule valeur trouvée, dans un rapport BRGM du projet ARAI3 : le « zéro IGN, correspondant au niveau moyen de la mer, et situé **0,3 m au-dessus du zéro hydrographique** ». [E] L'extrait ne dit pas s'il s'agit de http://infoterre.brgm.fr/rapports/RP-61888-FR.pdf ou de https://infoterre.brgm.fr/rapports/RP-61901-FR.pdf. Valeur arrondie au décimètre.
- **La cote officielle du SHOM (Références Altimétriques Maritimes, édition 2025) n'a pas été trouvée.** Ne pas graver 0,3 m comme mesuré. https://www.data.gouv.fr/datasets/references-altimetriques-maritimes
- Recoupement possible [D] : le MNT SHOM 20 m de Tahiti est servi en zéro des cartes (LAT) et en niveau moyen (MSL) [E] ; la différence des deux grilles à Papeete donne l'écart.

### 4. Altitudes des sommets

| Sommet | Altitude | Source | Statut |
|---|---|---|---|
| Orohena | 2 241 m | Wikipédia (via Peakbagger), Vikidia | [E] Concordant, mais **sources secondaires**. Aucune source officielle trouvée |
| Pito Hiti | 2 110 m | Wikipédia (page et liste) | [E] secondaire |
| Aorai | **2 066 m ou 2 065 m** | Page Wikipédia / liste des montagnes | [E] divergence de 1 m |
| Diadème | **non établie** | 1 321 m n'apparaît dans aucun résultat | valeur de ma requête, non confirmée |
| Marau | **non établie** | 1 493 m n'apparaît dans aucun résultat | idem |
| Roonui (presqu'île) | 1 332 m | document IRD | [E] https://horizon.documentation.ird.fr/exl-doc/pleins_textes/divers16-08/38850.pdf |

URL : https://en.wikipedia.org/wiki/Mont_Orohena ; https://en.wikipedia.org/wiki/Pito_Hiti ; https://en.wikipedia.org/wiki/Mont_Aorai ; https://en.wikipedia.org/wiki/List_of_mountains_in_French_Polynesia

**Pour l'audit :** prendre comme référence les points cotés de la BD carto (CC-BY) et les « Cartes topographiques de Tahiti » du service de l'urbanisme, pas Wikipédia. https://www.data.gouv.fr/datasets/cartes-topographiques-de-tahiti (repérée [E], licence non lue). L'Orohena étant à l'intérieur, il relève du MNT 2013. Un MNT à 5 m coupe les pointes étroites : un maximum inférieur à 2 241 m ne prouvera pas une erreur de calage. [D]

### 5. Géologie, sols, cascades, plages

**Carte géologique**
- Tahiti 1/40 000, G. Deneufbourg, BRGM, 1965, toute l'île, notice de 24 pages, 35 € pliée. [E] https://boutique.brgm.fr/cartes-outre-mer/carte-geologique-tahiti-polynesie-1-40-000
- Un rapport d'aléa mentionne quatre cartes géologiques sur l'île. [E]
- Conditions InfoTerre : « Licence Ouverte / Open Licence Etalab Version 2.0 », avec exceptions signalées à l'accès. [E] https://infoterre.brgm.fr/page/conditions-dutilisation-donnees **L'application à la carte de Tahiti n'est pas établie** : l'ouverture annoncée porte sur les DROM, et la Polynésie n'en est pas un.
- Roches : basaltes dominants, coulées massives porphyriques, fluides ou différenciées. [E] http://infoterre.brgm.fr/rapports/RP-61147-FR.pdf Phonolites et syénites du centre : non confirmées par les extraits.

**Sols**
- Carte pédologique 1/40 000, R. Jamet, ORSTOM, notice de 1983. [E] https://horizon.documentation.ird.fr/exl-doc/pleins_textes/divers13-06/15333.pdf Licence non établie.
- Couleur trouvée : sols ferrallitiques « jaunâtres à beige », issus de roches andésitiques, sur la majeure partie des pentes à l'intérieur des calderas. [E] https://horizon.documentation.ird.fr/exl-doc/pleins_textes/divers14-04/36843.pdf
- Plateaux : forte concentration d'oxydes de fer et de titane en surface. [E] https://horizon.documentation.ird.fr/exl-doc/pleins_textes/cahiers/PTP/26011.PDF Une teinte rouge à brun-rouge en découle logiquement, mais **aucun extrait ne l'écrit et aucun code Munsell n'a été trouvé**. [D]

**Cascades**

| Cascade | Hauteur | Position | Vérif. |
|---|---|---|---|
| Vaimahuta (Faarumai, Tiarei) | environ 80 m | côte est, coordonnées non trouvées | [E] Tahiti Presse |
| Haamaremare Rahi | 100 m | à 20-30 min à pied de Vaimahuta | [E] idem |
| Haamaremare Iti | 40 m | même site | [E] idem |
| Fautaua | **environ 300 m** (Wikipédia) **ou environ 137 m** (450 pieds, guide) | vallée vers 17°31′ S, 149°33′ O (arrondi à la minute, inutilisable pour placer la chute) | [E] divergence non résolue |
| Vallée de la Papenoo (Topatari) | non trouvée | non trouvée | |

https://www.tahitipresse.pf/2025/07/legende-des-3-cascades-de-tahiti/ ; https://www.service-public.pf/sdt/st-3cascades/ ; https://en.wikipedia.org/wiki/Fautaua_Valley

La position et la hauteur sont à **mesurer** : rupture de pente du MNT le long des rivières de la BD carto. [D]

**Plages** (couleur qualitative, sites de tourisme, aucune mesure ; coordonnées à tirer de la BD carto ou d'OSM)

| Plage | Commune | Sable | Vérif. |
|---|---|---|---|
| Pointe Vénus | Mahina | noir volcanique | [E] |
| Lafayette | Arue, au pied de la falaise du Tahara'a | noir | [E] |
| Papenoo | côte nord | noir | [E] |
| Taharuu | Papara | noir | [E] |
| Vaiava / PK 18 | Punaauia | blanc corallien | [E] office du tourisme et un guide |
| Toaroto, Mahana Park | côte ouest | **couleur non trouvée** | |

https://tahititourisme.pf/iles-et-archipels/iles-de-la-societe/tahiti/que-faire-a-tahiti/ ; https://tahitileblog.fr/tourisme/plages-tahiti-testees/ . La page lalechere.com se contredit (Pointe Vénus et Taharuu classées noires puis blanches) : écartée.

---

## (a) Tableau des sources

| Source | URL | Date | Couverture | Résolution / précision | Licence | Apport | Décision | Vérif. |
|---|---|---|---|---|---|---|---|---|
| SHOM LiDAR Tahiti SAU, semis sol + sursol | voir § 2 | 06/2015, V. 30/06/2016 | Papenoo à Maraa, bande littorale | points ; densité et précision mesurée non trouvées | Licence Ouverte 2.0 (citation § 2) | sol, fond du lagon, bâti, arbres | **Retenue, source principale du littoral** | [E] |
| SHOM LiDAR Tahiti SAU, « MNT » 1 m / 5 m | idem | idem | idem | 1 m et 5 m, moyenne pondérée | idem | démarrage, contrôle | **Contrôle seulement** : qualifié de MNS, lissé | [E] |
| SHOM LiDAR Taharuu DEQ | § 2 | 2015 | embouchure de la Taharuu | 24 dalles sol, 11 sursol | non lue pour ce produit | plage de sable noir | Retenue pour la phase 3 | [E] |
| SHOM LiDAR Moorea 2015 | § 2 | V. 15/10/2017 | partie est (nord-est ou sud-est, à trancher) | 1 m et 5 m + semis | Etalab 2.0 | littoral de Moorea | Retenue pour Moorea | [E] |
| MNT LiDAR 2015 (data.gouv) | URL du brief ; https://www.data.gouv.fr/datasets/modeles-numeriques-de-terrain-mnt-des-iles-de-la-polynesie-francaise | 2015 | Mahina à Paea | 3,2 Go ; résolution à lire dans le fichier | « Creative Commons Attribution » | relief urbain, plus loin dans les terres que le SHOM [D] | **Retenue** ; même vol probable que le SHOM | [E]/[B] |
| MNT stéréo satellite 2013 (data.gouv) | idem | 2013 | toute l'île | 5 m selon le catalogue 2019 pour les îles hautes habitées ; précision non trouvée | idem | intérieur, presqu'île | **Retenue par défaut**, seule source ouverte trouvée | [E]/[B] |
| MNT data.gouv, fichier Moorea | idem | non vue | Moorea | 5 m probable | idem | relief de Moorea | À confirmer en ouvrant le jeu | [D] |
| SHOM MNT topo-bathymétrique côtier Tahiti | https://www.data.gouv.fr/datasets/mnt-topo-bathymetrique-cotier-de-tahiti | v2.0, 12/12/2023 | lagons jusqu'à 100 m de fond | 0,0002°, environ 20 m | réutilisation libre avec citation « Shom, 2023 » ; intitulé exact non lu | fonds hors LiDAR ; écart LAT/MSL | Retenue en complément | [E] |
| SHOM MNT de façade Tahiti-Moorea | https://www.data.gouv.fr/datasets/mnt-bathymetrique-de-facade-de-tahiti-et-moorea | non relevée | 10 km autour des îles | 0,001°, environ 100 m | « Licence Ouverte / Open Licence version 2.0 » | large, chenal de Moorea | Retenue pour le large | [E] |
| Copernicus GLO-30 | https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM | éd. 2024_1 ; crédits 2010-2018 | mondiale | 30 m ; exactitude verticale discordante selon les extraits (4 ou 6 m) | « available worldwide with a free license » ; mention obligatoire DLR / Airbus | rien de mieux que 2013 | **Écartée** : modèle de surface, 30 m, altitudes EGM2008. Secours pour les îles lointaines | [E] |
| DTM Moorea « Avatar » (Gruen et al., ETH) | https://a-a-r-s.org/proceeding/ACRS2017/ID_5_749/79.pdf | 2017 | Moorea | 5 m, triplets Pléiades 70 cm, corrigé à la main | non établie | meilleur candidat pour Moorea | À demander aux auteurs si le fichier public déçoit | [E] |
| Topobathymétrie Pléiades Moorea (Collin et al.) | https://people.duke.edu/~jlh82/pubs/Collin_et_al_2018_RSE.pdf | 2018 | Moorea | RMSE verticale 7,4 m au mieux | non établie | méthode | Écartée : trop imprécise | [E] |
| DTM de Tahiti de Shih et al. | https://earth-planets-space.springeropen.com/articles/10.1186/s40623-015-0297-9 | 2015 | toute l'île | grille 1", terre à 5 m ; précision annoncée de l'ordre du mètre | données non établies | confirme l'existence d'un MNT 5 m complet | Écartée : dérivé, moins fin | [E] |
| Grille GGPF10 Tahiti / Moorea (IGN) | https://cdn.proj.org/fr_ign_ggpf10-Tahiti.tif ; https://geodesie.ign.fr/grilles-de-conversion | 2010 d'après le nom | Tahiti, Moorea | environ 5 cm | `open_license=True` dans PROJ | ellipsoïde vers NGPF | **Retenue** | [L] |
| Cartes topographiques de Tahiti | https://www.data.gouv.fr/datasets/cartes-topographiques-de-tahiti | non vue | Tahiti | non vue | non établie | altitudes officielles des sommets, toponymes | À ouvrir en priorité | [E] |
| Carte géologique 1/40 000 BRGM | § 5 | 1965 | toute l'île | 1/40 000 | non établie pour cette feuille | nature des roches | Consultation ; ne pas intégrer | [E] |
| Carte pédologique ORSTOM (Jamet) | § 5 | 1983 | Tahiti (une notice existe pour Moorea) | 1/40 000 | non établie | teintes des sols par zone | Consultation ; ne pas intégrer | [E] |
| LiDAR HD IGN | https://www.data.gouv.fr/fr/datasets/nuages-de-points-lidar-hd/ | 2021 et après | Polynésie non mentionnée | | non relevée | aucun | Écartée | [E] |

---

## (b) Détails visuels à reproduire

« Mesuré » signifie : mesurable dans les données retenues, **pas encore mesuré**.

| Détail | Impact | Preuve visée | Aujourd'hui | Méthode |
|---|---|---|---|---|
| Silhouette Orohena / Pito Hiti / Aorai / Diadème vue de Papeete | fort | mesuré | source connue, précision inconnue | MNT 2013 ; vérifier l'acuité des crêtes sur photo |
| Crêtes en lame et vallées encaissées | fort | mesuré | idem | ne pas lisser ; comparer la courbure 2013 et 2015 dans le recouvrement |
| Raccord LiDAR 2015 / MNT 2013 | fort | mesuré | à faire | écart médian, puis fondu hors zone bâtie |
| Trait de côte et fond du lagon sans couture | fort | mesuré | source connue | semis « sol » SHOM, topo + bathymétrie du même levé |
| Falaise du Tahara'a (Arue) | fort | mesuré (forme), photo (couleur) | existence [E] | semis sol ; mesh Nanite si la pente dépasse ce qu'un Landscape rend proprement |
| Parois rocheuses des vallées et des calderas | fort | mesuré (pente), photo (couleur) | générique | masque de pente + matériau basalte |
| Sable noir : Pointe Vénus, Lafayette, Papenoo, Taharuu | fort | photo | qualitatif [E] | teinte à caler sur photo sous licence libre, sec et mouillé séparés |
| Sable blanc corallien : Vaiava / PK 18 | moyen | photo | qualitatif [E] | idem ; Toaroto et Mahana Park à vérifier |
| Terre à nu des talus, pistes et terrassements | moyen | photo | déduit (oxydes de fer) | ne pas appliquer un rouge uniforme : « jaunâtre à beige » documenté dans les calderas |
| Cascades de Faarumai | moyen | hauteur [E], position à mesurer | documentaire | profil du MNT, puis Niagara |
| Cascade de la Fautaua | moyen | hauteur contradictoire | non établi | mesurer dans le MNT avant toute modélisation |
| Cascades temporaires après la pluie | moyen | générique | générique | à répertorier comme habillage |
| Eau brune et panaches aux embouchures | moyen | photo | générique | lier à l'état de pluie |
| Basalte altéré, blocs de lit de rivière | faible | générique | générique | texture sous licence libre, répertoriée |

---

## (c) Données manquantes et à qui écrire

**À faire d'abord, sans écrire à personne :** ouvrir dans un navigateur, ou autoriser dans le réseau de la session, `diffusion.shom.fr`, `services.data.shom.fr`, `www.data.gouv.fr`, `www.service-public.pf` et `infoterre.brgm.fr`. L'essentiel des manques ci-dessous s'y trouve probablement.

| Manque | Où / à qui | Question précise |
|---|---|---|
| Points utilisés pour les « MNT » SHOM ; précision et densité | readme PDF, sinon SHOM (service diffusion) | « Les MNT 1 m du produit Tahiti SAU V. 20160630 sont-ils calculés sur la seule classe sol ? Quelle exactitude verticale a été contrôlée ? » |
| Cote NGPF du zéro hydrographique à Papeete | RAM 2025 du SHOM, port de Papeete ; sinon SHOM, base hydrographique de Polynésie | valeur au centimètre, niveau moyen, PHMA, PBMA |
| Précision du MNT 2013 ; fichier de Moorea ; LiDAR postérieur à 2015 | Section Cadastre-Topographie, Direction des affaires foncières (DAF) | méthode, exactitude, projets d'acquisition, altitudes officielles de l'Orohena, du Diadème et du Marau |
| Réutilisation de la carte géologique 1965 | BRGM, conditions InfoTerre | la feuille Tahiti 1/40 000 est-elle sous Licence Ouverte ? |
| Réutilisation de la carte pédologique | IRD, base Horizon | licence de la carte et de la notice Jamet |
| DTM de Moorea corrigé à la main | auteurs de l'article ACRS 2017 (A. Gruen, S. Kocaman) | accès et licence du DTM 5 m |
| Teintes réelles des roches, sols et sables | photos sur place avec charte de gris | sable sec et mouillé à Lafayette, Pointe Vénus et PK 18 ; talus de terre à Faaa et Pirae ; falaise du Tahara'a |

**À transmettre au domaine imagerie :** le catalogue 2019 de la section topographie range les photos aériennes d'archive et les mosaïques parmi les données raster **gratuites**. [E, paraphrase] Licence non lue. Cela peut débloquer la question de l'orthophoto. https://www.service-public.pf/daf/wp-content/uploads/sites/42/2021/03/SU-section-topo-brochure-2019-v.8-light-1.pdf
