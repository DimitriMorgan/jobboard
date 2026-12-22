"""Contrôle les deux reliefs par des points indépendants et cherche mieux que le 2013 hors LiDAR.

1. Points cotés de la BD carto, sans ceux qui viennent du LiDAR (ils sont tirés du MNT 2015).
2. Sur les pentes du pilote couvertes par le LiDAR : le relief 2013, le 2013 recalé, et un relief
   reconstruit depuis les courbes, talus et points cotés sont comparés au 2015.
Sorties : docs/rapports/relief_complement.json et relief_complement.png
"""
import json

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.windows import from_bounds
from scipy.interpolate import LinearNDInterpolator, RegularGridInterpolator
from scipy.ndimage import distance_transform_edt

from commun import COUCHES, CRS_TRAVAIL, MNT_2013, MNT_2015, PILOTE, RAPPORTS

PAS = 2.0


def stats(e):
    e = e[np.isfinite(e)]
    if e.size < 20:
        return {"n": int(e.size)}
    m = np.median(e)
    return {"n": int(e.size), "mediane": round(float(m), 2),
            "nmad": round(float(1.4826 * np.median(np.abs(e - m))), 2),
            "rmse": round(float(np.sqrt((e.astype("float64") ** 2).mean())), 2),
            "p5": round(float(np.percentile(e, 5)), 2), "p95": round(float(np.percentile(e, 95)), 2)}


def echantillonner(chemin, xy):
    with rasterio.open(chemin) as d:
        v = np.array([x[0] for x in d.sample(xy)], "float64")
        b = d.bounds
        dedans = (xy[:, 0] > b.left) & (xy[:, 0] < b.right) & (xy[:, 1] > b.bottom) & (xy[:, 1] < b.top)
        v[(v == d.nodata) | (v < -90) | (v > 2300) | ~dedans] = np.nan
    return v


def lire_fenetre(chemin, e, forme):
    with rasterio.open(chemin) as d:
        a = d.read(1, window=from_bounds(*e, d.transform), out_shape=forme, masked=True, boundless=True,
                   resampling=Resampling.average if d.res[0] < PAS else Resampling.nearest)
    return a.astype("float32").filled(np.nan)


