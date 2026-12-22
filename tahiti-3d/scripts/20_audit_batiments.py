"""Le Z des contours donne-t-il la hauteur des bâtiments ? Sur tous, puis sur 100 de Papeete.

hauteur = statistique du Z du contour - altitude du sol (MNT 2015).
Référence : LiDAR SHOM sursol (.laz dans data/brut/shom_sursol). Sans lui, la comparaison
n'est pas calculée et le rapport le dit.
Sorties : docs/rapports/batiments.json, docs/rapports/echantillon_100.csv
"""
import json

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from rasterio.features import geometry_mask
from rasterio.windows import Window, from_bounds
from shapely.geometry import box

from commun import BATI, CRS_TRAVAIL, MNT_2015, PILOTE, RAPPORTS, SURSOL

STATS_Z = ["min", "p10", "mediane", "moyenne", "p90", "max"]
GRAINE = 20150101
H_MIN, H_MAX = 2.0, 60.0  # hors de cet intervalle, la hauteur déduite est jugée non plausible


def z_du_contour(gdf):
    """Statistiques du Z des sommets (le point de fermeture, en double, est retiré)."""
    lignes = []
    for g in gdf.geometry:
        z = []
        for p in shapely.get_parts(g):
            for anneau in [p.exterior, *p.interiors]:
                co = shapely.get_coordinates(anneau, include_z=True)[:-1]
                z.append(co[:, 2])
        z = np.concatenate(z) if z else np.array([])
        z = z[np.isfinite(z)]
        if z.size == 0:
            lignes.append([np.nan] * 6 + [0, True])
        else:
            p10, p50, p90 = np.percentile(z, [10, 50, 90])
            lignes.append([z.min(), p10, p50, z.mean(), p90, z.max(), z.size, bool((z == 0).all())])
    return pd.DataFrame(lignes, index=gdf.index, columns=[f"z_{s}" for s in STATS_Z] + ["nb_sommets", "z_nul"])


def sol(gdf, ds):
    """Altitude du sol sous chaque bâtiment : médiane, minimum et dénivelé du MNT dans le contour."""
    res = np.full((len(gdf), 3), np.nan)
    for i, g in enumerate(gdf.geometry):
        b = g.buffer(max(ds.res))  # au moins une maille, même pour un très petit bâtiment
        w = from_bounds(*b.bounds, ds.transform)
        c0, l0 = int(np.floor(w.col_off)), int(np.floor(w.row_off))
        w = Window(c0, l0, int(np.ceil(w.col_off + w.width)) - c0, int(np.ceil(w.row_off + w.height)) - l0)
        a = ds.read(1, window=w, boundless=True, masked=True).filled(np.nan).astype("float32")
        a[(a < -100) | (a > 2300)] = np.nan
        if a.size == 0:
            continue
        a[geometry_mask([b], a.shape, ds.window_transform(w), all_touched=True)] = np.nan
        a = a[np.isfinite(a)]
        if a.size:
            res[i] = np.median(a), a.min(), a.max() - a.min()
    return pd.DataFrame(res, index=gdf.index, columns=["sol_mediane", "sol_min", "sol_denivele"])


def echantillon(df, n=100):
    """Tirage stratifié surface x hauteur x étendue du Z, pour couvrir aussi les cas difficiles."""
    d = df[df.exploitable].copy()
    for col, k in (("surface", 4), ("h_mediane", 4), ("z_etendue", 2)):
        d["s_" + col] = pd.qcut(d[col].rank(method="first"), k, labels=False)
    strates = [g for _, g in d.groupby(["s_surface", "s_h_mediane", "s_z_etendue"])]
    alea = np.random.RandomState(GRAINE)
    ordres = [g.sample(frac=1, random_state=alea).index.tolist() for g in strates]
    choisis = []
    while len(choisis) < min(n, len(d)):
        for o in ordres:
            if o and len(choisis) < n:
                choisis.append(o.pop())
    return df.loc[choisis].copy()


