"""Le Z des contours donne-t-il la hauteur des bâtiments ? Sur Tahiti, puis Papeete, puis 100 cas.

hauteur = statistique du Z du contour - altitude du sol autour du bâtiment. Le sol vient du LiDAR
2015 (vide sous les bâtiments, d'où l'anneau) et à défaut du MNT 2013 ; `source_sol` le dit.
Référence : points LiDAR « sursol » du SHOM (scripts 00 puis 05), lus à trois endroits du toit :
près du bord (gouttière), au milieu (médiane) et en haut (p90). Un arbre qui couvre un toit fausse
cette référence : la rugosité (écart des points à un plan, par carré de 2 m) sépare les deux.
Sorties : docs/rapports/batiments.json, echantillon_100.csv, batiments.png,
          data/travail/bati_audit.gpkg (toutes les mesures, bâtiment par bâtiment)
"""
import functools
import json

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from affine import Affine
from rasterio.features import geometry_mask, rasterize
from rasterio.transform import from_origin
from shapely.geometry import box

from commun import BATI, CRS_TRAVAIL, MNT_2013, MNT_2015, PILOTE, RAPPORTS, SURSOL, TRAVAIL

STATS_Z = ["min", "p10", "mediane", "moyenne", "p90", "max"]
GRAINE = 20150101
H_MIN, H_MAX = 2.0, 60.0   # hors de cet intervalle, la hauteur déduite est jugée non plausible
COUVERTURE_MIN = 0.5       # part du toit touchée par le LiDAR pour servir de référence
RUGOSITE_MAX = 0.3         # au-delà, le LiDAR voit sans doute un arbre et pas le toit (m)
PIX = 0.5


def z_du_contour(gdf):
    """Statistiques du Z des sommets, sans le point de fermeture (en double)."""
    co, rang = shapely.get_coordinates(gdf.geometry.values, include_z=True, return_index=True)
    d = pd.DataFrame({"b": rang, "x": co[:, 0], "y": co[:, 1], "z": co[:, 2]}).drop_duplicates()
    d = d[np.isfinite(d.z)]
    q = d.groupby("b").z
    r = q.agg(["min", "median", "mean", "max", "size"])
    r["p10"], r["p90"] = q.quantile(.1), q.quantile(.9)
    r["z_nul"] = q.agg(lambda v: bool((v == 0).all()))
    r = r.reindex(range(len(gdf))).set_axis(gdf.index)
    r = r.rename(columns={"median": "mediane", "mean": "moyenne"})
    r.columns = [f"z_{c}" if c in STATS_Z else {"size": "nb_sommets"}.get(c, c) for c in r.columns]
    r["nb_sommets"] = r.nb_sommets.fillna(0).astype(int)
    return r


@functools.cache
def relief(chemin):
    """Relief entier en mémoire (3,5 Go pour le 2015) : relire le disque à chaque bâtiment est très lent."""
    with rasterio.open(chemin) as ds:
        a = ds.read(1).astype("float32")
        a[(a == ds.nodata) | (a < -10) | (a > 2300)] = np.nan
        return a, ds.transform


def sol(geoms, chemin, rayon):
    """Médiane, minimum et dénivelé du MNT dans et autour de chaque bâtiment."""
    res = np.full((len(geoms), 3), np.nan)
    tout, T = relief(chemin)
    inv, (H, L), grossier = ~T, tout.shape, T.a > 1
    for i, g in enumerate(geoms):
        b = g.buffer(rayon)
        x0, y0, x1, y1 = b.bounds
        c0, l0 = inv * (x0, y1)
        c1, l1 = inv * (x1, y0)
        c0, l0, c1, l1 = int(max(c0, 0)), int(max(l0, 0)), int(min(c1 + 1, L)), int(min(l1 + 1, H))
        if c1 <= c0 or l1 <= l0:
            continue
        a = tout[l0:l1, c0:c1]
        if not np.isfinite(a).any():
            continue
        a = a[np.isfinite(a) & geometry_mask([b], a.shape, T * Affine.translation(c0, l0), all_touched=True, invert=True)]
        if a.size >= 4 or (a.size and grossier):
            res[i] = np.median(a), a.min(), a.max() - a.min()
    return res


