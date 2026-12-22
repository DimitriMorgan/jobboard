# Détails à reproduire

Classés par impact visuel. Synthèse des rapports de [`recherche/`](recherche/), corrigée avec les données et les photos réellement examinées.

**Niveau de preuve**
- **Mesuré** : une donnée mesurée est en main et a été contrôlée ou comptée ici.
- **Observé** : vu sur une photo de la photothèque (date indiquée).
- **Déduit** : établi par un texte ou un calcul.
- **Générique** : habillage plausible, sans preuve locale. Il sera répertorié comme tel dans l'application.

Le nombre entre parenthèses est le compte d'objets dans l'emprise du pilote.

## 1. Impact fort : ce qui fait reconnaître Papeete

| # | Détail | Preuve | Base et consigne |
|---|---|---|---|
| 1 | Silhouette des montagnes derrière la ville | Mesuré | MNT 2013 recalé. Ne pas lisser les crêtes. Sommets calés sur leur point coté |
| 2 | Trait de côte et fond du lagon, sans couture | Mesuré | LiDAR sol, puis MNT côtier corrigé de −1,02 m |
| 3 | Emprise et hauteur des bâtiments (7 972) | Mesuré à 91 % | Règle `source_hauteur` de l'[audit](audit.md) |
| 4 | Niveaux multiples et forme des toits | Mesurable : 9 points/m² | LiDAR sursol. À reconstruire en phase 1 |
| 5 | Bâtiments repères | Mesuré (volumes) ; observé pour 6 d'entre eux | Un par un, voir [`reperes.md`](recherche/reperes.md) |
| 6 | Couleur de l'eau, du platier clair au tombant sombre | Mesuré (profondeur) ; déduit (couleur) | Profondeur LiDAR et absorption de l'eau. Teinte contrôlée sur Sentinel-2 |
| 7 | Couleur des toits | **Manquant** pour la ville ; mesuré sur 30 toits à Hamuta | Gris clair, gris et blanc dominent dans ce petit échantillon. À remplacer dès l'accord de la DAF |
| 8 | Grands arbres en parasol du boulevard Pomare | Mesuré (position, hauteur) ; observé (2019) | Couronnes étalées qui se rejoignent au-dessus de la chaussée. Espèce à confirmer (marumaru cité par la presse) |
| 9 | Arbres de la ville (7 274 dans la BD carto) | Mesuré | Position BD carto, hauteur et largeur LiDAR. Espèce non renseignée |
| 10 | Chaussées et bords de route (1 612 tronçons, 8 442 bords) | Mesuré | Surface construite entre les bords, jamais une largeur forfaitaire |
| 11 | **Câbles aériens et poteaux**, souvent penchés | Observé (2019), avenue du Prince-Hinoi et boucle nord | Position à relever sur photo ; ailleurs, générique. Absents du front de mer |
| 12 | Terre-plein planté au milieu des avenues, herbe sèche | Observé (2019) | Bords mesurés, matière observée |
| 13 | Quais, digue, terre-pleins du port (84 quais, 75 enrochements) | Mesuré, état 2015-2020 | Quai au long cours refait depuis : plans à demander |
| 14 | Ferries de Moorea à quai | Déduit (dimensions publiées) | Aremiti 5 et 6, Tauati, Vaeara'i. Livrées à photographier |
| 15 | Conteneurs et grues de Motu Uta | Générique (positions) ; déduit (grue de 54 m) | Changent chaque jour par nature |
| 16 | Soleil au nord à midi presque toute l'année | Déduit (calcul) | UTC−10, nord de la grille à 0,774° du nord vrai |
| 17 | Cumulus accrochés aux crêtes | Mesuré à Faa'a | Base à **700 m** en médiane (550 à 850 m), donc sous les sommets. Un peu plus de nuages l'après-midi (5,2 huitièmes) que la nuit (4,3) |
| 18 | Air clair | Mesuré à Faa'a | Visibilité de 25 km ou plus la moitié du temps : Moorea (17 km) bien nette |
| 19 | Ligne d'écume sur le récif, coupée aux passes | Déduit | Position du récif au LiDAR |
| 20 | Versants verts, crêtes de fougères plus claires, vallées sombres | Déduit ; teinte sur Sentinel-2 | Étagement dans [`vegetation.md`](recherche/vegetation.md) |

## 2. Impact moyen : ce qui rend la rue crédible

