"""Habillage des talus : plantes qui les couvrent, racines et cailloux, bord des routes au-dessus du vide, rigole au pied, garde-corps.

Le relief ne bouge pas, tout est posé dessus. Une maille de 1 m entamait le bord des routes en créneaux : un accotement continu suit le contour exact de la chaussée
(chaussee.wkb, 78_rues.py) et les cache, avec sa tranche. Tout est déduit : aucune photo libre ne montre une route de colline à Papeete (docs/sources.md).
Les plantes suivent la couleur vue par le satellite : un talus de terre nue y reste en terre.
Sorties : produits/modeles/talus/*.glb et talus.json, gltf/habillage/SM_talus_*.glb et habillage_talus.json, Donnees/instances_talus.bin, docs/rapports/talus.json.
Import : étape « talus » (ue/talus.py)
Usage : python scripts/98_talus.py [modeles] [bords] [poser] [controler]       après 78_rues.py, 91_trottoirs.py et 94b_jardin_poser.py
"""
import importlib
import json
import struct
import sys

import geopandas as gpd
import numpy as np
import shapely
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, CODE_RELIEF, ORIGINE, PRODUITS, RAPPORTS, en_metres
from maillage import Sol, ecrire_glb

A, P, S, R, V, T = (importlib.import_module(n) for n in ("75_arbres_tahiti", "76_planter", "36_sol", "78_rues", "88_vie", "76c_pieds"))
D = T.D
SORTIE = PRODUITS / "modeles" / "talus"
LIGNES = SORTIE / "lignes.npz"        # ce que « bords » laisse à « poser »

# ---------- bord des routes. Distances en mètres depuis le contour, positives vers l'extérieur
PAS = .5
DEDANS, LARGE = 1.5, .45            # l'accotement part d'ici dans la rue, et déborde d'autant
CHUTE, MONTE = .16, .55             # à 25 cm dehors, le sol est tombé d'autant : créneau. À 1 m, il est monté d'autant : talus à rigole
VIDE_3M = 1.8                       # chute à 3 m du bord qui demande un garde-corps
DALLE = .16                         # épaisseur visible du bord en béton
SOL_, BETON, MOUSSE, FOND = (CODE_RELIEF, 0, 0, 255), (92, 88, 78, 255), (70, 70, 56, 255), (74, 66, 52, 255)
ACIER, POTEAU = (112, 114, 112, 255), (92, 94, 92, 255)

# ---------- plantes. nom : (fonction, graine, distance d'effacement en m, part de la pente que suit l'objet)
MODELES = {"fougere_a": ("fougere", 1, 95., .55), "fougere_b": ("fougere", 2, 95., .55), "herbe_a": ("herbe", 3, 95., .30), "herbe_b": ("herbe", 4, 95., .30),
           "liane_a": ("liane", 5, 150., 1.), "liane_b": ("liane", 6, 150., 1.), "wedelia_a": ("wedelia", 7, 110., 1.),
           "racines_a": ("racines", 8, 60., 1.), "racines_b": ("racines", 9, 60., 1.), "eboulis_a": ("eboulis", 10, 60., 1.), "eboulis_b": ("eboulis", 11, 60., 1.),
           "litiere_a": ("litiere", 12, 45., 1.), "litiere_b": ("litiere", 13, 45., 1.)}
ROCHERS = ("rocher_a", "rocher_b", "rocher_c")                                   # blocs des enrochements (78_rues.py)
TERRE = (27, 15, 8)                                                             # linéaire, sur 255 : terre rouge-brun des talus taillés
TEINTES = {"fougere": {"feuille": (.046, .096, .022), "seche": (.150, .080, .030), "ecorce": (.070, .045, .025)},
           "herbe": {"feuille": (.062, .098, .026), "seche": (.230, .165, .070), "ecorce": (.090, .075, .040)},
           "liane": {"feuille": (.040, .086, .020), "seche": (.150, .100, .035), "ecorce": (.075, .060, .035)},
           "wedelia": {"feuille": (.044, .094, .020), "seche": (.150, .100, .035), "fleur": (.62, .36, .010), "ecorce": (.060, .070, .030)},
           "racines": {"feuille": (.050, .075, .022), "seche": (.108, .068, .034), "ecorce": (.098, .066, .042)},
           "eboulis": {"feuille": (.050, .075, .022), "seche": (.120, .070, .032), "ecorce": (.095, .070, .048)},
           "litiere": {"feuille": (.050, .075, .022), "seche": (.125, .074, .034), "ecorce": (.095, .070, .048)}}


# ================================================================ modèles
# Repère du GLB : x vers le bas de la pente, y vers le haut, z en travers
def arc(al, base, cap, dresse, tombe, longueur, rangs):
    """Lignes qui sortent dressées puis retombent : n x (rangs + 1) x 3, et leur direction."""
    n = len(base)
    t = np.linspace(0, 1, rangs + 1)
    a = np.radians(dresse[:, None] - tombe[:, None] * t ** 1.3)
    m = (a[:, 1:] + a[:, :-1]) / 2
    s = np.c_[np.zeros(n), np.cumsum(np.cos(m), 1)] * longueur[:, None] / rangs
    h = np.c_[np.zeros(n), np.cumsum(np.sin(m), 1)] * longueur[:, None] / rangs
    c = cap[:, None] + np.cumsum(np.c_[np.zeros(n), al.normal(0, .09, (n, rangs))], 1)
    q = base[:, None] + np.stack([s * np.cos(c), h, s * np.sin(c)], -1)
    d = np.stack([np.cos(a) * np.cos(c), np.sin(a), np.cos(a) * np.sin(c)], -1)
    return q, d


def vers_le_bas(al, n, part):
    """Caps : une part de la touffe penche vers le bas de la pente, le reste part de tous côtés."""
    return np.where(al.random(n) < part, al.normal(0, .75, n), al.uniform(0, 2 * np.pi, n))


def rubans(a, q, d, large, nature, teinte, vent=1.):
    """Brins en ruban, deux sommets par rang et un à la pointe."""
    n, k = q.shape[:2]
    cote = A.unite(np.cross(d, np.array([0., 1., 0.]) + 1e-3))
    w = large[:, None] * np.interp(np.linspace(0, 1, k), [0, .25, .7, 1], [.55, 1., .75, .12]) / 2
    G, H = q - cote * w[..., None], q + cote * w[..., None]
    x = np.stack([G, H], 2).reshape(n, 2 * k, 3)
    x[..., 1] += np.tile(np.r_[0, .15], k) * np.repeat(w, 2, 1)
    i = np.arange(k - 1) * 2
    t = np.concatenate([np.c_[i, i + 1, i + 3], np.c_[i, i + 3, i + 2]])
    uv = np.tile(np.c_[np.tile([0., 1.], k), np.repeat(np.linspace(0, 1, k), 2)], (n, 1))
    a.ajouter_lames(x.reshape(-1, 3), uv, (t[None] + 2 * k * np.arange(n)[:, None, None]).reshape(-1, 3), np.repeat(np.arange(n), 2 * k), nature,
                    np.tile(np.repeat(np.linspace(0, vent, k), 2), n), np.repeat(teinte, 2 * k))


