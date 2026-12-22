# Domaine RUE : recherche documentaire (Papeete d'abord)

État au 22 décembre 2026.

## Limite majeure : aucune page n'a pu être ouverte

L'environnement cloud n'autorise que les registres de paquets et les serveurs MCP (vérifié dans ses réglages). Les deux lectures tentées, `www.data.gouv.fr` et `services.arcgis.com`, ont échoué ; je n'ai pas essayé d'autres hôtes. Tout vient de 30 recherches WebSearch, dont l'outil rend une liste de liens et un **résumé rédigé par le moteur**, pas la page.

Niveaux de vérification employés :

| Code | Sens |
|---|---|
| **L** | Lu sur la page. **Aucune ligne n'atteint ce niveau.** |
| **E** | Vu seulement dans un extrait ou résumé de recherche. |
| **T** | Seul le titre ou l'URL a été vu : le contenu est inconnu. |
| **G** | Connaissance générale, sans source trouvée ici. À vérifier. |

Conséquence : aucune licence ci-dessous n'est confirmée au sens du brief. À relire sur la page avant tout téléchargement.

---

## (a) Tableau des sources

### A1. Données géographiques

| Source | URL | Date | Couverture | Précision | Licence | Apport pour la rue | Décision | Vérif. |
|---|---|---|---|---|---|---|---|---|
| BD CARTO PF, thème « Réseau routier (VOI) » | https://www.data.gouv.fr/datasets/base-de-donnees-cartographique-vectorielle | Mise à jour du 3 octobre 2020 | Polynésie, dont Société / îles du Vent. SHP, DWG, DGN | 0,5 m estimé selon le guide OSM local, pour les données importées de la BD CARTO | « Creative Commons Attribution », version non vue (résumé de la page data.gouv.fr) | Voirie **axes et bords**, et **mobilier routier**. Largeur calculable entre les bords (déduit) | **Retenue, source principale** | E |
| Même base, service ArcGIS | URL du brief, `BD_carto_Polynésie_Française/FeatureServer` | non vue | idem | non vue | non établie pour le service | Liste réelle des couches et champs | **À interroger en premier**, inaccessible ici | non lue |
| Brochure 2019 de la section topographie | https://www.service-public.pf/daf/wp-content/uploads/sites/42/2021/03/SU-section-topo-brochure-2019-v.8-light-1.pdf | 2019 | Polynésie | - | Cite l'arrêté n° 501/CM du 29 mars 2018 : données vectorielles de la BD CARTO « disponibles en "open data" » | Catalogue, peut-être le contenu du thème VOI | Retenue comme documentation | E |
| OpenStreetMap, Papeete | https://wiki.openstreetmap.org/wiki/FR:French_Polynesia | continue | Papeete | Variable. Une partie vient de l'import SAU, en RGPF (EPSG:4687), le reste probablement en WGS84 | **Licence non établie ici.** ODbL selon mes connaissances (G) ; à lire sur openstreetmap.org/copyright | Sens uniques, voies, passages piétons, feux, parkings, noms. **Remplissage réel à Papeete inconnu** | Retenue en complément, après comptage | E |
| Conventions OSM locales | https://wiki.openstreetmap.org/FR:French_Polynesia/FR:French_Polynesia_tagging_guidelines | non vue | Polynésie | - | non établie | Règles de saisie des routes | À lire | T |
| Autorisation SAU vers OSM | https://wiki.osm.org/w/images/archive/b/bd/20190726202837%21Autorisation_ccby_odbl_sau.pdf | juillet 2019 (nom du fichier) | Données SAU | - | Le nom indique un accord CC BY / ODbL. Un résumé donne « Creative Commons Attribution 4.0 International » pour les données du SAU, sans dire où | Preuve de compatibilité BD CARTO / OSM | À lire | T |
| GTFS TAHITI | https://www.data.gouv.fr/datasets/gtfs-tahiti | 23 juillet 2025 | Lignes régulières de Tahiti | non vue | « Licence Ouverte / Open Licence version 2.0 » (résumé de la page data.gouv.fr) | Itinéraires, fréquences. Position des arrêts attendue, car le format GTFS la prévoit (déduit) | **Retenue** | E |
| Portail Te Fenua open data | https://www.tefenua.data.gov.pf/ | - | Polynésie | - | non établie, à lire jeu par jeu | Peut contenir voirie, adresses, réseaux | À explorer | T |
| Direction de l'équipement, commune, EDT, OPT/Onati | - | - | - | - | - | **Aucun jeu ouvert trouvé** (absence de résultat, pas preuve d'absence) | Demande écrite | - |

