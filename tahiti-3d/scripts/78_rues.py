"""Rues et limites de terrain au net : lignes blanches, passages piétons, bordures, murs, clôtures, haies, piscines, pontons, quais,
enrochements et lignes des terrains de sport.

Mesuré : la place des lignes et des passages (brillance du laser 2015), des bords de chaussée, murs, clôtures et haies (BD carto),
et la hauteur des murs quand le laser les a touchés. Déduit : la largeur des traits, la hauteur des autres murs, leur aspect.
Sorties : produits/gltf/habillage/*.glb (une tuile de 512 m par fichier), produits/gltf/habillage_{rues,murs}.json,
          produits/modeles/clotures/*.glb, Donnees/instances_limites.bin, docs/rapports/rues.json
Usage : python scripts/78_rues.py [rues] [murs]       une à deux minutes, 6 Go de mémoire
"""
import importlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, RAPPORTS
from maillage import Sol, ecrire_glb, vers_gltf

S = importlib.import_module("36_sol")
P = importlib.import_module("76_planter")
TUILE = 512
PAS = .5
TRAIT = .12                     # m : largeur d'une ligne de chaussée en ville
BANDE, VIDE = .50, .60          # passage piéton : bandes de 50 cm, espacées de 50 à 80 cm par la règle française
SOULEVE = .012                  # m au-dessus du goudron ; la matière rapproche en plus les lignes de l'œil avec la distance
BORDURE_L, BORDURE_H = .15, .07
MURS = [((.62, .59, .53), 5), ((.55, .50, .41), 3), ((.36, .35, .33), 4), ((.66, .65, .62), 4), ((.52, .43, .28), 1), ((.42, .27, .20), 1), ((.36, .42, .33), 1)]
HAUTEUR = {"MUR": 1.8, "CLOTURE": 1.6, "HAIE": 1.7}       # faute de mesure
PANNEAU = 2.0


def lire(grille, e, n, ordre=1):
    return ndi.map_coordinates(grille, [(CARRE_Y0 + CARRE - n) / S.PAS - .5, (e - CARRE_X0) / S.PAS - .5], order=ordre, mode="constant")


def normales(p):
    t = np.gradient(p, axis=0)
    t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
    return t, np.c_[-t[:, 1], t[:, 0]]


def points(ligne, pas):
    return shapely.get_coordinates(shapely.line_interpolate_point(ligne, np.linspace(0, ligne.length, max(2, int(np.ceil(ligne.length / pas)) + 1))))


# ---------- peinture

def troncons():
    """Axe redécoupé tous les 50 cm : classe, points, largeur à gauche et à droite, et la peinture lue en travers."""
    t = np.load(S.SORTIE / "troncons.npz")
    peinture = np.load(S.SORTIE / "peinture.npy")
    d = 0
    for classe, f in zip(t["classe"], t["fin"]):
        q, d = t["points"][d:f], f
        if classe == "PIETON" or len(q) < 4:
            continue
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(q[:, :2], axis=0).T))]
        x = np.arange(0, s[-1], PAS)
        if len(x) < 6 or not S.CARRE_BOITE.buffer(-20).covers(shapely.LineString(q[:, :2])):
            continue
        p, g, r = np.c_[np.interp(x, s, q[:, 0]), np.interp(x, s, q[:, 1])], np.interp(x, s, q[:, 2]), np.interp(x, s, q[:, 3])
        _, n = normales(p)
        o = np.arange(-r.max() + .3, g.max() - .3, .25)
        b = lire(peinture, p[:, :1] + n[:, :1] * o, p[:, 1:] + n[:, 1:] * o)
        b[(o < -r[:, None] + .3) | (o > g[:, None] - .3)] = 0
        yield str(classe), p, n, g, r, o, b


def passages(liste):
    """Un passage : de la peinture sur presque toute la largeur, et sur 2 à 6 m de long."""
    r = []
    for classe, p, n, g, d, o, b in liste:
        large = g + d
        f = ndi.uniform_filter1d(b.sum(1) * .25 / np.maximum(large - .6, 1), 5)
        etale = (ndi.uniform_filter(b, (5, 3)) > .18).sum(1) * .25 / np.maximum(large - .6, 1)
        note = np.where((f > .19) & (etale > .58) & (large > 4), f, 0)
        while note.max() > 0:
            i = int(note.argmax())
            a = i
            while a > 0 and i - a < 6 and note[a - 1] > .5 * note[i]:
                a -= 1
            z = i
            while z < len(note) - 1 and z - i < 6 and note[z + 1] > .5 * note[i]:
                z += 1
            m = (a + z) // 2
            t = np.array([n[m, 1], -n[m, 0]])
            r.append((*p[m], *t, g[m], d[m], float(np.clip((z - a + 1) * PAS, 2.5, 4.)), f[i]))
            note[max(0, i - 12):i + 13] = 0
    r = np.array(sorted(r, key=lambda x: -x[-1]))
    garde = []
    for x in r:                 # deux tronçons se recouvrent au carrefour : le plus net l'emporte
        if all(np.hypot(*(x[:2] - y[:2])) > 5 for y in garde):
            garde.append(x)
    return np.array(garde)