def herbe(a):
    """Haute herbe de talus, brins de 60 cm à 1,30 m qui retombent, un quart de brins secs."""
    al = a.al
    for n, l, dresse, nature in ((165, (.60, 1.25), (50, 88), "verte"), (42, (.40, .95), (18, 65), "seche")):
        r, c = .20 * np.sqrt(al.random(n)), al.uniform(0, 2 * np.pi, n)
        base = np.c_[r * np.cos(c), np.full(n, -.10), r * np.sin(c)]
        q, d = arc(al, base, vers_le_bas(al, n, .55), al.uniform(*dresse, n), al.uniform(70, 150, n), al.uniform(*l, n), 5)
        rubans(a, q, d, al.uniform(.012, .024, n), nature, al.random(n))
    n = 7                                                                     # quelques chaumes en épi
    q, d = arc(al, np.c_[al.normal(0, .08, n), np.full(n, -.05), al.normal(0, .08, n)], vers_le_bas(al, n, .5), al.uniform(70, 88, n), al.uniform(15, 50, n), al.uniform(.9, 1.35, n), 5)
    rubans(a, q, d, np.full(n, .006), "seche", al.random(n))
    b = q[:, -2:].reshape(-1, 3)
    a.feuilles("lancee", np.repeat(b, 3, 0), A.unite(np.repeat(d[:, -2:].reshape(-1, 3), 3, 0) + al.normal(0, .35, (len(b) * 3, 3))), al.normal(0, 1, (len(b) * 3, 3)), .11, .016, "seche", al.random(len(b) * 3))
    a.rameaux(q[:, 0], q[:, 2], .004)
    return []


def fougere(a):
    """Fougère de talus : frondes de 60 à 95 cm, folioles en deux rangs, les plus vieilles rousses et pendantes."""
    al = a.al
    for n, l, dresse, nature in ((17, (.60, .95), (45, 86), "verte"), (4, (.50, .75), (0, 25), "seche")):
        q, d = arc(al, np.c_[al.normal(0, .05, n), np.full(n, -.03), al.normal(0, .05, n)], (np.arange(n) * 2.4 + al.normal(0, .3, n)) if nature == "verte" else al.normal(0, .8, n),
                   al.uniform(*dresse, n), al.uniform(60, 105, n), al.uniform(*l, n), 16)
        a.rameaux(q[:, :-1:3].reshape(-1, 3), np.stack([q[:, min(k + 3, 16)] for k in range(0, 16, 3)], 1).reshape(-1, 3), .0035)
        cote = A.unite(np.cross(d, [0., 1., 0.]))
        t = np.linspace(0, 1, 17)[2:]
        long = .135 * np.sin(np.pi * np.clip(t * .86 + .10, 0, 1)) ** .8 * al.uniform(.85, 1.15, n)[:, None]
        for s in (-1, 1):
            avant = A.unite(s * cote[:, 2:] + d[:, 2:] * .38 - np.array([0, .12, 0]))
            m = n * len(t)
            haut = np.cross(cote[:, 2:], d[:, 2:]).reshape(-1, 3)
            haut *= np.sign(haut[:, 1:2] + 1e-9)
            a.feuilles("lancee", q[:, 2:].reshape(-1, 3), avant.reshape(-1, 3), haut, long.ravel(), .033, nature, np.repeat(al.random(n), len(t)) * .8 + al.random(m) * .2)
    return []


def tapis(a, rayon, n, forme, long, large, epais, tiges):
    """Plante qui couvre : feuilles tournées vers le ciel sur un lit irrégulier, et des tiges qui descendent la pente."""
    al = a.al
    p = al.uniform(0, 2 * np.pi, 6)
    bosse = lambda x, z: epais * (.45 + .30 * np.sin(3.1 * x / rayon + p[0]) * np.sin(3.7 * z / rayon + p[1]) + .25 * np.sin(6.3 * x / rayon + p[2]) * np.sin(7.1 * z / rayon + p[3]))
    lobe = lambda c: 1 + .16 * np.sin(2 * c + p[4]) + .10 * np.sin(3 * c + p[5])
    r, c = np.sqrt(al.random(n)) ** .92, al.uniform(0, 2 * np.pi, n)
    x, z = r * lobe(c) * rayon * 1.12 * np.cos(c), r * lobe(c) * rayon * np.sin(c)
    bord = 1 - r ** 4
    y = .02 + np.maximum(bosse(x, z), .01) * bord * al.uniform(.35, 1.15, n)
    base = np.c_[x, y, z]
    # Tiges : du haut vers le bas, au ras du sol, feuillées sur toute leur longueur
    lignes = []
    for k in range(tiges):
        w = al.uniform(-.75, .75) * rayon
        t = np.linspace(0, 1, 9)
        L = al.uniform(.5, 1.05) * rayon
        lignes.append(np.c_[al.uniform(-.1, .75) * rayon + t * L, .035 + .03 * al.random(9), w + np.cumsum(al.normal(0, .05, 9)) * rayon])
    q = np.array(lignes)
    a.rameaux(q[:, :-1].reshape(-1, 3), q[:, 1:].reshape(-1, 3), .004)
    m = q[:, 1:].reshape(-1, 3)
    base = np.concatenate([base, m + al.normal(0, .03, m.shape), m + al.normal(0, .04, m.shape)])
    base[:, 1] = np.maximum(base[:, 1], .02)
    n = len(base)
    c = al.uniform(0, 2 * np.pi, n)
    avant = np.c_[np.cos(c) + .55, al.normal(-.12, .22, n), np.sin(c)]           # les pointes regardent plutôt vers le bas
    haut = np.c_[al.normal(.20, .30, n), np.ones(n), al.normal(0, .30, n)]
    g = al.uniform(.62, 1.22, n)
    sec = al.random(n) < .06
    for k, nature in ((~sec, "verte"), (sec, "seche")):
        a.feuilles(forme, base[k], A.unite(avant[k]), A.unite(haut[k]), long * g[k], large * g[k], nature, al.random(int(k.sum())), galbe=.18)
    return base


def liane(a):
    tapis(a, 1.15, 430, "coeur", .165, .150, .26, 11)
    return []


def wedelia(a):
    al = a.al
    b = tapis(a, .80, 520, "dentee", .095, .062, .17, 9)
    n = 13
    q = b[al.choice(len(b), n, replace=False)] + [0, .055, 0]
    haut = A.unite(np.c_[al.normal(.1, .3, n), np.ones(n), al.normal(0, .3, n)])
    avant = A.unite(np.cross(haut, al.normal(0, 1, (n, 3))))
    a.rameaux(q - haut * .07, q, .0015)
    a.feuilles("fleur", q - avant * .013, avant, haut, .026, .026, "fleur", al.random(n))
    return []


def racines(a):
    """Racines mises à nu en haut d'un talus : elles sortent, longent la terre et y rentrent."""
    al = a.al
    for k in range(9):
        n = int(al.integers(7, 12))
        t = np.linspace(0, 1, n + 1)
        L, w = al.uniform(.7, 1.7), al.uniform(-.75, .75)
        y = .030 * np.sin(np.pi * t) ** .5 + .018 * np.sin(9 * t + al.uniform(0, 6)) - .02 - .05 * (t > .97)
        q = np.c_[-.55 + al.uniform(-.2, .3) + L * t, y, w + np.cumsum(np.r_[0, al.normal(0, .055, n)])]
        r = al.uniform(.012, .034) * (1 - .75 * t[:-1])
        a.rameaux(q[:-1], q[1:] + (q[1:] - q[:-1]) * .35, r.mean())
        for j in al.integers(1, n - 1, 3):                                     # radicelles
            b = q[j] + np.cumsum(np.r_[[[0, 0, 0]], np.c_[al.uniform(.03, .09, 4), al.normal(-.004, .008, 4), al.normal(al.choice([-.05, .05]), .02, 4)]], 0)
            a.rameaux(b[:-1], b[1:], .0045)
    T.debris(a, 12, lambda n: np.c_[al.uniform(-.8, .9, n), np.full(n, .02), al.uniform(-.8, .8, n)], .1, 3)
    return []


