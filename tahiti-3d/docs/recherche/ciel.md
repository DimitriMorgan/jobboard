# Ciel et lumière : recherche documentaire (phase 0)

Rédigé le 22 décembre 2026. Domaine : soleil, lune, nuages, brume, pluie, éclairage nocturne, exposition.

## À lire avant tout : niveau de vérification

**Aucune page web n'a pu être ouverte.** La politique réseau de la session a refusé `dev.epicgames.com` et `aeronet.gsfc.nasa.gov` (seuls hôtes essayés ; je n'ai pas insisté sur d'autres). Tout fait tiré du web a donc été **vu seulement dans un extrait de recherche**. Les citations sont celles que rend l'outil de recherche, à relire sur la page avant de s'y fier. Aucune licence n'a été lue à la source.

Codes utilisés :
- **[E]** : vu seulement dans un extrait de recherche.
- **[C]** : calculé ou vérifié ici, en local, rejouable.
- **[D]** : déduit par raisonnement, à confirmer.
- **[M]** : connaissance générale, non vérifiée pendant cette session.

Volume : 31 recherches (dont 1 en erreur), 3 lectures de page tentées, 3 refusées.

---

## Réponses aux six questions

### 1. Soleil et lune

**Fuseau.** [C] `Pacific/Tahiti` dans tzdata 2026.6 : UTC−10 constant de 1970 à 2036, sans heure d'été. Dans Unreal : TimeZone = −10, heure d'été désactivée.

**Convergence des méridiens (EPSG:3297).** [C] pyproj 3.8.0, `Proj.get_factors`, recoupé par une transformation directe de deux points :

| Lieu | Convergence | Écart latéral si on l'oublie, à 10 km | Facteur d'échelle |
|---|---|---|---|
| Papeete centre (−149,5675 ; −17,54) | **+0,774°** | 135 m | 1,000519 |
| Coin NO du pilote | 0,779° | 136 m | 1,000531 |
| Coin SE du pilote | 0,770° | 134 m | 1,000506 |
| Orohena | 0,756° | 132 m | 1,000466 |
| Taravao | 0,701° | 122 m | 1,000336 |
| Ouest de Moorea | 0,883° | 154 m | 1,000797 |

- Sens : le nord géographique est **à l'ouest** du nord de la grille. Donc **azimut grille = azimut vrai − 0,774°**.
- 0,77° vaut environ 1,5 diamètre solaire. C'est invisible à l'œil dans la rue, mais mesurable quand on cale des ombres ou un coucher de soleil derrière Moorea.
- Une seule valeur suffit pour Papeete (variation de 0,01° sur le pilote). Pour toute l'île, l'écart atteint 0,08° entre Papeete et Taravao : négligeable.
- Si le projet passait à Cesium (repère géocentrique), cette correction ne s'appliquerait pas de la même façon. [D]

**Algorithme.**
- Plugin Sun Position Calculator [E] : on fournit latitude, longitude, orientation, date et heure. La structure de sortie contient azimut, élévation, élévation corrigée de la réfraction, midi solaire, lever et coucher. Aucune précision ni référence d'algorithme n'a été trouvée.
- NREL SPA [E] : incertitude de ±0,0003°. Son code C est soumis à des conditions ; la documentation de pvlib dit « Due to license restrictions, the C code must be downloaded seperately and used in accordance with it's license ». **À ne pas intégrer dans l'exécutable** sans avoir lu ces conditions. Cette précision est de toute façon inutile ici : l'erreur dominante est l'orientation du nord.
- Celestial Vault [E] : plugin Epic décrit comme « DaySequence implementation of a Celestial Vault for Earth using ephemeris », rangé dans les plugins expérimentaux, présent en 5.6. Étoiles issues de catalogues (champs HipparcosID, YaleBrightStarID, magnitude, ascension droite, déclinaison), importables en CSV. **Prise en charge de la Lune et de la Voie lactée : non confirmée.**

**Table de contrôle** [C] : formules NOAA/Meeus recodées ici, sans réfraction, Papeete centre. À comparer à la sortie du plugin.

