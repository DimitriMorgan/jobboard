# Précision de la maquette, phase 1

Mesures du 23/12/2026, faites sur les triangles affichés et non sur les fichiers d'origine. Chiffres complets :
[`rapports/precision.json`](rapports/precision.json). Pour les refaire : `python scripts/34_precision.py`.

« À moins de 1 m » : part des points de contrôle. RMSE : écart quadratique moyen, tiré vers le haut par les pires cas.

## En bref

- **Dans Papeete, hors zone LiDAR, le sol est juste à 1 m près pour 79 % des points de contrôle** (RMSE 1,00 m).
- **En zone LiDAR, la précision n'est pas bien établie** : seulement 47 points de contrôle, et dans des endroits difficiles.
- **Le bord des toits mesurés au laser tombe à moins de 1 m de la photo aérienne pour 87 % des bâtiments.**
- **7 923 bâtiments affichés sur 7 924.** Le dernier est un contour de 0,14 m², une erreur de saisie.
- **181 hauteurs restent supposées** (2,3 %), et marquées `estimee`.
- **Le clocher de la cathédrale manque** : 21 m dans la maquette, 36 m mesurés.

## Terrain

Contrôle : points cotés de photogrammétrie aérienne de la BD carto. Ceux tirés du LiDAR sont exclus. En zone 2013, le relief
est corrigé avec 80 % de ces points ; seuls les 20 % jamais utilisés comptent ici.

| Zone | Points | Biais | RMSE | À moins de 1 m | Pire écart |
|---|---|---|---|---|---|
| Pilote, LiDAR 2015 | 47 | +0,20 m | 1,87 m | 62 % | +7,2 m |
| Pilote, vide du LiDAR comblé | 73 | −0,14 m | 3,86 m | 59 % | −17,4 m |
| **Pilote, relief 2013 corrigé** | 358 | −0,02 m | **1,00 m** | 79 % | −7,5 m |
| Reste de Tahiti, LiDAR 2015 (maille de 8 m) | 318 | −0,43 m | 2,37 m | 55 % | −9,8 m |
| Reste de Tahiti, relief 2013 corrigé (maille de 8 m) | 3 135 | −0,28 m | 2,64 m | 48 % | +44,0 m |

La correction par les points cotés a ramené le RMSE du 2013 de 1,07 à 0,89 m dans le pilote, et de 4,15 à 2,69 m au-dessus de
1 000 m (mesuré sur la grille, avant maillage). L'Orohena culmine à 2 239,7 m dans le relief, pour 2 240,58 m au point officiel.

**À savoir pour lire ce tableau :**
- La BD carto n'a presque pas de points de photogrammétrie là où le LiDAR existe. Les 47 restants sont en lisière ou sous des arbres :
  ils jugent mal le LiDAR, dont le SHOM annonce une erreur sous 40 cm. Trancher demande des points GPS sur place.
- Les deux pires écarts du pilote (−17 et −16 m) tombent dans l'eau du port, à 30 et 40 m du bord, par 11 m de fond, alors que les
  points cotés donnent 6 m d'altitude. Sans doute un bateau ou un dock flottant. À vérifier sur photo.
- Le pire écart de Tahiti (+44 m, à l'ouest de Papeete, −149,5997 / −17,5667) n'est pas expliqué. Un terrassement est possible.
- Les 40 pires points sont localisés dans [`rapports/pires_ecarts.csv`](rapports/pires_ecarts.csv).

**Ce que le maillage ajoute comme erreur :** 3 cm de RMSE dans le pilote (21 cm au pire), 1,24 m à l'horizon (7,6 m au pire).

### Puits du LiDAR

Le MNT officiel de 2015 contient, en bordure de levé, des creux de 30 à 80 m qui n'existent pas. Ils faisaient passer des maisons
pour des tours de 57 m. 74 781 mailles de 1 m ont été retirées dans le pilote (0,4 %), et remplacées par le relief de 2013.

### Moorea

Le littoral vient du LiDAR, l'intérieur d'un relief satellite à 30 m. Pour l'intérieur, les 1 204 points cotés sont en désaccord
avec le relief : 13 m de médiane, jusqu'à 410 m. Un second relief satellite, indépendant, donne pourtant raison au premier.
**Les points sont donc suspects, et la précision de cette zone n'est pas établie.** Elle ne sert que de silhouette, à 20 km.

### Quais

8 615 m de quais sont tracés dans la BD carto. 4 609 m ont été redressés en paroi nette, là où le LiDAR voit la terre d'un côté et
l'eau de l'autre. Les autres gardent un bord incliné sur 1 m.

## Bâtiments

| `source_hauteur` | Pilote | Forme du toit |
|---|---|---|
| `lidar_2015` | 6 344 (80 %) | Pans et niveaux mesurés. Écart aux points laser : 0,28 m en médiane, 0,92 m pour les 10 % les moins bons |
| `contour_bdcarto` | 1 398 (18 %) | Toit plat à la hauteur de la gouttière, mesurée sur photo aérienne |
| `estimee` | 181 (2 %) | Toit plat, 3 m par étage. **Rien n'est mesuré** |

68 bâtiments d'OpenStreetMap s'y ajoutent dans des fichiers séparés ; 58 volumes sur 72 y sont `estimee`, faute de
mesure : ils ne sont pas sur le laser de 2015, ou un arbre les cache.

**Contrôle indépendant du bord du toit** (laser contre photo aérienne, 6 304 bâtiments) : biais +0,20 m, RMSE 1,10 m, 87 % à moins
de 1 m, 96 % à moins de 2 m, pire écart −27 m. Le résultat est le même des petites maisons aux grands immeubles.

**Hauteur annoncée au clic :** celle sous laquelle se trouvent 90 % de la surface du toit. Le point le plus haut est donné à part.

**Limites connues :**
- Les flèches et clochers fins ne sont pas reconstruits, sauf exception (temple Siloama : 26,6 m modélisés, 31,2 m mesurés).
  Les monuments seront à modéliser un par un.
- 235 bâtiments ont un point laser à plus de 6 m au-dessus de leur toit : arbre le plus souvent, parfois mât ou clocher. Non trié.
- La hauteur se compte depuis le sol médian autour du bâtiment. Sur une pente, elle change d'une façade à l'autre.
- Le LiDAR date de 2015, les contours de 2017 : ce qui a changé depuis est faux ou absent.

## Clic

Pour les 9 131 bâtiments du carré, un point pris dans l'emprise retrouve bien le bâtiment dans la table qui servira à Unreal.
Pour 65 points, deux contours se superposent : l'application devra départager.

## Critères de la phase 1

| Critère du brief | État |
|---|---|
| Écart avec les points cotés, zones 2013 et 2015 séparées | ✅ ci-dessus |
| 100 % des contours affichés, ou liste des exclus | ✅ un exclu, avec sa raison |
| 60 images par seconde en 1440p | ❌ non mesurable sans le PC |
| Sources et licences créditées dans l'application | Fait dans l'aperçu, à refaire dans Unreal |
| Premier .exe | ❌ demande le PC |
