"""Ponts, viaduc de l'ouest et passerelle du boulevard Pomare.

Le relief laser ne garde que le sol : sous un pont, il descend jusqu'à la rivière ou à la route du dessous. Le tablier est reposé ici, à l'altitude que
les échos laser lui donnent, sur l'axe et la largeur de la BD carto. Où des arbres le cachent, il est tendu d'une rive à l'autre (déduit).
Parapets, épaisseur et piles : déduits, d'après les vues de rue de 2019 pour le viaduc et la passerelle.
Sorties : produits/gltf/habillage/SM_ponts_*.glb, produits/gltf/habillage_ponts.json, produits/unreal/ponts.npz (altitude du tablier, que maillage.Sol
rend à la place du sol : lignes, bordures, véhicules et lampadaires s'y posent), docs/rapports/ponts.json. Relit aussi les lignes blanches
des tabliers dans peinture.npy et met la couleur de la rue sous les tabliers dans T_Sol_Couleur.png. À lancer après 70, avant 76, 78, 79 et 80.
Usage : python scripts/84_ponts.py
"""
import importlib
import json

import numpy as np
import shapely
from PIL import Image
from scipy import ndimage as ndi

from commun import CARRE, CARRE_X0, CARRE_Y0, CODE_RELIEF, PRODUITS, RAPPORTS

S, R = importlib.import_module("36_sol"), importlib.import_module("78_rues")
COIN = np.array([CARRE_X0, CARRE_Y0])
# Milieu et longueur, repérés là où le relief se creuse de plus d'un mètre sous une rue (positions en m depuis le coin du carré)
PONTS = [("Motu Uta", 1143, 3047, 115), ("viaduc de l'ouest", 306, 1160, 64), ("Fautaua, embouchure", 3339, 3066, 26),
         ("Destremau", 773, 1193, 33), ("Pomare, sens ouest", 655, 1334, 36), ("Pomare, sens est", 658, 1322, 38), ("Papeava", 2866, 1141, 10),
         ("rue Paul Maz", 2828, 1098, 5), ("impasse Papeava", 2752, 1406, 8), ("servitude Temaeo", 1999, 2403, 11), ("Vaininiore", 1936, 2593, 11),
         ("Vaininiore nord", 1972, 2454, 14), ("servitude Tauraa", 4004, 493, 25), ("Tipaerui haut", 2173, 728, 12), ("Mission", 3156, 449, 12), ("Sainte-Amélie", 2427, 524, 6),
         ("Papeava, embouchure", 1789, 3160, 18), ("Fautaua haut", 4060, 378, 10), ("Papeava haut", 2842, 1037, 6), ("ruisseau ouest", 300, 241, 10)]
# La rue change de tronçon au milieu du pont : l'autre moitié du tablier, cherchée sur les seuls axes qui n'en ont pas encore
SUITES = [("Fautaua, embouchure, rive ouest", 3325, 3059, 18), ("viaduc de l'ouest, entrée", 293, 1146, 8)]
CODE_LASER, BETON, BLANC, BLEU = (CODE_RELIEF, 255, 0, 255), (66, 61, 54, 255), (176, 178, 178, 255), (9, 42, 96, 255)      # vert à 255 : la matière du sol y met la chaussée, pas la rivière du dessous
EPAIS, PENTE_BOSSE, RAMPE = .9, .12, 5.


def rasters():
    rel = np.array(S.relief(), "f4")
    return rel, rel + np.nan_to_num(np.array(S.lire("hauteur"), "f4"))


def lire(a, p):
    i, j = ((CARRE_Y0 + CARRE - p[..., 1]) * 2).astype(int), ((p[..., 0] - CARRE_X0) * 2).astype(int)
    return a[np.clip(i, 0, S.N - 1), np.clip(j, 0, S.N - 1)]


