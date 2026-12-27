"""Décor autour de la maquette : les villes voisines (Faa'a, Pirae, Arue, Mahina) en volumes légers, et des arbres jusqu'à 2,5 km.

Ce n'est pas l'extension de la phase 3, seulement ce qu'on voit au loin depuis Papeete. Tout disparaît dans la vue Provenance.
Mesuré : le contour de chaque bâtiment et l'altitude de sa gouttière (BD carto), le relief (horizon, mailles de 8 m), la part de
verdure de chaque endroit (Sentinel-2). Déduit : la pente des toits, leur clarté, les façades, et chaque arbre, tiré parmi ceux que
le laser a mesurés à Papeete sur une pente semblable.
Sorties : produits/gltf/habillage/SM_voisins_*.glb, produits/gltf/habillage_voisins.json, Donnees/instances_voisins.bin,
          docs/rapports/voisins.json
Usage : python scripts/44_voisins.py            une minute
"""
import importlib
import json
import struct

import geopandas as gpd
import mapbox_earcut
import numpy as np
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject
from scipy import ndimage as ndi

from commun import (BATI_COURONNE, BRUT, CARRE, CARRE_X0, CARRE_Y0, COUCHES, COURONNE, COURONNE_LONLAT, CRS_TRAVAIL, HORIZON_NX, HORIZON_NY, HORIZON_X0, HORIZON_Y0,
                    ORIGINE, PAS_H, PRODUITS, RAPPORTS, en_metres)
from maillage import ecrire_glb, vers_gltf

K = importlib.import_module("42_couronne")
P = importlib.import_module("76_planter")
S = importlib.import_module("36_sol")
TUILE = 1024
X0, Y1, NX, NY, PAS = COURONNE
CARRE_BOITE = shapely.box(CARRE_X0, CARRE_Y0, CARRE_X0 + CARRE, CARRE_Y0 + CARRE)
PENTE_TOIT, DEBORD = np.tan(np.radians(19)), .5         # tôle : pente courante, non mesurée ici
PORTEE, PLEIN = 2500., 1500.                            # m autour de la maquette : plus d'arbres au-delà ; semis complet en deçà
MAILLE = 7.                                             # m entre deux emplacements d'arbre


def relief():
    with rasterio.open(PRODUITS / "relief_horizon.tif") as r:
        z = r.read(1)

    def f(e, n):
        i, j = (HORIZON_Y0 + HORIZON_NY * PAS_H - n) / PAS_H, (e - HORIZON_X0) / PAS_H
        return ndi.map_coordinates(z, [i, j], order=1, mode="nearest")
    return f


def bande(nom, x0, y1, nx, ny, pas):
    """Une bande de Sentinel-2 sur la grille voulue."""
    f = np.zeros((ny, nx), "f4")
    with rasterio.open(next((BRUT / "sentinel2_20250720").glob(f"{nom}.tif"))) as r:
        reproject(rasterio.band(r, 1), f, dst_transform=from_origin(x0, y1, pas, pas), dst_crs=CRS_TRAVAIL, resampling=Resampling.bilinear)
    return f


def verdure(*g):
    r, p = bande("B04", *g), bande("B08", *g)
    return (p - r) / np.maximum(p + r, 1)


# ---------- volumes

def mur(q, z0, z1, sol, teinte, etages, genre):
    """Panneaux d'un contour tournant à gauche : repères de façade identiques à ceux de 33_batiments.py."""
    a, b = q, np.roll(q, -1, 0)
    d = b - a
    L = np.hypot(*d.T)
    k = L > .05
    a, b, d, L = a[k], b[k], d[k], L[k]
    n = np.c_[d[:, 1], -d[:, 0], np.zeros(len(d))] / L[:, None]
    m = len(a)
    s = np.stack([np.c_[a, np.full(m, z0)], np.c_[b, np.full(m, z0)], np.c_[b, np.full(m, z1)], np.c_[a, np.full(m, z1)]], 1).reshape(-1, 3)
    o = np.zeros(m)
    uv = np.stack([np.c_[o, o + z0 - sol], np.c_[L, o + z0 - sol], np.c_[L, o + z1 - sol], np.c_[o, o + z1 - sol]], 1).reshape(-1, 2)
    i = np.arange(m)[:, None] * 4
    return {"sommets": s, "triangles": np.concatenate([i + [0, 1, 2], i + [0, 2, 3]]), "normales": np.repeat(n, 4, 0), "uv": uv,
            "uv1": np.repeat(np.c_[L, np.full(m, z1 - sol)], 4, 0), "uv2": np.tile([0., 0.], (4 * m, 1)),
            "couleurs": np.tile(np.array([120, teinte, etages, genre * 60], "u1"), (4 * m, 1))}