def lignes(liste, zebres):
    """Traits le long de la rue : là où la peinture s'aligne à distance constante de l'axe, trait par trait."""
    arbre = shapely.STRtree(shapely.points(zebres[:, :2]))
    r = []
    for classe, p, n, g, d, o, b in liste:
        if (g + d).mean() < 5 or len(p) < 24:
            continue
        pres = np.zeros(len(p), bool)
        pres[np.unique(arbre.query(shapely.points(p), predicate="dwithin", distance=4.)[0])] = True
        b = np.where(pres[:, None], 0, b)
        m = ndi.uniform_filter1d(b, 81, axis=0, mode="nearest")                              # moyenne sur 40 m
        fond = np.median(m, axis=1, keepdims=True)
        pic = (m > .07) & (m > 2.2 * fond + .02) & (m == ndi.maximum_filter1d(m, 5, axis=1))
        lab, k = ndi.label(pic, np.ones((3, 3)))
        for i, fenetre in enumerate(ndi.find_objects(lab), 1):
            u, w = np.nonzero(lab[fenetre] == i)
            u, w = u + fenetre[0].start, w + fenetre[1].start
            if np.ptp(u) < 30:
                continue
            s = np.arange(u.min(), u.max() + 1)
            place = ndi.gaussian_filter1d(np.interp(s, *[np.array(v) for v in zip(*sorted({a: o[c] for a, c in zip(u, w)}.items()))]), 6)
            q = p[s] + n[s] * place[:, None]
            j = np.clip(np.round((place - o[0]) / .25).astype(int), 1, len(o) - 2)
            v = ndi.uniform_filter1d(np.max([b[s, j - 1], b[s, j], b[s, j + 1]], 0), 3)
            on = ndi.binary_opening(ndi.binary_closing(v > .22, iterations=1), iterations=1)
            l2, k2 = ndi.label(on)
            for a, z in ((x[0].start, x[0].stop) for x in ndi.find_objects(l2)):
                if z - a >= 3:
                    r.append(q[a:z])
    return r


# ---------- géométrie

class Tas:
    """Morceaux rangés par tuile et par matière, écrits à la fin."""
    def __init__(self, nom):
        self.nom, self.d = nom, {}

    def ajouter(self, nom, xyz, tri, nor, uv, rvba):
        c = np.floor((xyz[:, :2].mean(0) - (CARRE_X0, CARRE_Y0)) / TUILE).astype(int)
        self.d.setdefault((int(c[0]), int(c[1])), {}).setdefault(nom, []).append((xyz, tri, nor, uv, np.broadcast_to(np.array(rvba, "u1"), (len(xyz), 4))))

    def ecrire(self):
        liste = []
        for (i, j), matieres in sorted(self.d.items()):
            c = np.array([CARRE_X0 + (i + .5) * TUILE, CARRE_Y0 + (j + .5) * TUILE, 0])
            parts = []
            for nom, l in sorted(matieres.items()):
                debut = np.cumsum([0] + [len(x[0]) for x in l[:-1]])
                parts.append({"nom": nom, "sommets": vers_gltf(np.concatenate([x[0] for x in l]) - c), "normales": vers_gltf(np.concatenate([x[2] for x in l])),
                              "triangles": np.concatenate([x[1] + k for x, k in zip(l, debut)]), "uv": np.concatenate([x[3] for x in l]),
                              "couleurs": np.concatenate([x[4] for x in l])})
            f = f"habillage/SM_{self.nom}_{i}_{j}.glb"
            ecrire_glb(PRODUITS / "gltf" / f, parts)
            liste.append({"fichier": f, "est": float(c[0]), "nord": float(c[1]), "triangles": int(sum(len(p["triangles"]) for p in parts)),
                          "position_unreal_cm": [100 * (c[0] - ORIGINE[0]), 100 * (ORIGINE[1] - c[1]), 0]})
        for f in (PRODUITS / "gltf" / "habillage").glob(f"SM_{self.nom}_*.glb"):         # tuiles d'un calcul précédent
            if f"habillage/{f.name}" not in {x["fichier"] for x in liste}:
                f.unlink()
        (PRODUITS / "gltf" / f"habillage_{self.nom}.json").write_text(json.dumps({"tuiles": liste}, indent=1), encoding="utf-8")
        return sum(x["triangles"] for x in liste)


def ruban(tas, nom, bords, hauts, nor, u, v, rvba):
    """Bande continue entre deux lignes de points. bords : deux tableaux n x 2 ; hauts : deux altitudes ; nor : normale (3) ou (n x 3)."""
    k = len(bords[0])
    xyz = np.concatenate([np.c_[bords[0], hauts[0]], np.c_[bords[1], hauts[1]]])
    i = np.arange(k - 1)
    tri = np.concatenate([np.c_[i, i + 1, i + k], np.c_[i + 1, i + k + 1, i + k]])
    nor = np.tile(nor, (k, 1)) if np.ndim(nor) == 1 else nor
    a = xyz[tri[0]]
    if np.dot(np.cross(a[1] - a[0], a[2] - a[0]), nor[0]) < 0:
        tri = tri[:, ::-1]
    tas.ajouter(nom, xyz, tri, np.concatenate([nor, nor]), np.concatenate([np.c_[u, np.broadcast_to(v[0], k)], np.c_[u, np.broadcast_to(v[1], k)]]), rvba)


def longueurs(p):
    return np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]


def couper(p, pas=60):
    """Longues lignes en morceaux : chacun va dans sa tuile."""
    for a in range(0, len(p) - 1, pas):
        yield p[a:a + pas + 1]


HAUT = np.array([0., 0., 1.])


