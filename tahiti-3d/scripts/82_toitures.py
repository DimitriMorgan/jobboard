"""Équipements des toits plats : climatiseurs, caissons, édicules.

Mesuré au laser de 2015 : la place, le sens, la longueur, la largeur et la hauteur de chaque bloc qui dépasse du toit modelé.
Déduit : ce que c'est. Jusqu'à 2,4 m de côté et 1,9 m de haut, un groupe de climatisation ; au-delà, un édicule maçonné. Un bloc compte s'il est
d'aplomb, à dessus plat, sur un toit presque horizontal que le laser voit propre tout autour : ni feuillage, ni bord de toit, ni pan incliné.
Sorties : produits/gltf/habillage/SM_toitures_*.glb, produits/gltf/habillage_toitures.json, docs/rapports/toitures.json
Usage : python scripts/82_toitures.py
"""
import importlib
import json
from concurrent.futures import ProcessPoolExecutor

import laspy
import numba
import numpy as np
import shapely
from scipy import ndimage as ndi

from commun import CARRE, CARRE_X0, CARRE_Y0, PRODUITS, RAPPORTS, TRAVAIL
from maillage import lire_glb

R = importlib.import_module("78_rues")
M = importlib.import_module("80_monuments")
PAS, BLOC = .25, 512
DEPASSE, TROP = .45, 3.6        # m au-dessus du toit modelé
ACIER, SOMBRE, BETON, CHAPE = (150, 150, 146, 255), (26, 27, 28, 255), (150, 146, 136, 255), (165, 162, 152, 255)


@numba.njit(cache=True)
def poser_toits(z, t):
    """Altitude du toit modelé le plus haut, maille par maille. t : n triangles x 3 sommets x (colonne, ligne, altitude), en mètres."""
    n = z.shape[0]
    for k in range(len(t)):
        a, b, c = t[k]
        d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(d) < 1e-6:
            continue
        i0, i1 = max(int(min(a[0], b[0], c[0]) / PAS), 0), min(int(max(a[0], b[0], c[0]) / PAS) + 1, n)
        j0, j1 = max(int(min(a[1], b[1], c[1]) / PAS), 0), min(int(max(a[1], b[1], c[1]) / PAS) + 1, n)
        for j in range(j0, j1):
            for i in range(i0, i1):
                x, y = (i + .5) * PAS, (j + .5) * PAS
                u = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / d
                v = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / d
                if u >= -1e-3 and v >= -1e-3 and u + v <= 1.001:
                    z[j, i] = max(z[j, i], a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2]))


def blocs(carre):
    """Blocs d'un carré de 512 m : est, nord, sens, longueur, largeur, altitude du pied, hauteur."""
    x0, y1, tuiles, nuages = carre
    n = int(BLOC / PAS)
    toit, haut = np.full((n, n), -99., "f4"), np.full((n, n), -99., "f4")
    for t in tuiles:
        if abs(t["est"] - x0 - BLOC / 2) < BLOC / 2 + 160 and abs(t["nord"] - y1 + BLOC / 2) < BLOC / 2 + 160:
            q = lire_glb(PRODUITS / "gltf" / t["fichier"]) + np.array([t["est"], t["nord"], 0])
            poser_toits(toit, np.stack([q[..., 0] - x0, y1 - q[..., 1], q[..., 2]], -1))
    for f, (a, b, c, d) in nuages:
        if a < x0 + BLOC and c > x0 and b < y1 and d > y1 - BLOC:
            l = laspy.read(f)
            k = np.asarray(l.classification) == 6
            i, j = ((np.asarray(l.x)[k] - x0) / PAS).astype(int), ((y1 - np.asarray(l.y)[k]) / PAS).astype(int)
            s = (i >= 0) & (j >= 0) & (i < n) & (j < n)
            np.maximum.at(haut, (j[s], i[s]), np.asarray(l.z)[k][s])
    haut = np.where(haut < -50, ndi.maximum_filter(haut, 3), haut)            # mailles sans point : la voisine la plus haute
    plat = ndi.maximum_filter(toit, 5) - ndi.minimum_filter(toit, 5) < .30
    d = haut - toit
    propre = (np.abs(d) < .25) & (haut > -50)
    m = ndi.binary_opening((d > DEPASSE) & (d < TROP) & plat & (haut > -50), np.ones((2, 2)))
    e, nb = ndi.label(m)
    r = []
    for k, s in enumerate(ndi.find_objects(e), 1):
        q = e[s] == k
        aire = q.sum() * PAS ** 2
        if not .5 < aire < 40:
            continue
        ij = np.argwhere(q) + (s[0].start, s[1].start)
        g = tuple(slice(max(x.start - 5, 0), x.stop + 5) for x in s)
        dedans = e[g] == k
        autour = ndi.binary_dilation(dedans, iterations=5) & ~ndi.binary_dilation(dedans, iterations=2)
        if propre[g][autour].mean() < .75:
            continue
        p = np.c_[(ij[:, 1] + .5) * PAS, (ij[:, 0] + .5) * PAS]
        c = shapely.get_coordinates(shapely.minimum_rotated_rectangle(shapely.MultiPoint(p).buffer(PAS / 2, cap_style="square")))
        if len(c) < 5:
            continue
        a, b = c[1] - c[0], c[2] - c[1]
        L, l = np.hypot(*a), np.hypot(*b)
        if L < l:
            a, L, l = b, l, L
        v = d[s][q]
        if l < .55 or aire < .58 * L * l or L > 6 * l or np.percentile(v, 85) - np.percentile(v, 25) > .45:
            continue
        x, y = c[:4].mean(0)
        r.append((x0 + x, y1 - y, np.arctan2(-a[1], a[0]), L, l, float(np.median(toit[s][q])), float(np.percentile(v, 70))))
    return r


