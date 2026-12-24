# Ce qui est mesuré, ce qui est déduit, ce qui est décor

Le brief autorise l'habillage générique ou déduit s'il est répertorié. Le voici. La vue « Provenance » de l'application l'efface : il ne reste que le mesuré.

| Élément | Mesuré ou relevé | Déduit ou générique | Script |
|---|---|---|---|
| Relief, toits, contours des bâtiments | Tout (voir [`precision.md`](precision.md)) | Rien de changé en phase 2 | `30` à `33` |
| Couleur du sol et des toits | Teinte : Sentinel-2 du 20/07/2025, à 10 m. Détail : brillance du laser, à 50 cm | Le partage de la teinte entre rue, toit, herbe et arbre vient d'un calcul, pas d'une photo | `36`, `37`, `70` |
| Grain du goudron, du béton, de l'herbe, de la terre, de la roche | – | Matières Poly Haven (CC0), sans lien avec Tahiti | `38` |
| Couleur des montagnes | Sentinel-2 | À l'ombre le jour de la photo (11 % des terres) : ramenée vers celle de la forêt au soleil | `41` |
| Relief du feuillage sur les montagnes | – | Motif de canopée répété, tiré du laser sur les pentes de Papeete | `70` |
| Fond du lagon | Profondeur (LiDAR 2015), couleur jusqu'à 8 m de fond | Plus profond : couleur estimée | `39` |
| Houle, vent, écume | Place de l'écume : satellite | Forme et mouvement des vagues | `39`, `71` |
| Arbres vus par le laser (49 181) | Place, hauteur, largeur | Espèce : tirée au sort selon la forme et la pente | `73`, `76` |
| Arbres de la BD carto hors laser (1 037) | Place | Hauteur, espèce | `73` |
| Arbres semés hors laser (16 911) | – | Tout. Densité et tailles des pentes voisines mesurées | `73` |
| Sous-bois | 51 624 fourrés : place et hauteur de la végétation vue par le laser entre les couronnes | Espèce. Et 91 584 fourrés semés sur les versants hors laser, dans la même proportion | `76` |
| Façades | Contour et hauteur du mur | Tout le reste : étages (3 m environ chacun), type de bâtiment, fenêtres, portes, balcons, vitrines, couleurs | `33`, `ue/bati.py` |
| Passages piétons, lignes blanches | Vus par le laser | Dessin remis au net ; quelques passages réels manquent | `78` |
| Bordures de trottoir | Tracé : bord de chaussée de la BD carto | Hauteur et profil ; peinture jaune près des passages piétons | `78` |
| Auvents et bandeaux d'enseigne (224) | Façade, trottoir et place disponible : BD carto | Quels immeubles en portent, forme, couleur. Aucun texte | `81` |
| Murs, soutènements, clôtures, haies | Tracé : BD carto. Hauteur : laser pour 214 des 309 km | Hauteur ailleurs (1,6 à 1,8 m), type de clôture, matière | `78` |
| Piscines (577), pontons (41) | Contour : BD carto. Hauteur : laser pour 34 pontons | Margelle, eau, hauteur de 7 pontons | `78` |
| Cathédrale Notre-Dame | Clocher : largeurs et hauteurs de chaque étage, flèche et croix, sur 15 400 points laser. Pignon et longs pans | Baies, portail, horloge et couleurs, d'après des photos libres regardées à l'œil | `80` |
| Ducs-d'albe et coffres (15) | Place, taille, hauteur | Bloc de béton | `43`, `80` |
| Conteneurs du port (937 piles, 2 450 boîtes) | Place, sens, étages, en 2015 | Coupe en boîtes de 20 ou 40 pieds, couleurs | `43`, `79` |
| Grues mobiles (6), mâts d'éclairage (18) | Place, sens, hauteur, en 2015 | Modèle | `43`, `79` |
| Quais, enrochements | Tracé : BD carto, recalé sur la marche vue par le laser. Niveaux : relief | Profil du mur ; quai supposé là où le rivage tombe d'un coup ; 37 402 blocs tirés au sort | `78` |
| Terrains de sport (63) | Contour : BD carto | Lignes réglementaires. Le tracé réel n'est pas connu | `78` |
| Villes voisines (Faa'a, Pirae, Arue, Mahina) : 23 609 bâtiments | Contour, et gouttière pour 21 785 : BD carto. Relief : mailles de 8 m | Hauteur des autres (3 m), pente et clarté des toits, façades | `44` |
| Sol des villes voisines | Place des toits et des routes : BD carto. Teinte moyenne : Sentinel-2 | Partage de cette teinte. Une image à 4 m | `42` |
| Arbres autour de la maquette (344 283, jusqu'à 2,5 km) | Densité : verdure vue par Sentinel-2, étalonnée sur le laser de Papeete | Chaque arbre | `44` |
| Véhicules | Place, sens et hauteur de ceux présents le jour du relevé, en 2015 | Modèle, couleur. Des tables, cuves ou haies basses peuvent être pris pour des voitures | `79` |
| Bateaux | Place, sens, longueur, en 2015 | Modèle, couleur | `79` |
| Lampadaires et poteaux | – | Tout : un tous les 30 à 42 m, d'un seul côté des rues. Lanternes noires sur le boulevard Pomare, comme sur les photos | `79` |
| Panneaux de sens interdit et de passage piéton | Sens uniques : BD carto. Passages : laser | Place exacte du poteau | `79` |
| Panneaux stop, bancs, corbeilles | – | Tout : stop où une petite rue débouche sur un grand axe, bancs le long du front de mer | `79` |
| Abribus, balises | Place : BD carto | Modèle | `79` |
| Voitures, bateaux, mobilier : les modèles | – | Fabriqués pour le projet, sans marque. Proportions courantes, non mesurées | `77` |
| Nuages | – | Temps d'alizé plausible : couvert sur les sommets, dégagé devant la ville | `72` |
| Soleil | Position calculée au 21 juin | Balance des blancs, contraste et bleu du crépuscule, réglés comme sur un appareil photo | `TahitiCiel`, `ue/ciel.py` |
| Lune | – | Toujours pleine, à l'opposé du soleil, six fois plus claire que la vraie pour qu'on lise le relief | `TahitiCiel` |
| Fenêtres et rues éclairées | – | Tout | `ue/bati.py`, `79` |

## Ce qui manque, et pourquoi

- **Vraies façades** : aucune photo sous licence libre pour 97 % des bâtiments. Voir [`couverture-photo.md`](couverture-photo.md).
- **Monuments modélisés un par un** : seule la cathédrale l'est. Les autres ont leur vrai volume, avec une façade tirée au sort.
- **Ville d'aujourd'hui** : le laser date de 2015. Un bâtiment plus récent, comme le terminal Te Anuanua, est absent.
- **Hors du carré de 4 km** : Pirae, Arue et Faa'a ne sont qu'un décor vu de loin, sans contrôle de précision, sans rues ni clic. C'est la phase 3.