| # | Détail | Preuve | Base et consigne |
|---|---|---|---|
| 21 | Lampadaires du front de mer : fût blanc mouluré, lanterne ancienne, à une ou plusieurs têtes | Observé (2019) | Modèle à construire d'après photo |
| 22 | Lampadaires des avenues : mât gris courbé, dans le terre-plein | Observé (2019) | 23 positions BD carto, 65 dans OSM : la plupart manquent |
| 23 | Marquages blancs : passages piétons, axes, flèches | Observé ; positions OSM (275 passages) | Style métropolitain constaté |
| 24 | Bordures en béton, trottoirs étroits, terre et feuilles | Observé (2019, 2025) | Hauteur à mesurer sur place |
| 25 | Potelets verts le long des trottoirs | Observé (2025) | Tronçon du front de mer nord |
| 26 | Clôtures (3 916), murs (2 230), haies (1 257), soutènements (753) | Mesuré (tracé) ; observé (aspect) | Hauteurs au LiDAR là où c'est possible, sinon génériques |
| 27 | Façades à coursives et balcons blancs, 4 à 6 niveaux | Observé (2019) | Front de mer. Étages comptés sur photo |
| 28 | Galeries couvertes au rez-de-chaussée | Déduit (règlement) | 3 m de profondeur, 3,50 m sur Pomare. Ne les placer que si une photo les confirme |
| 29 | Toits de tôle à deux ou quatre pans, larges débords | Observé ; pente mesurable | Hamuta (2023), Prince-Hinoi (2019) |
| 30 | Panneaux solaires, chauffe-eau, climatiseurs | Observé (2023) | Hamuta. Ailleurs, génériques |
| 31 | Murs de pierre volcanique noire, toits sombres très pentus | Observé (2019) | Maison de la culture |
| 32 | Piscines (436), terrains de sport (58), parkings (99) | Mesuré | BD carto |
| 33 | Cocotiers et palmiers en bord de voie | Observé (2019) | Position BD carto, sans distinction d'espèce |
| 34 | Voiliers et pontons de la marina (41 pontons) | Mesuré (pontons) ; générique (bateaux) | |
| 35 | Feux tricolores (12 dans OSM) | Observé ; incomplet | Compléter sur photo |
| 36 | Abribus (65 arrêts), bancs, corbeilles | Mesuré (arrêts) ; générique (forme) | |
| 37 | Vent et vagues | Mesuré à Faa'a | En journée, 4 à 5 m/s, le plus souvent de nord-est. La nuit, 2 m/s, d'est à sud-est |
| 38 | Saisons du ciel | Mesuré à Faa'a | Plus couvert de novembre à février, plus dégagé de mai à août |
| 39 | Éclairage de nuit | Déduit ; positions manquantes | LED annoncées au centre |
| 40 | Crépuscule court (22 à 24 min), soleil derrière Moorea | Déduit (calcul) | |
| 41 | Enseignes et commerces (2 159 lieux) | Mesuré (nom, position) | Pas de logo sans vérifier les droits |

## 3. Impact faible, ou seulement de très près

| # | Détail | Preuve |
|---|---|---|
| 42 | Usure de l'asphalte, reprises, taches | Observé ; motif générique |
| 43 | Rouille, coulures, mousse sur les murs | Générique |
| 44 | Caniveaux, plaques, grilles | Générique |
| 45 | Feux du port, de nuit (12 positions) | Mesuré (position) ; déduit (rythme) |
| 46 | Bouées de la passe | Déduit |
| 47 | Marée (environ 25 cm) | Déduit : niveau fixe en phase 1 |
| 48 | Tapis de fleurs, racines aériennes | Générique |

## 4. Pièges : ce qu'il ne faut pas faire

- **Pas de giratoire au carrefour de la Présidence** : il a été supprimé en 2026, alors que la BD carto le montre encore 📄.
- Pas de ferry Terevau : retiré du service en avril 2026 📄.
- Pas de jacaranda ni de panneau bilingue sans photo qui le prouve.
- Pas de tôle rouge partout : l'échantillon mesuré est surtout gris et blanc.
- Pas de quartier « précaire » désigné comme tel sans source.
- Pas de galerie, d'étage ou de clocher ajouté parce que « le règlement le permet ».

📄 : lu dans un extrait de presse, à confirmer.

## 5. Date de référence proposée : fin 2026

Les données ont des âges différents : toits et arbres de 2015, contours de 2017, ajouts OSM jusqu'en 2026, photos de 2019 et 2025. Je propose
de viser **fin 2026**, avec un fichier de corrections manuelles datées (démoli, construit, modifié) que l'application saura afficher.
