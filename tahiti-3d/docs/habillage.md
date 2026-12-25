# Ce qui est mesuré, ce qui est déduit, ce qui est décor

Le brief autorise l'habillage générique ou déduit s'il est répertorié. Le voici. La vue « Provenance » de l'application l'efface : il ne reste que le mesuré.

| Élément | Mesuré ou relevé | Déduit ou générique | Script |
|---|---|---|---|
| Relief, toits, contours des bâtiments | Tout (voir [`precision.md`](precision.md)) | Chaussées à plat en travers et lissées dans l'axe. Hors laser, talus raccordé sur 8 m | `30` à `33` |
| Couleur du sol et des toits | Teinte : Sentinel-2 du 20/07/2025, à 10 m. Détail : brillance du laser, à 50 cm | Le partage de la teinte entre rue, toit, herbe et arbre vient d'un calcul, pas d'une photo | `36`, `37`, `70` |
| Quartiers : centre, industrie et port, équipements | Carte « mode d'occupation du sol » du Pays, 2018 | Le centre réunit les îlots « mixte urbain » distants de moins de 260 m | `36` |
| Brins d'herbe, autour de la caméra | – | Tout : ils poussent là où la couleur du sol est déjà celle de l'herbe. 30 % plus courts sur les stades, plus hauts en friche | `85`, `TahitiHerbe` |
| Usure des toits : tôles en bandes, coulures de rouille, crasse des toits plats | Clarté et teinte moyennes de chaque toit | Tout le dessin | `ue/sol.py` |
| Pelouses et sols minéraux hors des rues, sur le plat | Les deux couleurs, lues sur la photo au milieu de sols dégagés. La teinte moyenne sur 10 m dit la part d'herbe. Quais, port et aéroport : carte « mode d'occupation du sol » | Où est l'herbe : loin des murs et près des arbres d'abord, presque pas en plein centre. Ce n'est pas un relevé | `37` |
| Sol nu des collines : buissons, terre, ravines, cailloux | Couleur moyenne sur 10 m, là où elle n'est ni grise ni bleutée | Tout le détail. Sur les pentes, une teinte grise ou bleutée du satellite est ramenée vers l'herbe et la terre, avec une clarté plancher | `70` |
| Rivières et canaux | Tracé de l'eau et du lit : BD carto. Relief inchangé | Place de l'eau dans le lit, galets, béton. Aucune profondeur ajoutée. Les simples lignes, sans largeur relevée, ne sont pas dessinées | `70`, `ue/sol.py` |
| Plages | Contour (2015). Teinte : pixels du satellite les plus purs | Sable jusqu'à l'eau, bande mouillée | `70` |
| Courts et plateaux multisports (49) | Contour. Teinte : satellite, clarté bornée | Revêtement uni | `70` |
| Sol sous la forêt | – | Feuilles mortes, et moins de lumière du ciel, sous un couvert de plus de 60 % | `70`, `ue/sol.py` |
| Trottoirs | – | Tout. Centre-ville : 3,2 m le long des rues, pavés rouges ou gris tirés au sort par îlot, comme sur les photos libres. Ailleurs : 2 m de goudron, comme sur les vues de rue de 2025 | `70`, `ue/sol.py` |
| Terre-pleins (127) | Contour : l'espace entre deux chaussées de la BD carto. Sol lu sur les vues de rue de 2019 : terre nue et haute bordure sur le boulevard Pomare, herbe rase et sèche ailleurs | Taches d'herbe, arbustes bas hors de ces deux zones. Sur le boulevard Pomare, tout arbre qui n'est pas un palmier est un arbre à pluie | `70`, `76`, `78` |
| Grain du goudron, du béton, de l'herbe, de la terre, de la roche | – | Matières Poly Haven (CC0), sans lien avec Tahiti | `38` |
| Couleur des montagnes | Sentinel-2 | À l'ombre le jour de la photo (11 % des terres) : ramenée vers celle de la forêt au soleil | `41` |
| Relief du feuillage sur les montagnes | – | Motif de canopée répété, tiré du laser sur les pentes de Papeete | `70` |
| Fond du lagon | Profondeur (LiDAR 2015), couleur jusqu'à 8 m de fond | Plus profond : couleur estimée. Taches de corail plus petites que les pixels du satellite (10 m), à teinte moyenne égale | `39`, `ue/sol.py` |
| Houle, vent, écume | Place de l'écume : satellite | Forme et mouvement des vagues | `39`, `71` |
| Arbres vus par le laser (49 152, dont 27 ôtés des terrains de sport) | Place, hauteur, largeur | Espèce : tirée au sort selon la forme et la pente ; au bord des rues, seulement parmi celles au tronc dégagé. Teinte : par petits groupes d'une même espèce. Couronne élargie de 22 % au plus, dans le couvert vu par le laser. Pied : ramené au bord quand la couronne surplombe la chaussée | `73`, `76` |
| Arbres de la BD carto hors laser (1 040) | Place | Hauteur, espèce | `73` |
| Arbres semés hors laser (16 917) | – | Tout. Densité et tailles des pentes voisines mesurées. Couronne élargie de 12 % au plus | `73` |
| Feuilles et rameaux | – | Tout. Longueur des feuilles : celle que donnent les flores pour l'espèce, sources dans `75`. Au-dessus des chaussées et des trottoirs, 2,4 m libres : 4 633 arbres y ont une espèce au tronc plus dégagé, 1 313 plantes sont taillées au bord | `75`, `76` |
| Sous-bois | 25 224 fourrés : place et hauteur de la végétation vue par le laser entre les couronnes | Espèce et teinte. Et 43 897 semés hors laser, 202 040 sous les couronnes, où le laser ne voit rien, 1 621 dans les trouées | `76` |
| Façades de 94 immeubles : boulevard Pomare, avenues du Prince Hinoi et Pomare V, centre et Pirae | Contour et hauteur du mur. Étages, type de façade, couleur des murs et couleur secondaire : lus à l'œil sur les vues de rue de 2019 et de 2025 | Place exacte des fenêtres et des portes, traînées d'humidité. Côtés non vus : supposés pareils | `45`, `33`, `ue/bati.py` |
| Cuves du port (44) et réservoirs d'eau ronds (16) | Contour, et usage des réservoirs : BD carto. Hauteur et forme du toit : laser pour 56. Pour 34 cuves, cône ou dôme ajusté sur les points, écart médian de 8 cm | Usage des cuves, d'après la zone portuaire. Tôle claire, viroles, rouille et béton. Deux cuves ouvertes ont un toit plat | `33`, `45`, `ue/bati.py` |
| Façades de tous les autres bâtiments | Contour et hauteur du mur | Tout le reste : étages (3 m environ chacun), type de bâtiment, fenêtres, portes, balcons, vitrines, couleurs. Une porte ne s'ouvre que là où le terrain arrive au niveau du plancher | `33`, `ue/bati.py` |
| Passages piétons, lignes blanches | Vus par le laser | Dessin remis au net ; quelques passages réels manquent. Vus de moins de 60 m, seuls ces traits redessinés restent. Là où le laser ne voit rien, 3 280 traits discontinus entre les voies des grands axes : déduits de la largeur | `78` |
| Bordures de trottoir | Tracé : bord de chaussée de la BD carto | Hauteur et profil ; coins de rue arrondis à 4,5 m ; peinture jaune près des passages piétons | `78` |
| Volume des façades : avancées de toit, gouttières, balcons (40 189 m), nez de dalle, appuis et cadres de 102 177 fenêtres, grilles, volets, 16 779 climatiseurs, chauffe-eau solaires | Rien : aucun n'est relevé. Le mur et le toit mesurés ne bougent pas | Tout. Formes et fréquences d'après les vues de rue libres. Un balcon n'est posé que s'il a 1,9 m de vide devant lui, hors chaussée. La vue de provenance les cache | `87` |
| Enseignes (506 sur 569 activités) | Place et activité : OpenStreetMap, à 5,5 m près en médiane, dans un fichier à part | Un mot courant (« PHARMACIE »), jamais le nom ni la marque. Mur choisi : le plus proche qui donne sur la rue. Forme, couleur, éclairage | `89` |
| Auvents, toiles et bandeaux d'enseigne (88, sur 62 immeubles) | Façade, trottoir et place disponible : BD carto | Quels immeubles en portent, forme, couleur. Aucun texte | `81` |
| Murs, soutènements, clôtures, haies | Tracé : BD carto. Hauteur : laser pour 214 des 309 km | Hauteur ailleurs (1,6 à 1,8 m), type de clôture, matière ; en pente, murs montés en paliers | `78` |
| Piscines (577), pontons (41) | Contour : BD carto. Hauteur : laser pour 34 pontons | Margelle, eau, hauteur de 7 pontons. Lisse de bois, joints et pieux des pontons | `78` |
| Cathédrale Notre-Dame | Clocher : largeurs et hauteurs de chaque étage, flèche et croix, sur 15 400 points laser. Pignon et longs pans | Baies, portail, horloge et couleurs, d'après des photos libres regardées à l'œil | `80` |
| Mairie de Papeete | Toit, lucarnes, clocheton, planchers et corniche, sur 150 000 points laser | Baies, colonnes, balustres, escalier, horloges et couleurs, d'après deux photos libres de face. Côtés et arrière supposés pareils | `80`, `33` |
| Centre Vaima, façades sous le grand toit | Planchers, garde-corps et gouttière | Vitrages, écartement des poteaux et frise, d'après une photo libre. Ni enseigne ni marque | `80` |
| Temple de Paofai (Siloama) | Murs, toit, clocher et flèche, sur 9 365 points laser | Baies, porches, balcon, balustrade de clôture et couleurs, d'après les vues de rue de 2019. Arrière supposé pareil | `80` |
| Climatiseurs et édicules sur les toits plats (1 463) | Place, sens, longueur, largeur et hauteur de chacun, sur le laser. Seulement là où le toit autour est net | Ce que c'est : la taille en décide | `82` |
| Trémie du boulevard Pomare | Fond, niveau de la rue, largeur et place des murs : relief laser, qui adoucit la marche (murs à 1 m près) | Chaussée à plat d'un mur à l'autre. Parapets, muret central, linteau, d'après les vues de rue de 2019. L'intérieur du tunnel n'est pas modelé : ses bouches sont noires | `80` |
| Ponts et viaduc de l'ouest (23 tabliers) | Axe et largeur : BD carto. Altitude : laser pour 14 tabliers, écart moyen dans [`ponts.json`](rapports/ponts.json) | Altitude des autres, tendue d'une rive à l'autre. Épaisseur, parapets, piles. À 35 endroits le terrain affleurait ou perçait le tablier : la chaussée y monte, de 24 cm au plus | `84` |
| Passerelle du boulevard Pomare | Tracé, largeur, hauteur du tablier et des garde-corps, escalier et rampe : laser | Treillis, poteaux et couleurs, d'après les vues de rue de 2019 | `84` |
| Ducs-d'albe et coffres (10) | Place, taille, hauteur. La butte qu'ils laissaient dans le relief de la rade est retirée | Bloc de béton, sans sa passerelle | `43`, `80` |
| Conteneurs du port (937 piles, 2 450 boîtes) | Place, sens, étages, en 2015 | Coupe en boîtes de 20 ou 40 pieds, couleurs | `43`, `79` |
| Grues mobiles (6), mâts d'éclairage (19) | Place, sens, hauteur, en 2015 | Modèle | `43`, `79` |
| Quais, enrochements | Tracé : BD carto, recalé sur la marche vue par le laser. Niveaux : relief | Profil du mur, redressé à 50 cm près ; quai supposé là où le rivage tombe d'un coup ; 36 810 blocs tirés au sort, trois formes de basalte inventées | `78` |
| Terrains de sport (63) | Contour : BD carto | Lignes réglementaires. Le tracé réel n'est pas connu | `78` |
| Villes voisines (Faa'a, Pirae, Arue, Mahina) : 23 560 bâtiments | Contour, et gouttière pour 21 740 : BD carto. Relief : mailles de 8 m | Hauteur des autres (3 m), pente et clarté des toits, façades | `44` |
| Sol des villes voisines | Place des toits et des routes : BD carto. Teinte moyenne : Sentinel-2 | Partage de cette teinte. Une image à 4 m | `42` |
| Arbres autour de la maquette (343 831, jusqu'à 2,5 km) | Densité : verdure vue par Sentinel-2, étalonnée sur le laser de Papeete | Chaque arbre | `44` |
| Véhicules (16 968) | Place, sens et hauteur de ceux présents le jour du relevé, en 2015 | Modèle. Couleurs : parts comptées à l'œil sur 181 véhicules des vues de rue libres. Poussière, rouille, vitres sales. Plaques : de faux signes, illisibles. En pleine chaussée, l'avant suit le sens de circulation. Inclinaison : celle de la rue. Décalés de 1,8 m au plus quand ils mordent une clôture ou une bordure, de 5,4 m au plus quand ils couvrent un passage piéton ; ôtés quand ils se chevauchent, restent en travers d'une clôture, ou que le sol penche trop. Habitacle vu à travers les vitres : dessiné. Des tables, cuves ou haies basses peuvent être pris pour des voitures | `79` |
| Circulation (320 voitures au plus, à 600 m autour de la caméra) | Rues, sens uniques, largeurs et rang : BD carto. Voitures relevées en 2015 au milieu d'une voie : elles quittent leur place et roulent | Trajets, vitesses (30 à 60 km/h selon la rue), priorités, nombre selon l'heure. Aucun comptage de trafic. Les feux ne sont pas suivis | `88`, `TahitiTrafic` |
| Passants (180 au plus, à 170 m autour de la caméra) | Traversées : passages piétons vus par le laser. Trottoirs : bord des chaussées, là où le sol est plat et libre | Tout : qui, combien, où ils vont. Plus au marché et au centre, presque personne dans les hauteurs, peu la nuit. 16 corps et 3 mouvements de Microsoft Rocketbox, visages effacés, sans marque lisible | `90`, `91`, `TahitiPietons` |
| Bateaux (34) | Place, sens, longueur, en 2015. Écartés : les taches trop hautes ou à sec, qui sont des arbres ou des grues | Modèle, couleur | `79` |
| Lignes aériennes (61 km) | – | Tout : quatre fils et un câble entre les poteaux des quartiers, par le plus court chemin, sans survoler de bâtiment | `79` |
| Lampadaires et poteaux | – | Tout : un tous les 30 à 42 m, d'un seul côté des rues. Sur le boulevard Pomare, lanternes blanches doubles au milieu des terre-pleins, et mâts à deux crosses sur ceux des autres grands axes, comme sur les vues de rue ; 8,4 m, d'après les rares mâts isolés vus par le laser | `79` |
| Panneaux de sens interdit et de passage piéton | Sens uniques : BD carto. Passages : laser | Place exacte du poteau | `79` |
| Panneaux stop, bancs, corbeilles | – | Tout : stop où une petite rue débouche sur un grand axe, bancs le long du front de mer | `79` |
| Feux tricolores, bancs, bornes, quelques lampadaires (125) | Place : OpenStreetMap, dans un fichier à part | Modèle, sens | `83` |
| Barrières blanches croisées (319) | Étendue : vues de rue de 2019 | Place exacte de chacune | `79` |
| Potelets jaunes (208) | Passages piétons : laser | Leur place exacte, dans la seule zone centrale | `79` |
| Abribus, balises | Place : BD carto | Modèle | `79` |
| Voitures (9 modèles), bateaux, mobilier | – | Fabriqués pour le projet, sans marque. Proportions courantes, non mesurées | `77` |
| Nuages | – | Temps d'alizé plausible : couvert sur les sommets, dégagé devant la ville | `72` |
| Soleil | Position calculée au 21 juin | Balance des blancs, contraste et bleu du crépuscule, réglés comme sur un appareil photo. Au sol et soleil haut, ombres rendues moins bleues, d'après les vues de rue | `TahitiCiel`, `ue/ciel.py` |
| Exposition vue du ciel | – | L'image ne s'éclaircit plus d'elle-même sur la forêt. Plancher réglé sur des photos libres ; dans la rue, il ne joue que sous un couvert dense | `TahitiCiel` |
| Lune | – | Toujours pleine, à l'opposé du soleil, six fois plus claire que la vraie pour qu'on lise le relief | `TahitiCiel` |
| Fenêtres et rues éclairées | – | Tout | `ue/bati.py`, `79` |

## Ce qui manque, et pourquoi

- **Vraies façades** : aucune photo sous licence libre pour 97 % des bâtiments. Là où il y en a, la maquette en reprend les couleurs, les étages et le type de façade, jamais l'image. Voir [`couverture-photo.md`](couverture-photo.md).
- **Monuments modélisés un par un** : cathédrale, temple de Paofai, mairie, Centre Vaima, gare maritime, Assemblée, Présidence et Poste centrale le sont (`80`, `86`). Volumes au laser, dessin et couleurs sur photo ; les façades qu'aucune photo libre ne montre sont déduites des autres : côté ville de la gare, arrière et côtés de l'Assemblée, arrière et ailes de la Présidence, est, sud et ouest de la Poste. Le mât de la Présidence est à sa hauteur sur la photo, le laser ne l'a pas vu. Les autres repères ont leur vrai volume et leur façade ordinaire : pour le marché, les photos libres ne montrent que l'intérieur ; pour le haut-commissariat, elles ne donnent que des vues partielles, masquées par les arbres.
- **Ville d'aujourd'hui** : le laser date de 2015. Un bâtiment plus récent, comme le terminal Te Anuanua, est absent.
- **Hors du carré de 4 km** : Pirae, Arue et Faa'a ne sont qu'un décor vu de loin, sans contrôle de précision, sans rues ni clic. C'est la phase 3.
