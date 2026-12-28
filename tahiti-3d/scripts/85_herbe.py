"""Brins d'herbe autour de la caméra : modèles de touffes, et champ qui dit à l'application où l'herbe pousse. Tout est déduit.

L'emplacement suit le masque d'herbe de 70_sol_textures.py, rien d'autre : là où le sol affiché n'est pas de l'herbe, aucun brin.
La hauteur et la densité sont une règle : pelouse tondue sur le plat, herbe rase sur les terre-pleins, plus haute sur les versants.
1. touffes()   : quatre nappes de brins -> produits/modeles/herbe/*.glb, et herbe.json pour l'import (ue/herbe.py)
2. champ()     : densité, hauteur et altitude, par maille de 1 m -> unreal/Content/Donnees/herbe.bin, lu par TahitiHerbe.cpp. Format : ecrire()
3. controler() : altitude contre le terrain affiché, brins sur la chaussée. Seulement à l'écran
Usage : python scripts/85_herbe.py [touffes] [champ] [controler]     (rien : tout)
"""
import importlib
import json
import struct
import sys
import zlib

import numpy as np
import shapely
from PIL import Image
from scipy import ndimage as ndi

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, PROJET_UE
from maillage import Sol, ecrire_glb

S = importlib.import_module("36_sol")
Image.MAX_IMAGE_PIXELS = None
SORTIE = PRODUITS / "modeles" / "herbe"
CHAMP = PROJET_UE / "Content" / "Donnees" / "herbe.bin"
COTE = 16                               # mailles de 1 m par case du fichier
RAIDE = .80                             # pente au-delà de laquelle la matière du sol passe à la roche
VERSANT = .25                           # au-delà, personne ne tond : même seuil que 76_planter.py
PELOUSE, RASE, FRICHE = 6.5, 4.5, 24.   # cm : hauteur moyenne des brins

# Nappes, de la plus proche à la plus lointaine. portee : les brins rapetissent jusqu'à disparaître à cette distance (m). case : côté des paquets posés
# d'un coup (m). pas : entre deux touffes (m). de, a : hauteurs du champ servies par la nappe (cm). large : rayon de la touffe (m).
NAPPES = [
    dict(nom="pelouse_a", portee=10., case=5., pas=.50, de=0, a=14, large=.42, brins=270, haut=6.2, brin=(.0030, .0062), rangs=3, feuilles=10),
    dict(nom="pelouse_b", portee=20., case=5., pas=.50, de=0, a=14, large=.42, brins=270, haut=6.2, brin=(.0036, .0075), rangs=3, feuilles=16),
    dict(nom="pelouse_loin", portee=42., case=12., pas=.60, de=0, a=14, large=.52, brins=230, haut=6.0, brin=(.0055, .0095), rangs=2, feuilles=8),
    dict(nom="friche", portee=42., case=12., pas=.60, de=14, a=128, large=.45, brins=110, haut=24., brin=(.0050, .0095), rangs=3, feuilles=8),
]


# ---------- touffes

def lame(rng, pied, cap, longueur, largeur, dresse, couche, rangs):
    """Brin en ruban, qui sort dressé puis retombe. Rend sommets (est, nord, haut), normales, (travers, long) et triangles."""
    t = np.linspace(0, 1, rangs + 1)
    pente = np.radians(dresse + (couche - dresse) * t ** 1.4)
    pas = longueur / rangs
    milieu = (pente[1:] + pente[:-1]) / 2
    s, z = np.r_[0, np.cumsum(np.cos(milieu)) * pas], np.r_[0, np.cumsum(np.sin(milieu)) * pas]
    vrille = cap + np.cumsum(np.r_[0, rng.normal(0, .16, rangs)])
    avant = np.c_[np.cos(vrille), np.sin(vrille)]
    axe = np.r_[[[0., 0.]], np.cumsum(avant[1:] * np.diff(s)[:, None], 0)]
    cote = np.c_[-np.sin(vrille + rng.normal(0, .25)), np.cos(vrille)]
    w = largeur * np.array([.62, 1., .84, .5][:rangs] + [0]) / 2            # un seul sommet à la pointe
    P, N, U, haut = [], [], [], np.array([0, 0, 1.])
    for i in range(rangs + 1):
        c = np.array([pied[0] + axe[i, 0], pied[1] + axe[i, 1], z[i]])
        plat = np.array([-np.sin(pente[i]) * avant[i, 0], -np.sin(pente[i]) * avant[i, 1], np.cos(pente[i])])
        for k in ((-1, 1) if i < rangs else (0,)):
            P.append(c + np.r_[cote[i], .10] * k * w[i])
            # Éclairé surtout comme le sol, sinon la pelouse change de clarté là où les brins s'arrêtent ; le reste donne du modelé
            n = .62 * haut + .38 * plat + .22 * k * np.r_[cote[i], 0]
            N.append(n / np.linalg.norm(n))
            U.append((.5 + .5 * k, t[i]))
    T = [(2 * i + a, 2 * i + b, 2 * i + c) for i in range(rangs - 1) for a, b, c in ((0, 1, 3), (0, 3, 2))] + [(2 * rangs - 2, 2 * rangs - 1, 2 * rangs)]
    return np.array(P), np.array(N), np.array(U), np.array(T)


