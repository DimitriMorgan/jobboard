"""Contrôle le fond marin : relief du Pays et MNT côtier du SHOM, face aux points LiDAR bruts du SHOM.

Les points bruts servent de référence sous l'eau, indépendamment du relief du Pays qui en est tiré.
Sortie : docs/rapports/fond_marin.json
"""
import json
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import laspy
import numpy as np
import py7zr
import rasterio
from pyproj import Transformer
from rasterio.windows import from_bounds

from commun import BRUT, CRS_TRAVAIL, LIDAR, MNT_2015, RAPPORTS

SOL_EMERGE = 101           # classe SHOM ; les autres points de sol sont sous l'eau
PAR_DALLE = 150_000        # tirage au hasard, suffisant pour des médianes au centimètre
TRANCHES = [(-2, -0.5), (-5, -2), (-10, -5), (-20, -10), (-40, -20)]


def stats(e):
    e = e[np.isfinite(e)]
    m = np.median(e)
    return {"n": int(e.size), "mediane": round(float(m), 2),
            "nmad": round(float(1.4826 * np.median(np.abs(e - m))), 2)}


def lire(raster, col, lig):
    ok = (col >= 0) & (lig >= 0) & (col < raster.shape[1]) & (lig < raster.shape[0])
    v = np.full(col.size, np.nan)
    v[ok] = raster[lig[ok].astype(int), col[ok].astype(int)]
    return v


def dalle(fichier):
    with laspy.open(fichier) as f:
        p = f.read()
    x, y, z, c = map(np.asarray, (p.x, p.y, p.z, p.classification))
    i = np.random.default_rng(1).permutation(x.size)[:PAR_DALLE]
    x, y, z, c = x[i], y[i], z[i], c[i]
    with rasterio.open(MNT_2015) as s:
        w = from_bounds(x.min() - 2, y.min() - 2, x.max() + 2, y.max() + 2, s.transform)
        w = w.round_offsets().round_lengths()
        a = s.read(1, window=w, boundless=True, fill_value=s.nodata).astype("f8")
        a[a == s.nodata] = np.nan
        pays = lire(a, *(~s.window_transform(w) * (x, y)))
    return np.c_[x, y, z, c, pays]


def main():
    with ProcessPoolExecutor(4) as ex:
        x, y, z, c, pays = np.vstack(list(ex.map(dalle, sorted((LIDAR / "sol").glob("*.laz"))))).T
    with tempfile.TemporaryDirectory() as tmp:
        with py7zr.SevenZipFile(BRUT / "autres" / "bathy_cotiere_20m_NM.7z") as a:
            a.extract(tmp, [n for n in a.getnames() if n.endswith(".asc")])
        with rasterio.open(next(Path(tmp).rglob("*.asc"))) as s:
            cotier = s.read(1).astype("f8")
            cotier[cotier == s.nodata] = np.nan
            lon, lat = Transformer.from_crs(CRS_TRAVAIL, "EPSG:4326", always_xy=True).transform(x, y)
            cotier = lire(cotier, *(~s.transform * (np.asarray(lon), np.asarray(lat))))
    cas = {"sol émergé": c == SOL_EMERGE}
    cas |= {f"fond de {h} à {b} m": (c != SOL_EMERGE) & (z > b) & (z <= h) for b, h in TRANCHES}
    r = {n: {"relief_du_pays_moins_points": stats((pays - z)[k]),
             "mnt_cotier_moins_points": stats((cotier - z)[k])} for n, k in cas.items()}
    (RAPPORTS / "fond_marin.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    for n, v in r.items():
        print(n, v)


if __name__ == "__main__":
    main()