def pans(liste, rvb):
    """Faces planes convexes, chacune avec sa normale vers le haut."""
    s, t, n = [], [], []
    for f in liste:
        f = np.asarray(f, "f8")
        c = np.cross(f[1] - f[0], f[2] - f[0])
        if c[2] < 0:
            f, c = f[::-1], -c
        k = sum(map(len, s))
        t += [(k, k + i, k + i + 1) for i in range(1, len(f) - 1)]
        s.append(f)
        n.append(np.tile(c / np.linalg.norm(c), (len(f), 1)))
    s = np.concatenate(s)
    return {"sommets": s, "triangles": np.array(t), "normales": np.concatenate(n), "uv": s[:, :2] - s[0, :2], "couleurs": np.tile(np.array([*rvb, 255], "u1"), (len(s), 1))}


def croupe(r, z):
    """Toit à quatre pans sur un rectangle, avec son débord."""
    r = shapely.get_coordinates(shapely.minimum_rotated_rectangle(shapely.buffer(r, DEBORD, join_style="mitre")))[:4]
    if np.hypot(*(r[1] - r[0])) < np.hypot(*(r[2] - r[1])):
        r = np.roll(r, -1, 0)
    l = np.hypot(*(r[2] - r[1]))
    u = (r[1] - r[0]) / np.hypot(*(r[1] - r[0]))
    h = l / 2 * PENTE_TOIT
    z = z - DEBORD * PENTE_TOIT * .6
    g, d = (r[0] + r[3]) / 2 + u * l / 2, (r[1] + r[2]) / 2 - u * l / 2
    b = [np.r_[x, z] for x in r]
    g, d = np.r_[g, z + h], np.r_[d, z + h]
    if np.hypot(*(g - d)[:2]) < .3:
        return [(b[0], b[1], g), (b[1], b[2], g), (b[2], b[3], g), (b[3], b[0], g)]
    return [(b[0], b[1], d, g), (b[1], b[2], d), (b[2], b[3], g, d), (b[3], b[0], g)]


def dalle(p, z):
    c = shapely.get_coordinates(p.exterior)[:-1]
    t = mapbox_earcut.triangulate_float64(c - c[0], np.array([len(c)], "u4")).reshape(-1, 3)
    return [np.c_[c[f], np.full(3, z)] for f in t]


def batiments(alt, rng):
    g = gpd.read_file(BATI_COURONNE).to_crs(CRS_TRAVAIL)
    g = g[~g.intersects(CARRE_BOITE)].explode(ignore_index=True)                 # à cheval sur le bord : 33_batiments.py, d'après le laser
    g = g[g.area > 8].reset_index(drop=True)
    couleur = K.srgb(K.teintes(rng, len(g))).round().astype(int)
    tas, bilan = {}, {"batiments": 0, "gouttiere_mesuree": 0, "toits_a_pans": 0, "toits_plats": 0}
    for k, f in enumerate(g.geometry.values):
        c = shapely.get_coordinates(f.exterior, include_z=True) if f.has_z else np.c_[shapely.get_coordinates(f.exterior), np.full(len(f.exterior.coords), np.nan)]
        p = shapely.simplify(shapely.force_2d(shapely.Polygon(f.exterior)), .25)
        if p.geom_type != "Polygon" or p.area < 8 or not p.is_valid:
            continue
        p = shapely.geometry.polygon.orient(p)
        q = shapely.get_coordinates(p.exterior)[:-1]
        sols = alt(q[:, 0], q[:, 1])
        sol, bas = float(np.median(sols)), float(sols.min())
        if sol < .2:
            continue
        z = float(np.nanmedian(c[:, 2])) if np.isfinite(c[:, 2]).any() else np.nan
        vu = np.isfinite(z) and 2. <= z - bas <= 60
        z = max(z, sol + 2.2) if vu else sol + 3.
        etages = int(np.clip(round((z - sol) / 3), 1, 20))
        genre = 3 if p.area < 25 else 2 if p.area > 900 and etages <= 2 else 1 if etages >= 3 or p.area > 450 else 0
        r = shapely.minimum_rotated_rectangle(p)
        pentu = genre != 1 and p.area / r.area > .80 and min(np.hypot(*np.diff(shapely.get_coordinates(r), axis=0)[:2].T)) < 32
        faces = croupe(p, z) if pentu else dalle(p, z)
        t = tuple(np.floor((np.array([p.centroid.x, p.centroid.y]) - (X0, Y1 - NY * PAS)) / TUILE).astype(int))
        d = tas.setdefault(t, {"Mur": [], "Monument": []})
        d["Mur"].append(mur(q, bas - 1.5, z, sol, int(rng.integers(256)), etages, genre))
        d["Monument"].append(pans(faces, couleur[k]))
        bilan["batiments"] += 1
        bilan["gouttiere_mesuree"] += int(vu)
        bilan["toits_a_pans" if pentu else "toits_plats"] += 1
    return tas, bilan


