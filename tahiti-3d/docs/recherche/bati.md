# Bâti courant : recherche documentaire (phase 0)

Recherche du 22/12/2026. Bâtiments repères exclus (autre agent).

## Limites de cette recherche, à lire avant le reste

- **Le réseau de la session bloque presque tous les sites utiles.** Échecs constatés : `diffusion.shom.fr` et `www.service-public.pf`. J'ai alors cessé d'essayer d'autres sites, sauf GitHub, qui répond. Aucun PDF de l'administration, de l'ISPF, de l'INED ou de l'IRD n'a donc été ouvert.
- Deux niveaux de vérification :
  - **LU** : page ouverte par l'outil de lecture (GitHub uniquement). L'outil restitue la page à travers un petit modèle.
  - **EXTRAIT** : vu seulement dans un extrait ou un résumé de moteur de recherche. À relire à la source avant toute décision.
- **Je n'ai regardé aucune photo.** Aucun détail ne porte donc le niveau « observé sur photo ».
- 37 recherches et lectures, dont 2 en échec : un peu plus que la trentaine demandée.
- Les passages marqués « Analyse » sont mes déductions, pas des faits sourcés.

---

## (a) Sources

### A1. Données de bâtiments

| Source | URL | Date | Couverture | Précision / résolution | Licence | Apport | Décision | Vérif. |
|---|---|---|---|---|---|---|---|---|
| **BD carto, thème EDI** (EDI Bâti, EDI Construction linéaire, EDI Construction surfacique) | https://www.data.gouv.fr/datasets/base-de-donnees-cartographique-vectorielle | Mise à jour 03/10/2020 | Polynésie ; près de 130 000 bâtiments selon la brochure 2019 | Bâtiments « 2.5D » issus de « stereopreparation » selon le wiki OSM (sans doute une stéréorestitution) ; précision chiffrée non trouvée | data.gouv : « Creative Commons Attribution » ; brochure : « Creative Commons Attribution 4.0 International » ; portails DAF et Te Fenua : Licence Ouverte 2.0. **Mention à trancher** | Contours et Z. Voir A1 bis pour les limites de toit | **Retenue**, base du projet | EXTRAIT |
| **OpenStreetMap** | https://wiki.openstreetmap.org/wiki/SAU_data_to_OSM et https://wiki.openstreetmap.org/wiki/SAU_data_to_OSM/Data_transformation_and_follow_up | Import pilote 2019 (Arue), statut « Planned » au catalogue des imports | Le wiki signale « a big lack of buildings » en Polynésie, surtout à Tahiti (vers 2019). **Complétude actuelle à Papeete non établie** | Taux de `height`, `building:levels`, `roof:*` **non établi** | ODbL (connaissance générale ; page de licence non relue) | Usages, noms, éventuels étages. Pas une source indépendante là où l'import vient de la même couche EDI | **Retenue en appoint**, dans une couche séparée, après comptage | EXTRAIT |
| **Microsoft GlobalMLBuildingFootprints** | https://github.com/microsoft/GlobalMLBuildingFootprints | Dernière mise à jour citée : 12/11/2026 ; imagerie depuis 2014 | « 225 regions » ; **présence de la Polynésie non confirmée** | Aucune métrique pour l'Océanie ; hauteurs estimées par réseau de neurones, `null` si non mesurées | « This data is licensed by Microsoft under the CDLA Permissive 2.0 » | Bâtiments construits après la BD carto, s'il y en a | **En réserve** : contrôle des manques seulement, jamais pour les hauteurs | LU |
| **Google Open Buildings v3** | https://sites.research.google/open-buildings/ | v3 | Afrique, Asie du Sud et du Sud-Est, Amérique latine, Caraïbes. **Océanie non citée** ; liste des pays non vue | Non étudiée | Au choix : « Creative Commons Attribution (CC BY-4.0) » ou « Open Data Commons Open Database License (ODbL) v1.0 » | Probablement aucun à Tahiti | **À trancher par l'utilisateur**, voir encadré | EXTRAIT |
| **Overture Maps, bâtiments** | https://docs.overturemaps.org/guides/buildings et https://docs.overturemaps.org/attribution | Versions régulières | Mondiale ; contenu à Papeete non vérifié | Agrège OSM, Esri, Google et Microsoft ; la documentation signale une précision moindre des contours issus d'IA | « the buildings theme is published under the ODbL license » | Aucun par rapport à EDI + OSM + Microsoft pris séparément | **Écartée** : redondante, et contient des données Google Open Buildings | EXTRAIT |
| **GlobalBuildingAtlas, LoD1 et hauteurs** | https://github.com/zhu-xlab/GlobalBuildingAtlas ; article : https://essd.copernicus.org/articles/17/6647/2025/ | 2025 | Mondiale ; Polynésie non vérifiée | Hauteurs à 3 m, prédites depuis PlanetScope ; RMSE 1,5 m en « Océanie », agrégat continental non transposable à Tahiti | « CC BY-NC 4.0 polygons and LoD1 building models (GBA.Polygon and GBA.LoD1), and CC BY-NC 4.0 height maps (GBA.Height) » ; code « MIT with Commons Clause » | Hauteurs prédites, moins fiables que Z + LiDAR | **Écartée** : clause non commerciale, et hauteurs estimées | LU (licence), EXTRAIT (précision) |
| **GlobalBuildingAtlas, GBA.ODbLPolygon** | même dépôt | 2025 | Mondiale | Polygones OSM et Microsoft, sans hauteur | « ODbL-licensed polygons » | Aucun par rapport aux sources d'origine | **Écartée** : redondante | LU |