def peindre(tas, sol, zebres, traits):
    for x, y, tx, ty, g, d, l, _ in zebres:
        t, n = np.array([tx, ty]), np.array([-ty, tx])
        k = int((g + d - .6 + VIDE) / (BANDE + VIDE))
        for o in (np.arange(k) - (k - 1) / 2) * (BANDE + VIDE) + (g - d) / 2:
            c = np.array([x, y]) + n * o + t * np.linspace(-l / 2, l / 2, 5)[:, None]
            b = [c + n * BANDE / 2, c - n * BANDE / 2]
            ruban(tas, "Marquage", b, [sol(q) + SOULEVE for q in b], HAUT, np.linspace(0, l, 5), (0, BANDE), (255, 255, 255, 255))
    for q in traits:
        for p in couper(q):
            _, n = normales(p)
            b = [p + n * TRAIT / 2, p - n * TRAIT / 2]
            ruban(tas, "Marquage", b, [sol(x) + SOULEVE for x in b], HAUT, longueurs(p), (0, TRAIT), (255, 255, 255, 255))


def chaussee():
    """Contour de toutes les chaussées réunies, et la partie qui porte une bordure : les rues, pas les chemins de colline."""
    t = np.load(S.SORTIE / "troncons.npz")
    tout, rues, d = [], [], 0
    for classe, f in zip(t["classe"], t["fin"]):
        q, d = t["points"][d:f], f
        _, n = normales(q[:, :2])
        G, D = q[:, :2] + q[:, 2:3] * n, q[:, :2] - q[:, 3:4] * n
        z = shapely.Polygon(np.concatenate([G, D[::-1]]))
        if not z.is_valid:                  # virage serré : le bord se recoupe, on réunit maille par maille
            z = shapely.union_all(shapely.make_valid(shapely.polygons(np.stack([G[:-1], G[1:], D[1:], D[:-1]], 1))))
        z = shapely.simplify(z, .04)
        if classe != "PIETON":
            tout.append(z)
        if classe in ("PRIMAIRE", "SECONDAIRE", "TERTIAIRE", "EXPRESS") or (classe == "RESIDENTIEL" and (q[:, 2] + q[:, 3]).mean() > 6):
            rues.append(z)
    u = shapely.union_all(tout).buffer(1.2, quad_segs=4).buffer(-1.2, quad_segs=4)         # coins de carrefour arrondis
    return u, shapely.union_all(rues).buffer(.4)