def ecrire(tas):
    liste = []
    for (i, j), d in sorted(tas.items()):
        c = np.array([X0 + (i + .5) * TUILE, Y1 - NY * PAS + (j + .5) * TUILE, 0])
        parts = []
        for nom, l in d.items():
            debut = np.cumsum([0] + [len(x["sommets"]) for x in l[:-1]])
            q = {k: np.concatenate([x[k] for x in l]) for k in l[0] if k != "triangles"}
            parts.append({"nom": nom, **q, "sommets": vers_gltf(q["sommets"] - c), "normales": vers_gltf(q["normales"]),
                          "triangles": np.concatenate([x["triangles"] + k for x, k in zip(l, debut)])})
        f = f"habillage/SM_voisins_{i}_{j}.glb"
        ecrire_glb(PRODUITS / "gltf" / f, parts)
        liste.append({"fichier": f, "est": float(c[0]), "nord": float(c[1]), "triangles": int(sum(len(p["triangles"]) for p in parts)),
                      "position_unreal_cm": [100 * (c[0] - ORIGINE[0]), 100 * (ORIGINE[1] - c[1]), 0]})
    noms = {x["fichier"] for x in liste}
    for f in (PRODUITS / "gltf" / "habillage").glob("SM_voisins_*.glb"):                # tuiles d'un calcul précédent
        if f"habillage/{f.name}" not in noms:
            f.unlink()
    (PRODUITS / "gltf" / "habillage_voisins.json").write_text(json.dumps({"tuiles": liste}, indent=1), encoding="utf-8")
    return sum(x["triangles"] for x in liste)


# ---------- arbres

def lire_arbres():
    """Les arbres plantés à Papeete : modèles, et une ligne par arbre."""
    o = (P.DONNEES_UE / "instances_arbres.bin").read_bytes()
    n = struct.unpack_from("<I", o, 8)[0]
    m = [(o[12 + 68 * i:76 + 68 * i].rstrip(b"\0").decode(), struct.unpack_from("<f", o, 76 + 68 * i)[0]) for i in range(n)]
    plus = [("vers_est", "<f4"), ("vers_sud", "<f4")] if o[4] == 2 else []              # 76b_degager.py ajoute l'inclinaison
    t = np.frombuffer(o, np.dtype(P.T_INSTANCE.descr + plus), offset=16 + 68 * n)
    r = np.zeros(len(t), P.T_INSTANCE)
    for c in P.T_INSTANCE.names:
        r[c] = t[c]
    return m, r