### A2. Règles et réseaux

| Source | URL | Date | Ce qu'on en tire | Licence | Décision | Vérif. |
|---|---|---|---|---|---|---|
| Code de la route de Polynésie, délibération n° 85-1050 AT du 24 juin 1985 | http://lexpol.cloud.pf/LexpolAfficheTexte.php?texte=179609 | Modifiée plusieurs fois | Le territoire a **son propre code**. Aucun extrait ne dit quels modèles de panneaux et de marques s'appliquent | non établie | À lire | E |
| Même code, partie 1, édition DTT | https://service-public.pf/dtt/wp-content/uploads/sites/47/2025/01/T1_CRPF_20250130.pdf | 30 janvier 2025 (nom du fichier) | Probablement les articles sur la signalisation | non établie | **À lire en priorité** | T |
| Instruction interministérielle française (IISR), partie 7 | https://www.msr25.doubs.developpement-durable.gouv.fr/IMG/pdf/iisr_7eme_partie_marques_sur_chaussee.pdf | - | Marques sur chaussée de métropole. **Application en Polynésie non prouvée** | non établie | Modèle provisoire, étiqueté « générique » | E |
| Wiki OSM, `zone:traffic` | https://wiki.openstreetmap.org/wiki/Key:zone:traffic | - | En agglomération : habituellement 60 km/h (`PF:urban`) | non établie | Indice pour les panneaux | E |
| TEP, lignes électriques | http://www.tep.pf/p/les-lignes-electriques et https://www.tep.pf/fr/les-lignes-electriques | - | Distribution en **14 400 V au nord, 20 000 V au sud**. Réseau de **transport** enterré à 89 % ; lignes aériennes à conducteurs aluminium sur poteaux bois, béton ou aluminium | non établie | Retenue. Ne décrit pas les rues de Papeete | E |
| EDT, rapport Tahiti Nord 2024 | https://www.service-public.pf/sde/wp-content/uploads/sites/15/2025/09/Rapport-delegataire-TAHITI-NORD-2024.pdf | 2025 | Environ 7,5 km de câble HTA **souterrain** à renouveler ; incidents dus à la végétation sur le réseau **aérien** : les deux coexistent | non établie | Retenue | E |
| EDT, rapport Tahiti Nord 2025 | https://www.service-public.pf/sde/wp-content/uploads/sites/15/2026/09/EDT_Rapport-delegataire-2025_Tahiti-Nord.pdf | septembre 2026 (URL) | Part aérienne/souterraine attendue : le rapport de Bora Bora la donne | non établie | **À lire** | T |
| TNTV, fibre | https://www.tntvnews.pf/polynesie/societe/internet-pourquoi-le-deploiement-de-la-fibre-en-polynesie-prend-du-temps/ | non vue | Onati a des centaines de km de fourreaux souterrains et des poteaux, dont une partie **louée à EDT** : supports partagés | non établie | Retenue | E |
| Guide de la défense incendie (DECI) | https://www.service-public.pf/sau/wp-content/uploads/sites/26/2022/02/Guide-des-bonnes-pratiques-de-la-Defense-Exterieure-Contre-lIncendie-DECI-Janvier-2022.pdf | janvier 2022 | Bouches d'incendie : stationnement interdit (art. R.317.09). Type et couleur non vus | non établie | À lire | E |

Non établi : tension basse (220 V / 60 Hz), largeur des voies, bornes PK, panneaux bilingues, apparence des plaques de rue. Les recherches ciblées n'ont rien donné.

