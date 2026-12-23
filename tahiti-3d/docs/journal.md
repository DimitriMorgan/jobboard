# Journal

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
