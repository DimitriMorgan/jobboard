"""Nom et usage des bâtiments, affichés au clic. Celui dont on ne sait rien ne réagit pas ; il figure quand même dans la
table, sans quoi cliquer sur son mur donnerait le nom du voisin.

Source : BD carto (édition 2020), nom et sous-catégorie du bâtiment, sinon point d'intérêt placé dedans.
Les commerces d'Overture sont écartés : comparés aux noms de la BD carto, 43 % seulement tombent à moins de 15 m
(70 % pour les plus sûrs). Les noms d'OpenStreetMap restent dans leur propre fichier (ODbL).
Sorties : produits/unreal/usages.json et usages_osm.json (cm, repère d'Unreal), docs/rapports/usages.json
Usage : python scripts/35_usages.py
"""
import json
import unicodedata

import geopandas as gpd
import numpy as np

from commun import ORIGINE, PRODUITS, RAPPORTS, TRAVAIL

LONGUEUR_MAX = 50           # caractères : la BD carto coupe les noms plus longs
USAGES = {
    "AGRI_ELEVAGE": "Agriculture", "BANQUE": "Banque", "BATIMENT SPORTIF": "Sport", "BATI_SPORT": "Sport", "CENTRALE_THERM": "Centrale électrique",
    "CENTRE_COMMERCIAL": "Centre commercial", "CENTRE_SOIN": "Centre de soins", "CLINIQUE": "Clinique", "COLLEGE": "Collège", "COMMERCE": "Commerce",
    "DISPENS": "Dispensaire", "ECOLE_ELEM": "École élémentaire", "ECOLE_MAT": "École maternelle", "ECOLE_PRIM": "École primaire", "EGLISE": "Église",
    "EGLISE_ADVENTISTE": "Église adventiste", "ETAB_SUP": "Enseignement supérieur", "FORMATION_PROF": "Formation professionnelle",
    "GENDAR": "Gendarmerie", "GENDARMERIE": "Gendarmerie", "HOPITAL": "Hôpital", "HOPITAL_CLINIQUE": "Hôpital ou clinique", "HOTEL": "Hôtel",
    "HOTELLERIE": "Hôtel", "INDUSTRIE": "Industrie", "LYCEE": "Lycée", "MAIRIE": "Mairie", "MARCHE": "Marché", "MILITAIRE": "Bâtiment militaire",
    "MONUMENT": "Monument", "MUSEE": "Musée", "PARKING": "Parking", "PHARMACIE": "Pharmacie", "POLICE": "Police", "POMPIER": "Pompiers", "POSTE": "Poste",
    "SERVICE_ADMIN": "Administration", "SERV_ADMIN": "Administration", "STAT-SERVICE": "Station-service", "STAT_EPUR": "Station d’épuration",
    "STOCK_EAU_POTABLE": "Réservoir d’eau potable", "STRUC_TRANSPORT": "Transport", "SYNAGOGUE": "Synagogue", "TEMPLE": "Temple",
    "TEMPLE_MORMON": "Temple mormon", "TRANSFORMATEUR": "Transformateur électrique", "TRIBUNAL": "Tribunal", "TRIBUNE": "Tribune"}
# Trop vagues pour être affichés seuls
MUETS = {"INDETERMINE", "AUTRE", "MARITIME", "ROUTIER", "ZONE_ACTIV", "PARC_PUBLIC", None}


def simple(t):
    return unicodedata.normalize("NFD", t.lower()).encode("ascii", "ignore").decode()


def noms(t):
    """« A/B/C » : plusieurs occupants. Le dernier est marqué s'il est coupé dans la source."""
    if not isinstance(t, str) or not t.strip():
        return []
    r = [x.strip(" ,") for x in t.split("/") if x.strip(" ,")]
    if len(t) >= LONGUEUR_MAX and r:
        r[-1] = r[-1].rstrip(".") + "…"
    return list(dict.fromkeys(r))


def usage(code):
    if code in MUETS or code != code:
        return ""
    return USAGES[code]         # un code nouveau doit être traduit, pas ignoré


def fiche(b, liste, u):
    if u and any(simple(u) in simple(n) for n in liste):
        u = ""                  # le nom le dit déjà
    q = np.asarray(b.geometry.exterior.coords)[:-1]
    return {"id": b.id_bati, "noms": liste, "usage": u, "sol": b.z_sol, "toit": b.z_toit,
            "p": np.rint(np.c_[q[:, 0] - ORIGINE[0], ORIGINE[1] - q[:, 1]] * 100).astype(int).ravel().tolist()}


def main():
    bd = gpd.read_file(PRODUITS / "batiments.gpkg")
    source = gpd.read_file(TRAVAIL / "bati.gpkg", layer="bati", ignore_geometry=True).set_index("id_source").sous_categorie
    poi = gpd.read_file(TRAVAIL / "tefenua.gpkg", layer="points_interet").to_crs(bd.crs)
    poi["geometry"] = poi.geometry.force_2d()
    dedans = gpd.sjoin(poi[["nom", "sous_categorie", "geometry"]], bd[["id_bati", "geometry"]], predicate="within")
    dedans = {k: g for k, g in dedans.groupby("id_bati")}

    r, bilan = [], {"batiments": len(bd), "nom": 0, "usage": 0, "par_point_d_interet": 0}
    for b in bd.itertuples():
        liste, u = noms(b.nom), usage(source.get(b.id_source))
        if b.id_bati in dedans and not (liste and u):
            g = dedans[b.id_bati]
            u2 = {usage(c) for c in g.sous_categorie} - {""}
            bilan["par_point_d_interet"] += 1
            liste = liste or list(dict.fromkeys(n for t in g.nom for n in noms(t)))
            u = u or (u2.pop() if len(u2) == 1 else "")
        bilan["nom"] += bool(liste)
        bilan["usage"] += bool(u)
        r.append(fiche(b, liste, u))
    osm = gpd.read_file(PRODUITS / "batiments_osm.gpkg")
    o = [fiche(b, noms(b.nom), "") for b in osm.itertuples()]
    connus = [sum(bool(x["noms"] or x["usage"]) for x in l) for l in (r, o)]
    bilan |= {"cliquables": connus[0], "osm": len(osm), "osm_cliquables": connus[1]}
    for nom, x in (("usages", r), ("usages_osm", o)):
        (PRODUITS / "unreal" / f"{nom}.json").write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    (RAPPORTS / "usages.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