### A3. Projets qui ont changé la rue

| Lieu | État connu | Source | Décision | Vérif. |
|---|---|---|---|---|
| **Carrefour de la Présidence**, avenue Pouvanaa a Oopa | Chantier lancé le 25 mars 2026, fin prévue en septembre 2026. **Giratoire supprimé et remplacé par des feux**, en exploitation provisoire dès la nuit du 12 juin 2026. Rue du Bataillon du Pacifique : sens unique, deux voies vers le centre. Avenue : une voie vers le front de mer, deux vers la rue Dumont d'Urville. **Fin du chantier non confirmée** | https://www.presidence.pf/mise-en-place-du-carrefour-a-feux-a-papeete-face-a-la-presidence/ et https://www.presidence.pf/lancement-des-travaux-de-reamenagement-du-carrefour-de-la-presidence-a-papeete/ | À modéliser à la main | E |
| Carrefour Pouvanaa a Oopa / de Gaulle / Destremau | Autre carrefour, à feux. Travaux liés au bâtiment administratif A3 en 2026 | https://www.presidence.pf/modifications-apportees-au-carrefour-des-avenues-du-general-de-gaulle-et-pouvanaaa-a-oopa/ et https://www.tntvnews.pf/infospratiques/papeete-circulation-modifiee-ce-samedi/ | À vérifier sur photo | E |
| **Place Vaiete** | Études lancées en mai 2026, travaux en 2027, livraison en 2028. Kiosque démonté mais conservé, trois îlots de roulottes fixes sous ombrières, surface doublée | https://www.presidence.pf/lancement-des-etudes-pour-le-reamenagement-de-la-place-vaiete-vers-un-espace-plus-vert-et-plus-attractif/ et https://www.radio1.pf/la-place-vaiete-doit-devenir-une-oasis-urbaine-dici-debut-2028/ | **Modéliser l'état actuel**, le photographier avant 2027 | E |
| **Gare routière de l'Hôtel de Ville** | Travaux prévus du 15 septembre au 23 décembre 2025 : anciens abribus démolis, carrelage des bancs remplacé, ombrières métalliques. Une autre source situe la fin au 1er semestre 2026. Livraison non confirmée | https://www.tahiti-infos.com/La-renovation-de-la-gare-routiere-de-l-Hotel-de-Ville-de-Papeete-debute_a232839.html | Modéliser l'état rénové, après photo | E |
| Abribus de Tahiti | 20 nouveaux abris en service (article du 15 juillet 2026), une vingtaine d'autres d'ici 2027, quais rehaussés. Modèle et matériaux inconnus | https://www.tntvnews.pf/polynesie/societe/tahiti-se-dote-de-20-nouveaux-abris-de-bus-une-vingtaine-dautres-prevus-dici-2027/ | Deux générations probables (déduit) | E |
| Voies de bus du centre | 2,6 km **annoncés** pour mi-2026 ; prolongement vers Arue en 2028 au plus tôt. **Mise en service non confirmée** | https://www.outremers360.com/bassin-pacifique-appli/transports-en-polynesie-le-gouvernement-travaille-sur-des-voies-reservees-aux-bus-dans-la-zone-urbaine-de-papeete et https://www.radio1.pf/bientot-des-voies-reservees-aux-bus-entre-tipaerui-et-erima/ | Ne pas modéliser sans preuve | E |
| Pistes cyclables | Front de mer - camp d'Arue, environ 3,7 km, annoncé pour le 2e semestre 2025 ; ailleurs, 15 km Papeete-Pirae à partir du 2e semestre 2026. **Réalisation non confirmée** | https://www.radio1.pf/papeete-arue-premiere-piste-cyclable-du-futur-reseau-de-transport-alternatif-a-la-voiture/ et https://www.tntvnews.pf/polynesie/societe/circulation-et-mobilite-a-papeete-en-route-pour-5-ans-de-grands-travaux/ | Ne pas modéliser sans preuve | E |
| Tipaerui | Passerelle sur la rivière annoncée pour le 1er semestre 2025. Réalisation non confirmée | même article TNTV | À vérifier | E |
| Trois giratoires de Pirae (Gadiot, Taaone, Aorai) | Suppression voulue par le Pays, date inconnue | https://www.radio1.pf/gadiot-taaone-aorai-le-pays-veut-supprimer-trois-ronds-points-a-pirae/ | Phase 3 | E |
| Boulevard Pomare, jardins de Paofai, cours de l'Union sacrée | Aucun chantier de voirie 2025-2026 trouvé, seulement nettoyage et entretien. Concertation publique sur le front de mer signalée | https://la1ere.franceinfo.fr/polynesie/tahiti/polynesie-francaise/la-population-consultee-pour-le-reamenagement-du-front-de-mer-incluant-la-place-vaiete-1384974.html | État actuel, à documenter par photo | E |
| Tunnel, sortie ouest | **Rien trouvé** | - | Question ouverte | - |
| Éclairage public de Papeete | Environ 2019 : 142 têtes LED, 44 mâts remplacés. Autre opération : 106 luminaires rénovés et 13 nouveaux rues François-Cardella et du 22-Septembre-1914. 250 luminaires du centre **prévus** en 2021 | https://www.tntvnews.pf/polynesie/societe/renovation-de-leclairage-public-a-papeete/ et https://www.tahitinews.co/papeete-investit-425-millions-de-fcfp-pour-moderniser-son-eclairage-public/ | Retenue pour la nuit | E |

