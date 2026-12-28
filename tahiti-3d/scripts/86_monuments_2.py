"""Suite de 80_monuments.py : gare maritime, Assemblée, Présidence et Poste centrale, modelées comme les autres sur les points laser de 2015 et des photos libres regardées à l'œil.

Les volumes (volume_*) remplacent dans 33_batiments.py ceux de la reconstruction automatique ; l'habillage est posé quelques centimètres devant.
Aucun pixel de photo, aucune enseigne, aucune marque. Ce que ni le laser ni une photo ne montre est dit « déduit » dans chaque fonction.
Sorties : celles de 80_monuments.py, qui appelle poser() ; ce fichier ne s'écrit pas seul.
Usage : python scripts/86_monuments_2.py          (écart de chaque toit modelé aux points laser, et nombre de triangles)
"""
import importlib

import mapbox_earcut
import numpy as np
import shapely

M = importlib.import_module("80_monuments")
VITRE, carre, rond = M.VITRE, M.carre, M.rond


# ---------- toits à pentes égales

def demi_plan(p, g):
    """Garde d'un polygone convexe la partie où g[0] s + g[1] t + g[2] >= 0."""
    if len(p) < 3:
        return p[:0]
    v, r = p @ g[:2] + g[2], []
    for i in range(len(p)):
        j = (i + 1) % len(p)
        if v[i] >= -1e-9:
            r.append(p[i])
        if (v[i] > 1e-9 and v[j] < -1e-9) or (v[i] < -1e-9 and v[j] > 1e-9):
            r.append(p[i] + (p[j] - p[i]) * v[i] / (v[i] - v[j]))
    return np.array(r) if len(r) > 2 else p[:0]


def pans(corps, z0, pente, zmax=np.inf):
    """Toit à croupes sur une réunion de rectangles (s0, s1, t0, t1), tous de même égout z0 et de même pente : le plus haut de tous.
    Une cinquième valeur nomme les bords sans croupe, qui entrent dans un autre corps. Rend (polygone, plan z = a s + b t + c)."""
    tous = []
    for s0, s1, t0, t1, *libre in corps:
        cotes = {"s0": (pente, 0., z0 - pente * s0), "s1": (-pente, 0., z0 + pente * s1), "t0": (0., pente, z0 - pente * t0), "t1": (0., -pente, z0 + pente * t1)}
        tous.append((np.array([(s0, t0), (s1, t0), (s1, t1), (s0, t1)], "f8"), [np.array(v) for k, v in cotes.items() if k not in (libre or ("",))[0]]))
    r = []
    for i, (cadre, plans) in enumerate(tous):
        for k, g in enumerate(plans):
            p = cadre
            for j, h in enumerate(plans):
                p = demi_plan(p, h - g) if j != k else p
            if np.isfinite(zmax):
                p = demi_plan(p, np.r_[-g[:2], zmax - g[2]])
            if len(p) < 3:
                continue
            p = shapely.Polygon(p)
            for n, (autre, autres) in enumerate(tous):
                q = autre
                if n != i:
                    for h in autres:                                        # là où l'autre corps passe au-dessus ; à égalité, le premier l'emporte
                        q = demi_plan(q, h - g + (0, 0, 1e-7 if n < i else -1e-7))
                    p = p.difference(shapely.Polygon(q)) if len(q) > 2 else p
            r += [(np.array(shapely.geometry.polygon.orient(x).exterior.coords)[:-1], g) for x in shapely.get_parts(p) if x.area > .01]
    return r


def contour(corps, sortie=0.):
    """Bord de la réunion des rectangles, déporté vers le dehors, tournant à gauche."""
    p = shapely.union_all([shapely.box(a, c, b, d) for a, b, c, d, *_ in corps])
    p = np.array(shapely.geometry.polygon.orient(shapely.simplify(p, .001)).exterior.coords)[:-1]
    a, b = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p
    na, nb = (np.c_[v[:, 1], -v[:, 0]] / np.hypot(*v.T)[:, None] for v in (a, b))
    return p + sortie * (na + nb) / (1 + (na * nb).sum(1))[:, None]


def altitude(p, g):
    return p @ g[:2] + g[2]


def surface(r, p, couleur, matiere="Monument"):
    """Polygone plan quelconque de l'espace, vu du côté où il tourne à gauche."""
    p = np.asarray(p, "f8")
    n = np.cross(p, np.roll(p, -1, 0)).sum(0)
    if np.linalg.norm(n) < 1e-6:
        return
    n /= np.linalg.norm(n)
    u = np.cross([0, 0, 1.], n) if abs(n[2]) < .999 else np.array([1., 0, 0])
    u /= np.linalg.norm(u)
    q = np.c_[p @ u, p @ np.cross(n, u)]
    tri = mapbox_earcut.triangulate_float64(q - q[0], np.array([len(q)], "u4")).reshape(-1, 3).astype("i8")
    if not len(tri):
        return
    v = q[tri]
    aire = (v[:, 1, 0] - v[:, 0, 0]) * (v[:, 2, 1] - v[:, 0, 1]) - (v[:, 1, 1] - v[:, 0, 1]) * (v[:, 2, 0] - v[:, 0, 0])
    tri = np.where((aire < 0)[:, None], tri[:, ::-1], tri)[abs(aire) > 1e-6]
    m = r.monde(p)
    n = np.r_[n[0] * r.a + n[1] * r.b, n[2]]
    r.tas.ajouter("Vitre" if couleur is VITRE else matiere, m, tri, np.tile(n, (len(m), 1)), np.c_[q[:, 0], m[:, 2] if abs(n[2]) < .5 else 1. + q[:, 1] - q[:, 1].min()], couleur)


def bardeaux(r, p, g, couleur, rang=.34, saillie=.035, leve=.04):
    """Pan de toit en rangs qui se recouvrent, comme des bardeaux : le bas de chaque rang dépasse un peu."""
    z = altitude(p, g)
    k = np.floor((z.min() + 1e-6) / rang)
    while k * rang < z.max() - 1e-6:
        bas, haut = k * rang, (k + 1) * rang
        for x in shapely.get_parts(shapely.Polygon(p).intersection(bande(p, g, bas, haut))):
            if x.geom_type == "Polygon" and x.area > 1e-3:
                q = np.array(shapely.geometry.polygon.orient(x).exterior.coords)[:-1]
                h = altitude(q, g)
                surface(r, np.c_[q, h + leve + saillie * (haut - h) / rang], couleur)
        k += 1


def bande(p, g, bas, haut):
    b = np.r_[p.min(0) - 1, p.max(0) + 1]
    b = np.array([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])])
    q = demi_plan(demi_plan(b, np.r_[g[:2], g[2] - bas]), np.r_[-g[:2], haut - g[2]])
    return shapely.Polygon(q) if len(q) > 2 else shapely.Polygon()


def barre(r, a, b, l, e, couleur, matiere="Monument"):
    """Pièce de section l x e de a vers b, posée debout : l en largeur, e en hauteur. Quatre faces, sans les bouts."""
    a, b = np.array(a, "f8"), np.array(b, "f8")
    if np.linalg.norm(b - a) < .02:
        return
    u = (b - a) / np.linalg.norm(b - a)
    n = np.cross([0, 0, 1.], u) if abs(u[2]) < .99 else np.array([1., 0, 0])
    n *= l / 2 / np.linalg.norm(n)
    h = np.cross(u, n)
    h *= e / 2 / np.linalg.norm(h)
    c = [n + h, -n + h, -n - h, n - h]
    for k in range(4):
        x, y = c[k], c[(k + 1) % 4]
        r.face([a + x, a + y, b + y, b + x], couleur, matiere)


