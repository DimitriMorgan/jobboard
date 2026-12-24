# Journal

## Phase 2 : le réalisme (commencée le 23/12/2026)

**Accord.** « je veux le rendu le plus réaliste base toi sur tout ce que tu peux recup pour obtenir le meilleur rendu » (23/12/2026).

**Fait au 24/12/2026.** Un premier .exe de la phase 2 : `G:\Tahiti3D\ue\phase2\Windows\Tahiti3D.exe`, 1,6 Go. Mer et lagon, montagnes, nuages, arbres,
rues, port, quais, façades, mobilier, cathédrale, villes voisines, heure du jour et nuit éclairée. Ce qui est mesuré et ce qui est déduit :
[`habillage.md`](habillage.md).

| Contrôle sur ce .exe | Résultat |
|---|---|
| Altitude, 1 000 points | Inchangée : RMSE de 2,8 cm hors parois, 10 cm au pire |
| Clic, 9 181 toits | 9 155 retrouvés, comme en phase 1 |
| Marche, 36 départs | Aucune chute, aucun arrêt sans obstacle |
| Fluidité, 2560 × 1440, RTX 4080 Super, 7 vues de l'application | 106 à 129 images par seconde, 99 % des images en moins de 12 à 19 ms |
| Les 18 vues de `vues.json` | 77 à 178 images par seconde. La nuit dans la rue est la plus lente, avec des à-coups (99 % sous 55 ms) |
| Mémoire de la carte graphique | 5,8 Go, autres programmes compris |

Détail : [`controle_unreal.json`](rapports/controle_unreal.json), [`images_seconde.json`](rapports/images_seconde.json).

**Ce qui se voit encore, du plus au moins visible.**
1. Façades tirées au sort : aucune photo libre pour 97 % des bâtiments. Il faut des photos de rue (Mapillary, ou les tiennes dans `refs/`).
2. Couleur des petits toits trop grise : un pixel du satellite fait 10 m. Il faut la photo aérienne du Pays (message 1 de `mails.md`).
3. Un seul monument modelé, la cathédrale. Le marché, le temple de Paofai ou la mairie ont leur vrai volume et une façade au hasard.
4. Ville de 2015 : les bâtiments plus récents manquent.
5. Feuilles à facettes de tout près, et trop peu d'espèces d'arbres.
6. Herbe plate, sans brins, et motif visible sur les grands terrains.
7. Vues à l'ombre un peu trop bleues (`maisons`).
8. Petites entailles dans la dalle de quelques quais.
9. Rien ne bouge que la mer, les nuages et les arbres : ni passants, ni circulation.
10. À-coups : une image sur cent dépasse 10 à 24 ms le jour, 55 ms la nuit dans la rue. Cause non cherchée.

**Pas fait.** La boucle de fidélité du brief se fait par carrés de 500 m. Ici elle a porté sur 18 vues fixes, réparties sur toute la maquette. Les carrés
restent à passer un par un. Le .exe n'a tourné que sur ce PC.

**Prochaine étape.** Essai du .exe par l'utilisateur, puis la boucle par carrés, en commençant par le centre-ville. Phase 3 sur accord explicite seulement.

**Trouvé en ouvrant la phase.**
- Les points LiDAR ont gardé leur brillance. Tramée à 50 cm, elle montre marquages, places de parking, toits et arbres : une photo grise du sol, sous
  licence ouverte. La végétation y est sombre et la tôle claire, comme à l'œil.
- Photos aériennes du Pays : celle de 2004 (`MOS_IDV_THT_2004_0`, 20 cm) couvre tout le pilote et ne vient pas d'un satellite. La page de la cellule
  Topographie annonce ses mosaïques aériennes gratuites et ses données en CC BY 4.0, mais aucun téléchargement n'existe, et l'arrêté cité (501 CM de 2018) a été
  remplacé en 2024 (275 CM, texte non lu). À demander : message 1 de `mails.md`.
- La couche du WMTS Te Fenua s'intitule « Images satellites » : elle reste exclue.

