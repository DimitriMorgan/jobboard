"""Choisit la hauteur de chaque bâtiment, et produit les volumes et la table d'attributs.

`source_hauteur`, dans l'ordre de préférence :
  lidar_2015      toit reconstruit depuis le LiDAR (script 31), à plusieurs niveaux et pans
  contour_bdcarto toit plat à la médiane du Z du contour (altitude de la gouttière, mesurée sur photo aérienne)
  osm_hauteur     toit plat à la hauteur saisie dans OpenStreetMap
  estimee         toit plat à 3 m par étage connu, sinon 3 m : rien n'a été mesuré
Les bâtiments d'OpenStreetMap restent dans leurs propres fichiers (licence ODbL).
Sorties, dans data/produits :
  gltf/batiments/*.glb, gltf/batiments_osm/*.glb (tuiles de 200 m), gltf/batiments.json (positions)
  batiments.gpkg, batiments_osm.gpkg (emprises et attributs)
  unreal/batiments.json, unreal/batiments_osm.json (table lue au clic, en cm, repère d'Unreal)
  docs/rapports/batiments_modele.json
"""
import json
import shutil
import zlib
from collections import defaultdict

import geopandas as gpd
import laspy
import mapbox_earcut
import numpy as np
import pandas as pd
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.geometry import box

import maillage as m
from commun import BATI, CARRE, CARRE_X0, CARRE_Y0, COUCHES, CRS_TRAVAIL, ORIGINE, PILOTE, PRODUITS, RAPPORTS, TRAVAIL

COTE = 200                  # m : tuile de bâtiments
RMSE_SUR, RMSE_MAX = 1.0, 3.0   # m : au-delà de la première, le contour doit confirmer le LiDAR
ACCORD = 3.0                # m : écart admis entre toit LiDAR et Z du contour dans ce cas
H_MIN, H_MAX = 2.0, 60.0    # hauteur plausible déduite du contour (audit)
ETAGE = 3.0                 # m : hauteur supposée d'un niveau
FONDATION = 0.5             # m : les murs descendent sous le point le plus bas du terrain
SOURCES = {"lidar_2015": 1, "contour_bdcarto": 2, "estimee": 3, "osm_hauteur": 4}


def trianguler(anneaux):
    """Polygone plan de l'espace, trous compris -> sommets et triangles tournés vers l'extérieur."""
    p = np.concatenate(anneaux)
    a = anneaux[0]
    n = np.cross(a, np.roll(a, -1, 0)).sum(0)
    l = np.linalg.norm(n)
    if len(a) < 3 or l < 1e-6:
        return None
    n /= l
    u = np.cross([0, 0, 1.0], n) if abs(n[2]) < 0.999 else np.array([1.0, 0, 0])
    u /= np.linalg.norm(u)
    q = np.stack([p @ u, p @ np.cross(n, u)], 1)
    t = mapbox_earcut.triangulate_float64(q - q[0], np.cumsum([len(r) for r in anneaux]).astype("u4")).reshape(-1, 3)
    if not len(t):
        return None
    v = q[t]
    aire = (v[:, 1, 0] - v[:, 0, 0]) * (v[:, 2, 1] - v[:, 0, 1]) - (v[:, 1, 1] - v[:, 0, 1]) * (v[:, 2, 0] - v[:, 0, 0])
    t = np.where((aire < 0)[:, None], t[:, ::-1], t).astype("i8")
    return p, t, np.repeat(n[None], len(p), 0), q


def toit_principal(parts):
    """Altitude sous laquelle se trouvent 90 % de la surface du toit : ni antenne, ni clocher, ni cage d'escalier."""
    a = np.array(parts)
    a = a[np.argsort(a[:, 0])]
    c = np.cumsum(a[:, 1])
    return float(a[np.searchsorted(c, 0.9 * c[-1]), 0])


