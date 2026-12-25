# Précision de la maquette

Mesures du 23/12/2026, refaites le 24/12/2026 pour les bâtiments, faites sur les triangles affichés et non sur les fichiers d'origine. Chiffres complets :
[`rapports/precision.json`](rapports/precision.json). Pour les refaire : `python scripts/34_precision.py`.

« À moins de 1 m » : part des points de contrôle. RMSE : écart quadratique moyen, tiré vers le haut par les pires cas.

## En bref

- **Dans Papeete, hors zone LiDAR, le sol est juste à 1 m près pour 72 % des points de contrôle** (RMSE 1,13 m), et les rues pour tous (RMSE 0,18 m).
- **En zone LiDAR, la précision n'est pas bien établie** : seulement 47 points de contrôle, et dans des endroits difficiles.
- **Le bord des toits mesurés au laser tombe à moins de 1 m de la photo aérienne pour 90 % des bâtiments.**
- **7 923 bâtiments affichés sur 7 924.** Le dernier est un contour de 0,14 m², une erreur de saisie.
- **176 hauteurs restent supposées** (2 %), et marquées `estimee`.
- **Beaucoup de toits étaient faux dans les deux premiers .exe.** Corrigés le 24/12/2026 : 865 bâtiments changent de plus de 1 m de hauteur, 504 de plus de 3 m.
  Voir « Toits rétablis ».
- **Le clocher de la cathédrale** manque dans le volume calculé (21 m, pour 36 m mesurés). Il est modelé à part, sur les points laser.

## Terrain

Contrôle : points cotés de photogrammétrie aérienne de la BD carto. Ceux tirés du LiDAR sont exclus. En zone 2013, le relief
est corrigé avec 80 % de ces points ; seuls les 20 % jamais utilisés comptent ici.

| Zone | Points | Biais | RMSE | À moins de 1 m | Pire écart |
|---|---|---|---|---|---|
| Pilote, LiDAR 2015 | 47 | +0,20 m | 1,87 m | 62 % | +7,2 m |
| Pilote, vide du LiDAR comblé | 71 | −0,14 m | 3,91 m | 58 % | −17,4 m |
| **Pilote, relief 2013 corrigé** | 260 | −0,06 m | **1,13 m** | 72 % | −7,5 m |
| **Pilote, rues hors du LiDAR** | 99 | +0,01 m | **0,18 m** | 100 % | +0,9 m |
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

### Rues des hauteurs

Hors du laser, le relief de 2013 est au mètre entier et trop flou pour montrer une route taillée dans la pente : une rue sur deux y penchait de plus
de 20 % en travers. La chaussée y prend maintenant l'altitude de son axe, relevée sur photo aérienne par la BD carto (`30_relief.py`), et reste à plat en
travers. Seul le talus bouge avec elle, sur 8 m.

- Là où le laser voit aussi la route, l'axe de la BD carto passe 0,14 m trop bas, à moins de 50 cm pour 85 % de 90 571 points et à moins de 1 m pour 95 %.
- Aux 99 points de contrôle jamais utilisés qui tombent sur ces rues, le RMSE passe de 0,65 à 0,18 m. Ces points viennent des mêmes campagnes de photos
  aériennes que les axes : le contrôle n'est pas tout à fait indépendant.
- Autour, 260 points de contrôle : RMSE de 1,13 m, contre 1,09 m avant. Rues et alentours réunis : 0,96 m, contre 0,99 m.
- La pente en travers, elle, n'est pas relevée : elle est supposée nulle.

### Puits du LiDAR

Le MNT officiel de 2015 contient, en bordure de levé, des creux de 30 à 80 m qui n'existent pas. Ils faisaient passer des maisons
pour des tours de 57 m. 74 781 mailles de 1 m ont été retirées dans le pilote (0,4 %), et remplacées par le relief de 2013.

### Moorea

Le littoral vient du LiDAR, l'intérieur d'un relief satellite à 30 m. Pour l'intérieur, les 1 204 points cotés sont en désaccord
avec le relief : 13 m de médiane, jusqu'à 410 m. Un second relief satellite, indépendant, donne pourtant raison au premier.
**Les points sont donc suspects, et la précision de cette zone n'est pas établie.** Elle ne sert que de silhouette, à 20 km.

### Quais

8 615 m de quais sont tracés dans la BD carto. 4 524 m ont été redressés en paroi nette, là où le LiDAR voit la terre d'un côté et
l'eau de l'autre. Les autres gardent un bord incliné sur 1 m.

## Bâtiments

| `source_hauteur` | Pilote | Forme du toit |
|---|---|---|
| `lidar_2015` | 6 498 (82 %) | Pans et niveaux mesurés. Écart aux points laser, arbres au-dessus compris : 0,27 m en médiane, 1,24 m pour les 10 % les moins bons |
| `contour_bdcarto` | 1 249 (16 %) | Toit plat à la hauteur de la gouttière, mesurée sur photo aérienne |
| `estimee` | 176 (2 %) | Toit plat, 3 m par étage. **Rien n'est mesuré**, ou la mesure est une tour impossible : plus haute que large, sans un point laser dessus |

