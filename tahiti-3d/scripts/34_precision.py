"""Mesure la précision de la maquette telle qu'elle est affichée, avec des données jamais utilisées pour la faire.

- Terrain : les triangles des tuiles glTF contre les points cotés de photogrammétrie. En zone 2013, seuls les
  20 % mis de côté par 30_relief.py comptent. En zone LiDAR, aucun point n'a servi : tous comptent.
- Bâtiments : bord du toit reconstruit au LiDAR contre altitude du contour (photogrammétrie, indépendante).
- Toits percés : le terrain affiché ne doit pas dépasser le toit affiché, sous l'emprise.
- Clic : au centre de chaque bâtiment, la table doit rendre le bon identifiant.
Sorties : docs/rapports/precision.json, pires_ecarts.csv
"""
import importlib
import json
import struct

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import from_origin

import maillage
from commun import (CARRE, CARRE_X0, CARRE_Y0, CRS_TRAVAIL, HORIZON_NX, HORIZON_NY, HORIZON_X0, HORIZON_Y0,
                    ORIGINE, PAS_H, PILOTE, PRODUITS, RAPPORTS, SOURCES_RELIEF)

GLTF = PRODUITS / "gltf"


def lire_glb(chemin):
    """Pour chaque matériau : sommets (est, nord, altitude), triangles, code de provenance."""
    b = chemin.read_bytes()
    n = struct.unpack("<I", b[12:16])[0]
    g, corps = json.loads(b[20:20 + n]), b[28 + n:]
    for p in g["meshes"][0]["primitives"]:
        lu = []
        for i, k in ((p["attributes"]["POSITION"], 3), (p["indices"], 3), (p["attributes"]["COLOR_0"], 4)):
            a = g["accessors"][i]
            d = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]]
            n = a["count"] * (1 if a["type"] == "SCALAR" else k)
            lu.append(np.frombuffer(corps, d, n, g["bufferViews"][a["bufferView"]]["byteOffset"]).reshape(-1, k))
        s, t, c = lu
        yield np.c_[s[:, 0], -s[:, 2], s[:, 1]], t, c[:, 0]


def altitude_maquette(tuile, x, y, cote):
    """Altitude du maillage affiché sous chaque point, comme le ferait un clic à la verticale."""
    r = np.full(len(x), np.nan)
    s, t, _ = next(lire_glb(GLTF / tuile["fichier"]))
    v = s[t].astype("f8")
    bas, haut = v[:, :, :2].min(1), v[:, :, :2].max(1)
    for k, (a, b) in enumerate(zip(x - tuile["est"], y - tuile["nord"])):
        c = v[(bas[:, 0] <= a) & (haut[:, 0] >= a) & (bas[:, 1] <= b) & (haut[:, 1] >= b)]
        d = (c[:, 1, 1] - c[:, 2, 1]) * (c[:, 0, 0] - c[:, 2, 0]) + (c[:, 2, 0] - c[:, 1, 0]) * (c[:, 0, 1] - c[:, 2, 1])
        c, d = c[np.abs(d) > 1e-9], d[np.abs(d) > 1e-9]
        u = ((c[:, 1, 1] - c[:, 2, 1]) * (a - c[:, 2, 0]) + (c[:, 2, 0] - c[:, 1, 0]) * (b - c[:, 2, 1])) / d
        w = ((c[:, 2, 1] - c[:, 0, 1]) * (a - c[:, 2, 0]) + (c[:, 0, 0] - c[:, 2, 0]) * (b - c[:, 2, 1])) / d
        ok = (u >= -1e-6) & (w >= -1e-6) & (u + w <= 1 + 1e-6)
        if ok.any():
            r[k] = (u * c[:, 0, 2] + w * c[:, 1, 2] + (1 - u - w) * c[:, 2, 2])[ok].max()
    return r


def stats(e):
    e = np.asarray(e, "f8")
    e = e[np.isfinite(e)]
    if e.size < 5:
        return {"n": int(e.size)}
    m = np.median(e)
    return {"n": int(e.size), "biais": round(float(m), 2), "nmad": round(float(1.4826 * np.median(np.abs(e - m))), 2),
            "rmse": round(float(np.sqrt(np.mean(e ** 2))), 2), "a_moins_1m": round(float(np.mean(np.abs(e) <= 1)), 3),
            "a_moins_2m": round(float(np.mean(np.abs(e) <= 2)), 3), "pire": round(float(e[np.argmax(np.abs(e))]), 1)}