**A1 bis. Piste à vérifier en premier : des limites de toit dans la BD carto.** Le wiki de l'import OSM décrit l'étape « Cut building with the limit roof from linear limits layer » (EXTRAIT). Cela suggère qu'une couche linéaire, peut-être « EDI Construction linéaire », contient des limites de toit issues du même levé. Si elles portent un Z, elles expliqueraient les écarts de Z dans un même contour (Centre Vaima) et permettraient de découper les bâtiments à plusieurs niveaux sans LiDAR. **Ce n'est qu'une hypothèse** : je n'ai vu ni la couche ni son dictionnaire. Contrôle : lister les valeurs distinctes de `categorie` / `sous_categorie` des couches linéaires du FeatureServer sur l'emprise pilote.

**Encadré : Google Open Buildings et la règle « rien depuis Google Earth/Maps ».** La règle vise l'extraction depuis Earth, Maps et Street View. Open Buildings est un jeu distinct, publié par Google Research sous licence libre au choix (CC BY 4.0 ou ODbL), mais dérivé d'imagerie satellite par Google. L'utilisateur doit dire si la règle s'y étend. La question est sans doute théorique, puisque l'Océanie n'est pas citée dans la couverture. Elle se pose aussi indirectement : Overture intègre ces données.

**Compatibilité ODbL (Analyse, pas un avis juridique ; texte de l'ODbL non relu).**
- L'ODbL impose l'attribution et le partage à l'identique des *bases dérivées* rendues publiques.
- Fusionner OSM et EDI dans un même GeoPackage distribué risque de placer l'ensemble sous ODbL.
- Précaution : garder OSM dans une couche séparée, avec `source` et l'identifiant OSM, sans recopier ses attributs dans la table EDI. Créditer « © OpenStreetMap contributors ».
- Dans l'autre sens, le wiki OSM fait état d'un accord permettant de verser les données SAU (CC BY 4.0) dans OSM (EXTRAIT).
- Contradiction relevée : le README de GlobalBuildingAtlas range Microsoft parmi les sources ODbL, alors que le README actuel de Microsoft annonce CDLA Permissive 2.0. Noter la licence de la version réellement téléchargée.

**Comptage OSM à lancer depuis le PC (non exécuté ici)**, dans Overpass Turbo, pour chaque clé `height`, `building:levels`, `roof:shape`, `roof:material`, `roof:colour`, puis sans filtre de clé :

```
[out:json][timeout:60];
(way["building"]["building:levels"](-17.555,-149.585,-17.525,-149.550);
 relation["building"]["building:levels"](-17.555,-149.585,-17.525,-149.550););
out count;
```

Comparer le total au nombre de polygones EDI sur la même emprise.

### A2. LiDAR et reconstruction des toits

| Source | URL | Date | Couverture | Précision / densité | Licence | Apport | Décision | Vérif. |
|---|---|---|---|---|---|---|---|---|
| **README Shom « Tahiti SAU 2015 »** | https://services.data.shom.fr/static/specifications/Readme-Produit-LPF-Maritime-SAU-TAHITI2015_V20160630.pdf | Levé du 10 au 26/06/2015 ; version 20160630 | Papenoo à Maraa ; 190 dalles sol, **126 dalles sursol** | RIEGL VQ-820-G : **3 à 4 points/m²**, précision verticale à 95 % meilleure que 40 cm. LADS mk3 (fonds importants) : 0,04 point/m², 50 cm | Fiche Moorea du même programme : licence Etalab « version 2.0, April 2017 ». Fiche Tahiti : licence ouverte selon le brief, **non relue** | Nuage sol et sursol, classe et intensité par point. DOI : 10.17183/LIDAR_POLYNESIE_TAHITI_V20160630 | **Retenue** | EXTRAIT |
| **Présentation Fugro/Shom, FIG 2016** | https://www.fig.net/resources/proceedings/fig_proceedings/fig2016/ppt/ts05e/TS05E_pastol_chamberlain_et_al_8170_ppt.pdf | 2016 | Programme polynésien | « Sounding density: 4 points per sq m (on land & shallow water) » (spécification, pas une mesure) | Licence non établie | Recoupe la densité du README | Référence | EXTRAIT |
| **roofer** (3DBAG / 3DGI) | https://github.com/3DBAG/roofer | Actif ; issu de Geoflow en 2024 | s.o. | Aucune densité minimale indiquée | « Roofer is licensed under the GPLv3 license. » | Nuage + contour de toit donnent LoD1.2, LoD1.3, LoD2.2 en CityJSONSequence | **Retenu pour un essai** | LU |
| **geoflow-bundle** | https://github.com/geoflow3d/geoflow-bundle | Antérieur à roofer | s.o. | Bons résultats annoncés à **8-10 points/m²** (3D BAG) ; nuage « Classified, with at least ground and building classes » | **Licence non établie** (fichier LICENSE présent, non lu) | Donne le repère de densité et les prérequis | **Écarté comme outil** au profit de roofer | LU |
| **City3D** | https://github.com/tudelft3d/City3D | Prototype de recherche | s.o. | Aucune densité indiquée ; contours optionnels, supposés être des polygones simples | GPL-3.0, « either version 3 of the License or (at your option) any later version » ; solveur SCIP inclus, Gurobi optionnel | Solution de repli si roofer échoue | **En réserve** | LU |
| **PolyFit** | https://github.com/LiangliangNan/PolyFit | s.o. | s.o. | « PolyFit assumes that the model is closed and all necessary planes are provided » | GPL-3.0 | Objets fermés dont tous les plans sont fournis | **Écarté** : un LiDAR aérien voit peu les murs (Analyse), et les plans ne sont pas extraits | LU |

**La densité du LiDAR 2015 suffit-elle ? (Analyse, à tester)**

- 3 à 4 points/m², soit un point tous les 50 à 58 cm. C'est **2 à 3 fois moins** que les 8-10 points/m² du repère 3D BAG. Aucune source trouvée ne valide ces outils à cette densité. Des articles ISPRS de 2026 notent que les méthodes par optimisation supportent mal les données clairsemées (EXTRAIT, https://isprs-annals.copernicus.org/articles/XI-2-2026/331/2026/ et volumes voisins).
- Ordre de grandeur, si la densité nominale vaut aussi pour les toits :

| Objet | Points attendus | Attente raisonnable |
|---|---|---|
| Pan de 25 m² (maison à quatre pans) | 75 à 100 | Plan ajustable |
| Petit appentis de 10 m² | 30 à 40 | Incertain |
| Débords, noues, lucarnes, équipements | Quelques points | Non reconstructibles |

- Pronostic : faîtages et pentes principales sans doute lisibles sur les maisons moyennes et les grands bâtiments ; LoD1.3 (niveaux distincts) plus sûr que LoD2.2 pour le centre-ville.
- Trois obstacles à lever, sans doute plus gênants que la densité :
  1. **Pas de classe « bâtiment » confirmée.** La classe dépend du capteur, et le sursol mélange a priori toits et arbres. Geoflow demande les classes sol et bâtiment. Il faudrait découper par contour puis filtrer la végétation (planéité, intensité).
  2. **Contrôle fin du sursol limité** aux plages et à quelques centaines de mètres du trait de côte. Les quartiers intérieurs sont moins sûrs.
  3. **Moins de dalles sursol (126) que de dalles sol (190).** Vérifier que toutes les dalles de Papeete existent en sursol.
- Le README parle de « MNS » pour les grilles à 1 m et 5 m, livrées comme « MNT » (EXTRAIT) : partir des semis de points, pas des grilles.
- Les données datent de juin 2015 : un bâtiment construit ou refait depuis aura un toit faux. Champ conseillé : `toit_source` = `lidar2015`, `edi_z` ou `deduit`.
- Essai conseillé, sur les 100 bâtiments déjà prévus à l'audit : roofer en LoD1.3 et LoD2.2, mesure de l'écart nuage-modèle, seuil d'acceptation fixé avant de regarder les résultats. En cas d'échec, toit plat ou forme déduite, marqués comme tels.
- GPLv3 (Analyse) : s'en servir hors ligne pour produire des maillages. Ne pas lier ces bibliothèques dans l'application Unreal sans vérifier la compatibilité avec le contrat d'Epic.

### A3. Statistiques de logement

| Source | URL | Date | Couverture | Résolution | Licence | Apport | Décision | Vérif. |
|---|---|---|---|---|---|---|---|---|
| **ISPF, recensement 2017, page « Logements »** | https://www.ispf.pf/recensements/2017 et https://www.ispf.pf/publication/les-logements-en-polynesie-francaise-en-2017 | 2017 | Polynésie | Niveau commune ou quartier **non vérifié** | Licence non établie | Lieu le plus probable des tableaux de matériaux | **À ouvrir en priorité** | EXTRAIT (page repérée, contenu non lu) |
| **ISPF, Points Référence 1396 (RP 2022)** | https://www.ispf.pf/content/uploads/1396_Resultats_RP_2022_1afc1b4321.pdf | 2022 | Polynésie entière | Territoire | Licence non établie | 101 900 logements | Retenue comme contexte | EXTRAIT |
| **ISPF, table des types de logement 2022** | document exact non identifié ; table « LOG.T2 » dans https://www.ispf.pf/fiches-geo/2024/pdf/Fiche%20g%C3%A9ographique%20-%20Polyn%C3%A9sie%20fran%C3%A7aise.pdf (N° 1414) | 2022 | Polynésie entière | Territoire | Licence non établie | 86 625 maisons individuelles (85,4 %), 12 362 logements en collectif (12,2 %). **Ne vaut pas pour Papeete**, plus dense | Contexte seulement | EXTRAIT |
| **ISPF, cartes par commune** | https://www.ispf.pf/cartes | 2007 à 2022 | Polynésie | Commune | Licence non établie | Logements individuels, collectifs, construits avant 1997 (2017) | **Retenue** pour la part individuel/collectif, à relever | EXTRAIT |
| **ISPF, feuille de logement 2012** | https://data.ispf.pf/docs/default-source/rp2012/FL_n_1_Loge_P1355C_661C_31ST_specR.pdf?sfvrsn=0 | 2012 | s.o. (questionnaire) | s.o. | Licence non établie | Prouve que l'ISPF **collecte** le toit (tôle ; tuile ou bardeaux ; béton ; pandanus et végétaux ; synthétique imitant le végétal ; autre) et les murs (dur ; bois ou fibro ; bardeaux ou bambou) | **Retenue** comme nomenclature d'habillage | EXTRAIT |
| **Recensement sur data.gouv.fr** | https://www.data.gouv.fr/datasets/recensement-general-de-la-population-en-polynesie-francaise | Non relevée | Polynésie | Non vérifiée | Licence non établie (à lire sur la fiche) | Peut-être la version réutilisable | À ouvrir | EXTRAIT |
| **INED, « Typologie des quartiers de Tahiti et de Moorea »** (A. Escouflaire) | https://ined.fr/fichier/rte/184/Typologie-des-quartiers-de-Tahiti-et-de-Moorea.pdf | Non relevée | 79 quartiers (72 à Tahiti, 7 à Moorea), zonage ISPF « Quartiers 2000 » | **Quartier** | Licence non établie | Classe les quartiers selon plusieurs thèmes du recensement ; un groupe est lié à un habitat vieillissant et à des matériaux peu durables | **Retenue** : meilleure base pour faire varier l'habillage par quartier | EXTRAIT |

**Non trouvé :** répartition des matériaux des murs et des toits, et nombre d'étages, à Papeete ou par quartier, en 2017 comme en 2022. La question sur les étages n'est attestée dans aucun document vu.

### A4. Règles d'urbanisme

| Source | URL | Date | Commune | Contenu vu | Licence | Décision | Vérif. |
|---|---|---|---|---|---|---|---|
| **Page des PGA (DCA)** | https://www.service-public.pf/dca/pga/ et https://www.service-public.pf/dca/pga-de-papeete/ | En ligne | Toutes | PGA de Papeete **en révision** (arrêté n° 135 CM du 01/02/2018) ; rectifications de 2011 à 2013 ; papier et PDF à la DCA et en mairie | Licence non établie | **Point d'entrée** | EXTRAIT |
| **JOPF 2003-10 NS** | https://www.service-public.pf/sau/wp-content/uploads/sites/26/2021/03/JOPF-2003-10-NS-219-268.pdf | 24/11/2003 | **Papeete probable, non confirmé** : les extraits ne nomment pas la commune | Façades : 10 m max. en UCa ; 16,50 m en UA, UBb, UCb, UCc ; 22,70 m en UBa. Toitures sous des plans à 45°. UA.11 : galerie couverte au sol, façades continues à l'alignement, volume de toiture à 45° | Licence non établie | **Retenue sous réserve** | EXTRAIT |
| **Arrêté n° 1392 CM du 15/09/2011, rectificatif** | https://www.service-public.pf/sau/wp-content/uploads/sites/26/2021/03/1e-rectif-Arrete-n%C2%B0-1392-CM-du-15_09_2011-2798-2847.pdf | JOPF du 18/11/2011 | Même réserve | Confirme 16,50 m et 22,70 m ; dépassement possible en UB-a après avis de la commission des sites ; combles habitables si façade de plus de 8 m | Licence non établie | **Retenue sous réserve** | EXTRAIT |
| **Code de l'aménagement (CAPF), version consolidée** | https://www.service-public.pf/dca/wp-content/uploads/sites/26/2023/02/CAPF-consolide.v.26.01.23.pdf | 26/01/2023 | Toute la Polynésie | Pente minimale **25 cm/m pour la tôle** (14°), 100 cm/m pour le végétal (45°). « Les tôles à usage de toiture doivent être peintes et maintenues en cet état. » | Licence non établie | **Retenue** : meilleure règle pour l'habillage déduit | EXTRAIT |
| **PGA de Pirae révisé, règlement** | https://www.service-public.pf/dca/wp-content/uploads/sites/26/2025/12/2-Piece-n%C2%B02_PGA-PIRAE-Reglement.pdf | Arrêté n° 2475 CM du 08/12/2025 | Pirae | Document repéré, **articles 10 et 11 non lus** | Licence non établie | À lire | EXTRAIT |
| **PGA de Mahina, règlement** | https://www.service-public.pf/dca/wp-content/uploads/sites/26/2022/09/PIECE_2_Reglement_aout_2021.pdf | Août 2021 | Mahina | UB : 13 m max., 3 niveaux dont le dernier en retrait ; pente max. 45° sauf végétal ; toit plat admis (moins de 5 %) | Licence non établie | Pour la phase 3 | EXTRAIT |
| **JOPF 2019-32 NS** | https://www.service-public.pf/sau/wp-content/uploads/sites/26/2021/03/JOPF-2019-32-NS-du-17-juin-2019.pdf | 17/06/2019 | **Commune non identifiée** | « Style tropical » : tôle ondulée obligatoire, pente minimale 25 % ; « style polynésien » : 100 % | Licence non établie | À identifier | EXTRAIT |

- **Faa'a et Arue : aucun règlement identifié.** Passer par la page des PGA de la DCA.
- **Couleurs de toit : aucune règle trouvée** pour Papeete, Pirae, Faa'a ou Arue.
- **Usage (Analyse) :** une hauteur maximale réglementaire ne donne jamais la hauteur d'un bâtiment. Elle sert de test d'alerte : une hauteur calculée au-dessus de 22,70 m mérite un contrôle, sans être fausse pour autant (dérogations, bâtiments antérieurs).

### A5. Typologie et patrimoine

| Source | URL | Date | Contenu vu | Licence | Décision | Vérif. |
|---|---|---|---|---|---|---|
| **IRD/ORSTOM, étude sur Papeete** (réf. 36132) | https://horizon.documentation.ird.fr/exl-doc/pleins_textes/pleins_textes_2/etudes_theses/36132.pdf | Non relevée | Trame de rues tracée à partir de 1843 ; constructions des années 1930-1940 caractérisées par un toit à quatre pans, en recul ; toits végétaux devenus rares | Licence non établie | **Retenue** ; relever la date, l'état décrit peut être ancien | EXTRAIT |
| **IRD, autres volumes** (36131, 36134, 36140, 38919) | même site | Non relevées | Remontés dans les recherches, non lus | Licence non établie | À parcourir | EXTRAIT |
| **Guides thermiques REBPf et FARECO (SDE)** | https://www.service-public.pf/sde/wp-content/uploads/sites/15/2023/09/Fiche-02-Protection-solaire-des-parois-opaques-horizontales-Toitures.pdf et https://www.service-public.pf/sde/wp-content/uploads/sites/15/2023/06/REBPf-Guide-logement-individuel-version-detaillee.pdf | 2020-2023 | Teintes de tôle claire, moyenne, sombre, noire (absorption 0,4 pour la claire) ; débord d'au moins 0,5 m cité pour un mur béton au nord (secteur hôtelier) | Licence non établie | **Retenue** pour les bâtiments récents | EXTRAIT |
| **JOPF 2017-25 NS** | https://www.service-public.pf/sau/wp-content/uploads/sites/26/2021/03/JOPF-2017-25-NS-1471-1520.pdf | 20/04/2017 | Au-delà de 1,30 m, un débord compte en surface construite. Commune non identifiée | Licence non établie | Indice sur la taille des débords | EXTRAIT |
| **DHV, guide « Qualité de l'habitat polynésien »** | https://www.service-public.pf/dhv/wp-content/uploads/sites/56/2026/09/CompresseDHV_GUIDE-QUALITE-DE-LHABITAT-POLYNESIEN_A4.pdf | 2026 | Repéré, non lu | Licence non établie | **À lire** | EXTRAIT |
| **DHV, page « Les Fare OPH »** | https://www.service-public.pf/dhv/guides-des-aides-au-logement/menages/les-aides-de-loph/les-fare-oph/ | En ligne | Repérée, non lue | Licence non établie | **À lire** : modèles types | EXTRAIT |
| **Rapport OPF, Berkeley** | https://rael.berkeley.edu/wp-content/uploads/2016/03/OPF-Final-Report-19.6.2013.pdf | 19/06/2013 | « 8000 fares ATR et fares OPH » construits en Polynésie | Licence non établie | **Retenue** : justifie quelques modèles répétés de maisons types | EXTRAIT |
| **Hiro'a n° 218, maison « La Saintonge »** | https://www.service-public.pf/dcp/?p=11122 | Février 2026 | Demeure coloniale de 306 m² à Arue, réhabilitation décidée en août 2025 | Licence non établie | Référence, hors emprise pilote | EXTRAIT |
| **Photothèque du Pays, « habitations »** | https://www.service-public.pf/phototheque/category/thematiques/habitations/ | En ligne | Non vue | Licence non établie | **À clarifier** : forte valeur si réutilisable | EXTRAIT |
| **Blogs de voyage** (farandawayadventures.com, welcome-tahiti.com) | s.o. | s.o. | Maisons coloniales : tôle ondulée, volets, vérandas profondes | Licence non établie | **Écartés** comme preuve, seulement un indice | EXTRAIT |

---

## (b) Détails visuels à reproduire

Niveaux de preuve du brief : mesuré, observé sur photo, déduit, générique. « À mesurer » : la donnée existe, la mesure n'est pas faite.

| Détail | Impact | Preuve aujourd'hui | Fondement et paramètres |
|---|---|---|---|
| Contours et hauteurs des bâtiments | Fort | À mesurer | EDI (Z) moins sol, contrôlé au LiDAR sursol |
| Bâtiments à plusieurs niveaux | Fort | À mesurer | LiDAR en LoD1.3, ou limites de toit EDI si elles existent |
| Forme du toit (plat, deux pans, quatre pans) et sens du faîtage | Fort | À mesurer, sinon déduit | LiDAR LoD2.2 si l'essai réussit. À défaut : quatre pans pour les maisons anciennes (IRD) |
| **Couleur des toits** | **Fort** | **Aucune donnée** | Le CAPF impose une tôle peinte : ne pas mettre de tôle nue partout. Répartition des teintes **inconnue**, à relever sur photos sous licence libre ou sur une orthophoto autorisée |
| Tôle comme couverture dominante des maisons | Fort | Déduit | Catégorie du recensement et règles du CAPF. Pourcentage non trouvé |
| Pente des toits en tôle | Fort | Déduit | Au moins 25 % (14°) selon le CAPF. C'est un minimum, pas une moyenne |
| Toits plats en béton des immeubles | Fort | À mesurer, sinon générique | LiDAR pour la planéité ; matériau générique |
| Débords de toit | Moyen | Déduit, faible | 0,5 m cité pour le confort, 1,30 m comme seuil réglementaire. Si les contours EDI sont ceux des **toits**, reculer les murs plutôt qu'élargir le toit |
| Galeries couvertes au rez-de-chaussée du centre-ville | Fort au niveau de la rue | Déduit | Article UA.11, si le rattachement à Papeete est confirmé |
| Façades continues à l'alignement en centre-ville | Moyen | Mesurable dans EDI | Article UA.11, même réserve |
| Maisons coloniales : véranda, volets, bois | Moyen (fort par endroits) | Générique | Blogs seulement. Inventaire DCP nécessaire pour les placer |
| Fare OPH et ATR répétés à l'identique | Moyen | Déduit | 8 000 unités dans toute la Polynésie ; plans types à demander |
| Immeubles sociaux OPH | Moyen | Aucune donnée | Liste des résidences à demander ; volume issu d'EDI |
| Murs en dur, bois ou fibro selon le quartier | Moyen | Déduit | Typologie INED et tableaux ISPF à obtenir |
| Quartiers d'habitat précaire : tôle rapiécée, matériaux mêlés | Moyen | Déduit, faible | INED : groupe de quartiers à matériaux peu durables. **Rester sobre et ne désigner aucun quartier sans source** |
| Ondes de la tôle, bacs acier, rives, gouttières | Moyen de près | Générique | Matériau avec relief de surface, pas de géométrie |
| Rouille, décoloration, taches d'humidité | Moyen | Générique | Aucune source. À doser d'après photos |
| Couleur des murs | Moyen | Aucune donnée | Photos nécessaires |
| Climatiseurs, chauffe-eau solaires, antennes, citernes | Moyen vus du ciel | Générique | Aucune source trouvée. Répertorier comme générique |
| Toits végétaux (pandanus) | Faible | Déduit | Rares selon l'IRD. Pente de 100 % (45°) s'il y en a |

---

## (c) Données manquantes et destinataires

Aucune adresse électronique n'a été relevée : à prendre sur les sites officiels.

| Manque | Pourquoi c'est utile | À qui écrire | Demande précise |
|---|---|---|---|
| Matériaux des murs et du toit, type de logement, étages si collectés | Fixe les proportions de l'habillage | **ISPF** | Tableaux RP 2017 et 2022 par commune associée et par quartier (Papeete, Pirae, Faa'a, Arue), contour des quartiers en SIG, licence de réutilisation |
| Dictionnaire de la BD carto | Limites de toit, nature du contour (toit ou mur), sens du Z | **DAF, section Cadastre-Topographie** | Nomenclature des couches EDI, date de prise de vue par zone, précision, mention de licence exacte |
| Classes du nuage sursol | Conditionne toute la reconstruction des toits | **Shom** | Liste des codes de classe, existence d'une classe bâtiment, densité réelle à Papeete, dalles sursol manquantes |
| Règlement en vigueur du PGA de Papeete, Faa'a et Arue | Galeries, hauteurs, aspect extérieur | **DCA** et **service urbanisme de la mairie de Papeete** | Règlement et zonage en vigueur (PDF et SIG), état de la révision ouverte en 2018 |
| Modèles types et liste des résidences | Milliers de maisons semblables | **OPH** et **DHV** | Plans et façades des fare OPH et ATR, années, liste des résidences collectives de Papeete |
| Maisons coloniales et bâti ancien | Les placer sans rien inventer | **DCP** (culture et patrimoine) | Inventaire du bâti ancien de Papeete, photos réutilisables |
| Couleur des toits | Premier écart visible du ciel | **DAF** pour l'orthophoto ; **photothèque du Pays** | Droit d'en extraire une couleur moyenne par toit, sans republier l'image |
| Complétude d'OSM | Savoir si OSM apporte quelque chose | Communauté OSM de Polynésie | État de l'import SAU après le pilote d'Arue |

### Sites à autoriser pour lever les réserves « EXTRAIT »

`www.service-public.pf`, `services.data.shom.fr`, `diffusion.shom.fr`, `www.ispf.pf`, `data.ispf.pf`, `ined.fr`, `horizon.documentation.ird.fr`, `wiki.openstreetmap.org`, `www.data.gouv.fr`. Seuls `www.service-public.pf` et `diffusion.shom.fr` ont été essayés et sont bloqués. Les autres n'ont pas été testés.

### Ordre de vérification conseillé

1. Les couches linéaires EDI contiennent-elles des limites de toit avec un Z ?
2. Classes et dalles sursol à Papeete, puis essai de roofer sur 100 bâtiments.
3. Tableaux « Logements » de l'ISPF (2017, puis 2022).
4. Règlement du PGA de Papeete : commune confirmée, articles 10 et 11.
5. Relevé des couleurs de toit sur des images dont la licence le permet.
