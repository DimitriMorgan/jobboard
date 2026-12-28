# Sources

État au 22/12/2026. Ce tableau est la synthèse ; le détail de chaque domaine (toutes les pistes, y compris écartées) est dans
[`recherche/`](recherche/).

**Niveau de vérification.** ✅ fichier téléchargé et contrôlé ici. 🔎 page ou service ouvert, contenu non exploité.
📄 vu seulement dans un extrait de moteur de recherche : à relire avant usage.

## 1. Retenues, déjà en main

Toutes sont téléchargées par les scripts, avec URL, date et empreinte dans `data/brut/manifeste.json`.

| Source | Date | Couverture | Précision | Licence | Apport | Vérif. |
|---|---|---|---|---|---|---|
| [LiDAR SHOM « Tahiti SAU 2015 »](https://diffusion.shom.fr/donnees/altimetrie-littorale/lidar-polynesie-francaise-tahiti-2015.html), semis sol et sursol | 10-26/06/2015 | côte de Papenoo à Maraa, lagon compris | 9 pts/m² mesurés sur les toits ; vertical < 40 cm (annoncé) | Licence Ouverte 2.0, citer « Shom-SAU, 2015 » + DOI 10.17183/LIDAR_POLYNESIE_TAHITI_V20160630 | **Source principale** : sol, fond du lagon, toits, arbres | ✅ 2 paquets sur 18 |
| [MNT LiDAR 2015](https://www.data.gouv.fr/organizations/section-cadastre-topographie-de-la-polynesie-francaise) (Pays) | 2015 | 116,5 km², Mahina à Paea | 1 m ; NMAD 0,62 m | CC BY | Terrain et lagon prêts à l'emploi | ✅ |
| MNT 2013 (Pays) | 2013 | tout Tahiti | 5 m, mètres entiers ; NMAD 1,14 m | CC BY | Intérieur, crêtes, presqu'île | ✅ |
| MNT Moorea LiDAR 2015 (Pays) | 2015 | Moorea, littoral | 1 m | CC BY | Phase 3 | ✅ |
| [BD carto, bâtiments « EDI Bati »](https://services.arcgis.com/L4H4rU26VyhEF588/ArcGIS/rest/services/BD_carto_Polyn%C3%A9sie_Fran%C3%A7aise/FeatureServer/17) | édition 2020, photos de 2017 | Polynésie : 142 353 | voir [audit](audit.md) | CC BY | Contours et Z de gouttière ; nom et usage au clic (1 068 bâtiments) | ✅ |
| BD carto, 28 autres couches | 2020 | Tahiti et Moorea | dessinées sur photo aérienne | CC BY | Routes et leurs bords, murs, clôtures, piscines, quais, arbres, rivières, points cotés, antennes | ✅ |
| [Mode d'occupation du sol, DCA](https://www.arcgis.com/home/item.html?id=ab68e8034ea241ab8827a4353470e103) | 2018 | îles de la Société | dessiné à l'œil sur photo aérienne | Licence Ouverte 2.0, « DCA, 2018 » | Quartiers (centre, industrie et port, équipements) : type de façade, pavés, place de l'herbe | ✅ |
| [Zonage des plans d'aménagement (PGA)](https://www.arcgis.com/home/item.html?id=407d84365eb34516b419fc28a1ae7cb1) | en vigueur | 17 communes | – | **aucune licence affichée** | Retiré le 24/12/2026, remplacé par la ligne précédente. Il choisissait les types de façade et les pavés dans le .exe de la phase 1 et le premier de la phase 2 | ❌ |
| [OpenStreetMap, via Overture](https://docs.overturemaps.org/) | 16/12/2026 | Tahiti et Moorea | variable | **ODbL** : base séparée obligatoire | 85 bâtiments récents, passages piétons, lampadaires, carrefours à feux, noms ; parcs, allées, corbeilles et jeux (`94b`). Commerces écartés : 43 % à moins de 15 m du bon endroit | ✅ |
| [OpenStreetMap, via Overpass](https://overpass-api.de/) | 25/12/2026 | Le carré détaillé | variable | **ODbL** : base séparée obligatoire | Place et activité de 569 commerces et services, pour les enseignes, les terrasses, les étals et les deux-roues (`89`, `92b`). Ni nom ni marque repris. Saisies de 2009 à 2026 : un commerce a pu changer | ✅ |
| [MNT côtier SHOM](https://www.data.gouv.fr/datasets/mnt-topo-bathymetrique-cotier-de-tahiti) | nov. 2020 (notice) | tour de Tahiti, jusqu'à −120 m | 20 m ; **fonds à corriger de −1,02 m** | Licence Ouverte 2.0 | Fond marin hors LiDAR | ✅ |
| [MNT de façade SHOM](https://www.data.gouv.fr/datasets/mnt-bathymetrique-de-facade-de-tahiti-et-moorea) | 2020 (notice) | large de Tahiti et Moorea | 100 m | Licence Ouverte 2.0 | Couleur du large | ✅ |
| [Carte topographique 1/25 000](https://www.data.gouv.fr/datasets/cartes-topographiques-de-tahiti) | 2016 | Tahiti | – | CC BY | Contrôle visuel, toponymes | ✅ |
| [Météo-France, données horaires](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-horaires) | 1850 à aujourd'hui | 37 stations sur Tahiti et Moorea, dont Faa'a et Papeete | – | Licence Ouverte 2.0 | Vent, nuages, lumière, pluie réels | ✅ |
| [Copernicus DEM GLO-30](https://copernicus-dem-30m.s3.amazonaws.com/) | 2011-2015 | intérieur de Moorea, 80 km² | 30 m, arbres compris ; abaissé de 9 m | libre, mention « © DLR, © Airbus, fourni par l'Union européenne et l'ESA » | Silhouette de Moorea à l'horizon | ✅ |
| [Sentinel-2 L2A](https://registry.opendata.aws/sentinel-2-l2a-cogs/) | 20/07/2025, sans nuage | Tahiti et Moorea | 10 m | libre, mention « Copernicus Sentinel data 2025 » | Teinte et clarté réelles de l'île et du lagon, texture du sol dans le .exe | ✅ |
| [Orthophoto drone « rue Hamuta val »](https://map.openaerialmap.org/) | 28/08/2023 | 280 × 310 m, limite est du pilote | 2,5 cm | CC BY 4.0, Raimana A | Étalon de couleur des toits et sols ; formes des tôles pliées, chauffe-eau et panneaux des toits (`98_toits.py`). Regardée à l'œil pour les cours : allées, tours de maison, clôtures (`94a_abords.py`, `78b_limites.py`) | ✅ |
| [Panoramax](https://api.panoramax.xyz/) | 10/2019 et 01/2025 | 22 172 photos, 933 dans le pilote | 360° en 5 760 × 2 880, cap connu | CC BY-SA 4.0 | Référence regardée à l'œil : façades, lampadaires, terre-pleins, temple de Paofai, gare maritime et ses passerelles d'embarquement (quatre vues prises depuis la rade le 12/01/2025). Aucun pixel dans la maquette. Vues de « motocultrice » (13/10/2019) et « MakwaWes » (12/01/2025) | ✅ 930 images |
| [Wikimedia Commons](https://commons.wikimedia.org/wiki/Category:Papeete) | 2002 à 2026, quelques-unes d'avant 1950 | 189 photos indexées | variable | par fichier, lue une à une | Repères ; 107 utilisables en texture. Regardées à l'œil pour les monuments (`80`, `86`) : Assemblée (Apf 2012 et Remi Jouan 2009, CC BY-SA 3.0 ; veromortillet 2007, CC BY 2.5), Présidence (Vilallonga, CC BY-SA 3.0 ; Saga70 2018, CC BY-SA 4.0), Poste (Jérémie Silvestro 2016, CC BY-SA 4.0). Regardées à l'œil pour la mer, les nuages et les lointains (`ue/mer.py`, `ue/ciel.py`) : rade (Jérémie Silvestro 2016, CC BY-SA 4.0), port et Moorea (AAMORITZ 2017, CC BY-SA 4.0) | 🔎 index fait ; 23 photos dans `data/brut/monuments`, avec leur manifeste |
| [Grille de géoïde GGPF10 (IGN)](https://cdn.proj.org/fr_ign_ggpf10-Tahiti.tif) | 2010 | Tahiti | environ 5 cm | ouverte | GPS des photos vers NGPF | ✅ |
| [Règlement d'urbanisme de Papeete, 2003](https://www.service-public.pf/sau/wp-content/uploads/sites/26/2021/03/JOPF-2003-10-NS-219-268.pdf) | 24/11/2003, **en révision** | commune de Papeete | – | texte officiel | Galeries de 3 m, façades de 16,50 m au plus, toits à 45° (section 5) | ✅ |

## 2. À demander : elles changeraient vraiment le résultat

Messages prêts dans [`mails.md`](mails.md).

| Source | Détenteur | Apport | Urgence |
|---|---|---|---|
| **Photos aériennes de 2017** ayant servi à dessiner les bâtiments, et mosaïque **2010 à 10 cm** | DAF, cellule topographie | Couleur réelle de chaque toit, rue et arbre | Avant la phase 2 |
| Pléiades Neo 2024 (30 cm) | DAF ; CNES et Airbus | La plus récente | Avant la phase 2 |
| Panoramas de toutes les rues de Papeete et Pirae, **originaux** | Tahiti 360 (Christophe Courcaud) | Les façades de l'intérieur de la ville | Avant la phase 2 |
| Plans du terminal Te Anuanua, du quai au long cours et de la gare maritime | Port autonome | Bâtiments absents de toutes les bases | Phase 1 si possible |
| Inventaire des 480 arbres | Ville de Papeete | Espèces et positions réelles | Phase 2 |
| Points lumineux, poteaux et câbles | Ville, EDT, Onati | Nuit et lignes aériennes | Phase 2 |

## 3. À activer avec une clé ou un compte

| Source | Ce qu'il faut | Apport attendu |
|---|---|---|
| **Mapillary** | compte et clé gratuits | Couverture de Papeete **inconnue** ; peut combler l'intérieur de la ville. CC BY-SA |
| Quixel Megascans, sur Fab | compte Epic | Matériaux et végétation 📄. À relire : l'offre et la licence le jour du téléchargement |
| Flickr | compte Pro payant | Faible. À ne payer que si le reste ne suffit pas |

## 4. Matériaux, modèles et outils libres 📄

| Source | Licence | Usage |
|---|---|---|
| [Poly Haven](https://polyhaven.com/license) | CC0 | Goudron, béton, herbe, terre, sable, tôle, enduit, roche, écorce ✅ 10 matières, utilisées en phase 2 (`38_matieres.py`) |
| [DejaVu](https://dejavu-fonts.github.io/License.html), livrée avec matplotlib | Bitstream Vera, domaine public pour les ajouts | Lettres des affiches, banderoles et panneaux ✅ (`92_visuels.py`). Dessins fabriqués par le script, sans image extérieure |
| [ambientCG](https://docs.ambientcg.com/license/) | CC0 | En réserve |
| Modèles du projet : arbres, véhicules, bateaux, mobilier | au projet | Fabriqués par `75_arbres_tahiti.py` et `limbes.py` (contours et images des feuilles), `76c_pieds.py`, `77_objets.py`, `78b_limites.py`, `94_jardin.py`, `94a_abords.py` et `98_talus.py`, sans modèle ni image de tiers ✅ |
| [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) | MIT, © 2020 Microsoft | 17 passants (`90_personnages.py`), visages effacés, marques et dessins retirés, vêtements ramenés au gris pour être teints ; cinq mouvements, dont sont tirés les autres (`gestes.py`). Chapeau, casquette, lunettes, téléphone, panier, fleur, paréo et étoffes : fabriqués par `tenues.py`, sans modèle ni image de tiers. Le texte de la licence accompagne l'application ✅ |
| [roofer](https://github.com/3DBAG/roofer) | GPLv3, hors ligne seulement | Reconstruction des toits depuis le LiDAR ✅ utilisé en phase 1, version 1.1.0-beta.2 |
| [Allen Coral Atlas](https://allencoralatlas.org/resources/) | CC BY 4.0, à confirmer | Sable, corail et roche du lagon |
| [GTFS Tahiti](https://www.data.gouv.fr/datasets/gtfs-tahiti) | Licence Ouverte 2.0 | Arrêts de bus |

## 5. Ce que dit le règlement d'urbanisme (lu)

Zone UA, le centre-ville. Il décrit ce qui est **permis**, pas ce qui existe : il sert de contrôle, jamais de mesure.
- Galerie couverte obligatoire au rez-de-chaussée : 3 m de profondeur, **3,50 m sur le boulevard Pomare**, 3 m de hauteur libre au
  moins. Piliers à 0,25 m en retrait de l'alignement.
- Façades : 16,50 m au plus (22,70 m en zone UBa). Faîtage : 25 m au plus.
- Toits à 45°, teintes « ocres ou brunes » de préférence, ni trop claires ni réfléchissantes.
- Le texte lui-même décrit l'aspect réel comme « très disparate ».

## 6. Écartées

| Source | Pourquoi |
|---|---|
| Semis « MNT » du SHOM à 1 et 5 m | Surfaces lissées. Les semis de points sont meilleurs |
| KartaView | Certificat de sécurité invalide : connexion refusée par prudence |
| Geofabrik | Inaccessible d'ici ; Overture et Overpass fournissent les mêmes données |
| IGN BD ORTHO | Ne couvre pas la Polynésie 📄 |
| Bing, Esri, Mapbox | Copie hors ligne interdite 📄 |
| Google Open Buildings, Microsoft, GlobalBuildingAtlas | Moins précis que la BD carto, ou couverture non confirmée 📄 |
| SRTM | Mailles de 30 m. Comparé à Copernicus sur Moorea : équivalent (écart type robuste de 7 m entre les deux) ✅ |
| Gaussian splatting pour les repères | Lourd, mal éclairé, non mesurable. Le maillage reste préférable 📄 |

## 6 bis. Références lues, sans rien en copier

| Référence | Sert à |
|---|---|
| National Tropical Botanical Garden (ntbg.org), NParks Flora & Fauna Web, Flora of North America, Australian Tropical Rainforest Plants, USDA Forest Service, Little et Skolmen 1989, Morton 1987, Ragone 2006, UICN GISD, Wikipedia | Longueur, largeur et forme des feuilles de chaque espèce. Le détail est en commentaire dans `scripts/75_arbres_tahiti.py` |
| Vues Panoramax de 2019 et 2025 (CC BY-SA 4.0) | Part des couleurs de voitures (181 comptées à l'œil), allure des plaques, étages et couleurs de 97 façades ; part des balcons garnis, des stores de boutique, des rideaux, des murs sales et des tags, comptée à l'œil sur soixante vues de 2025. 48 vues du front de mer et de l'avenue du Prince Hinoi : garde-corps, bittes, bornes et bande plantée de la marina, nombre de mâts en 2019 (`94b`). Environ 80 vues de rue : matière des murs, types de clôture, portails, algues et coulures, plantes qui débordent (`78b`, `94a`) |
| Vues Panoramax de 2019 et 2025 (CC BY-SA 4.0) | Port, tronc et écorce des arbres, contre-jour, pied des arbres, cocotiers du front de mer : regardés à l'œil sur trente-six vues (`75`, `76`, `76c`, `ue/vegetation.py`). Aucun pixel dans la maquette |
| Vues Panoramax de 2019 et 2025 (CC BY-SA 4.0) | Talus : trente vues seulement en montrent un à moins de 12 m, presque toutes sur la voie express de l'ouest et vers Pirae. Hautes herbes en partie sèches, terre rouge-brun frangée d'herbe, parapets de béton, regardés à l'œil (`98_talus`). Aucune ne montre une route de colline. Aucun pixel dans la maquette |
| Vues Panoramax de 2019 (CC BY-SA 4.0), une soixantaine, un dimanche en fin d'après-midi, 3,1 km de grandes rues | Panneaux, affiches, deux-roues, bacs, terrasses et poteaux d'incendie comptés à l'œil (`92`, `92b`). Deux poteaux d'incendie et un transformateur seulement : leur nombre en ville est donc très approché. Aucun pixel dans la maquette |
| Vues Panoramax de 2019 et 2025 (CC BY-SA 4.0), quarante-neuf vues de rue à moins de 15 m des murs | Parement, soubassement, rez-de-chaussée et rideaux de fer de vingt-neuf murs visibles, fond des loggias de vingt-quatre immeubles, comptés à l'œil (`45`, `ue/bati.py`). Échantillon petit : les parts sont approchées. Aucun pixel dans la maquette |
| Vues Panoramax de 2019 et 2025 (CC BY-SA 4.0) et photos de Wikimedia Commons de 2012, une centaine | Sol des rues, regardé à l'œil (`70`, `78`, `98_sols`, `ue/usure.py`) : caniveaux, terre au pied des bordures, reprises et bords du goudron, plaques, bateaux, revêtement des trottoirs du centre. Clarté du goudron rapportée à celle de la peinture, sur 15 vues de trois dates : 0,22 en médiane, contre 0,17 dans la matière. Aucun pixel dans la maquette |

## 7. Google : à quoi il servirait, et comment

Tu as levé l'exclusion du brief, sans aspiration en masse. Ce que les conditions de Google permettent, à ma connaissance, c'est
l'**affichage en direct** par l'interface officielle, avec une clé. Elles excluent d'enregistrer les images, d'en tirer des textures ou de
redessiner la géométrie. Je m'y tiens : sinon le .exe ne serait pas diffusable.

| Manque réel | Ce que Google apporterait | Limite |
|---|---|---|
| Façades de l'intérieur de la ville (96 % des bâtiments sans photo libre) | Street View, à regarder par toi pour choisir où photographier | Pas de copie dans le projet |
| Comparaison visuelle de l'ensemble | Tuiles 3D photoréalistes affichées dans l'éditeur, en couche de contrôle désactivable | Internet et clé payante à l'usage ; **présence de Tahiti non vérifiée** |

**Mon avis : rien d'indispensable.** Une marche de deux heures avec une caméra 360° apporterait plus, avec tous les droits.

## 8. Obligations de licence dans l'application

- Écran de crédits : SHOM, Pays (DAF), Météo-France, Copernicus, contributeurs OpenStreetMap, auteurs des photos.
- **ODbL :** les objets OSM restent dans leur propre fichier, avec leur identifiant. Ne pas les fusionner avec la BD carto.
- **CC BY-SA :** une texture tirée d'une photo de rue doit être republiée sous la même licence. Par défaut, ces photos servent de
  référence. S'il faut en tirer une texture, elle ira dans un dossier à part, jamais dans un atlas commun.
- Une photo libre ne libère pas l'œuvre qu'elle montre : sculptures et façades d'architecte récentes sont à traiter au cas par cas.
  Voir [`recherche/reperes.md`](recherche/reperes.md).
