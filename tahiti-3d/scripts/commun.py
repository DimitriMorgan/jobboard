"""Chemins, emprise pilote et constantes partagés par les scripts d'audit."""
import os
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
# Tout ce qui est lourd va sur G: sous Windows. Si G: manque, les scripts échouent au lieu
# de remplir C: en silence. TAHITI_DONNEES permet de choisir un autre dossier.
DONNEES = Path(os.environ.get("TAHITI_DONNEES")
               or (r"G:\Tahiti3D\data" if os.name == "nt" else RACINE / "data"))
BRUT = DONNEES / "brut"
TRAVAIL = DONNEES / "travail"
RAPPORTS = RACINE / "docs" / "rapports"
OVERTURE = TRAVAIL / "overture.gpkg"       # OpenStreetMap, licence ODbL : à garder dans une base séparée
PRODUITS = DONNEES / "produits"             # sorties prêtes pour Unreal ou le web : GeoTIFF, GeoPackage, glTF
# TAHITI_PROJET : une copie du projet Unreal, quand un programme garde les fichiers de l'original ouverts
PROJET_UE = Path(os.environ.get("TAHITI_PROJET") or RACINE / "unreal")
PHOTOS = DONNEES / "refs_auto" if os.name == "nt" else RACINE / "refs" / "auto"

CRS_TRAVAIL = "EPSG:3297"      # RGPF / UTM 6S
CRS_BATI = "EPSG:4687"         # RGPF géographique
PILOTE = (-149.585, -17.555, -149.550, -17.525)  # lon/lat min, lon/lat max

# Scène : plan EPSG:3297, Z = altitude NGPF. Le carré du pilote compte 4096 mailles de 1 m, dont les
# noeuds tombent sur le centre des mailles du MNT 2015. Il déborde un peu de PILOTE.
ORIGINE = (227000, 8059000)
CARRE_X0, CARRE_Y0, CARRE = 225500, 8057000, 4096   # coin sud-ouest, côté
CARRE_LONLAT = (-149.5875, -17.5585, -149.5455, -17.5180)   # le carré entier et une petite marge
TUILE = 512                                         # terrain : 8 x 8 tuiles
# Horizon : mailles de 8 m, Tahiti et Moorea. Le coin du carré tombe sur un de ses noeuds.
PAS_H = 8
HORIZON_X0, HORIZON_Y0 = CARRE_X0 - 5632 * PAS_H, CARRE_Y0 - 5248 * PAS_H
HORIZON_NX, HORIZON_NY = 16384, 8192
# Codes de provenance, gravés dans relief_source.tif et dans les maillages
SOURCES_RELIEF = {1: "LiDAR 2015", 2: "interpolé entre points LiDAR (sous un bâtiment, petit trou)",
                  3: "MNT 2013 recalé", 4: "MNT côtier SHOM corrigé", 5: "MNT de façade SHOM corrigé",
                  6: "Copernicus GLO-30 (intérieur de Moorea)", 7: "axe des routes de la BD carto (altitude relevée)"}
CODE_RELIEF = 36                  # la provenance d'un sommet du sol est écrite dans son rouge : code x 36



def en_metres(t):
    """Est et nord d'une table d'instances d'Unreal (cm, simple précision). Le calcul se fait en double : sinon un nord de 8 059 000 m tombe à 50 cm près."""
    import numpy as np
    return np.c_[t["x"].astype("f8") / 100 + ORIGINE[0], ORIGINE[1] - t["y"].astype("f8") / 100]


MNT_2015 = BRUT / "mnt-idv-tht-2015-0.tiff"
MNT_2013 = BRUT / "mnt-idv-tht-2013-0.tiff"
BATI = TRAVAIL / "bati.gpkg"
# Villes voisines, de Faa'a à Mahina : leurs bâtiments ne servent qu'à peindre le sol lointain (42_couronne.py)
BATI_COURONNE = TRAVAIL / "bati_couronne.gpkg"
COURONNE = (219000, 8064000, 4096, 3072, 4)            # ouest, nord, colonnes, lignes, maille en m
COURONNE_LONLAT = (-149.650, -17.612, -149.490, -17.495)
LIDAR = TRAVAIL / "lidar"  # semis SHOM convertis en .laz : sol/ et sursol/
SURSOL = LIDAR / "sursol"

# Prépaquets LiDAR du SHOM, en accès direct (sans compte ni commande).
SHOM = "https://services.data.shom.fr/INSPIRE/telechargement/prepackageGroup/"
SHOM_GROUPES = ["L3D_LIDAR_POLYNESIE_TAHITI_2015_PACK_DL", "L3D_LIDAR_POLYNESIE_TAHARUU_2015_PACK_DL"]
SHOM_PILOTE = ["0225_8060", "0225_8065"]  # paquets de 5 km couvrant Papeete

MNT_MOOREA = BRUT / "mnt-idv-moo-2015-0.tiff"  # visible à l'horizon depuis Papeete

BASE_MNT = ("https://static.data.gouv.fr/resources/modeles-numerique-de-terrain-mnt-"
            "des-iles-de-la-polyensie-francaise/")