| Date | Heure locale | Élévation | Azimut vrai | Azimut grille |
|---|---|---|---|---|
| 20/03/2026 | 9 h | 41,08° | 73,90° | 73,13° |
| 20/03/2026 | 15 h | 43,59° | 287,77° | 286,99° |
| 21/06/2026 | 9 h | 29,89° | 48,49° | 47,71° |
| 21/06/2026 | 12 h | 49,02° | 0,06° | 359,29° |
| 21/06/2026 | 15 h | 29,95° | 311,57° | 310,80° |
| 22/12/2026 | 9 h | 48,29° | 105,80° | 105,02° |
| 22/12/2026 | 12 h | 84,07° | 186,56° | 185,79° |
| 22/12/2026 | 15 h | 46,94° | 254,18° | 253,41° |

| Date | Lever | Azimut | Midi solaire | Hauteur | Coucher | Azimut |
|---|---|---|---|---|---|---|
| 20/03 | 06:02 | 90,2° | 12:05 | 72,3° | 18:09 | 270,0° |
| 21/06 | 06:28 | 65,6° | 12:00 | 49,0° | 17:33 | 294,4° |
| 23/09 | 05:47 | 90,5° | 11:51 | 72,8° | 17:55 | 269,3° |
| 22/12 | 05:22 | 114,9° | 11:57 | 84,1° | 18:33 | 245,0° |

**Pièges.**
- [C] Soleil de midi **au nord** du 31 janvier au 10 novembre environ, au sud le reste de l'année. Passage au zénith vers le 30 janvier et le 11 novembre : à ces dates, l'azimut varie très vite autour de midi et une rotation interpolée peut sauter.
- [C] Crépuscule civil court : 22 à 24 minutes ; nuit astronomique 72 à 82 minutes après le coucher.
- [C, emprise de Moorea approchée] Vue de Papeete, Moorea occupe à peu près les azimuts 254° à 288°. Le soleil se couche donc derrière l'île de début février à début mai et de début août à début novembre environ. À recalculer avec le relief de Moorea.
- [M] Axes : le nord attendu par l'acteur SunSky et celui du plugin GeoReferencing peuvent différer de 90°. Test : planter un mât vertical, comparer son ombre au tableau ci-dessus, puis régler North Offset en incluant les 0,774°.
- [E] Un fil du forum Epic signale que `GetSunPosition` casse SunSky en mode autonome sous UE 5.5 ; contournement : retarder l'appel. **À tester dans le premier .exe.**
- [M] La Lune et les constellations apparaissent « à l'envers » pour qui a des références de l'hémisphère nord. L'heure EXIF des photos de touristes est souvent restée à leur fuseau d'origine : vérifier par les ombres.

### 2. Climat

Ce qui est disponible reste maigre. **Je n'ai trouvé aucune mesure, pour Faa'a, de la base des nuages, de l'inversion, de la visibilité ou de l'humidité.**

| Fait | Source | Niveau |
|---|---|---|
| Saison fraîche : alizés plus secs et stables, nébulosité faible, seulement de petits cumulus coiffant les sommets des îles hautes | meteo.pf, « Le climat de Tahiti en saison fraîche » | [E] |
| Saison chaude : cumulus associés aux alizés humides, averses éparses | même page | [E] |
| Mara'amu : côtes sud et est sous nuages bas, côtes nord et ouest sèches avec éclaircies | meteo.pf/en/node/569580 | [E], bulletin, pas une statistique |
| Pluie annuelle : 1500 à 2500 mm à l'ouest, 3500 à 4500 mm à l'est | extrait rattaché à une page Météo-France Polynésie, page exacte à confirmer | [E] |
| Août : ciel dégagé à partiellement nuageux 77 % du temps. Décembre : très nuageux ou couvert 77 % du temps | weatherspark.com, aéroport de Faa'a | [E], agrégateur, ordre de grandeur |
| Pluie : décembre 6,9 pouces (175 mm), septembre 1,0 pouce (25 mm) | weatherspark.com | [E], idem |
| Base de l'inversion d'alizé : environ 500 m à l'est des anticyclones, environ 2000 m vers l'ouest et l'équateur | glossaire de l'AMS | [E], **général, pas Tahiti** |
| Cycle journalier de l'inversion : plus haute la nuit, plus basse l'après-midi | étude à Hilo, Hawaï, en été | [E], **analogue, pas Tahiti** |

- **Écart entre sources** : la saison sèche va d'avril à octobre sur une page de meteo.pf, de mai à octobre environ sur une autre.
- **Valeur à ne pas utiliser** : une insolation de 2117,5 h/an est attribuée à Faa'a par l'outil de recherche, mais il signale une page mal structurée et a mélangé dans une autre réponse les chiffres d'Afaahiti 7 (1174 mm, 130 jours) avec ceux de Faa'a.
- **Nuages accrochés l'après-midi** : l'accrochage au relief est décrit dans les bulletins ; le **renforcement l'après-midi n'est pas démontré** par ce que j'ai trouvé (le seul extrait qui le dit vient de la page des Australes).