def mailles(forme):
    """Mailles de 50 cm dont le milieu est dans la forme : lignes, colonnes et milieux."""
    x0, y0, x1, y1 = forme.bounds
    j, i = np.meshgrid(np.arange(max(int((x0 - CARRE_X0) * 2), 0), min(int((x1 - CARRE_X0) * 2) + 1, S.N)), np.arange(max(int((CARRE_Y0 + CARRE - y1) * 2), 0), min(int((CARRE_Y0 + CARRE - y0) * 2) + 1, S.N)))
    c = np.stack([CARRE_X0 + (j + .5) / 2, CARRE_Y0 + CARRE - (i + .5) / 2], -1)
    w = shapely.contains_xy(forme, c[..., 0], c[..., 1])
    return i[w], j[w], c[w]


def tablier(p, n, g, d, centre, L, rel, dsm):
    """Début, fin et altitudes du tablier sur cet axe ; None si le relief n'y est pas creusé."""
    k = int(np.hypot(*(p - centre).T).argmin())
    if np.hypot(*(p[k] - centre)) > max(7, .2 * L):
        return None
    a, b = max(k - int(L + 12), 0), min(k + int(L + 12), len(p) - 1)
    o = np.linspace(-.8, .8, 9)
    q = p[a:b + 1, None] + n[a:b + 1, None] * (o * np.where(o > 0, g[a:b + 1, None], d[a:b + 1, None]))[..., None]
    sol, dessus = np.median(lire(rel, q), 1), lire(dsm, q)
    bas, milieu, haut = np.percentile(dessus, (20, 40, 60), 1)                      # sous les parapets et les voitures
    net, laser = haut - bas < .35, ndi.median_filter(milieu, 5)
    s = np.arange(b - a + 1) * R.PAS
    m = k - a
    # Rives : le plus haut du relief de part et d'autre du creux ; au bout de l'axe, un autre tronçon continue le pont
    gauche, droite = np.arange(0, max(m - int(L * .6), 1)), np.arange(min(m + int(L * .6), len(s) - 2), len(s))
    i0, i1 = (gauche[-1] - np.argmax(sol[gauche][::-1] > np.percentile(sol[gauche], 80) - .15)), (droite[0] + np.argmax(sol[droite] > np.percentile(sol[droite], 80) - .15))
    # Le creux finit rarement d'équerre : le tablier va jusqu'où toute la largeur de la rue est portée
    bord, plein = np.percentile(lire(rel, q), (10, 80), 1)
    troue = plein - bord > .3
    i0, i1 = min([i0, *(x - 1 for x in range(max(i0 - 16, 1), i0) if troue[x])]), max([i1, *(x + 1 for x in range(i1 + 1, min(i1 + 17, len(s) - 1)) if troue[x])])
    sol = np.where(troue & ((np.arange(len(s)) <= i0) | (np.arange(len(s)) >= i1)), plein, sol)
    z0, z1 = (laser if a == 0 and i0 < 6 and laser[i0] - sol[i0] > .6 else sol)[i0], (laser if b == len(p) - 1 and i1 > len(s) - 7 and laser[i1] - sol[i1] > .6 else sol)[i1]
    u = np.arange(i0, i1 + 1)
    corde = np.interp(u, [i0, i1], [z0, z1])
    vu = net[u] & (laser[u] - corde > -.8) & (laser[u] - corde < 3.) & (laser[u] - sol[u] > .25)
    part = vu.sum() / max((corde - sol[u] > .3).sum(), 1)
    if part > .4 and vu.sum() > 6:
        poids = np.r_[np.ones(vu.sum()), 30, 30]
        z = np.polyval(np.polyfit(np.r_[s[u][vu], s[i0], s[i1]], np.r_[laser[u][vu], z0, z1], 3 if L > 30 else 2, w=poids), s[u])
    else:
        if L > 20 and np.median(laser[u] - corde) > 1.5:                           # le laser voit autre chose bien au-dessus : la rue passe dessous
            return None
        z, part = corde, 0.
    # Une berge bombée perce un tablier plat : il passe juste au-dessus, tant que ce n'est que quelques centimètres
    bosse = lire(rel, q)[u].max(1) + .03 - z
    bosse = np.where((bosse > 0) & (bosse < .35), bosse, 0)
    bout = R.PAS * np.minimum(np.arange(len(u)), np.arange(len(u))[::-1])                     # monte en pente douce, et reste à la rue aux deux bouts
    monte = (bosse[None] - .015 * R.PAS * np.abs(np.arange(len(u))[:, None] - np.arange(len(u))[None])).max(1).clip(0)
    z = z + ndi.gaussian_filter1d(np.minimum(monte, .02 * bout), 4)
    if (z - lire(rel, q)[u].min(1)).max() < .7:                                    # le creux peut n'entamer que les bords de la rue
        return None
    return a + u, z, sol[u], part, float(np.abs(z[vu] - laser[u][vu]).mean()) if vu.any() else None


