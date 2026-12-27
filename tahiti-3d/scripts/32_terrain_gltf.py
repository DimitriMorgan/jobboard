"""Transforme le relief assemblé en tuiles glTF, denses là où le terrain est détaillé.

- terrain/ : carré du pilote, tuiles de 512 m, erreur visée 10 cm.
- horizon/ : Tahiti, Moorea et les fonds, tuiles de 8192 m, erreur visée de 1 m près de Papeete à 4 m au loin.
Les deux maillages partagent leur bord : pas de fissure. Les quais, étalés sur 1 m par la grille, sont
redressés sur le mur que construit 78_rues.py, avec les hauteurs du LiDAR à 2-4 m de part et d'autre.
Sous un bâtiment, le sol n'est pas mesuré et ne se voit pas : il y est tenu sous le toit (à lancer après 33_batiments.py). Le relief, lui, ne bouge pas.
Entre les murs de la trémie du boulevard Pomare, la chaussée est mise à plat (80_monuments.py).
Chaque sommet porte son code de provenance (SOURCES_RELIEF) dans le rouge de COLOR_0, multiplié par CODE_RELIEF.
Sorties : data/produits/gltf/{terrain,horizon}/*.glb, terrain.json (positions), docs/rapports/maillage_terrain.json
"""
import importlib
import json

import geopandas as gpd
import numba
import numpy as np
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy import ndimage as ndi

import maillage as m
from commun import (CARRE, CARRE_X0, CARRE_Y0, CODE_RELIEF, CRS_TRAVAIL, HORIZON_NX, HORIZON_NY, HORIZON_X0,
                    HORIZON_Y0, ORIGINE, PAS_H, PRODUITS, RAPPORTS, TUILE)

R = importlib.import_module("78_rues")                  # les murs de quai

ERREUR_PILOTE = 0.10
ERREUR_HORIZON_TERRE = (1.0, 4.0)   # m : de près, de loin. 1 m tous les 5 km, soit un tiers de pixel vu de Papeete
ERREUR_HORIZON_MER = 0.04           # part de la profondeur
TUILE_H, TUILE_GLB_H = 128, 1024                        # en mailles de 8 m
SOUS_TOIT = 0.3                                         # m : garde entre le sol caché et le toit, plus que l'erreur du maillage
QUAI_PORTEE = 2.0                                       # m : largeur corrigée de part et d'autre d'un quai
SOUS_DALLE = 0.06                                       # m : garde entre le sol caché et la dalle d'un quai
SORTIE = PRODUITS / "gltf"


def lire(nom):
    with rasterio.open(PRODUITS / nom) as s:
        return s.read(1)


def sous_les_ponts(z):
    """Aux culées, le laser a étalé la marche du quai : le sol perçait le tablier (84_ponts.py). Il reste juste dessous, à fleur sur un mètre autour."""
    f = PRODUITS / "unreal" / "ponts.npz"
    if not f.exists():
        return z
    p, n = np.load(f), 2 * CARRE
    t = np.full((n + 1, n + 1), np.nan, "f4")
    t[np.divmod(p["maille"], n)] = p["z"]
    loin, (i, j) = ndi.distance_transform_edt(np.isnan(t), return_indices=True)
    loin, tablier = loin[::2, ::2] / 2, t[i[::2, ::2], j[::2, ::2]]
    k = (loin < 1.3) & (z > tablier - .05) & (z < tablier + 1.2)
    print(f"{int(k.sum())} noeuds du sol ramenés sous les ponts")
    return np.where(k, tablier - np.where(loin < .3, .06, .01), z).astype(z.dtype)