def groupe(r, L, l, z, h):
    """Groupe de climatisation : caisson sur pieds, ouïes en lames sur les longs côtés, trappe, un ou deux ventilateurs sous leur grille."""
    for s in (-1, 1):                                         # deux longerons sous le caisson
        c = M.carre(s * (L / 2 - .12), 0, .05, l / 2)
        r.fut(c, c, z - .05, z + .12, SOMBRE, False)
    c = M.carre(0, 0, L / 2, l / 2)
    r.fut(c, c, z + .12, z + h, ACIER)
    c = M.carre(0, 0, L / 2 + .012, l / 2 + .012)             # rebord du capot
    r.fut(c, c, z + h - .05, z + h + .006, ACIER)
    bas, haut = z + .20, z + h - .12
    n = max(int((haut - bas) / .075), 2)
    for t in (-1, 1):
        y = lambda e: t * (l / 2 + e)
        q = [(-L / 2 + .07, y(.010), bas), (L / 2 - .07, y(.010), bas), (L / 2 - .07, y(.010), haut), (-L / 2 + .07, y(.010), haut)]
        r.face(q if t < 0 else q[::-1], SOMBRE)
        for i in range(n):                                    # lames penchées vers le bas
            v = bas + (i + .25) * (haut - bas) / n
            q = [(-L / 2 + .07, y(.030), v), (L / 2 - .07, y(.030), v), (L / 2 - .07, y(.014), v + .035), (-L / 2 + .07, y(.014), v + .035)]
            r.face(q if t < 0 else q[::-1], ACIER)
    k = 2 if L > 1.7 * l else 1
    a = np.arange(16) * np.pi / 8
    for i in range(k):
        x, rayon = (i - (k - 1) / 2) * L / k, .40 * min(l, L / k)
        p = lambda q, b, w: (x + q * rayon * np.cos(b), q * rayon * np.sin(b), z + h + w)
        r.face([p(1, b, .018) for b in a], (13, 14, 15, 255))
        for b, c in zip(a, np.roll(a, -1)):                   # viroles, puis trois cercles de grille
            r.face([p(1.12, b, .006), p(1.12, c, .006), p(1.0, c, .06), p(1.0, b, .06)], ACIER)
            r.face([p(1.0, b, .06), p(1.0, c, .06), p(.94, c, .018), p(.94, b, .018)], (70, 71, 70, 255))
            for q in (.26, .52, .78):
                r.face([p(q + .03, b, .045), p(q + .03, c, .045), p(q - .03, c, .045), p(q - .03, b, .045)], (88, 89, 88, 255))
        for b in a[::4]:
            u, v = np.array([np.cos(b), np.sin(b)]), np.array([-np.sin(b), np.cos(b)]) * .012
            r.face([(x + e[0], e[1], z + h + .047) for e in (-v, u * rayon - v, u * rayon + v, v)], (88, 89, 88, 255))


def edicule(r, L, l, z, h):
    """Édicule maçonné : murs, dalle débordante, une porte."""
    c = M.carre(0, 0, L / 2 - .06, l / 2 - .06)
    r.fut(c, c, z - .1, z + h - .14, BETON, False)
    c = M.carre(0, 0, L / 2 + .04, l / 2 + .04)
    r.fut(c, c, z + h - .14, z + h, CHAPE)
    if h > 1.95:
        t = -(l / 2 - .06) - .012
        r.face([(-.42, t, z + .05), (.42, t, z + .05), (.42, t, z + 1.95), (-.42, t, z + 1.95)], (62, 66, 68, 255))


def main():
    tuiles = json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"]
    nuages = []
    for f in (TRAVAIL / "toits_points").glob("*.laz"):
        with laspy.open(f) as h:
            nuages.append((f, (*h.header.mins[:2], *h.header.maxs[:2])))
    with ProcessPoolExecutor(4) as equipe:
        carres = [(CARRE_X0 + x, CARRE_Y0 + y + BLOC, tuiles, nuages) for x in range(0, CARRE, BLOC) for y in range(0, CARRE, BLOC)]
        tout = [b for r in equipe.map(blocs, carres) for b in r]
    tas, n = R.Tas("toitures"), {"groupes": 0, "edicules": 0}
    for e, nord, sens, L, l, z, h in tout:
        r = M.Repere(tas, e, nord, (np.cos(sens), np.sin(sens)))
        petit = L < 2.4 and h < 1.9
        n["groupes" if petit else "edicules"] += 1
        (groupe if petit else edicule)(r, L, l, z, h)
    t = np.array(tout)
    bilan = n | {"longueur_m_centiles_10_50_90": np.percentile(t[:, 3], [10, 50, 90]).round(2).tolist(),
                 "hauteur_m_centiles_10_50_90": np.percentile(t[:, 6], [10, 50, 90]).round(2).tolist(), "triangles": int(tas.ecrire())}
    (RAPPORTS / "toitures.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    np.save(TRAVAIL / "toitures.npy", t)
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