**Décisions.** (architecture revue avant de commencer)
| Sujet | Choix | Pourquoi |
|---|---|---|
| Géométrie mesurée | Inchangée | Les contrôles de la phase 1 restent valables tels quels |
| Sol | Trois textures de 8192² : couleur, classes, distance au bord de chaussée, plus des matières de détail de près | 4 096 m à 50 cm tiennent dans une texture ordinaire |
| Couleur du sol | Sentinel-2 démêlé matière par matière, détail redonné par la brillance laser | Tout est mesuré, rien n'est peint à la main |
| Arbres | Position, hauteur et couronne au LiDAR ; modèles Poly Haven (CC0) et cocotier fait par script | Aucune espèce n'est relevée : la forme suit une règle, marquée comme telle |
| Façades | Matière qui dessine baies et étages, pas de géométrie | 97 % des façades sont inconnues : tout doit pouvoir s'effacer en vue Provenance |
| Mer | Matière d'eau maison sur le vrai fond, pas le plugin Water | Le plugin est expérimental et creuse un Landscape |
| Import | Étapes indépendantes de quelques minutes | L'import complet dure 26 minutes |
| Montagnes | Ombres de la photo satellite retirées avec la vraie position du soleil ce jour-là | Sinon elles restent en place quand le soleil tourne |
| Villes voisines | Décor léger : vrais contours et vraies gouttières (BD carto), toits à pans déduits, arbres semés selon la verdure du satellite | Une photo plate au bord de la maquette cassait toutes les vues larges. Ce n'est pas la phase 3 : ni contrôle de précision, ni rues, ni clic |
| Quais et enrochements | Murs et blocs posés sur les tracés de la BD carto | Le relief seul donnait des berges en bosses |
| Rendu | Contraste, saturation et balance des blancs d'un appareil photo, selon l'heure | Les couleurs mesurées paraissaient ternes à côté des photos |
| Port | Conteneurs, grues et mâts posés là où le laser les a vus en 2015 | Le relevé les montre un par un |
| Cathédrale | Modelée à la main sur les points laser | La reconstruction automatique perd le clocher |
| Nuit | Éclairement calculé d'avance, une valeur par mètre, lu par toutes les matières | 3 700 vraies lampes coûteraient trop cher |

**Essais ratés, et ce qu'ils ont appris.**
- Vues grises, sans nuages : prises avant que l'éditeur ait compilé ses matières. Il attend maintenant.
- Murs rouges au crépuscule : le soleil couché les éclairait par en dessous. Il ne touche plus la scène sous l'horizon.
- Nuages : premiers réglages trop denses, donc granuleux, et leur ombre éteignait toute la ville. Puis en boîtes, parce que leur coupe était la même du
  bas en haut : le cœur de chaque bulle monte maintenant plus haut que ses bords. Mis au point hors d'Unreal, en quelques secondes par essai.