def bande(tas, p, n, g, d, z, sol, autres):
    """Dessus, dessous, flancs, parapets et piles d'un tablier."""
    u = R.longueurs(p)
    n3 = np.c_[n, np.zeros(len(n))]
    G, D = p + n * (g + .55)[:, None], p - n * (d + .55)[:, None]
    fort = float((z - sol).max())
    e = min(EPAIS, .35 + .1 * fort)
    R.ruban(tas, "Sol", [G, D], [z, z], R.HAUT, u, (0, 8), CODE_LASER)                  # la matière du terrain : la rue continue sans couture
    R.ruban(tas, "Monument", [G, D], [z - e, z - e], -np.array(R.HAUT, "f8"), u, (0, 8), BETON)
    for s, bord in ((1, G), (-1, D)):
        dedans = bord - s * n * .28
        libre = ~shapely.contains_xy(autres, dedans) if not autres.is_empty else np.ones(len(p), bool)
        R.ruban(tas, "Monument", [bord, bord], [z - e, z], s * n3, u, (0, e), BETON)
        lab, k = ndi.label(libre)
        for i in range(1, k + 1):
            w = lab == i
            if w.sum() < 5:
                continue
            R.ruban(tas, "Monument", [bord[w], bord[w]], [z[w], z[w] + .85], s * n3[w], u[w], (0, .85), BETON)
            R.ruban(tas, "Monument", [dedans[w], dedans[w]], [z[w], z[w] + .85], -s * n3[w], u[w], (0, .85), BETON)
            R.ruban(tas, "Monument", [bord[w], dedans[w]], [z[w] + .85] * 2, R.HAUT, u[w], (0, .28), BETON)
    M = importlib.import_module("80_monuments")
    if u[-1] > 24 and fort > 2.2:
        for x in np.linspace(0, u[-1], int(round(u[-1] / 17)) + 1)[1:-1]:
            i = int(np.searchsorted(u, x))
            if z[i] - sol[i] < 1.6:
                continue
            t = np.array([n[i][1], -n[i][0]])
            r = M.Repere(tas, *(p[i] + n[i] * (g[i] - d[i]) / 2), t)
            l = (g[i] + d[i]) * .36
            c = M.carre(0, 0, .45, l)
            r.fut(c, c, sol[i] - 1.2, z[i] - e + .02, BETON, False)


def raccord(u, faits, rel):
    """Prolonge ce tablier jusqu'au bout du plus proche : la BD carto laisse quelques mètres entre deux tronçons."""
    p, n, g, d, z, sol = u
    bouts = [(np.hypot(*(f[0][k] - p[j])), j, k, f) for f in faits for k in (0, -1) for j in (0, -1)]
    if not bouts or min(b[0] for b in bouts) > 6:
        return u
    ecart, j, k, f = min(bouts, key=lambda b: b[0])
    q, m, a, b, h = f[0][k], f[1][k], f[2][k], f[3][k], f[4][k]
    if m @ n[j] < 0:                                                               # tracé dans l'autre sens : la gauche de l'un est la droite de l'autre
        m, a, b = -m, b, a
    t = np.linspace(0, 1, max(int(np.ceil(ecart / R.PAS)), 1) + 1)[:-1]             # du voisin (0) à ce tablier (1), exclu
    lie = [np.array([v0 + (v1 - v0) * x for x in t]) for v0, v1 in ((q, p[j]), (m, n[j]), (a, g[j]), (b, d[j]), (h, z[j]))]
    lie[1] /= np.hypot(*lie[1].T)[:, None]
    lie.append(np.minimum(lire(rel, lie[0]), lie[4]))
    return tuple(np.concatenate([x, y] if j == 0 else [y, x[::-1]]) for x, y in zip(lie, u))