def altitude_sol(gdf):
    r = pd.DataFrame(np.nan, index=gdf.index, columns=["sol_mediane", "sol_min", "sol_denivele"])
    r["source_sol"] = None
    for chemin, rayon, nom in ((MNT_2015, 3, "LiDAR 2015"), (MNT_2015, 8, "LiDAR 2015 à 8 m"), (MNT_2013, 5, "MNT 2013")):
        vide = r.sol_mediane.isna()
        v = sol(gdf.geometry[vide].values, chemin, rayon)
        ok = np.isfinite(v[:, 0])
        idx = r.index[vide][ok]
        r.loc[idx, ["sol_mediane", "sol_min", "sol_denivele"]] = v[ok]
        r.loc[idx, "source_sol"] = nom
    return r


def rugosite(d):
    """Médiane par bâtiment de l'écart type des points à un plan ajusté par carré de 2 m."""
    x, y, z = d.x % 2 - 1, d.y % 2 - 1, d.z.astype("float64")
    cle = d.groupby(["b", d.x // 2, d.y // 2]).ngroup()
    z = z - z.groupby(cle).transform("mean")
    m = pd.DataFrame({"n": 1.0, "x": x, "y": y, "z": z, "xx": x * x, "xy": x * y, "yy": y * y,
                      "xz": x * z, "yz": y * z, "zz": z * z}).groupby(cle).sum()
    b = d.b.groupby(cle).first()
    ok = m.n >= 8
    m, b = m[ok], b[ok]
    A = np.stack([m.xx, m.xy, m.x, m.xy, m.yy, m.y, m.x, m.y, m.n], 1).reshape(-1, 3, 3) + np.eye(3) * 1e-6
    v = np.stack([m.xz, m.yz, m.z], 1)
    s = np.linalg.solve(A, v[:, :, None])[:, :, 0]
    residu = np.sqrt(np.maximum(m.zz - (s * v).sum(1), 0) / m.n)
    return residu.groupby(b).median()


def toits_lidar(gdf):
    """Hauteurs LiDAR par bâtiment. Une image de 0,5 m porte le numéro du bâtiment sous chaque point."""
    import laspy
    fichiers = sorted(SURSOL.glob("*.laz")) if SURSOL.exists() else []
    if not fichiers:
        return None, None
    x0, y0, x1, y1 = np.floor(gdf.total_bounds) + (-20, -20, 21, 21)
    T = from_origin(x0, y1, PIX, PIX)
    forme = (int((y1 - y0) / PIX), int((x1 - x0) / PIX))

    def image(geoms):
        s = [(g, k + 1) for k, g in enumerate(geoms) if not g.is_empty]
        return rasterize(s, forme, transform=T, dtype="int32")

    dedans = image(gdf.geometry.buffer(-0.5))            # sans façades ni arbres mitoyens
    coeur = image(gdf.geometry.buffer(-1.5))
    plein = image(gdf.geometry)
    present = np.zeros(forme, bool)
    ids, zs, bords, xs, ys = [], [], [], [], []
    for f in fichiers:
        with laspy.open(f) as r:
            h = r.header
            if h.maxs[0] < x0 or h.mins[0] > x1 or h.maxs[1] < y0 or h.mins[1] > y1:
                continue
            for bloc in r.chunk_iterator(5_000_000):
                c = ((np.asarray(bloc.x) - x0) / PIX).astype(int)
                l = ((y1 - np.asarray(bloc.y)) / PIX).astype(int)
                ok = (c >= 0) & (l >= 0) & (c < forme[1]) & (l < forme[0])
                c, l, z = c[ok], l[ok], np.asarray(bloc.z)[ok]
                x, y = np.asarray(bloc.x)[ok] - x0, np.asarray(bloc.y)[ok] - y0
                present[l, c] = True
                i = dedans[l, c]
                k = i > 0
                ids.append(i[k])
                zs.append(z[k].astype("float32"))
                bords.append(coeur[l[k], c[k]] == 0)
                xs.append(x[k])
                ys.append(y[k])
    d = pd.DataFrame({"b": np.concatenate(ids) - 1, "z": np.concatenate(zs), "bord": np.concatenate(bords),
                      "x": np.concatenate(xs), "y": np.concatenate(ys)})
    q = d.groupby("b").z
    r = pd.DataFrame({"lidar_n": q.size(), "lidar_z50": q.median(), "lidar_z90": q.quantile(.9)})
    r["lidar_bord"] = d[d.bord].groupby("b").z.median()
    r["rugosite"] = rugosite(d)
    pix = np.bincount(dedans.ravel(), minlength=len(gdf) + 1)[1:]
    vus = np.bincount(dedans[present], minlength=len(gdf) + 1)[1:]
    r = r.reindex(range(len(gdf)))
    r["lidar_couverture"] = np.where(pix > 0, vus / np.maximum(pix, 1), np.nan)
    r["lidar_n"] = r.lidar_n.fillna(0)

    # Calage en plan : pour quel décalage les contours recouvrent-ils le mieux le sursol ?
    b = plein > 0
    meilleurs = {}
    for dl in range(-6, 7):
        for dc in range(-6, 7):
            p = np.roll(np.roll(present, dl, 0), dc, 1)
            meilleurs[(dc * PIX, -dl * PIX)] = float((p & b).sum() / b.sum() - (p & ~b).sum() / (~b).sum())
    (e, n), score = max(meilleurs.items(), key=lambda kv: kv[1])
    return r.set_axis(gdf.index), {"deplacer_le_lidar_de_est_m": e, "nord_m": n, "score": round(score, 4),
                                   "score_sans_decalage": round(meilleurs[(0.0, 0.0)], 4), "pas_m": PIX}


def echantillon(d, n=100):
    """Tirage stratifié surface x hauteur x étendue du Z, pour couvrir aussi les cas difficiles."""
    d = d.copy()
    for col, k in (("surface", 4), ("h_mediane", 4), ("z_etendue", 2)):
        d["s_" + col] = pd.qcut(d[col].rank(method="first"), k, labels=False)
    alea = np.random.RandomState(GRAINE)
    ordres = [g.sample(frac=1, random_state=alea).index.tolist()
              for _, g in d.groupby(["s_surface", "s_h_mediane", "s_z_etendue"])]
    choisis = []
    while len(choisis) < min(n, len(d)):
        for o in ordres:
            if o and len(choisis) < n:
                choisis.append(o.pop())
    return choisis


def comparer(d):
    """Erreur (m) de chaque statistique du Z contre chaque endroit du toit."""
    res = {}
    for ref in ("lidar_bord", "lidar_z50", "lidar_z90"):
        for s in STATS_Z:
            e = (d[f"z_{s}"] - d[ref]).dropna()
            if len(e) >= 10:
                m = e.median()
                res[f"{s} / {ref}"] = {
                    "n": len(e), "mediane": round(float(m), 2),
                    "nmad": round(float(1.4826 * (e - m).abs().median()), 2),
                    "mae": round(float(e.abs().mean()), 2), "rmse": round(float(np.sqrt((e ** 2).mean())), 2),
                    "a_moins_1m": round(float((e.abs() <= 1).mean()), 3),
                    "a_moins_2m": round(float((e.abs() <= 2).mean()), 3)}
    return res


def bilan(d):
    q = lambda v, c: [round(float(x), 2) for x in np.nanpercentile(v, c)] if v.notna().any() else None
    return {"nombre": len(d), "motifs": d.motif.value_counts().to_dict(),
            "part_exploitable": round(float(d.exploitable.mean()), 4) if len(d) else None,
            "source_sol": d.source_sol.value_counts(dropna=False).rename(str).to_dict(),
            "z_etendue_centiles_50_90_99": q(d.z_etendue, [50, 90, 99]),
            "hauteur_mediane_centiles_5_25_50_75_95": q(d.h_mediane[d.exploitable], [5, 25, 50, 75, 95])}


def main():
    RAPPORTS.mkdir(parents=True, exist_ok=True)
    gdf = gpd.read_file(BATI, layer="bati").to_crs(CRS_TRAVAIL).set_index("id_source")
    with rasterio.open(MNT_2013) as ds:   # la couche couvre toute la Polynésie
        gdf = gdf[gdf.intersects(box(*ds.bounds))]
    df = gdf[["geometry", "mode_acq", "materiau", "categorie", "nom"]].copy()
    df["surface"] = gdf.area
    df = df.join(z_du_contour(gdf))
    df["z_etendue"] = df.z_max - df.z_min
    df = df.join(altitude_sol(gdf))
    for s in STATS_Z:
        df[f"h_{s}"] = df[f"z_{s}"] - df.sol_mediane
    sans_z = (df.nb_sommets == 0) | df.z_nul.fillna(True).astype(bool)
    df["motif"] = np.select(
        [sans_z, df.sol_mediane.isna(), df.h_mediane < H_MIN, df.h_mediane > H_MAX],
        ["sans Z ou Z nul", "hors des deux reliefs", f"hauteur < {H_MIN} m", f"hauteur > {H_MAX} m"], "exploitable")
    df["exploitable"] = df.motif == "exploitable"
    pilote = gpd.GeoSeries([box(*PILOTE)], crs="EPSG:4326").to_crs(CRS_TRAVAIL).iloc[0]
    df["pilote"] = df.geometry.centroid.within(pilote)
    rap = {"seuils": {"H_MIN": H_MIN, "H_MAX": H_MAX, "COUVERTURE_MIN": COUVERTURE_MIN,
                      "RUGOSITE_MAX": RUGOSITE_MAX},
           "tahiti": bilan(df), "pilote": bilan(df[df.pilote]),
           "pilote_par_mode": {m: bilan(d) for m, d in df[df.pilote].groupby("mode_acq") if len(d) >= 20}}

    p = df[df.pilote].copy()
    ref, calage = toits_lidar(p)
    if ref is None:
        rap["comparaison_lidar"] = f"non calculée : aucun .laz dans {SURSOL}"
        ech = p.loc[echantillon(p[p.exploitable])]
    else:
        p = p.join(ref)
        p["h_lidar"] = p.lidar_z50 - p.sol_mediane
        p["comparable"] = p.exploitable & (p.lidar_couverture >= COUVERTURE_MIN) & (p.lidar_n >= 10)
        leve = p.source_sol.fillna("").str.startswith("LiDAR") & p.exploitable
        rap["calage_en_plan"] = calage
        rap["pilote_dans_le_lidar"] = int(leve.sum())
        rap["dont_toit_vu_par_le_lidar"] = int((leve & p["comparable"]).sum())
        rap["dont_absents_du_lidar_2015"] = int((leve & (p.lidar_couverture < 0.1)).sum())
        p["toit_net"] = p["comparable"] & (p.rugosite < RUGOSITE_MAX)
        rap["dont_toit_net"] = int((leve & p.toit_net).sum())
        rap["tous_les_batiments"] = comparer(p[p["comparable"]])
        rap["toits_nets"] = comparer(p[p.toit_net])
        rap["toits_couverts_ou_complexes"] = comparer(p[p["comparable"] & ~p.toit_net])
        ech = p.loc[echantillon(p[p["comparable"]])]
        rap["echantillon_100"] = comparer(ech)
        rap["echantillon_100_toits_nets"] = comparer(ech[ech.toit_net])
        bas = p["comparable"] & (p.z_mediane - p.lidar_bord < -2)
        rap["contour_plus_bas_que_le_lidar_de_2m"] = {
            "nombre": int(bas.sum()), "dont_lidar_rugueux": int((bas & ~p.toit_net).sum())}
        rap["lidar_points_par_m2_mediane"] = round(float((p.lidar_n / p.surface)[p["comparable"]].median()), 1)
    (RAPPORTS / "batiments.json").write_text(json.dumps(rap, indent=2, ensure_ascii=False), encoding="utf-8")
    c = ech.geometry.centroid.to_crs("EPSG:4326")
    ech.assign(lon=c.x.round(6), lat=c.y.round(6)).drop(columns="geometry").round(2).to_csv(
        RAPPORTS / "echantillon_100.csv", encoding="utf-8")
    p.to_file(TRAVAIL / "bati_audit.gpkg", layer="pilote", driver="GPKG")
    print(json.dumps(rap, indent=1, ensure_ascii=False))
    if ref is None:
        return

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    k = p[p["comparable"]]
    fig, ax = plt.subplots(1, 2, figsize=(12, 5.5))
    for net, couleur, nom in ((False, "#e76f51", "couvert ou complexe"), (True, "#264653", "toit net")):
        j = k[k.toit_net == net]
        ax[0].scatter(j.h_lidar, j.h_mediane, s=3, alpha=.35, color=couleur, label=f"{nom} ({len(j)})")
    ax[0].legend(markerscale=4)
    ax[0].plot([0, 40], [0, 40], "k", lw=.8)
    ax[0].set(xlim=(0, 40), ylim=(0, 40), xlabel="hauteur LiDAR, milieu du toit (m)", ylabel="hauteur d'après le Z du contour (m)",
              title=f"{len(k)} bâtiments de Papeete")
    ax[1].hist([(k[k.toit_net == n].z_mediane - k[k.toit_net == n].lidar_bord).clip(-6, 6) for n in (True, False)],
               bins=121, stacked=True, color=["#264653", "#e76f51"])
    ax[1].set(xlabel="Z médian du contour - bord du toit LiDAR (m)", ylabel="bâtiments", title="Écart")
    fig.savefig(RAPPORTS / "batiments.png", dpi=90, bbox_inches="tight")


if __name__ == "__main__":
    main()