**Valeurs de départ proposées** [D], à remplacer par des mesures :
- Base des cumulus : 600 à 750 m, par la règle de 125 m par degré d'écart au point de rosée, pour 28 °C et 70 à 75 % d'humidité. Ces deux entrées sont supposées.
- Sommet des cumulus d'alizé : vers 2000 m.
- **Conséquence** : la base serait bien en dessous des crêtes, et l'Orohena (2241 m) pourrait dépasser de la couche. Les nuages doivent donc couper le terrain, pas flotter au-dessus.

**Données ouvertes.**
- Météo-France, données de base [E] : couvrent « toutes les stations de métropole et d'outre-mer depuis leur ouverture », CSV compressés par département. **Piège** : « Les heures sont exprimées en UTC pour la métropole et en FU pour l'outre-mer », alors que METAR et ERA5 sont en UTC. Présence d'un fichier 987 : non confirmée.
- **Identifiant de station** : Tahiti-Faa'a est le n° OMM **91938** sur Infoclimat [E]. Le 98713 du cahier des charges est le code postal de Papeete [E], pas un numéro de station.
- METAR NTAA : **non recherché**. C'est la meilleure piste pour la base des nuages et la visibilité.
- ERA5 : licence CC-BY depuis le 2 juillet 2025 [E]. Maille d'environ 0,25° [M] : Tahiti y tient en une ou deux cellules, donc aucun nuage orographique. Utile pour le vent et l'humidité du large seulement.

### 3. Aérosols et ozone

- Smirnov et al. 2002 (J. Atmos. Sci. 59, 501) [E] : épaisseur optique à 500 nm de **0,07 en moyenne, 0,06 en mode**, écart-type 0,02 à 0,05 ; exposant d'Angström **0,3 à 0,7**. L'extrait l'attribue à Tahiti, mais il peut s'agir des sites du Pacifique groupés (Lanai, Nauru, Tahiti) : à vérifier dans l'article. Atlantique : 0,14.
- Ozone : Papeete a été un site SHADOZ en 1998-1999 [E]. Aucune colonne totale trouvée. Hypothèse de calcul : 250 à 270 DU [M] ; l'effet sur l'éclairement est de 0,1 klx, donc sans enjeu.

**Conversion pour Sky Atmosphere** [C] : extinction au sol (km⁻¹) = épaisseur optique ÷ hauteur d'échelle (km).

| Longueur d'onde | Épaisseur optique aérosols (α = 0,5) | Extinction Mie, H = 1,2 km | Épaisseur optique Rayleigh | Diffusion Rayleigh, H = 8 km |
|---|---|---|---|---|
| 440 nm | 0,075 | 0,062 | 0,243 | 0,0303 |
| 550 nm | 0,067 | 0,056 | 0,097 | 0,0122 |
| 680 nm | 0,060 | 0,050 | 0,041 | 0,0051 |

- [M] De mémoire, le réglage Mie par défaut d'Unreal (diffusion 0,003996, absorption 0,000444, H = 1,2 km) correspond à une épaisseur optique d'environ 0,005, soit **12 fois moins que Tahiti**. Les extraits n'ont confirmé que la hauteur Rayleigh de 8 km. **À lire dans l'éditeur avant d'appliquer.**
- Portée visuelle déduite au niveau de la mer [C] : 58 km pour H = 1,2 km, 86 km pour H = 2 km. Moorea (environ 20 à 28 km) doit rester nette, légèrement bleutée.
- Le brouillard exponentiel doit rester quasi nul par beau temps : sinon la brume est comptée deux fois. [D]

**Conditions AERONET** [E] : le responsable du site a « priority use » et « is entitled to be informed of any other use of that site data » ; il faut « consult with the PI(s) and Co-I(s) of the data to be used ». Ce sont des consignes d'usage : **licence non établie**. Citer l'article publié évite d'utiliser les données brutes.

### 4. Éclairage nocturne et étoiles

