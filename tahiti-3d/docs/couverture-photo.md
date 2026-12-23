# Couverture photo du pilote

Page produite par `python scripts/40_photos.py couverture`. La partie chiffrée est réécrite à chaque passage.
Chaque photo est décrite dans [`refs/index.csv`](../refs/index.csv) ; les images sont dans `refs/auto/`, hors Git.

![Carte de couverture](rapports/couverture-photo.png)

## Chiffres
<!-- chiffres -->
- **304 bâtiments sur 7972** (3.8 %) sont visibles depuis au moins une photo de rue libre, à moins de 40 m et sans autre bâtiment devant.
- **40 carrés de 500 m sur 56** contenant des bâtiments n'ont aucune photo.
- 933 photos de rue Panoramax dans le pilote, 189 photos Wikimedia Commons, dont 99 localisées.
- Utilisables en texture (domaine public, CC0, CC BY) : 107. Toutes les photos de rue sont en CC BY-SA 4.0 : référence visuelle.

### Par carré de 500 m

Coin sud-ouest du carré en EPSG:3297. Lecture : photos trouvées, puis bâtiments vus / bâtiments présents.

| N \ E | 225500 | 226000 | 226500 | 227000 | 227500 | 228000 | 228500 | 229000 |
|---|---|---|---|---|---|---|---|---|
| **8060500** | – | – | 0 ph., 0/1 | – | – | 0 ph., 0/12 | 0 ph., 0/16 | – |
| **8060000** | – | 0 ph., 0/2 | 0 ph., 0/42 | 0 ph., 0/39 | 0 ph., 0/114 | 37 ph., 15/335 | 0 ph., 0/296 | 50 ph., 11/88 |
| **8059500** | 0 ph., 0/7 | 0 ph., 0/50 | 0 ph., 0/101 | 18 ph., 6/129 | 44 ph., 36/484 | 107 ph., 55/320 | 135 ph., 40/279 | 25 ph., 8/125 |
| **8059000** | 7 ph., 0/3 | 0 ph., 0/40 | 19 ph., 0/2 | 123 ph., 19/53 | 98 ph., 45/307 | 0 ph., 3/270 | 0 ph., 0/301 | 0 ph., 0/153 |
| **8058500** | – | – | 75 ph., 18/43 | 93 ph., 13/119 | 0 ph., 0/253 | 0 ph., 0/285 | 0 ph., 0/215 | 0 ph., 0/132 |
| **8058000** | 45 ph., 10/62 | 74 ph., 18/175 | 30 ph., 7/291 | 0 ph., 0/246 | 0 ph., 0/173 | 0 ph., 0/211 | 0 ph., 0/199 | 0 ph., 0/152 |
| **8057500** | 0 ph., 0/105 | 0 ph., 0/282 | 0 ph., 0/336 | 0 ph., 0/201 | 0 ph., 0/130 | 0 ph., 0/126 | 0 ph., 0/89 | 0 ph., 0/137 |
| **8057000** | 0 ph., 0/51 | 0 ph., 0/122 | 0 ph., 0/127 | 0 ph., 0/47 | 0 ph., 0/31 | 0 ph., 0/41 | 0 ph., 0/14 | 0 ph., 0/8 |

### Par bâtiment repère

| Repère | Photos de rue | La plus proche (m) | Vu depuis | Commons à moins de 60 m | Années |
|---|---|---|---|---|---|
| Cathédrale | 0 | – | – | 5 | – |
| Marché | 8 | 75 | O | 8 | 2019 |
| Mairie | 0 | – | – | 1 | – |
| Gare maritime | 0 | – | – | 3 | – |
| Centre Vaima | 25 | 34 | N O | 15 | 2019 |
| Présidence | 0 | – | – | 0 | – |
| Assemblée (hémicycle) | 0 | – | – | 1 | – |
| Immeuble Tetuna'e (probable) | 0 | – | – | 0 | – |
| Haut-commissariat | 0 | – | – | 0 | – |
| Temple de Paofai (Siloama) | 31 | 29 | N O | 0 | 2019 |
| Maison de la culture | 12 | 11 | E S | 2 | 2019 |
| Grand Théâtre | 33 | 8 | E S O | 2 | 2019 |
| Poste | 33 | 23 | N O | 5 | 2019 |
| Temple Kanti | 0 | – | – | 0 | – |
| Temple mormon | 0 | – | – | 0 | – |
| Polyclinique Paofai | 40 | 22 | N E O | 3 | 2019 |
| Phares et balises (Motu Uta) | 0 | – | – | 0 | – |
<!-- /chiffres -->

**Limites du calcul.** La visibilité est calculée en plan : un arbre, un mur ou un camion devant la façade
n'est pas détecté. Le nombre réel de façades exploitables est donc plus bas. Une photo Commons « à moins de
60 m » ne montre pas forcément le repère, car sa direction de prise de vue est rarement connue.

