# Journal

## Phase 1, seconde moitié : l'application, sur le PC (23/12/2026)

**Fait.**
- PC vérifié, Unreal 5.9 et outils C++ installés sur `G:`, données recalculées : résultats identiques à ceux du cloud.
- Projet Unreal (`unreal/`), ses scripts (60 à 63) et le .exe de la phase 1 : `G:\Tahiti3D\ue\phase1\Windows\Tahiti3D.exe`, 1,3 Go.
- Contrôles sur ce .exe, tout Papeete ([`controle_unreal.json`](rapports/controle_unreal.json), [`images_seconde.json`](rapports/images_seconde.json)) :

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