def recouvrir(tas, maille, z, pente):
    """Où le terrain perce un tablier, la chaussée monte en pente douce et passe par-dessus. Rend les altitudes et les pentes corrigées, et le compte des endroits."""
    sol = importlib.import_module("maillage").Sol()
    sol.ponts = None                                                               # le terrain seul
    i, j = np.divmod(maille, S.N)
    c = np.c_[CARRE_X0 + (j + .5) / 2, CARRE_Y0 + CARRE - (i + .5) / 2]
    e = np.max([np.nan_to_num(sol(c + d) - z - pente @ d, nan=-9.) for d in np.array([(0, 0), (.25, .25), (.25, -.25), (-.25, .25), (-.25, -.25)])], 0)
    perce = np.where(e > -.01, e + .03, 0)
    L = np.zeros((S.N, S.N), "f4")
    dessus = np.zeros((S.N, S.N), bool)
    L[i, j], dessus[i, j] = perce, True
    for _ in range(12):
        L = np.maximum(L, ndi.maximum_filter(L, 3) - PENTE_BOSSE / 2) * dessus
    L = np.maximum(L, ndi.gaussian_filter(L, 1.)) * dessus
    fy, fx = np.gradient(L, .5)
    h = np.zeros((S.N, S.N), "f4")
    h[i, j] = z + L[i, j]
    carreau = np.logical_and.reduce([dessus[:-1, :-1], dessus[1:, :-1], dessus[:-1, 1:], dessus[1:, 1:]]) & (ndi.maximum_filter(L, 2, origin=-1)[:-1, :-1] > .003)
    lab, n = ndi.label(carreau, np.ones((3, 3)))
    for k, w in enumerate(ndi.find_objects(lab), 1):
        a, b = np.nonzero(lab[w] == k)
        a, b = a + w[0].start, b + w[1].start
        coins = np.stack([a * S.N + b, (a + 1) * S.N + b, (a + 1) * S.N + b + 1, a * S.N + b + 1], 1)
        qui, rang = np.unique(coins, return_inverse=True)
        rang, (p, q) = rang.reshape(-1, 4), np.divmod(qui, S.N)
        xy = np.c_[CARRE_X0 + (q + .5) / 2, CARRE_Y0 + CARRE - (p + .5) / 2]
        nor = np.c_[-fx[p, q], fy[p, q], np.ones(len(qui))]
        tas.ajouter("Sol", np.c_[xy, h[p, q] + .01], np.concatenate([rang[:, [0, 1, 2]], rang[:, [0, 2, 3]]]), nor / np.linalg.norm(nor, axis=1)[:, None], xy - COIN, CODE_LASER)
    return z + L[i, j], pente + np.c_[fx[i, j], -fy[i, j]], n