def reference_sursol(ech):
    """Hauteurs LiDAR des toits : médiane, p90 et densité des points sursol dans le contour réduit."""
    import laspy
    fichiers = sorted([*SURSOL.rglob("*.laz"), *SURSOL.rglob("*.las")]) if SURSOL.exists() else []
    if not fichiers:
        return None
    # On rentre de 0,5 m pour écarter les points de façade et de végétation mitoyenne.
    zones = ech.geometry.buffer(-0.5)
    zones = zones.where(~zones.is_empty, ech.geometry)
    arbre, pts = shapely.STRtree(zones.values), [[] for _ in range(len(ech))]
    emprise = zones.total_bounds
    for f in fichiers:
        with laspy.open(f) as r:
            h = r.header
            if (h.maxs[0] < emprise[0] or h.mins[0] > emprise[2] or h.maxs[1] < emprise[1] or h.mins[1] > emprise[3]):
                continue
            for bloc in r.chunk_iterator(5_000_000):
                x, y, z = np.asarray(bloc.x), np.asarray(bloc.y), np.asarray(bloc.z)
                ip, iz = arbre.query(shapely.points(x, y), predicate="within")
                for k in np.unique(iz):
                    pts[k].append(z[ip[iz == k]])
    lignes = []
    for k, z in enumerate(zones):
        p = np.concatenate(pts[k]) if pts[k] else np.array([])
        dens = p.size / z.area if z.area else np.nan
        lignes.append([p.size, dens] + (list(np.percentile(p, [50, 90])) if p.size >= 5 else [np.nan, np.nan]))
    return pd.DataFrame(lignes, index=ech.index, columns=["lidar_n", "lidar_densite", "lidar_z50", "lidar_z90"])


def comparer(ech):
    """Erreur de chaque statistique du Z contre le toit LiDAR (médian et haut)."""
    res = {}
    for ref in ("lidar_z50", "lidar_z90"):
        for s in STATS_Z:
            e = (ech[f"z_{s}"] - ech[ref]).dropna()
            if len(e):
                res[f"{s} vs {ref}"] = {
                    "n": len(e), "biais": float(e.mean()), "mediane": float(e.median()),
                    "mae": float(e.abs().mean()), "rmse": float(np.sqrt((e ** 2).mean())),
                    "part_a_moins_1m": float((e.abs() <= 1).mean()),
                    "part_a_moins_2m": float((e.abs() <= 2).mean())}
    return res


def main():
    RAPPORTS.mkdir(parents=True, exist_ok=True)
    gdf = gpd.read_file(BATI, layer="bati").to_crs(CRS_TRAVAIL).set_index("id_source")
    df = gdf[["geometry"]].copy()
    df["surface"] = gdf.area
    df = df.join(z_du_contour(gdf))
    df["z_etendue"] = df.z_max - df.z_min
    with rasterio.open(MNT_2015) as ds:
        if str(ds.crs) != CRS_TRAVAIL:
            print("attention : MNT 2015 en", ds.crs)
        df = df.join(sol(df, ds))
    for s in STATS_Z:
        df[f"h_{s}"] = df[f"z_{s}"] - df.sol_mediane

    a_z = (df.nb_sommets > 0) & ~df.z_nul
    df["motif"] = np.select(
        [~a_z, df.sol_mediane.isna(), df.h_mediane < H_MIN, df.h_mediane > H_MAX],
        ["sans Z ou Z nul", "hors MNT 2015", f"hauteur < {H_MIN} m", f"hauteur > {H_MAX} m"], "exploitable")
    df["exploitable"] = df.motif == "exploitable"
    pilote = gpd.GeoSeries([box(*PILOTE)], crs="EPSG:4326").to_crs(CRS_TRAVAIL).iloc[0]
    df["pilote"] = df.geometry.centroid.within(pilote)

    def bilan(d):
        return {"nombre": len(d), "motifs": d.motif.value_counts().to_dict(),
                "part_exploitable": float(d.exploitable.mean()) if len(d) else None,
                "z_etendue_centiles_50_90_99": np.nanpercentile(d.z_etendue, [50, 90, 99]).tolist() if a_z.any() else None,
                "h_mediane_centiles_5_50_95": np.nanpercentile(d.h_mediane[d.exploitable], [5, 50, 95]).tolist() if d.exploitable.any() else None}

    rap = {"tous": bilan(df), "pilote": bilan(df[df.pilote]), "seuils": {"H_MIN": H_MIN, "H_MAX": H_MAX}}
    ech = echantillon(df[df.pilote])
    ref = reference_sursol(ech)
    if ref is None:
        rap["comparaison_lidar"] = "non calculée : aucun .laz sursol dans data/brut/shom_sursol"
    else:
        ech = ech.join(ref)
        rap["comparaison_lidar"] = comparer(ech)
        rap["lidar_densite_mediane_pts_m2"] = float(ech.lidar_densite.median())
    (RAPPORTS / "batiments.json").write_text(json.dumps(rap, indent=2, ensure_ascii=False))
    c = ech.geometry.centroid.to_crs("EPSG:4326")
    ech.assign(lon=c.x.round(6), lat=c.y.round(6)).drop(columns="geometry").round(2).to_csv(RAPPORTS / "echantillon_100.csv")
    print(json.dumps(rap, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