def feuille(rng, pied, haut):
    """Trèfle ou desmodium des pelouses tropicales : trois folioles presque à plat, juste sous les pointes."""
    P, N, U, T = [], [], [], []
    a0, l = rng.uniform(0, 2 * np.pi), rng.uniform(.010, .017)
    for k in range(3):
        a = a0 + k * 2.09 + rng.normal(0, .15)
        d, c = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        b = len(P)
        for u, v, z in ((0, 0, 0), (.38, -.5, .10), (.38, .5, .10), (.85, -.40, .12), (.85, .40, .12), (1.05, 0, .02)):
            P.append(np.r_[pied + d * u * l + c * v * l * .85, haut + z * l])
            n = np.r_[c * v * .35, 1.]
            N.append(n / np.linalg.norm(n))
            U.append((v + .5, 1.))
        T += [(b, b + 1, b + 2), (b + 1, b + 3, b + 2), (b + 2, b + 3, b + 4), (b + 3, b + 5, b + 4)]
    return np.array(P), np.array(N), np.array(U), np.array(T)


def touffe(n, graine):
    """Une nappe ronde de petits pieds, plus serrés au centre : posées l'une sur l'autre, elles couvrent sans raccord visible.
    Sommets : rouge = teinte du brin, vert = ouverture (0 au pied), bleu = nature (0 brin, 85 sec, 168 feuille large), alpha = rang du brin, qui dit
    lequel disparaît d'abord quand l'herbe s'éclaircit. UV 0 : travers, long. UV 1 : le pied du brin, en cm, repère d'Unreal ; le même nombre pour tous
    ses sommets, sinon un millimètre d'écart sur le bord d'une pelouse ouvre une haute herbe en éventail."""
    rng = np.random.default_rng(graine)
    tas = []
    reste = n["brins"]
    friche = n["haut"] > 12
    while reste > 0:
        r, a = n["large"] * np.sqrt(rng.uniform()) * rng.uniform(.75, 1), rng.uniform(0, 2 * np.pi)
        centre = r * np.array([np.cos(a), np.sin(a)])
        k = min(reste, int(rng.integers(2, 6)))
        reste -= k
        penche, cap = rng.uniform(0, 2 * np.pi), rng.uniform(0, 2 * np.pi)
        for i in range(k):
            c = cap + i * 2.4 + rng.normal(0, .35)
            pied = centre + rng.uniform(.003, .030) * np.array([np.cos(c), np.sin(c)])
            l = n["haut"] / 100 * rng.uniform(.70, 1.70)
            dresse = rng.uniform(58, 86)
            couche = rng.uniform(-22, 38) + 12 * np.cos(c - penche)
            tas.append((*lame(rng, pied, c, l, rng.uniform(*n["brin"]), dresse, couche, n["rangs"]), pied, 85 if rng.uniform() < (.13 if friche else .07) else 0))
    for _ in range(n["feuilles"]):
        r, a = n["large"] * np.sqrt(rng.uniform()), rng.uniform(0, 2 * np.pi)
        pied = r * np.array([np.cos(a), np.sin(a)])
        tas.append((*feuille(rng, pied, n["haut"] / 100 * rng.uniform(.35, .75)), pied, 168))
    P, N, U, T, C, R, d = [], [], [], [], [], [], 0
    z_max = max(x[0][:, 2].max() for x in tas)
    for p, nn, u, t, pied, nature in tas:
        z = p[:, 2]
        rel = np.tile([pied[0] * 100, -pied[1] * 100], (len(p), 1))                # sud = -nord
        ouvert = np.clip(z / (n["haut"] / 100 * .9), 0, 1) ** .8
        C.append(np.c_[np.full(len(p), rng.integers(0, 256)), ouvert * 255, np.full(len(p), nature), np.full(len(p), rng.integers(0, 256))])
        P.append(p - [0, 0, .004]), N.append(nn), U.append(u), T.append(t + d), R.append(rel)
        d += len(p)
    P, N, R = np.concatenate(P), np.concatenate(N), np.concatenate(R)
    gltf = lambda v: np.c_[v[:, 0], v[:, 2], -v[:, 1]]
    return dict(nom="Brins", sommets=gltf(P), normales=gltf(N), uv=np.concatenate(U), uv1=R,
                couleurs=np.concatenate(C).round().astype("u1"), triangles=np.concatenate(T), couleur=(.05, .08, .03)), z_max