## Ce qui est couvert, ce qui ne l'est pas

- **Couvert :** le front de mer (boulevard Pomare), l'avenue du Prince-Hinoi vers Pirae, une boucle plus au
  nord, et l'arrivée en ferry. Panoramas à 360° d'octobre 2019 vers 17 h 20, soleil bas, plus une série de
  photos de janvier 2025.
- **Vide :** tout l'intérieur du centre-ville (cathédrale, mairie, rue Colette, quartier du Commerce), Mamao,
  Paofai côté montagne, Tipaerui, Sainte-Amélie, Titioro, Motu Uta.
- **Hors pilote :** 22 172 photos Panoramax sur Tahiti et Moorea. Le tour de Tahiti Nui est complet ; la presqu'île
  n'a rien.
- **Pas encore interrogés :** Mapillary (clé gratuite à créer, voir [installation.md](installation.md)) et Flickr
  (clé réservée aux comptes payants). KartaView est inaccessible : son certificat de sécurité est invalide.

## Prises de vue à demander

Consignes communes :
- une vue de face par façade, une par angle, puis les détails ; ciel couvert de préférence (pas d'ombres dures) ;
- GPS activé, fichiers d'origine non recadrés ;
- **une mesure réelle par façade** : télémètre laser, ou objet de taille connue au pied du mur ;
- tôt le matin ou le dimanche, pour limiter passants et véhicules ;
- accord écrit de l'auteur : CC BY 4.0, ou cession pour le projet.

### 1. Le plus rentable : une marche avec une caméra 360°

Une caméra 360° (GoPro Max, Insta360) portée à pied ou à vélo, une photo tous les 5 m environ, GPS actif.
Deux heures couvrent une dizaine de kilomètres, soit plus que toutes les photos libres existantes.

| Ordre | Parcours | Pourquoi |
|---|---|---|
| 1 | Quadrilatère Pomare, Paul-Gauguin, Maréchal-Foch, Général-de-Gaulle, avec toutes les rues autour du marché et de la cathédrale | Aucun panorama à l'intérieur du centre |
| 2 | Avenue Pouvana'a a Oopa : Présidence, Assemblée, Haut-commissariat, depuis la voie publique | Trois repères sans photo de rue |
| 3 | Gare maritime, quai au long cours et place Vai'ete | Chantiers récents, absents des données de 2015 à 2020 |
| 4 | Rue du Commandant-Destremeau, cours de l'Union-Sacrée, Mamao | Forte densité, aucune photo |
| 5 | Taunoa, Titioro, Tipaerui, Sainte-Amélie | Habitat courant : couleurs, clôtures, poteaux |

### 2. Bâtiments repères

| Bâtiment | Ce qui manque | Photos à demander | Nombre |
|---|---|---|---|
| Cathédrale | Façades, clocher, portail | Tour complet ; clocher au téléobjectif ; portail, vitraux | 40 |
| Marché | Façades actuelles | Une façade par rue ; 4 angles ; charpente vue de l'intérieur ; entrées | 40 |
| Mairie | Façades arrière, état après travaux | 4 façades ; jardin ; balcons, tuiles, lanterneau | 35 |
| Gare maritime | Façades ville et quai | Façade ville ; façade quai ; pignons ; vue depuis un ferry à l'approche | 45 |
| Centre Vaima | Côtés sud et est, patios | 4 façades ; 4 angles ; plaza ; chaque patio et escalier | 60 |
| **Terminal de croisière Te Anuanua** | **Tout : absent de la BD carto, d'OSM et du LiDAR** | 4 façades ; toit depuis un navire ou un point haut ; longueur et hauteur mesurées | 30 |
| Présidence, Haut-commissariat | Façades | Depuis la voie publique seulement, sans filmer les accès gardés | 12 chacun |
| Assemblée (hémicycle), et immeuble Tetuna'e | Confirmer que Tetuna'e est l'immeuble d'en face, rue du Docteur-Cassiau : photographier l'enseigne | Façades publiques ; 4 angles de chacun ; toit conique de l'hémicycle | 25 |
| Temple de Paofai | Côtés est et sud | Le nord-ouest est déjà bien couvert | 15 |
| Maison de la culture, Grand Théâtre | Façade côté lagon | 4 côtés | 20 |
| Front de mer | Vue d'ensemble | Panorama continu depuis un bateau ou une digue, à trois heures différentes | 3 panoramas |

### 3. Détails qui se répètent partout

Un exemplaire bien photographié sert des centaines de fois : 10 photos chacun, avec une règle ou un mètre visible.
- lampadaires (deux modèles déjà repérés sur le front de mer), poteaux et câbles, coffrets ;
- bordures, caniveaux, plaques, revêtements de trottoir, passages piétons ;
- clôtures, murets, portails ; abribus, panneaux, plaques de rue ;
- toits de tôle depuis un immeuble voisin, avec accord : teintes, ondes, rouille, chauffe-eau.