### A4. Références visuelles (liens seulement, rien n'a été téléchargé)

Les images n'ont pas été vues : seuls titre et métadonnées figuraient dans les extraits.

| Page | Auteur, date | Licence | Usage | Vérif. |
|---|---|---|---|---|
| https://commons.wikimedia.org/wiki/File:Boulevard_.Pomare.JPG | Auteur non vu, 2006, 1 600 × 1 200 | « Creative Commons Attribution-ShareAlike 3.0 Unported » | Référence. En texture, le partage à l'identique s'impose | E |
| https://commons.wikimedia.org/wiki/File:Getting_Busy_-_Saturday_Evening_amidst_the_Roulotte_-_panoramio.jpg | Peter Gill / UK, 11 mars 2007 | « Creative Commons Attribution 3.0 Unported » | Roulottes le soir ; lieu à confirmer | E |
| https://commons.wikimedia.org/wiki/File:Place_Jacques_Chirac_-_Papeete_-_panoramio.jpg | kajikawa, 5 janvier 2012 | CC BY 3.0 | Place, sol, mobilier | E |
| https://commons.wikimedia.org/wiki/File:Boulevard_Pomare_-_Papeete_-_panoramio.jpg, et les variantes (2), (4), (6) | Même auteur pour la série (nom non vu), janvier 2012 | CC BY 3.0 Unported vue pour **une** image, sans savoir laquelle | Chaussée, trottoirs, lampadaires | E |
| « Place Vai'ete Papeete.JPG », dans https://commons.wikimedia.org/wiki/Category:Papeete | non vus | licence non établie | Place Vaiete | T |

Ces photos ont de 14 à 20 ans : utiles pour l'ambiance et les matériaux, pas pour l'état actuel des voies.

### A5. Matériaux et modèles 3D

| Source | URL | Licence (formule vue) | Redistribution dans un .exe | Décision | Vérif. |
|---|---|---|---|---|---|
| **Quixel Megascans, sur Fab** | https://quixel.com/news/update-megascans-are-going-free-again et https://www.fab.com/eula | Fab Standard License. Bibliothèque entière annoncée gratuite le 5 novembre 2026, fiches mises à jour jusqu'au 12 | **Oui, intégré au projet** : « you may Distribute a Project that incorporates Content as an included dependency to end users », sous réserve de la section 6. **Non, isolément** : « you may not Distribute Content on a standalone basis to third parties », sauf collaborateurs | **Retenue** pour asphalte, béton, murets | E ; l'extrait de l'EULA peut dater d'environ 800 jours |
| Anciens Megascans (Quixel.com / Bridge) | https://www.unrealengine.com/eula/content | Epic Content License | Contenu intégré au projet, « in object code as an inseparable part of the Project » | Écartée : la voie Fab suffit | E |
| **Poly Haven** | https://polyhaven.com/license | CC0 | **Oui**, même dans un produit vendu. Ne pas s'en dire l'auteur | **Retenue**. Conditions de l'API contradictoires : télécharger depuis le site | E |
| **ambientCG** | https://docs.ambientcg.com/license/ | « Creative Commons CC0 1.0 Universal License » | **Oui**, fichiers bruts compris | **Retenue** | E |
| Autres vendeurs Fab | https://dev.epicgames.com/documentation/en-us/fab/licenses-and-pricing-in-fab | Variable selon la fiche. Standard : paliers Personal et Professional | Selon la fiche | Au cas par cas | E |