| Fait | Source | Niveau |
|---|---|---|
| Taunoa : passage prévu de **142** luminaires routiers en LED, 44 mâts et 96 boîtiers remplacés, près de 38 millions XPF | ville-papeete.pf, article 2921 | [E] |
| Centre-ville : près de **250** luminaires à rénover en 2021, sauf imprévu ; réalisation non confirmée | même article | [E] |
| La Ville veut encore rénover l'éclairage des grands axes et des quartiers, en LED | Radio 1, « Caméras, caserne, éclairage… » | [E], date non lue |
| Front de mer et RDO : compétence du ministère de l'Équipement ; LED annoncées | Radio 1, « Eclairage de la RDO… » | [E], article ancien |
| Recâblage de l'éclairage du bd Pomare et de l'av. Pouvanaa-a-Oopa | Lexpol, appel d'offres 75-17 MET | [E] |
| Température de couleur, extinction nocturne, type de lampes d'origine | non trouvé | **donnée manquante** |

Conclusion : **parc mixte probable** [D], LED à Taunoa et sans doute au centre, ailleurs inconnu. Ne pas appliquer une teinte unique à toute la ville sans photo de nuit récente.

- **Black Marble VNP46A4** [E] : 15 secondes d'arc, soit 442 × 461 m par pixel à Papeete [C]. Le pilote entier tient en **8 × 7 pixels** : sert à doser l'intensité relative des quartiers, jamais à placer un lampadaire. Licence : un catalogue NASA indique « This dataset is openly shared, without restriction, in accordance with the EOSDIS Data Use and Citation Guidance » ; une fiche Data.gov renvoie à « usa.gov/government-works », une autre dit « No license information was provided ».
- **Photos de nuit libres** : aucune trouvée sur Wikimedia Commons par la recherche. Seule piste : une photo NOAA du port au crépuscule, face à Moorea ; licence non établie.
- **Ciel étoilé** : NASA SVS Deep Star Maps 2020 [E], environ 1,7 milliard d'étoiles (Hipparcos-2, Tycho-2, Gaia DR2), EXR de 8k à 64k en coordonnées célestes, tout le ciel, donc hémisphère sud et Voie lactée compris. Crédits : NASA/GSFC SVS et ESA/Gaia/DPAC. Licence non établie.

### 5. Nuages volumétriques

**Mesures publiées : aucune sur RTX 4080 Super.** Les seuls chiffres trouvés :

| Coût GPU | Contexte | Niveau |
|---|---|---|
| 1 à 2 ms | shader tiers, RTX 3080 Ti, 1440p, dans l'éditeur (ArtStation, page de vendeur) | [E] |
| 1 à 1,5 ms « usually » ; 6 à 7 ms dans une scène chargée ; **+2 à 3 ms** pour les ombres de nuages | message du forum Epic, carte non précisée | [E] |
| 0,6 ms pour ciel et nuages réunis | exemple de la documentation Epic, contexte non lu | [E] |

- Budget proposé [D] : 2 à 3 ms sur les 16,6 ms, ombres comprises. À mesurer avec `stat gpu` sur la machine cible.
- `r.VolumetricRenderTarget.Mode 1` : trace en demi-résolution puis reconstruction, plus cher et plus beau [E].
- Le nuage natif n'est pas pris en compte par le lancer de rayons, seulement par le Sky Light [E].

**Accrocher les nuages aux sommets.**
- Aucune méthode documentée trouvée. Un utilisateur du forum note que les nuages natifs « don't play nice with low to ground geo » [E]. Une réponse d'un autre fil indique qu'on peut descendre la base à 0 m [E].
- Méthode à prototyper [D] : une seule couche native (base vers 600 m, sommet vers 2500 m), dont le matériau lit une carte 2D géoréférencée. Cette carte est calculée depuis le relief : altitude lissée, pente et exposition au vent. La densité augmente au vent et sur les crêtes ; un paramètre d'heure module la couverture.
- Repli pour un ou deux sommets vus de près : Heterogeneous Volumes, qui acceptent des VDB depuis la 5.3 [E].
- Plugins : packs du commerce vus (Scenic Volumetric Clouds, 176 presets), aucun ne documente un placement selon le relief. **Aucun achat recommandé avant le prototype.**

### 6. Exposition et colorimétrie

**Valeurs de référence** [C, modèle spectral simple, non mesuré] :

