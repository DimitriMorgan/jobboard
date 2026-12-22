# Photothèque Tahiti : sources, licences, couverture

Recherche du 22 décembre 2026. Aucun fichier image téléchargé, aucun message envoyé.

## 0. À lire d'abord : ce qui a pu être lu, et ce qui ne l'a pas été

La politique réseau de la session bloque `commons.wikimedia.org`, `www.flickr.com` et `www.mapillary.com` (échec de résolution constaté) ; elle n'autorise que les dépôts de paquets et de code. Je n'ai pas insisté sur les autres sites. Trois niveaux de preuve sont donc distingués :

| Marque | Sens |
|---|---|
| **[L]** | Lu directement à la source : texte de licence, documentation ou code officiels hébergés sur GitHub/GitLab |
| **[E]** | Extrait d'une page rapporté et résumé par le moteur de recherche ; la page elle-même n'a pas été ouverte |
| **[C]** | Connaissance générale, non vérifiée pendant cette recherche |

**Conséquence : aucune photo n'est validée.** La consigne est de ne retenir une photo que si sa licence a été lue sur la page d'origine ; ce n'était possible pour aucune. `photos-index.csv` ne contient donc que l'en-tête. Les candidates repérées sont en section 5, à vérifier d'un coup par l'API de Commons (requête en 5.3).

## 1. Conclusions utiles au projet