def cailloux(al, q, taille):
    """Pierres anguleuses, à moitié prises dans la terre."""
    r = []
    for p, g in zip(q, taille):
        i, j = np.meshgrid(np.linspace(.35, np.pi - .35, 5), np.arange(8) * 2 * np.pi / 8, indexing="ij")
        d = np.stack([np.sin(i) * np.cos(j), np.cos(i), np.sin(i) * np.sin(j)], -1).reshape(-1, 3)
        d = np.concatenate([d, [[0, 1, 0], [0, -1, 0]]])
        plans = A.unite(al.normal(size=(9, 3)))
        s = np.min(al.uniform(.34, .52, 9) / np.maximum(d @ plans.T, .22), 1)
        x = d * np.minimum(s, .75)[:, None] * g * [1, .72, .85]
        c, w = np.cos(al.uniform(0, 6.28)), np.sin(al.uniform(0, 6.28))
        n_ = np.hypot(c, w)
        x = np.c_[(x[:, 0] * c - x[:, 2] * w) / n_, x[:, 1], (x[:, 0] * w + x[:, 2] * c) / n_] + p
        k = np.arange(8)
        t = [np.c_[np.full(8, 40), (k + 1) % 8, k]] + [f for u in range(4) for f in (np.c_[8 * u + k, 8 * u + (k + 1) % 8, 8 * u + 8 + (k + 1) % 8], np.c_[8 * u + k, 8 * u + 8 + (k + 1) % 8, 8 * u + 8 + k])] + [np.c_[np.full(8, 41), 32 + k, 32 + (k + 1) % 8]]
        t = np.concatenate(t)
        f = np.cross(x[t[:, 1]] - x[t[:, 0]], x[t[:, 2]] - x[t[:, 0]])
        t = np.where(((x[t].mean(1) - x.mean(0)) * f).sum(1)[:, None] < 0, t[:, ::-1], t)
        r.append((x, t, np.array((24, 21, 18)) * al.uniform(.75, 1.6), False))
    return r


def eboulis(a):
    """Terre et pierres descendues du talus, étalées à son pied, avec des feuilles mortes."""
    al, p = a.al, a.al.uniform(0, 6.28, 4)
    forme = lambda t: .72 + .16 * np.sin(2 * t + p[0]) + .10 * np.sin(3 * t + p[1]) + .05 * np.sin(8 * t + p[2])
    morceaux = [(*T.grille(lambda k, t: .075 * (1 - k ** 1.5) - .040 * k ** 3 + .010 * np.sin(4 * t + p[3] + 5 * k), (.25, .5, .75, 1.), 28, forme), TERRE, True)]
    n = 17
    r, c = .15 + .85 * al.random(n) ** .7, al.uniform(0, 6.28, n)
    g = .035 + .11 * al.random(n) ** 3
    morceaux += cailloux(al, np.c_[r * np.cos(c), np.maximum(.06 * (1 - r), 0) + g * .12, r * np.sin(c)], g)

    def place(n):
        r, c = .15 + 1.0 * al.random(n) ** .8, al.uniform(0, 6.28, n)
        return np.c_[r * np.cos(c), np.maximum(.070 * (1 - r), .003), r * np.sin(c)]
    T.debris(a, 46, place, .12, 9)
    return morceaux


def litiere(a):
    """Ce que la pluie laisse le long d'une rigole ou d'un bord : une traînée de feuilles et de gravillons, dans le sens de la route (z)."""
    al = a.al
    place = lambda n: np.c_[al.normal(0, .11, n), np.full(n, .004), al.uniform(-1.05, 1.05, n)]
    T.debris(a, 74, place, .10, 9)
    q = place(16)
    g = al.uniform(.012, .035, 16)
    return cailloux(al, q + np.c_[0 * g, g * .1, 0 * g], g)


def modeles():
    SORTIE.mkdir(parents=True, exist_ok=True)
    fiches = []
    for nom, (forme, graine, loin, _) in MODELES.items():
        a = A.Arbre(9800 + graine)
        a.nom = nom
        morceaux = globals()[forme](a)
        haut = {"fougere": .35, "herbe": .45}.get(forme)
        parties = A.terminer(a, np.array([0, haut or 0., 0]), np.array([.6, .5, .6]) if haut else np.array([1., .5, 1.]))
        for p in parties:
            if p["nom"] == "Ecorce":
                p["couleurs"][:, 2] = 0
            elif not haut:                                                   # à plat : la lumière est celle du sol, seul le dessous des feuilles est dans l'ombre
                p["normales"] = A.unite(p["normales"] * .75 + [0, .55, 0])
                if forme in ("eboulis", "litiere", "racines"):
                    p["couleurs"][:, 1], p["couleurs"][:, 3] = 215, 0
                else:
                    p["couleurs"][:, 1] = np.clip(70 + 185 * np.clip(p["sommets"][:, 1] / (.20 if forme == "liane" else .13), 0, 1), 0, 255)
                    p["couleurs"][:, 3] = p["couleurs"][:, 3] // 4
            else:                                                            # le pied d'une touffe est sombre
                p["couleurs"][:, 1] = np.clip(60 + 195 * np.clip(np.hypot(p["sommets"][:, 1] * 1.4, np.hypot(p["sommets"][:, 0], p["sommets"][:, 2])) / .50, 0, 1), 0, 255)
            p["couleur"] = TEINTES[forme]["feuille"]
        parties = [p for p in parties if len(p["triangles"])] + ([T.matiere("Muret", morceaux)] if morceaux else [])
        ecrire_glb(SORTIE / f"talus_{nom}.glb", parties)
        x = np.concatenate([p["sommets"] for p in parties])
        fiches.append({"nom": f"talus_{nom}", "genre": forme, "fichier": f"talus_{nom}.glb", "couleurs": TEINTES[forme], "triangles": int(sum(len(p["triangles"]) for p in parties)),
                       "haut_m": round(float(x[:, 1].max()), 3), "rayon_m": round(float(np.percentile(np.hypot(x[:, 0], x[:, 2]), 95)), 2), "efface_m": loin})
    (SORTIE / "talus.json").write_text(json.dumps({"objets": fiches}, indent=1, ensure_ascii=False), encoding="utf-8")
    for f in fiches:
        print(f"{f['nom']:12} {f['triangles']:5} triangles, haut {f['haut_m']} m, rayon {f['rayon_m']} m")


# ================================================================ bord des routes
def lire_chaussee():
    return shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())