def faces_lidar(geo, sommets, h_sol, z_bas, z_max):
    """Surfaces du volume de roofer. Le socle descend sous le terrain ; la dalle du bas est retirée.
    Un petit pan prolongé au-dessus du plus haut point mesuré est coupé à cette hauteur."""
    s = sommets.copy()
    s[:, 2] = np.minimum(s[:, 2], z_max + 0.3)
    s[np.abs(s[:, 2] - h_sol) < 0.002, 2] = z_bas - FONDATION
    types = [x["type"] for x in geo["semantics"]["surfaces"]]
    for coque, valeurs in zip(geo["boundaries"], geo["semantics"]["values"]):
        for face, v in zip(coque, valeurs):
            if types[v] != "GroundSurface":
                yield types[v] == "RoofSurface", [s[r] for r in face]


def faces_plates(poly, z_toit, z_bas):
    poly = shapely.geometry.polygon.orient(poly)
    a = [np.asarray(r.coords)[:-1] for r in (poly.exterior, *poly.interiors)]
    yield True, [np.c_[r, np.full(len(r), z_toit)] for r in a]
    for r in a:
        for p, q in zip(r, np.roll(r, -1, 0)):
            if np.hypot(*(q - p)) > 1e-3:
                yield False, [np.array([[*p, z_bas - FONDATION], [*q, z_bas - FONDATION], [*q, z_toit], [*p, z_toit]])]


def lire_roofer(couche):
    r = {}
    for f in (TRAVAIL / "toits" / couche).glob("*.city.jsonl"):
        with open(f, encoding="utf-8") as lignes:
            T = json.loads(next(lignes))["transform"]
            for l in lignes:
                d = json.loads(l)
                s = np.array(d["vertices"], "f8").reshape(-1, 3) * T["scale"] + T["translate"]
                for k, o in d["CityObjects"].items():
                    if o["type"] == "Building":
                        geos = [g for e in o.get("children", []) for g in d["CityObjects"][e].get("geometry", []) if g["lod"] == "2.2"]
                        r[k] = o["attributes"], geos, s
    return r


def plus_hauts_points(g):
    """Altitude du troisième point LiDAR le plus haut de chaque emprise : le sommet réel, sans point isolé."""
    n = CARRE * 2
    cases = rasterize(zip(g.geometry, range(1, len(g) + 1)), (n, n), transform=from_origin(CARRE_X0, CARRE_Y0 + CARRE, .5, .5), dtype="int32")
    haut = np.full((len(g) + 1, 3), -np.inf)
    for f in (TRAVAIL / "toits_points").glob("*.laz"):
        l = laspy.read(f)
        k = np.asarray(l.classification) == 6
        i, j = ((CARRE_Y0 + CARRE - np.asarray(l.y)[k]) * 2).astype(int), ((np.asarray(l.x)[k] - CARRE_X0) * 2).astype(int)
        d = (i >= 0) & (j >= 0) & (i < n) & (j < n)
        qui, z = cases[i[d], j[d]], np.asarray(l.z)[k][d]
        for r in range(3):              # le plus haut, puis le suivant, sur les points restants
            m = np.full(len(g) + 1, -np.inf)
            np.maximum.at(m, qui, z)
            haut = -np.sort(-np.c_[haut, m], 1)[:, :3]
            garde = z < m[qui]
            qui, z = qui[garde], z[garde]
    return dict(zip(g.id_bati, haut[1:, 2]))


