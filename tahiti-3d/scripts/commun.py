"""Chemins, emprise pilote et constantes partagés par les scripts d'audit."""
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
BRUT = RACINE / "data" / "brut"
TRAVAIL = RACINE / "data" / "travail"
RAPPORTS = RACINE / "docs" / "rapports"

CRS_TRAVAIL = "EPSG:3297"      # RGPF / UTM 6S
CRS_BATI = "EPSG:4687"         # RGPF géographique
PILOTE = (-149.585, -17.555, -149.550, -17.525)  # lon/lat min, lon/lat max

MNT_2015 = BRUT / "mnt-idv-tht-2015-0.tiff"
MNT_2013 = BRUT / "mnt-idv-tht-2013-0.tiff"
BATI = TRAVAIL / "bati.gpkg"
SURSOL = BRUT / "shom_sursol"  # dossier des .laz commandés au SHOM

BASE_MNT = ("https://static.data.gouv.fr/resources/modeles-numerique-de-terrain-mnt-"
            "des-iles-de-la-polyensie-francaise/")
URLS = {
    MNT_2015: BASE_MNT + "20200430-210339/mnt-idv-tht-2015-0.tiff",
    MNT_2013: BASE_MNT + "20200428-000044/mnt-idv-tht-2013-0.tiff",
}
SERVICE_BATI = ("https://services.arcgis.com/L4H4rU26VyhEF588/ArcGIS/rest/services/"
                "BD_carto_Polyn%C3%A9sie_Fran%C3%A7aise/FeatureServer/17")
