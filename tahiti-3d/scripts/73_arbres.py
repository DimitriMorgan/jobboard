"""Chaque arbre du carré pilote, d'après le LiDAR 2015 ; là où il ne couvre pas la terre, une estimation marquée.

1. Maxima de la canopée et partage des couronnes en une seule passe, du plus haut au plus bas (numba).
2. Rejet de ce qui n'est pas un arbre : dessus lisse ou plan (toit, véhicule, conteneur), surface trop claire, mât, lame mince, bateau.
3. Hors couverture laser : points « arbres » de la BD carto, puis semis tiré des arbres mesurés sur les pentes voisines.
4. Forme par une règle (aucune espèce n'est relevée).
Sorties : data/produits/unreal/arbres.bin, docs/rapports/arbres.json, G:/Tahiti3D/tmp/sol/arbres.png (contrôle, hors dépôt).
"""
import importlib
import json

import geopandas as gpd
import numba
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import CARRE_X0, CARRE_Y0, CARRE, DONNEES, ORIGINE, PRODUITS, RAPPORTS

S = importlib.import_module("36_sol")
N, PAS = S.N, S.PAS
GRAINE = 2015
EAU, RUE, DESSERTE = 1, 2, 3                    # codes de classes.npy
H_MIN, H_MAX = 2.0, 35.0                        # m : en dessous, voiture ou muret ; au-dessus, grue, pylône ou paroi
# Mesuré sur la zone de contrôle : toits et conteneurs s'écartent de leurs voisins de 0,02 m au plus, les feuillages de 0,05 m au moins
LISSE = .03
CLAIR = 1900                                    # brillance laser : un feuillage reste vers 400 à 1500, la tôle et le blanc dépassent 2000
PORTEE_BD = 4.0                                 # m
MARGE_BATI = 3                                  # mailles : 1,5 m
TUILE_TRI = 256
FORMES = ("palmier", "grand_parasol", "rond_moyen", "dense_sombre", "petit", "arbuste")
COULEURS = ((255, 230, 0), (255, 40, 40), (60, 220, 60), (0, 140, 255), (255, 140, 0), (255, 0, 255))
ARBRE_T = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("h", "<f4"), ("r", "<f4"), ("lacet", "<f4"), ("teinte", "<f4"),
                    ("forme", "u1"), ("source", "u1"), ("zero", "<u2")])


@numba.njit(cache=False)
def racine(parent, k):
    while parent[k] != k:
        parent[k] = parent[parent[k]]
        k = parent[k]
    return k


@numba.njit(cache=False)
def partager(h, ordre, n):
    """Ligne de partage des eaux, mailles prises de la plus haute à la plus basse : chaque maille rejoint sa voisine la plus haute.

    Deux couronnes qui se touchent n'en font qu'une si les sommets sont plus proches que la fenêtre (qui grandit avec la
    hauteur), ou si le creux entre elles est faible : les grands parasols ont plusieurs bosses, pas plusieurs troncs.
    """
    lab = np.full(h.size, -1, np.int32)
    parent = np.empty(ordre.size, np.int32)
    sommet = np.empty(ordre.size, np.int64)
    nb = 0
    voisins = np.array([-n - 1, -n, -n + 1, -1, 1, n - 1, n, n + 1])
    autour = np.empty(8, np.int32)
    for p in ordre:
        m, mieux, haut = 0, -1, -1.0
        for d in voisins:
            q = p + d
            if q < 0 or q >= h.size or lab[q] < 0:
                continue
            autour[m] = lab[q]
            m += 1
            if h[q] > haut:
                haut, mieux = h[q], lab[q]
        if m == 0:
            parent[nb], sommet[nb], lab[p] = nb, p, nb
            nb += 1
            continue
        lab[p] = mieux
        for k in range(m):
            a, b = racine(parent, mieux), racine(parent, autour[k])
            if a == b:
                continue
            if h[sommet[a]] < h[sommet[b]]:
                a, b = b, a
            ha, hb = h[sommet[a]], h[sommet[b]]
            di = sommet[a] // n - sommet[b] // n
            dj = sommet[a] % n - sommet[b] % n
            dist = 0.5 * np.sqrt(di * di + dj * dj)
            fenetre = min(max(0.8 + 0.1 * hb, 1.2), 3.0)
            creux_faible = hb - h[p] < 0.5 + 0.1 * hb and dist < min(max(1.5 + 0.4 * ha, 2.5), 9.0)
            if dist <= fenetre or creux_faible:
                parent[b] = a
    for p in ordre:
        lab[p] = racine(parent, lab[p])
    return lab, sommet[:nb]