**Conséquence pour Git (déduit)** : pousser des fichiers Megascans dans un dépôt public reviendrait à les diffuser isolément. Dépôt privé réservé aux collaborateurs, ou exclusion de Git avec une liste de réinstallation. Les fichiers CC0 n'ont pas cette contrainte.

---

## (b) Détails visuels à reproduire

Aucun détail n'est « mesuré » ni « observé sur photo » à ce stade. « Déduit (texte) » : une source écrite l'affirme, vue en extrait.

| Détail | Impact | Preuve | Consigne |
|---|---|---|---|
| Emprise et largeur des chaussées | Fort | Déduit (texte) : bords de voirie dans la BD CARTO | Surface tirée des bords, jamais d'une largeur forfaitaire. Champ `source_largeur` si estimée |
| Carrefour de la Présidence sans giratoire | Fort | Déduit (texte) | La BD CARTO (2020) est antérieure : correction manuelle datée |
| Marquages : axes, flèches, passages piétons, stop | Fort | Générique (modèle français supposé) | Position d'après OSM si présente, sinon « générique » |
| Asphalte : teinte, usure, reprises, taches | Fort | Générique | Megascans, Poly Haven ou ambientCG, à étalonner sur photo |
| Trottoirs : hauteur, bordures, revêtement | Fort | Générique | Aucune donnée trouvée. Photos sur place |
| Câbles aériens et poteaux hors hypercentre | Fort | Déduit (texte) pour leur existence ; position inconnue | Bois ou béton. Prévoir énergie et télécom sur le même support. Tracés étiquetés « générique » |
| Lampadaires de jour | Moyen | Générique | Forme inconnue. Position : couche « mobilier routier », sinon OSM |
| Éclairage nocturne LED | Fort la nuit | Déduit (texte) pour les rues traitées | Température de couleur et état des autres rues inconnus |
| Roulottes et kiosque de la place Vaiete | Fort localement | Déduit (texte) ; photos repérées | État d'avant travaux. La Ville cite bancs, réverbères, sanitaires et kiosque : https://www.papeete.pf/vaiete-et-toata/ |
| Gare routière : ombrières métalliques, bancs carrelés | Moyen | Déduit (texte) | À confirmer sur photo |
| Abribus ancien et nouveau | Moyen | Déduit (texte) | Position par GTFS, modèle sur photo |
| Feux tricolores | Moyen | Déduit (texte) pour deux carrefours | Autres positions par OSM |
| Panneaux de police et de direction | Moyen | Générique (modèle français supposé) | **Ne pas inventer de panneau bilingue** sans photo |
| Plaques de rue | Faible | Générique | Noms par OSM ou BD CARTO, apparence sur photo |
| Bornes PK | Faible | Générique | Rien trouvé. Hors hypercentre surtout |
| Clôtures, murets, portails | Moyen | Générique | Utiles surtout en mode piéton |
| Ponts et passerelles | Moyen | Inconnu | Vérifier la BD CARTO et le LiDAR ; passerelle de Tipaerui à confirmer |
| Caniveaux, grilles, regards | Faible | Générique | Décalques |
| Bouches et poteaux d'incendie | Faible | Générique | Guide DECI à lire |
| Poubelles, bancs, potelets | Faible | Générique | Modèles CC0, répertoriés |
| Végétation des accotements | Moyen | - | Domaine végétation |