def bande_a_onglets(r, ligne, l, e, couleur):
    """Bandeau continu de section l x e le long d'une ligne (s, t, z), à onglets et bouts fermés : posé barre par barre, il s'ouvrait à chaque angle."""
    p = np.asarray(ligne, "f8")
    d = np.diff(p[:, :2], axis=0)
    n = np.c_[-d[:, 1], d[:, 0]] / np.hypot(*d.T)[:, None]
    m = np.concatenate([n[:1], (n[:-1] + n[1:]) / (1 + (n[:-1] * n[1:]).sum(1))[:, None], n[-1:]])
    c = [np.c_[p[:, :2] + x * m * l / 2, p[:, 2] + y * e / 2] for x, y in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
    for i in range(len(d)):
        for k, vers in enumerate(((0, 0, 1.), (*-n[i], 0), (0, 0, -1.), (*n[i], 0))):
            a, b = c[k], c[(k + 1) % 4]
            r.face(oriente([a[i], a[i + 1], b[i + 1], b[i]], vers), couleur)
    for i, vers in ((0, -d[0]), (-1, d[-1])):
        r.face(oriente([x[i] for x in c], (*vers, 0)), couleur)


def boite(r, s0, s1, t0, t1, z0, z1, c, dessous=False, matiere="Monument"):
    q = [(s1, t0), (s1, t1), (s0, t1), (s0, t0)]
    r.fut(q, q, z0, z1, c, True, matiere)
    if dessous:
        r.face([(*p, z0) for p in q[::-1]], c, matiere)


def dessus(p):
    """Remet un pan de toit dans le sens où il regarde le ciel."""
    p = np.asarray(p, "f8")
    return p if np.cross(p, np.roll(p, -1, 0)).sum(0)[2] > 0 else p[::-1]


def garde_corps(r, a, b, z, couleur, h=1.05, pas=1.6, lisses=(.25, .5, .75)):
    """Garde-corps de métal : poteaux, main courante et lisses."""
    a, b = np.array(a, "f8"), np.array(b, "f8")
    n = max(int(round(np.hypot(*(b - a)) / pas)), 1)
    for x in np.linspace(0, 1, n + 1):
        p = a + (b - a) * x
        q = carre(*p, .025, .025)
        r.fut(q, q, z, z + h, couleur, False)
    for k, y in enumerate((*lisses, 1.)):
        barre(r, (*a, z + h * y), (*b, z + h * y), .06 if y == 1 else .025, .05 if y == 1 else .025, couleur)


# ---------- gare maritime : s vers la rade (ouest), t le long du faîte vers le sud ; symétrique, cotes ajustées sur 41 000 points laser
GARE, FAITE_GARE = np.array([227268.653, 8059439.749]), np.array([-.950096, -.311959])        # centre, direction de s
LARGE, LONG_G, BAIE = 11.63, 57.12, 32.98                                    # demi-largeur et demi-longueur de l'égout, axe des ailes ouest
CORPS_G = [(-LARGE, LARGE, -LONG_G, LONG_G), (-19.1, 19.1, -11.59, 11.59), (0., 16.63, BAIE - 9.12, BAIE + 9.12, "s0"), (0., 16.63, -BAIE - 9.12, -BAIE + 9.12, "s0")]
PENTE_G, AUVENT_G = .70, (13.55, .442)                                       # grand toit ; avant-toit : altitude à l'aplomb de l'égout, pente
Z_PONT, Z_ETAGE = 6.5, 10.35                                                 # planchers : le premier au laser, le second d'après une photo calée
BARDEAU, RIVE, BOIS_G, METAL, STORE, OMBRE = (20, 16, 14, 255), (50, 27, 19, 255), (92, 38, 19, 255), (58, 60, 60, 255), (150, 131, 94, 255), (17, 16, 16, 255)
ZINC = (92, 90, 82, 255)


def lucarnes_gare():
    """Petits pignons des ailes : (sens de s, axe t, altitude du faîte, bout du faîte, pied du pignon : s, demi-largeur, z)."""
    return [(1, t, 21.15, 13., 7.55, (11.75, 4.2, 18.2)) for t in (BAIE, -BAIE)] + [(-1, t, 18.2, 12.9, 6.8, (11.5, 4.6, 14.98)) for t in (BAIE, -BAIE)]


def pans_hauts():
    """Second toit, posé sur le premier : deux pans le long du faîte et deux en travers, pentes de 45°, bouts en surplomb. Polygones (s, t, z)."""
    r = []
    for m in (1, -1):
        r.append([(3.95 * m, 49.0 * m, 21.15), (3.95 * m, -49.0 * m, 21.15), (0, -50.9 * m, 25.1), (0, 50.9 * m, 25.1)])
        for k in (1, -1):
            r.append([(11.15 * m, 3.8 * k, 21.2), (3.9 * m, 3.8 * k, 21.2), (0, 0, 25.), (12.6 * m, 0, 25.)])
    return r


def volume_gare():
    """Faces (toit ?, anneaux) : grand toit à croupes, avant-toit, toit haut en croix, pignons des ailes, plancher de la galerie, murs en retrait."""
    r = M.Repere(None, *GARE, FAITE_GARE)
    faces = []

    def ajouter(toit, p):
        faces.append((toit, [r.monde(dessus(p) if toit else p)]))
    for p, g in pans(CORPS_G, 14.8, PENTE_G):
        ajouter(True, np.c_[p, altitude(p, g)])
    z0, m = AUVENT_G
    a, b = contour(CORPS_G, 2.3), contour(CORPS_G, -.75)
    for i in range(len(a)):
        j = (i + 1) % len(a)
        ajouter(True, [(*a[i], z0 - 2.3 * m), (*a[j], z0 - 2.3 * m), (*b[j], z0 + .75 * m), (*b[i], z0 + .75 * m)])
    for p in pans_hauts():
        ajouter(True, p)
    for s, t, z, bout, racine, (sp, l, zp) in lucarnes_gare():
        for k in (1, -1):
            ajouter(True, [(s * bout, t, z), (s * racine, t, z), (s * sp, t + k * l, zp)])
    for s0, s1, t0, t1, z0, z1 in NOYAUX_G:
        c = [(s1, t0), (s1, t1), (s0, t1), (s0, t0)]
        for x, y in zip(c, c[1:] + c[:1]):
            ajouter(False, [(*x, z0), (*y, z0), (*y, z1), (*x, z1)])
    for p in DALLES_G:
        ajouter(False, [(s, t, Z_PONT) for s, t in p])                       # on marche dessus
    return faces


# Murs en retrait. Étages : baie vitrée vue entre les poteaux, de -43 à 43 m ; aux bouts, on voit au travers. Au sol, seule la partie centrale est vue fermée.
NOYAUX_G = [(-10.4, 10.4, -43., 43., Z_PONT, 13.6), (-10., 10., -7.5, 7.5, .4, Z_PONT)]
# Plancher de la galerie : bords vus par le laser sous les avant-toits. À l'est, au centre, il s'arrête au corps : les voitures passent dessous.
DALLES_G = [[(-13.6, -57.5), (12.2, -57.5), (12.2, 57.5), (-13.6, 57.5)], [(12.2, -11.9), (19.7, -11.9), (19.7, 11.9), (12.2, 11.9)]] + \
           [[(12.2, t - 9.4), (17.2, t - 9.4), (17.2, t + 9.4), (12.2, t + 9.4)] for t in (BAIE, -BAIE)]


def ecart_gare():
    r = M.Repere(None, *GARE, FAITE_GARE)
    return M.ecart(volume_gare(), GARE, r.a, lambda s, t, z: (z > 12.3) & (z < 25.35))


def gare(tas):
    """Habillage de la gare maritime. Vues libres de janvier 2025 prises du ferry, une photo calée sur dix angles du toit à 1 m près : poteaux ronds tous les
    7,7 m, stores, baies de l'étage, galerie, pignons à croisillons, chéneau. Déduits : la façade côté ville, copiée sur la rade, les murs du sol et les plafonds."""
    r = M.Repere(tas, *GARE, FAITE_GARE)
    # Bardeaux, arêtiers, noues, chéneau encastré (vu au laser, 40 cm de creux, clair sur les photos)
    for p, g in pans(CORPS_G, 14.8, PENTE_G, 20.95):
        bardeaux(r, p, g, BARDEAU)
        b = bande(p, g, 16.05, 16.27)
        for x in shapely.get_parts(shapely.Polygon(p).intersection(b)):
            q = np.array(shapely.geometry.polygon.orient(x).exterior.coords)[:-1] if x.geom_type == "Polygon" else []
            if len(q):
                surface(r, np.c_[q, altitude(q, g) + .085], ZINC)
    egout = contour(CORPS_G)
    z0, m = AUVENT_G
    pas = np.linspace(-2.3, .75, 7)
    for e0, e1 in zip(pas, pas[1:]):
        a, b = contour(CORPS_G, -e0), contour(CORPS_G, -e1)
        for i in range(len(a)):
            j = (i + 1) % len(a)
            r.face([(*a[i], z0 + m * e0 + .075), (*a[j], z0 + m * e0 + .075), (*b[j], z0 + m * e1 + .04), (*b[i], z0 + m * e1 + .04)], BARDEAU)
    for sortie, z, haut, dedans in ((2.33, z0 - 2.3 * m, .22, z0 + .75 * m), (.05, 14.8, .20, None)):            # rives de bois, puis dessous des avant-toits
        a = contour(CORPS_G, sortie)
        for i in range(len(a)):
            j = (i + 1) % len(a)
            r.face([(*a[i], z - haut + .06), (*a[j], z - haut + .06), (*a[j], z + .06), (*a[i], z + .06)], RIVE)
        b = contour(CORPS_G, -.85)
        for i in range(len(a)):
            j = (i + 1) % len(a)
            r.face([(*a[j], z - haut + .06), (*a[i], z - haut + .06), (*b[i], (dedans or 15.2) - .22), (*b[j], (dedans or 15.2) - .22)], RIVE)
    b = contour(CORPS_G, -.75)                                               # fond entre les deux toits et plafond
    for i in range(len(b)):
        j = (i + 1) % len(b)
        r.face([(*b[i], 13.6), (*b[j], 13.6), (*b[j], 15.3), (*b[i], 15.3)], OMBRE)
    surface(r, np.c_[contour(CORPS_G, -.8), np.full(len(b), 13.64)][::-1], (46, 30, 21, 255))
    for i, c in enumerate(egout):                                            # arêtiers aux angles sortants, noues aux angles rentrants
        u, v = egout[i - 1] - c, egout[(i + 1) % len(egout)] - c
        sortant = M.tourne(-u, v) > 0
        d = (u / np.hypot(*u) + v / np.hypot(*v)) * (1 if sortant else -1)
        l = 8.7 if abs(abs(c[1]) - BAIE) > 10 else 7.9
        barre(r, (*(c + d * .1), 14.8 + .1 * PENTE_G + .08), (*(c + d * l), 14.8 + l * PENTE_G + .08), .26, .10, ZINC if not sortant else (34, 30, 27, 255))
        a, b = c - d * 2.3, c + d * .5
        barre(r, (*a, z0 - 2.3 * m + .10), (*b, z0 + .5 * m + .08), .24, .08, ZINC if not sortant else (34, 30, 27, 255))
    # Toit haut : bardeaux, rives, faîtière de métal, pignons à croisillons
    for p in pans_hauts():
        p = dessus(p)
        n = np.cross(p[1] - p[0], p[2] - p[0])
        g = np.r_[-n[:2] / n[2], p[0, 2] + (n[:2] / n[2]) @ p[0, :2]]
        bardeaux(r, p[:, :2], g, BARDEAU, .42)
        surface(r, (p - (0, 0, .22))[::-1], RIVE)
        x, y = p[np.argsort(p[:, 2])[:2]]
        barre(r, (*x[:2], x[2] - .06), (*y[:2], y[2] - .06), .10, .28, RIVE)
    barre(r, (0, -51.1, 25.28), (0, 51.1, 25.28), .62, .36, (52, 49, 42, 255))
    barre(r, (-12.7, 0, 25.12), (12.7, 0, 25.12), .5, .30, (52, 49, 42, 255))
    for t in (51.1, -51.1):
        surface(r, [(k * .31, t, z) for k, z in (((1, 25.1), (1, 25.46), (-1, 25.46), (-1, 25.1)) if t > 0 else ((-1, 25.1), (-1, 25.46), (1, 25.46), (1, 25.1)))], (52, 49, 42, 255))

    def pignon(place, large, bas, haut, creux, rayons=(45, 90, 135)):
        """Triangle en retrait sous le débord, planches de bois et rayons. place(x, y) -> (s, t) : x en travers, y vers le dehors."""
        def pose(points, y, c):
            q = [(*place(x, y), z) for x, z in points]
            w = r.monde(q)
            dehors = r.monde([(*place(0, 1.), 0)])[0] - r.monde([(*place(0, 0.), 0)])[0]
            r.face(q if np.cross(w[1] - w[0], w[2] - w[1]) @ dehors > 0 else q[::-1], c)
        pose([(-large, bas), (large, bas), (0, haut)], -creux, (24, 14, 10, 255))
        for z in np.arange(bas + .1, haut - .25, .27):                       # lames horizontales
            l, m = (large * (haut - y) / (haut - bas) for y in (z, z + .16))
            pose([(-l, z), (l, z), (m, z + .16), (-m, z + .16)], -creux + .03, (96, 52, 32, 255))
        for a in np.radians(rayons):
            u, v = np.cos(a), np.sin(a)
            l = 1 / (v / (haut - bas) + abs(u) / large) * .97
            e = .08
            pose([(u * .15 + v * e, bas + v * .15 - u * e), (u * l + v * e, bas + v * l - u * e), (u * l - v * e, bas + v * l + u * e), (u * .15 - v * e, bas + v * .15 + u * e)], -creux + .06, (142, 118, 84, 255))
        pose([(-large, bas - .12), (large, bas - .12), (large, bas + .12), (-large, bas + .12)], -creux + .08, (92, 58, 32, 255))
        for k in (1, -1):                                                    # rives rampantes
            pose([(k * (large + .25), bas - .2), (0, haut + .02), (0, haut - .34), (k * (large - .15), bas - .2)], .02, RIVE)
    for m_ in (1, -1):
        pignon(lambda x, y: (m_ * (11.9 + y), x * m_), 3.3, 21.35, 24.85, .15)
        pignon(lambda x, y: (x * -m_, m_ * (49.6 + y)), 3.5, 21.25, 24.9, .15)
    for s, t, z, bout, racine, (sp, l, zp) in lucarnes_gare():
        for k in (1, -1):
            q = dessus([(s * bout, t, z), (s * racine, t, z), (s * sp, t + k * l, zp)])
            surface(r, q + (0, 0, .07), BARDEAU)
            surface(r, (q - (0, 0, .12))[::-1], RIVE)
            barre(r, (s * (bout - .03), t, z - .05), (s * sp, t + k * l, zp - .02), .12, .24, RIVE)
        barre(r, (s * bout, t, z + .10), (s * racine, t, z + .10), .3, .12, (34, 30, 27, 255))
        pignon(lambda x, y: (s * (11.55 + y), t + x * s), 2.6, z - 1.9, z - .12, .0, (30, 60, 90, 120, 150))
    for t in (24.7, -24.65):                                                 # deux édicules carrés près du faîte, au laser
        boite(r, .95, 2.5, t - .85, t + .85, 22.4, 24.58, BARDEAU)
        boite(r, 2.3, 2.54, t - .4, t + .4, 22.5, 24.4, (96, 52, 32, 255))
    # Planchers, plafonds, murs en retrait
    for p in DALLES_G:
        a, b = np.min(p, 0), np.max(p, 0)
        boite(r, a[0], b[0], a[1], b[1], Z_PONT - .45, Z_PONT + .04, (88, 84, 76, 255), True)
        fond = min(b[0], 10.9 if b[0] < 13 else b[0] - 1.6)
        boite(r, max(a[0], -12.2), fond, max(a[1], -56.4), min(b[1], 56.4), Z_ETAGE - .45, Z_ETAGE, (60, 52, 44, 255), True)
    s0, s1, t0, t1, *_ = NOYAUX_G[1]
    boite(r, s0 - .06, s1 + .06, t0 - .06, t1 + .06, .4, Z_PONT - .4, OMBRE)
    s0, s1, t0, t1, *_ = NOYAUX_G[0]
    boite(r, s0 - .05, s1 + .05, t0 - .05, t1 + .05, Z_PONT, 13.6, OMBRE)
    for s, sens in ((s1 + .09, 1), (s0 - .09, -1)):                          # baies vitrées, montants tous les 1,1 m
        for bas, haut in ((Z_PONT + .1, 9.7), (Z_ETAGE + .15, 13.4)):
            q = [(s, t0, bas), (s, t1, bas), (s, t1, haut), (s, t0, haut)]
            r.face(q if sens > 0 else q[::-1], VITRE)
            for t in np.arange(t0, t1 + .1, 1.1):
                q = [(s + .05 * sens, t - .04, bas), (s + .05 * sens, t + .04, bas), (s + .05 * sens, t + .04, haut), (s + .05 * sens, t - .04, haut)]
                r.face(q if sens > 0 else q[::-1], (44, 42, 40, 255))
    for t, sens in ((t1 + .09, 1), (t0 - .09, -1)):
        q = [(s1, t, Z_ETAGE + .15), (s0, t, Z_ETAGE + .15), (s0, t, 13.4), (s1, t, 13.4)]
        r.face(q if sens > 0 else q[::-1], VITRE)

    # Poteaux : trame de 7,7 m lue sur la photo calée, une file au milieu de chaque moitié (deux files vues au travers des bouts)
    def poteau(s, t, creux):
        haut = min(12.32 + .428 * (2.33 + creux), 13.6)                      # sous le rampant de l'avant-toit
        r.fut(rond(s, t, .54, 12), rond(s, t, .47, 12), .4, haut - .9, BOIS_G, False)
        r.fut(rond(s, t, .50, 12), rond(s, t, .56, 12), haut - .9, haut, (40, 26, 19, 255), False)
    trame = [10.1 + 7.7 * k for k in range(7)]
    for k in (1, -1):
        for t in (4.7, 10.1):
            poteau(18.7, k * t, .4)
            poteau(-18.7, k * t, .4)
        for t in (BAIE - 7.7, BAIE, BAIE + 7.7):
            poteau(16.2, k * t, .43)
        for t in trame:
            poteau(11.35, k * t, .28)
            poteau(-12.7, k * t, -1.07)
            for s in (-4.2, 4.2):
                poteau(s, k * t, .75)
    # Galerie : garde-corps au bord des planchers, stores écrus tendus sous le plancher de l'étage
    g = lambda a, b: garde_corps(r, a, b, Z_PONT + .04, METAL)
    bord = [(12.1, -57.4), (12.1, -BAIE - 9.3), (17.1, -BAIE - 9.3), (17.1, -BAIE + 9.3), (12.1, -BAIE + 9.3), (12.1, -11.8), (19.6, -11.8)]
    bord += [(s, -t) for s, t in bord[::-1]] + [(-13.5, 57.4), (-13.5, -57.4), (12.1, -57.4)]
    for a, b in zip(bord, bord[1:]):
        libres = [t for t in (-36.79, 29.17) if a[0] == b[0] == 17.1 and min(a[1], b[1]) < t < max(a[1], b[1])]    # les deux passerelles arrivent là (86b_passerelles.py)
        x = [a[1]] + sorted((t + d for t in libres for d in (-2.3, 2.3)), reverse=a[1] > b[1]) + [b[1]]
        for u, v in zip(x[::2], x[1::2]) if libres else ():
            g((a[0], u), (b[0], v))
        if not libres:
            g(a, b)
    ligne = {t: 11.35 for t in trame} | {t: 16.2 for t in (BAIE - 7.7, BAIE, BAIE + 7.7)}
    for k in (1, -1):
        for s, a, b in [(18.7, 4.7, 10.1), (11.35, 10.1, 17.8), (11.35, 17.8, 25.2), (16.2, BAIE - 7.7, BAIE), (16.2, BAIE, BAIE + 7.7), (11.35, 40.9, 48.6), (11.35, 48.6, 56.3)] + [(-12.7, x, x + 7.7) for x in trame[:-1]] + ([(18.7, -4.7, 4.7)] if k > 0 else []):
            n = 2 if b - a < 8 else 3
            for x, y in zip(np.linspace(a + .6, b - .6, n + 1), np.linspace(a + .6, b - .6, n + 1)[1:]):
                c, d = sorted((k * x, k * y))
                boite(r, s - .04, s + .04, c + .06, d - .06, 8.35, 9.85, STORE)
        # Marquises triangulaires des deux entrées côté ville : contour et altitude au laser
        t = k * BAIE
        q = np.array([(-12.6, t - 2.9), (-12.6, t + 2.9), (-19.2, t)])
        surface(r, np.c_[q, [6.75, 6.75, 6.3]][::-1], ZINC)
        surface(r, np.c_[q, [6.55, 6.55, 6.1]], RIVE)
        for a, b in ((0, 2), (1, 2)):
            barre(r, (*q[a], 6.65), (*q[b], 6.2), .08, .22, METAL)


# ---------- Assemblée : s vers la place Tarahoi, t vers l'ouest ; origine sur un nœud de la trame de 7 m du toit plissé, ajustée sur 14 000 points laser
ASSEMBLEE, AXE_A, PAS = np.array([227267.498, 8058636.93]), np.array([-.465779, .884901]), 7.005
PLAT = [(-27.3, 20.25, -20.35, 34.3), (-55.25, -27.3, 6.65, 32.4)]            # bords du toit plissé ; il dépasse en pointe au bout de chaque faîte
VIDE_A = (-37.9, -16.45, 15.2, 34.4)                                         # emprise de la salle blanche
MURS_A = [(-24.3, 17.3, -17.3, 31.3), (-52.3, -24.2, 10.7, 32.3)]            # murs en retrait, au droit des poteaux vus sur les photos
SALLE_A, SALLE_Z = (-37.6, -15.8, 15.2, 40.7), [1e-6, -1.16e-4, 9.458e-3, 1.1821e-2, 8.1095]
AILE_A = [(-60., -39.65, 31.15, 44.15, "s1")]
COQUE, COQUE_Z, COQUE_P = -3.4, 13.44, .661                                  # milieu de la grande coque, faîte, pente
VERRIERE = [(11.5, 0.), (11.5, 1.15), (11.4, 3.4), (10.3, 4.4), (9.2, 5.25), (8.1, 6.), (6.9, 6.7), (5.5, 7.4), (3.8, 8.1), (2., 8.6), (0., 8.8)]     # lue sur la photo calée
PORCHE = [(20.5, 5.02), (21.1, 5.05), (21.4, 6.05), (21.7, 6.54), (22., 7.18), (22.4, 7.8), (22.75, 7.62), (23.2, 6.89), (23.8, 5.88), (24.4, 4.87), (25., 3.95), (25.6, 3.4), (26.4, 2.85)]


def amande(n=48):
    """Contour de la coque, vu de dessus, tournant à gauche."""
    y = np.sin(np.linspace(0, np.pi / 2, n))
    x = 17.1 * (1 - y ** (1 / .756)) ** (1 / 2.056)
    q = np.c_[x, 10.25 * y]
    return np.r_[q, q[-2::-1] * (-1, 1), (q * (-1, -1))[1:], (q[-2::-1] * (1, -1))[:-1]] + (COQUE, 0)


def verriere():
    q = np.array(VERRIERE)
    return np.r_[q, q[-2::-1] * (-1, 1), (q * (-1, -1))[1:], (q[-2::-1] * (1, -1))[:-1]] + (COQUE, 0)


def plan_plat():
    """Contour du toit plissé et contour des murs dessous."""
    p = shapely.union_all([shapely.box(a, c, b, d) for a, b, c, d in PLAT])
    pointes = []
    for k in range(-3, 6):
        pointes += [[(20.2, PAS * k - 2.1), (21.15, PAS * k), (20.2, PAS * k + 2.1)], [(-27.2, PAS * k + 2.1), (-28.15, PAS * k), (-27.2, PAS * k - 2.1)], [(-55.2, PAS * k + 2.1), (-56.15, PAS * k), (-55.2, PAS * k - 2.1)]]
    for k in range(-4, 4):
        pointes += [[(PAS * k + 2.1, -20.3), (PAS * k, -21.25), (PAS * k - 2.1, -20.3)], [(PAS * k - 2.1, 34.2), (PAS * k, 35.3), (PAS * k + 2.1, 34.2)]]
    cadre = shapely.union_all([shapely.box(-60, -20.36, 21.2, 34.31), shapely.box(-28.2, -22, 20.26, 36)])
    p = p.union(shapely.union_all([shapely.Polygon(q) for q in pointes if q[0][1] > -21 and (q[0][0] > -50 or 7 < q[1][1] < 32)]).intersection(cadre))
    vide = shapely.box(VIDE_A[0], VIDE_A[2], VIDE_A[1], VIDE_A[3] + 2)
    murs = shapely.union_all([shapely.box(a, c, b, d) for a, b, c, d in MURS_A])
    p = max(shapely.get_parts(p.difference(vide).difference(shapely.box(-56.3, 32.4, -39., 36.))), key=lambda x: x.area)
    return p, murs


def plis(zone):
    """Le toit plissé : dans chaque maille de 7 m, quatre pans descendent vers le centre. Rend (polygone, plan z = a s + b t + c)."""
    r, k = [], .9019 * 2 / PAS
    for i in range(-9, 4):
        for j in range(-4, 6):
            o = (np.array([i, j]) + .5) * PAS                                # centre de la maille
            for u in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                u, v = np.array(u), np.array([-u[1], u[0]])
                h = PAS / 2
                tri = np.array([o, o + h * (u - v), o + h * (u + v)])
                g = np.r_[k * u, 6.1511 - k * (o + h * u) @ u]
                r += [(np.array(shapely.geometry.polygon.orient(x).exterior.coords)[:-1], g) for x in shapely.get_parts(shapely.Polygon(tri).intersection(zone)) if x.geom_type == "Polygon" and x.area > 1e-3]
    return r


def z_plis(s, t):
    a, b = (abs(x / PAS - np.round(x / PAS)) * 2 for x in (np.asarray(s, "f8"), np.asarray(t, "f8")))
    return 6.1511 - .9019 * np.minimum(a, b)


def z_salle(s):
    return np.polyval(SALLE_Z, np.asarray(s) + 17)


def decoupe(a, b, pas=PAS / 2):
    """Points d'un mur droit, avec un sommet à chaque pli du toit."""
    a, b = np.array(a, "f8"), np.array(b, "f8")
    l = np.hypot(*(b - a))
    k = int(abs((b - a)[1]) > abs((b - a)[0]))
    x = np.arange(np.ceil(min(a[k], b[k]) / pas) * pas, max(a[k], b[k]), pas)
    d = np.sort(np.r_[0, abs(x - a[k]), l])
    return a + (b - a) / l * d[np.r_[True, np.diff(d) > .05]][:, None]


def murs_assemblee():
    """Bandes de mur (a, b, pied, haut en a, haut en b) : corps plissé, salle blanche, aile."""
    toit, murs = plan_plat()
    r = []
    c = np.array(shapely.geometry.polygon.orient(murs).exterior.coords)
    for a, b in zip(c, c[1:]):
        q = decoupe(a, b)
        for x, y in zip(q, q[1:]):
            m = (x + y) / 2
            if not (VIDE_A[0] < m[0] < VIDE_A[1] and m[1] > VIDE_A[2]):
                r.append((x, y, 2.2, *(z_plis(*np.array([x, y]).T) - .12)))
    s0, s1, t0, t1 = -36.9, -17., 16., 39.9
    for a, b in (((s1, t0), (s1, t1)), ((s0, t1), (s0, t0))):
        r.append((np.array(a), np.array(b), 2.2, *[float(z_salle(a[0])) - .3] * 2))
    for t, x in ((t1, np.linspace(s1, s0, 8)), (t0, np.linspace(s0, s1, 8))):
        r += [(np.array([a, t]), np.array([b, t]), 2.2, float(z_salle(a)) - .3, float(z_salle(b)) - .3) for a, b in zip(x, x[1:])]
    s0, s1, t0, t1 = -59., -39.8, 32.2, 43.1
    for a, b in (((s0, t1), (s0, t0)), ((s0, t0), (s1, t0)), ((s1, t1), (s0, t1))):
        r.append((np.array(a), np.array(b), 2.2, 8.35, 8.35))
    return r


def volume_assemblee():
    """Faces (toit ?, anneaux) : toit plissé, coque en amande à deux pans, salle à toit creusé, aile à croupe, porche, murs en retrait."""
    r = M.Repere(None, *ASSEMBLEE, AXE_A)
    faces = []

    def ajouter(toit, p):
        faces.append((toit, [r.monde(dessus(p) if toit else p)]))
    verre = verriere()
    for p, g in plis(plan_plat()[0].difference(shapely.Polygon(verre))):
        ajouter(True, np.c_[p, altitude(p, g)])
    q = amande(16)
    for k in (1, -1):
        m = q[q[:, 1] * k >= -1e-9]
        ajouter(True, np.c_[m, COQUE_Z - COQUE_P * abs(m[:, 1])])
    s = np.linspace(SALLE_A[0], SALLE_A[1], 11)
    for a, b in zip(s, s[1:]):
        ajouter(True, [(a, SALLE_A[2], z_salle(a)), (b, SALLE_A[2], z_salle(b)), (b, SALLE_A[3], z_salle(b)), (a, SALLE_A[3], z_salle(a))])
    for p, g in pans(AILE_A, 8.12, .338):
        ajouter(True, np.c_[p, altitude(p, g)])
    for (a, za), (b, zb) in zip(PORCHE, PORCHE[1:]):
        (c, d), (e, f) = large_porche(za), large_porche(zb)
        ajouter(True, [(a, c, za), (b, e, zb), (b, f, zb), (a, d, za)])
    for a, b, bas, ha, hb in murs_assemblee():
        ajouter(False, [(*a, bas), (*b, bas), (*b, hb), (*a, ha)])
    for a, b in zip(verre, np.roll(verre, -1, 0)):
        ajouter(False, [(*a, 5.2), (*b, 5.2), (*b, COQUE_Z - COQUE_P * abs(b[1]) - .3), (*a, COQUE_Z - COQUE_P * abs(a[1]) - .3)])
    return faces


def large_porche(z):
    """Bouts du porche à l'altitude z : le faîte dépasse, comme sur un fare."""
    return np.interp(z, [2.8, 6.2, 7.2, 7.85], [10.5, 10.3, 10., 9.6]), np.interp(z, [2.8, 6.2, 7.2, 7.85], [17.6, 17.7, 17.95, 18.6])


def ecart_assemblee():
    def garde(s, t, z):
        arbre = ((t > 18) & (t < 30) & (s > 5) & (s < 16)) | ((t > 28) & (s > -17) & (s < 8)) | ((t > 44) & (s < -40)) | ((t > 6.6) & (t < 19) & (s > 18))
        return (z > 5) & (z < 13.7) & ~arbre & (t < 44.2)
    return M.ecart(volume_assemblee(), ASSEMBLEE, M.Repere(None, *ASSEMBLEE, AXE_A).a, garde)


def assemblee(tas):
    """Habillage de l'Assemblée, dans ses teintes de 2012. Photos libres de 2007, 2009 et 2012, dont une prise d'en haut : verrière et pylône sous la coque,
    chevrons, bardeaux, toit gris à plis, poteaux et bandeaux rouge brun, sous-faces claires, baies à cadre blanc, porche, enseigne de bois laissée sans texte.
    Déduits : l'arrière de la coque, copié sur l'avant comme le laser le montre ; les façades est, ouest et sud ; les murs de la salle et de l'aile."""
    r = M.Repere(tas, *ASSEMBLEE, AXE_A)
    GRIS_T, JOINT, ROUGE_B, CLAIR, MUR = (42, 41, 41, 255), (72, 71, 71, 255), (66, 14, 12, 255), (168, 152, 130, 255), (150, 94, 66, 255)
    BARDEAU_A, MURET, PYLONE, BLANC_T, SOCLE = (36, 32, 28, 255), (40, 24, 18, 255), (92, 108, 132, 255), (178, 178, 176, 255), (58, 34, 27, 255)
    toit, murs = plan_plat()
    verre = verriere()
    # Toit plissé : pans, joints sur les faîtes, bandeau de rive, sous-face claire
    zone = toit.difference(shapely.Polygon(verre)).difference(shapely.box(20.4, 10.2, 22, 17.8))
    for p, g in plis(zone):
        surface(r, np.c_[p, altitude(p, g) + .035], GRIS_T)
        for a, b in zip(p, np.roll(p, -1, 0)):
            m = (a + b) / 2
            za, zb = altitude(np.array([a, b]), g)
            if np.hypot(*(b - a)) > .05 and toit.exterior.distance(shapely.Point(m)) < 1e-6 and not (VIDE_A[0] - .1 < m[0] < VIDE_A[1] + .1 and m[1] > VIDE_A[2] - .1) and m[1] < 32.39 + 2 * (m[0] > -30):
                for h0, h1, c in ((.06, -.07, ROUGE_B), (-.07, -.24, CLAIR), (-.24, -.33, ROUGE_B)):
                    r.face([(*a, za + h1), (*b, zb + h1), (*b, zb + h0), (*a, za + h0)], c)
            elif za > 6.14 and zb > 6.14 and (a[0] + a[1] < b[0] + b[1]):    # faîte : un seul des deux pans le pose
                barre(r, (*a, za + .035), (*b, zb + .035), .16, .05, JOINT)
    for p, g in plis(toit.difference(murs)):
        surface(r, np.c_[p, altitude(p, g) - .26][::-1], CLAIR)
    # Murs : enduit saumon, soubassement, une baie à cadre blanc par demi-trame, poteaux sous le creux des mailles
    for a, b, bas, ha, hb in murs_assemblee():
        l = np.hypot(*(b - a))
        u, n = (b - a) / l, np.array([b[1] - a[1], a[0] - b[0]]) / l
        q = lambda x, z, d: (*(a + u * x + n * d), z)
        r.face([q(0, bas, .03), q(l, bas, .03), q(l, hb, .03), q(0, ha, .03)], MUR)
        r.face([q(0, bas, .05), q(l, bas, .05), q(l, 2.95, .05), q(0, 2.95, .05)], SOCLE)
        if 2.2 < l < 3.6 and ha < 6.2:
            x0, x1, z0, z1 = l / 2 - 1.42, l / 2 + 1.42, 3.65, 4.98
            r.face([q(x0, z0, .05), q(x1, z0, .05), q(x1, z1, .05), q(x0, z1, .05)], VITRE)
            for x, y, h0, h1 in ((x0 - .05, x1 + .05, z0 - .06, z0 + .03), (x0 - .05, x1 + .05, z1 - .03, z1 + .06), (x0, x1, z0 + .42, z0 + .47), (x0, x1, z0 + .86, z0 + .91),
                                 (x0 - .05, x0 + .04, z0, z1), (x1 - .04, x1 + .05, z0, z1), (l / 2 - .03, l / 2 + .03, z0, z1)):
                r.face([q(x, h0, .08), q(y, h0, .08), q(y, h1, .08), q(x, h1, .08)], (176, 172, 162, 255))
    for i in range(-9, 4):
        for j in range(-4, 6):
            o = (np.array([i, j]) + .5) * PAS
            if murs.exterior.distance(shapely.Point(o)) < .5 and not (VIDE_A[0] < o[0] < VIDE_A[1] and o[1] > VIDE_A[2]):
                q = carre(*o, .13, .13)
                r.fut(q, q, 2.2, 5.12, ROUGE_B, False)
    # Coque : bardeaux, rive, sous-face, chevrons, poutre faîtière
    tour = amande(20)
    z = lambda p, d=0.: COQUE_Z - COQUE_P * abs(np.asarray(p)[..., 1]) + d
    for k in (1, -1):
        m = tour[tour[:, 1] * k >= -1e-9]
        bardeaux(r, m, np.array([0, -k * COQUE_P, COQUE_Z]), BARDEAU_A, .30)
        for x in shapely.get_parts(shapely.Polygon(m).difference(shapely.Polygon(verre))):
            e = np.array(shapely.geometry.polygon.orient(x).exterior.coords)[:-1]
            surface(r, np.c_[e, z(e, -.26)][::-1], CLAIR)
    for a, b in zip(tour, np.roll(tour, -1, 0)):
        for h0, h1, c in ((.10, -.06, ROUGE_B), (-.06, -.40, CLAIR)):
            r.face([(*a, z(a, h1)), (*b, z(b, h1)), (*b, z(b, h0)), (*a, z(a, h0))], c)
        r.face([(*b, z(b, -.40)), (*a, z(a, -.40)), (*a, z(a, -.2)), (*b, z(b, -.2))], CLAIR)
    barre(r, (COQUE - 17., 0, COQUE_Z + .05), (COQUE + 17., 0, COQUE_Z + .05), .3, .12, BARDEAU_A)
    for m in (1, -1):                                                        # poutre faîtière et pylône
        q = [(COQUE + m * x, y) for x, y in ((16.4, -.17 * m), (16.4, .17 * m), (11.3, .17 * m), (11.3, -.17 * m))]
        r.fut(q, q, 12.35, 13.25, ROUGE_B, False)
        r.face([(*p, 12.35) for p in q[::-1]], ROUGE_B)
        bas, haut = ([(COQUE + m * x, y * w * m) for x, y in ((11.95, -1), (11.95, 1), (11.4, 1), (11.4, -1))] for w in (.95, .66))
        r.fut(bas, haut, 5.4, 12.9, PYLONE, False)
    bord = shapely.Polygon(tour)
    for s in np.arange(-8.5, 9) * 1.75:                                      # chevrons, du vitrage à la rive
        for k in (1, -1):
            l = shapely.LineString([(COQUE + s, 0), (COQUE + s, 12 * k)]).intersection(bord).difference(shapely.Polygon(verre))
            if l.length > .4:
                a, b = np.array(l.coords)[[0, -1]]
                b = b + (0, .03 * k)
                barre(r, (*a, z(a, -.40)), (*b, z(b, -.40)), .12, .28, ROUGE_B)
    for a, b in zip(verre, np.roll(verre, -1, 0)):                           # verrière : muret, vitres, montants, traverse
        l = np.hypot(*(b - a))
        u, n = (b - a) / l, np.array([b[1] - a[1], a[0] - b[0]]) / l
        q = lambda x, h, d: (*(a + u * x + n * d), h)
        r.face([q(0, 5.2, .02), q(l, 5.2, .02), q(l, 6.8, .02), q(0, 6.8, .02)], (150, 146, 138, 255))
        r.face([q(0, 6.8, .03), q(l, 6.8, .03), q(l, z(b, -.25), .03), q(0, z(a, -.25), .03)], VITRE)
        if min(z(a), z(b)) > 9:
            r.face([q(0, 8.72, .05), q(l, 8.72, .05), q(l, 8.80, .05), q(0, 8.80, .05)], (150, 140, 124, 255))
        if abs(a[1]) > .5:
            barre(r, (*(a + n * .03), 6.7), (*(a + n * .03), z(a, -.25)), .15, .15, (186, 180, 168, 255))
        if l > .9 and min(abs(a[1]), abs(b[1])) > .5:
            m = (a + b) / 2 + n * .03
            barre(r, (*m, 6.8), (*m, z(m, -.25)), .06, .06, (150, 140, 124, 255))
    p = shapely.Polygon(verre)                                               # coursive au pied de la partie avant
    p = shapely.get_coordinates(shapely.geometry.polygon.orient(p.buffer(.5, join_style="mitre").difference(p).intersection(shapely.box(COQUE + 9.4, -9, 20, 9))))[:-1]
    surface(r, np.c_[p, np.full(len(p), 6.68)], MURET)
    surface(r, np.c_[p, np.full(len(p), 6.52)][::-1], MURET)
    for a, b in zip(p, np.roll(p, -1, 0)):
        r.face([(*a, 6.52), (*b, 6.52), (*b, 6.68), (*a, 6.68)], MURET)
    # Salle blanche : tôle, rive ; aile à bardeaux avec son lanterneau
    s = np.linspace(SALLE_A[0] - .02, SALLE_A[1] + .02, 15)
    for a, b in zip(s, s[1:]):
        q = [(a, SALLE_A[2], z_salle(a)), (b, SALLE_A[2], z_salle(b)), (b, SALLE_A[3], z_salle(b)), (a, SALLE_A[3], z_salle(a))]
        surface(r, np.array(q) + (0, 0, .05), BLANC_T)
        surface(r, (np.array(q) - (0, 0, .24))[::-1], CLAIR)
        for x, y in ((q[1], q[0]), (q[3], q[2])):
            x, y = (np.array(v) for v in (y, x))
            r.face([x - (0, 0, .28), y - (0, 0, .28), y + (0, 0, .05), x + (0, 0, .05)], BLANC_T)
    for a, t0, t1 in ((s[-1], SALLE_A[2], SALLE_A[3]), (s[0], SALLE_A[3], SALLE_A[2])):
        r.face([(a, t0, z_salle(a) - .28), (a, t1, z_salle(a) - .28), (a, t1, z_salle(a) + .05), (a, t0, z_salle(a) + .05)], BLANC_T)
    for t in np.arange(17.2, 39, 2.2):                                       # bandeau vitré au-dessus du toit plissé
        r.face([(-16.94, t, 6.5), (-16.94, t + 1.9, 6.5), (-16.94, t + 1.9, 7.35), (-16.94, t, 7.35)], VITRE)
    for p, g in pans(AILE_A, 8.12, .338):
        bardeaux(r, p, g, BARDEAU_A, .16, .03)
        surface(r, np.c_[p, altitude(p, g) - .2][::-1], CLAIR)
    q = contour(AILE_A)
    for a, b in zip(q, np.roll(q, -1, 0)):
        if min(a[0], b[0]) < -40:
            r.face([(*a, 7.86), (*b, 7.86), (*b, 8.18), (*a, 8.18)], CLAIR)
    r.face([(-39.65, 31.15, 7.9), (-39.65, 44.15, 7.9), (-39.65, 44.15, 8.18), (-39.65, 37.65, 10.36), (-39.65, 31.15, 8.18)], MUR)
    boite(r, -57., -39.7, 37.05, 38.25, 9.9, 10.5, BARDEAU_A)
    # Porche à bardeaux, qui descend jusqu'au jardin
    P = np.array(PORCHE)
    for (a, za), (b, zb) in zip(P, P[1:]):
        (c, d), (e, f) = large_porche(za), large_porche(zb)
        n = max(int(np.hypot(b - a, zb - za) / .3), 1)
        for i in range(n):
            v = [(a + (b - a) * x, y0, y1, za + (zb - za) * x) for x, y0, y1 in ((i / n, c + (e - c) * i / n, d + (f - d) * i / n), ((i + 1) / n, c + (e - c) * (i + 1) / n, d + (f - d) * (i + 1) / n))]
            h = (.04, .08) if zb < za else (.08, .04)
            surface(r, [(v[0][0], v[0][1], v[0][3] + h[0]), (v[1][0], v[1][1], v[1][3] + h[1]), (v[1][0], v[1][2], v[1][3] + h[1]), (v[0][0], v[0][2], v[0][3] + h[0])], BARDEAU_A)
        surface(r, [(a, d, za - .12), (b, f, zb - .12), (b, e, zb - .12), (a, c, za - .12)], MURET)
        for y0, y1 in ((c, e), (d, f)):
            barre(r, (a, y0, za - .03), (b, y1, zb - .03), .14, .26, ROUGE_B)
    # Enseigne de bois de l'entrée, sans texte : petit toit au laser, poteaux et deux planches d'après les photos
    t0, t1 = 5.05, 11.
    for k in (1, -1):
        for (x0, z0), (x1, z1) in (((.28, 6.), (.62, 5.32)), ((.62, 5.32), (1.05, 5.1))):
            surface(r, dessus([(34.3 + k * x0, t0 - .1, z0), (34.3 + k * x0, t1 + .1, z0), (34.3 + k * x1, t1, z1), (34.3 + k * x1, t0, z1)]), BARDEAU_A)
            surface(r, dessus([(34.3 + k * x0, t0 - .1, z0 - .1), (34.3 + k * x0, t1 + .1, z0 - .1), (34.3 + k * x1, t1, z1 - .1), (34.3 + k * x1, t0, z1 - .1)])[::-1], MURET)
    boite(r, 34., 34.6, t0 - .15, t1 + .15, 5.92, 6.05, BARDEAU_A)
    for t in (5.8, 8., 10.2):
        boite(r, 34.22, 34.38, t - .08, t + .08, 2.3, 5.9, MURET)
    for z0, z1, a, b in ((4.3, 4.92, 5.6, 10.5), (3.45, 4.12, 5.3, 10.7)):
        boite(r, 34.4, 34.46, a, b, z0, z1, (82, 34, 15, 255), True)
        boite(r, 34.14, 34.2, a, b, z0, z1, (82, 34, 15, 255), True)


# ---------- Présidence : s le long du corps principal vers le nord, t vers la cour (ouest) ; cotes ajustées sur les points laser
PRESIDENCE, AXE_P = np.array([227235.1, 8058388.]), np.array([-.4571972, .8893654])
CORPS_P, EGOUT_P, PENTE_P, MILIEU_P = (-30.48, 29.87, -10.54, 10.6), 16.575, .576, -.3
SOL_P, ETAGE_P, MUR_P = 8.1, 13., (-27.4, 26.8, -7.6, 7.6)                   # planchers des galeries (l'étage au laser), murs derrière
LUCARNES_P = [18.5, 12., 5.5, -5.9, -12.45, -18.95]
BAIES_P = [-25.4, -19.1, -12.6, -6.05, MILIEU_P, 5.45, 12., 18.5, 24.8]      # axes des arcades
COLONNES_P = [-29.9, -22.3, -15.95, -9.35, -3.2, -2.8, 2.2, 2.6, 8.75, 15.35, 21.7, 29.3]
# Ailes, sans photo : toits à croupes (rectangles, égout, pente) et petit toit au-dessous (rectangles, altitude et recul du haut, du bas)
AILES_P = [([(35.3, 44.7, 17., 56.2), (9.3, 44.7, 46.7, 56.2)], 11.8, .56), ([(32.7, 43.9, 18.4, 29.6)], 14.2, .55),
           ([(33.4, 44., -41.6, -5.)], 12.15, .56), ([(33.5, 43.9, -15.7, -5.3)], 14., .54),
           ([(-49.7, -10.3, 46.9, 56.1)], 11.85, .56), ([(-49., -41.2, 16., 51.5, "t1")], 12.24, .56), ([(-50.9, -39.3, 3., 24., "t1")], 10.95, .56),
           ([(-63.8, -44., 46.4, 56., "s1")], 10.8, .54), ([(-50.5, -39.4, 18.6, 29.5)], 13.75, .55), ([(33.5, 43.4, 8.4, 24., "t1")], 11.8, .56),
           ([(-48.2, -42.2, -1.9, 3.9)], 11.3, .75), ([(29.9, 37., -2.2, 2.2), (34.5, 38.3, -4., 8.6)], 10.6, .5)]
JUPES_P = [([(35.3, 44.7, 17., 56.2), (9.3, 44.7, 46.7, 56.2)], 10.9, 9.8, 2.2), ([(32.7, 43.9, 18.4, 29.6)], 13.3, 12., 2.3), ([(33.4, 44., -41.6, -5.)], 12.05, 11.88, .75),
           ([(33.5, 43.9, -15.7, -5.3)], 13.15, 11.9, 2.2), ([(-49.7, -10.3, 46.9, 56.1)], 10.75, 9.75, 2.), ([(-49., -41.2, 17., 47.)], 11.7, 10.5, 2.4), ([(-50.5, -39.4, 18.6, 29.5)], 13.1, 11.7, 2.4)]
JOURS_P = [(s, 1) for s in (-41., -35.7, -22.6, -17.2, 16.8, 21.9, 27., 32.3, 39.6)] + [(t, 0) for t in (38.2, 43.8, 48.8)]      # petites lucarnes des ailes, au laser


def oriente(p, n):
    """Met un polygone dans le sens où il regarde vers n."""
    p = np.asarray(p, "f8")
    return p if np.cross(p, np.roll(p, -1, 0)).sum(0) @ np.asarray(n, "f8") > 0 else p[::-1]


def z_toit_p(s, t):
    a, b, c, d = CORPS_P
    return EGOUT_P + PENTE_P * min(s - a, b - s, t - c, d - t)


def lucarne(s, k):
    """Pans et parois d'une lucarne du côté k : faîte à 21,1 m, face à 7,85 m de l'axe, au laser."""
    fait, egout, l, t1 = 21.08, 20.45, 1.27, 7.85
    arriere = [(CORPS_P[3] if k > 0 else -CORPS_P[2]) - (z - EGOUT_P) / PENTE_P for z in (fait, egout)]
    toits = [dessus([(s, k * t1, fait), (s, k * arriere[0], fait), (s + c * l, k * arriere[1], egout), (s + c * l, k * t1, egout)]) for c in (1, -1)]
    t2, l2 = 7.65, 1.1
    bas = z_toit_p(s, k * t2) - .05
    face = oriente([(s - l2, k * t2, bas), (s + l2, k * t2, bas), (s + l2, k * t2, egout), (s, k * t2, fait - .08), (s - l2, k * t2, egout)], (0, k, 0))
    joues = [oriente([(s + c * l2, k * t2, bas), (s + c * l2, k * t2, egout + .05), (s + c * l2, k * arriere[1], egout + .05)], (c, 0, 0)) for c in (1, -1)]
    return toits, [face, *joues]


def jour(c, ouest):
    """Petite lucarne d'aile, tournée vers l'ouest ou le nord : deux pans et la face."""
    place = (lambda u, v, z: (c + u, 51.45 + v, z)) if ouest else (lambda u, v, z: (40. + v, c + u, z))
    toits = [dessus([place(0, 4.45, 13.78), place(0, 1.2, 13.78), place(m * 1.15, 2.2, 13.2), place(m * 1.15, 4.45, 13.2)]) for m in (1, -1)]
    return toits, oriente([place(-1., 4.3, 11.9), place(1., 4.3, 11.9), place(1., 4.3, 13.24), place(0, 4.3, 13.74), place(-1., 4.3, 13.24)], (0, 1, 0) if ouest else (1, 0, 0))


def jupe(corps, haut, bas, recul):
    a, b = contour(corps, recul), contour(corps, -.12)
    n = len(a)
    return [[(*a[i], bas), (*a[(i + 1) % n], bas), (*b[(i + 1) % n], haut), (*b[i], haut)] for i in range(n)]


def murs_ailes_p():
    """Murs des ailes, en retrait sous les toits : (a, b, pied, haut). Déduits de l'aplomb des toits mesurés."""
    r = []
    for i, bas in ((0, 4.6), (9, 4.6), (2, 6.5), (4, 6.), (5, 6.), (6, 6.5), (7, 6.), (1, 9.), (3, 9.), (8, 9.), (10, 6.5)):
        corps, haut = AILES_P[i][0], AILES_P[i][1] - .05
        c = contour(corps, -.35)
        r += [(a, b, bas, haut) for a, b in zip(c, np.roll(c, -1, 0))]
    return r


def volume_presidence():
    """Faces (toit ?, anneaux) : corps principal et ses lucarnes, ailes à croupes et petits toits, planchers des galeries, murs en retrait."""
    r = M.Repere(None, *PRESIDENCE, AXE_P)
    faces = []

    def ajouter(toit, p):
        faces.append((toit, [r.monde(dessus(p) if toit else p)]))
    for p, g in pans([CORPS_P], EGOUT_P, PENTE_P):
        ajouter(True, np.c_[p, altitude(p, g)])
    for s in LUCARNES_P + [MILIEU_P]:
        for k in (1, -1):
            toits, murs = lucarne(s, k)
            for p in toits:
                ajouter(True, p)
            for p in murs:
                ajouter(False, p)
    for corps, z0, pente in AILES_P:
        for p, g in pans(corps, z0, pente):
            ajouter(True, np.c_[p, altitude(p, g)])
    for c, ouest in JOURS_P:
        toits, face = jour(c, ouest)
        for p in toits:
            ajouter(True, p)
        ajouter(False, face)
    for j in JUPES_P:
        for p in jupe(*j):
            ajouter(True, p)
    ajouter(True, [(-47.5, -13., 11.6), (-43., -13., 11.6), (-43., -1.9, 11.6), (-47.5, -1.9, 11.6)])
    a, b, c, d = MUR_P
    q = [(b, c), (b, d), (a, d), (a, c)]
    for x, y in zip(q, q[1:] + q[:1]):
        ajouter(False, [(*x, 6.), (*y, 6.), (*y, 16.6), (*x, 16.6)])
    a, b, c, d = CORPS_P
    for z in (SOL_P, ETAGE_P):
        ajouter(False, [(a + .4, c + .3, z), (b - .4, c + .3, z), (b - .4, d - .3, z), (a + .4, d - .3, z)])
    for a, b, bas, haut in murs_ailes_p():
        ajouter(False, [(*a, bas), (*b, bas), (*b, haut), (*a, haut)])
    return faces


def ecart_presidence():
    def garde(s, t, z):
        corps = (abs(s) < 30.6) & (abs(t) < 10.9) & (z > 16.2) & (z < 23.2) & ~((abs(s + .3) < 1.8) & (t > 6)) & ~((s < -23) & (t > 0))
        ailes = ((s > 31) & (s < 47.5) & (t > -42.5) & (t < 58) & ~((t > 5) & (t < 17)) & (z > 9.4) & (z < 17.5)) | ((s > 7) & (s < 47) & (t > 48) & (t < 59) & (z > 9.4) & (z < 14.8)) | \
                ((s < -38) & (s > -53) & (t > 16) & (t < 58.5) & (z > 9.8) & (z < 17.2)) | ((s < -36) & (s > -52) & (t > 3) & (t < 17) & (z > 9.8) & (z < 14.4))
        return corps | ailes
    return M.ecart(volume_presidence(), PRESIDENCE, M.Repere(None, *PRESIDENCE, AXE_P).a, garde)


def presidence(tas):
    """Habillage de la Présidence. Photos libres de face, 2018 pour la plus récente, calées sur les lucarnes et l'égout : deux galeries à colonnes vert sombre,
    arcades cerclées de brun, lambrequin blanc, lucarnes, fronton à horloge, marquise (contour au laser), perron.
    Déduits : la façade arrière et les bouts, copiés sur l'avant sans marquise ; les murs, poteaux et fenêtres des ailes, dont le toit garde sa couleur mesurée."""
    r = M.Repere(tas, *PRESIDENCE, AXE_P)
    VERT, CREME_P, BRUN, TUILE, OCRE_P, ROSE_P, VERRE_M = (6, 16, 13, 255), (176, 148, 98, 255), (62, 25, 14, 255), (72, 25, 17, 255), (160, 112, 42, 255), (178, 128, 96, 255), (74, 96, 92, 255)
    BLANC_P, PIERRE, OMBRE_P = (186, 186, 180, 255), (150, 132, 100, 255), (12, 12, 12, 255)
    a, b, c, d = CORPS_P
    for p, g in pans([CORPS_P], EGOUT_P, PENTE_P):
        bardeaux(r, p, g, TUILE, .21, .03)
    coins = np.array([(a, c), (b, c), (b, d), (a, d)])
    fait = [(a + 10.57, .03, 22.66), (b - 10.57, .03, 22.66)]
    for i, k in enumerate((0, 1, 1, 0)):
        barre(r, (*coins[i], EGOUT_P + .06), (*fait[k][:2], fait[k][2] + .05), .24, .12, TUILE)
    barre(r, (fait[0][0], .03, 22.72), (fait[1][0], .03, 22.72), .28, .14, TUILE)

    # Tour des galeries : plafonds, dalle, chéneau, lambrequin découpé, colonnes, garde-corps
    def cadre(e):
        return np.array([(a + e, c + e), (b - e, c + e), (b - e, d - e), (a + e, d - e)])
    for z, n in ((16.15, -1), (12.62, -1), (ETAGE_P + .02, 1), (SOL_P + .02, 1)):
        surface(r, np.c_[cadre(.32 if z < 16 else .05), np.full(4, z)][::n], CREME_P if n < 0 else PIERRE)
    for e, z0, z1, coul in ((0., 16.42, 16.62, BLANC_P), (.02, 16.2, 16.42, BLANC_P), (.3, 12.62, 13.02, VERT), (.3, 6., 8.02, PIERRE)):
        q = cadre(e)
        for x, y in zip(q, np.roll(q, -1, 0)):
            r.face([(*x, z0), (*y, z0), (*y, z1), (*x, z1)], coul)
    q = cadre(.02)
    for x, y in zip(q, np.roll(q, -1, 0)):
        l = np.hypot(*(y - x))
        n = int(l / .34)
        for i in range(n):
            u, v, w = (x + (y - x) * (i + f) / n for f in (.08, .92, .5))
            r.face([(*w, 15.94), (*v, 16.2), (*u, 16.2)], BLANC_P)
            r.face([(*u, 16.2), (*v, 16.2), (*w, 15.94)], BLANC_P)
    pieds = [(s, d - .3) for s in COLONNES_P] + [(s, c + .3) for s in COLONNES_P] + [(s, t) for s in (COLONNES_P[0], COLONNES_P[-1]) for t in (-3.4, 3.4)]
    for s, t in pieds:
        r.fut(rond(s, t, .08, 8), rond(s, t, .07, 8), SOL_P, 16.2, VERT, False)
        for z in (SOL_P, ETAGE_P):
            r.fut(carre(s, t, .13, .13), carre(s, t, .11, .11), z, z + .28, VERT, False)
        for z in (12.62, 16.15):                                             # consoles de fonte en quart de cercle
            for u in ((1, 0), (-1, 0)) if abs(t) > 5 else ((0, 1), (0, -1)):
                if abs(s + 3.) < .3 or abs(s - 2.4) < .3:
                    continue
                w = np.radians([0, 30, 60, 90])
                arc = [(s + u[0] * (.75 - .75 * np.cos(x)), t + u[1] * (.75 - .75 * np.cos(x)), z - .75 + .75 * np.sin(x)) for x in w]
                for x, y in zip(arc, arc[1:]):
                    barre(r, x, y, .035, .05, VERT)
    for z in (SOL_P, ETAGE_P):
        q = cadre(.3)
        for k, (x, y) in enumerate(zip(q, np.roll(q, -1, 0))):
            l = np.hypot(*(y - x))
            u = (y - x) / l
            n = int(l / .17)
            for i in range(n):
                p = x + u * (i + .5) * l / n
                if k == 2 and z == SOL_P and abs(p[0] - MILIEU_P) < 2.4:     # perron
                    continue
                e = [(*(p - u * .012), z + .1), (*(p + u * .012), z + .1), (*(p + u * .012), z + .98), (*(p - u * .012), z + .98)]
                r.face(e, VERT)
                r.face(e[::-1], VERT)
            for h, e in ((.1, .03), (.8, .025), (1., .05)):
                if k == 2 and z == SOL_P:
                    barre(r, (*x, z + h), (MILIEU_P + 2.4, x[1], z + h), .045, e, VERT)
                    barre(r, (MILIEU_P - 2.4, x[1], z + h), (*y, z + h), .045, e, VERT)
                else:
                    barre(r, (*x, z + h), (*y, z + h), .045, e, VERT)

    # Murs et arcades
    a, b, c, d = MUR_P

    def arcade(place, n, x, bas, naissance, rayon, porte=False):
        """place(x, dehors) -> (s, t) ; cadre brun, deux portes-fenêtres blanches, éventail vitré."""
        def pose(points, e, coul):
            r.face(oriente([(*place(u, e), z) for u, z in points], n), coul)
        w = np.radians(np.linspace(0, 180, 15))
        dehors, dedans = [(x + rayon * np.cos(v), naissance + rayon * np.sin(v)) for v in w], [(x + (rayon - .22) * np.cos(v), naissance + (rayon - .22) * np.sin(v)) for v in w]
        dehors, dedans = [(x + rayon, bas)] + dehors + [(x - rayon, bas)], [(x + rayon - .22, bas)] + dedans + [(x - rayon + .22, bas)]
        for i in range(len(dehors) - 1):
            pose([dehors[i], dehors[i + 1], dedans[i + 1], dedans[i]], .09, BRUN)
        q = rayon - .22
        for i in range(1, len(dedans) - 2):
            pose([(x, naissance), dedans[i], dedans[i + 1]], .04, OMBRE_P if porte else BLANC_P)
        pose([(x - q, bas), (x + q, bas), (x + q, naissance), (x - q, naissance)], .04, OMBRE_P if porte else BLANC_P)
        if porte:                                                            # grille d'entrée
            for u in np.linspace(-q, q, 17):
                pose([(x + u - .02, bas), (x + u + .02, bas), (x + u + .02, naissance + .95 * np.sqrt(max(q * q - u * u, 0))), (x + u - .02, naissance + .95 * np.sqrt(max(q * q - u * u, 0)))], .07, VERT)
            for z in (bas + .9, naissance - .3, naissance):
                pose([(x - q, z), (x + q, z), (x + q, z + .09), (x - q, z + .09)], .08, VERT)
            return
        for k in (1, -1):
            u0, u1 = x + k * .27, x + k * (q - .12)
            z0, z1 = bas + .85, naissance + .02
            pose([(u0, z0), (u1, z0), (u1, z1), (u0, z1)], .06, VITRE)
            for f in (1 / 3, 2 / 3):
                m = u0 + (u1 - u0) * f
                pose([(m - .025, z0), (m + .025, z0), (m + .025, z1), (m - .025, z1)], .08, BLANC_P)
            for f in (.25, .5, .75):
                m = z0 + (z1 - z0) * f
                pose([(u0, m - .02), (u1, m - .02), (u1, m + .02), (u0, m + .02)], .08, BLANC_P)
            w = np.radians(np.linspace(6, 74, 5))
            ray = q - .14
            e = [(x + k * (.27 + (ray - .27) * np.cos(v)), naissance + .14 + (ray - .14) * np.sin(v)) for v in w]
            for i in range(4):
                p = np.array([(x + k * .3, naissance + .14), e[i], e[i + 1]])
                m = p.mean(0)
                pose([tuple(m + (y - m) * .9) for y in p], .06, VITRE)
    cotes = [(lambda x, e: (x, d + e), (0, 1, 0), BAIES_P, (a, b)), (lambda x, e: (x, c - e), (0, -1, 0), BAIES_P, (a, b)),
             (lambda x, e: (b + e, x), (1, 0, 0), [-4.4, 0., 4.4], (c, d)), (lambda x, e: (a - e, x), (-1, 0, 0), [-4.4, 0., 4.4], (c, d))]
    for i, (place, n, axes, (u0, u1)) in enumerate(cotes):
        r.face(oriente([(*place(u, .02), z) for u, z in ((u0 - .02, 6.), (u1 + .02, 6.), (u1 + .02, 16.3), (u0 - .02, 16.3))], n), CREME_P)
        for bas, naissance, bandeau in ((SOL_P, 9.98, 10.2), (ETAGE_P, 14.95, 15.15)):
            pris = []
            for x in axes:
                porte = i == 0 and x == MILIEU_P and bas == SOL_P
                ray = 1.85 if i < 2 else 1.6
                if porte:
                    arcade(place, n, x, bas, 9.95, 2.55, True)
                else:
                    arcade(place, n, x, bas, naissance if ray > 1.8 else naissance + .2, ray)
                pris.append((x - (2.5 if porte else ray - .05), x + (2.5 if porte else ray - .05)))
            bord = [u0] + [v for p in pris for v in p] + [u1]
            for x, y in zip(bord[::2], bord[1::2]):                          # bandeau brun entre les arcades
                r.face(oriente([(*place(u, .07), z) for u, z in ((x, bandeau), (y, bandeau), (y, bandeau + .17), (x, bandeau + .17))], n), BRUN)

    # Lucarnes, fronton à horloge, mât
    for s in LUCARNES_P + [MILIEU_P]:
        for k in (1, -1):
            toits, murs = lucarne(s, k)
            for p in toits:
                surface(r, p + (0, 0, .05), OCRE_P)
            surface(r, murs[0] + (0, k * .02, 0), CREME_P)
            for p, x in zip(murs[1:], (1, -1)):
                surface(r, p + (x * .02, 0, 0), ROSE_P)
            t = k * 7.67
            pose = lambda q, e, coul: r.face(oriente([(s + u, t + k * e, z) for u, z in q], (0, k, 0)), coul)
            for m in (1, -1):
                pose([(m * 1.29, 20.42), (0, 21.1), (0, 20.86), (m * 1.0, 20.36), (m * 1.0, 20.2), (m * 1.29, 20.2)][:4], .2, OCRE_P)
                pose([(m * .92, 18.45), (m * 1.12, 18.45), (m * 1.12, 20.3), (m * .92, 20.3)], .04, OCRE_P)
            pose([(-1.29, 20.24), (1.29, 20.24), (1.29, 20.42), (-1.29, 20.42)], .2, OCRE_P)
            pose([(-1.2, 18.28), (1.2, 18.28), (1.2, 18.46), (-1.2, 18.46)], .1, OCRE_P)
            if s != MILIEU_P or k < 0:
                pose([(-.92, 18.48), (.92, 18.48), (.92, 20.2), (-.92, 20.2)], .03, BLANC_P)
                for m in (-.45, .45):
                    pose([(m - .4, 18.56), (m + .4, 18.56), (m + .4, 20.12), (m - .4, 20.12)], .05, VITRE)
                for u in (-.72, -.45, -.18, .18, .45, .72):
                    pose([(u - .015, 18.56), (u + .015, 18.56), (u + .015, 20.12), (u - .015, 20.12)], .07, BLANC_P)
                for z in (19.08, 19.6):
                    pose([(-.85, z - .015), (.85, z - .015), (.85, z + .015), (-.85, z + .015)], .07, BLANC_P)
    s, t = MILIEU_P, 7.95
    pose = lambda q, e, coul: r.face(oriente([(s + u, t + e, z) for u, z in q], (0, 1, 0)), coul)
    pose([(-1.75, 18.1), (1.75, 18.1), (1.75, 18.45), (-1.75, 18.45)], .02, OCRE_P)
    for x, y, z0, z1 in ((1.6, 1.15, 18.45, 18.95), (1.15, .98, 18.95, 19.5), (.98, .98, 19.5, 20.45)):
        pose([(-x, z0), (x, z0), (y, z1), (-y, z1)], .02, CREME_P)
        for k in (1, -1):
            r.face(oriente([(s + k * x, t + .02, z0), (s + k * x, t - .5, z0), (s + k * y, t - .5, z1), (s + k * y, t + .02, z1)], (k, 0, .1)), CREME_P)
    pose([(-1.3, 20.45), (1.3, 20.45), (0, 21.35)], .02, CREME_P)
    for k in (1, -1):
        barre(r, (s + k * 1.32, t - .2, 20.5), (s, t - .2, 21.4), .55, .14, OCRE_P)
        for rayon, coul, e in ((.3, OCRE_P, .05), (.17, CREME_P, .06)):
            q = rond(k * 1.35, 18.72, rayon, 12)
            pose([tuple(x) for x in q], e, coul)
    barre(r, (s - 1.32, t - .2, 20.48), (s + 1.32, t - .2, 20.48), .55, .1, OCRE_P)
    for rayon, coul, e in ((.68, BRUN, .04), (.6, BLANC_P, .05)):
        pose([tuple(x) for x in rond(0, 19.72, rayon, 24)], e, coul)
    for v in np.radians(np.arange(0, 360, 30)):
        x, z = np.cos(v), np.sin(v)
        pose([(x * .47 - z * .025, 19.72 + z * .47 + x * .025), (x * .47 + z * .025, 19.72 + z * .47 - x * .025), (x * .56 + z * .025, 19.72 + z * .56 - x * .025), (x * .56 - z * .025, 19.72 + z * .56 + x * .025)], .06, OMBRE_P)
    for v, l in ((np.radians(150), .32), (np.radians(60), .46)):
        x, z = np.cos(v), np.sin(v)
        pose([(-z * .03, 19.72 + x * .03), (z * .03, 19.72 - x * .03), (x * l, 19.72 + z * l)], .07, OMBRE_P)
    r.fut(rond(s, 6.9, .05, 6), rond(s, 6.9, .03, 6), 20.9, 25.7, BLANC_P, False)

    # Marquise : contour et altitudes au laser ; verre sur nervures, bandeau vert, colonnes jumelles
    m = MILIEU_P
    bord = np.array([(9., 10.7), (8.6, 11.8), (7.8, 12.9), (6.7, 13.7), (5.4, 14.15), (4., 14.2), (2.75, 14.2)])
    haut = np.column_stack([np.linspace(8.2, 2.75, 7), np.full(7, 10.7)])
    centre = [np.array([(x, y) for x in np.linspace(-2.65, 2.65, 9)]) for y in (10.7, 12.3, 13.9, 15.5)]
    centre += [np.array([(x * f, y) for x in np.linspace(-2.65, 2.65, 9)]) for y, f in ((16.6, .93), (17.6, .72), (18.25, .42), (18.5, .1))]
    z_c = lambda q: 12.74 - .72 * np.clip((q[:, 0] / 2.65) ** 2 + np.clip((q[:, 1] - 15.5) / 3., 0, 1) ** 2, 0, 1)
    bandes = [np.c_[q[:, 0] + m, q[:, 1], z_c(q)] for q in centre]
    for u, v in zip(bandes, bandes[1:]):
        for i in range(8):
            q = dessus([u[i], u[i + 1], v[i + 1], v[i]])
            for tri in (q[[0, 1, 2]], q[[0, 2, 3]]):
                surface(r, tri, VERRE_M)
                surface(r, (tri - (0, 0, .05))[::-1], VERRE_M)
        for i in range(1, 8, 1):
            barre(r, u[i] + (0, 0, .02), v[i] + (0, 0, .02), .05, .07, BLANC_P)
    tour = np.concatenate([[x[0] for x in bandes], [x[-1] for x in bandes[::-1]]])
    bande_a_onglets(r, tour - (0, 0, .12), .10, .42, VERT)
    for k in (1, -1):
        e = np.c_[m + k * bord[:, 0], bord[:, 1], np.full(7, 12.02)]
        h = np.c_[m + k * haut[:, 0], haut[:, 1], np.full(7, 12.8)]
        mi = (e + h) / 2 + (0, 0, .16)
        for u, v in ((e, mi), (mi, h)):
            for i in range(6):
                q = dessus([u[i], u[i + 1], v[i + 1], v[i]])
                for tri in (q[[0, 1, 2]], q[[0, 2, 3]]):
                    surface(r, tri, VERRE_M)
                    surface(r, (tri - (0, 0, .05))[::-1], VERRE_M)
            for i in range(7):
                barre(r, u[i] + (0, 0, .02), v[i] + (0, 0, .02), .05, .07, BLANC_P)
        bande_a_onglets(r, e - (0, 0, .10), .10, .36, VERT)
        for x in (5.3, 5.75):
            r.fut(rond(m + k * x, 13.7, .085, 8), rond(m + k * x, 13.7, .07, 8), 7., 12.1, VERT, False)
            r.fut(carre(m + k * x, 13.7, .14, .14), carre(m + k * x, 13.7, .12, .12), 7., 7.35, VERT, False)
        # Tirant : du collier qui tient les deux colonnes jumelles à une patte sur le bandeau de la marquise
        boite(r, *sorted((m + k * 2.4, m + k * 3.)), 10.2, 10.4, 14.54, 14.66, VERT, True)
        boite(r, *sorted((m + k * 2.56, m + k * 2.7)), 12.52, 12.68, 12., 12.16, VERT)
        barre(r, (m + k * 2.7, 10.38, 14.6), (m + k * 2.63, 12.6, 12.12), .05, .05, BLANC_P)
    for i in range(6):                                                       # perron, six marches entre la galerie et la cour
        boite(r, m - 6.5 - .33 * i, m + 6.5 + .33 * i, 10.3, 10.9 + .36 * (i + 1), 6.2, SOL_P - .17 * i, PIERRE)

    # Ailes : murs clairs, fenêtres simples, poteaux sous les petits toits, rives et dessous
    for a, b, bas, haut in murs_ailes_p():
        l = np.hypot(*(b - a))
        u, n = (b - a) / l, np.array([b[1] - a[1], a[0] - b[0]]) / l
        q = lambda x, z, e: (*(a + u * x + n * e), z)
        r.face([q(0, bas, .02), q(l, bas, .02), q(l, haut, .02), q(0, haut, .02)], CREME_P)
        if bas < 8 and l > 5:
            z1 = min(haut - 1.9, 9.5)
            for x in np.arange(1.9, l - 1.4, 3.3):
                r.face([q(x - .62, z1 - 1.5, .04), q(x + .62, z1 - 1.5, .04), q(x + .62, z1, .04), q(x - .62, z1, .04)], BLANC_P)
                for y in (-.29, .29):
                    r.face([q(x + y - .25, z1 - 1.42, .06), q(x + y + .25, z1 - 1.42, .06), q(x + y + .25, z1 - .08, .06), q(x + y - .25, z1 - .08, .06)], VITRE)
    for corps, haut, bas, recul in JUPES_P:
        for p in jupe(corps, haut, bas, recul):
            surface(r, (np.array(p, "f8") - (0, 0, .14))[::-1], BLANC_P)
        q = contour(corps, recul)
        for x, y in zip(q, np.roll(q, -1, 0)):
            r.face([(*x, bas - .2), (*y, bas - .2), (*y, bas + .05), (*x, bas + .05)], BLANC_P)
    for corps, pied, haut in ((JUPES_P[0][0], 4.6, 9.7), (JUPES_P[4][0], 6., 9.7), (JUPES_P[5][0], 6., 10.4)):
        q = contour(corps, 1.85)
        for x, y in zip(q, np.roll(q, -1, 0)):
            for f in np.linspace(0, 1, max(int(np.hypot(*(y - x)) / 3.3), 1) + 1)[:-1]:
                p = x + (y - x) * f
                if p[1] > 32.5:
                    r.fut(carre(*p, .08, .08), carre(*p, .08, .08), pied, haut, VERT, False)
    for corps, z0, _ in AILES_P:
        q = contour(corps, .02)
        for x, y in zip(q, np.roll(q, -1, 0)):
            r.face([(*x, z0 - .22), (*y, z0 - .22), (*y, z0 + .04), (*x, z0 + .04)], BLANC_P)


# ---------- Poste centrale : s vers la rade, t vers l'ouest ; niveaux et bords au laser, façade nord lue sur une photo prise de la rade, de face
POSTE, AXE_O = np.array([227185., 8058744.]), np.array([-.489142, .872204])
ETAGE_O = 3.75                                                               # hauteur d'étage : dalles vues au laser à 16,7, 20,4, 24,2 et 28,2 m
# Socles, toit en pointe de diamant creusé au milieu : bord, puis morceaux (s0, s1, t0, t1) et les plans z = a s + b t + c dont on garde le plus bas
EST_O, OUEST_O, NORD_O = (0., .18, 15.06), (0., -.18, 15.80), (-.2, 0., 20.84)
SUD_E, SUD_O, SUD_S, SUD_N = (0., .19, 15.12), (0., -.19, 15.80), (.213, 0., 17.89), (-.213, 0., 11.09)
SOCLES_O = [((8.6, 38.7, -10.9, -4.8), (EST_O, NORD_O)), ((8.6, 38.7, 8.4, 14.2), (OUEST_O, NORD_O)), ((25., 38.7, -4.8, 8.4), (EST_O, OUEST_O, NORD_O, (.205, 0., 8.22))),
            ((8.6, 15.4, -4.8, 8.4), (EST_O, OUEST_O, (0., 0., 14.1), (-.19, 0., 16.34))), ((5., 8.6, 2., 14.2), (OUEST_O, (0., 0., 14.1))),
            ((-22.8, -10.4, -10.9, 14.7), (SUD_E, SUD_O, SUD_S, SUD_N))]
BERCEAU_O = (20.2, 4.8, -4.8, 8.4, 14.55, 1.)                                # verrière cintrée : axe, demi-largeur, bouts, altitude des bords, flèche
# Bandeaux inclinés de bardeaux : contour du bas (s0, s1, t0, t1), recul du haut, altitudes du bas et du haut, côtés présents
BANDEAUX_O = [((5., 40.45, -12.7, 16.), 1.4, 12.65, 14.4, "s1 t0 t1"), ((21., 40.4, -12.7, -8.), 1.3, 8.45, 9.8, "s1 t0"), ((8.6, 21., -12.7, -8.), 1.3, 9.4, 10.75, "s1 t0"),
              ((5., 40.4, 9., 16.), 1.3, 8.45, 9.8, "s1 t1"), ((21., 40.4, -12.7, 16.), 1.3, 5.45, 6.75, "s1 t0 t1"), ((8.6, 21., -12.7, -8.), 1.3, 6.25, 7.55, "s1 t0"), ((5., 21., 9., 16.), 1.3, 5.45, 6.75, "t1"),
              ((38., 44.6, -8., 12.), 1.4, 9.15, 10.95, "s1 t0 t1"), ((38., 44.6, -8., 12.), 1.3, 5.45, 6.8, "s1 t0 t1"),
              ((-24.6, -10.4, -12.8, 16.5), 1.5, 11.25, 13.2, "s0 t0 t1"), ((-24.6, -10.4, -12.8, 16.5), 1.5, 6.3, 8., "s0 t0 t1"),
              ((-10.6, 8.2, -16.1, -13.), 1.35, 11.2, 13.2, "t0"), ((-10.6, 8.2, -16.1, -13.), 1.35, 7., 8.5, "t0"), ((-10.4, 7.9, -16.05, -13.), 1.3, 28.2, 30.1, "t0"),
              ((5., 10., -12.4, 3.8), 1.55, 27.9, 30., "s1 t0 t1"), ((-9., 5.95, 1.2, 17.05), 1.45, 31.35, 33.55, "s0 s1 t1"), ((-9., 0., -12.35, 1.2), 1.6, 31.25, 33.55, "s0 t0")]
# Corps : s0, s1, t0, t1, pied, dessus
CORPS_O = [(-10.4, 5., -13.8, 16.7, 12.5, 28.2), (-10.4, 5.2, 16.7, 18.5, 1., 28.2), (-10.8, 8.2, -15.5, -13.8, 1., 28.2), (5., 7.9, -13.8, -10.6, 12.5, 28.4), (5., 8.6, -10.6, 2., 12.5, 27.95),
           (-7.4, 4.5, 1.2, 15.6, 28.2, None), (-7.4, 0., -10.6, 1.2, 28.2, None), (-22.6, -10.4, -10.9, 14.6, 1., None), (5., 38.5, -10.9, 14., 1., None), (38.5, 43., -7., 11., 1., 9.9),
           (0., 4.5, -2., 1.2, 28., 31.2), (1.6, 6.5, -8.1, -2.3, 27.9, 31.35)]
CUVE_O = (1.6, 6.5, -8.1, -2.3, .35, 33.45)                                  # enceinte technique à ciel ouvert : bords, épaisseur, dessus du mur
# Dessus plats derrière les bandeaux
COURONNES_O = [(38.5, 39.05, -11.3, 14.6, 14.4), (8.6, 38.5, -11.3, -10.85, 14.4), (5., 38.5, 14.1, 14.6, 14.4), (-23.1, -22.8, -11.3, 15., 13.2), (-22.8, -10.4, -11.3, -10.9, 13.2), (-22.8, -10.4, 14.6, 15., 13.2),
               (-7.55, -6.8, -10.75, 15.6, 33.55), (3.7, 4.5, 1.9, 15.6, 33.55), (-6.8, 3.7, 15., 15.6, 33.55), (-6.8, 0., -10.75, -10.1, 33.55), (-10.4, 7.9, -14.75, -14.3, 30.1),
               (41.9, 43.2, -6.6, 10.6, 10.95), (-9.6, -8.6, -10.6, 15.6, 28.82), (-10.4, 5., 18.2, 18.8, 29.4)]


def bandeau(b, recul, z0, z1, cotes):
    """Pans inclinés d'un bandeau de bardeaux : (polygone, dehors)."""
    s0, s1, t0, t1 = b
    e = {k: recul * (k in cotes) for k in ("s0", "s1", "t0", "t1")}
    bas = np.array([(s1, t0), (s1, t1), (s0, t1), (s0, t0)])
    haut = np.array([(s1 - e["s1"], t0 + e["t0"]), (s1 - e["s1"], t1 - e["t1"]), (s0 + e["s0"], t1 - e["t1"]), (s0 + e["s0"], t0 + e["t0"])])
    r = []
    for i, k in enumerate(("s1", "t1", "s0", "t0")):
        if k in cotes:
            j = (i + 1) % 4
            r.append(np.array([(*bas[i], z0), (*bas[j], z0), (*haut[j], z1), (*haut[i], z1)]))
    return r


def volume_poste():
    """Faces (toit ?, anneaux) : deux socles à toit plissé, tour et ses avancées, bandeaux de bardeaux, dessus des corps."""
    r = M.Repere(None, *POSTE, AXE_O)
    faces = []

    def ajouter(toit, p):
        faces.append((toit, [r.monde(dessus(p) if toit else p)]))
    for (s0, s1, t0, t1), plans in SOCLES_O:
        for i, g in enumerate(np.array(plans)):
            p = np.array([(s0, t0), (s1, t0), (s1, t1), (s0, t1)])
            for k, h in enumerate(np.array(plans)):
                p = demi_plan(p, h - g) if k != i else p
            if len(p) > 2:
                ajouter(True, np.c_[p, altitude(p, g)])
    s, m, t0, t1, z, f = BERCEAU_O
    q = [(s + m * u, z + f * (1 - u * u)) for u in np.linspace(-1, 1, 9)]
    for a, b in zip(q, q[1:]):                                               # verrière en berceau du socle nord et ses joues
        ajouter(True, [(a[0], t, a[1]) if k else (b[0], t, b[1]) for t, k in ((t0, 1), (t0, 0), (t1, 0), (t1, 1))])
    for t, sens in ((t0, 1), (t1, -1)):
        p = [(q[0][0], t, 13.2), (q[-1][0], t, 13.2)] + [(u, t, v) for u, v in q[::-1]]
        ajouter(False, p[::sens])
    for u, sens in ((q[0][0], 1), (q[-1][0], -1)):
        ajouter(False, [(u, t1, 13.2), (u, t0, 13.2), (u, t0, z), (u, t1, z)][::sens])
    for j in BANDEAUX_O:
        for p in bandeau(*j):
            ajouter(True, p)
    for s0, s1, t0, t1, bas, haut in CORPS_O:
        c = [(s1, t0), (s1, t1), (s0, t1), (s0, t0)]
        for p, q in zip(c, c[1:] + c[:1]):
            z = haut or (31.6 if bas > 20 else 13.3)
            ajouter(False, [(*p, bas), (*q, bas), (*q, z), (*p, z)])
        if haut:
            ajouter(True, [(*p, haut) for p in c])
    ajouter(True, [(5., -1.9, 30.), (8.4, -1.9, 30.), (8.4, 2.2, 30.), (5., 2.2, 30.)])
    ajouter(True, [(-7.4, -10.7, 31.93), (0., -10.7, 33.13), (0., 1.2, 33.13), (-7.4, 1.2, 31.93)])          # toits à faible pente derrière le couronnement
    ajouter(True, [(-7.4, 1.2, 31.9), (-.6, 1.2, 33.), (-.6, 15.6, 33.), (-7.4, 15.6, 31.9)])
    ajouter(True, [(-.6, 1.2, 33.), (4.4, 1.2, 31.98), (4.4, 15.6, 31.98), (-.6, 15.6, 33.)])
    s0, s1, t0, t1, e, z = CUVE_O
    for s0, s1, t0, t1, z in COURONNES_O + [(s0, s0 + e, t0, t1, z), (s1 - e, s1, t0, t1, z), (s0 + e, s1 - e, t0, t0 + e, z), (s0 + e, s1 - e, t1 - e, t1, z)]:    # dessus plats des acrotères
        ajouter(True, [(s1, t0, z), (s1, t1, z), (s0, t1, z), (s0, t0, z)])
    return faces


def ecart_poste():
    def garde(s, t, z):
        return (((s > -24.4) & (s < -9) & (abs(t - 1.8) < 14.5)) | ((s > 9.5) & (s < 40.2) & (t > -12.6) & (t < 15.6)) | ((abs(s + .4) < 10.6) & (t > -15.4) & (t < 18.4))) & (z > 11.5) & (z < 34)
    return M.ecart(volume_poste(), POSTE, M.Repere(None, *POSTE, AXE_O).a, garde)


def poste(tas):
    """Habillage de la Poste. Photo libre de 2016 prise de la rade, façade nord vue de face ; vues de rue de 2019 pour les teintes de l'est.
    Déduits : les façades est et ouest, la façade sud (ses lames verticales tous les 4 m sont au laser), le rez-de-chaussée. L'enseigne du toit n'est pas copiée."""
    r = M.Repere(tas, *POSTE, AXE_O)
    BARDEAU_O, BARDEAU_S, BRUN_O, CREME_O, PANNEAU, BLANC_O, OCRE_O, CADRE = (10, 8, 8, 255), (17, 10, 9, 255), (30, 14, 17, 255), (158, 142, 116, 255), (142, 136, 128, 255), (172, 172, 170, 255), (126, 84, 34, 255), (30, 22, 20, 255)
    for j in BANDEAUX_O:
        couleur = BARDEAU_O if j[2] > 20 else BARDEAU_S                       # ceux du haut sont noircis
        for p in bandeau(*j):
            n = max(int(round(np.linalg.norm(p[3] - p[0]) / .4)), 1)
            for i in range(n):                                               # rangs de bardeaux
                a, b = i / n, (i + 1) / n
                q = np.array([p[0] + (p[3] - p[0]) * a, p[1] + (p[2] - p[1]) * a, p[1] + (p[2] - p[1]) * b, p[0] + (p[3] - p[0]) * b])
                d = np.cross(q[1] - q[0], q[3] - q[0])
                d /= np.linalg.norm(d)
                surface(r, q + d * np.array([.07, .07, .03, .03])[:, None], couleur)
                surface(r, [q[0] + d * .03, q[1] + d * .03, q[1] + d * .07, q[0] + d * .07], couleur)
            e = p[1] - p[0]
            n = np.array([e[1], -e[0], 0]) / np.hypot(*e[:2])
            q = [p[0] + n * .03 - (0, 0, .28), p[1] + n * .03 - (0, 0, .28), p[1] + n * .03 + (0, 0, .06), p[0] + n * .03 + (0, 0, .06)]
            r.face(q, BRUN_O)
            r.face([p[1] - (0, 0, .28), p[0] - (0, 0, .28), p[0] - n * 1.6 - (0, 0, .28), p[1] - n * 1.6 - (0, 0, .28)], CREME_O)
            r.face([p[2] + (0, 0, .05), p[3] + (0, 0, .05), p[3] - n * .3 + (0, 0, .05), p[2] - n * .3 + (0, 0, .05)][::-1], BLANC_O)
            r.face([p[2] - n * .3 + (0, 0, .05), p[3] - n * .3 + (0, 0, .05), p[3] - n * .3 - (0, 0, 1.3), p[2] - n * .3 - (0, 0, 1.3)][::-1], CREME_O)

    def mur(a, b, dehors):
        """place(x, z, e) sur le mur qui va de a à b, orienté vers dehors."""
        a, b = np.array(a, "f8"), np.array(b, "f8")
        l = np.hypot(*(b - a))
        u = (b - a) / l

        def pan(x0, x1, z0, z1, e, coul):
            r.face(oriente([(*(a + u * x + np.array(dehors[:2]) * e), z) for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))], dehors), coul)
        return l, pan

    def lame(s0, s1, t, z0, z1, coul, e=.11):
        q = [(s1, t - e), (s1, t + e), (s0, t + e), (s0, t - e)]
        r.fut(q, q, z0, z1, coul)

    # Façades à bandes : allège claire, vitrage, bandeau brun ; lames verticales tous les 4,05 m
    for a, b, n, lames, s0, s1 in (((5., 2.), (5., 16.7), (1, 0, 0), [5.3, 9.35, 13.4], 5., 5.55), ((-10.4, -13.8), (-10.4, 16.7), (-1, 0, 0), [-10.9, -6.85, -2.8, 1.25, 5.3, 9.35, 13.4], -10.95, -10.4)):
        l, pan = mur(a, b, n)
        for k in range(4):
            z = 13.15 + ETAGE_O * k
            pan(0, l, z, z + 1.05, .06, CREME_O)
            pan(0, l, z + 1.05, z + 2.85, .02, VITRE)
            pan(0, l, z + 2.85, z + ETAGE_O, .04, BRUN_O)
            for x in np.arange(.7, l, 1.35):
                pan(x - .03, x + .03, z + 1.05, z + 2.85, .05, CADRE)
        pan(0, l, 28.15, 29.35, .06, CREME_O)
        for t in lames:
            lame(s0, s1, t, 13.2, 29.5, CREME_O)
    # Dernier étage en retrait : vitrages entre trumeaux clairs
    for a, b, n in (((4.5, 1.2), (4.5, 15.6), (1, 0, 0)), ((-7.4, -10.5), (-7.4, 15.6), (-1, 0, 0)), ((-7.4, 15.6), (4.5, 15.6), (0, 1, 0)), ((-7.4, -10.5), (-.2, -10.5), (0, -1, 0))):
        l, pan = mur(a, b, n)
        pan(0, l, 28.2, 31.6, .03, CREME_O)
        for x in np.arange(.4, l - 2.2, 4.05):
            w = min(3.6, l - x - .4)
            pan(x, x + w, 29.5, 31., .05, VITRE)
            for y in np.arange(x + 1.2, x + w - .2, 1.2):
                pan(y - .03, y + .03, 29.5, 31., .07, CADRE)
    l, pan = mur((-.2, -10.5), (-.2, 1.2), (1, 0, 0))
    pan(0, l, 28.2, 33.6, .03, CREME_O)
    # Bloc nord aveugle : panneaux clairs striés, deux colonnes de fenêtres
    l, pan = mur((8.6, -10.6), (8.6, 2.), (1, 0, 0))
    pan(0, l, 12.8, 28.2, .02, PANNEAU)
    for x in np.arange(.3, l, .3):
        pan(x - .012, x + .012, 12.8, 28.2, .03, (112, 107, 100, 255))
    for x0, x1, baies in ((2.7, 3.85, ((26.35, 26.9), (22.7, 25.25), (18.95, 21.3), (16.4, 17.7))), (8.5, 9.95, ((24.55, 26.9), (20.8, 23.2), (17.05, 19.45)))):
        pan(x0 - .22, x1 + .1, 12.8, 28., .04, BLANC_O)
        for z0, z1 in baies:
            pan(x0, x1, z0, z1, .06, VITRE)
            pan(x0, x1, z1 - .42, z1 - .36, .08, CADRE)
    for a, b, n in (((8.6, 2.), (5., 2.), (0, 1, 0)), ((7.9, -10.6), (8.6, -10.6), (0, -1, 0))):
        l, pan = mur(a, b, n)
        pan(0, l, 12.8, 28.2, .02, PANNEAU)
    l, pan = mur((7.9, -13.8), (7.9, -10.6), (1, 0, 0))
    pan(0, l, 12.8, 25., .02, BLANC_O)
    pan(0, l, 25., 28.2, .05, BARDEAU_O)
    # Avancées est et ouest : bouts ocre, fentes vitrées à chaque étage
    for (s0, s1, t0, t1, *_), k in ((CORPS_O[1], 1), (CORPS_O[2], -1)):
        for s, n in ((s1, 1), (s0, -1)):
            l, pan = mur((s, t0), (s, t1), (n, 0, 0))
            pan(0, l, 1., 29.3, .04, OCRE_O)
            pan(l / 2 - .35, l / 2 + .35, 1., 28.2, .16, OCRE_O)
            for x, m in ((l / 2 - .35, -1), (l / 2 + .35, 1)):
                t = t0 + x
                r.face(oriente([(s + n * .04, t, 1.), (s + n * .16, t, 1.), (s + n * .16, t, 28.2), (s + n * .04, t, 28.2)], (0, m, 0)), OCRE_O)
        t = t1 if k > 0 else t0
        l, pan = mur((s0, t), (s1, t), (0, k, 0))
        pan(0, l, 1., 29.3, .02, CREME_O)
        pan(0, l, 27.7, 29.35, .1, BARDEAU_O)
        for e in range(7):
            z = 1.9 + ETAGE_O * e
            for x in np.arange(1.7, l - 1., 2.6):
                pan(x - .4, x + .4, z + 1.1, z + 2.9, .05, VITRE)
            if e:
                pan(0, l, z - .1, z + .12, .09, PANNEAU)
    boite(r, -.03, 4.53, -2.03, 1.2, 28., 31.23, CREME_O)
    s0, s1, t0, t1, e, z = CUVE_O
    for a, b, c, d in ((s0, s0 + e, t0, t1), (s1 - e, s1, t0, t1), (s0 + e, s1 - e, t0, t0 + e), (s0 + e, s1 - e, t1 - e, t1)):
        boite(r, a, b, c, d, 27.95, z + .02, CREME_O)
    # Socles : vitrages sombres entre poteaux ocre, sous chaque bandeau
    for s0, s1, t0, t1, bas, haut in (CORPS_O[7], CORPS_O[8], CORPS_O[9]):
        c = [(s1, t0), (s1, t1), (s0, t1), (s0, t0)]
        for i, n in enumerate(((1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0))):
            if s0 == 5. and i == 2 or s0 < -20 and i == 0 or s0 == 38.5 and i == 2:
                continue
            l, pan = mur(c[i], c[(i + 1) % 4], n)
            z = haut or 13.
            pan(0, l, 1., z, .02, VITRE)
            for h in (4.9, 8.6, 12.3):
                if h < z:
                    pan(0, l, h - .5, h + .5, .05, CREME_O)
            for x in np.r_[np.arange(.25, l - 1.5, 4.05), l - .25]:
                pan(x - .25, x + .25, 1., z, .12, OCRE_O)
            for x in np.arange(1.6, l, 1.35):
                pan(x - .03, x + .03, 1., z, .06, CADRE)
    surface(r, [(38.5, -7., 9.95), (43., -7., 9.95), (43., 11., 9.95), (38.5, 11., 9.95)], PANNEAU)


HABILLAGES = [gare, assemblee, presidence, poste]
VOLUMES = {"gare": (volume_gare, ecart_gare), "assemblee": (volume_assemblee, ecart_assemblee), "presidence": (volume_presidence, ecart_presidence), "poste": (volume_poste, ecart_poste)}


def poser(tas):
    for f in HABILLAGES:
        f(tas)


if __name__ == "__main__":
    for f in HABILLAGES:
        tas = M.R.Tas("essai")
        f(tas)
        print(f.__name__, sum(len(x[1]) for d in tas.d.values() for l in d.values() for x in l), "triangles", VOLUMES.get(f.__name__, (0, lambda: "volume inchangé"))[1]())