| Grandeur | Valeur |
|---|---|
| Éclairement direct normal, soleil au zénith, au sol (AOD 0,07) | **111 klx** (108 à 113 pour AOD 0,10 à 0,05) |
| Idem, soleil à 30° de hauteur | 93 klx |
| EV100 correspondant à 100, 110 et 125 klx (lumière incidente, C = 250) | 15,3 ; 15,4 ; 15,6 |

- Unreal [E] : la lumière directionnelle prend un « Direct Normal Illuminance » en lux. Un message du forum rappelle qu'un luxmètre à plat additionne soleil et ciel : ne pas saisir une valeur globale (100 à 125 klx) comme si c'était le soleil seul.
- [M] De mémoire du code, l'intensité saisie est interprétée comme l'éclairement au sol avec le soleil au zénith, puis atténuée selon la hauteur. Si c'est exact, saisir **environ 111 000 lx**, constant, et ne pas le réduire soi-même le soir. À vérifier : viser une sphère blanche à 90° puis 30°, le rapport doit valoir environ 0,84.

**Protocole de comparaison avec les photos** [D] :
1. Passer en exposition manuelle, activer la plage de luminance étendue, couper l'exposition locale, le bloom et le vignettage.
2. Reprendre l'exposition de la photo : EV100 = log2(N²/t) − log2(ISO/100). Exemple : f/8, 1/500 s, ISO 100 donne 15,0 [C].
3. Reprendre date, heure, focale et position ; vérifier l'heure par une ombre.
4. Comparer des **rapports** (ombre/soleil, zénith/horizon, crête proche/lointaine), pas des couleurs absolues : un JPEG contient une courbe et une balance des blancs inconnues.
5. Pour une comparaison absolue, il faut un RAW avec une charte de couleurs photographiée dans la même lumière.

---

## (a) Tableau des sources

Vérification : E = extrait seulement, C = contrôlé en local, N = non recherché.