def couvert_selon_verdure():
    """À Papeete, part du sol sous les arbres (laser) selon l'indice de verdure (satellite), hors toits et chaussées."""
    pas = 8
    m = CARRE // pas
    bloc = lambda a: np.asarray(a, "f4").reshape(m, S.N // m, m, S.N // m).mean((1, 3))
    v = verdure(CARRE_X0, CARRE_Y0 + CARRE, m, m, pas)
    libre = 1 - bloc((np.array(S.lire("bati")) > 0) | (np.array(S.lire("routes")) >= .5))
    couvert = np.clip(bloc(np.array(S.lire("arbres")) > 0) / np.maximum(libre, .2), 0, 1)
    # Un feuillage renvoie plus d'échos qu'un sol nu : exiger une couverture serrée ne garderait que des arbres
    vu = ndi.uniform_filter(bloc(np.isfinite(np.array(S.lire("hauteur")))), 7) > .25
    k = (libre > .5) & vu & (S.relief()[pas::2 * pas, pas::2 * pas] > .8)
    x = np.linspace(.05, .95, 19)
    y = np.array([np.median(couvert[k & (np.abs(v - a) < .04)]) if (k & (np.abs(v - a) < .04)).sum() > 40 else np.nan for a in x])
    bon = np.isfinite(y)
    return lambda q: np.interp(q, x[bon], np.maximum.accumulate(y[bon])), dict(zip(x[bon].round(2).tolist(), y[bon].round(2).tolist()))


def arbres(alt, rng):
    courbe, table = couvert_selon_verdure()
    fin = 4
    nx, ny = NX * PAS // fin, NY * PAS // fin
    g = shapely.force_2d(gpd.read_file(BATI_COURONNE).to_crs(CRS_TRAVAIL).geometry.values)
    r = gpd.read_file(COUCHES, layer="routes", bbox=COURONNE_LONLAT, columns=["classement"]).to_crs(CRS_TRAVAIL)
    ligne = shapely.buffer(shapely.force_2d(r.geometry.values), [K.LARGEUR.get(x, 5) / 2 + 1 for x in r.classement], cap_style="flat")
    pris = rasterize([(f, 1) for f in (*shapely.buffer(g, 1.5), *ligne)], (ny, nx), transform=from_origin(X0, Y1, fin, fin), dtype="uint8") > 0
    v = ndi.zoom(verdure(X0, Y1, NX * PAS // 8, NY * PAS // 8, 8), 8 // fin, order=1)
    # Le pixel mélange toits et jardins : la verdure se partage entre les mailles libres
    libre = ndi.uniform_filter((~pris).astype("f4"), 5)
    part = np.where(pris, 0, courbe(np.clip(v / np.clip(libre, .45, 1), 0, .95)))
    e, n = (q.ravel() + rng.uniform(-.45, .45, q.size) * MAILLE for q in np.meshgrid(np.arange(X0, X0 + NX * PAS, MAILLE), np.arange(Y1 - NY * PAS, Y1, MAILLE)))
    d = shapely.distance(shapely.points(e, n), CARRE_BOITE)
    k = (d > 1) & (d < PORTEE)
    e, n, d = e[k], n[k], d[k]
    i, j = np.clip(((Y1 - n) / fin).astype(int), 0, ny - 1), np.clip(((e - X0) / fin).astype(int), 0, nx - 1)
    k = rng.uniform(size=len(e)) < part[i, j] * np.clip((PORTEE - d) / (PORTEE - PLEIN), 0, 1)
    e, n = e[k], n[k]
    z = alt(e, n)
    k = z > .8
    e, n, z = e[k], n[k], z[k]
    raide = np.hypot(alt(e + 8, n) - alt(e - 8, n), alt(e, n + 8) - alt(e, n - 8)) / 16 >= P.PENTE

    noms, a = lire_arbres()
    m = json.loads(P.MODELES.read_text(encoding="utf-8"))["arbres"]
    rayon = np.array([x["rayon_m"] for x in m])[a["modele"]] * a["large"]
    grand = (rayon > 2.8) & (rayon < 8) & ~np.char.startswith(np.array([x["nom"] for x in m])[a["modele"]].astype(str), "fourre")
    a, rayon = a[grand], rayon[grand]
    fleuri = np.array(["fleuri" in x["nom"] for x in m])[a["modele"]]
    zp = S.relief()[::4, ::4]
    gy, gx = np.gradient(ndi.gaussian_filter(zp, 2), 2.)
    est, nord = en_metres(a).T
    ip, jp = np.clip(((CARRE_Y0 + CARRE - nord) / 2).astype(int), 0, len(zp) - 1), np.clip(((est - CARRE_X0) / 2).astype(int), 0, len(zp) - 1)
    ap = np.hypot(gx, gy)[ip, jp] >= P.PENTE
    t = np.zeros(len(e), P.T_INSTANCE)
    for s in (False, True):
        k, q = np.flatnonzero(raide == s), np.flatnonzero(ap == s)
        p = rayon[q] * np.where(fleuri[q], .3, 1)              # vus de loin, trop de flamboyants en fleurs sautent aux yeux
        t[k] = a[rng.choice(q, len(k), p=p / p.sum())]
    t["x"], t["y"], t["z"] = 100 * (e - ORIGINE[0]), 100 * (ORIGINE[1] - n), 100 * z - 60          # le relief de l'horizon est simplifié à 1 m près
    genre = np.array([next(g for g in P.FAMILLES if x["nom"].startswith(g)) for x in m])
    t["lacet"], t["teinte"] = rng.uniform(0, 360, len(t)), P.familles(np.c_[e, n], genre[t["modele"]], rng)
    P.ecrire_instances("voisins", noms, t)
    return {"arbres": len(t), "couvert_selon_indice_de_verdure": table}


def main():
    rng = np.random.default_rng(44)
    alt = relief()
    tas, b = batiments(alt, rng)
    b["triangles"] = ecrire(tas)
    b |= arbres(alt, rng)
    (RAPPORTS / "voisins.json").write_text(json.dumps(b, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(b, ensure_ascii=False))


if __name__ == "__main__":
    main()