62 bâtiments d'OpenStreetMap s'y ajoutent dans des fichiers séparés ; 53 volumes sur 64 y sont `estimee`, faute de
mesure : ils ne sont pas sur le laser de 2015, ou un arbre les cache.

**Contrôle du bord du toit** (laser contre photo aérienne, 6 462 bâtiments) : biais +0,16 m, RMSE 1,03 m, 90 % à moins
de 1 m, 97 % à moins de 2 m, pire écart −27 m. Au-dessus de 1 000 m², 77 % à moins de 1 m, RMSE 2,17 m : ces immeubles ont plusieurs niveaux, et la BD carto
n'en donne qu'un. Ce contrôle n'est plus tout à fait indépendant : pour quelques centaines de toits, le contour a aidé à trancher entre un toit et un arbre.

**Toits rétablis (24/12/2026).** Trois erreurs, corrigées dans `31_toits.py` et `33_batiments.py` :

- *Toits pris pour le sol.* Le SHOM avait classé « sol » le toit entier de 290 bâtiments : le terrain passait au travers d'une dalle plate. Leur toit vient
  maintenant du nuage brut. Le terrain perce encore 232 toits, contre 433, toujours à moins de 70 cm d'un bord, jamais sur plus du quart de la surface.
- *Arbres pris pour des toits.* Un toit renvoie des points alignés à moins de 10 cm, un feuillage les disperse sur plus de 40 cm. 1 044 bâtiments avaient un pan posé
  sur un arbre ; 925 ont un toit refait, 92 un toit caché, laissé à la hauteur de la gouttière ou estimé. 182 gardent plus de 10 m² douteux, vrais toits de chaume compris.
- *Lames dans les houppiers.* Sur 277 de ces toits refaits, de petits pans restaient dressés dans le feuillage. Ils sont rabattus sur le pan voisin (3 951 m²) là où
  le laser ne voit pas de surface nette. C'est une estimation : l'attribut `part_deduite` en donne la part, plus du quart du toit pour 32 bâtiments.
- *Immeubles ramenés à leur partie basse.* La règle d'origine préférait la BD carto dès que le laser la contredisait de plus de 3 m, de peur d'un arbre. Sur 35 bâtiments à
plusieurs niveaux (56 000 m² : Odyssey, Fare Tony, OPT, Tahiti Nui hôtel…), elle remplaçait un toit bien mesuré par une dalle à la hauteur d'une partie basse. Le laser l'emporte désormais s'il voit
une surface nette sur plus de la moitié du toit : c'est le cas de 72 à 97 % d'un toit connu, et de 4 à 17 % d'un arbre (quartiles). Huit immeubles à
gradins, sous ce seuil, ont été vérifiés un par un sur l'image du laser. Restent à la hauteur de la BD carto, malgré un écart de plus de 1 m : deux cuves
à toit flottant, deux constructions mêlées à des arbres, deux contours calés de travers sur l'immeuble voisin et cinq appentis.

**Mairie de Papeete.** Son volume est dessiné à la main sur les points laser. Écart à la verticale, sur 18 600 points : 36 cm de RMSE, 72 % à moins de 20 cm.

**Temple de Paofai (Siloama).** Même méthode, sur 9 365 points : 20 cm de RMSE, 92 % à moins de 20 cm, biais −6 cm.

**Hauteur annoncée au clic :** celle sous laquelle se trouvent 90 % de la surface du toit. Le point le plus haut est donné à part.

**Limites connues :**
- Les flèches et clochers fins ne sont pas reconstruits, sauf exception (temple Siloama : 26,6 m modélisés, 31,2 m mesurés).
  Les monuments sont modelés un par un : cathédrale, mairie, temple de Paofai, Centre Vaima, gare maritime, Assemblée, Présidence et Poste le sont.
- 491 bâtiments ont un point laser à plus de 6 m au-dessus de leur toit : arbre le plus souvent, parfois mât ou clocher.
- Encore mal rendus : la voûte de l'hôpital du Taaone (en escalier), l'aile sud de Mamao, la cour du lycée La Mennais (couverte à tort), une cuve du port.
- La hauteur se compte depuis le sol médian autour du bâtiment. Sur une pente, elle change d'une façade à l'autre.
- Le LiDAR date de 2015, les contours de 2017 : ce qui a changé depuis est faux ou absent.

## Clic

Pour les 9 180 bâtiments du carré, un point pris dans l'emprise retrouve bien le bâtiment dans la table qui servira à Unreal.
Pour 65 points, deux contours se superposent : l'application devra départager.

## Critères de la phase 1

| Critère du brief | État |
|---|---|
| Écart avec les points cotés, zones 2013 et 2015 séparées | ✅ ci-dessus |
| 100 % des contours affichés, ou liste des exclus | ✅ un exclu, avec sa raison |
| 60 images par seconde en 1440p | ✅ mesuré sur le .exe, voir [`journal.md`](journal.md) |
| Sources et licences créditées dans l'application | ✅ panneau « Sources » |
| Premier .exe | ✅ 23/12/2026 |