def border(tas, sol, contour, rues, zebres):
    """Bordures peintes en jaune de part et d'autre des passages piétons, comme sur les photos : déduit."""
    pres = cKDTree(zebres[:, :2])
    trait = shapely.intersection(shapely.intersection(shapely.simplify(contour, .05).boundary, rues), S.CARRE_BOITE.buffer(-1))      # au-delà, pas de sol précis
    total = 0
    for l in shapely.get_parts(shapely.line_merge(shapely.multilinestrings([x for x in shapely.get_parts(trait) if x.geom_type == "LineString"]))):
        if l.length < 1.5:
            continue
        total += l.length
        for p in couper(points(l, 1.5)):
            _, n = normales(p)
            if contour.contains(shapely.Point(p[len(p) // 2] + n[len(p) // 2] * .3)):
                n = -n                      # vers le trottoir
            u = longueurs(p)
            b = p + n * BORDURE_L
            z0, z1 = sol(p), sol(b)
            h = np.maximum(z0, z1) + BORDURE_H
            n3 = np.c_[n, np.zeros(len(n))]
            loin = pres.query(p)[0]
            jaune = (loin > 6.5) & (loin < 13)
            c = np.tile(np.where(jaune[:, None], (150, 98, 14, 255), (150, 147, 140, 255)), (2, 1))
            ruban(tas, "Bordure", [p, p], [z0 - .05, h], -n3, u, (-.05, BORDURE_H), c)
            ruban(tas, "Bordure", [p, b], [h, h], HAUT, u, (0, BORDURE_L), c)
            ruban(tas, "Bordure", [b, b], [z1 - .05, h], n3, u, (-.05, BORDURE_H), (150, 147, 140, 255))
    return total


# ---------- murs, clôtures, haies

def hauteurs(p, laser, genre):
    """Hauteur au-dessus du sol lue par le laser le long de la ligne, si assez de points l'ont touchée. Un arbre qui dépasse
    fausserait la moyenne : on prend le tiers bas des hauteurs plausibles."""
    v = lire(laser, p[:, 0], p[:, 1], 0)
    k = v[(v > .5) & (v < 3.)]
    if len(k) >= 4 and len(k) > .35 * len(v):
        return float(np.clip(np.percentile(k, 35), .8, 2.6)), True
    return HAUTEUR[genre], False


def mur(tas, sol, p, h, rvb, epais=.16, chape=True):
    """Mur plein, de niveau par paliers de 2 à 3 m comme une maçonnerie, posé 20 cm sous le sol."""
    _, n = normales(p)
    u = longueurs(p)
    g, d = p + n * epais / 2, p - n * epais / 2
    zg, zd = sol(g), sol(d)
    bas, haut = np.minimum(zg, zd) - .2, np.maximum(zg, zd) + h
    c = (*(np.array(rvb) * 255).round().astype(int), 255)
    n3 = np.c_[n, np.zeros(len(n))]
    for b, m in ((g, n3), (d, -n3)):
        ruban(tas, "Muret", [b, b], [bas, haut], m, u, (np.zeros(len(u)), haut - bas), c)
    if chape:
        g2, d2 = p + n * (epais / 2 + .03), p - n * (epais / 2 + .03)
        ruban(tas, "Muret", [g2, g2], [haut, haut + .05], n3, u, (0, .05), (140, 137, 130, 255))
        ruban(tas, "Muret", [d2, d2], [haut, haut + .05], -n3, u, (0, .05), (140, 137, 130, 255))
        haut = haut + .05
        g, d = g2, d2
    ruban(tas, "Muret", [g, d], [haut, haut], HAUT, u, (0, epais), (140, 137, 130, 255) if chape else c)
    for i, s in ((0, -1), (-1, 1)):
        a = np.array([[*g[i], bas[i]], [*d[i], bas[i]], [*d[i], haut[i]], [*g[i], haut[i]]])
        t = np.array([n[i, 1], -n[i, 0], 0]) * s
        tri = np.array([[0, 1, 2], [0, 2, 3]])
        if np.dot(np.cross(a[1] - a[0], a[2] - a[0]), t) < 0:
            tri = tri[:, ::-1]
        tas.ajouter("Muret", a, tri, np.tile(t, (4, 1)), np.array([[0, 0], [epais, 0], [epais, haut[i] - bas[i]], [0, haut[i] - bas[i]]]), c)


def soutenement(tas, sol, p):
    """Le relief donne le haut et le bas : le mur remplit la marche."""
    _, n = normales(p)
    z = np.array([sol(p + n * o) for o in (-1.2, -.6, .6, 1.2)])
    bas, haut = z.min(0) - .3, z.max(0) + .12
    if np.median(haut - bas) < .9:
        return False
    u = longueurs(p)
    n3 = np.c_[n, np.zeros(len(n))]
    c = (112, 108, 100, 255)
    g, d = p + n * .15, p - n * .15
    ruban(tas, "Muret", [g, g], [bas, haut], n3, u, (np.zeros(len(u)), haut - bas), c)
    ruban(tas, "Muret", [d, d], [bas, haut], -n3, u, (np.zeros(len(u)), haut - bas), c)
    ruban(tas, "Muret", [g, d], [haut, haut], HAUT, u, (0, .3), c)
    return True


def plateau(tas, nom, forme, z, rvba, bas=None, matiere_flanc=None):
    """Surface plane au contour donné. bas : altitude du pied des flancs, s'il y en a."""
    for p in shapely.get_parts(forme):
        if p.geom_type != "Polygon" or p.area < .5:
            continue
        t = shapely.get_coordinates(shapely.get_parts(shapely.constrained_delaunay_triangles(p))).reshape(-1, 4, 2)[:, :3]
        s = np.c_[t.reshape(-1, 2), np.full(len(t) * 3, z)]
        f = np.arange(len(s)).reshape(-1, 3)
        a = t[:, 1] - t[:, 0]
        b = t[:, 2] - t[:, 0]
        f = np.where((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0] < 0)[:, None], f[:, ::-1], f)
        tas.ajouter(nom, s, f, np.tile(HAUT, (len(s), 1)), s[:, :2] - s[0, :2], rvba)
        if bas is None:
            continue
        for r in [p.exterior, *p.interiors]:
            c = shapely.get_coordinates(r)
            for a, b in zip(c[:-1], c[1:]):
                L = np.hypot(*(b - a))
                if L < .02:
                    continue
                n = np.array([b[1] - a[1], a[0] - b[0], 0]) / L
                if p.contains(shapely.Point((a + b) / 2 + n[:2] * .02)):
                    n = -n
                q = np.array([a, b])
                ruban(tas, matiere_flanc or nom, [q, q], [np.full(2, bas), np.full(2, z)], n, np.array([0, L]), (0, z - bas), rvba)


def surfaces(tas, sol):
    """Piscines (catégorie 2 de la BD carto : les deux piscines municipales y sont nommées) et pontons."""
    g = S.couche("constructions_surfaciques")
    bati = S.lire("bati")
    n = {"piscines": 0, "pontons": 0, "pontons_hauteur_laser": 0}
    dessus = S.relief() + np.nan_to_num(np.array(S.lire("hauteur")))
    for categorie, genre, f in zip(g.categorie, g.sous_categorie, g.geometry):
        if not S.CARRE_BOITE.buffer(-5).contains(f):
            continue
        if categorie == 2:
            c = f.representative_point()
            if bati[int((CARRE_Y0 + CARRE - c.y) / S.PAS), int((c.x - CARRE_X0) / S.PAS)]:
                continue                    # sous un toit
            z = sol(np.concatenate([shapely.get_coordinates(f.buffer(.4)), [[c.x, c.y]]]))
            haut = float(np.percentile(z, 70)) + .10
            plateau(tas, "Muret", f.buffer(.45, join_style="mitre").difference(f), haut, (165, 160, 148, 255), float(z.min()) - .3)
            plateau(tas, "Piscine", f, haut - .12, (255, 255, 255, 255))
            n["piscines"] += 1
        elif genre == "PONTON":
            p = shapely.get_coordinates(shapely.segmentize(f.buffer(-.4), 1.)) if not f.buffer(-.4).is_empty else shapely.get_coordinates(f)
            z = lire(dessus, p[:, 0], p[:, 1], 0)
            z = z[(z > .3) & (z < 3.5)]
            vu = len(z) > .3 * len(p)
            haut = float(np.median(z)) if vu else 1.2
            plateau(tas, "Muret", f, haut, (128, 120, 106, 255), haut - .55)
            n["pontons"] += 1
            n["pontons_hauteur_laser"] += int(vu)
    return n


def bords(l, z, pas):
    """Le long d'une ligne : points, direction du côté bas, et niveau de chaque côté, lu dans le relief à 2, 3 et 4 m."""
    p = points(l, pas)
    _, n = normales(p)
    cote = [np.median([lire(z, *(p + s * d * n).T) for d in (2, 3, 4)], 0) for s in (1, -1)]
    n = n * np.where(cote[0] < cote[1], 1, -1)[:, None]
    return p, n, np.maximum(*cote), np.minimum(*cote)


def rive(l, z, pas):
    """Le vrai bord le long d'un tracé, qui passe parfois 4 m à côté : la marche vue dans le relief, cherchée jusqu'à 8 m de chaque côté.
    Rend les points du tracé, la direction de l'eau, la distance au bord, l'altitude de la terre, celle de l'eau, et la largeur du talus
    (5 m quand la terre derrière n'est pas plate)."""
    p, o = points(l, pas), np.arange(-8, 8.1, .5)
    _, n = normales(p)
    q = lire(z, p[:, :1] + n[:, :1] * o, p[:, 1:] + n[:, 1:] * o)
    if np.median(q[:, o < 0].min(1)) < np.median(q[:, o > 0].min(1)):
        n, q = -n, q[:, ::-1]
    haut = np.percentile(q[:, o <= 0], 75, axis=1)
    noye, sec = q < np.minimum(haut - .8, .3)[:, None], q > haut[:, None] - .4
    noye[:, o < -4] = False
    i = noye.argmax(1)
    d = np.where(noye.any(1), o[i], np.nan)
    talus = np.array([(q[k, i[k]:] < -.7).argmax() + (i[k] - np.flatnonzero(sec[k, :i[k] + 1]).max(initial=0)) for k in range(len(p))]) * .5
    bas = np.array([q[k, i[k]:i[k] + 5].min() for k in range(len(p))])
    plat = np.abs(np.median(q[:, (o >= -7) & (o <= -3)], 1) - haut) < .6            # un terre-plein, pas une digue étroite
    return p, n, d, haut, np.where(np.isnan(d), 9, bas), np.where(plat, talus, 5)


def quais(tas):
    """Mur et couronnement de béton, là où le relief montre la terre d'un côté et l'eau de l'autre, au bord d'un quai tracé dans la BD carto."""
    g, z, total = S.couche("constructions_lineaires"), S.relief(), 0
    traces = [(l, True) for l in shapely.get_parts(shapely.line_merge(shapely.union_all(shapely.force_2d(g[g.sous_categorie == "QUAI"].geometry.values))))]
    # Ailleurs sur le rivage, une marche franche est un quai qui n'a pas été saisi comme tel
    cote = shapely.intersection(shapely.union_all(shapely.force_2d(S.couche("rivage").geometry.values)), S.CARRE_BOITE.buffer(-10))
    cote = shapely.difference(cote, shapely.buffer(shapely.union_all([l for l, _ in traces]), 9))
    traces += [(l, False) for l in shapely.get_parts(shapely.line_merge(cote))]
    beton, vieux, algue, dalle = (92, 89, 82, 255), (74, 71, 64, 255), (30, 33, 25, 255), (60, 58, 53, 255)
    for l, saisi in traces:
        if l.length < 6 or not S.CARRE_BOITE.buffer(-9).contains(l):
            continue
        p, n, d, haut, bas, talus = rive(l, z, 1.)
        seuil = .3 if saisi else .7
        bon = np.isfinite(d) & (haut > seuil) & (haut < 6) & (bas < -seuil) & (talus <= (9 if saisi else 3))
        lab, _ = ndi.label(ndi.binary_opening(ndi.binary_closing(bon, iterations=4), iterations=3))
        for a, b in ((x[0].start, x[0].stop) for x in ndi.find_objects(lab)):
            k = np.arange(a, b)
            if bon[k].mean() < .6 or len(k) < 6:
                continue
            f = np.interp(k, k[bon[k]], d[k][bon[k]])
            f = ndi.gaussian_filter1d(ndi.percentile_filter(f, 80, 13, mode="nearest"), 4, mode="nearest") + .15       # au large des ébréchures du relief
            bord = p[k] + n[k] * f[:, None]
            _, m = normales(bord)
            m = m * np.sign((m * n[k]).sum(1).mean())
            h = ndi.gaussian_filter1d(ndi.median_filter(haut[k], 15, mode="nearest"), 3, mode="nearest") + .06
            o = np.arange(.5, 7.1, .5)                       # derrière le mur : le niveau du quai, et jusqu'où le terrain s'y creuse
            derriere = lire(z, bord[:, :1] - m[:, :1] * o, bord[:, 1:] - m[:, 1:] * o)
            pave = np.minimum(ndi.gaussian_filter1d(ndi.median_filter(np.median(derriere[:, 5:], 1), 15, mode="nearest"), 4, mode="nearest") + .03, h - .12)
            creux = derriere < pave[:, None] - .06
            creux[:, 9:] = False
            large = np.where(creux.any(1), o[len(o) - 1 - creux[:, ::-1].argmax(1)], .5) + .5
            large = ndi.gaussian_filter1d(ndi.maximum_filter1d(large, 25, mode="nearest"), 8, mode="nearest")
            for i in range(0, len(k) - 1, 60):
                s = slice(i, i + 61)
                q, w, y, sol_, v = bord[s], m[s], h[s], pave[s], np.clip(ndi.minimum_filter1d(bas[k], 5)[s], -5, -.6) - .4
                if len(q) < 2:
                    continue
                u, n3 = longueurs(q), np.c_[w, np.zeros(len(w))]
                nez, face, dos, fond = q + w * .16, q + w * .08, q - w * .42, q - w * np.maximum(large[s], .8)[:, None]
                total += u[-1]
                un = np.ones(len(q))
                ruban(tas, "Muret", [dos, nez], [y, y], HAUT, u, (1., 1.6), beton)
                ruban(tas, "Muret", [fond, dos], [sol_, sol_], HAUT, u, (1., 5.6), dalle)
                ruban(tas, "Muret", [nez, nez], [y - .30, y], n3, u, (1., 1.3), beton)
                ruban(tas, "Muret", [face, nez], [y - .30, y - .30], -HAUT, u, (1., 1.1), beton)
                ruban(tas, "Muret", [face, face], [.3 * un, y - .30], n3, u, (un, 1. + y), vieux)
                ruban(tas, "Muret", [face, face], [v, .3 * un], n3, u, (un, 1. - v), algue)
                ruban(tas, "Muret", [dos, dos], [sol_ - .1, y], -n3, u, (1., 1.3), beton)
    return total


def rochers(sol, rng):
    """Blocs posés sur la pente des enrochements. Leur tracé est relevé ; chaque bloc est tiré au sort."""
    g, z, r = S.couche("constructions_lineaires"), S.relief(), []
    for l in shapely.get_parts(g[g.sous_categorie == "ENROCHEMENT"].geometry.values):
        if l.length < 3 or not S.CARRE_BOITE.buffer(-8).contains(l):
            continue
        p, n, haut, bas = bords(l, z, .85)
        for rang in range(5):
            k = (haut - bas > .5) & (rang * .85 < np.clip((haut - bas) * 1.7, .9, 4.4))
            if k.any():
                q = p[k] + n[k] * (rang * .85 + rng.uniform(-.3, .3, k.sum()))[:, None] + rng.uniform(-.25, .25, (k.sum(), 2))
                r.append(np.c_[q, sol(q)])
    r = np.concatenate(r)
    return r[np.isfinite(r).all(1) & (r[:, 2] > -2.2)]


def terrains(tas, sol):
    """Lignes réglementaires des terrains de sport, centrées sur l'emprise relevée. Le tracé peint sur place n'est pas connu."""
    g, n = S.couche("constructions_surfaciques"), 0
    cercle = lambda x, r, a=0, b=2 * np.pi: np.c_[x + r * np.cos(np.linspace(a, b, 40)), r * np.sin(np.linspace(a, b, 40))]
    boite = lambda x0, x1, y: np.array([(x0, -y), (x1, -y), (x1, y), (x0, y), (x0, -y)])
    for genre, f in zip(g.sous_categorie, g.geometry):
        if genre not in ("TERRAIN_FOOT", "TERRAIN_TENNIS", "PLATEAU_MULTI_SPORT") or not S.CARRE_BOITE.buffer(-5).contains(f):
            continue
        r = shapely.get_coordinates(shapely.minimum_rotated_rectangle(f))[:4]
        if np.hypot(*(r[1] - r[0])) < np.hypot(*(r[2] - r[1])):
            r = np.roll(r, -1, 0)
        L, l = np.hypot(*(r[1] - r[0])), np.hypot(*(r[2] - r[1]))
        u = (r[1] - r[0]) / L
        v, c = np.array([-u[1], u[0]]), r.mean(0)
        if genre == "TERRAIN_FOOT" and l > 40:
            a, b, e = min(L * .93, 105) / 2, min(l * .93, 68) / 2, .12
            t = [boite(-a, a, b), np.array([(0, -b), (0, b)]), cercle(0, 9.15)]
            for s in (1, -1):
                t += [boite(s * a, s * (a - 16.5), min(20.16, b - 2)), boite(s * a, s * (a - 5.5), 9.16)]
        elif genre == "TERRAIN_TENNIS" and 9 < l < 13 and L > 21:
            e = .06
            t = [boite(-11.885, 11.885, 5.485), np.array([(-6.4, 0), (6.4, 0)])] + [np.array([(-11.885, y), (11.885, y)]) for y in (-4.115, 4.115)]
            t += [np.array([(x, -4.115), (x, 4.115)]) for x in (-6.4, 6.4)]
        elif L > 18 and L < 70:
            a, b, e = L / 2 - .4, l / 2 - .4, .06
            t = [boite(-a, a, b), np.array([(0, -b), (0, b)]), cercle(0, min(1.8, b / 2))] + [boite(s * a, s * (a - 5.8), 2.45) for s in (1, -1)]
        else:
            continue
        n += 1
        for q in t:
            q = np.concatenate([np.linspace(x, y, max(2, int(np.hypot(*(y - x)) / 3) + 1))[:-1] for x, y in zip(q[:-1], q[1:])] + [q[-1:]])
            for x, y in zip(q[:-1], q[1:]):                 # coins francs : un morceau par côté
                if np.hypot(*(y - x)) < 1e-6:
                    continue
                w = np.array([x, y])
                w = c + w[:, :1] * u + w[:, 1:] * v
                _, m = normales(w)
                b = [w + m * e / 2, w - m * e / 2]
                ruban(tas, "Marquage", b, [sol(k) + SOULEVE for k in b], HAUT, longueurs(w), (0, e), (255, 255, 255, 255))
    return n


def roche(graine):
    """Bloc de basalte : une boule taillée par quelques plans, un mètre de large."""
    rng = np.random.default_rng(graine)
    i, j = np.meshgrid(np.linspace(0, np.pi, 15), np.linspace(0, 2 * np.pi, 25), indexing="ij")
    d = np.stack([np.sin(i) * np.cos(j), np.sin(i) * np.sin(j), np.cos(i)], -1)
    a = rng.normal(size=(16, 3))
    a /= np.linalg.norm(a, axis=1)[:, None]
    r = np.min(rng.uniform(.36, .52, 16) / np.maximum(d @ a.T, .25), -1)[..., None]
    s = d * np.minimum(r, .62) * (1, .85, .72)
    q = np.stack([s[:-1, :-1], s[1:, :-1], s[1:, 1:], s[:-1, 1:]], 2).reshape(-1, 4, 3)
    f = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    n = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])
    k = np.linalg.norm(n, axis=1) > 1e-7
    f, n = f[k], n[k] / np.linalg.norm(n[k], axis=1)[:, None]
    c = np.clip(np.array([92, 87, 78]) * rng.uniform(.8, 1.12, (len(f), 1)), 0, 255).round()
    return {"nom": "Sombre", "sommets": vers_gltf(f.reshape(-1, 3)), "triangles": np.arange(3 * len(f)).reshape(-1, 3), "normales": vers_gltf(np.repeat(n, 3, 0)),
            "uv": np.zeros((3 * len(f), 2)), "couleurs": np.repeat(np.c_[c, np.full(len(f), 255)], 3, 0).astype("u1")}