def touffes():
    for i, n in enumerate(NAPPES):
        p, z = touffe(n, 850 + i)
        ecrire_glb(SORTIE / f"{n['nom']}.glb", [p])
        print(f"{n['nom']} : {len(p['triangles'])} triangles, {100 * z:.0f} cm au plus haut, {n['brins'] / n['pas'] ** 2:.0f} brins/m²")
    (SORTIE / "herbe.json").write_text(json.dumps([{k: n[k] for k in ("nom", "portee", "haut")} for n in NAPPES], indent=1), encoding="utf-8")


# ---------- où l'herbe pousse

def marche(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def pousse(m):
    """Part de brins présents, 0 à 1, d'après T_Sol_Masques. Le même calcul que POUSSE dans ue/herbe.py, qui l'applique brin par brin."""
    r, g, a = (m[..., k].astype("f4") / 255 for k in (0, 1, 3))
    bord = (r - .5) * 16
    dehors = 1 - marche(-.45, -.32, bord)
    # 0,14 : un terre-plein, dont l'herbe brûlée ne vaut que 0,22. Le rouge en place certains en pleine rue ; le bord des trottoirs pavés, lui, n'en est pas un
    plein = marche(.08, .13, a) * (1 - marche(.18, .26, a)) * np.maximum(dehors, marche(1.2, 2., bord))
    trottoir = marche(-3.0, -2.4, bord)                                 # près d'une rue, là où le sol montre un peu de goudron, pas d'herbe
    p = marche(.35 + .25 * trottoir, .75 + .17 * trottoir, g) * dehors
    return p * (1 - plein) + .62 * marche(.10, .17, g) * plein


def interdits():
    """Mailles où l'on ne pose rien, quoi que dise le masque : sous un toit, dans l'eau, sur un pont, une dalle, un terrain en dur ou un ponton.
    Les marges : un brin tombe jusqu'à 50 cm du pied de sa touffe."""
    g = S.couche("constructions_surfaciques")
    dur = g.sous_categorie.isin(["DALLE", "PONTON", "TERRAIN_TENNIS", "PLATEAU_MULTI_SPORT", "ESCALIER"]) | (g.categorie == 2)
    formes = [f.buffer(.6) for f in g.geometry[dur]] + [f.buffer(.8) for f in S.couche("surfaces_eau").geometry]
    r = (S.dessiner(formes) > 0) | (np.array(S.lire("bati")) > 0) | (S.relief() < .25)
    f = S.SORTIE / "quais.wkb"
    if f.exists():
        r |= S.dessiner([shapely.from_wkb(f.read_bytes()).buffer(.4)]) > 0
    f = PRODUITS / "unreal" / "abords.npz"                  # allées et tours de maison : 94a_abords.py, donc absents au premier passage de tout.py
    if f.exists():
        d = np.load(f)
        r |= S.dessiner([x.buffer(.15) for k in ("allees", "tours") for x in shapely.get_parts(shapely.from_wkb(d[k].tobytes()))]) > 0
    f = PRODUITS / "unreal" / "ponts.npz"
    if f.exists():
        p = np.zeros(S.N * S.N, bool)
        p[np.load(f)["maille"]] = True
        r |= ndi.binary_dilation(p.reshape(S.N, S.N), np.ones((3, 3)), iterations=3)
    return r


def ecrire(nappes, cases, index, base, densite, hauteur, alt):
    """« THRB », version, taille une fois déplié, puis en zlib : nombre de nappes ; par nappe : chemin sous /Game/Tahiti sur 64 octets, portée, côté des
    paquets, pas, hauteur du modèle, hauteurs servies (de, à), en cm ; coin nord-ouest (X, Y en cm), cases par côté, mailles par case ; index des cases (0 : rien, sinon
    rang + 1), ligne 0 au nord ; par case : altitude de base (cm, f4), densité et hauteur (demi-cm) par maille, altitudes des noeuds au-dessus de la base (cm, u2)."""
    b = struct.pack("<I", len(nappes))
    for n in nappes:
        b += struct.pack("<64s6f", f"Herbe/SM_{n['nom']}".encode("ascii"), n["portee"] * 100, n["case"] * 100, n["pas"] * 100, n["haut"], n["de"], n["a"])
    b += struct.pack("<2f2I", (CARRE_X0 - ORIGINE[0]) * 100, (ORIGINE[1] - CARRE_Y0 - CARRE) * 100, cases, COTE) + index.astype("<u4").tobytes()
    t = np.zeros(len(base), np.dtype([("base", "<f4"), ("d", "u1", COTE * COTE), ("h", "u1", COTE * COTE), ("z", "<u2", (COTE + 1) ** 2), ("zero", "<u2")]))
    t["base"], t["d"], t["h"], t["z"] = base, densite, hauteur, alt
    b += t.tobytes()
    CHAMP.parent.mkdir(parents=True, exist_ok=True)
    CHAMP.write_bytes(struct.pack("<4sII", b"THRB", 1, len(b)) + zlib.compress(b, 7))
    return len(b)


def champ():
    m = np.array(Image.open(PRODUITS / "unreal" / "sol" / "T_Sol_Masques.png"))
    z = S.relief()
    gy, gx = np.gradient(ndi.gaussian_filter(z, 3), S.PAS)
    pente = np.hypot(gx, gy)
    p = pousse(m)
    non = interdits()
    rue = S.dessiner([shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())]) > 0          # coins de carrefour arrondis après coup : le masque les ignore
    non |= ndi.binary_erosion(rue) & (p > .02)
    p[non | (pente > RAIDE)] = 0
    bloc = lambda x, f: f(x.reshape(CARRE, 2, CARRE, 2), axis=(1, 3))
    d = (bloc(p, np.max) > .03) * (1. - bloc(non, np.any))                  # la part de brins, c'est la matière qui la tire du masque
    versant = marche(VERSANT, VERSANT + .15, bloc(ndi.gaussian_filter(pente, 6), np.mean))
    d *= 1 - .45 * versant                                                          # sous la forêt, l'herbe est clairsemée

    # La tondeuse laisse de l'herbe au pied des murs et des troncs ; un terrain de sport est ras
    rng = np.random.default_rng(85)
    grain = ndi.gaussian_filter(rng.standard_normal((CARRE, CARRE), "f4"), 2.5)
    grain /= grain.std()
    h = PELOUSE * (1 + .13 * grain)
    mur = ndi.distance_transform_edt(~bloc(np.array(S.lire("bati")) > 0, np.any)) < 1.6
    h = np.where(mur, h * 1.45, h)
    g = S.couche("constructions_surfaciques")
    sport = bloc(S.dessiner(list(g.geometry[g.sous_categorie == "TERRAIN_FOOT"])), np.max) > 0
    plein = bloc(m[..., 3], np.max)
    rase = sport | ((plein > 30) & (plein < 42))
    h = np.where(rase, RASE * (1 + .08 * grain), h)
    h = np.where((versant > .5) & ~rase, FRICHE * np.clip(1 + .3 * grain, .6, 1.8), h)

    n = CARRE // COTE
    c = lambda x: x.reshape(n, COTE, n, COTE).transpose(0, 2, 1, 3).reshape(n * n, -1)
    dc, hc = (c(np.clip(v, 0, 255).round().astype("u1")) for v in (d * 255, h * 2))
    plein = np.flatnonzero(dc.max(1) > 12)
    index = np.zeros(n * n, "u4")
    index[plein] = np.arange(len(plein)) + 1
    i, j = np.divmod(plein, n)
    k = np.arange(COTE + 1)
    e = CARRE_X0 + (j[:, None, None] * COTE + k[None, None, :]) + np.zeros((1, COTE + 1, 1))
    o = CARRE_Y0 + CARRE - (i[:, None, None] * COTE + k[None, :, None]) + np.zeros((1, 1, COTE + 1))
    q = np.c_[e.ravel(), o.ravel()]
    q = np.clip(q, (CARRE_X0 + .01, CARRE_Y0 + .01), (CARRE_X0 + CARRE - .01, CARRE_Y0 + CARRE - .01))
    a = Sol()(q).reshape(len(plein), -1) * 100
    assert np.isfinite(a).all(), f"{(~np.isfinite(a)).sum()} noeuds sans sol"
    base = a.min(1)
    a = np.minimum((a - base[:, None]).round(), 65535)
    taille = ecrire(NAPPES, n, index, base, dc[plein], hc[plein], a)
    print(f"{len(plein)} cases de {COTE} m, {(d > .05).sum() / 1e4:.0f} ha d'herbe dont {((d > .05) & (h > 14)).sum() / 1e4:.0f} de friche ; "
          f"{CHAMP} : {CHAMP.stat().st_size / 1e6:.1f} Mo, {taille / 1e6:.0f} en mémoire")