| Source | URL | Date | Couverture | Précision / résolution | Licence | Apport | Décision | Vérif. |
|---|---|---|---|---|---|---|---|---|
| pyproj / EPSG:3297 | local | pyproj 3.8.0 | Polynésie, 150°O à 144°O | exact pour l'usage | licence non établie ici | convergence 0,774° | **Retenue** | C |
| tzdata, `Pacific/Tahiti` | local | 2026.6 | 1970-2036 testé | exact | licence non établie ici | UTC−10 sans heure d'été | **Retenue** | C |
| Sun Position Calculator, SunSky | https://dev.epicgames.com/documentation/en-us/unreal-engine/geographically-accurate-sun-positioning-tool-in-unreal-engine | n. l. | Terre | non publiée dans les extraits | livré avec le moteur ; licence non établie | soleil et réfraction | **Retenue**, à valider avec la table | E |
| Celestial Vault | https://dev.epicgames.com/documentation/en-us/unreal-engine/celestial-vault-plugin-for-unreal-engine | UE 5.6 | Terre | éphémérides ; précision non lue | idem | étoiles, peut-être Lune | **À tester** : expérimental | E |
| NREL SPA | https://midcdmz.nrel.gov/spa | n. l. | Terre | ±0,0003° | conditions à accepter, texte non lu : licence non établie | étalon | **Écartée** de l'exe : précision inutile, licence à risque | E |
| Météo-France, base horaire | https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-horaires | màj continue | métropole et outre-mer | station, horaire | **licence non établie** ; « Licence Ouverte version 2.0 » vue seulement pour le jeu « Postes » | vent, humidité, nébulosité éventuelle | **Retenue sous réserve** : licence et fichier 987 | E |
| Météo-France, base quotidienne | https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes | màj continue | idem | station, jour | idem | pluie, insolation | **Retenue sous réserve** | E |
| meteo.pf, saison fraîche | https://meteo.pf/fr/actualites/le-climat-de-tahiti-en-saison-fraiche | n. l. | Tahiti | qualitatif | licence non établie | types de nuages par saison | **Retenue** comme description | E |
| meteo.pf, station Faaa | https://meteo.pf/fr/climat/releves/polynesie-francaise/faaa | 1991-2020 | Faa'a | normales | licence non établie | normales | **En attente** : extrait incohérent | E |
| Atlas climatologique de la Polynésie française | non trouvée | révisé 2020 | Polynésie | cartes par archipel et saison | licence non établie | vent, insolation, pluie | **À demander** | E |
| WeatherSpark Faa'a | https://weatherspark.com/y/145072/Average-Weather-at-Fa'a'%C4%81-International-Airport-French-Polynesia-Year-Round | n. l. | Faa'a | statistiques mensuelles | licence non établie | nébulosité, ordre de grandeur | **Contrôle seulement** | E |
| Infoclimat 91938 | https://www.infoclimat.fr/observations-meteo/archives/25/decembre/1999/tahiti-faaa/91938.html | depuis 1973 | Faa'a, 2 m | horaire | licence non établie | identifiant OMM | **Écartée** comme données | E |
| METAR NTAA | non recherchée | | Faa'a | n. l. | licence non établie | base des nuages, visibilité | **À chercher en priorité** | N |
| ERA5 | https://forum.ecmwf.int/t/cc-by-licence-to-replace-licence-to-use-copernicus-products-on-02-july-2025/13464 | en continu | monde | environ 0,25° [M] | « Licensed under CC-BY-4.0 » (Confluence ECMWF, extrait) | vent et humidité du large | **Secondaire** : trop grossier | E |
| Glossaire AMS, inversion d'alizé | https://glossary.ametsoc.org/wiki/Trade_inversion | n. l. | tropiques | 500 à 2000 m | licence non établie | plafond des cumulus | **Retenue** par défaut | E |
| Smirnov et al. 2002 | https://journals.ametsoc.org/view/journals/atsc/59/3/1520-0469_2002_059_0501_opoaai_2.0.co_2.xml | 2002 | îles, dont Tahiti | AOD 0,07, α 0,3 à 0,7 | article cité, licence non établie | trouble atmosphérique | **Retenue** | E |
| AERONET, site Tahiti | https://aeronet.gsfc.nasa.gov/new_web/data_usage.html | n. l. | Tahiti | séries | consignes d'usage ; licence non établie | saisonnalité | **En attente** : prévenir le responsable | E |
| SHADOZ Papeete | https://tropo.gsfc.nasa.gov/shadoz/Archive.html | 1998-1999 | Papeete | sondages | licence non établie | ozone, et peut-être inversion | **À examiner** : seuls sondages locaux repérés | E |
| Black Marble VNP46A4 | https://www.earthdata.nasa.gov/data/catalog/laads-vnp46a4-2-0 | annuel | monde | 442 × 461 m à Papeete | « openly shared, without restriction… » | intensité par quartier | **Retenue** pour le dosage | E |
| VIIRS, composites EOG | non trouvée | | monde | n. l. | licence non établie | idem | **Écartée** : doublon | E |
| Ville de Papeete, art. 2921 | http://www.ville-papeete.pf/articles.php?id=2921 | vers 2020-2021 | Taunoa, centre | 142 + 250 luminaires | licence non établie | type de lampes | **Retenue** comme fait | E |
| Radio 1, RDO et front de mer | https://www.radio1.pf/eclairage-de-la-rdo-bientot-la-fin-du-black-out/ | n. l. | RDO, front de mer | qualitatif | presse, licence non établie | gestionnaire | **Retenue** comme fait | E |
| Lexpol 75-17 MET | http://lexpol.cloud.pf/LexpolAfficheAnnonceDetail.php?texte=24919 | 2017 [D] | bd Pomare, av. Pouvanaa-a-Oopa | dossier non lu | licence non établie | le dossier d'appel d'offres peut décrire mâts et lampes | **À demander** | E |
| Deep Star Maps 2020 | https://svs.gsfc.nasa.gov/4851 | 09/09/2020 | tout le ciel | EXR 8k à 64k | crédits lus, licence non établie | étoiles, Voie lactée | **Retenue sous réserve** | E |
| Photo NOAA, port au crépuscule | https://photolib.noaa.gov/Collections/Its-A-Small-World/Other/emodule/683/eitem/22893 | n. l. | port vers Moorea | 1 photo | licence non établie | référence crépuscule | **À vérifier** | E |
| Documentation Volumetric Cloud | https://dev.epicgames.com/documentation/en-us/unreal-engine/volumetric-cloud-component-in-unreal-engine | n. l. | | | | réglages et coûts | **Retenue** | E |
| Documentation unités physiques | https://dev.epicgames.com/documentation/en-us/unreal-engine/using-physical-lighting-units-in-unreal-engine | n. l. | | | | lux, EV100 | **Retenue** | E |

n. l. = non lue.

---

## (b) Détails visuels à reproduire