def barre(a, b, l, e=None):
    """Barreau à quatre faces, du point a au point b."""
    a, b = np.array(a, "f8"), np.array(b, "f8")
    t = (b - a) / np.linalg.norm(b - a)
    x = np.cross(t, [0, 0, 1.]) if abs(t[2]) < .9 else np.array([1., 0, 0])
    x /= np.linalg.norm(x)
    y = np.cross(t, x)
    s, tri, nor = [], [], []
    for u, w, lu in ((x, y, l), (y, x, e or l), (-x, y, l), (-y, x, e or l)):
        autre = (e or l) if lu == l else l
        q = [a + u * lu / 2 - w * autre / 2, a + u * lu / 2 + w * autre / 2, b + u * lu / 2 + w * autre / 2, b + u * lu / 2 - w * autre / 2]
        k = len(s)
        f = [(k, k + 1, k + 2), (k, k + 2, k + 3)]
        if np.dot(np.cross(q[1] - q[0], q[2] - q[0]), u) < 0:
            f = [c[::-1] for c in f]
        s += q
        tri += f
        nor += [u] * 4
    return np.array(s), np.array(tri), np.array(nor)


def panneaux():
    """Trois clôtures de 2 m de long et 1 m de haut, étirées à la hauteur voulue : grillage, barreaux, tôle."""
    L = PANNEAU
    fil = [barre((-L / 2, 0, 0), (-L / 2, 0, 1.03), .05), barre((-L / 2, 0, .98), (L / 2, 0, .98), .025), barre((-L / 2, 0, .04), (L / 2, 0, .04), .012)]
    pas = .07
    for x in np.arange(-L / 2 - 1, L / 2, pas):
        for s in (1, -1):
            a, b = np.array([x * s, 0, .04]), np.array([(x + .94) * s, 0, .98])
            t0, t1 = 0., 1.
            for lim in (-L / 2, L / 2):     # coupe au bord du panneau
                t = (lim - a[0]) / (b[0] - a[0])
                if 0 < t < 1:
                    t0, t1 = (t, t1) if (a[0] < -L / 2 or a[0] > L / 2) and abs(lim - a[0]) < abs(lim - b[0]) + 2 and not -L / 2 <= a[0] <= L / 2 else (t0, t)
            q0, q1 = a + (b - a) * t0, a + (b - a) * t1
            if np.linalg.norm(q1 - q0) > .03 and max(abs(q0[0]), abs(q1[0])) <= L / 2 + 1e-6:
                fil.append(barre(q0, q1, .004))
    fer = [barre((-L / 2, 0, 0), (-L / 2, 0, 1.03), .06)] + [barre((-L / 2, 0, z), (L / 2, 0, z), .035, .02) for z in (.08, .90)]
    fer += [barre((x, 0, .03), (x, 0, 1.), .016) for x in np.arange(-L / 2 + .11, L / 2, .11)]
    tole = [barre((-L / 2, 0, 0), (-L / 2, 0, 1.), .05)]
    x = np.linspace(-L / 2, L / 2, 161)
    y = .012 * np.sin(x / .076 * 2 * np.pi)
    n = np.c_[-np.gradient(y, x), np.ones(len(x)), np.zeros(len(x))]
    n /= np.linalg.norm(n, axis=1)[:, None]
    k, i = len(x), np.arange(len(x) - 1)
    for s in (1, -1):
        v = np.concatenate([np.c_[x, y + s * .001, np.zeros(k)], np.c_[x, y + s * .001, np.ones(k)]])
        f = np.concatenate([np.c_[i, i + k, i + 1], np.c_[i + 1, i + k, i + k + 1]])
        tole.append((v, f if s > 0 else f[:, ::-1], np.concatenate([n, n]) * s))
    d = PRODUITS / "modeles" / "clotures"
    for nom, l, c in (("grillage", fil, (150, 155, 150)), ("barreaux", fer, (255, 255, 255)), ("tole", tole, (255, 255, 255))):
        debut = np.cumsum([0] + [len(m[0]) for m in l[:-1]])
        s = np.concatenate([m[0] for m in l])
        ecrire_glb(d / f"{nom}.glb", [{"nom": "Metal" if nom == "grillage" else "Peinture", "sommets": vers_gltf(s), "triangles": np.concatenate([m[1] + k for m, k in zip(l, debut)]),
                                       "normales": vers_gltf(np.concatenate([m[2] for m in l])), "uv": np.zeros((len(s), 2)),
                                       "couleurs": np.tile(np.array([*c, 255], "u1"), (len(s), 1))}])