- Verdure et arbres : première courbe fausse (64 % d'arbres sur du sol nu). Un feuillage renvoie plus d'échos laser qu'un sol nu, et exiger une couverture
  serrée ne gardait que des arbres.
- Forêt émeraude : 0,44 à 0,52 de rouge pour 1 de vert dans nos images, 0,67 à 0,83 sur trois photos libres. Les réflectances du satellite et des modèles
  d'arbres étaient justes, mais un appareil photo a des bandes larges. Corrigé dans les matières, sans toucher aux gris ni aux terres : 0,65 à 0,74 après correction.
- Crépuscule violet : corriger la couleur de toute l'image verdissait les fenêtres. La correction porte maintenant sur l'atmosphère seule.
- Quais en dents de scie : le tracé de la BD carto passe jusqu'à 4 m à côté du vrai bord. Le mur suit maintenant la marche vue par le laser.
- Pelouses quadrillées : les matières de détail gardaient de grandes taches qui se répétaient. Elles sont filtrées.
- Conteneurs classés en arbres : même hauteur, même brouillage du laser. Une hauteur multiple de 2,59 ou 2,90 m et un dessus plat les distinguent.
- Couper le script qui pilote l'éditeur laisse celui-ci tourner sans sortie. Il s'est figé et a gardé les fichiers du projet ouverts, même arrêté de
  force. D'où `TAHITI_PROJET`, qui permet de travailler sur une copie. Débloqué le lendemain, le travail est revenu dans `unreal/`. Ne plus mettre de délai
  autour de ces commandes.

## Phase 1, seconde moitié : l'application, sur le PC (23/12/2026)

**Fait.**
- PC vérifié, Unreal 5.9 et outils C++ installés sur `G:`, données recalculées : résultats identiques à ceux du cloud.
- Projet Unreal (`unreal/`), ses scripts (60 à 63) et le .exe de la phase 1 : `G:\Tahiti3D\ue\phase1\Windows\Tahiti3D.exe`, 1,3 Go.
- Contrôles sur ce .exe, tout Papeete (les rapports liés ont depuis été remplacés par ceux de la phase 2) :

| Contrôle | Résultat |
|---|---|
| Altitude, 1 000 points | Unreal n'ajoute rien de mesurable. RMSE de 2,8 cm avec le relief d'origine, 10 cm au pire hors parois |
| Clic, 9 181 toits | 9 155 retrouvés. Pour 25 des 26 autres, la BD carto dessine deux bâtiments l'un sur l'autre |
| Marche, 36 départs avec un saut | Aucune chute, aucun arrêt sans obstacle |
| Fluidité, 2560 × 1440, RTX 4080 Super | 184 à 209 images par seconde selon la vue, 99 % des images en moins de 8,2 ms |

- Test du terrain sur 1 km², dans l'éditeur, 10 000 rayons verticaux : Unreal n'ajoute aucune erreur mesurable (moins de 0,001 cm).
  Écart total au relief d'origine : 2,8 cm de RMSE hors parois, soit la simplification du maillage déjà publiée. Aucun trou, coutures comprises.
  Axes est et nord dans le bon sens.

**Consigne de l'utilisateur.** Le clic ne sert que si l'on sait ce qu'est le bâtiment, ou à quoi il sert. Il remplace la fiche prévue par le brief
(altitude, hauteur, source).

**Décisions.**
| Sujet | Choix | Pourquoi |
|---|---|---|
| Moteur | Unreal 5.9, au lieu de la 5.8 | C'est elle qui a été installée. DLSS et Cesium, raisons d'attendre, ne servent pas en phase 1 |
| Terrain | Tuiles de maillage Nanite, retenues | Exactes. Le Landscape n'a pas été essayé en comparaison |
| World Partition | Pas utilisé | 4 km de côté tiennent en mémoire. À revoir pour l'île entière |
| Nom et usage | BD carto seule : 1 068 bâtiments sur 9 131, plus 16 d'OpenStreetMap | Source officielle, rattachée au bâtiment |
| Commerces d'Overture (2 253) | Écartés | 43 % à moins de 15 m du bon endroit, 70 % pour les plus sûrs |
| Eau et couleur des murs | Provisoires, génériques | Rien de mesuré n'est encore branché. Dit dans le panneau « Sources » pour les murs |

**Essais ratés, et ce qu'ils ont appris.**
- Réglages posés un par un à l'import : Unreal reconstruisait chaque tuile plusieurs fois, champ de distance compris (10 à 20 s). Tout se pose
  maintenant d'un coup.
- Vider `/Game/Tahiti` depuis l'éditeur : il recharge et recompile tout avant de supprimer. Le dossier est effacé avant de le lancer.
- Rayons tirés juste après l'ouverture de la carte : aucun ne touche, les maillages se préparent en arrière-plan.
- Premier contrôle dans l'éditeur arrêté au bout de 15 minutes : il compilait encore ses shaders. Il se fait désormais sur le .exe.
- Sol presque blanc dans le premier .exe : sa texture était l'aperçu web, éclairci pour l'écran, alors qu'Unreal ajoute son propre soleil. Elle vient
  maintenant de la lumière réfléchie mesurée par Sentinel-2, sans retouche.
- Marches de quelques mètres sans bâtiment devant : le départ tiré au hasard tombait dans le port, le marcheur partait du quai et s'arrêtait au bord.
  Le contrôle note désormais ce qui arrête chaque marche.
- Photo du sol absente du premier .exe complet : l'import s'était arrêté sur la mer avant de l'enregistrer, et Unreal la remplace alors en silence par
  une image par défaut. Elle est maintenant enregistrée dès son import, et l'import échoue si elle manque.
- Marcheur figé après la moindre chute ou un saut : `DefaultLandMovementMode` à « aucun » s'applique à chaque atterrissage. Vu grâce aux arrêts
  « inconnu » du contrôle, dont chaque marche comprend désormais un saut.
- Rejeter tout toit dont un pan touche le sol : la règle aurait effacé celui de la Présidence et du Haut-Commissariat. Abandonnée.

- Lumière : exposition automatique trop forte, murs brûlés ; un cran en dessous, on aurait dit le soir. Réglage retenu : −0,35. La brume ajoutée à
  l'atmosphère simulée effaçait Moorea : retirée.

**Défauts connus.**
- Six petits bâtiments sans nom ont un toit reconstruit qui plonge dans le sol sur plus d'un quart de leur surface (BD56818, BD73262, BD98265,
  BD81289, BD123268, BD73415).
