"""Reconstruit la forme des toits à partir du LiDAR, avec roofer (3DBAG, GPLv3, exécuté par Docker).

1. Emprises : tous les bâtiments de la BD carto dans le carré du pilote, plus ceux qu'OpenStreetMap
   est seul à connaître (dans une couche séparée : licence ODbL).
2. Points : le SHOM range toits et arbres dans une même classe. Un point est gardé comme toit s'il
   repose, avec ses voisins, sur une surface plane.
3. roofer ajuste des pans de toit et produit un volume par bâtiment.
Sorties : data/travail/emprises.gpkg, data/travail/toits/*.city.jsonl
Usage : python scripts/31_toits.py [emprises] [points] [roofer]   (sans argument : tout)
Sans Docker : python scripts/31_toits.py emprises points archive (déballe les toits de calculs/)
"""
import importlib
import shutil
import subprocess
import sys
import tarfile
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import laspy
import numba
import numpy as np
import pandas as pd
import rasterio
import shapely
from rasterio.features import rasterize
from scipy.spatial import cKDTree
from shapely.geometry import box

from commun import (BATI, CARRE, CARRE_X0, CARRE_Y0, CRS_TRAVAIL, LIDAR, OVERTURE, PRODUITS, RACINE, SURSOL,
                    TRAVAIL)

EMPRISES = TRAVAIL / "emprises.gpkg"
POINTS, TOITS = TRAVAIL / "toits_points", TRAVAIL / "toits"
IMAGE = "3dgi/roofer:v1.1.0-beta.2"
EPAISSEUR_MAX = 0.12       # m : écart type des 12 voisins à leur plan ; au-delà, feuillage
HAUTEUR_MIN = 1.8          # m au-dessus du sol : écarte voitures, murets, buissons
SURFACE_MIN = 0.5          # m² : en dessous, une erreur de saisie
SANS_DONNEE_MAX = 0.6      # part de l'emprise sans point de toit au-delà de laquelle roofer renonce
OSM_SURFACE_MIN = 50       # m² : en dessous, un bâtiment vu par OSM seul est trop incertain
OSM_RECOUVREMENT_MAX = 0.5  # part déjà couverte par la BD carto ; ce qui dépasse seul est ajouté
CARRE_BOX = box(CARRE_X0, CARRE_Y0, CARRE_X0 + CARRE, CARRE_Y0 + CARRE)


def polygones(gdf):
    """Un polygone valide par ligne, trous compris. Une emprise en plusieurs morceaux donne plusieurs lignes."""
    gdf = gdf.assign(geometry=shapely.make_valid(shapely.force_2d(gdf.geometry.values)))
    gdf = gdf.explode(index_parts=False)
    gdf = gdf[(gdf.geom_type == "Polygon") & (gdf.area > SURFACE_MIN)]
    return gdf.assign(partie=gdf.groupby("id_source").cumcount())


def emprises():
    audit = importlib.import_module("20_audit_batiments")
    g = gpd.read_file(BATI, layer="bati").to_crs(CRS_TRAVAIL)
    g = g[g.geometry.representative_point().within(CARRE_BOX)].set_index("id_source", drop=False)
    z = audit.z_du_contour(g)
    g = g[["id_source", "nom", "categorie", "mode_acq", "geometry"]].assign(
        z_contour=z.z_mediane, contour_sans_z=(z.nb_sommets == 0) | z.z_nul.fillna(True).astype(bool)).reset_index(drop=True)
    bd = polygones(g)
    bd["id_bati"] = "BD" + bd.id_source.astype(str) + np.where(bd.partie > 0, "_" + bd.partie.astype(str), "")

    o = gpd.read_file(OVERTURE, layer="batiments").to_crs(CRS_TRAVAIL)
    o = o[o.geometry.representative_point().within(CARRE_BOX)].reset_index(drop=True)
    o["geometry"] = shapely.make_valid(o.geometry.values)
    union = shapely.union_all(bd.geometry.values)
    part = shapely.area(shapely.intersection(o.geometry.values, union)) / o.area
    o = o[(o.area > OSM_SURFACE_MIN) & (part < OSM_RECOUVREMENT_MAX)]
    o["geometry"] = shapely.difference(o.geometry.values, shapely.buffer(union, 0.05))
    o = o.rename(columns={"id": "id_source"})
    garder = [c for c in ("id_source", "names", "height", "num_floors", "geometry") if c in o]
    osm = polygones(o[garder])
    osm = osm[(osm.area > 10) & (shapely.area(shapely.buffer(osm.geometry.values, -1)) > 0)]    # sans liserés
    osm["id_bati"] = "OSM" + osm.id_source.astype(str).str.replace("-", "") + "_" + osm.partie.astype(str)

    zr = rasterio.open(PRODUITS / "relief_pilote.tif")
    relief, T = zr.read(1), ~zr.transform
    for d, nom in ((bd, "bdcarto"), (osm, "osm")):
        s = [sol_autour(p, relief, T) for p in d.geometry]
        d["z_sol"], d["z_bas"] = np.array(s).T
        d.to_file(EMPRISES, layer=nom, driver="GPKG")
        print(nom, ":", len(d), "emprises,", d.id_source.nunique(), "objets source")