def choisir(b, a, geos):
    """Renvoie (source_hauteur, altitude du toit plat ou None)."""
    z = b.get("z_contour", np.nan)
    z_ok = np.isfinite(z) and not b.get("contour_sans_z", True)
    if geos and a["rf_extrusion_mode"] == "standard" and None not in (a["rf_rmse_lod22"], a["rf_h_roof_50p"]):
        if a["rf_rmse_lod22"] <= RMSE_SUR or (
                a["rf_rmse_lod22"] <= RMSE_MAX and z_ok and abs(a["rf_h_roof_50p"] - z) < ACCORD):
            return "lidar_2015", None
    if z_ok:
        h = z - b["z_sol"]
        # Terrain en pente : le toit est mesuré, c'est l'altitude du sol qui varie sous le bâtiment
        if H_MIN <= h <= H_MAX or (h > 0.5 and H_MIN <= z - b["z_bas"] <= H_MAX):
            return "contour_bdcarto", z
    if np.isfinite(b.get("height") or np.nan):
        return "osm_hauteur", b["z_sol"] + b["height"]
    n = b.get("num_floors")
    return "estimee", b["z_sol"] + ETAGE * (n if n and np.isfinite(n) else 1)


def genre(b, surface, etages):
    """Type de façade, faute de photo : 0 maison, 1 immeuble, 2 atelier ou entrepôt, 3 abri. Déduit, jamais mesuré."""
    zone = b.get("zone") if isinstance(b.get("zone"), str) else ""
    if surface < 25:
        return 3
    if zone.startswith("US") and surface > 120 and etages <= 3:
        return 2
    if etages >= 3 or (zone.startswith("UA") and surface > 150) or (zone.startswith("UE") and surface > 300):
        return 1
    return 2 if surface > 900 and etages <= 2 else 0


def zoner(g):
    """Zone du plan d'aménagement (PGA) sous chaque bâtiment."""
    z = gpd.read_file(COUCHES, layer="pga_zonage", columns=["libelle"]).to_crs(CRS_TRAVAIL)
    p = gpd.GeoDataFrame(geometry=g.geometry.representative_point(), crs=g.crs)
    s = gpd.sjoin(p, z, how="left", predicate="within")
    return s.libelle[~s.index.duplicated()].reindex(g.index)


def mur(pts, uv, z_sol):
    """Repères de la façade, en mètres : le long du mur et depuis le sol ; longueur et hauteur de la rive ; pied du mur.
    La rive est le plus bas des sommets hauts : rien ne sera dessiné dans un pignon."""
    z = pts[:, 2]
    bas = z.min()
    hauts = z[z > (bas + z.max()) / 2]
    n = len(pts)
    x = uv[:, 0] - uv[:, 0].min()
    return (np.c_[x, z - z_sol], np.tile([x.max(), (hauts.min() if len(hauts) else z.max()) - z_sol], (n, 1)), np.tile([bas + FONDATION - z_sol, 0], (n, 1)))


