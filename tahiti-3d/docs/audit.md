# Audit des données (phase 0)

Mesures faites le 22/12/2026 sur les fichiers réels. Chaque chiffre vient d'un script rejouable, et les
résultats bruts sont dans [`rapports/`](rapports/). Repère : EPSG:3297, altitudes NGPF.

**Lexique.** *RMSE* : erreur typique, sensible aux gros écarts. *NMAD* : erreur typique une fois les gros écarts
ignorés. *Biais* : décalage moyen dans un sens.

## En bref

| Question du brief | Réponse mesurée |
|---|---|
| Les reliefs 2013 et 2015 se raccordent-ils ? | Oui. Au raccord, écart médian de **−0,03 m** (NMAD 1,1 m), après un recalage horizontal du 2013 de 2,1 m |
| Orohena à 2 241 m ? | **2 240,6 m** au point coté officiel, 2 237 m dans le MNT 2013 |
| Bâtiments au Z exploitable ? | **90,6 %** dans le pilote, 84,3 % sur Tahiti |
| Quelle statistique du Z ? | **La médiane.** Elle donne la hauteur de gouttière à moins de 1 m dans 90,5 % des cas, là où le toit est bien visible au LiDAR |
| Le LiDAR du SHOM est-il à commander ? | **Non**, il est en accès direct. Les scripts le téléchargent |
| Une imagerie libre et précise de Papeete ? | **Pas encore.** Le meilleur candidat est à demander à la DAF |

## 1. Relief

### Ce que contiennent les fichiers