def sol_autour(p, relief, T):
    """Médiane et minimum du terrain le long du contour, lu tous les mètres. Au-dessus de l'eau
    (passerelles, pontons), la hauteur se compte depuis le niveau de la mer, pas depuis le fond."""
    b = shapely.get_coordinates(shapely.segmentize(p.exterior, 1.0))
    c, l = T * (b[:, 0], b[:, 1])
    v = relief[np.clip(np.floor(l).astype(int), 0, relief.shape[0] - 1),
               np.clip(np.floor(c).astype(int), 0, relief.shape[1] - 1)]
    v = np.maximum(v, 0)
    return round(float(np.median(v)), 2), round(float(v.min()), 2)


@numba.njit(parallel=True, cache=True)
def epaisseur(p, voisins):
    """Écart type des voisins perpendiculairement à leur plan (plus petite valeur propre de la covariance)."""
    r = np.empty(len(voisins), "f4")
    for i in numba.prange(len(voisins)):
        q = p[voisins[i]]
        m = np.zeros(3)
        for v in q:
            m += v
        m /= len(q)
        c = np.zeros((3, 3))
        for v in q:
            d = v - m
            for a in range(3):
                for b in range(3):
                    c[a, b] += d[a] * d[b]
        r[i] = np.sqrt(max(np.linalg.eigvalsh(c / len(q))[0], 0))
    return r


def points():
    """Écrit un .laz par dalle : classe 2 le sol, classe 6 les toits."""
    if POINTS.exists():
        shutil.rmtree(POINTS)
    POINTS.mkdir(parents=True)
    e = pd.concat([gpd.read_file(EMPRISES, layer=c)[["geometry"]] for c in ("bdcarto", "osm")])
    with rasterio.open(PRODUITS / "relief_pilote.tif") as s:
        relief, T = s.read(1), s.transform
    dedans = rasterize([(g, 1) for g in shapely.buffer(e.geometry.values, 0.3)], (2 * relief.shape[0], 2 * relief.shape[1]),
                       transform=T * rasterio.Affine.scale(0.5), dtype="uint8")
    total = {"sursol dans une emprise": 0, "toit": 0}
    for f in sorted(SURSOL.glob("*.laz")):
        las = laspy.read(f)
        x, y, z = (np.asarray(v) for v in (las.x, las.y, las.z))
        c, l = ~T * (x, y)
        ok = (c >= 0) & (l >= 0) & (c < relief.shape[1]) & (l < relief.shape[0])
        ok[ok] = dedans[(2 * l[ok]).astype(int), (2 * c[ok]).astype(int)] == 1
        ok[ok] = z[ok] - relief[l[ok].astype(int), c[ok].astype(int)] > HAUTEUR_MIN
        if ok.sum() < 50:
            continue
        p = np.c_[x[ok] - x.min(), y[ok] - y.min(), z[ok]]
        plan = epaisseur(p, cKDTree(p).query(p, 12, workers=-1)[1]) < EPAISSEUR_MAX
        total["sursol dans une emprise"] += len(p)
        total["toit"] += int(plan.sum())
        toit = np.c_[x[ok], y[ok], z[ok]][plan]
        sol = LIDAR / "sol" / f.name
        g = np.empty((0, 3))
        if sol.exists():
            s = laspy.read(sol)
            k = np.asarray(s.classification) == 101
            g = np.c_[np.asarray(s.x)[k], np.asarray(s.y)[k], np.asarray(s.z)[k]][::3]    # 3 points/m² suffisent
        h = laspy.LasHeader(point_format=6, version="1.4")
        tout = np.r_[toit, g]
        h.offsets, h.scales = np.floor(tout.min(0)), [0.01] * 3
        h.add_crs(las.header.parse_crs())
        r = laspy.LasData(h)
        r.x, r.y, r.z = tout.T
        r.classification = np.r_[np.full(len(toit), 6, "u1"), np.full(len(g), 2, "u1")]
        r.write(POINTS / f.name)
        print(f.name, len(p), "->", len(toit), flush=True)
    print(total)


def archive():
    if TOITS.exists():
        shutil.rmtree(TOITS)
    for f in (RACINE / "calculs").glob("toits_*.tar.xz"):
        with tarfile.open(f) as t:
            t.extractall(TOITS, filter="data")


def roofer():
    if TOITS.exists():
        shutil.rmtree(TOITS)
    TOITS.mkdir()
    for couche in ("bdcarto", "osm"):
        subprocess.run([
            "docker", "run", "--rm", "-v", f"{TRAVAIL}:/d", IMAGE, "--id-attribute", "id_bati",
            "--polygon-source-layer", couche, "--h-terrain-attribute", "z_sol", "--h-terrain-strategy", "user",
            "--no-clip-terrain", "--lod12", "--lod22", "--max-nodata-fraction", str(SANS_DONNEE_MAX), "--jobs", "4",
            "/d/toits_points", "/d/emprises.gpkg", f"/d/toits/{couche}"], check=True)


if __name__ == "__main__":
    for etape in sys.argv[1:] or ["emprises", "points", "roofer"]:
        {"emprises": emprises, "points": points, "roofer": roofer, "archive": archive}[etape]()