def limites(tas, sol):
    for k, nom in enumerate("abc"):
        ecrire_glb(PRODUITS / "modeles" / "clotures" / f"rocher_{nom}.glb", [roche(k)])
    rng = np.random.default_rng(78)
    laser = np.nan_to_num(np.array(S.lire("hauteur")))
    laser = ndi.maximum_filter(np.where(laser < 3, laser, 0), 3)
    g = S.couche("constructions_lineaires")
    noms = ["clotures/SM_grillage", "clotures/SM_barreaux", "clotures/SM_tole", "Arbres/SM_haie_rouge", "Arbres/SM_haie_rose", "Arbres/SM_haie_verte",
            "clotures/SM_rocher_a", "clotures/SM_rocher_b", "clotures/SM_rocher_c"]
    table, km, mesure, poids = [], {}, {}, np.array([p for _, p in MURS], "f8")
    for genre in ("MUR", "CLOTURE", "HAIE", "MUR_SOUTENEMENT"):
        for l in shapely.get_parts(g[g.sous_categorie == genre].geometry.values):
            if l.length < 1.5 or not S.CARRE_BOITE.contains(l):
                continue
            km[genre] = km.get(genre, 0) + l.length / 1000
            if genre == "MUR_SOUTENEMENT":
                for p in couper(points(l, 1.)):
                    soutenement(tas, sol, p)
                continue
            h, vu = hauteurs(points(l, .5), laser, genre)
            mesure[genre] = mesure.get(genre, 0) + vu * l.length / 1000
            rvb = MURS[rng.choice(len(MURS), p=poids / poids.sum())][0]
            if genre == "MUR":
                for p in couper(points(l, 1.5)):
                    mur(tas, sol, p, h, rvb)
                continue
            if genre == "HAIE":
                p = points(l, .95)
                k = np.where(rng.uniform(size=len(p)) < .12, rng.integers(3, 5, len(p)), 5)          # surtout des haies taillées, quelques pieds fleuris
                if rng.uniform() < .16:
                    k[:] = rng.integers(3, 5)
                z = sol(p) - .05
                table += [(m, *q, a, rng.uniform(0, 360), rng.uniform(.75, 1.), h / {3: 1.6, 4: 2.3, 5: 1.7}[m] * rng.uniform(.9, 1.1), rng.uniform()) for m, q, a in zip(k, p, z)]
                continue
            m = int(rng.choice(3, p=[.5, .32, .18]))
            pied = .0 if m == 2 else float(rng.choice([0, .4, .6], p=[.4, .35, .25]))      # soubassement maçonné
            pied = min(pied, h - .7)
            if pied > .2:
                for p in couper(points(l, 1.5)):
                    mur(tas, sol, p, pied, rvb, chape=False)
            else:
                pied = 0
            teinte = rng.uniform()
            c = shapely.get_coordinates(l)
            for a, b in zip(c[:-1], c[1:]):             # panneaux droits entre deux sommets
                L = np.hypot(*(b - a))
                if L < .3:
                    continue
                n = max(1, round(L / PANNEAU))
                q = a + (b - a) * ((np.arange(n) + .5) / n)[:, None]
                demi = (b - a) / n / 2
                z = np.maximum(sol(q - demi), sol(q + demi)) + pied - .03
                lacet = -np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0]))
                table += [(m, *x, y, lacet, L / n / PANNEAU, h - pied, teinte) for x, y in zip(q, z)]
    blocs = rochers(sol, rng)
    k = len(blocs)
    taille = rng.uniform(.8, 1.7, k)
    a = np.concatenate([np.array(table, "f8"), np.c_[rng.integers(6, 9, k), blocs[:, :2], blocs[:, 2] + .12 * taille, rng.uniform(0, 360, k), taille, taille * rng.uniform(.75, 1.1, k),
                                                     rng.uniform(size=k)]])
    t = np.zeros(len(a), P.T_INSTANCE)
    t["modele"] = a[:, 0]
    t["x"], t["y"], t["z"] = 100 * (a[:, 1] - ORIGINE[0]), 100 * (ORIGINE[1] - a[:, 2]), 100 * a[:, 3]
    for i, c in enumerate(("lacet", "large", "haut", "teinte"), 4):
        t[c] = a[:, i]
    assert np.isfinite(a).all(), "objet hors du relief"
    P.ecrire_instances("limites", [(n, 900. if n.startswith("clotures") else 0.) for n in noms], t)
    return {"km": {k: round(v, 1) for k, v in km.items()}, "km_hauteur_laser": {k: round(v, 1) for k, v in mesure.items()}, "objets": len(t), "blocs_d_enrochement": k}