@numba.njit(cache=False)
def contacts(lab, n, nb):
    """Part du pourtour de chaque couronne (à 1,5 m) occupée par une autre couronne : 0 pour un arbre isolé."""
    dehors = np.zeros(nb)
    pris = np.zeros(nb)
    voisins = np.array([-3 * n, 3 * n, -3, 3, -2 * n - 2, -2 * n + 2, 2 * n - 2, 2 * n + 2])
    for p in range(lab.size):
        a = lab[p]
        if a < 0:
            continue
        for d in voisins:
            q = p + d
            if 0 <= q < lab.size and lab[q] != a:
                dehors[a] += 1
                pris[a] += lab[q] >= 0
    return pris / np.maximum(dehors, 1)


def canopee(h, masque):
    """Hauteur de canopée : trous bouchés et léger lissage, sans abaisser les bords."""
    c = np.where(masque, np.nan_to_num(h, nan=0), 0).astype("f4")
    bouche = ndi.grey_closing(c, 3)
    c = np.where(masque, bouche, 0).astype("f4")
    del bouche
    poids = ndi.gaussian_filter(masque.astype("f4"), .8)
    c = ndi.gaussian_filter(c, .8) / np.maximum(poids, 1e-3)
    return np.where(masque, c, 0).astype("f4")


def mesurer(h, classes, bati, masque, z_sol):
    """Les arbres que le laser voit : position, hauteur, rayon, et de quoi juger s'il s'agit bien d'arbres."""
    c = canopee(h, masque).ravel()
    pix = np.flatnonzero(c >= 1.5)
    ordre = pix[np.argsort(-c[pix], kind="stable")]
    lab, sommets = partager(c, ordre, N)
    ids = np.unique(lab[pix])
    nb = len(ids)
    num = np.full(len(sommets), -1, "i4")
    num[ids] = np.arange(nb)
    k = num[lab[pix]]
    s = sommets[ids]
    hraw = h.ravel()[pix]
    z = np.where(np.isfinite(hraw), hraw, c[pix])
    hmax = np.zeros(nb, "f4")
    np.maximum.at(hmax, k, z)
    # Les franges basses d'une grande couronne (herbe, voiture garée dessous) ne comptent pas dans son aire
    garde = c[pix] > .3 * c[s][k]
    pix, k, z = pix[garde], k[garde], z[garde]
    lab[:] = -1
    lab[pix] = k
    i, j = pix // N, pix % N
    aire = np.bincount(k, minlength=nb)
    somme = lambda v: np.bincount(k, v, minlength=nb)
    w = c[pix].astype("f8")
    ci, cj = somme(i * w) / np.maximum(somme(w), 1e-6), somme(j * w) / np.maximum(somme(w), 1e-6)

    # Allongement : valeurs propres de la forme en plan
    mi, mj = somme(i) / np.maximum(aire, 1), somme(j) / np.maximum(aire, 1)
    vi, vj = somme((i - mi[k]) ** 2) / np.maximum(aire, 1), somme((j - mj[k]) ** 2) / np.maximum(aire, 1)
    vij = somme((i - mi[k]) * (j - mj[k])) / np.maximum(aire, 1)
    d = np.sqrt((vi - vj) ** 2 / 4 + vij ** 2)
    grand, petit = (vi + vj) / 2 + d, np.maximum((vi + vj) / 2 - d, 0)

    # Planéité : écart quadratique au plan moyen, sur les mailles intérieures (le bord retombe toujours)
    dedans = (lab[pix - 1] == k) & (lab[pix + 1] == k) & (lab[pix - N] == k) & (lab[pix + N] == k)
    ki, x, y, v = k[dedans], (i - mi[k])[dedans], (j - mj[k])[dedans], z[dedans].astype("f8")
    n_int = np.bincount(ki, minlength=nb)
    t = lambda a: np.bincount(ki, a, minlength=nb)
    M = np.array([[t(x * x), t(x * y), t(x)], [t(x * y), t(y * y), t(y)], [t(x), t(y), n_int.astype("f8")]]).transpose(2, 0, 1)
    B = np.stack([t(x * v), t(y * v), t(v)], 1)
    coef = np.linalg.solve(M + 1e-6 * np.eye(3), B[..., None])[..., 0]
    rugosite = np.sqrt(t((v - coef[ki, 0] * x - coef[ki, 1] * y - coef[ki, 2]) ** 2) / np.maximum(n_int, 1))

    # Rugosité locale : un toit à quatre pentes n'est pas un plan, mais chaque maille y ressemble à ses voisines
    brut = np.nan_to_num(h, nan=0).astype("f4")                 # sans bouchage : la fermeture aplatirait les feuillages
    ecart = np.abs(brut - ndi.median_filter(brut, 3)).ravel()[pix]
    del brut
    lisse = somme(ecart < LISSE) / np.maximum(aire, 1)
    brillance = S.lire("brillance_dessus").ravel()[pix]
    eclat = somme(brillance > CLAIR) / np.maximum(aire, 1)

    pres = ndi.binary_dilation(bati, ndi.generate_binary_structure(2, 2), iterations=MARGE_BATI).ravel()
    bord = somme(pres[pix]) / np.maximum(aire, 1)

    # Tronc : barycentre de la couronne, ou le sommet quand le barycentre tombe hors d'elle
    bi, bj = np.round(ci).astype("i8"), np.round(cj).astype("i8")
    hors = (lab[bi * N + bj] != np.arange(nb)) | (classes.ravel()[bi * N + bj] == EAU)
    bi[hors], bj[hors] = s[hors] // N, s[hors] % N

    r = np.sqrt(aire * PAS ** 2 / np.pi)
    motifs = {
        "trop_bas": hmax < H_MIN,
        "hors_gabarit": hmax > H_MAX,
        "trop_petit": aire < 8,
        "dans_l_eau": (classes.ravel()[bi * N + bj] == EAU) | (z_sol[bi, bj] < -.5),     # bateau, ponton
        "dessus_plat": (n_int >= 6) & (rugosite < .25),
        "dessus_lisse": lisse > .5,
        "trop_clair": eclat > .5,
        "bord_de_toit": (bord > .5) & (rugosite < .6),
        "mat_ou_grue": (hmax > 9) & (r < 1.2),
        "lame_mince": (grand > 9 * petit) & (np.sqrt(petit) * PAS * 3.5 < 1.5),
    }
    bon = np.ones(nb, bool)
    rejets = {}
    for nom, m in motifs.items():
        rejets[nom] = int((bon & m).sum())
        bon &= ~m

    iso = contacts(lab, N, nb)
    clair = np.nan_to_num(brillance, nan=0)
    clair = somme(clair) / np.maximum(aire, 1)
    rang = np.zeros(nb)
    rang[np.flatnonzero(bon)[np.argsort(clair[bon], kind="stable")]] = np.linspace(0, 1, int(bon.sum()))
    part = float(bon[k][masque.ravel()[pix] & (classes.ravel()[pix] != EAU)].sum() / (masque & (classes != EAU)).sum())
    a = dict(i=bi[bon], j=bj[bon], h=hmax[bon], r=r[bon], rang=rang[bon], contact=iso[bon])
    return a, rejets, part