def tenir_sous_les_toits(z):
    """Abaisse les noeuds situés dans une emprise et au-dessus du plus bas du toit à 1 m autour d'eux. Aucun noeud hors d'une emprise n'est touché.
    Rend un nouveau tableau."""
    emprises, n = [gpd.read_file(PRODUITS / f"{n}.gpkg", columns=["z_sol"]) for n in ("batiments", "batiments_osm")], 2 * CARRE + 1
    dans = rasterize([(g, 1) for e in emprises for g in e.geometry], (n, n), transform=from_origin(CARRE_X0 - .25, CARRE_Y0 + CARRE + .25, .5, .5), dtype="uint8") > 0
    r = z.copy()
    for t in json.loads((SORTIE / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        v = m.lire_glb(SORTIE / t["fichier"]) + [t["est"] - CARRE_X0, t["nord"] - CARRE_Y0, 0]
        (x0, y0), (x1, y1) = np.floor(v[:, :, :2].min((0, 1))).astype(int), np.ceil(v[:, :, :2].max((0, 1))).astype(int)
        i0, i1, j0, j1 = max(CARRE - y1, 0), min(CARRE - y0, CARRE), max(x0, 0), min(x1, CARRE)
        d = dans[2 * i0:2 * i1 + 1, 2 * j0:2 * j1 + 1]
        i, j = np.nonzero(d)
        toit = np.full(d.shape, np.inf)
        toit[i, j] = np.nan_to_num(m.altitudes(np.c_[j0 + j / 2, CARRE - i0 - i / 2], v), nan=np.inf)
        bas = np.where(d, ndi.minimum_filter(toit, 5), np.inf)[::2, ::2] - SOUS_TOIT
        w = r[i0:i1 + 1, j0:j1 + 1]
        w[bas < w] = bas[bas < w]
    return r, {"noeuds_abaisses": int((r < z).sum()), "de_plus_d_un_metre": int((r < z - 1).sum())}


def raidir_quais(z, xy, murs):
    """Rend (est, nord, altitude) corrigés des noeuds proches d'un mur de quai, et leur rangée : 1 contre le mur côté terre, -1 côté eau, 0 plus loin.

    Le mur est celui que 78_rues.py construit, posé sur la marche vue par le laser : le tracé de la BD carto passe jusqu'à 4 m à côté, et le terrain
    redressé dessus sortait de l'eau devant le mur. Les noeuds à moins de QUAI_PORTEE prennent l'altitude franche de leur côté, juste sous la dalle
    côté terre, et la rangée la plus proche est amenée au mur."""
    q = np.concatenate([np.c_[k["bord"][:-1], k["bord"][1:]] for k in murs])
    mer = np.concatenate([k["mer"][:-1] + k["mer"][1:] for k in murs])
    haut = np.concatenate([np.minimum(k["sol"][:-1], k["sol"][1:]) for k in murs]) - SOUS_DALLE
    bout = np.concatenate([np.arange(len(k["bord"]) - 1) % (len(k["bord"]) - 2) == 0 for k in murs])
    creux = []                                          # un angle où l'eau entre dans la terre : les faces du terrain y couperaient au plus court, par l'eau
    for k in murs:
        n = np.arange(len(k["bord"]) - 1)
        i0, i1 = np.maximum(n - 2, 0), np.minimum(n + 3, len(n))
        creux.append(((k["mer"][i1] - k["mer"][i0]) * (k["bord"][i1] - k["bord"][i0])).sum(1) < -.5)
    creux = np.concatenate(creux)
    u = (q[:, 2:] - q[:, :2]) / np.hypot(q[:, 2] - q[:, 0], q[:, 3] - q[:, 1])[:, None]
    g = np.c_[-u[:, 1], u[:, 0]]                        # vers la gauche du mur
    milieu = (q[:, :2] + q[:, 2:]) / 2
    cote = np.where((g * mer).sum(1) > 0, -1, 1)        # 1 : la terre est à gauche
    v = [z[np.rint(CARRE_Y0 + CARRE - y[:, 1]).astype(int), np.rint(y[:, 0] - CARRE_X0).astype(int)]
         for y in (milieu - (cote * d)[:, None] * g + t * u for t in (-1.5, 0, 1.5) for d in (2, 3, 4))]
    large = np.median(v, 0)
    bas, a_sec = np.minimum(large, -.6), large > 0           # un mur qui dépasse son coin entre dans la terre : on n'y creuse pas
    longueur = {"redressee_m": round(float(np.hypot(*(q[:, 2:] - q[:, :2]).T).sum())), "murs": len(murs)}
    seg = shapely.linestrings(q.reshape(-1, 2, 2))

    pres = ndi.binary_dilation(rasterize_lignes(seg, z.shape), np.ones((5, 5)))
    i, j = np.nonzero(pres)
    p = xy(i, j)
    a, b = shapely.STRtree(seg).query(shapely.points(p), predicate="dwithin", distance=QUAI_PORTEE)
    w = p[a] - q[b, :2]
    long_ = np.hypot(*(q[b, 2:] - q[b, :2]).T)
    t = np.clip((w * u[b]).sum(1), 0, long_)
    perp = (w * g[b]).sum(1) * cote[b]                  # positif côté terre
    d = np.hypot(*(w - t[:, None] * u[b]).T)
    ordre = np.lexsort((-np.abs(perp), np.round(d, 6), a))      # à distance égale : le tronçon le plus de face
    a, b, t, perp, d = (v[ordre] for v in (a, b, t, perp, d))
    premier = np.r_[True, a[1:] != a[:-1]]
    a, b, t, perp, d = (v[premier] for v in (a, b, t, perp, d))
    k = (np.abs(np.abs(perp) - d) < 0.35) | ~bout[b]    # pas au-delà d'un bout de quai
    dalle = rasterize([d for d, _ in R.dalles_de_quai(murs)], z.shape, transform=from_origin(CARRE_X0 - .5, CARRE_Y0 + CARRE + .5, 1, 1), dtype="uint8") > 0
    coin = ~dalle & (ndi.minimum_filter(z, 3) < -.3)            # mais le creux entre deux murs, au bord de l'eau et hors de toute dalle, est bien de l'eau
    k &= (perp > 0) | ~a_sec[b] | coin[i[a], j[a]]
    a, b, t, perp, d = (v[k] for v in (a, b, t, perp, d))
    i, j = i[a], j[a]
    terre = perp > 0
    # Rangée de contact : un voisin de l'autre côté
    camp = np.zeros(z.shape, "i1")
    camp[i, j] = np.where(terre, 1, -1)
    contact = np.where(terre, ndi.binary_dilation(camp < 0, np.ones((3, 3)))[i, j],
                       ndi.binary_dilation(camp > 0, np.ones((3, 3)))[i, j])
    P = p[a].copy()
    # Côté terre, le sol s'arrête 45 cm derrière le mur, 1 m dans un angle, caché par le couronnement et la dalle : posé contre lui, il ressortait devant
    ecart = np.where(terre, .45 + .55 * creux[b], -.02)[:, None] * cote[b][:, None] * g[b]
    P[contact] = (q[b, :2] + t[:, None] * u[b] + ecart)[contact]
    return (i, j), np.c_[P, np.where(terre, haut[b], bas[b])], np.where(contact, np.where(terre, 1, -1), 0), longueur


def tenir_sous_les_quais(z, murs):
    """Sous la dalle d'un quai, le sol ne se voit pas : il reste juste dessous. Au-delà de 40 cm au-dessus, c'est un muret ou une borne : il garde sa place."""
    niveau = rasterize(R.dalles_de_quai(murs), z.shape, fill=np.nan, transform=from_origin(CARRE_X0 - .5, CARRE_Y0 + CARRE + .5, 1, 1), dtype="float32") - SOUS_DALLE
    k = (z > niveau) & (z < niveau + .4)
    print(f"{int(k.sum())} noeuds du sol ramenés sous la dalle des quais")
    return np.where(k, niveau, z).astype(z.dtype)


def rasterize_lignes(seg, forme):
    return rasterize([(s, 1) for s in seg], forme, transform=from_origin(CARRE_X0 - .5, CARRE_Y0 + CARRE + .5, 1, 1),
                     all_touched=True, dtype="uint8") > 0


def assembler(T, pos, src, normales):
    """Un dictionnaire de primitive glTF à partir d'indices de grille."""
    cle = T[..., 0].astype(np.int64) * 100_000 + T[..., 1]
    u, t = np.unique(cle, return_inverse=True)
    i, j = u // 100_000, u % 100_000
    return pos(i, j), t.reshape(-1, 3), src[i, j], normales(i, j)


def pentes(z, pas):
    def f(i, j):
        i0, i1 = np.maximum(i - 1, 0), np.minimum(i + 1, z.shape[0] - 1)
        j0, j1 = np.maximum(j - 1, 0), np.minimum(j + 1, z.shape[1] - 1)
        dx = (z[i, j1] - z[i, j0]) / ((j1 - j0) * pas)
        dy = (z[i0, j] - z[i1, j]) / ((i1 - i0) * pas)
        n = np.stack([-dx, -dy, np.ones(len(i))], 1)
        return n / np.linalg.norm(n, axis=1, keepdims=True)
    return f


def separer_parois(p, t, s, n):
    """Donne aux faces presque verticales leurs propres sommets, pour un bord de quai net à l'éclairage."""
    v = p[t]
    f = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    f /= np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-9)
    mur = np.abs(f[:, 2]) < 0.35
    if not mur.any():
        return p, t, s, n
    k = np.arange(3 * mur.sum()).reshape(-1, 3) + len(p)
    q = t[mur].ravel()
    t = t.copy()
    t[mur] = k
    return np.r_[p, p[q]], t, np.r_[s, s[q]], np.r_[n, np.repeat(f[mur], 3, 0)]


def sens(p, t):
    """Faces tournées vers le haut (sens direct vu du ciel)."""
    a, b, c = (p[t[:, k]] for k in range(3))
    aire = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    return np.where((aire < 0)[:, None], t[:, ::-1], t), aire


@numba.njit(parallel=True, cache=True)
def ecarts(T, z, reste):
    """Écart entre le maillage et chaque noeud du relief."""
    for k in numba.prange(len(T)):
        (ay, ax), (by, bx), (cy, cx) = T[k]
        det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        for y in range(min(ay, by, cy), max(ay, by, cy) + 1):
            for x in range(min(ax, bx, cx), max(ax, bx, cx) + 1):
                u = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / det
                v = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / det
                w = 1 - u - v
                if u >= -1e-9 and v >= -1e-9 and w >= -1e-9:
                    reste[y, x] = u * z[ay, ax] + v * z[by, bx] + w * z[cy, cx] - z[y, x]


def ecrire(dossier, nom, centre, p, t, s, n, uv=None):
    local = p - np.array([*centre, 0])
    partie = {"nom": "Terrain", "sommets": m.vers_gltf(local), "triangles": t, "normales": m.vers_gltf(n),
              "couleurs": np.c_[s * CODE_RELIEF, np.zeros((len(s), 2)), np.full(len(s), 255)], "couleur": (.55, .53, .45)}
    if uv is not None:
        partie["uv"] = uv
    m.ecrire_glb(SORTIE / dossier / f"{nom}.glb", [partie], {"est": centre[0], "nord": centre[1]})
    e, no = centre[0] - ORIGINE[0], centre[1] - ORIGINE[1]
    return {"fichier": f"{dossier}/{nom}.glb", "est": centre[0], "nord": centre[1], "triangles": len(t), "sommets": len(p),
            "position_unreal_cm": [100 * e, -100 * no, 0]}


def pilote(z, src):
    n = CARRE
    # Bord droit entre deux noeuds de l'horizon : les deux maillages se touchent exactement
    b = np.arange(n + 1)
    for tr in ((0, slice(None)), (n, slice(None)), (slice(None), 0), (slice(None), n)):
        z[tr] = np.interp(b, b[::PAS_H], z[tr][::PAS_H])
    xy = lambda i, j: np.stack([CARRE_X0 + np.asarray(j, "f8"), CARRE_Y0 + n - np.asarray(i, "f8")], 1)
    murs = R.murs_de_quai()
    (qi, qj), q, rangee, longueur = raidir_quais(z, xy, murs)
    z = sous_les_ponts(importlib.import_module("80_monuments").creuser_la_tremie(z))
    pente = pentes(z, 1)                                # avant de baisser le sol caché : l'éclairage du sol visible ne change pas
    z, sous = tenir_sous_les_toits(tenir_sous_les_quais(z, murs))
    forcer = np.zeros(z.shape, bool)
    forcer[qi, qj] = True
    forcer = ndi.binary_dilation(forcer, np.ones((3, 3)))
    e = m.erreurs(z, np.full(z.shape, ERREUR_PILOTE, "f4"), forcer)
    m.forcer_tuiles(e, TUILE)
    tuiles = m.triangles(e, TUILE)

    X = np.stack(np.broadcast_arrays(CARRE_X0 + b[None, :], CARRE_Y0 + n - b[:, None], z.astype("f8")), -1).copy()
    origine = np.c_[X[qi, qj, :2], q[:, 2]]
    X[qi, qj] = q
    # Un sommet déplacé ne doit retourner aucun triangle, sauf ceux aplatis contre le mur, qu'il cache ; sinon il reste à sa place, côté terre d'abord :
    # un sommet laissé au large ferait sortir la terre devant le mur
    deplace, contre = np.zeros(z.shape, bool), np.zeros(z.shape, "i1")
    deplace[qi, qj], contre[qi, qj] = True, rangee
    pres = np.concatenate([t[deplace[t[..., 0], t[..., 1]].any(1)] for t in tuiles.values()])
    for _ in range(40):
        a = X[pres[..., 0], pres[..., 1]]
        aire = (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 1, 1] - a[:, 0, 1]) * (a[:, 2, 0] - a[:, 0, 0])
        bouge, rang = deplace[pres[..., 0], pres[..., 1]], contre[pres[..., 0], pres[..., 1]]
        faux = (aire * np.sign(np.median(aire)) < -1e-3) & bouge.any(1) & ~(bouge & (rang != 0)).all(1)
        terre = bouge & (rang == 1)
        faux = pres[faux[:, None] & np.where(terre.any(1)[:, None], terre, bouge)]
        if not len(faux):
            break
        deplace[faux[:, 0], faux[:, 1]] = False
        garde = deplace[qi, qj]
        X[qi[~garde], qj[~garde]] = origine[~garde]
    liste, total = [], 0
    reste = np.full(z.shape, np.nan, "f4")
    for (i, j), T in tuiles.items():
        ecarts(T.astype(np.int64), z, reste)
        c = (CARRE_X0 + j * TUILE + TUILE // 2, CARRE_Y0 + CARRE - i * TUILE - TUILE // 2)
        p, t, s, nn = assembler(T, lambda a, b_: X[a, b_], src, pente)
        t, _ = sens(p, t)
        p, t, s, nn = separer_parois(p, t, s, nn)
        uv = np.c_[(p[:, 0] - c[0]) / TUILE + .5, .5 - (p[:, 1] - c[1]) / TUILE]
        liste.append(ecrire("terrain", f"SM_Terrain_{i}_{j}", c, p, t, s, nn, uv))
        total += len(t)
    a = np.abs(reste)
    bilan = {"triangles": total, "sol_tenu_sous_les_toits": sous, "noeuds_non_couverts": int(np.isnan(reste).sum()),
             "ecart_au_relief_m": {"rmse": round(float(np.sqrt(np.nanmean(a ** 2))), 4), "p99": round(float(np.nanpercentile(a, 99)), 3),
                                   "max": round(float(np.nanmax(a)), 3)},
             "quais": longueur | {"sommets_redresses": int(deplace.sum()),
                       "sommets_laisses_en_place": int(len(qi) - deplace.sum())}}
    return liste, bilan


def horizon(bord):
    z, src = lire("relief_horizon.tif"), lire("relief_horizon_source.tif")
    liste, total, somme, nb, pire = [], 0, 0.0, 0, 0.0
    i0 = HORIZON_NY - (CARRE_Y0 - HORIZON_Y0 + CARRE) // PAS_H
    j0, k = (CARRE_X0 - HORIZON_X0) // PAS_H, CARRE // PAS_H
    demi = HORIZON_NY
    for d in range(2):      # deux carrés de 65 km, dont la frontière commune est entièrement gardée
        zz, ss = z[:, d * demi:(d + 1) * demi + 1], src[:, d * demi:(d + 1) * demi + 1]
        vide = np.isnan(zz)
        if vide.any():
            ij = ndi.distance_transform_edt(vide, return_distances=False, return_indices=True)
            zz = zz[tuple(ij)]
            del ij
        forcer = np.zeros(zz.shape, bool)
        forcer[:, -1 if d == 0 else 0] = True
        c0 = j0 - d * demi
        if 0 <= c0 < demi:
            for tr in ((slice(i0, i0 + k + 1), [c0, c0 + k]), ([i0, i0 + k], slice(c0, c0 + k + 1))):
                forcer[tr] = True
        y, x = np.ogrid[:zz.shape[0], :zz.shape[1]]
        loin = np.hypot(y - (i0 + k / 2), x - (c0 + k / 2)) * PAS_H
        tol = np.clip(loin / 5000, *ERREUR_HORIZON_TERRE).astype("f4")
        tol = np.where(zz > -1, tol, np.maximum(tol, -zz * ERREUR_HORIZON_MER)).astype("f4")
        e = m.erreurs(zz, tol, forcer)
        m.forcer_tuiles(e, TUILE_H)
        petites = m.triangles(e, TUILE_H)
        pente, g = pentes(zz, PAS_H), TUILE_GLB_H // TUILE_H
        for i in range(HORIZON_NY // TUILE_GLB_H):
            for j in range(demi // TUILE_GLB_H):
                T = []
                for a in range(g):
                    for b in range(g):
                        u, v = i * g + a, j * g + b
                        dans = i0 <= u * TUILE_H < i0 + k and c0 <= v * TUILE_H < c0 + k
                        if not dans:
                            T.append(petites[u, v])
                T = np.concatenate(T)
                T = T[~vide[T[..., 0], T[..., 1]].any(1)]
                if not len(T):
                    continue
                reste = np.full(zz.shape, np.nan, "f4") if (d, i, j) == (0, 0, 0) else reste
                ecarts(T.astype(np.int64), zz, reste)
                c = (HORIZON_X0 + (d * demi + j * TUILE_GLB_H + TUILE_GLB_H // 2) * PAS_H,
                     HORIZON_Y0 + (HORIZON_NY - i * TUILE_GLB_H - TUILE_GLB_H // 2) * PAS_H)
                pos = lambda a, b: np.c_[HORIZON_X0 + (d * demi + b) * PAS_H, HORIZON_Y0 + (HORIZON_NY - a) * PAS_H, zz[a, b]].astype("f8")
                p, t, s, n = assembler(T, pos, ss, pente)
                t, _ = sens(p, t)
                liste.append(ecrire("horizon", f"SM_Horizon_{i}_{d * demi // TUILE_GLB_H + j}", c, p, t, s, n))
                total += len(t)
        r = np.abs(reste[(zz > 0) & np.isfinite(reste)])
        somme, nb, pire = somme + float((r.astype("f8") ** 2).sum()), nb + r.size, max(pire, float(r.max(initial=0)))
        reste = np.full(zz.shape, np.nan, "f4")
    return liste, {"triangles": total, "ecart_au_relief_a_terre_m": {"rmse": round((somme / nb) ** .5, 3), "max": round(pire, 2)}}


def main():
    dates = lambda: {f"{d}/{f.name}": f.stat().st_mtime_ns for d in ("terrain", "horizon") for f in (SORTIE / d).glob("*.glb")}
    avant, z = dates(), lire("relief_pilote.tif")
    a, ba = pilote(z, lire("relief_pilote_source.tif"))
    print(json.dumps(ba, ensure_ascii=False), flush=True)
    b, bb = horizon(z)
    for bilan, liste in ((ba, a), (bb, b)):
        bilan["octets"] = sum((SORTIE / x["fichier"]).stat().st_size for x in liste)
    (SORTIE / "terrain.json").write_text(json.dumps({"crs": CRS_TRAVAIL, "origine": ORIGINE, "unite": "m", "tuiles": a + b},
                                                    indent=1), encoding="utf-8")
    (RAPPORTS / "maillage_terrain.json").write_text(json.dumps({"pilote": ba, "horizon": bb}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bb, ensure_ascii=False))
    voulus, apres = {x["fichier"] for x in a + b}, dates()
    for f in apres.keys() - voulus:                                                          # tuiles d'un calcul précédent
        (SORTIE / f).unlink()
    changees = sorted(f for f in voulus if avant.get(f) != apres[f])                          # les autres gardent leur date : Unreal ne les réimporte pas
    print(len(changees), "tuiles réécrites sur", len(voulus), ":", *changees)


if __name__ == "__main__":
    main()