---

## (c) Données manquantes et à qui écrire

### À vérifier sans écrire à personne (depuis le PC, ou après ouverture du réseau)

1. **Couches et champs de la BD CARTO** : ouvrir le FeatureServer avec `?f=json`, repérer axes, bords et mobilier routier, puis lire `fields` : largeur, revêtement, pont. C'est la vérification qui change le plus la suite.
2. **Remplissage d'OSM** : compter dans l'emprise pilote. Requête Overpass, non testée :

```
[out:json][timeout:60][bbox:-17.555,-149.585,-17.525,-149.550];
way[highway]; out count;
way[highway][width]; out count;
way[highway][lanes]; out count;
way[highway][surface]; out count;
way[highway][sidewalk]; out count;
way[footway=sidewalk]; out count;
way[bridge]; out count;
node[highway=crossing]; out count;
node[highway=street_lamp]; out count;
node[highway=traffic_signals]; out count;
node[highway=bus_stop]; out count;
node[power=pole]; out count;
nwr[amenity=parking]; out count;
```

3. **Licences à relire** : BD CARTO (version de la CC BY), GTFS, OSM, `fab.com/eula` (section 6), Poly Haven.
4. **Textes à lire** : partie 1 du code de la route, rapport EDT Tahiti Nord 2025, guide DECI.

Hôtes à autoriser pour finir cela dans le cloud : `www.data.gouv.fr`, `services.arcgis.com`, `overpass-api.de`, `wiki.openstreetmap.org`, `www.openstreetmap.org`, `www.service-public.pf`, `lexpol.cloud.pf`, `www.tep.pf`, `www.presidence.pf`, `www.tntvnews.pf`, `www.radio1.pf`, `www.tahiti-infos.com`, `commons.wikimedia.org`, `www.fab.com`.

### Demandes écrites

Aucune adresse électronique n'a été vérifiée. Demander chaque fois une licence de réutilisation explicite.

| Destinataire | Demande |
|---|---|
| Direction de l'équipement | Plans de récolement du carrefour de la Présidence ; état réel des voies de bus et pistes cyclables ; largeurs, ponts, panneaux, bornes PK ; modèles de signalisation appliqués |
| Direction des transports terrestres (DTT) | Plans et liste géolocalisée des abribus, anciens et nouveaux |
| Commune de Papeete, services techniques | Points lumineux (position, mât, température de couleur), plaques de rue, mobilier, gare routière |
| EDT | Position, type et hauteur des poteaux dans l'emprise pilote ; tronçons aériens et souterrains |
| OPT / Onati | Poteaux télécom et armoires de rue |
| DAF, section Cadastre-Topographie | Dictionnaire de données du thème VOI, contenu du « mobilier routier », date de saisie par zone |
| Service des parcs, jardins et de la propreté (SPJP) | Mobilier et revêtements du front de mer, si ce service en a la charge |

### Photos à demander sur place

1. Carrefour de la Présidence : quatre branches, feux, marquages.
2. Boulevard Pomare : une vue tous les 100 m environ, dans les deux sens, avec trottoirs et lampadaires.
3. Place Vaiete, de jour et de nuit, **avant 2027**.
4. Gare routière de l'Hôtel de Ville rénovée ; un abribus ancien, un neuf.
5. Série de détails : plaque de rue, panneau de direction, borne PK, bouche d'incendie, caniveau, poubelle, banc, poteau et ses câbles, muret.
6. Trois rues hors front de mer, pour juger de la densité réelle des câbles aériens.

Éviter visages et plaques d'immatriculation, ou les flouter.

---

## Décision à prendre : la date de référence

Le LiDAR date de 2015, la BD CARTO de 2020, le GTFS de juillet 2025, et la voirie a changé en 2026. Les travaux de la place Vaiete doivent commencer en 2027. Proposition : fixer l'état de référence à **fin 2026**, partir de la BD CARTO et tenir un registre daté des corrections manuelles, avec leur source.