def formes(a):
    """Règle de forme, faute d'espèce relevée. La dernière condition vraie l'emporte."""
    f = np.where(a["rang"] < .45, 3, 2).astype("u1")            # sombre : manguier, uru ; sinon couronne claire ou ordinaire
    f[a["h"] < 6] = 4
    f[a["h"] < 3] = 5
    f[a["r"] > 6.5] = 1                                          # marumaru et autres grands parasols
    f[(a["h"] > 7) & (a["r"] < 3.2) & (a["h"] > 3 * a["r"]) & (a["contact"] < .25)] = 0     # haut, étroit, seul : palmier
    return f


def inconnu(classes):
    """Terre sans aucun point laser, au sol ou au-dessus, à moins de 5 m."""
    pt = np.isfinite(S.lire("brillance_sol")) | np.isfinite(S.lire("hauteur"))
    pt = pt.reshape(N // 2, 2, N // 2, 2).any((1, 3))            # à 1 m : assez fin pour un rayon de 5 m, et bien plus vite
    y, x = np.mgrid[-5:6, -5:6]
    pt = ndi.binary_dilation(pt, x * x + y * y <= 25)
    return ~np.repeat(np.repeat(pt, 2, 0), 2, 1) & (classes != EAU)


def strates():
    """1 végétation haute ; 2 espace naturel végétalisé ; 3 le même, cartographié en végétation basse."""
    occ = S.couche("occupation_sol", ["sous_categorie"])
    mos = S.couche("mode_occupation_sol", ["niveau_1", "niveau_3"])
    nat = mos[(mos.niveau_1 == "Espace naturel") & (mos.niveau_3 == "Végétalisé")]
    r = S.dessiner(list(nat.geometry), 2)
    basse = S.dessiner(list(occ[occ.sous_categorie == "VEGETATION_BASSE"].geometry)) > 0
    r[basse & (r == 2)] = 3
    r[S.dessiner(list(occ[occ.sous_categorie == "VEGETATION_HAUTE"].geometry)) > 0] = 1
    return r


def estimer(a, vide, classes, bati, z, rng):
    """Là où le laser ne dit rien : positions de la BD carto, puis semis réglé sur les pentes mesurées."""
    interdit = np.isin(classes, (EAU, RUE, DESSERTE)) | ndi.binary_dilation(bati, iterations=2) | (z < .1)     # quais et port
    pts = S.couche("arbres", [])
    p = np.array([(g.y, g.x) for g in pts.geometry])
    pi = np.floor((CARRE_Y0 + CARRE - p[:, 0]) / PAS).astype("i8")
    pj = np.floor((p[:, 1] - CARRE_X0) / PAS).astype("i8")
    dans = (pi >= 0) & (pi < N) & (pj >= 0) & (pj < N)
    pi, pj = pi[dans], pj[dans]

    laser = cKDTree(np.c_[a["i"], a["j"]] * PAS)
    dist, vois = laser.query(np.c_[pi, pj] * PAS, distance_upper_bound=PORTEE_BD)
    couvert = ~vide[pi, pj]
    trouve = couvert & np.isfinite(dist)
    bd = {"points_dans_le_carre": int(len(pi)), "points_la_ou_le_laser_couvre": int(couvert.sum()),
          "part_retrouvee_a_moins_de_4_m": round(float(trouve.sum() / couvert.sum()), 3),
          "arbres_laser_rattaches": int(len(np.unique(vois[trouve])))}

    ajout = []

    def tirer(i, j, pool, source):
        k = rng.choice(pool, len(i))
        ajout.append(dict(i=i, j=j, h=a["h"][k], r=a["r"][k], forme=a["forme"][k], source=np.full(len(i), source, "u1"),
                          teinte=np.clip(a["rang"][k] + rng.normal(0, .1, len(i)), 0, 1)))

    libre = vide[pi, pj] & ~interdit[pi, pj]
    bi, bj = pi[libre], pj[libre]
    tirer(bi, bj, np.unique(vois[trouve]), 2)                    # les arbres que la BD carto relève, vus par le laser

    st = strates()
    gy, gx = np.gradient(z[::4, ::4], 2.0)
    pente = np.hypot(gx, gy) >= .25
    del gx, gy
    loin = ndi.distance_transform_edt(~vide[::4, ::4]) * 2
    voisin = np.repeat(np.repeat(pente & (loin < 800), 4, 0), 4, 1) & ~vide & ~interdit
    pris = np.zeros((N // 4, N // 4), bool)                      # pas de semis à moins de 2 à 4 m d'un point BD carto
    pris[bi // 4, bj // 4] = True
    pris = ndi.binary_dilation(pris)
    bilan = {}
    for s, nom in ((1, "vegetation_haute"), (2, "naturel_vegetalise"), (3, "naturel_en_vegetation_basse")):
        ref = voisin & (st == s)
        pool = np.flatnonzero(ref[a["i"], a["j"]])
        ha = ref.sum() * PAS ** 2 / 1e4
        if len(pool) < 100:
            bilan[nom] = {"arbres_de_reference": int(len(pool)), "seme": 0, "raison": "trop peu d'arbres de référence"}
            continue
        dens = len(pool) / ha
        cote = 100 / np.sqrt(dens)                               # m : une maille de la grille par arbre
        g = np.arange(cote / 2, CARRE, cote)
        y, x = np.meshgrid(g, g, indexing="ij")
        y = y + rng.uniform(-.45, .45, y.shape) * cote
        x = x + rng.uniform(-.45, .45, x.shape) * cote
        i = np.clip((y / PAS).astype("i8"), 0, N - 1).ravel()
        j = np.clip((x / PAS).astype("i8"), 0, N - 1).ravel()
        k = (st[i, j] == s) & vide[i, j] & ~interdit[i, j] & ~pris[i // 4, j // 4]
        tirer(i[k], j[k], pool, 3)
        bilan[nom] = {"arbres_de_reference": int(len(pool)), "hectares_de_reference": round(float(ha), 1),
                      "arbres_par_ha": round(float(dens), 1), "seme": int(k.sum())}
    tout = {c: np.concatenate([a[c]] + [b[c] for b in ajout]) for c in ("i", "j", "h", "r", "forme", "source", "teinte")}
    return tout, bd, bilan


def ecrire(a, z, rng):
    est = CARRE_X0 + (a["j"] + .5) * PAS
    nord = CARRE_Y0 + CARRE - (a["i"] + .5) * PAS
    t = np.zeros(len(est), ARBRE_T)
    t["x"], t["y"] = 100 * (est - ORIGINE[0]), 100 * (ORIGINE[1] - nord)
    t["z"] = z[a["i"], a["j"]] * 100
    t["h"], t["r"], t["forme"], t["source"], t["teinte"] = a["h"], a["r"], a["forme"], a["source"], a["teinte"]
    t["lacet"] = rng.uniform(0, 360, len(t))
    tx, ty = a["j"] // int(TUILE_TRI / PAS), a["i"] // int(TUILE_TRI / PAS)
    t = t[np.lexsort((a["j"], a["i"], a["forme"], tx, ty))]
    sortie = PRODUITS / "unreal" / "arbres.bin"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with open(sortie, "wb") as f:
        np.array([0x52425241, len(t)], "<u4").tofile(f)
        t.tofile(f)


def image(a, est=227450, nord=8059450, cote=400):
    i0, j0 = int((CARRE_Y0 + CARRE - nord - cote / 2) / PAS), int((est - cote / 2 - CARRE_X0) / PAS)
    n = int(cote / PAS)
    f = lambda nom: S.lire(nom)[i0:i0 + n, j0:j0 + n]
    b = np.where(np.isfinite(f("brillance_dessus")), f("brillance_dessus"), f("brillance_sol"))
    b = np.clip(np.nan_to_num(b) / np.nanpercentile(b, 98) * 230, 0, 255).astype("u1")
    img = Image.fromarray(b).convert("RGB").resize((2 * n, 2 * n), Image.NEAREST)
    d = ImageDraw.Draw(img)
    k = (a["i"] >= i0) & (a["i"] < i0 + n) & (a["j"] >= j0) & (a["j"] < j0 + n)
    for i, j, r, fo in zip(a["i"][k], a["j"][k], a["r"][k], a["forme"][k]):
        x, y, p = 2 * (j - j0) + 1, 2 * (i - i0) + 1, 2 * r / PAS
        d.ellipse([x - p, y - p, x + p, y + p], outline=COULEURS[fo], width=2)
        d.rectangle([x - 1, y - 1, x + 1, y + 1], fill=COULEURS[fo])
    dest = DONNEES.parent / "tmp" / "sol" / "arbres.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest)


def centiles(v):
    return {f"p{p}": round(float(x), 2) for p, x in zip((5, 25, 50, 75, 95, 99), np.percentile(v, (5, 25, 50, 75, 95, 99)))} | {
        "max": round(float(v.max()), 2)}


def main():
    numba.set_num_threads(min(4, numba.config.NUMBA_NUM_THREADS))
    rng = np.random.default_rng(GRAINE)
    h = np.array(S.lire("hauteur"))
    classes = np.array(S.lire("classes"))
    bati = np.array(S.lire("bati")) > 0
    masque = np.array(S.lire("arbres"))
    z = S.relief()
    a, rejets, part = mesurer(h, classes, bati, masque, z)
    del h
    a["forme"] = formes(a)
    a["source"] = np.ones(len(a["i"]), "u1")
    a["teinte"] = a["rang"]                                      # clarté laser mesurée : 0 la plus sombre, 1 la plus claire
    vide = inconnu(classes)
    tout, bd, semis = estimer(a, vide, classes, bati, z, rng)
    ecrire(tout, z, rng)
    image(tout)

    src = {1: "lidar", 2: "bd_carto_hauteur_estimee", 3: "semis_generique"}
    bilan = {
        "arbres": int(len(tout["i"])),
        "par_source": {n: int((tout["source"] == s).sum()) for s, n in src.items()},
        "par_forme": {n: {m: int(((tout["forme"] == f) & (tout["source"] == s)).sum()) for s, m in src.items()}
                      for f, n in enumerate(FORMES)},
        "hauteur_m_lidar": centiles(a["h"]),
        "rayon_m_lidar": centiles(a["r"]),
        "hauteur_m_estimes": centiles(tout["h"][tout["source"] > 1]),
        "rayon_m_estimes": centiles(tout["r"][tout["source"] > 1]),
        "bd_carto": bd,
        "part_du_couvert_expliquee_par_les_couronnes": round(part, 3),
        "rejets_lidar": rejets,
        "part_de_la_terre_sans_laser": round(float(vide.sum() / (classes != EAU).sum()), 3),
        "troncs_lidar_sur_une_rue": int((classes[a["i"], a["j"]] == RUE).sum()),
        "semis": semis,
    }
    (RAPPORTS / "arbres.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