- 144 toits (1,6 %) passent sous le terrain en leur milieu, dont 118 à toit plat supposé, tiré de la BD carto. Le clic les reconnaît quand même.
- Bords de quai encore un peu dentelés vus de près. Sol flou de près : pixels de 10 m. Ombres très foncées dans les rues.
- Essayé sur ce seul PC.

**Prochaine étape.** Essai du .exe par l'utilisateur. Phase 2 sur son accord explicite seulement.

## Phase 1, première moitié : les données (23/12/2026)

**Feu vert** donné par l'utilisateur le 23/12/2026. Portée de cette session : tout ce qui se fait sans le PC.

**Fait.**
- Relief et fonds marins assemblés sans trou ni couture, puis maillés : 6,4 millions de triangles pour le pilote, 5,5 pour l'horizon.
- 9 203 bâtiments en volume, avec leur hauteur et sa provenance, et la table lue au clic.
- Précision mesurée : [`precision.md`](precision.md).
- Aperçu dans un navigateur (`apercu/`, `scripts/50_apercu_web.py`) : vol, marche, clic, provenance. Hors brief, ajouté pour juger
  la maquette avant Unreal. Il valide aussi la recherche au clic.

**Décisions.**
| Sujet | Choix | Pourquoi |
|---|---|---|
| Relief 2013 | Corrigé par 80 % des points cotés | RMSE de 1,07 à 0,89 m dans le pilote, sur les 20 % réservés |
| Puits du LiDAR 2015 | Retirés par comparaison avec le 2013 | Creux de 30 à 80 m, fausses tours de 57 m |
| Toits | `roofer`, détail LoD 2.2 | Erreur médiane de 0,28 m |
| Toit laser douteux (1 à 3 m d'erreur) | Gardé seulement si le contour le confirme à 3 m près | Écarte les arbres, garde la cathédrale |
| Hauteur affichée | Celle sous laquelle se trouvent 90 % du toit | Un mât faisait annoncer 33 m pour un magasin de 6 m |
| Toits versionnés dans `calculs/` | 6 Mo | Évite Docker sur le PC |
| Code Unreal | Pas écrit ici | Rien ne peut être compilé ni testé sans le PC |

**Essais ratés, et ce qu'ils ont appris.**
- Seuil d'erreur de 2 m sur les toits : il remplaçait la cathédrale par une boîte de 9,9 m. Vu en contrôlant les repères un par un.
- Couper les pans prolongés à la hauteur annoncée par roofer : la flèche du temple Siloama disparaissait. La limite vient maintenant
  des points laser eux-mêmes.
- Corriger Moorea avec les points cotés : abandonné, ce sont les points qui sont douteux.
- Bords de quai repris par la seule grille de 1 m : dents de scie. Redressés sur le tracé de la BD carto.

**Reste ouvert.**
- Clocher de la cathédrale et autres pointes : à modéliser à la main.
- Le test « tuiles de maillage contre Landscape » sur 1 km² n'est pas fait : il demande Unreal.
- Orientation des axes à l'import glTF : à contrôler sur trois points connus.

**Prochaine étape, sur le PC.** Lancer `scripts/verifier-pc.ps1`, installer Unreal sur `G:` (voir `installation.md`), produire les
données (README), puis : .exe vide, import du terrain sur 1 km², reste du terrain, bâtiments, caméra et marche, clic, premier .exe.


## 2026-12-23 : phase 0, deux points ouverts refermés

Feu vert pour la phase 1 : **« pas encore »** (réponse de l'utilisateur). Travail limité à ce qui restait ouvert dans l'audit.
- **Fond marin :** le décalage de 1,02 m vient du MNT côtier, pas du relief du Pays. Vérifié sur les points LiDAR bruts
  (`scripts/12_audit_fond_marin.py`). La correction prévue est donc la bonne.
- **Tetuna'e :** OSM semble avoir placé ce nom sur l'hémicycle. L'immeuble serait celui d'en face, « CCISM/Assemblée PF ».
- **Images Commons :** toujours refusées depuis le cloud (attente de 600 s demandée). À faire depuis le PC.
- **PC :** aucun ordinateur connecté à la session, diagnostic toujours attendu.

## 2026-12-22 : phase 0 terminée, en attente du feu vert

**Contexte réel.** La session tourne dans un conteneur Linux dans le cloud, sans accès au PC Windows ni à Unreal, et sur le dépôt
`jobboard`. Le brief prévoyait l'inverse. Conséquences :
- le projet vit dans `tahiti-3d/`, isolé du jobboard, à extraire vers son propre dépôt privé ;
- l'état du PC ne peut pas être constaté d'ici : `scripts/verifier-pc.ps1` le relève ;
- le moteur, les plugins et les 60 images par seconde n'ont pas pu être testés.

**Consignes ajoutées par l'utilisateur.**
- Chercher au-delà du brief, ne rien exclure, il s'occupe des licences.
- Google : pas d'aspiration en masse, le strict nécessaire. Appliqué comme affichage direct seulement (voir `sources.md`, section 7).
- Stockage : tout sur `G:`.

**Décisions.**
| Sujet | Choix | Pourquoi |
|---|---|---|
| Terrain | LiDAR 2015, complété par le 2013 recalé, fondu au raccord | Mesuré : RMSE de 1,39 m hors LiDAR, meilleur que la reconstruction par courbes de niveau |
| Hauteurs | Toit LiDAR s'il est net, sinon médiane du Z du contour, sinon estimation marquée | 90,5 % des contours à moins de 1 m de la gouttière |
| Moteur | Unreal 5.8, réévaluation de la 5.9 en fin de phase 1 | 5.9 sortie il y a 12 jours, plugins pas prêts |
| Terrain dans Unreal | Tuiles de maillage Nanite par script ; Landscape en plan B | À départager sur 1 km² au début de la phase 1 |
| Repère | Plan EPSG:3297 avec GeoReferencing, pas Cesium | Erreur de courbure négligeable à l'échelle de l'île, données locales, pas de service en ligne |
| Bâtiments | Un maillage par tuile de 200 m, attributs dans une table lue au clic | 75 000 objets séparés seraient trop lourds |
| Date de référence | Fin 2026, avec corrections manuelles datées | Les données vont de 2015 à 2026 |

**Essais ratés, et ce qu'ils ont appris.**
- Recalage horizontal sorti avec le signe inversé : vu grâce à un jeu de test à vérité connue.
- Points cotés « LIDAR » utilisés comme contrôle : précision parfaite et fausse, ils viennent du même LiDAR. Exclus.
- Reconstruire le relief par courbes de niveau et talus : moins bon que le MNT 2013 recalé.
- LiDAR pris comme vérité pour tous les toits : dans 283 cas sur 343 de gros désaccord, il voyait un arbre. D'où le critère de rugosité.
- KartaView (certificat invalide), Overpass et Geofabrik (connexion coupée) : abandonnés, OSM récupéré par Overture.
- Wikimedia Commons : débit bridé sur l'adresse partagée du cloud. L'index est fait, les images se téléchargeront depuis le PC.

**Reste ouvert.**
- Couleurs de la ville : dépend de la réponse de la DAF.
- Intérieur de la ville : 96 % des bâtiments sans photo libre.
- Terminal Te Anuanua et quai au long cours : absents de toutes les bases.
- Immeuble Tetuna'e : très probablement en face de l'hémicycle, à confirmer par une photo (voir ci-dessus).
- Origine du décalage du MNT côtier SHOM : erreur localisée et corrigeable, cause à demander au SHOM (message 7 de `mails.md`).
- `roofer` (reconstruction des toits) : pas encore testé.

**Prochaine étape.** Attendre le feu vert, le diagnostic du PC et le choix du dépôt. Puis phase 1, dans l'ordre : test du terrain sur 1 km²,
terrain et fond marin du pilote, bâtiments, caméra et clic, premier .exe.