def lignes_de(masque, mini, trou, anneau, marge=0):
    """Suites d'un masque le long d'un contour : trous courts bouchés, morceaux courts écartés, bouts allongés de `marge`. Un anneau est ouvert là où rien n'est à faire."""
    m = masque.copy()
    n = len(m)
    if anneau and not m.all():
        d = int(np.flatnonzero(~m)[0])
    else:
        d = 0
    m = np.roll(m, -d)
    f = ndi.binary_closing(np.pad(m, trou), iterations=max(1, trou // 2))[trou:-trou] if trou else m
    for s in ndi.find_objects(ndi.label(f)[0]):
        a, b = s[0].start, s[0].stop
        if b - a >= mini:
            a, b = max(a - marge, 0), min(b + marge, n)
            yield (np.arange(a, b) + d) % n


def etendre(tas, nom, p, n, profil, v, rvba, bouts=False):
    """Profil tiré le long d'une ligne. profil : [(écart, altitude)], chacun un nombre ou un tableau. En montant, une face regarde la rue ; en s'éloignant, le ciel ; en
    descendant, le vide."""
    k = len(p)
    if k < 2:
        return
    u = R.longueurs(p)
    o = [np.broadcast_to(np.asarray(x, "f8"), k) for x, _ in profil]
    z = [np.asarray(y, "f8") for _, y in profil]
    for a in range(0, k - 1, 60):
        s = slice(a, a + 61)
        for i in range(len(profil) - 1):
            do, dz = o[i + 1][s] - o[i][s], z[i + 1][s] - z[i][s]
            L = np.maximum(np.hypot(do, dz), 1e-6)
            nor = np.c_[n[s] * (-dz / L)[:, None], do / L]
            if len(nor) < 2 or max(np.abs(do).max(), np.abs(dz).max()) < 1e-5:
                continue
            c = rvba[i] if isinstance(rvba, list) else rvba
            R.ruban(tas, nom[i] if isinstance(nom, list) else nom, [p[s] + n[s] * o[i][s][:, None], p[s] + n[s] * o[i + 1][s][:, None]], [z[i][s], z[i + 1][s]], nor, u[s], (v[i], v[i + 1]), c)
    if bouts:
        for i, sens in ((0, -1), (-1, 1)):
            x = np.array([[*(p[i] + n[i] * o[j][i]), z[j][i]] for j in range(len(profil))])
            t = np.array([(0, j, j + 1) for j in range(1, len(x) - 1)])
            w = np.array([n[i, 1], -n[i, 0], 0]) * sens
            f = np.cross(x[t[:, 1]] - x[t[:, 0]], x[t[:, 2]] - x[t[:, 0]]) @ w
            t = np.where(f[:, None] < 0, t[:, ::-1], t)
            c = rvba[0] if isinstance(rvba, list) else rvba
            tas.ajouter(nom[0] if isinstance(nom, list) else nom, x, t, np.tile(w, (len(x), 1)), np.c_[[o[j][i] for j in range(len(x))], np.full(len(x), 1.)], c)


def regulier(c):
    """Points tous les PAS le long d'un anneau, sans relire tout l'anneau pour chacun : celui du réseau de rues fait des centaines de kilomètres."""
    s = R.longueurs(c)
    x = np.linspace(0, s[-1], int(np.ceil(s[-1] / PAS)) + 1)[:-1]
    return np.stack([np.interp(x, s, a) for a in c.T], 1)


def doux(x, sigma, anneau):
    return ndi.gaussian_filter1d(x, sigma, mode="wrap" if anneau else "nearest")


def genes_de_bord():
    """Ce qui tient déjà le bord : murs et clôtures relevés, bâtiments, lignes de marche."""
    g = S.couche("constructions_lineaires")
    murs = shapely.get_parts(g[g.sous_categorie.isin(["MUR", "MUR_SOUTENEMENT", "CLOTURE", "HAIE", "ESCALIER"])].geometry.values)
    bati = shapely.get_parts(np.concatenate([shapely.force_2d(gpd.read_file(PRODUITS / f"{f}.gpkg", columns=[]).geometry.values) for f in ("batiments", "batiments_osm")]))
    q = S.couche("constructions_surfaciques")
    marches = shapely.get_parts(q[q.sous_categorie.isin(["ESCALIER"])].geometry.values)
    return shapely.STRtree(murs), shapely.STRtree(bati), shapely.STRtree(marches)


def marche_libre():
    """Points de passage des piétons : [x, y, dx, dy, demi-largeur] de vie_trottoirs.bin (91_trottoirs.py)."""
    f = V.DONNEES_UE / "vie_trottoirs.bin"
    if not f.exists():
        return np.zeros((0, 2))
    x = f.read_bytes()
    m = struct.unpack_from("<6I", x, 4)
    return np.frombuffer(x, "<f4", m[2] * 5, 28 + 28 * m[1]).reshape(-1, 5)[:, :2].astype("f8") * [1, -1] + ORIGINE


def cotes(forme):
    """Chaque côté d'un contour, rangé à part : la distance à un réseau de rues entier serait trop lente."""
    p = shapely.get_parts(shapely.boundary(forme))
    k, c = np.repeat(np.arange(len(p)), shapely.get_num_coordinates(p)), shapely.get_coordinates(p)
    m = k[1:] == k[:-1]
    return shapely.STRtree(shapely.linestrings(np.stack([c[:-1][m], c[1:][m]], 1)))


def pres_de(arbre, q, d):
    r = np.zeros(len(q), bool)
    r[arbre.query(shapely.points(q), predicate="dwithin", distance=d)[0]] = True
    return r


def bords():
    sol, rue = Sol(), lire_chaussee()
    rng = np.random.default_rng(98)
    murs, bati, marches = genes_de_bord()
    bordures = shapely.STRtree(shapely.get_parts(shapely.from_wkb((S.SORTIE / "bordures.wkb").read_bytes())))
    marche = shapely.STRtree(shapely.points(marche_libre()))
    tas = R.Tas("talus")
    km = dict.fromkeys(("contour", "creneaux_avant", "accotement", "rigole", "glissiere", "parapet"), 0.)
    garde = {"rigole": [], "accotement": []}
    ecarts = np.r_[-2.3, -DEDANS, -1., -.5, 0, .25, LARGE, 1., 1.5, 3.]
    shapely.prepare(rue)
    for anneau in (l for p in shapely.get_parts(rue) for l in (p.exterior, *p.interiors)):
        if anneau.length < 8:
            continue
        q = regulier(shapely.get_coordinates(anneau))
        n = R.normales(np.concatenate([q[-3:], q, q[:3]]))[1][3:-3]
        j = np.arange(0, len(q), max(1, len(q) // 9))
        if shapely.contains_xy(rue, *(q[j] + n[j] * .25).T).mean() > .5:
            n = -n
        dans = ((q > (CARRE_X0 + 4, CARRE_Y0 + 4)) & (q < (CARRE_X0 + CARRE - 4, CARRE_Y0 + CARRE - 4))).all(1)
        z = sol((q[:, None] + n[:, None] * ecarts[:, None]).reshape(-1, 2)).reshape(len(q), -1)
        bon = dans & np.isfinite(z).all(1) & (z[:, 1] > .4)
        km["contour"] += anneau.length / 1000
        if not bon.any():
            continue
        z = np.where(np.isfinite(z), z, 0)
        # Plan de la rue, lu à l'abri du bord, et tendu le long du contour
        z0 = doux(ndi.median_filter(z[:, 1], 7, mode="wrap"), 2.5, True)
        devers = np.clip(doux(ndi.median_filter((z[:, 1] - z[:, 0]) / (2.3 - DEDANS), 9, mode="wrap"), 4, True), -.10, .10)
        plan = lambda o: z0 + devers * (np.asarray(o) + DEDANS)
        tombe = np.stack([plan(o) for o in ecarts], 1) - z                      # positif : le sol est sous le plan
        maconne, colle = pres_de(murs, q + n * .3, .75), pres_de(bati, q, .15)
        kerb = pres_de(bordures, q, .3)
        km["creneaux_avant"] += PAS * (bon & ((tombe[:, 5] > CHUTE) | (tombe[:, 4] > .10))).sum() / 1000

        # ---------- au-dessus du vide : l'accotement
        for i in lignes_de(bon & ~colle & ((tombe[:, 5] > CHUTE) | (tombe[:, 7] > .55)), 8, 8, True, 4):
            p, m, k = q[i], n[i], len(i)
            if k < 3:
                continue
            rampe = np.clip(np.minimum(np.arange(k), np.arange(k)[::-1]) / 3, 0, 1)          # aux deux bouts, il rejoint le sol
            rangs = [-DEDANS, -1., -.5, 0., LARGE]
            hauts = []
            for o in rangs:
                s, h = sol(p + m * o), (z0 + devers * (o + DEDANS))[i]
                w = np.interp(o, [-DEDANS, -.9], [0, 1])
                h = s - .010 if w == 0 else h * w + s * (1 - w)
                h = np.where(np.isfinite(s), np.maximum(h, s + .012 if w else h), h)
                if w:                                                           # une bosse du sol ne fait pas une marche dans le bord : il monte et redescend en pente douce
                    h = np.maximum(doux(ndi.maximum_filter1d(np.nan_to_num(h, nan=float(np.nanmedian(h))), 5), 2.5, False), h)
                hauts.append(s * (1 - rampe) + h * rampe if w else h)
            hauts = [np.nan_to_num(h, nan=float(np.nanmedian(h))) for h in hauts]
            top = hauts[-1]
            etendre(tas, "Sol", p, m, list(zip(rangs, hauts)), rangs, SOL_)
            # La tranche : le bord de la dalle, puis la terre qui rejoint le sol en 70 degrés
            etendre(tas, "Muret", p, m, [(LARGE - .13, top - .004), (LARGE - .12, top + .006), (LARGE, top + .004), (LARGE + .01, top - DALLE)], [.9, .95, 1., .5], BETON)
            x = np.arange(0, 2.6, .1)
            s = sol((p[:, None] + m[:, None] * (LARGE - .04 + x)[:, None]).reshape(-1, 2)).reshape(k, -1)
            sous = np.where(np.isfinite(s), s, 1e9) >= (top - DALLE + .02)[:, None] - 2.75 * x
            fin = np.where(sous.any(1), x[sous.argmax(1)], x[-1])
            fin = doux(ndi.maximum_filter1d(fin, 3), 1., False) + .14
            bas = top - DALLE + .02 - 2.75 * fin
            etendre(tas, "Sol", p, m, [(LARGE - .04, top - DALLE + .02), (LARGE - .04 + fin * .5, (top - DALLE + .02 + bas) / 2 + .03 * np.sin(R.longueurs(p) * 2.3)), (LARGE - .04 + fin, bas)], [0, .5, 1], SOL_)
            km["accotement"] += PAS * k / 1000
            garde["accotement"].append(np.c_[p, m, top, fin + LARGE])
            b = kerb[i]
            for t in lignes_de(b, 4, 4, False):                                 # rue à bordure : la sienne suivait le créneau, celle-ci le bord
                etendre(tas, "Bordure", p[t], m[t], [(-.012, (top - .06)[t]), (-.012, (top + .135)[t]), (.175, (top + .135)[t]), (.175, (top - .02)[t])], [0, .9, 1., .5], (150, 147, 140, 255), True)
            # ---------- garde-corps, là où l'on tomberait
            danger = (tombe[i, 9] > VIDE_3M) & ~maconne[i] & ~pres_de(bati, p + m * 1.5, 1.6) & ~pres_de(marches, p + m, 2.) & ~pres_de(marche, p + m * .3, .45) & (rampe == 1)
            for t in lignes_de(danger, 20, 6, False):
                t = t[2:-2]
                L = PAS * len(t) / 1000
                if rng.random() < .55:
                    glissiere(tas, p[t], m[t], top[t])
                    km["glissiere"] += L
                else:
                    parapet(tas, p[t], m[t], top[t], rng)
                    km["parapet"] += L

        # ---------- au pied d'un talus : la rigole
        haut = -tombe
        for i in lignes_de(bon & ~colle & ~maconne & (haut[:, 7] > MONTE), 14, 6, True):
            p, m, k = q[i], n[i], len(i)
            o = np.arange(-1.4, .01, .1)
            s = sol((p[:, None] + m[:, None] * o[:, None]).reshape(-1, 2)).reshape(k, -1) - (z0[i, None] + devers[i, None] * (o + DEDANS))
            leve = np.nan_to_num(s) > .06
            dedans = np.where(leve.any(1), o[leve.argmax(1)] - .1, 0.)                    # le talus commence ici : la rigole s'arrête juste avant
            dedans = np.clip(doux(ndi.minimum_filter1d(dedans, 5), 2.5, False), -1.2, -.02)
            z_ = lambda e: (z0 + 0)[i] + devers[i] * (e + DEDANS)
            fond = doux(np.maximum.reduce([z_(dedans - .25), sol(p + m * (dedans - .40)[:, None]) + .004, sol(p + m * (dedans - .08)[:, None]) + .004]), 1.5, False) + .012
            fond = np.nan_to_num(fond, nan=float(np.nanmedian(fond)))
            derriere = np.nanmax(sol((p[:, None] + m[:, None] * (dedans[:, None] + np.array([.12, .25]))[..., None]).reshape(-1, 2)).reshape(k, -1), 1)
            mur_h = np.clip(doux(derriere, 2.5, False) + .05, fond + .14, fond + .62)
            etendre(tas, "Muret", p, m, [(dedans - .52, fond - .05), (dedans - .51, fond + .022), (dedans - .44, fond + .022), (dedans - .40, fond), (dedans, fond), (dedans, mur_h), (dedans + .12, mur_h), (dedans + .125, fond - .1)],
                    [.3, .7, .7, .22, .20, .75, 1., .3], [MOUSSE, BETON, MOUSSE, FOND, MOUSSE, BETON, BETON], True)
            km["rigole"] += PAS * k / 1000
            garde["rigole"].append(np.c_[p + m * (dedans - .22)[:, None], m, fond, mur_h])
    n_tri = tas.ecrire()
    SORTIE.mkdir(parents=True, exist_ok=True)
    np.savez(LIGNES, **{k: np.concatenate(v) if v else np.zeros((0, 6)) for k, v in garde.items()})
    bilan = {"km": {k: round(v, 2) for k, v in km.items()}, "triangles": n_tri, "tuiles": len(json.loads((PRODUITS / "gltf" / "habillage_talus.json").read_text(encoding="utf-8"))["tuiles"])}
    noter("bords", bilan)
    print(json.dumps(bilan, ensure_ascii=False))


def glissiere(tas, p, m, z):
    """Lisse d'acier à deux ondes, sur poteaux tous les deux mètres."""
    o = .16
    profil = [(o, .43), (o - .035, .475), (o - .035, .525), (o, .565), (o, .605), (o - .035, .645), (o - .035, .695), (o, .74)]
    etendre(tas, "Metal", p, m, [(a, z + h) for a, h in profil], [h for _, h in profil], ACIER)
    etendre(tas, "Metal", p, m, [(a + .006, z + h) for a, h in profil[::-1]], [h for _, h in profil[::-1]], ACIER)
    t = np.c_[m[:, 1], -m[:, 0]]
    for i in range(0, len(p), 4):
        q = np.array([p[i] - t[i] * .05, p[i] + t[i] * .05])
        n = np.array([m[i], m[i]])
        if (q[1] - q[0]) @ t[i] < 0:
            q = q[::-1]
        etendre(tas, "Metal", q, n, [(o + .008, np.full(2, z[i] - .25)), (o + .008, np.full(2, z[i] + .70)), (o + .11, np.full(2, z[i] + .70)), (o + .11, np.full(2, z[i] - .25))], [0, .7, .8, 0], POTEAU, True)


def parapet(tas, p, m, z, rng):
    """Muret de béton bas, comme ceux de la voie express : 60 cm, dessus plus clair, un joint tous les six mètres."""
    h, o, e = float(rng.uniform(.52, .68)), .10, .18
    for a in range(0, len(p) - 1, 12):
        s = slice(a, min(a + 13, len(p)))
        if len(p[s]) < 3:
            continue
        niveau = z[s]
        q = p[s].copy()
        q[0] += (q[1] - q[0]) * .02
        etendre(tas, "Muret", q, m[s], [(o, niveau - .05), (o + .02, niveau + h), (o + e - .02, niveau + h), (o + e, niveau - .35)], [0, h, h + .1, 0], BETON, True)


# ================================================================ pose des plantes
def trame(f):
    return np.array(Image.open(PRODUITS / "unreal" / "sol" / f))


def au_hasard(rng, t, aire, densite):
    """Points tirés sur les triangles du sol affiché : l'altitude est exacte, rien ne flotte. densite : au m², par triangle."""
    n = rng.poisson(densite * aire)
    i = np.repeat(np.arange(len(t)), n)
    u, v = rng.random(len(i)), rng.random(len(i))
    k = u + v > 1
    u[k], v[k] = 1 - u[k], 1 - v[k]
    return t[i, 0] + (t[i, 1] - t[i, 0]) * u[:, None] + (t[i, 2] - t[i, 0]) * v[:, None], i


def bruit(p, pas, graine):
    g = np.random.default_rng(graine).normal(size=(64, 64))
    return ndi.map_coordinates(ndi.gaussian_filter(g, .7, mode="wrap") * 2.2, (p / pas).T, order=1, mode="grid-wrap")


def poser():
    rng = np.random.default_rng(981)
    sol = Sol()
    t = sol.t
    nor = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    double = np.linalg.norm(nor, axis=1)
    nz = np.abs(nor[:, 2]) / np.maximum(double, 1e-12)
    c = t.mean(1)
    k = (nz < .905) & (nz > .10) & (double > 1e-4) & (c[:, 2] > .35) & (c[:, 0] > CARRE_X0 + 3) & (c[:, 0] < CARRE_X0 + CARRE - 3) & (c[:, 1] > CARRE_Y0 + 3) & (c[:, 1] < CARRE_Y0 + CARRE - 3)
    t, nz, aire, c = t[k], nz[k], double[k] / 2, c[k]
    pente = np.sqrt(1 / nz ** 2 - 1)

    # Trames : distances aux rues et aux murs, couleur affichée, couvert d'arbres
    rue_, bati_ = lire_chaussee(), shapely.force_2d(gpd.read_file(PRODUITS / "batiments.gpkg", columns=[]).geometry.values)
    fin = {}
    for nom, formes in (("rue", [rue_]), ("bati", list(bati_))):
        fin[nom] = ndi.distance_transform_edt(S.dessiner(formes, partout=True)[::2, ::2] == 0).astype("f4")          # m
    case = lambda p, f=1: (np.clip(((CARRE_Y0 + CARRE - p[:, 1]) * f).astype(int), 0, CARRE * f - 1), np.clip(((p[:, 0] - CARRE_X0) * f).astype(int), 0, CARRE * f - 1))
    lire_ = lambda a, p: a[case(p, a.shape[0] // CARRE)]
    couleur = trame("T_Sol_Couleur.png")[::2, ::2].astype("f4") / 255
    couleur = np.where(couleur <= .04045, couleur / 12.92, ((couleur + .055) / 1.055) ** 2.4)
    zones = trame("T_Sol_Zones.png")
    vert_ = np.clip((ndi.uniform_filter(couleur[..., 1], 3) / np.maximum(ndi.uniform_filter(couleur[..., 0], 3), .002) - .98) / .30, 0, 1)
    del couleur
    dr, db = lire_(fin["rue"], c), lire_(fin["bati"], c)
    proche = np.maximum(np.interp(dr, [0, 10, 34], [1, 1, 0]), np.interp(db, [0, 8, 26], [1, 1, 0]))             # tapis, racines et blocs
    pres = np.maximum(np.interp(dr, [0, 8, 24], [1, 1, 0]), np.interp(db, [0, 6, 18], [1, 1, 0]))                  # touffes : on ne les distingue que de près
    raide = np.interp(pente, [.48, .72], [0, 1])
    vert, ombre = lire_(vert_, c), lire_(zones[..., 1], c) < 85
    noter("pentes", {"ha_plus_de_35_degres": round(float(aire[pente > .70].sum() / 1e4), 1), "ha_a_moins_de_10_m_d_une_rue_ou_8_m_d_un_batiment": round(float(aire[(pente > .70) & (proche == 1)].sum() / 1e4), 1)})
    base = proche * raide

    lots = []

    def lot(genre, noms, densite, taille, enfonce=0.):
        p, i = au_hasard(rng, t, aire, (pres * raide if genre == "touffe" else base) * densite)
        lots.append((genre, np.array(noms)[rng.integers(0, len(noms), len(p))], p, i, rng.uniform(*taille, len(p)), enfonce))

    # Par plaques de quelques mètres : une espèce domine, puis une autre
    x = c[:, :2] - (CARRE_X0, CARRE_Y0)
    plaque = [np.exp(1.3 * bruit(x, 5., g)) for g in (1, 2, 3)]
    somme = plaque[0] + plaque[1] + plaque[2]
    pl = [a / somme for a in plaque]
    clair = np.where(ombre, .35, 1.)
    lot("tapis", ("liane_a", "liane_b"), vert ** .7 * .60 * pl[0] * np.where(ombre, 1.2, 1.), (.85, 1.40))
    lot("tapis", ("wedelia_a",), vert ** .7 * .62 * pl[1] * clair, (.95, 1.55))
    lot("touffe", ("herbe_a", "herbe_b"), (.10 + vert * .55 * (.35 + 1.9 * pl[2])) * clair, (.75, 1.35))
    lot("touffe", ("fougere_a", "fougere_b"), (.04 + vert * .32 * (.4 + 1.8 * pl[0])) * np.where(ombre, 1.9, 1.), (.75, 1.45))
    nu = 1 - vert
    lot("racines", ("racines_a", "racines_b"), np.interp(pente, [.8, 1.3], [0, 1]) * (.03 + .13 * nu) * np.interp(np.minimum(dr, db), [6, 15], [1, 0]), (.7, 1.25))
    lot("rocher", ROCHERS, np.interp(pente, [.7, 1.1], [.3, 1]) * (.010 + .024 * nu), (.22, .62), enfonce=.14)

    genre = np.concatenate([np.full(len(x[1]), x[0]) for x in lots])
    noms = np.concatenate([x[1] for x in lots])
    p, tri, large, enf = (np.concatenate([x[k] for x in lots]) if k < 5 else np.concatenate([np.full(len(x[1]), x[5]) for x in lots]) for k in (2, 3, 4, 5))
    avant = len(p)

    # Pente sous l'objet, dans 80 cm : un tapis suit la moyenne de ses mailles
    e = np.array([(.8, 0), (-.8, 0), (0, .8), (0, -.8)])
    zc = sol((p[:, None, :2] + e).reshape(-1, 2)).reshape(-1, 4)
    monte = np.c_[(zc[:, 0] - zc[:, 1]) / 1.6, (zc[:, 3] - zc[:, 2]) / 1.6]                 # vers l'est, vers le sud
    creux = zc.mean(1) - p[:, 2]
    # Un quai n'est pas un talus : rien à moins de 4 m d'un sol sous l'eau, ni sur une dalle de quai
    a_ = np.arange(8) * np.pi / 4
    tour = np.concatenate([d * np.c_[np.cos(a_), np.sin(a_)] for d in (2., 4.)])
    mouille = (np.nan_to_num(sol((p[:, None, :2] + tour).reshape(-1, 2)), nan=9.).reshape(-1, len(tour)) < .15).any(1)
    dalles = shapely.from_wkb((S.SORTIE / "quais.wkb").read_bytes())
    shapely.prepare(dalles)
    mouille |= shapely.contains_xy(dalles, *p[:, :2].T)
    bon = ~mouille & np.isfinite(zc).all(1) & (np.abs(creux) < np.where(genre == "tapis", .35, .9)) & (np.hypot(*monte.T) < 4)
    p[:, 2] += np.where(genre == "tapis", np.clip(creux, -.15, .10), 0)

    # Ni sur une rue, ni dans un mur, ni sur une marche, ni là où l'on passe
    rayon = np.where(genre == "tapis", np.where(noms == "wedelia_a", .75, 1.1), .30) * large
    d_rue, d_bat = lire_(fin["rue"], p), lire_(fin["bati"], p)
    murs, bati, marches = genes_de_bord()
    q = shapely.points(p[:, :2])
    parts = cotes(rue_)
    shapely.prepare(rue_)
    acc = np.load(LIGNES)
    vois = np.flatnonzero(bon & (d_rue < 3.5))
    dedans = np.zeros(len(p), bool)
    dedans[vois] = shapely.contains_xy(rue_, *p[vois, :2].T)
    exact = np.full(len(p), 9.)
    i_, d_ = parts.query_nearest(q[vois], max_distance=4., return_distance=True, all_matches=False)
    exact[vois[i_[0]]] = d_
    vide = np.zeros(len(p), bool)                                              # là où l'accotement déborde, les plantes commencent après lui
    vide[vois] = pres_de(shapely.STRtree(shapely.points(acc["accotement"][:, :2])), p[vois, :2], 1.6)
    # Le contour des rues mord parfois d'un mètre dans le talus. Derrière la rigole, c'est encore le talus, même en deçà du contour
    derriere = np.zeros(len(p), bool)
    if len(acc["rigole"]):
        d_, i_ = cKDTree(acc["rigole"][:, :2]).query(p[vois, :2], distance_upper_bound=2.2)
        w = np.isfinite(d_)
        r = acc["rigole"][i_[w]]
        derriere[vois[w]] = ((p[vois[w], :2] - r[:, :2]) * r[:, 2:4]).sum(1) > .40 + rayon[vois[w]] * .45
    bon &= derriere | (~dedans & (exact > np.where(vide, LARGE + .05, .04) + rayon * .60))
    for arbre, marge, k in ((bati, .10, .55), (murs, .12, .30), (marches, .30, .8)):
        w = np.flatnonzero(bon)
        d_ = np.full(len(w), 9.)
        i_, x = arbre.query_nearest(q[w], max_distance=2.5, return_distance=True, all_matches=False)
        d_[i_[0]] = x
        bon[w] &= d_ > marge + rayon[w] * k
    pas_ = marche_libre()
    if len(pas_):
        w = np.flatnonzero(bon)
        bon[w[pres_de(shapely.STRtree(shapely.points(pas_)), p[w, :2], .55)]] = False
    # Entre elles : une maille par famille, la première arrivée garde sa place
    ordre = rng.permutation(np.flatnonzero(bon))
    maille = {"tapis": .85, "touffe": .42, "racines": 1.2, "rocher": .9}
    libre = np.zeros(len(p), bool)
    for g, m in maille.items():
        w = ordre[genre[ordre] == g]
        _, un = np.unique(np.floor(p[w, :2] / m).astype("i8") @ [1, 10_000_000], return_index=True)
        libre[w[un]] = True
    noms, genre, p, large, enf, monte, tri = (a[libre] for a in (noms, genre, p, large, enf, monte, tri))

    lacet = np.degrees(np.arctan2(-monte[:, 1], -monte[:, 0])) + rng.normal(0, np.where(genre == "touffe", 30, 14), len(p))
    lacet = np.where(genre == "rocher", rng.uniform(0, 360, len(p)), lacet)
    suit = np.array([MODELES[n][3] if n in MODELES else .5 for n in noms])
    lignes = [(noms, np.c_[p[:, :2], p[:, 2] - enf * large], lacet, large, large * rng.uniform(.85, 1.12, len(p)), monte * suit[:, None], np.where(ombre[tri], 8, 0))]

    # ---------- au pied des talus
    r = acc["rigole"]
    if len(r):
        i = np.flatnonzero(rng.random(len(r)) < .26)
        le = np.c_[-r[i, 3], r[i, 2]]                                         # le long de la route
        z1, z2 = (sol(r[i, :2] - r[i, 2:4] * .7 + le * s) for s in (1., -1.))
        g = np.nan_to_num((z1 - z2) / 2)
        lignes.append((np.array(["litiere_a", "litiere_b"])[rng.integers(0, 2, len(i))], np.c_[r[i, :2], r[i, 4] + .004], np.degrees(np.arctan2(-r[i, 3], r[i, 2])), rng.uniform(.7, 1.0, len(i)),
                       np.ones(len(i)), np.c_[le[:, 0] * g, -le[:, 1] * g], np.zeros(len(i))))
    pied = pieds_de_talus(sol, rng, fin, rue_, murs, bati, marches, pas_)
    lignes.append(pied)

    col = [np.concatenate([x[k] for x in lignes]) for k in range(7)]
    table = list(MODELES) + list(ROCHERS)
    a = np.zeros(len(col[0]), P.T_INSTANCE)
    a["modele"] = [table.index(n) for n in col[0]]
    a["x"], a["y"], a["z"] = 100 * (col[1][:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - col[1][:, 1]), 100 * col[1][:, 2]
    a["lacet"], a["large"], a["haut"] = col[2] % 360, col[3], col[4]
    a["teinte"] = rng.choice(5, len(a), p=(.46, .24, .14, .09, .07)) * ~np.isin(col[0], ROCHERS) + col[6] * ~np.isin(col[0], ROCHERS) + rng.uniform(.02, .97, len(a))
    P.ecrire_instances("talus", [(f"Arbres/SM_talus_{n}", MODELES[n][2]) for n in MODELES] + [(f"clotures/SM_{n}", 140.) for n in ROCHERS], a, col[5])
    tri_ = {x["nom"].removeprefix("talus_"): x["triangles"] for x in json.loads((SORTIE / "talus.json").read_text(encoding="utf-8"))["objets"]} | dict.fromkeys(ROCHERS, 14400)
    nb = {n: int((col[0] == n).sum()) for n in table}
    tuile = np.floor((col[1][:, :2] - (CARRE_X0, CARRE_Y0)) / 512).astype(int) @ [1, 8]
    noter("plantes", {"tirees": avant, "posees": int(sum(nb.values())), "par_modele": nb, "triangles_millions": round(sum(nb[n] * tri_[n] for n in table) / 1e6, 1),
                      "au_plus_par_tuile_de_512_m": int(np.bincount(tuile).max()), "lots_tuile_x_modele": int(len(np.unique(tuile * 100 + a["modele"])))})
    print(json.dumps(bilan_()["plantes"], ensure_ascii=False))


def pieds_de_talus(sol, rng, fin, rue, murs, bati, marches, pas_):
    """Terre, pierres et feuilles là où une pente raide rejoint un sol plat, près d'une rue ou d'une maison. Jamais sur la chaussée ni sur une ligne de marche."""
    alti = S.relief()[::2, ::2]
    gx, gy = np.gradient(ndi.uniform_filter(alti, 3))
    g = np.hypot(gx, gy)
    plat = g < .40
    haut = ndi.maximum_filter(np.where(g > .60, alti, -99), 5) > alti + .70
    i, j = np.nonzero(plat & haut & (np.minimum(fin["rue"], fin["bati"]) < 14) & (fin["rue"] > 1.2) & (fin["bati"] > 1.) & (alti > .4))
    k = rng.random(len(i)) < .20
    i, j = i[k], j[k]
    p = np.c_[CARRE_X0 + j + rng.random(len(j)), CARRE_Y0 + CARRE - i - rng.random(len(i))]
    d = np.array([(0, 0), (.6, 0), (-.6, 0), (0, .6), (0, -.6)])
    z = sol((p[:, None] + d).reshape(-1, 2)).reshape(-1, 5)
    m = np.c_[(z[:, 1] - z[:, 2]) / 1.2, (z[:, 4] - z[:, 3]) / 1.2]
    bon = np.isfinite(z).all(1) & (np.hypot(*m.T) < .55) & (np.abs(z[:, 1:].mean(1) - z[:, 0]) < .09)
    large = rng.uniform(.55, 1.05, len(p))
    q = shapely.points(p)
    bon[cotes(rue).query(q, predicate="dwithin", distance=.9)[0]] = False
    bon &= ~shapely.contains_xy(rue, *p.T)
    for arbre, k in ((bati, .7), (murs, .3), (marches, 1.)):
        bon[arbre.query(q, predicate="dwithin", distance=.75 * k + .1)[0]] = False
    if len(pas_):
        bon &= ~pres_de(shapely.STRtree(shapely.points(pas_)), p, 1.1)
    p, z, m, large = p[bon], z[bon], m[bon], large[bon]
    return (np.array(["eboulis_a", "eboulis_b"])[rng.integers(0, 2, len(p))], np.c_[p, z[:, 0] - .012], rng.uniform(0, 360, len(p)), large, np.ones(len(p)), m, np.zeros(len(p)))


# ================================================================ contrôle
def bilan_():
    f = RAPPORTS / "talus.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def noter(cle, valeur):
    (RAPPORTS / "talus.json").write_text(json.dumps(bilan_() | {cle: valeur}, indent=1, ensure_ascii=False), encoding="utf-8")


def controler():
    """Relit ce qui est écrit : altitude contre le sol affiché, objets sur la chaussée ou dans un mur, créneaux qui restent."""
    sol, rue = Sol(), lire_chaussee()
    modeles_, t = D.lire("talus")
    noms = np.array([x.split("SM_")[-1].removeprefix("talus_") for x, _ in modeles_])[t["modele"]]
    p, z = en_metres(t), t["z"] / 100
    ecart = z - sol(p)
    r = {}
    tapis_ = np.char.startswith(noms, "liane") | np.char.startswith(noms, "wedelia")
    litiere_ = np.char.startswith(noms, "litiere")
    r["pied_au_dessus_du_sol_de_plus_de_5_cm"] = int((ecart[~tapis_ & ~litiere_] > .05).sum())
    r["tapis_au_dessus_du_sol_de_plus_de_15_cm"] = int((ecart[tapis_] > .15).sum())
    r["enfonces_de_plus_de_25_cm"] = int((ecart < -.25).sum())
    shapely.prepare(rue)
    dans = np.flatnonzero(~litiere_)
    dans = dans[shapely.contains_xy(rue, *p[dans].T)]
    g = np.load(LIGNES)["rigole"]
    if len(dans) and len(g):
        i = cKDTree(g[:, :2]).query(p[dans])[1]
        derriere = ((p[dans] - g[i, :2]) * g[i, 2:4]).sum(1)
        r["derriere_une_rigole_en_deca_du_contour"] = int((derriere > .35).sum())
        dans = dans[derriere <= .35]
    r["sur_la_chaussee_hors_feuilles_mortes"] = len(dans)
    murs, bati, marches = genes_de_bord()
    r["pied_dans_un_batiment"] = int(len(np.unique(bati.query(shapely.points(p), predicate="intersects")[0])))
    r["pied_sur_une_marche"] = int(len(np.unique(marches.query(shapely.points(p), predicate="intersects")[0])))
    # Créneaux : de combien la hauteur du bord s'écarte de la droite entre ses deux voisins, à 50 cm de part et d'autre. À 25 cm hors du contour : le sol seul, puis l'accotement
    a = np.load(LIGNES)["accotement"]
    suite = np.hypot(*np.diff(a[:, :2], axis=0).T) < .8
    suite = suite[1:] & suite[:-1]
    for nom, h in (("avant", sol(a[:, :2] + a[:, 2:4] * .25)), ("apres", a[:, 4])):
        d = np.abs(h[1:-1] - (h[2:] + h[:-2]) / 2)[suite]
        r[f"cassures_du_bord_{nom}_cm_9_sur_10_et_99_sur_100"] = [round(float(100 * np.nanpercentile(d, k)), 1) for k in (90, 99)]
        r[f"cassures_de_plus_de_10_cm_{nom}"] = int((d > .10).sum())
    s = sol(a[:, :2])
    r["accotement_sous_le_sol_de_plus_de_6_cm_au_contour"] = int((a[:, 4] < s - .06).sum())
    noter("controle", r)
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    for etape in sys.argv[1:] or ["modeles", "bords", "poser", "controler"]:
        globals()[etape]()