def produire(couche, dossier):
    g = gpd.read_file(TRAVAIL / "emprises.gpkg", layer=couche)
    g["zone"] = zoner(g)
    toits, sommets = lire_roofer(couche), plus_hauts_points(g)
    paquets, lignes = defaultdict(lambda: {True: [], False: []}), []
    for b in g.to_dict("records"):
        a, geos, s = toits.get(b["id_bati"], ({}, [], None))
        source, z_plat = choisir(b, a, geos)
        p = b["geometry"].representative_point()
        i, j = int((CARRE_Y0 + CARRE - p.y) // COTE), int((p.x - CARRE_X0) // COTE)
        if source == "lidar_2015":
            faces = [f for geo in geos for f in faces_lidar(geo, s, a["rf_h_ground"], b["z_bas"], max(sommets[b["id_bati"]], a["rf_h_roof_max"]))]
        else:
            faces = list(faces_plates(b["geometry"], z_plat, b["z_bas"]))
        contour, rive = b["geometry"].exterior, []
        parts, du_batiment = [], []
        teinte, haut, n_tri = zlib.crc32(b["id_bati"].encode()) % 256, -np.inf, 0
        for toit, anneaux in faces:
            t = trianguler(anneaux)
            if t is None:
                continue
            pts, tri, nor, uv = t
            if toit:
                haut = max(haut, pts[:, 2].max())
                v = pts[tri]
                aire = np.abs(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])[:, 2]) / 2
                parts += zip(v[:, :, 2].max(1), aire + 1e-6)
                rive.append(pts[shapely.distance(shapely.points(pts[:, :2]), contour) < 0.3, 2])
            murs = (uv - uv.min(0), None, None) if toit else mur(pts, uv, b["z_sol"])
            du_batiment.append((toit, [pts, tri, nor, *murs]))
            n_tri += len(tri)
        z_rive = float(np.median(np.concatenate(rive))) if any(map(len, rive)) else haut
        etages = int(np.clip(round((z_rive - b["z_sol"]) / ETAGE), 1, 30))
        nature = genre(b, b["geometry"].area, etages)
        for toit, f in du_batiment:
            paquets[i, j][toit].append((*f, [SOURCES[source] * 60, teinte, 0, 255] if toit else [SOURCES[source] * 60, teinte, etages, nature * 60]))
        principal = toit_principal(parts)
        nom = b.get("nom") or (json.loads(b["names"]).get("primary") if isinstance(b.get("names"), str) else None)
        lignes.append({
            "id_bati": b["id_bati"], "id_source": b["id_source"], "nom": nom, "hauteur": round(haut - b["z_sol"], 2),
            "hauteur_toit": round(principal - b["z_sol"], 2), "source_hauteur": source, "z_sol": b["z_sol"],
            "z_toit": round(haut, 2), "z_rive": round(z_rive, 2) if any(map(len, rive)) else None, "etages_deduits": etages, "facade": ("maison", "immeuble", "atelier", "abri")[nature],
            "z_contour": b.get("z_contour") if not b.get("contour_sans_z", True) else None, "erreur_toit_m": round(a["rf_rmse_lod22"], 2) if source == "lidar_2015" else None,
            "point_haut_lidar": round(sommets[b["id_bati"]] - b["z_sol"], 2) if np.isfinite(sommets[b["id_bati"]]) else None,
            "pans_de_toit": a.get("rf_roof_planes") if source == "lidar_2015" else None,
            "surface_m2": round(b["geometry"].area, 1), "tuile": f"{i}_{j}", "triangles": n_tri, "geometry": b["geometry"]})
    tuiles = []
    for (i, j), q in sorted(paquets.items()):
        c = (CARRE_X0 + j * COTE + COTE // 2, CARRE_Y0 + CARRE - i * COTE - COTE // 2)
        parties = []
        for toit, nom, couleur in ((True, "Toit", (.62, .6, .57)), (False, "Mur", (.85, .82, .76))):
            if not q[toit]:
                continue
            base = np.cumsum([0] + [len(x[0]) for x in q[toit]])
            parties.append({
                "nom": nom, "couleur": couleur,
                "sommets": m.vers_gltf(np.concatenate([x[0] for x in q[toit]]) - [*c, 0]),
                "triangles": np.concatenate([x[1] + d for x, d in zip(q[toit], base)]),
                "normales": m.vers_gltf(np.concatenate([x[2] for x in q[toit]])),
                "uv": np.concatenate([x[3] for x in q[toit]]),
                "couleurs": np.concatenate([np.tile(x[6], (len(x[0]), 1)) for x in q[toit]]),
                **({} if toit else {"uv1": np.concatenate([x[4] for x in q[toit]]), "uv2": np.concatenate([x[5] for x in q[toit]])})})
        nom = f"SM_{'Bati' if couche == 'bdcarto' else 'BatiOSM'}_{i}_{j}"
        m.ecrire_glb(PRODUITS / "gltf" / dossier / f"{nom}.glb", parties, {"est": c[0], "nord": c[1]})
        tuiles.append({"fichier": f"{dossier}/{nom}.glb", "est": c[0], "nord": c[1],
                       "triangles": int(sum(len(p["triangles"]) for p in parties)),
                       "position_unreal_cm": [100 * (c[0] - ORIGINE[0]), -100 * (c[1] - ORIGINE[1]), 0]})
    return gpd.GeoDataFrame(lignes, crs=CRS_TRAVAIL), tuiles


def table_unreal(d, chemin):
    """Attributs et contour extérieur en cm, repère d'Unreal (X est, Y sud), pour la recherche au clic."""
    def points(p):
        q = np.asarray(p.exterior.coords)[:-1]
        return np.rint(np.c_[q[:, 0] - ORIGINE[0], ORIGINE[1] - q[:, 1]] * 100).astype(int).ravel().tolist()
    r = [{"id": x.id_bati, "nom": x.nom if isinstance(x.nom, str) else "", "h": x.hauteur_toit, "hmax": x.hauteur, "src": x.source_hauteur, "sol": x.z_sol, "toit": x.z_toit,
          "err": None if pd.isna(x.erreur_toit_m) else x.erreur_toit_m, "p": points(x.geometry)} for x in d.itertuples()]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(r, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def bilan(d):
    l = d[d.source_hauteur == "lidar_2015"]
    return {"volumes": len(d), "objets_source": int(d.id_source.nunique()), "source_hauteur": d.source_hauteur.value_counts().to_dict(),
            "triangles": int(d.triangles.sum()),
            "erreur_toit_lidar_m_centiles_50_75_90": [round(float(v), 2) for v in np.nanpercentile(l.erreur_toit_m.astype(float), [50, 75, 90])],
            "hauteur_toit_centiles_5_50_95_max": [round(float(v), 1) for v in (*np.percentile(d.hauteur_toit, [5, 50, 95]), d.hauteur_toit.max())],
            # Arbre, clocher ou mât vu par le laser et absent du volume
            "point_laser_plus_de_6m_au_dessus": int((l.point_haut_lidar.astype(float) - l.hauteur > 6).sum()),
            "point_le_plus_haut": round(float(d.hauteur.max()), 1)}


def main():
    for x in ("batiments", "batiments_osm"):
        shutil.rmtree(PRODUITS / "gltf" / x, ignore_errors=True)
    bd, t1 = produire("bdcarto", "batiments")
    osm, t2 = produire("osm", "batiments_osm")
    (PRODUITS / "gltf" / "batiments.json").write_text(json.dumps({"crs": CRS_TRAVAIL, "origine": ORIGINE, "tuiles": t1 + t2}, indent=1), encoding="utf-8")
    bd.to_file(PRODUITS / "batiments.gpkg", layer="batiments", driver="GPKG")
    osm.to_file(PRODUITS / "batiments_osm.gpkg", layer="batiments", driver="GPKG")
    table_unreal(bd, PRODUITS / "unreal" / "batiments.json")
    table_unreal(osm, PRODUITS / "unreal" / "batiments_osm.json")

    # Critère du brief : 100 % des contours du pilote affichés, ou la liste des absents
    pilote = gpd.GeoSeries([box(*PILOTE)], crs="EPSG:4326").to_crs(CRS_TRAVAIL).iloc[0]
    s = gpd.read_file(BATI, layer="bati", bbox=tuple(PILOTE)).to_crs(CRS_TRAVAIL)
    attendus = set(s.id_source[s.geometry.centroid.within(pilote)])
    p = bd[bd.id_source.isin(attendus)]
    r = {"carre_4096m": bilan(bd), "pilote_du_brief": bilan(p) | {
            "contours_attendus": len(attendus), 
            "absents": [{"id_source": int(v), "raison": f"contour de {s.area[s.id_source == v].iloc[0]:.2f} m² : erreur de saisie"
                         if s.area[s.id_source == v].iloc[0] < 0.5 else "à examiner"} for v in sorted(attendus - set(bd.id_source))],
            "sans_triangle": p.id_bati[p.triangles == 0].tolist()},
         "ajouts_openstreetmap": bilan(osm)}
    (RAPPORTS / "batiments_modele.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(r, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