# ---------- contrôle

def relire():
    """Le champ, lu comme le fait l'application."""
    b = CHAMP.read_bytes()
    assert b[:4] == b"THRB"
    b = zlib.decompress(b[12:])
    k = struct.unpack_from("<I", b)[0]
    o = 4 + k * 88
    x0, y0, n, c = struct.unpack_from("<2f2I", b, o)
    index = np.frombuffer(b, "<u4", n * n, o + 16)
    t = np.frombuffer(b, np.dtype([("base", "<f4"), ("d", "u1", c * c), ("h", "u1", c * c), ("z", "<u2", (c + 1, c + 1)), ("zero", "<u2")]), -1, o + 16 + 4 * n * n)

    def lire(p):
        """Densité, hauteur (demi-cm) et altitude (m) en chaque point (est, nord)."""
        u, v = (p[:, 0] - ORIGINE[0]) - x0 / 100, (ORIGINE[1] - p[:, 1]) - y0 / 100
        r = index[(v // c).astype(int) * n + (u // c).astype(int)]
        q = t[np.maximum(r, 1) - 1]
        u, v = u % c, v % c
        i, j = v.astype(int), u.astype(int)
        fu, fv, w = u - j, v - i, np.arange(len(p))
        z = ((q["z"][w, i, j] * (1 - fu) + q["z"][w, i, j + 1] * fu) * (1 - fv) + (q["z"][w, i + 1, j] * (1 - fu) + q["z"][w, i + 1, j + 1] * fu) * fv + q["base"]) / 100
        return np.where(r > 0, q["d"][w, i * c + j], 0), q["h"][w, i * c + j], np.where(r > 0, z, np.nan)
    return lire


def controler():
    lire, rng = relire(), np.random.default_rng(3)
    p = np.c_[rng.uniform(CARRE_X0 + 1, CARRE_X0 + CARRE - 1, 400000), rng.uniform(CARRE_Y0 + 1, CARRE_Y0 + CARRE - 1, 400000)]
    d, h, z = lire(p)
    k = d > 12
    e = (z[k] - Sol()(p[k])) * 100
    for nom, c in (("pelouse", h[k] <= 28), ("friche", h[k] > 28)):
        print(f"altitude, {nom}, {c.sum()} points : écart au terrain affiché, centiles 1, 50, 99 : {np.nanpercentile(e[c], [1, 50, 99]).round(1)} cm ; "
              f"plus de 3 cm : {100 * np.nanmean(np.abs(e[c]) > 3):.2f} %")

    # Brin par brin, comme la matière : masque lu au pied, sur des points semés au hasard dans la vraie chaussée et tout au bord
    m = np.array(Image.open(PRODUITS / "unreal" / "sol" / "T_Sol_Masques.png")).astype("f4")
    rue = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    shapely.prepare(rue)
    q = p[shapely.contains_xy(rue, p)]
    dans = S.dessiner([rue]) > 0
    i, j = np.nonzero(dans & ~ndi.binary_erosion(dans, iterations=2))
    w = rng.integers(0, len(i), 400000)
    b = np.c_[CARRE_X0 + (j[w] + rng.uniform(size=len(w))) / 2, CARRE_Y0 + CARRE - (i[w] + rng.uniform(size=len(w))) / 2]
    b = b[shapely.contains_xy(rue, b)]
    for nom, q in (("chaussée", q), ("bord de chaussée, à moins d'un mètre", b)):
        c = [(CARRE_Y0 + CARRE - q[:, 1]) * 2 - .5, (q[:, 0] - CARRE_X0) * 2 - .5]
        v = pousse(np.stack([ndi.map_coordinates(m[..., x], c, order=1, mode="nearest") for x in range(4)], -1))
        k = (v > .02) & (lire(q)[0] > 12)
        fond = shapely.distance(shapely.points(q[k]), rue.boundary) * 100
        print(f"{nom} : {k.sum()} pieds possibles sur {len(q)}" + (f", à {np.percentile(fond, [50, 99, 100]).round(0)} cm du bord (médiane, 99 %, pire)" if k.any() else ""))


if __name__ == "__main__":
    for f in sys.argv[1:] or ("touffes", "champ", "controler"):
        globals()[f]()