def main():
    rap = {}
    pts = gpd.read_file(COUCHES, layer="points_cotes").to_crs(CRS_TRAVAIL)
    xy, z = np.c_[pts.geometry.x, pts.geometry.y], pts.geometry.z.to_numpy()
    v15, v13 = echantillonner(MNT_2015, xy), echantillonner(MNT_2013, xy)
    rap["points_cotes"] = {}
    for mode in ("LIDAR", "PVA", "PVS"):
        m = (pts.mode_acq == mode).to_numpy()
        rap["points_cotes"][mode] = {
            "2015": stats((v15 - z)[m]), "2013": stats((v13 - z)[m]),
            "2013_par_altitude": {f"{a}-{b}": stats((v13 - z)[m & (z >= a) & (z < b)])
                                  for a, b in ((0, 20), (20, 200), (200, 1000), (1000, 2300))}}
    i = int(np.argmax(z))
    rap["orohena"] = {"attendu_m": 2241, "point_cote_m": round(float(z[i]), 2), "mode": pts.mode_acq[i],
                      "x": round(float(xy[i, 0]), 1), "y": round(float(xy[i, 1]), 1),
                      "mnt_2013_au_point_m": float(v13[i])}

    # Relief reconstruit sur le pilote, avec une marge pour que les bords soient bien triangulés.
    t = Transformer.from_crs("EPSG:4326", CRS_TRAVAIL, always_xy=True)
    x0, y0, x1, y1 = [float(round(c)) for c in t.transform_bounds(*PILOTE)]
    e = (x0, y0, x0 + PAS * ((x1 - x0) // PAS), y0 + PAS * ((y1 - y0) // PAS))
    forme = (int((e[3] - e[1]) / PAS), int((e[2] - e[0]) / PAS))
    lignes = gpd.read_file(COUCHES, layer="lignes_relief").to_crs(CRS_TRAVAIL)
    marge = shapely.box(e[0] - 300, e[1] - 300, e[2] + 300, e[3] + 300)
    lignes = lignes[lignes.intersects(marge)]
    # Un sommet tous les 5 m au plus : sans cela le maillage saute les longs segments.
    co = shapely.get_coordinates(shapely.segmentize(lignes.geometry.values, 5.0), include_z=True)
    dens = shapely.get_coordinates(lignes.geometry.values, include_z=True)
    libre = pts[(pts.mode_acq != "LIDAR").to_numpy() & pts.intersects(marge).to_numpy()]
    semis = np.vstack([co, dens, np.c_[libre.geometry.x, libre.geometry.y, libre.geometry.z]])
    semis = semis[np.isfinite(semis).all(1) & (semis[:, 2] > -5)]
    _, u = np.unique(np.round(semis[:, :2], 1), axis=0, return_index=True)
    semis = semis[u]
    gx = e[0] + PAS * (np.arange(forme[1]) + 0.5)
    gy = e[3] - PAS * (np.arange(forme[0]) + 0.5)
    X, Y = np.meshgrid(gx, gy)
    orig = semis.mean(0)
    recon = LinearNDInterpolator(semis[:, :2] - orig[:2], semis[:, 2])(X - orig[0], Y - orig[1])

    a15 = lire_fenetre(MNT_2015, e, forme)
    # 2013 : interpolation bilinéaire entre centres de mailles, avec et sans le décalage mesuré.
    with rasterio.open(MNT_2013) as d:
        w = from_bounds(e[0] - 50, e[1] - 50, e[2] + 50, e[3] + 50, d.transform).round_lengths().round_offsets()
        b = d.read(1, window=w, masked=True).astype("float32").filled(np.nan)
        T = d.window_transform(w)
    cx = T.c + T.a * (np.arange(b.shape[1]) + 0.5)
    cy = T.f + T.e * (np.arange(b.shape[0]) + 0.5)
    interp = RegularGridInterpolator((cy[::-1], cx), b[::-1], bounds_error=False)
    dec = json.loads((RAPPORTS / "relief.json").read_text(encoding="utf-8"))["decalage_horizontal"]
    a13 = interp((Y, X))
    a13r = interp((Y - dec["nord_m"], X - dec["est_m"]))

    gyy, gxx = np.gradient(a15, PAS)
    pente = np.degrees(np.arctan(np.hypot(gxx, gyy)))
    commun = np.isfinite(a15) & np.isfinite(a13) & np.isfinite(a13r) & np.isfinite(recon) & (a15 > 1)
    rap["candidats_hors_lidar"] = {"semis": len(semis), "surface_testee_km2": round(float(commun.sum() * PAS ** 2 / 1e6), 2)}
    for nom, c in (("mnt_2013", a13), ("mnt_2013_recale", a13r), ("reconstruit_bd_carto", recon)):
        rap["candidats_hors_lidar"][nom] = {
            f"pente {p}-{q}": stats((c - a15)[commun & (pente >= p) & (pente < q)])
            for p, q in ((0, 5), (5, 15), (15, 30), (30, 90), (0, 90))}
    terre = np.isfinite(a13)
    manque = terre & ~np.isfinite(a15)
    # Les bâtiments découpés font de petits trous ; au-delà de 60 m du LiDAR, c'est hors levé.
    loin = manque & (distance_transform_edt(manque, sampling=PAS) > 60)
    rap["pilote"] = {"terre_km2": round(float(terre.sum() * PAS ** 2 / 1e6), 2),
                     "sans_lidar_part_de_la_terre": round(float(manque.sum() / terre.sum()), 3),
                     "coeur_des_grands_trous_part": round(float(loin.sum() / terre.sum()), 3)}
    (RAPPORTS / "relief_complement.json").write_text(json.dumps(rap, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rap, indent=1, ensure_ascii=False))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def ombre(a):
        gy_, gx_ = np.gradient(a, PAS)
        n = np.sqrt(gx_ ** 2 + gy_ ** 2 + 1)
        return (-gx_ * 0.5 + gy_ * 0.5 + 0.7) / n

    s = (slice(int(forme[0] * .55), None), slice(int(forme[1] * .45), None))
    fig, ax = plt.subplots(1, 3, figsize=(18, 6.2))
    for x, a, n in zip(ax, (a15, a13, recon), ("LiDAR 2015 (vide : bâtiments, hors levé)", "MNT 2013, mètres entiers",
                                              "Reconstruit : courbes, talus, points cotés")):
        x.imshow(ombre(a[s]), cmap="gray", vmin=0, vmax=1)
        x.set_title(n)
        x.set_axis_off()
    fig.savefig(RAPPORTS / "relief_complement.png", dpi=90, bbox_inches="tight")


if __name__ == "__main__":
    main()