URLS = {
    # Ce fichier-là est rangé sous « polynesie », les autres sous « polyensie » (coquille du site).
    MNT_2015: BASE_MNT.replace("polyensie", "polynesie") + "20200430-210339/mnt-idv-tht-2015-0.tiff",
    MNT_MOOREA: BASE_MNT + "20200428-004604/mnt-idv-moo-2015-0.tiff",
    MNT_2013: BASE_MNT + "20200428-000044/mnt-idv-tht-2013-0.tiff",
}
TEFENUA = "https://services.arcgis.com/L4H4rU26VyhEF588/ArcGIS/rest/services/"
BD_CARTO = TEFENUA + "BD_carto_Polyn%C3%A9sie_Fran%C3%A7aise/FeatureServer/"
SERVICE_BATI = BD_CARTO + "17"

# Couches complémentaires, limitées à Tahiti et Moorea, écrites dans tefenua.gpkg.
TAHITI_MOOREA = (-150.05, -17.95, -149.05, -17.40)
COUCHES = TRAVAIL / "tefenua.gpkg"
SERVICES = {nom: BD_CARTO + str(n) for nom, n in {
    "toponymes": 0, "points_interet": 1, "mobilier_route": 2, "arbres": 3, "points_cotes": 4,
    "points_eau": 5, "constructions_ponctuelles": 6, "limites_vegetales": 7, "routes": 8,
    "limites_route": 9, "lignes_relief": 10, "surfaces_eau": 11, "cours_eau": 12, "rivage": 13,
    "limites_eau": 14, "constructions_lineaires": 15, "constructions_surfaciques": 16,
    "occupation_sol": 18}.items()} | {
    "mode_occupation_sol": TEFENUA + "DCA_PGA_Mode%20occupation%20des%20sols/FeatureServer/0",
    "balisage": TEFENUA + "Signalisation_Maritime_(Vue)/FeatureServer/0",
    "arrets_bus": TEFENUA + "Point_Arr%C3%AAt_Transport_en_Commun_(BIV)_Donn%C3%A9e_publique/FeatureServer/9",
    "recifs": TEFENUA + "Trait_De_Cote/FeatureServer/0",
    "tahiti_heritage": TEFENUA + "Articles_Tahiti_Heritage_vue/FeatureServer/0",
    "antennes_mobiles": TEFENUA + "Infrastructures_de_telecommunications/FeatureServer/2",
    "emprises_ortho": TEFENUA + "orthomosaique_BD_Raster_diffusion/FeatureServer/0",
    "scenes_ortho": TEFENUA + "orthomosaique_BD_Raster_diffusion/FeatureServer/1",
    "scenes_pleiades": TEFENUA + "Catalogue_UIA_Polyn%C3%A9sie_fran%C3%A7aise/FeatureServer/0",
}

# Fichiers isolés, rangés dans data/brut/autres.
_SHOM_MNT = SHOM + "{0}_PACK_DL/prepackage/{1}/file/{1}.7z"
_METEO = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/HOR/"
AUTRES = {
    "bathy_cotiere_20m_NM.7z": _SHOM_MNT.format("MNT_COTIER_TAHITI_20m", "MNT_COTIER_TAHITI_METEO-FRANCE_NM"),
    "bathy_facade_100m_NM.7z": _SHOM_MNT.format("MNT_FACADE_TAHITI_MOOREA_100m", "MNT_FACADE_TAHITI_MOOREA_METEO-FRANCE_NM"),
    "carte_topo_25000.tiff": "https://static.data.gouv.fr/resources/cartes-topographique-de-tahiti/20200417-011556/topo-25000-idv-tht-2016.tiff",
    "meteo_horaire_2020-2024.csv.gz": _METEO + "H_987_previous-2020-2024.csv.gz",
    "meteo_horaire_2025-2026.csv.gz": _METEO + "H_987_latest-2025-2026.csv.gz",
    "ortho_drone_hamuta_2023_2cm.tif": "https://oin-hotosm-temp.s3.us-east-1.amazonaws.com/64efef1541efac0001e4be94/0/64efef1541efac0001e4be95.tif",
    "grille_geoide_ggpf10_tahiti.tif": "https://cdn.proj.org/fr_ign_ggpf10-Tahiti.tif",
}

# Moorea : le LiDAR ne couvre que le littoral. L'intérieur vient de Copernicus (surface, arbres compris).
_GLO = "https://copernicus-dem-30m.s3.amazonaws.com/{0}/{0}.tif"
AUTRES |= {f"copernicus_{t}.tif": _GLO.format(f"Copernicus_DSM_COG_10_{t}_DEM")
           for t in ("S18_00_W150_00", "S18_00_W151_00")}

# Sentinel-2, Tahiti sans aucun nuage. Extrait limité à Tahiti et Moorea (UTM 6S, WGS84).
SENTINEL = ("https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/6/K/TF/2025/7/"
            "S2B_6KTF_20250720_0_L2A/")
SENTINEL_BANDES = ["B02", "B03", "B04", "B08", "SCL", "TCI"]
SENTINEL_EMPRISE = (199980, 8018000, 280000, 8075000)
