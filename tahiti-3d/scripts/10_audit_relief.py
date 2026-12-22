"""Compare les reliefs 2013 et 2015 sur leur recouvrement et cherche le point culminant.

Écarts dh = 2013 - 2015, le 2015 étant moyenné sur la grille du 2013.
Sorties : docs/rapports/relief.json et docs/rapports/relief_ecarts.png
"""
import json

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from scipy.ndimage import distance_transform_edt, maximum_filter
from scipy.optimize import least_squares

from commun import MNT_2013, MNT_2015, RAPPORTS


def lire(ds):
    """Valeurs aberrantes et nodata -> NaN. Aucun relief de Tahiti n'est hors [-100, 2300] m."""
    a = ds.read(1, masked=True).astype("float32").filled(np.nan)  # le 2013 est en entiers
    a[(a < -100) | (a > 2300)] = np.nan
    return a


def stats(d):
    d = d[np.isfinite(d)]
    if d.size == 0:
        return {"n": 0}
    med = float(np.median(d))
    q = np.percentile(d, [1, 5, 95, 99])
    return {"n": int(d.size), "moyenne": float(d.mean()), "mediane": med,
            "ecart_type": float(d.std()), "rmse": float(np.sqrt((d.astype("float64") ** 2).mean())),
            "nmad": float(1.4826 * np.median(np.abs(d - med))),
            "p1": float(q[0]), "p5": float(q[1]), "p95": float(q[2]), "p99": float(q[3]),
            "min": float(d.min()), "max": float(d.max())}


def par_classe(dh, valeur, bornes):
    return {f"{a}-{b}": stats(dh[(valeur >= a) & (valeur < b)]) for a, b in zip(bornes, bornes[1:])}


def decalage_horizontal(dh, pente, exposition):
    """Nuth & Kääb (2011) : un décalage planimétrique se lit dans dh / tan(pente) selon l'exposition."""
    ok = np.isfinite(dh) & (pente > 10) & (pente < 60) & (np.abs(dh) < 50)
    if ok.sum() < 1000:
        return None
    y = dh[ok] / np.tan(np.radians(pente[ok]))
    asp = np.radians(exposition[ok])
    centres, medianes = [], []
    for k in range(36):
        s = (asp >= np.radians(10 * k)) & (asp < np.radians(10 * k + 10))
        if s.sum() > 30:
            centres.append(np.radians(10 * k + 5))
            medianes.append(np.median(y[s]))
    c, m = np.array(centres), np.array(medianes)
    r = least_squares(lambda p: p[0] * np.sin(c) + p[1] * np.cos(c) + p[2] - m, [0, 0, 0])
    # L'ajustement donne le déplacement subi par le 2013 ; la correction est son opposé.
    return {"est_m": -float(r.x[0]), "nord_m": -float(r.x[1]), "residu_m": float(np.std(r.fun)),
            "lecture": "déplacer le 2013 de ce vecteur l'aligne sur le 2015"}


def description(ds):
    a = ds.tags()
    return {"crs": str(ds.crs), "pas_m": ds.res, "taille_px": [ds.width, ds.height],
            "type": ds.dtypes[0], "nodata": ds.nodata, "emprise": list(ds.bounds), "etiquettes": a}


def main():
    RAPPORTS.mkdir(parents=True, exist_ok=True)
    rap = {}
    with rasterio.open(MNT_2013) as a, rasterio.open(MNT_2015) as b:
        rap["mnt_2013"], rap["mnt_2015"] = description(a), description(b)
        z13 = lire(a)
        with WarpedVRT(b, crs=a.crs, transform=a.transform, width=a.width, height=a.height,
                       resampling=Resampling.average, nodata=b.nodata) as v:
            z15 = lire(v)
        T, pas, crs = a.transform, a.res, a.crs

        # Point culminant de chaque relief, à pleine résolution.
        vers_geo = Transformer.from_crs(crs, "EPSG:4687", always_xy=True)
        pics = np.isfinite(z13) & (np.nan_to_num(z13, nan=-1) == maximum_filter(np.nan_to_num(z13, nan=-1), 101))
        l, c = np.where(pics & (z13 > 1000))
        rap["sommets_2013"], vus = [], []
        for i in np.argsort(z13[l, c])[::-1]:
            x, y = T * (c[i] + 0.5, l[i] + 0.5)
            if any(np.hypot(x - u, y - w) < 500 for u, w in vus):  # même sommet, plateau de cellules égales
                continue
            if len(vus) == 8:
                break
            vus.append((x, y))
            lon, lat = vers_geo.transform(x, y)
            rap["sommets_2013"].append({"z": round(float(z13[l[i], c[i]]), 2), "x": x, "y": y,
                                        "lon": round(lon, 6), "lat": round(lat, 6)})

    dh = z13 - z15
    commun = np.isfinite(dh)
    gy, gx = np.gradient(z15, pas[1], pas[0])
    pente = np.degrees(np.arctan(np.hypot(gx, gy)))
    # Exposition : direction de la descente, 0 = nord, sens horaire (gy croît vers le sud).
    expo = np.degrees(np.arctan2(-gx, gy)) % 360
    # Distance au bord interne du 2015 : c'est là que se fera le raccord.
    bord = distance_transform_edt(np.isfinite(z15), sampling=(pas[1], pas[0]))
    rap["recouvrement_km2"] = float(commun.sum() * pas[0] * pas[1] / 1e6)
    rap["dh_global"] = stats(dh)
    rap["dh_par_pente_deg"] = par_classe(dh, pente, [0, 5, 15, 30, 45, 90])
    rap["dh_par_altitude_m"] = par_classe(dh, z15, [-10, 1, 10, 50, 200, 500, 1000, 2300])
    contact = np.isfinite(z13) & ~np.isfinite(z15)
    pres = distance_transform_edt(~contact, sampling=(pas[1], pas[0]))
    rap["dh_par_distance_au_raccord_m"] = par_classe(dh, pres, [0, 25, 50, 100, 200, 500, 1e6])
    rap["decalage_horizontal"] = decalage_horizontal(dh, pente, expo)
    rap["part_2015_interieure_px"] = int((bord > 0).sum())
    (RAPPORTS / "relief.json").write_text(json.dumps(rap, indent=2, ensure_ascii=False))
    print(json.dumps({k: rap[k] for k in ("recouvrement_km2", "dh_global", "decalage_horizontal",
                                          "sommets_2013")}, indent=2, ensure_ascii=False))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pas_v = max(1, max(dh.shape) // 2000)
    fig, ax = plt.subplots(figsize=(11, 8))
    im = ax.imshow(dh[::pas_v, ::pas_v], cmap="RdBu_r", vmin=-15, vmax=15)
    fig.colorbar(im, label="altitude 2013 - 2015 (m)")
    ax.set_title("Écart entre les reliefs 2013 et 2015")
    ax.set_axis_off()
    fig.savefig(RAPPORTS / "relief_ecarts.png", dpi=110, bbox_inches="tight")


if __name__ == "__main__":
    main()