def rampes(tas, faits, formes, maille, z, pente):
    """Au bout d'un tablier, le terrain est souvent plus bas sur les bords de la rue. Cinq mètres de chaussée mènent de l'un à l'autre, colonne par colonne.
    Rend les mailles, altitudes et pentes complétées, et l'écart de chaque bout, en cm, avant la rampe."""
    sol = importlib.import_module("maillage").Sol()
    sol.ponts = None
    neuves, ecarts = [], []

    def dessus(q, defaut):
        """Altitude du tablier, bosses recouvertes ; l'altitude calculée du tablier hors de ses mailles."""
        i, j = np.floor((CARRE_Y0 + CARRE - q[..., 1]) * 2).astype("i8"), np.floor((q[..., 0] - CARRE_X0) * 2).astype("i8")
        w = np.minimum(np.searchsorted(maille, i * S.N + j), len(maille) - 1)
        c = np.stack([CARRE_X0 + (j + .5) / 2, CARRE_Y0 + CARRE - (i + .5) / 2], -1)
        return np.where(maille[w] == i * S.N + j, np.maximum(z[w] + (pente[w] * (q - c)).sum(-1), defaut), defaut)
    for k, (p, n, g, d, h, _) in enumerate(faits):
        autres = shapely.union_all([x for j, x in enumerate(formes) if j != k])
        for b, sens in ((0, -1), (-1, 1)):
            t = (p[b] - p[b - 4 * sens]) if sens > 0 else (p[0] - p[4])
            t = t / np.hypot(*t)
            if shapely.contains_xy(autres, *(p[b] + t)):                           # un autre tablier continue
                continue
            o = np.linspace(g[b] + .55, -d[b] - .55, int(np.ceil(g[b] + d[b] + 1.1)) + 1)
            s = np.arange(-1, RAMPE + .01, .5)                                     # un mètre sur le tablier : la chaussée de recouvrir() s'y arrête en dents de scie
            sur, nu = s < 0, 2
            xy = p[b] + t * s[:, None, None] + n[b] * np.where(sur[:, None], np.clip(o, -d[b], g[b]), o)[..., None]
            bas = sol(xy.reshape(-1, 2)).reshape(xy.shape[:2])
            if np.isnan(bas).any():
                continue
            # Altitude du tablier au bout, colonne par colonne, une fois les bosses du terrain recouvertes
            raide = np.clip((h[b] - h[b - 4 * sens] if sens > 0 else h[0] - h[4]) / (4 * R.PAS), -.1, .1)
            z0 = dessus(p[b] - t * .4 + n[b] * np.clip(o, -d[b], g[b])[:, None], h[b] - .4 * raide) + .4 * raide
            ecart = z0 - bas[nu:nu + 3]
            ecarts.append({"est": round(float(p[b][0] - COIN[0])), "nord": round(float(p[b][1] - COIN[1])), "marche_cm": round(100 * float(np.median(ecart[0]))), "marche_max_cm": round(100 * float(ecart.max()))})
            if ecart.max() < .03 or np.median(ecart[0]) > 1:                       # déjà au ras, ou bout en l'air : un tablier voisin le longe
                continue
            a = np.clip(s / RAMPE, 0, 1)[:, None]
            a = a * a * (3 - 2 * a)
            r = np.maximum((1 - a) * (z0 + .02 + raide * s[:, None]) + a * bas, bas + .012)
            r[:nu] = dessus(xy[:nu], h[b] + raide * s[:nu, None]) + np.array([[-.03], [.02]])        # glissée sous le tablier, puis juste dessus
            r[-1] = bas[-1] - .03                                                  # la dernière rangée rentre sous le sol
            l, c = r.shape
            dl, dc = np.gradient(r, .5, axis=0), np.gradient(r, o, axis=1)
            nor = np.concatenate([-(dl[..., None] * t + dc[..., None] * n[b]), np.ones((l, c, 1))], 2).reshape(-1, 3)
            i, j = np.meshgrid(np.arange(l - 1) * c, np.arange(c - 1), indexing="ij")
            e = (i + j).ravel()
            tri = np.concatenate([np.c_[e, e + 1, e + c], np.c_[e + 1, e + c + 1, e + c]])
            v = xy.reshape(-1, 2)
            if np.linalg.det([v[tri[0, 1]] - v[tri[0, 0]], v[tri[0, 2]] - v[tri[0, 0]]]) < 0:
                tri = tri[:, ::-1]
            tas.ajouter("Sol", np.c_[v, r.ravel()], tri, nor / np.linalg.norm(nor, axis=1)[:, None], v - COIN, CODE_LASER)
            for x, cote in ((0, 1), (-1, -1)):
                R.ruban(tas, "Monument", [xy[nu:, x], xy[nu:, x]], [np.minimum(bas[nu:, x], r[nu:, x]) - .3, r[nu:, x]], np.r_[n[b] * cote, 0], s[nu:], (0, 1), BETON)
            i, j, c = mailles(shapely.Polygon([xy[nu, 0], xy[nu, -1], xy[-1, -1], xy[-1, 0]]).buffer(.3))
            u, y = (c - p[b]) @ t, (c - p[b]) @ n[b]
            lit = lambda f: ndi.map_coordinates(f, [np.clip(u / .5 + nu, nu, len(s) - 1), np.interp(-y, -o, np.arange(len(o)))], order=1)
            neuves.append(np.c_[i * S.N + j, lit(r), lit(dl)[:, None] * t + lit(dc)[:, None] * n[b]])
    x = np.concatenate(neuves)
    x = x[~np.isin(x[:, 0].astype("i8"), maille)]
    x = x[np.unique(x[:, 0], return_index=True)[1]]
    maille = np.r_[maille, x[:, 0].astype("i8")]
    ordre = np.argsort(maille)
    return maille[ordre], np.r_[z, x[:, 1]][ordre], np.concatenate([pente, x[:, 2:]])[ordre], ecarts