1. **Les photos libres serviront surtout de référence visuelle, peu de textures.** Commons est la seule réserve confirmée pour Papeete (environ 150 fichiers dans la catégorie principale [E]), souvent anciens (2004 à 2020), dispersés, et en majorité CC BY-SA.
2. **La couverture de rue Mapillary, Panoramax et KartaView à Papeete est inconnue.** Aucune source trouvée ne l'affirme ni ne l'exclut. C'est la première chose à mesurer une fois le réseau ouvert (section 6) : le reste du plan photo en dépend.
3. **CC BY-SA ne contamine pas automatiquement tout le .exe**, mais une texture retouchée à partir d'une photo BY-SA doit elle-même être publiée en BY-SA, sans verrou technique. Il faut l'isoler dès le départ (section 3).
4. **Flickr : créer une clé API est réservé aux comptes Pro (payants)** [E, page d'aide officielle]. À ne payer que si les autres sources ne suffisent pas.
5. **Deux contacts locaux pèsent plus que toutes les API :** la cellule topographie de la DAF (environ 30 000 clichés aériens archivés, la plupart numérisés [E]) et Tahiti 360 (toutes les rues de Papeete et de Pirae photographiées à 360° [E]).

## 2. Sources et API

### 2.1 Tableau de décision

| Source | Clé | Position / cap | Licence | Verdict |
|---|---|---|---|---|
| Mapillary | Gratuite, compte requis | Oui / oui | CC BY-SA | **À interroger en premier** |
| Panoramax | Aucune en lecture | Oui / oui | Selon l'instance | **À interroger en premier** |
| KartaView | Aucune constatée | Oui / oui | CC BY-SA 4.0 [E] | À interroger, faible coût |
| Wikimedia Commons | Aucune | Parfois / rarement | Par fichier | **Source principale confirmée** |
| Openverse | Gratuite, conseillée | Non | Par œuvre | Complément, atteint Flickr sans compte Pro |
| Flickr | Compte Pro payant | Souvent / non | Par photo | En réserve |
| iNaturalist | Aucune | Oui / non | Par photo, CC BY-NC par défaut | Végétation, en filtrant la licence |
| NASA/ISS | À confirmer | Oui (scène) / partiel | Crédit NASA | Vues d'ensemble de l'île seulement |
| Europeana | Gratuite | Rare / non | Par objet | Historique, faible priorité |
| Gallica | Aucune | Non | Non commercial gratuit, commercial payant [E] | Historique, référence seulement |
| ANOM | Aucune trouvée | Non | Non trouvée | Historique, à écrire si besoin |
| IGN Remonter le temps | Non vérifié | Oui (emprise) | Non vérifiée | Aucune preuve de couverture de Tahiti |
| Tahiti Heritage | Pas d'API trouvée | Non | Non trouvée | À considérer comme protégé |
| Geograph | – | – | – | Écarté : projet centré sur les îles Britanniques [C] |

### 2.2 Mapillary
- **Hôtes :** `graph.mapillary.com`, `tiles.mapillary.com` [L]. Les images viennent d'URL temporaires sur un autre domaine : `*.fbcdn.net`, à noms variables [C]. **Point bloquant probable :** une liste d'hôtes exacts ne suffira pas, il faudra un joker, ou lancer cette collecte depuis le PC Windows.
- **Points d'accès [L] :**
  - `GET https://graph.mapillary.com/images?bbox=ouest,sud,est,nord&fields=...`
  - `GET https://graph.mapillary.com/{image_id}?fields=...`
  - tuiles de couverture : `https://tiles.mapillary.com/maps/vtp/mly1_public/2/{z}/{x}/{y}?access_token=...`
- **Champs [L] :** `captured_at`, `geometry`, `computed_geometry`, `compass_angle`, `computed_compass_angle`, `computed_rotation`, `camera_type`, `camera_parameters`, `altitude`, `creator`, `make`, `model`, `sequence`, `width`, `height`, `quality_score`, `thumb_256_url` à `thumb_original_url`. Aussi `sfm_cluster` (nuage de points) et `mesh` : potentiellement précieux pour les façades, licence à éclaircir.
- **Limites [E, doc officielle] :** 60 000 requêtes/min par application pour les entités, 10 000/min pour la recherche, 50 000/jour pour les tuiles. Depuis le 16 janvier 2026, les `bbox` doivent être « smaller than 0.01 degrees square ». L'expression est ambiguë : des mailles d'au plus 0,01° × 0,01° sont sûres dans les deux lectures, soit **12 mailles pour l'emprise pilote**.
- **Clé, pas à pas [C, à confirmer à l'écran] :** créer un compte sur mapillary.com ; ouvrir `mapillary.com/dashboard/developers` ; « Register application » (nom, description, site, droit de lecture) ; copier le « Client token ». Les anciennes clés v3 ne marchent pas [E].
- **Licence [E, conditions d'utilisation] :** contenu des utilisateurs en CC BY-SA sauf indication contraire ; certains jeux de données sont en CC BY-NC-SA. Passage à la version 4.0 annoncé en avril 2014.
- Visages et plaques floutés à la source [C] ; à recontrôler malgré tout (règle 5 du brief).

### 2.3 Panoramax
- **Hôtes :** `api.panoramax.xyz` (métacatalogue) [L] ; les images sont servies par les instances, dont `panoramax.openstreetmap.fr` et `panoramax.ign.fr` [L pour les noms]. Relever les hôtes exacts dans les liens `assets` de la première réponse.
- **Clé :** aucune en lecture. Un jeton ne sert qu'aux routes protégées [L].
- **Recherche [L, code du métacatalogue] :** `GET https://api.panoramax.xyz/api/search`
  - `bbox=ouest,sud,est,nord`, `limit` (10 par défaut), `datetime`, `sortby=ts`
  - **`place_position=lon,lat` + `place_distance=min-max` (mètres, 3-15 par défaut) + `place_fov_tolerance` (2 à 180°, 30 par défaut) : renvoie les photos à 360° ou *orientées vers* un point donné.** Idéal pour chaque bâtiment repère.
  - Je n'ai pas vu de pagination pour cette route : découper en petites mailles et comparer le nombre reçu à `limit`.
- **Tuiles [L] :** `https://api.panoramax.xyz/api/map/{z}/{x}/{y}.mvt`. La couche `pictures` (zoom ≥ 15) donne `id`, `ts`, `heading`, `type`, `model`, `gps_accuracy`, `h_pixel_density`. La couche `grid` (zoom < 7) donne `nb_pictures` : **une seule tuile suffit pour savoir s'il existe quelque chose en Polynésie.**
- **Licence :**
  - instance OSM France : CC BY-SA 4.0 ; motion d'AG du 30 juin 2023 autorisant en plus les données dérivées *non photographiques* sous Licence Ouverte 2.0, CC BY 4.0 ou ODbL 1.0 [E]. Mesurer une façade est couvert, en tirer une texture non : elle reste BY-SA.
  - instance IGN : Licence Ouverte Etalab 2.0 [E].
  - autres instances : libre choix. Lire l'identifiant SPDX : `configuration.license.id`, via `https://api.panoramax.xyz/api/instances` [L].
- **Crédit demandé :** auteur, Panoramax et lien vers la photo [L].
- **Débit :** aucune limite publiée trouvée. Rester à 1 requête/s.

### 2.4 KartaView (ex-OpenStreetCam)
- **Hôtes [L, code de l'éditeur iD] :** `kartaview.org`, et `storageN.openstreetcam.org` pour les images (N variable).
- **Accès [L] :** `POST https://kartaview.org/1.0/list/nearby-photos/`, corps `ipp=1000&page=1&bbTopLeft=lat,lon&bbBottomRight=lat,lon`. iD n'envoie aucune clé.
- **Champs [L] :** `id`, `lat`, `lng`, `heading`, `shot_date` ou `date_added`, `username`, `name` (chemin de l'image), `sequence_id`, `sequence_index`.
- **Licence :** CC BY-SA 4.0 [E]. **Incertain :** limites de débit et état du service en 2026 ; aucune annonce de fermeture trouvée.

### 2.5 Wikimedia Commons
- **Hôtes :** `commons.wikimedia.org`, `upload.wikimedia.org` [C].
- **Accès :** `https://commons.wikimedia.org/w/api.php` avec `list=categorymembers`, `list=geosearch` (rayon maximal 10 km [C]), `prop=imageinfo&iiprop=url|user|size|extmetadata`, `prop=coordinates`.
- **Champs [C] :** `Artist`, `LicenseShortName`, `LicenseUrl`, `UsageTerms`, `DateTimeOriginal`, `GPSLatitude`, `GPSLongitude`. Le cap se trouve parfois dans le modèle `{{Location}}` ou l'EXIF.
- **Clé :** aucune. **User-Agent descriptif obligatoire** [E] ; utiliser un nom générique avec l'URL du projet, pas une adresse personnelle sans l'accord de l'utilisateur.
- **Limites [E] :** nouvelles limites appliquées par étapes de mars à fin mai 2026, plus hautes pour les requêtes authentifiées. Chiffres non lus : `mediawiki.org/wiki/Wikimedia_APIs/Rate_limits`. Rester en série, à 1 requête/s.

### 2.6 Flickr
- **Hôtes [C] :** `api.flickr.com`, `live.staticflickr.com`, `www.flickr.com`.
- **Clé [E, flickrhelp.com] :** « the ability to request API keys is available exclusively to Pro subscribers ». Sort des anciennes clés de comptes gratuits : non établi.
- **Procédure [E] :** compte Pro ; App Garden, page « API Keys » ; formulaire **non commercial** ou commercial (examiné, autorisation préalable, frais possibles). Tarif Pro : non vérifié.
- **Appel [C] :** `flickr.photos.search` avec `bbox`, `has_geo=1`, `license`, `extras=geo,license,owner_name,date_taken,url_o`. Pas de cap.
- **Limites :** 3 600 requêtes/h, chiffre d'un catalogue tiers, non confirmé par Flickr [E].
- **Point à lever :** le guide développeur parle d'un cache de 24 h maximum pour les résultats *et les images* [E]. Constituer `refs/auto/` par l'API pourrait donc enfreindre les conditions de l'API, même pour une photo CC.

### 2.7 Openverse
- **Hôte :** `api.openverse.org` [L]. Agrège des œuvres CC, dont Flickr et Commons [C].
- **Paramètres [L] :** `q`, `source`, `license`, `license_type` (`commercial`, `modification`), `creator`, `tags`, `extension`, `size`. **Aucun filtre géographique** : recherche par mots seulement.
- **Clé, pas à pas [L pour le principe, C pour les chemins] :** `POST /v1/auth_tokens/register/` (nom, description, e-mail) ; valider l'e-mail ; `POST /v1/auth_tokens/token/` ; puis en-tête `Authorization: Bearer <jeton>`.
- **Limites par défaut dans le code [L] :** anonyme 5/h, 100/jour et 10 recherches/jour ; inscrit 100/min et 10 000/jour. La production peut différer.
- Les conditions interdisent l'aspiration (« scraping ») [L]. Toujours remonter à la page d'origine pour la licence.

### 2.8 iNaturalist
- **Hôtes :** `api.inaturalist.org`, `inaturalist-open-data.s3.amazonaws.com` [L].
- **Clé :** aucune en lecture [C]. **Débit :** 1/s, 60/min, 10 000/jour, valeurs du client pyinaturalist [L] ; des erreurs 429 sont signalées même à 60/min [E].
- **Images [L] :** `https://inaturalist-open-data.s3.amazonaws.com/photos/{id}/original.{ext}`, 2048 px au plus.
- **Licence par photo, CC BY-NC par défaut** [E] : filtrer sur CC0, CC BY et CC BY-SA. Les coordonnées des espèces sensibles sont brouillées [C].

### 2.9 NASA, Europeana, Gallica, IGN, ANOM, Tahiti Heritage
- **NASA Gateway :** `eol.jsc.nasa.gov`, page `/SearchPhotos/PhotosDatabaseAPI`. Nécessité d'une clé non confirmée. Crédit : « Image courtesy of the Earth Science and Remote Sensing Unit, NASA Johnson Space Center » [E].
- **Europeana [E] :** `https://api.europeana.eu/record/v2/search.json`, en-tête `X-Api-Key`, filtre `reusability=open`. Clé : créer un compte, confirmer l'e-mail, puis demander une « Personal API key » dans l'espace compte (procédure en place depuis le 28 mai 2025). Une clé active par personne.
- **Gallica :** `gallica.bnf.fr` (SRU et IIIF) [C]. Réutilisation non commerciale gratuite avec mention de la source ; commerciale payante et sous licence [E, sources de 2013 et 2021, à relire].
- **IGN Remonter le temps :** `remonterletemps.ign.fr`. Aucune source trouvée ne mentionne la Polynésie. Les clichés anciens de Tahiti semblent plutôt détenus par la DAF (section 7).
- **ANOM :** série « Océanie » confirmée [E], conditions de réutilisation des images non trouvées.
- **Tahiti Heritage :** ni API ni conditions trouvées. Lien et auteur seulement.

### 2.10 Deux sources ajoutées
- **DVIDS / US Navy :** escales à Papeete (USS *Jackson*, septembre 2022 ; visite COMPACFLT, novembre 2024), marquées domaine public [E]. Montrent quelques quais récents, mais surtout des personnes. Une image renvoie à des restrictions propres : lire chaque page.
- **Capella Space :** image radar de Papeete du 27 novembre 2024, CC BY 4.0 [E]. Inutilisable en texture ; à signaler à la recherche « bâti » comme indice récent d'emprise.

## 3. Licences : ce que l'on peut faire

*Analyse de travail, pas un avis juridique.*

### 3.1 Par usage

| Licence | Référence visuelle | Texture dans le .exe distribué |
|---|---|---|
| CC0, domaine public | Oui | **Oui.** Crédit conseillé |
| CC BY | Oui | **Oui**, avec crédit, licence, lien et mention des modifications |
| Licence Ouverte 2.0 | Oui | **Oui**, avec source et date de mise à jour [C] |
| **CC BY-SA** | Oui | **Oui sous conditions :** la texture dérivée doit être publiée en BY-SA (3.2) |
| GFDL seule | Oui | À éviter : obligations lourdes. Si double licence, choisir CC BY-SA |
| CC BY-NC, BY-NC-SA | Oui | **Non** par défaut : exclut tout usage commercial et ne se combine pas avec BY-SA |
| CC BY-ND | Oui | **Non** : une texture retouchée est une adaptation |
| Tous droits réservés | Lien et auteur seulement | Non sans autorisation écrite |

« Référence visuelle » signifie regarder une photo pour modéliser soi-même. Les conditions de CC naissent quand on *partage* l'œuvre [L, § 3(a)]. **Attention :** pousser `refs/auto/` dans un dépôt Git public est un partage. Garder les images hors Git et ne versionner que l'index.

### 3.2 CC BY-SA 4.0 : la texture

Texte lu dans le dépôt officiel `creativecommons/cc-legal-tools-data` [L] :

- **§ 1, matériel adapté :** « material […] derived from or based upon the Licensed Material and in which the Licensed Material is translated, altered, arranged, transformed, or otherwise modified in a manner requiring permission ».
- **§ 2(a)(4), modifications techniques :** « simply making modifications authorized by this Section 2(a)(4) never produces Adapted Material ».
- **§ 3(b), partage à l'identique :** « The Adapter's License You apply must be a Creative Commons license with the same License Elements, this version or later, or a BY-SA Compatible License. »
- **§ 3(b), pas de verrou :** interdiction d'ajouter des conditions ou d'appliquer « any Effective Technological Measures » qui restreignent les droits accordés.

Application au projet :

| Opération | Statut probable |
|---|---|
| Conversion de format, compression, mipmaps | Modification technique : pas une adaptation |
| Recadrage, redressement, suppression des ombres, raccord | **À traiter comme adaptation : texture en CC BY-SA 4.0** |
| Atlas mêlant BY-SA et autres sources | Atlas entier à traiter comme BY-SA ; interdit si une source est NC ou ND |
| Photogrammétrie ou Gaussian splatting depuis Mapillary | Résultat à traiter comme BY-SA, avec tous les auteurs crédités |

**Versions antérieures [C] :** plusieurs candidates sont en BY-SA 2.0 ou 3.0, dont les adaptations peuvent passer en 4.0. La 1.0 ne le permet pas : à éviter en texture.

### 3.3 CC BY-SA 4.0 : l'application entière

- **FAQ CC [L] :** les licences CC permettent l'inclusion dans une collection ; « You may choose a license for the collection, however this does not change the license applicable to the original material. »
- **Wiki CC, « ShareAlike interpretation » [E] :** la condition ne vise que les adaptations, pas la simple agrégation ; une photo SA incluse sans modification laisse le reste sous toute licence, *sauf si l'ensemble est lui-même une adaptation*.
- **FAQ CC, mesures techniques [L] :** pas de DRM sur du contenu CC ; un format « difficult to access or […] only available for certain platforms » ne viole pas la licence.
- **Limite :** je n'ai trouvé **aucun texte de CC traitant une texture plaquée sur un modèle 3D**. La FAQ dit que la qualification dépend du droit applicable [L]. Thèse défendable : le .exe est une collection, seules les textures dérivées sont BY-SA. Ce n'est pas une certitude.

**Règles proposées :**
1. Priorité aux textures CC0, CC BY, Licence Ouverte ou photographiées pour le projet.
2. Textures BY-SA dans un dossier et un paquet séparés (par exemple `Content/Tiers_BYSA/`), jamais fusionnées dans un atlas commun.
3. Paquet non chiffré, et textures BY-SA aussi publiées en PNG.
4. Écran de crédits : titre, auteur, lien, licence, modifications. Le contrat d'utilisation exclut ces fichiers de ses restrictions.

### 3.4 Ce que la licence de la photo ne couvre pas
- **Personnes :** la vie privée et le droit à l'image ne sont pas concédés [L, § 2(b)(1)]. Floutage obligatoire.
- **Architecture et œuvres :** l'exception française de panorama (art. L122-5, 11° du CPI) ne semble pas couvrir l'usage commercial [E]. **Son application en Polynésie française n'est pas établie.** À vérifier avant toute vente, surtout pour les bâtiments récents, sculptures, fresques et mosaïques.

## 4. Couverture connue

### 4.1 Photos de rue

| Service | Papeete | Preuve |
|---|---|---|
| Mapillary | **Inconnue** | Aucune mention trouvée |
| Panoramax | **Inconnue** | Aucune mention trouvée |
| KartaView | **Inconnue** | Non recherchée spécifiquement ; aucune mention croisée |
| Google Street View | Complète (Papeete, Pirae) [E] | Hors projet : extraction interdite par le brief |

L'absence de résultat ne prouve pas l'absence de photos.

### 4.2 Catégories Wikimedia Commons
Effectifs rapportés par le moteur [E] ; la date de l'instantané est inconnue et peut remonter à plusieurs années.

| Catégorie exacte | Fichiers | Intérêt |
|---|---|---|
| `Category:Papeete` | 150, et 15 sous-catégories | Principal |
| `Category:Historical images of Papeete` | 89 | Historique seulement |
| `Category:Port de Papeete` | 36 | Port, rade, quais |
| `Category:Boats in Papeete` | 31 | Ferries, navires |
| `Category:Photographs of flags of France in Papeete` | 18 | Façades publiques en arrière-plan |
| `Category:Royal Palace (Papeete)` | 14 | Contient la mairie |
| `Category:Papeete Town Hall` | 10 | Mairie |
| `Category:Cathédrale Notre-Dame de Papeete` | non lu | Cathédrale |
| `Category:Temple de l'église protestante ma'ohi de Paofai` | non lu | Temple de Paofai |
| `Category:Tahiti` | 130 | Dont vues aériennes du récif (Ifremer) |
| `Category:Satellite pictures of Tahiti` | non lu | Vues d'ensemble |
| `Category:Mountains of Tahiti`, `Category:Orohena` | non lu | Relief, horizon |
| `Category:Ports and harbours in French Polynesia` | non lu | Port |

**Non trouvées :** catégorie propre au marché, au Centre Vaima, à la gare maritime, ni « Aerial photographs of Tahiti ». Le Centre Vaima et la gare maritime n'ont donné **aucune photo** : ce sont les premiers trous à combler sur place.

### 4.3 Flickr
Aucun album CC utile confirmé. Pistes : étiquettes `papeete` et `pirae` ; `flickr.com/photos/eole/7518604552/` (marché, juillet 2012), affichée « Some rights reserved », licence exacte non lue.

### 4.4 Ancienneté
Une grande partie des candidates date de 2004 à 2012, donc d'avant le LiDAR de 2015. Pour chaque bâtiment, préférer la photo la plus récente et noter l'écart de date.

## 5. Photos candidates : licence à vérifier

### 5.1 Licence rapportée par un extrait [E] : 39 entrées

Auteur, licence et date viennent du résumé d’un moteur de recherche. **Aucune ne doit être téléchargée ou utilisée avant lecture de sa page.** Direction inconnue sauf mention.

| N° | Page d’origine | Auteur | Licence rapportée | Date | Sujet | Note |
|---|---|---|---|---|---|---|
| 1 | [Marché Papeete.jpg](https://commons.wikimedia.org/wiki/File:March%C3%A9_Papeete.jpg) | FRED (fr.wikipedia) | CC BY-SA 3.0 ou GFDL 1.2+ | 2006 | Marché | – |
| 2 | [Papeete.JPG](https://commons.wikimedia.org/wiki/File:Papeete.JPG) | Makemake | GFDL | 2005 | Halle du marché | GFDL seule selon l’extrait |
| 3 | [Cathedrale Notre-Dame de Papeete - panoramio (2).jpg](https://commons.wikimedia.org/wiki/File:Cathedrale_Notre-Dame_de_Papeete_-_panoramio_(2).jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Cathédrale | – |
| 4 | [Cathédrale.Papeete.JPG](https://commons.wikimedia.org/wiki/File:Cath%C3%A9drale.Papeete.JPG) | utilisateur de fr.wikipedia | CC BY-SA 3.0 ou GFDL 1.2+ | 2006 | Cathédrale | – |
| 5 | [Papeete Catholic Cathedral Interior.jpg](https://commons.wikimedia.org/wiki/File:Papeete_Catholic_Cathedral_Interior.jpg) | Sergio Calleja (Flickr) | CC BY-SA 2.0 | 2007 | Cathédrale, intérieur | – |
| 6 | [Mosaïque choeur Cathédrale Papeete.jpg](https://commons.wikimedia.org/wiki/File:Mosa%C3%AFque_choeur_Cath%C3%A9drale_Papeete.jpg) | Saga70 | CC BY-SA 4.0 | 2019 | Cathédrale, mosaïque du chœur | Œuvre d’art : droits de l’artiste possibles |
| 7 | [Mairie de Papeete vue depuis la rue des Remparts.jpg](https://commons.wikimedia.org/wiki/File:Mairie_de_Papeete_vue_depuis_la_rue_des_Remparts.jpg) | Saga70 | CC BY-SA 4.0 | 2020-09-10 (mise en ligne) | Mairie | Prise depuis la rue des Remparts. Version recadrée aussi en ligne |
| 8 | [Mairie.Papeete.JPG](https://commons.wikimedia.org/wiki/File:Mairie.Papeete.JPG) | FRED (fr.wikipedia) | CC BY-SA 3.0 ou GFDL | 2006-02-01 | Mairie | – |
| 9 | [Haut Commissariat à Papeete.JPG](https://commons.wikimedia.org/wiki/File:Haut_Commissariat_%C3%A0_Papeete.JPG) | Saga70 | CC BY-SA 3.0 | non lue | Haut-commissariat | – |
| 10 | [Synagogue Papeete.jpg](https://commons.wikimedia.org/wiki/File:Synagogue_Papeete.jpg) | Saga70 | CC BY-SA 4.0 | 2018 | Synagogue | – |
| 11 | [Office du tourisme Papeete.JPG](https://commons.wikimedia.org/wiki/File:Office_du_tourisme_Papeete.JPG) | Saga70 | CC BY-SA 3.0 | non lue | Office du tourisme, front de mer | – |
| 12 | [Papeete - Pouvana A Oopa (1).JPG](https://commons.wikimedia.org/wiki/File:Papeete_-_Pouvana_A_Oopa_(1).JPG) | Rémi Jouan | CC BY-SA 2.5, 2.0, 1.0 | 2009 | Monument à Pouvana’a a Oopa | Sculpture : droits possibles |
| 13 | [Boulevard Pomare - Papeete - panoramio.jpg](https://commons.wikimedia.org/wiki/File:Boulevard_Pomare_-_Papeete_-_panoramio.jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Boulevard Pomare | GPS : 17,5436 S, 149,5761 O (association fichier/position à confirmer) |
| 14 | [Boulevard Pomare - Papeete - panoramio (2).jpg](https://commons.wikimedia.org/wiki/File:Boulevard_Pomare_-_Papeete_-_panoramio_(2).jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Boulevard Pomare | GPS proche du fichier (4) |
| 15 | [Boulevard Pomare - Papeete - panoramio (4).jpg](https://commons.wikimedia.org/wiki/File:Boulevard_Pomare_-_Papeete_-_panoramio_(4).jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Boulevard Pomare | GPS : 17,5392 S, 149,5683 O (association à confirmer) |
| 16 | [Boulevard Pomare - Papeete - panoramio (6).jpg](https://commons.wikimedia.org/wiki/File:Boulevard_Pomare_-_Papeete_-_panoramio_(6).jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Boulevard Pomare | – |
| 17 | [Place Jacques Chirac - Papeete - panoramio.jpg](https://commons.wikimedia.org/wiki/File:Place_Jacques_Chirac_-_Papeete_-_panoramio.jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Place Jacques-Chirac | – |
| 18 | [Place Jacques Chirac - Papeete - panoramio (2).jpg](https://commons.wikimedia.org/wiki/File:Place_Jacques_Chirac_-_Papeete_-_panoramio_(2).jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Place Jacques-Chirac | – |
| 19 | [Le Kiosque - Papeete - panoramio.jpg](https://commons.wikimedia.org/wiki/File:Le_Kiosque_-_Papeete_-_panoramio.jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Kiosque | – |
| 20 | [Rue du Marechal Foch - Papeete - panoramio.jpg](https://commons.wikimedia.org/wiki/File:Rue_du_Marechal_Foch_-_Papeete_-_panoramio.jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Rue du Maréchal-Foch | – |
| 21 | [Stade Willy Bambridge - Papeete - panoramio.jpg](https://commons.wikimedia.org/wiki/File:Stade_Willy_Bambridge_-_Papeete_-_panoramio.jpg) | kajikawa (Panoramio) | CC BY 3.0 | 2012-01-05 | Stade Willy-Bambridge | GPS : 17,5447 S, 149,5800 O |
| 22 | [Parc de Pā'ōfa'i.jpg](https://commons.wikimedia.org/wiki/File:Parc_de_P%C4%81'%C5%8Dfa'i.jpg) | non lu | CC BY-SA 4.0 | 2016-06-18 | Parc Paofai | – |
| 23 | [Tahiti French Polynesia Papeete - panoramio.jpg](https://commons.wikimedia.org/wiki/File:Tahiti_French_Polynesia_Papeete_-_panoramio.jpg) | Michelle Maria (Panoramio) | CC BY 3.0 | 2015-03-03 | Papeete | – |
| 24 | [Rade de Papeete.jpg](https://commons.wikimedia.org/wiki/File:Rade_de_Papeete.jpg) | Jérémie Silvestro | CC BY-SA 4.0 | 2016-01-05 | Rade et montagnes | Depuis le ferry Aremiti ; direction déduite : vers la ville, donc globalement le sud |
| 25 | [Portdepapeete.jpg](https://commons.wikimedia.org/wiki/File:Portdepapeete.jpg) | Rbouissou | CC BY-SA 3.0 et autres | 2009-10-23 (mise en ligne) | Port | – |
| 26 | [Yuan Wang 6 in port at Papeete 1.jpg](https://commons.wikimedia.org/wiki/File:Yuan_Wang_6_in_port_at_Papeete_1.jpg) | non lu | CC BY 2.0 | 2011-12-28 | Navire à quai | – |
| 27 | [Papeete-banner.jpeg](https://commons.wikimedia.org/wiki/File:Papeete-banner.jpeg) | User:Pontauxchats | Domaine public | été 2005 | Papeete vue d’avion | Recadrée ; deux extraits divergent sur l’auteur de la version |
| 28 | [Tahiti - Papeete 1.JPG](https://commons.wikimedia.org/wiki/File:Tahiti_-_Papeete_1.JPG) | même contributeur | Domaine public | été 2005 | Papeete vue d’avion | **Prioritaire : aérienne et sans condition** |
| 29 | [Papeete- InterContinental Beachcomber.JPG](https://commons.wikimedia.org/wiki/File:Papeete-_InterContinental_Beachcomber.JPG) | Rémi Jouan | CC BY-SA (plusieurs versions) ou GFDL | 2009-06 | Hôtel InterContinental | Hors emprise pilote |
| 30 | [Papeete, Windward Islands, French Polynesia, 98714, France (CAPELLA C13 SP GEO HH 20241127044903 20241127044947).png](https://commons.wikimedia.org/wiki/File:Papeete,_Windward_Islands,_French_Polynesia,_98714,_France_(CAPELLA_C13_SP_GEO_HH_20241127044903_20241127044947).png) | Capella Space | CC BY 4.0 | 2024-11-27 | Papeete, image radar | Vue satellite ; pas une photo |
| 31 | [Orohena, Pito Hiti et Aorai.jpg](https://commons.wikimedia.org/wiki/File:Orohena,_Pito_Hiti_et_Aorai.jpg) | Bernhardwalzl | CC BY-SA 4.0 | 2018-10-09 | Orohena, Pito Hiti, Aorai | Prise en vol, vallée de la Papenoo |
| 32 | [Mont.Orohena.JPG](https://commons.wikimedia.org/wiki/File:Mont.Orohena.JPG) | FRED (fr.wikipedia) | CC BY-SA 3.0 ou GFDL | 2006-04-11 | Mont Orohena | 874 × 465 px |
| 33 | [Tahiti-Aorai.jpg](https://commons.wikimedia.org/wiki/File:Tahiti-Aorai.jpg) | Friedjoff Trautwein | CC BY-SA 1.0 | 2004 | Aorai, arrivée au sommet | – |
| 34 | [Plage pointe Vénus.jpg](https://commons.wikimedia.org/wiki/File:Plage_pointe_V%C3%A9nus.jpg) | Saga70 | CC BY-SA 4.0 | 2019-05-12 | Plage de sable noir, pointe Vénus | – |
| 35 | [Plage.sable.noir.Tahiti.JPG](https://commons.wikimedia.org/wiki/File:Plage.sable.noir.Tahiti.JPG) | FRED (fr.wikipedia) | CC BY-SA 3.0 ou GFDL 1.2+ | 2006 | Plage de sable noir | Bon repère de couleur du sable |
| 36 | [Point Venus lighthouse, Tahiti, 2017.jpg](https://commons.wikimedia.org/wiki/File:Point_Venus_lighthouse,_Tahiti,_2017.jpg) | Pi3.124 | CC BY-SA 4.0 | 2017-07-03 | Phare de la pointe Vénus | – |
| 37 | [Moorea 25.11.06.jpg](https://commons.wikimedia.org/wiki/File:Moorea_25.11.06.jpg) | lander2006 (Flickr) | CC BY 2.0 | 2006-11-25 (d’après le titre) | Moorea | – |
| 38 | [Isthme de Taravao, ISS061-E-26010](https://earthobservatory.nasa.gov/images/147510/isthmus-of-taravao-tahiti) | Équipage Expedition 61, NASA | Crédit NASA ; statut exact à lire | 2019-10-31 | Isthme de Taravao, vu de l’ISS | Nikon D5, 800 mm |
| 39 | [USS Jackson Tahiti port visit](https://www.dvidshub.net/image/7436960/uss-jackson-tahiti-port-visit) | US Navy (nom à lire) | Domaine public | 2022-09 | Escale à Papeete | Numéro d’image dans la série à confirmer |

### 5.2 Page repérée, licence non lue : 14 entrées

- [Présidence.Papeete.JPG](https://commons.wikimedia.org/wiki/File:Pr%C3%A9sidence.Papeete.JPG) : Présidence
- [Rue du 22 septembre 1914.JPG](https://commons.wikimedia.org/wiki/File:Rue_du_22_septembre_1914.JPG) : Rue du 22-Septembre-1914
- [Jardins de Paofai.JPG](https://commons.wikimedia.org/wiki/File:Jardins_de_Paofai.JPG) : Jardins de Paofai
- [Moorea Ferry in Papeete harbour.JPG](https://commons.wikimedia.org/wiki/File:Moorea_Ferry_in_Papeete_harbour.JPG) : Ferry de Moorea, décembre 2002
- [Point de vue du Tahara'a.jpg](https://commons.wikimedia.org/wiki/File:Point_de_vue_du_Tahara'a.jpg) : Vue depuis le Tahara’a
- [Taravao.JPG](https://commons.wikimedia.org/wiki/File:Taravao.JPG) : Taravao
- [MontAorai-20080111-002.jpg](https://commons.wikimedia.org/wiki/File:MontAorai-20080111-002.jpg) : Aorai depuis Pirae, 2008, par Nelson LII ; champ de licence vide
- [Sunset Moorea Tahiti.JPG](https://commons.wikimedia.org/wiki/File:Sunset_Moorea_Tahiti.JPG) : Moorea au couchant
- [Tahiti, French Polynesia - Mo'orea (48097939833).jpg](https://commons.wikimedia.org/wiki/File:Tahiti,_French_Polynesia_-_Mo'orea_(48097939833).jpg) : Moorea
- [Tahiti, French Polynesia - Bounty Monument, Point Venus (48032644438).jpg](https://commons.wikimedia.org/wiki/File:Tahiti,_French_Polynesia_-_Bounty_Monument,_Point_Venus_(48032644438).jpg) : Pointe Vénus
- [Lighthouse PYF Pointe Venus.jpg](https://commons.wikimedia.org/wiki/File:Lighthouse_PYF_Pointe_Venus.jpg) : Phare de la pointe Vénus
- [Tahiti ISS007 14626.jpg](https://commons.wikimedia.org/wiki/File:Tahiti_ISS007_14626.jpg) : Tahiti vue de l’ISS
- [Tahiti, French Polynesia (7421416336).jpg](https://commons.wikimedia.org/wiki/File:Tahiti,_French_Polynesia_(7421416336).jpg) : Tahiti vue du ciel ou de l’espace
- [Plongée sur un récif corallien (Vairao, Tahiti) (Ifremer 00789-90138 - 50512).jpg](https://commons.wikimedia.org/wiki/File:Plong%C3%A9e_sur_un_r%C3%A9cif_corallien_(Vairao,_Tahiti)_(Ifremer_00789-90138_-_50512).jpg) : Récif de Vairao ; un extrait suggère CC BY 4.0

Titres vus dans des listes de catégories, sans page trouvée : `Tahiti - Papeete 2.JPG` (vue d’avion), `Motu Uta.jpg` (4288 × 2848), `Papeete - Quai des Yachts.JPG`, `FP-papeete-hafen-1.jpg`, `Marché de Papeete.JPG`, `Place Vai'ete Papeete.JPG`, `Temple protestant de Paofai.jpg`, `Temple de Poafai.JPG`, `Mont Aorai.jpg`, `Cruise Liner at night in Papeete Harbour - panoramio.jpg`, `Vue aérienne du récif barrière de Tahiti (Ifremer 00773-88486 - 47903).jpg` et `47904`.

### 5.3 Vérification en lot

Une fois `commons.wikimedia.org` ouvert, par paquets de 50 titres au plus [C] :

```
https://commons.wikimedia.org/w/api.php?action=query&format=json&prop=imageinfo|coordinates
  &iiprop=url|user|size|timestamp|extmetadata&titles=File:Marché Papeete.jpg|File:Rade de Papeete.jpg|...
```

Ne passent dans `photos-index.csv` que les lignes dont `LicenseShortName` et `Artist` ont été lus. Lister ensuite tout le contenu des catégories de la section 4.2 : elles contiennent plus que ces candidates.

## 6. Marche à suivre à l'ouverture du réseau

**Hôtes à autoriser, par ordre d'utilité**

| Lot | Hôtes |
|---|---|
| 1. Mesurer la couverture | `api.panoramax.xyz`, `graph.mapillary.com`, `tiles.mapillary.com`, `kartaview.org` |
| 2. Commons | `commons.wikimedia.org`, `upload.wikimedia.org` |
| 3. Images de rue | `panoramax.openstreetmap.fr`, `panoramax.ign.fr`, `storageN.openstreetcam.org`, `*.fbcdn.net` |
| 4. Compléments | `api.openverse.org`, `api.inaturalist.org`, `inaturalist-open-data.s3.amazonaws.com`, `eol.jsc.nasa.gov`, `www.dvidshub.net` |
| 5. Si besoin | `api.flickr.com`, `live.staticflickr.com`, `api.europeana.eu`, `gallica.bnf.fr` |

**Ordre des essais**

1. Panoramax, sans clé : tuile `grid`, puis `api/search?bbox=-149.585,-17.555,-149.550,-17.525&limit=1000`.
2. KartaView, sans clé : `bbTopLeft=-17.525,-149.585`, `bbBottomRight=-17.555,-149.550`.
3. Mapillary, avec clé : 12 mailles de 0,01° au plus, champs `id,computed_geometry,computed_compass_angle,captured_at,camera_type`.
4. Commons : vérification en lot (5.3), catégories (4.2), puis `list=geosearch` autour de 17,54 S, 149,567 O.
5. Compter par carré de 500 m, décider des prises de vue à demander sur place, et seulement ensuite envisager Flickr Pro.

Les étapes 1 à 3 ne récupèrent que des métadonnées : la réponse sur la couverture tombe avant tout téléchargement.

## 7. Sources protégées vraiment utiles

Lien et auteur seulement. Aucun contact pris.

| Source | Auteur ou détenteur | Intérêt | Lien |
|---|---|---|---|
| **Clichés aériens de la DAF** | Direction des affaires foncières, cellule topographie | Environ 30 000 clichés, la plupart numérisés, emprises en Shapefile, mosaïques ORTHO. Une page ancienne les dit en libre accès [E] : licence à faire confirmer | [Services](https://www.service-public.pf/daf/cellule-topo_nosservices/), [catalogue 2019](https://www.service-public.pf/daf/wp-content/uploads/sites/42/2021/03/SU-section-topo-brochure-2019-v.8-light-1.pdf) |
| **Tahiti 360** | Christophe Courcaud | Toutes les rues de Papeete et de Pirae à 360°. Demander les **originaux au photographe**, jamais les extraire de Street View | [Présentation](https://blog.insta360.com/google-street-view-photography-french-polynesia/) |
| Tahiti Stock Footage | Tahiti Stock Footage | Banque aérienne et sous-marine, droits gérés | [Site](https://tahitistockfootage.com) |
| Tahiti Aerial View | Tahiti Aerial View (Faa'a) | Photo et vidéo par drone ; aussi un prestataire possible | [Fiche](https://tahititourisme.com/en-us/business/tahiti-aerial-view/) |
| TikiTalesFilms | TikiTalesFilms | Séquences tournées à Papeete, licence Pond5 | [Profil](https://www.pond5.com/artist/tikitalesfilms) |
| Āva'a Ataho'a | Direction de la culture | Photothèque ouverte en novembre 2026. **Usage privé familial uniquement** [E] | [Mentions](https://www.service-public.pf/phototheque/mentions-legales-et-conditions-generales/) |
| « Papeete, Tahiti » | UltraPanavision (Flickr) | Papeete, tous droits réservés [E] | [Page](https://www.flickr.com/photos/up70mm/5206514084/) |
| « pappette (tahiti) » | schooksonruss (Flickr) | Papeete, tous droits réservés [E] | [Page](https://www.flickr.com/photos/schooksonruss/419539205) |

Licence non lue, à traiter comme protégées : [cathédrale, cjbphotos1](https://www.flickr.com/photos/cjbphotos1/5843755091), [centre-ville, tahitipix](https://www.flickr.com/photos/tahitipix/3783662517), [marché, 44856793@N02](https://www.flickr.com/photos/44856793@N02/4131207387/), [vue sur Papeete, paulrich786](https://www.flickr.com/photos/99566376@N07/49905782726/).

## 8. Message type de demande d'autorisation

> **Objet : demande d'autorisation, [titre ou référence des photos], projet Tahiti 3D**
>
> Ia ora na [nom du destinataire],
>
> Je développe une application Windows qui permet d'explorer Tahiti en 3D, avec Papeete comme première étape. Le but est une reproduction aussi fidèle que possible de la ville et de ses bâtiments.
>
> Vos photos montrent [lieu ou bâtiment] sous un angle que je n'ai trouvé nulle part ailleurs : [liens ou références].
>
> Je souhaite votre accord pour :
> - ☐ **Référence visuelle** : consulter les photos pour modéliser le bâtiment, sans les reproduire dans l'application.
> - ☐ **Texture** : utiliser tout ou partie des photos, retouchées, sur les surfaces 3D de l'application distribuée.
>
> Conditions envisagées :
> - Diffusion : [gratuite / payante], par [canal], [territoire], pour [durée].
> - Crédit : « [nom à créditer] », dans l'écran des crédits, avec un lien vers [site].
> - Visages et plaques d'immatriculation floutés.
> - Photos originales ni redistribuées ni revendues.
> - Rémunération : [montant / à discuter / aucune].
>
> Si vous acceptez, pourriez-vous préciser :
> 1. les usages autorisés parmi les deux ci-dessus ;
> 2. la mention de crédit souhaitée ;
> 3. si vous êtes bien titulaire des droits, et si une autre personne doit donner son accord ;
> 4. si possible, la date, le lieu et la direction de prise de vue ?
>
> Je n'utiliserai aucune photo sans votre réponse écrite. Un refus sera bien sûr respecté.
>
> Māuruuru, et merci de votre attention,
> [prénom et nom]
> [moyen de contact]

**Variantes**
- **DAF :** remplacer la demande par : « Quels clichés et mosaïques ORTHO couvrent l'emprise 149,585 à 149,550 O et 17,555 à 17,525 S ? À quelles dates et résolutions ? Sous quelle licence, et permet-elle l'intégration dans une application distribuée ? À quel tarif ? » Joindre la carte de l'emprise.
- **Tahiti 360 :** ajouter : « Je parle de vos fichiers originaux, et non des images publiées sur Google Street View. Vos accords avec Google ou avec les communes permettent-ils cet usage ? »

## 9. Ce qui reste incertain

- Couverture Mapillary, Panoramax et KartaView à Papeete : non mesurée.
- Licence réelle de chaque photo : aucune page lue.
- Effectifs des catégories Commons : instantané non daté.
- Hôtes des images Mapillary et Panoramax : à relever dans la première réponse.
- Flickr : conservation au-delà de 24 h, sort des anciennes clés gratuites, tarif Pro.
- KartaView : débit et état du service. NASA : clé nécessaire ou non.
- Liberté de panorama en Polynésie française.
- Textures BY-SA dans une application 3D : aucune position explicite de Creative Commons trouvée.

## 10. Sources consultées

**Lues directement [L]**
- [CC BY-SA 4.0, texte légal](https://raw.githubusercontent.com/creativecommons/cc-legal-tools-data/main/docs/licenses/by-sa/4.0/legalcode.en.html) et [FAQ Creative Commons](https://raw.githubusercontent.com/creativecommons/faq/main/faq-en.md)
- [SDK Mapillary, entités](https://raw.githubusercontent.com/mapillary/mapillary-python-sdk/main/src/mapillary/config/api/entities.py)
- [API Panoramax](https://gitlab.com/panoramax/server/api/-/raw/develop/docs/api/api.md), [métacatalogue](https://gitlab.com/panoramax/server/meta-catalog/-/raw/develop/api/src/routes/items.rs), [textes de panoramax.fr](https://gitlab.com/panoramax/server/panoramax.fr-website/-/raw/develop/src/locales/fr.json)
- Éditeur iD : [KartaView](https://raw.githubusercontent.com/openstreetmap/iD/develop/modules/services/kartaview.ts), [Panoramax](https://raw.githubusercontent.com/openstreetmap/iD/release/modules/services/panoramax.js)
- [Openverse, limites](https://raw.githubusercontent.com/WordPress/openverse/main/api/conf/settings/rest_framework.py), [iNaturalist Open Data](https://raw.githubusercontent.com/inaturalist/inaturalist-open-data/main/README.md), [pyinaturalist](https://raw.githubusercontent.com/pyinat/pyinaturalist/main/pyinaturalist/constants.py)

**Connues par extraits [E]**
- [Mapillary, API](https://www.mapillary.com/developer/api-documentation/), [conditions](https://mapillary.com/legal), [licences](https://help.mapillary.com/hc/en-us/articles/115001770409-Licenses)
- [Flickr, clés API](https://www.flickrhelp.com/hc/en-us/articles/4404070036884-Flickr-API), [page des clés](https://www.flickr.com/services/api/misc.api_keys.html), [guide développeur](https://www.flickr.com/services/developer/api/)
- [Panoramax, FAQ juridique](https://panoramax.fr/foire-aux-questions/juridique), [conditions IGN](https://panoramax.ign.fr/end-user-license-agreement), [wiki OSM](https://wiki.openstreetmap.org/wiki/FR:Panoramax)
- [KartaView, wiki OSM](https://wiki.openstreetmap.org/wiki/KartaView)
- [CC, ShareAlike interpretation](https://wiki.creativecommons.org/ShareAlike_interpretation)
- [Wikimedia, politique d'accès](https://www.mediawiki.org/wiki/Wikimedia_APIs/Access_policy)
- [Europeana, clés](https://www.europeana.eu/how-to-register-for-and-manage-an-api-key), [BnF, réutilisation](https://www.bnf.fr/fr/conditions-de-reutilisations-des-donnees-de-la-bnf), [NASA, FAQ](https://eol.jsc.nasa.gov/FAQ/), [iNaturalist, licences](https://help.inaturalist.org/en/support/solutions/articles/151000173511)
- [Panorama, analyse CMS](https://cms.law/fr/fra/a-la-une/la-nouvelle-exception-de-panorama-et-la-reproduction-de-l-image-de-l-immeuble)