| Détail | Impact | Niveau de preuve |
|---|---|---|
| Position du soleil selon date et heure, UTC−10, convergence de 0,774° | Fort | Déduit (calcul exact, à valider dans l'éditeur) |
| Soleil de midi au nord presque toute l'année : façades nord éclairées | Fort | Déduit (calcul) |
| Ombres très courtes à midi de novembre à janvier | Fort | Déduit (calcul) |
| Cumulus d'alizé accrochés aux crêtes, base sous les sommets | Fort | Déduit ; accrochage décrit par Météo-France, altitudes non mesurées |
| Différence de ciel entre saison fraîche et saison chaude | Fort | Déduit (description Météo-France, extrait) |
| Exposition et contraste ombre/soleil calés sur 111 klx | Fort | Déduit (modèle) |
| Air limpide : Moorea nette, à peine bleutée | Fort | Mesuré ailleurs (AOD publiée), portée visuelle déduite |
| Parc de lampes mixte, LED à Taunoa et au centre | Fort la nuit | Déduit (travaux annoncés, réalisation non confirmée) |
| Coucher de soleil derrière Moorea en intersaison | Moyen | Déduit (emprise de Moorea approchée) |
| Crépuscule court (22 à 24 min) | Moyen | Déduit (calcul) |
| Averses localisées, rideaux de pluie sur le relief à l'est | Moyen | Générique ; contraste est-ouest de la pluie vu en extrait |
| Mara'amu : nuages bas au sud et à l'est, éclaircies sur Papeete | Moyen | Déduit (bulletin) |
| Ombres de nuages sur le lagon et les pentes | Moyen, coûteux (2 à 3 ms) | Générique |
| Renforcement des nuages l'après-midi | Moyen | **Générique : non démontré** |
| Intensité lumineuse relative des quartiers | Moyen | Mesurable (Black Marble), non téléchargé |
| Voie lactée et étoiles du ciel austral | Moyen hors ville, faible en ville | Mesuré (catalogues) |
| Orientation et phase de la Lune | Faible | Déduit |
| Position et teinte de chaque lampadaire | Fort au niveau de la rue, la nuit | **Donnée manquante** |
| Ozone | Faible | Générique |

Aucun détail n'est classé « observé sur photo » : je n'ai examiné aucune photo.

---

## (c) Données manquantes et à qui écrire

| Donnée manquante | Pourquoi elle compte | À qui écrire ou où chercher |
|---|---|---|
| Lampadaires : position, hauteur, lampe, température de couleur, horaires d'extinction | Décide de tout le rendu de nuit | **Ville de Papeete**, services techniques, pour les rues communales |
| Même chose pour le front de mer, la RDO, le bd Pomare | Autre gestionnaire | **Ministère / Direction de l'Équipement de la Polynésie française** ; demander le dossier 75-17 MET |
| Base des nuages, nébulosité, visibilité, humidité par heure et par mois | Règle la couche de nuages | **Météo-France Polynésie** ; en parallèle, archives METAR NTAA |
| Hauteur de l'inversion | Plafond des cumulus | **Météo-France Polynésie** : demander si des radiosondages existent à Faa'a et leurs conditions ; sinon sondages SHADOZ 1998-1999 |
| Licence des données de base et fichier 987 | Conditionne l'usage | Fiche data.gouv.fr, à ouvrir depuis ton navigateur |
| Atlas climatologique 2020 | Vent, insolation, pluie | **Météo-France Polynésie** |
| AOD et α mensuels à Tahiti | Saisonnalité de la brume | **Responsable du site AERONET de Tahiti** (nom non trouvé, affiché sur la page du site) |
| Photos de nuit récentes et photos RAW avec charte de couleurs | Seul moyen de valider teinte et exposition | Une personne sur place : 6 à 10 vues de nuit (front de mer, centre, Taunoa, hauteurs), exposition notée ; de jour, une charte grise ou couleur au soleil et à l'ombre |
| Vues datées des sommets, matin et après-midi | Trancher la question du cycle journalier | Série d'une journée depuis un point fixe du front de mer ; images satellite géostationnaires à étudier (non recherché) |
| Coût réel des nuages sur RTX 4080 Super | Budget de 60 ips | Mesure sur ta machine, `stat gpu`, nuages activés puis coupés |

**Pages à ouvrir en premier dans un navigateur** (bloquées ou non lues ici) : conditions NREL SPA, page Celestial Vault (Lune, Voie lactée), consignes AERONET, fiche horaire Météo-France, conditions d'usage de NASA SVS.