def peinture(rel, faits, formes):
    """Lignes blanches des tabliers : le laser y a touché le pont, pas le sol, et 70_sol_textures.py ne les a pas lues."""
    p, dessus, h = (np.array(S.lire(x), "f4") for x in ("peinture", "brillance_dessus", "hauteur"))
    f = np.load(PRODUITS / "unreal" / "ponts.npz")
    z = np.full(S.N * S.N, np.nan, "f4")
    z[f["maille"]] = f["z"]
    z, n = z.reshape(S.N, S.N), 0
    for forme, (_, _, g, d, *_) in zip(formes, faits):
        m = S.dessiner([forme.buffer(-1.1)]) > 0
        m &= np.isfinite(dessus) & (np.abs(rel + np.nan_to_num(h) - z) < .3)
        if m.sum() > 200:
            v = np.clip((dessus[m] / max(np.median(dessus[m]), 200) - 1.12) / .45, 0, 1)
            p[m], n = v, n + int((v > .5).sum())
    S.garder("peinture", p)
    return n


def goudron(formes):
    """Le tablier prend la matière du terrain, donc la couleur vue du dessus : celle de l'eau à ses bords. Il reçoit la teinte de la rue qui y mène."""
    f = PRODUITS / "unreal" / "sol" / "T_Sol_Couleur.png"
    c, rue = np.array(Image.open(f)), S.dessiner([R.chaussee()[0].buffer(-1)]) > 0
    ponts = shapely.union_all(formes).buffer(4)
    for forme in formes:
        abord = S.dessiner([forme.buffer(25).difference(ponts)]) > 0
        c[S.dessiner([forme.buffer(.8)]) > 0] = np.median(c[abord & rue], 0).round()
    Image.fromarray(c).save(f, compress_level=1)