| | MNT 2015 (LiDAR) | MNT 2013 (stéréo satellite) |
|---|---|---|
| Maille | 1 m | 5 m |
| Altitudes | au centimètre | **au mètre entier** |
| Couverture | **116,5 km²** : littoral nord-ouest, de Mahina à Paea, jusqu'à 324 m d'altitude | toute l'île |
| Particularités | contient aussi le fond du lagon (jusqu'à −70 m) ; **un trou à la place de chaque bâtiment** | montagnes comprises |

Le LiDAR ne couvre pas tout le pilote : **environ 30 % de la terre** en est dépourvue, soit 11 % sous les bâtiments et 19 % en
terrain libre, surtout les hauteurs au sud. C'est là que le MNT 2013 prend le relais.

### Écart 2013 − 2015 (50,9 km² communs)

| Pente | Biais médian | NMAD | RMSE |
|---|---|---|---|
| 0 à 5° | −0,16 m | 0,53 m | 0,91 m |
| 5 à 15° | −0,16 m | 1,02 m | 2,05 m |
| 15 à 30° | −0,03 m | 1,94 m | 3,14 m |
| 30 à 45° | +0,8 m | 3,17 m | 4,36 m |
| plus de 45° | +0,7 m | 4,61 m | 5,64 m |
| **Ensemble** | **−0,10 m** | **0,94 m** | **2,75 m** |

Écarts extrêmes : −44,7 m et +109 m, sur des points isolés. Détail : `relief.json`, carte : `relief_ecarts.png`.

### Contrôle par des points indépendants

La BD carto fournit 78 291 points cotés sur Tahiti et Moorea. **Attention :** 36 319 d'entre eux sont tirés du LiDAR 2015
lui-même et ne prouvent rien ; ils sont exclus. Avec les points de photogrammétrie aérienne :

| | NMAD | RMSE |
|---|---|---|
| MNT 2015 (128 points) | 0,62 m | 1,95 m |
| MNT 2013 | 1,14 m | 2,56 m |

Au-dessus de 1 000 m, le MNT 2013 est trop bas de 2,5 m en moyenne. C'est cohérent avec l'Orohena.

### Orohena

- Point coté BD carto : **2 240,58 m**, soit 0,4 m sous les 2 241 m attendus.
- MNT 2013 : 2 237 m, à 8 m de là. Une maille de 5 m rabote les sommets pointus.
- Proposition : caler les sommets connus sur leur point coté, en marquant la correction.

### Méthode de raccord retenue

1. Déplacer le MNT 2013 de **−1,52 m en est et +1,49 m en nord** (mesuré par recalage, résidu 0,22 m).
2. Garder le LiDAR partout où il existe.
3. Boucher les trous de bâtiments par interpolation depuis le sol voisin.
4. Ailleurs, utiliser le 2013 recalé, lissé de ±0,5 m au plus pour effacer les marches d'un mètre entier.
5. Fondre les deux sur une bande de transition, pour que la couture ne se voie pas.

J'ai testé une reconstruction par les courbes de niveau, talus et points cotés : elle fait moins bien
(RMSE 1,72 m contre **1,39 m** pour le 2013 recalé, sur 6,76 km² de contrôle).

### Fond marin

| Source | Portée | Maille |
|---|---|---|
| LiDAR 2015 | lagon et tombant, jusqu'à −70 m | 1 m |
| MNT côtier SHOM | tout le tour de Tahiti, jusqu'à −120 m | 20 m |
| MNT de façade SHOM | large, jusqu'à −2 540 m au moins | 100 m |

- Dans le pilote, le LiDAR couvre 79 % de la mer vue par le MNT côtier, qui comble le reste.
- **Piège trouvé :** le MNT côtier (version « niveau moyen ») est aligné sur le LiDAR à terre (écart médian 0,01 m), mais ses
  fonds sont **1,02 m trop hauts**, de façon très régulière de 0 à −40 m (NMAD 0,12 à 0,24 m). Il faut lui retirer 1,02 m
  sous l'eau, sinon une marche apparaît au raccord.
- **L'erreur est bien dans le MNT côtier.** Face aux points LiDAR bruts du SHOM, le relief du Pays tombe juste sous l'eau
  (écart médian de 0,00 à 0,03 m), alors que le MNT côtier est trop haut de 1,05 à 1,22 m selon la profondeur, dans le pilote
  ([`fond_marin.json`](rapports/fond_marin.json)). Ce n'est pas une confusion entre les deux versions du produit : celle calée sur les
  plus basses mers ne diffère que de 0,2 m. L'origine exacte n'est pas documentée ; la question est à poser au SHOM.
- **Niveau de l'eau :** dans le LiDAR, le sol émergé commence vers +0,1 à +0,4 m et les petits fonds s'arrêtent vers
  −0,1 à −0,3 m. Le plan d'eau est donc proche de **0 m NGPF, à 0,2 m près** (déduit). La marée ne dépasse pas une
  trentaine de centimètres.

## 2. LiDAR du SHOM (« Tahiti SAU 2015 »)

- **Accès direct, sans compte ni commande** : 18 paquets pour Tahiti (9,93 Go), licence ouverte 2.0. À citer « Shom-SAU, 2015 »,
  DOI 10.17183/LIDAR_POLYNESIE_TAHITI_V20160630. Le paquet équivalent de Moorea n'est pas en accès libre.
- **Densité mesurée sur les toits : 9 points/m²** (médiane), pour 3 à 4 annoncés. C'est assez pour retrouver la forme
  des toits, pas seulement leur hauteur.
- Précision annoncée : 40 cm en vertical (95 %), 2 m en horizontal. Calage constaté avec les contours : 0,5 m.
- **Les fichiers « MNT » du SHOM sont à éviter :** ce sont des surfaces lissées. J'utilise les semis de points.
- Les points « sursol » mélangent toits et arbres dans une seule classe. Je les sépare par la rugosité (section 3).

![Centre de Papeete au LiDAR](rapports/lidar_centre.png)

## 3. Bâtiments

### Part exploitable

| | Tahiti (74 772) | Pilote (7 924) |
|---|---|---|
| **Z exploitable** | **84,3 %** | **90,6 %** |
| Hauteur obtenue sous 2 m, jugée non plausible | 11 265 | 686 |
| Sans Z, ou Z nul | 417 | 60 |
| Hors des deux reliefs | 26 | 1 |
| Hauteur au-dessus de 60 m | 12 | 0 |

Les champs `hauteur_bati` et `nombre_etage` sont bien vides (1 valeur dans le pilote). Le Z est présent sur 100 % des contours.

### Test sur 100 bâtiments variés

Tirage réparti selon la surface, la hauteur et l'étendue du Z, pour inclure les cas difficiles. Référence : le bord du toit
au LiDAR, c'est-à-dire la gouttière. Liste : [`echantillon_100.csv`](rapports/echantillon_100.csv).

| Statistique du Z | Biais | Erreur moyenne | RMSE | À moins de 1 m | À moins de 2 m |
|---|---|---|---|---|---|
| minimum | −0,69 m | 1,08 m | 1,55 m | 66 % | 85 % |
| 10ᵉ centile | −0,60 m | 1,01 m | 1,48 m | 70 % | 87 % |
| **médiane** | **−0,27 m** | **0,92 m** | 1,51 m | **75 %** | 88 % |
| moyenne | −0,30 m | 0,94 m | 1,51 m | 73 % | 89 % |
| 90ᵉ centile | −0,14 m | 1,10 m | 2,12 m | 72 % | 82 % |
| maximum | −0,06 m | 1,15 m | 2,17 m | 70 % | 82 % |

### Même test sur les 6 275 bâtiments comparables du pilote

| Cas | Nombre | Biais | RMSE | À moins de 1 m |
|---|---|---|---|---|
| Tous | 6 275 | −0,21 m | 1,62 m | 83,3 % |
| **Toit net au LiDAR** | 4 393 | −0,21 m | **0,92 m** | **90,5 %** |
| Toit couvert par un arbre, ou très découpé | 1 882 | −0,23 m | 2,60 m | 66,5 % |

**Ce que ça veut dire.**
- **La médiane est la bonne statistique**, et elle donne la **gouttière**, pas le faîtage : le haut du toit est 1,15 m plus haut
  en médiane, et davantage sur les grands bâtiments.
- Quand le contour paraît trop bas de plus de 2 m (343 cas), c'est surtout le LiDAR qui est gêné : 283 de ces 343 toits
  sont rugueux comme un feuillage. Le contour y est plus fiable que le LiDAR.
- Un seul Z par bâtiment ne suffit pas pour les immeubles à plusieurs niveaux (Centre Vaima, mairie). Le LiDAR, lui, les distingue.

### Règle proposée (champ `source_hauteur`)

Prévision de la phase 0. Le résultat obtenu en phase 1 est dans [`precision.md`](precision.md) : 6 344, 1 398 et 181.

| Ordre | Condition | `source_hauteur` | Bâtiments du pilote |
|---|---|---|---|
| 1 | Toit net au LiDAR | `lidar_2015` : forme et niveaux du toit réels | 4 395 (55 %) |
| 2 | Sinon, Z du contour plausible | `contour_bdcarto` : médiane du Z − sol | 2 782 (35 %) |
| 3 | Sinon | `estimee` : un niveau, affiché avec une couleur distincte en mode contrôle | 747 au plus (9 %) |

Une partie du troisième groupe sera rattrapée : 421 de ces bâtiments sont vus par le LiDAR.

### Hauteurs des repères, au LiDAR de 2015

Au-dessus du sol, en mètres. « Point haut » : 99,8ᵉ centile, à confirmer sur photo (clocher, mât ou arbre).

| Bâtiment | Toit (médiane) | Haut du toit (p90) | Point haut |
|---|---|---|---|
| Cathédrale | 12,1 | 19,4 | 36,4 (clocher) |
| Temple de Paofai (Siloama) | 11,5 | 14,4 | 31,2 (flèche) |
| Hôtel de ville | 12,2 | 17,2 | 26,0 |
| Gare maritime | 16,2 | 22,5 | 24,4 |
| Centre Vaima | 14,0 | 18,4 | 21,2 |
| Haut-commissariat | 14,0 | 17,0 | 23,5 |
| Marché | 9,2 | 11,7 | 15,3 |
| Présidence | 6,4 | 13,4 | 17,2 |
| Maison de la culture | 7,9 | 14,0 | 18,1 |

### Ce qui a changé depuis

- 75 bâtiments de la BD carto n'existaient pas encore au LiDAR de juin 2015.
- OpenStreetMap ajoute **85 bâtiments de plus de 50 m²** absents de la BD carto (résidences Ateatea et Villa Stencer, New Mahana…).
- À l'inverse, 197 bâtiments de plus de 50 m² de la BD carto manquent dans OSM : démolis, ou simplement pas saisis. À vérifier.
- **« Assemblée » ou « Tetuna'e » : presque tranché.** Le grand bâtiment au toit conique du parc est « Assemblée » dans la BD carto et
  « Tetuna'e » dans OSM. Tout indique que le nom d'OSM est mal placé, et que l'immeuble Tetuna'e est **celui d'en face**, « CCISM/Assemblée PF » :
  - des extraits de moteur de recherche 📄 décrivent un immeuble de bureaux de six étages, rue du Docteur-Cassiau, en face de l'ancien site ;
  - cette rue passe entre les deux bâtiments, et le point « Assemblée PF » de la BD carto, relevé sur le terrain, tombe dans celui d'en face ;
  - au LiDAR, celui d'en face monte à 20 à 23 m, soit environ six niveaux, contre 8,5 à 10,6 m pour le toit conique.

  Reste **probable** tant qu'aucune photo ne le confirme : les pages complètes ne sont pas accessibles d'ici.
- **Le terminal de croisière Te Anuanua n'est dans aucune base.** Il faudra des plans ou des photos mesurées.

## 4. Imagerie

| Option | Résolution | Date | Licence | Verdict |
|---|---|---|---|---|
| **Prise de vue aérienne de 2017** (celle qui a servi à dessiner les bâtiments) | non publiée | 2017 | à demander | **Demander à la DAF, priorité 1** |
| **Mosaïque aérienne 2010 « Grands Projets de Polynésie »** | **10 cm** | 2010 | à confirmer | **Demander à la DAF, priorité 1** : la plus fine, mais ancienne |
| Pléiades Neo, DAF | 30 cm (annoncé) | 2024 | licence institutionnelle | Demander : la plus récente |
| WorldView-3, DAF (visible sur Te Fenua) | 30 cm | 31/08/2020 | © Maxar | Consultation. Textures : non, sans accord |
| Pléiades (UIA), DAF | 50 cm | 19/05/2023, sans nuages | licence institutionnelle | Repli |
| WMTS Te Fenua, `IMAGE_PUBLIQUE` | environ 30 cm | non indiquée | « aucune contrainte » selon le service, ce qui ne vaut pas licence | 36 tuiles lues pour juger la qualité, rien de plus |
| **Orthophoto drone « rue Hamuta val »** | **2,5 cm** | 28/08/2023 | **CC BY 4.0** | **Retenue** : 280 × 310 m, à la limite est du pilote. Calibre toits et sols |
| Orthophoto « Route du Sud » | 7 cm | 2020 | **licence ouverte 2.0** | **Retenue** hors pilote : sols, végétation, routes |
| **Sentinel-2** | 10 m | **20/07/2025, zéro nuage sur l'île** | libre, usage commercial compris | **Retenue** : teinte générale de l'île et du lagon |
| Google, Bing, Esri, Mapbox | variable | variable | copie hors ligne interdite | Écartées comme source de textures |
| Achat d'une archive à 30 cm | 30 cm | au choix | diffusion à négocier | Plan C |
| Drone sur le centre | quelques cm | à programmer | cession par contrat | Plan B, le seul qui donne aussi les façades |

**Conséquence.** La phase 1 (géométrie) n'attend aucune image. La phase 2 (couleurs) dépend de la réponse de la DAF.

**Premier relevé de couleurs.** Sur les 30 toits de plus de 20 m² lisibles dans l'orthophoto d'Hamuta : 13 gris clair ou blancs,
7 gris moyens, 4 gris bleutés, 3 gris sombres, 3 rouges ou bruns. Un seul quartier, 30 toits : c'est un indice, pas une statistique.

## 5. Ce que cet audit ne dit pas

- La précision absolue du LiDAR n'a pas été contrôlée par un relevé de terrain, seulement par recoupement.
- La forme des toits (pans, faîtages) n'a pas encore été reconstruite : c'est le premier travail de la phase 1.
- La rugosité ne distingue pas un arbre d'un toit très encombré. Le seuil (0,3 m) a été choisi en regardant les données.
- Les données de relief et de toits datent de juin 2015, soit onze ans.