def rues():
    sol, tas = Sol(), Tas("rues")
    liste = list(troncons())
    zebres = passages(liste)
    traits = lignes(liste, zebres)
    np.save(S.SORTIE / "passages.npy", zebres)
    peindre(tas, sol, zebres, traits)
    sport = terrains(tas, sol)
    contour, rues = chaussee()
    shapely.prepare(contour)
    (S.SORTIE / "chaussee.wkb").write_bytes(contour.wkb)
    return {"passages_pietons": len(zebres), "terrains_de_sport": sport, "traits_km": round(float(sum(longueurs(q)[-1] for q in traits)) / 1000, 1),
            "bordures_km": round(border(tas, sol, contour, rues, zebres) / 1000, 1), "triangles_rues": tas.ecrire()}


def murs():
    panneaux()
    tas = Tas("murs")
    sol = Sol()
    return {**limites(tas, sol), **surfaces(tas, sol), "quais_km": round(quais(tas) / 1000, 1), "triangles_murs": tas.ecrire()}


def main():
    f = RAPPORTS / "rues.json"
    bilan = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    parts = [globals()[x] for x in sys.argv[1:]] or [rues, murs]
    with ProcessPoolExecutor(len(parts)) as ex:
        for r in [ex.submit(p) for p in parts]:
            bilan |= r.result()
    f.write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