def passerelle(tas):
    """Passerelle piétonne près de To'ata : tablier, clôtures, escalier et rampe à leur place et à leur hauteur, sur le laser. Treillis et peinture : vues de rue."""
    M = importlib.import_module("80_monuments")
    A, B = COIN + (623.2, 1342.9), COIN + (625.9, 1304.9)
    r = M.Repere(tas, *A, B - A)
    sol = importlib.import_module("maillage").Sol()

    def poutre(p, q, e, h=None, c=BLANC):
        """Barre à section carrée entre deux points du repère (s, t, z)."""
        p, q, h = np.array(p, "f8"), np.array(q, "f8"), h or e
        v = (q - p) / np.linalg.norm(q - p)
        a = np.cross(v, (0, 0, 1)) if abs(v[2]) < .95 else np.array([1., 0, 0])
        a = a / np.linalg.norm(a) * e / 2
        b = np.cross(a, v)
        b = b / np.linalg.norm(b) * h / 2
        k = [(-a - b), (a - b), (a + b), (-a + b)]
        for i in range(4):
            j = (i + 1) % 4
            f = [p + k[i], q + k[i], q + k[j], p + k[j]]
            dehors = (k[i] + k[j]) @ np.cross(f[1] - f[0], f[2] - f[0]) > 0
            r.face(f if dehors else f[::-1], c)

    s0, s1, z = 4.5, 38.6, 8.8
    c = M.carre((s0 + s1) / 2, 0, (s1 - s0) / 2, 1.55)
    r.fut(c, c, z - .34, z, BETON)
    r.face([(s0, 1.55, z - .34), (s1, 1.55, z - .34), (s1, -1.55, z - .34), (s0, -1.55, z - .34)][::-1], BETON)
    pas = (s1 - s0) / 22
    for t in (-1.6, 1.6):
        for h, e in ((z - .75, .26), (z + .10, .20), (z + .95, .14), (z + 2.2, .08)):
            poutre((s0, t, h), (s1, t, h), e)
        for h in np.arange(z + .3, z + 2.1, .16):                               # grillage soudé
            poutre((s0, t * .98, h), (s1, t * .98, h), .022)
        for k in range(23):
            x = s0 + k * pas
            poutre((x, t, z - .75), (x, t, z + 2.2), .11)
            if k < 22:
                poutre((x, t, z - .7 if k % 2 else z + .9), (x + pas, t, z + .9 if k % 2 else z - .7), .07)
    for x in (s0 + .3, 20.5, s1 - .3):
        for t in (-1.9, 1.9):
            pied = sol(r.monde([(x, t, 0)])[:, :2])[0]
            q = M.carre(x, t, .28, .24)
            r.fut(q, q, pied - .3, z + 1.1, BLANC)
        poutre((x, -2.1, z - 1.05), (x, 2.1, z - 1.05), .35)

    def escalier(points):
        """Volée le long d'une ligne (est, nord, altitude) : marches en pente douce, murs peints dessous, garde-corps."""
        q = np.array(points, "f8")
        q[:, :2] += COIN
        l = np.r_[0, np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))]
        x = np.unique(np.r_[np.linspace(0, l[-1], max(int(l[-1] / .4), 8)), l])
        p = np.c_[np.interp(x, l, q[:, 0]), np.interp(x, l, q[:, 1])]
        p = np.c_[ndi.gaussian_filter1d(p[:, 0], 1.5, mode="nearest"), ndi.gaussian_filter1d(p[:, 1], 1.5, mode="nearest")]
        h, n = np.interp(x, l, q[:, 2]), R.normales(p)[1]
        n3 = np.c_[n, np.zeros(len(n))]
        bas = np.minimum(sol(p) - .3, h - .3)
        R.ruban(tas, "Monument", [p + n * .75, p - n * .75], [h, h], R.HAUT, x, (0, 1.5), BETON)
        for s in (1, -1):
            b, d = p + s * n * .75, p + s * n * .63
            R.ruban(tas, "Monument", [b, b], [bas, h], s * n3, x, (0, 4), BLEU)
            R.ruban(tas, "Monument", [b, b], [h, h + 1.], s * n3, x, (0, 1), BLANC)
            R.ruban(tas, "Monument", [d, d], [h, h + 1.], -s * n3, x, (0, 1), BLANC)
            R.ruban(tas, "Monument", [b, d], [h + 1.] * 2, R.HAUT, x, (0, .12), BLANC)

    escalier([(623.5, 1338.4, 8.8), (623.0, 1340.4, 7.6), (623.1, 1342.0, 6.9), (624.4, 1343.2, 6.6), (625.7, 1342.6, 6.3), (626.3, 1341.0, 5.9), (626.7, 1338.6, 5.4),
              (627.6, 1337.9, 5.2), (628.6, 1338.6, 4.9), (628.4, 1342.4, 3.1)])
    escalier([(626.2, 1304.8, 8.8), (624.2, 1304.6, 8.4), (622.0, 1304.0, 7.1), (620.6, 1303.7, 6.6), (619.4, 1303.5, 6.4), (616.6, 1302.9, 4.8), (612.6, 1301.9, 3.0)])