def terrain():
    p = pd.DataFrame(importlib.import_module("30_relief").points_cotes(), columns=["x", "y", "z", "reserve"])
    X1, Y1 = HORIZON_X0 + HORIZON_NX * PAS_H, HORIZON_Y0 + HORIZON_NY * PAS_H
    p = p[(p.x > HORIZON_X0) & (p.x < X1) & (p.y > HORIZON_Y0) & (p.y < Y1)].reset_index(drop=True)
    p["carre"] = p.x.between(CARRE_X0 + 1, CARRE_X0 + CARRE - 1) & p.y.between(CARRE_Y0 + 1, CARRE_Y0 + CARRE - 1)
    for nom, k in (("relief_pilote_source.tif", p.carre), ("relief_horizon_source.tif", ~p.carre)):
        with rasterio.open(PRODUITS / nom) as s:
            p.loc[k, "source"] = [v[0] for v in s.sample(p.loc[k, ["x", "y"]].to_numpy())]
    p = p[(p.reserve == 1) | ~p.source.isin([3, 7])].copy()
    p["maquette"] = np.nan
    for t in json.loads((GLTF / "terrain.json").read_text(encoding="utf-8"))["tuiles"]:
        h = t["fichier"].startswith("horizon")
        d = 4096 if h else 256
        k = p.x.between(t["est"] - d, t["est"] + d, inclusive="left") & p.y.between(t["nord"] - d, t["nord"] + d, inclusive="left") & (p.carre != h)
        if k.any():
            p.loc[k, "maquette"] = altitude_maquette(t, p.x[k].to_numpy(), p.y[k].to_numpy(), d)
    p["ecart"] = p.maquette - p.z
    r = {}
    moorea = p.x < 215000
    for zone, k in (("carré du pilote (tuiles à 1 m)", p.carre), ("reste de Tahiti (horizon, 8 m)", ~p.carre & ~moorea), ("Moorea (horizon, 8 m)", moorea)):
        r[zone] = {SOURCES_RELIEF[int(s)]: stats(p.ecart[k & (p.source == s)]) for s in sorted(p.source[k].dropna().unique())}
    r["zone 2013 par altitude"] = {f"{a} à {b} m": stats(p.ecart[(p.source == 3) & ~moorea & (p.z >= a) & (p.z < b)])
                                   for a, b in ((0, 100), (100, 300), (300, 1000), (1000, 2300))}
    pires = p[np.isfinite(p.ecart) & ~moorea].sort_values("ecart", key=np.abs, ascending=False).head(40)
    lon, lat = Transformer.from_crs(CRS_TRAVAIL, "EPSG:4326", always_xy=True).transform(pires.x, pires.y)
    pires.assign(lon=np.round(lon, 6), lat=np.round(lat, 6), source=pires.source.map(lambda s: SOURCES_RELIEF[int(s)])).round({"z": 2, "maquette": 2, "ecart": 2})[
        ["lon", "lat", "z", "maquette", "ecart", "source", "carre"]].rename(columns={"z": "point_cote"}).to_csv(RAPPORTS / "pires_ecarts.csv", index=False, encoding="utf-8")
    return r


def batiments():
    d = gpd.read_file(PRODUITS / "batiments.gpkg")
    pilote = gpd.GeoSeries([shapely.box(*PILOTE)], crs="EPSG:4326").to_crs(CRS_TRAVAIL).iloc[0]
    d = d[d.geometry.centroid.within(pilote)]
    l = d[(d.source_hauteur == "lidar_2015") & d.z_contour.notna()]
    e = (l.z_rive - l.z_contour).astype(float)
    r = {"bord du toit LiDAR moins contour": stats(e)}
    for a, b in ((0, 50), (50, 200), (200, 1000), (1000, 1e5)):
        k = l.surface_m2.between(a, b)
        r[f"  dont {a} à {int(b)} m²"] = stats(e[k])
    return r


def perces():
    """Bâtiments du carré dont le terrain affiché traverse le toit affiché : les deux maillages sont lus tous les mètres sous l'emprise."""
    d = pd.concat([gpd.read_file(PRODUITS / f"{n}.gpkg", columns=["id_bati"]) for n in ("batiments", "batiments_osm")], ignore_index=True)
    qui = rasterize(zip(d.geometry, range(1, len(d) + 1)), (CARRE, CARRE), transform=from_origin(CARRE_X0, CARRE_Y0 + CARRE, 1, 1), dtype="int32")
    i, j = np.nonzero(qui)
    p, qui, toit = np.c_[CARRE_X0 + j + .5, CARRE_Y0 + CARRE - i - .5], qui[i, j] - 1, np.full(len(i), np.nan)
    for t in json.loads((GLTF / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        v = maillage.lire_glb(GLTF / t["fichier"]) + [t["est"], t["nord"], 0]
        k = np.flatnonzero(((p > v[:, :, :2].min((0, 1))) & (p < v[:, :, :2].max((0, 1)))).all(1))
        toit[k] = np.fmax(toit[k], maillage.altitudes(p[k], v))
    e = maillage.Sol()(p) - toit
    part = pd.Series(np.where(np.isfinite(e), e > 0, np.nan)).groupby(qui).mean().dropna()
    pire = pd.Series(e).groupby(qui).max()[part.index]
    k = part > 0
    return {"batiments": len(part), "perces": int(k.sum()), "sur_plus_du_quart": int((part > .25).sum()), "de_plus_de_50_cm": int((pire > .5).sum()),
            "pires": {d.id_bati[n]: round(float(v), 2) for n, v in pire[k].nlargest(10).items()}}


def clic():
    """Même calcul que l'application : point -> contour, dans la table en cm lue par Unreal."""
    t = json.loads((PRODUITS / "unreal" / "batiments.json").read_text(encoding="utf-8"))
    poly = [shapely.make_valid(shapely.Polygon(np.array(b["p"]).reshape(-1, 2))) for b in t]
    g = gpd.read_file(PRODUITS / "batiments.gpkg").set_index("id_bati").geometry
    c = shapely.get_coordinates(shapely.point_on_surface(g.loc[[b["id"] for b in t]].values))
    q = shapely.points(np.c_[c[:, 0] - ORIGINE[0], ORIGINE[1] - c[:, 1]] * 100)
    i, j = shapely.STRtree(poly).query(q, predicate="intersects")
    bons = len(set(i[i == j]))
    return {"batiments": len(t), "retrouves": bons, "points_dans_deux_contours": int((np.bincount(i, minlength=len(t)) > 1).sum())}


if __name__ == "__main__":
    r = {"terrain": terrain(), "batiments": batiments(), "toits_perces_par_le_terrain": perces(), "clic": clic()}
    (RAPPORTS / "precision.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(r, indent=1, ensure_ascii=False))