def main():
    rel, dsm = rasters()
    liste = [(p, n, g, d) for _, p, n, g, d, *_ in R.troncons()]
    tas, faits, bilan, pris = R.Tas("ponts"), [], [], set()
    for nom, e, no, L in PONTS + SUITES:
        suite = (nom, e, no, L) in SUITES
        for rang, (p, n, g, d) in enumerate(liste):
            if suite and rang in pris:
                continue
            t = tablier(p, n, g, d, COIN + (e, no), L, rel, dsm)
            if t is None or len(t[0]) < 6:
                continue
            u, z, sol, part, ecart = t
            pris.add(rang)
            morceau = (p[u], n[u], g[u], d[u], z, sol)
            faits.append(raccord(morceau, faits, rel) if suite else morceau)
            bilan.append({"pont": nom, "est": e, "nord": no, "longueur_m": round(len(u) * R.PAS, 1), "largeur_m": round(float(np.median(g[u] + d[u])), 1),
                          "au_dessus_du_relief_m": round(float((z - sol).max()), 1), "part_vue_au_laser": round(min(part, 1.), 2), "ecart_au_laser_m": ecart and round(ecart, 2)})
    formes = [shapely.make_valid(shapely.Polygon(np.r_[p + n * (g + .6)[:, None], (p - n * (d + .6)[:, None])[::-1]])) for p, n, g, d, *_ in faits]
    ou, haut, pente = [], [], []
    for k, (f, forme) in enumerate(zip(faits, formes)):
        bande(tas, *f, shapely.union_all([x.buffer(-.7) for j, x in enumerate(formes) if j != k]))
        i, j, c = mailles(forme)
        p, z = f[0], f[4]
        m = np.concatenate([((c[a:a + 4096, None] - p) ** 2).sum(-1).argmin(1) for a in range(0, len(c), 4096)])
        t = np.gradient(p, axis=0)
        t /= np.hypot(*t.T)[:, None]
        q = (np.gradient(z) / R.PAS)[m]
        ou.append(i * S.N + j), haut.append(z[m] + ((c - p[m]) * t[m]).sum(1) * q), pente.append(t[m] * q[:, None])
    ou, haut, pente = np.concatenate(ou), np.concatenate(haut), np.concatenate(pente)
    ordre = np.lexsort((-haut, ou))                          # deux tabliers au même endroit : le plus haut l'emporte
    garde = ordre[np.r_[True, np.diff(ou[ordre]) > 0]]
    ou, (haut, pente, perces) = ou[garde], recouvrir(tas, ou[garde], haut[garde], pente[garde])
    ou, haut, pente, bouts = rampes(tas, faits, formes, ou, haut, pente)
    np.savez_compressed(PRODUITS / "unreal" / "ponts.npz", maille=ou, z=haut.astype("f4"), pente=pente.astype("f4"))
    blanc = peinture(rel, faits, formes)
    goudron(formes)
    passerelle(tas)
    n = tas.ecrire()
    (RAPPORTS / "ponts.json").write_text(json.dumps({"tabliers": bilan, "endroits_recouverts": perces, "bouts": bouts, "mailles_de_peinture": blanc, "triangles": n}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for b in bilan:
        print(*b.values())
    print("marche au bout des tabliers, avant les rampes (cm) :", *(f"{b['marche_cm']}/{b['marche_max_cm']}" for b in bouts))
    print("triangles", n, ", mailles de peinture", blanc)


if __name__ == "__main__":
    main()
