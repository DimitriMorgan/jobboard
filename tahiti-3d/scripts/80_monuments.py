"""Monuments modelés un par un, d'après les points laser. La cathédrale Notre-Dame, la mairie, le Centre Vaima, le temple de Paofai, la trémie du boulevard Pomare et les ouvrages d'amarrage.

La reconstruction automatique des toits perd les pointes fines. Ici, chaque cote en hauteur et en largeur du clocher vient des points
LiDAR de 2015 (fût carré, corniches, tambour, flèche, croix). Le dessin (baies en ogive, horloge, pinacles) et les couleurs viennent de
photos libres (Wikimedia Commons, voir refs/index.csv), à l'oeil. Rien n'est copié dans l'application.
Les volumes de MODELES remplacent dans 33_batiments.py ceux, bosselés, de la reconstruction automatique : on clique et on marche dessus.
La gare maritime, l'Assemblée, la Présidence et la Poste centrale sont dans 86_monuments_2.py, les passerelles de la gare dans 86b_passerelles.py ; elles sortent d'ici avec les autres.
Sorties : produits/gltf/habillage/SM_monuments_*.glb, produits/gltf/habillage_monuments.json
Usage : python scripts/80_monuments.py            (« ecart » en plus : compare les volumes aux points laser)
"""
import importlib
import sys

import numpy as np
import rasterio
import shapely
from scipy import ndimage as ndi

from commun import CARRE, CARRE_X0, CARRE_Y0, PRODUITS

R = importlib.import_module("78_rues")
JAUNE, BLANC, ROUGE, BRIQUE, GRIS, NOIR, VITRE = ((150, 113, 47, 255), (180, 178, 169, 255), (42, 10, 8, 255), (52, 17, 11, 255), (92, 100, 106, 255), (7, 7, 8, 255), (22, 26, 30, 255))


class Repere:
    """Axes du bâtiment : s vers la façade, t vers la gauche en la regardant de dehors, z l'altitude."""
    def __init__(self, tas, est, nord, axe):
        self.tas, self.c = tas, np.array([est, nord])
        self.a = np.array(axe) / np.hypot(*axe)
        self.b = np.array([-self.a[1], self.a[0]])

    def monde(self, p):
        p = np.asarray(p, "f8").reshape(-1, 3)
        return np.c_[self.c + p[:, :1] * self.a + p[:, 1:2] * self.b, p[:, 2]]

    def face(self, points, couleur, matiere="Monument"):
        """Polygone plan convexe, points dans l'ordre, vu du côté où ils tournent à gauche."""
        p = self.monde(points)
        matiere = "Vitre" if couleur is VITRE else matiere
        n = np.cross(p[1] - p[0], p[2] - p[0])
        if np.linalg.norm(n) < 1e-9:
            n = np.cross(p[2] - p[0], p[3] - p[0])
        n /= np.linalg.norm(n)
        u = np.r_[self.a, 0] if abs(n[:2] @ self.a) < .7 else np.r_[self.b, 0]
        k = len(p)
        tri = np.array([(0, i, i + 1) for i in range(1, k - 1)])
        self.tas.ajouter(matiere, p, tri, np.tile(n, (k, 1)), np.c_[p @ u, p[:, 2] if abs(n[2]) < .9 else p @ np.r_[self.b, 0]], couleur)

    def fut(self, bas, haut, z0, z1, couleur, dessus=True, matiere="Monument"):
        """Volume entre deux contours de même nombre de points (s, t), tournant à gauche vus du dessus."""
        bas, haut = np.asarray(bas, "f8"), np.asarray(haut, "f8")
        n = len(bas)
        for i in range(n):
            j = (i + 1) % n
            q = [(*bas[i], z0), (*bas[j], z0), (*haut[j], z1), (*haut[i], z1)]
            self.face(q if np.hypot(*(haut[i] - haut[j])) > 1e-6 else q[:3], couleur, matiere)
        if dessus:
            self.face([(*x, z1) for x in haut], couleur, matiere)
            self.face([(*x, z0) for x in bas[::-1]], couleur, matiere)

    def ogive(self, plan, axe, z0, largeur, hauteur, couleur, sortie, cote=1):
        """Baie en arc brisé plaquée sur un mur. plan : « s » ou « t » constant, axe : position le long du mur."""
        genre, v = plan
        l = largeur / 2
        a = np.linspace(0, np.pi / 3, 9)
        droit = hauteur - 2 * l * np.sin(np.pi / 3)
        arc = [(l - 2 * l + 2 * l * np.cos(x), droit + 2 * l * np.sin(x)) for x in a]
        contour = [(-l, 0), (l, 0)] + arc + [(-x, y) for x, y in arc[::-1][1:]]
        pts = [((v + cote * sortie, axe + x * cote, z0 + y) if genre == "s" else (axe - x * cote, v + cote * sortie, z0 + y)) for x, y in contour]
        self.face(pts, couleur)


def tourne(a, b):
    """Positif si b tourne à gauche de a."""
    return a[0] * b[1] - a[1] * b[0]


def carre(cs, ct, ds, dt):
    return [(cs + ds, ct - dt), (cs + ds, ct + dt), (cs - ds, ct + dt), (cs - ds, ct - dt)]


def rond(cs, ct, r, n=8):
    a = (np.arange(n) + .5) * 2 * np.pi / n
    return np.c_[cs + r * np.cos(a), ct + r * np.sin(a)]


def balustrade(r, a, b, z0, z1=None):
    """Balustres et main courante de a vers b ; z1 : altitude à l'autre bout, pour l'escalier."""
    a, b, z1 = np.array(a, "f8"), np.array(b, "f8"), z0 if z1 is None else z1
    L = np.hypot(*(b - a))
    u, n = (b - a) / L, np.array([-(b - a)[1], (b - a)[0]]) / L
    for bas, haut, e in ((.02, .12, .11), (.86, .98, .13)):
        c = [a - n * e, b - n * e, b + n * e, a + n * e]
        z = [z0, z1, z1, z0]
        for k in range(4):
            j = (k + 1) % 4
            r.face([(*c[k], z[k] + bas), (*c[j], z[j] + bas), (*c[j], z[j] + haut), (*c[k], z[k] + haut)], BLANC)
        r.face([(*c[k], z[k] + haut) for k in range(4)], BLANC)
    for x in np.arange(.2, L - .1, .27):
        p, z = a + u * x, z0 + (z1 - z0) * x / L
        r.fut(rond(*p, .045, 6), rond(*p, .085, 6), z + .12, z + .36, BLANC, False)
        r.fut(rond(*p, .085, 6), rond(*p, .04, 6), z + .36, z + .86, BLANC, False)


def cathedrale(tas):
    # Centre, axe et cotes relevés sur 15 400 points laser. s = 28,2 : le mur de façade. Faîte de la nef à 18,1 m, gouttière à 12,0 m.
    r = Repere(tas, 227487.9, 8058832.4, (-.903, .429))
    F, S, T, SOL = 28.22, 25.45, .1, 2.45
    # Fût carré, de la façade à la première corniche
    r.fut(carre(S, T, 2.80, 2.52), carre(S, T, 2.80, 2.52), 12., 21.2, JAUNE)
    for s, t in carre(S, T, 2.78, 2.50):                                   # chaînes d'angle blanches
        r.fut(carre(s, t, .26, .26), carre(s, t, .26, .26), 14., 21.2, BLANC)
    for z0, z1, d in ((21.2, 21.45, 3.12), (21.45, 21.95, 2.72), (21.95, 22.12, 2.95), (22.12, 22.6, 2.72), (22.6, 22.8, 2.98), (22.8, 23.2, 2.74), (23.2, 23.5, 3.28)):
        r.fut(carre(S, T, d, d), carre(S, T, d, d), z0, z1, BLANC)
    for s, t in carre(S, T, 2.75, 2.75):                                   # pinacles
        r.fut(carre(s, t, .22, .22), carre(s, t, .20, .20), 23.5, 24.1, BLANC)
        r.fut(carre(s, t, .20, .20), carre(s, t, 1e-7, 1e-7), 24.1, 24.75, BLANC, False)
    # Tambour à huit pans, abat-sons gris, lanterne, corniches
    r.fut(rond(S, T, 1.98), rond(S, T, 1.86), 23.5, 28.35, BLANC)
    o = rond(S, T, 1.0)
    for i in range(8):
        a, b = o[i] - (S, T), o[(i + 1) % 8] - (S, T)
        m, l = (a + b) / 2, (b - a) / np.hypot(*(b - a))
        n = m / np.hypot(*m)
        for z0, z1, d in ((24.3, 27.9, 1.86), (28.65, 29.85, 1.735)):
            c = np.array([S, T]) + n * d
            r.face([(*(c - l * .47), z0), (*(c + l * .47), z0), (*(c + l * .47), z1), (*(c - l * .47), z1)], GRIS)
    r.fut(rond(S, T, 2.15), rond(S, T, 2.15), 28.35, 28.55, BLANC)
    r.fut(rond(S, T, 1.82), rond(S, T, 1.82), 28.55, 29.95, BLANC)
    r.fut(rond(S, T, 2.12), rond(S, T, 2.12), 29.95, 30.2, BLANC)
    # Flèche, bague, pointe, croix
    r.fut(rond(S, T, 2.0), rond(S, T, .55), 30.2, 38.5, ROUGE)
    r.fut(rond(S, T, .85), rond(S, T, .85), 38.5, 38.65, ROUGE)
    r.fut(rond(S, T, .50), rond(S, T, .10), 38.65, 41.1, ROUGE)
    r.fut(carre(S, T, .06, .06), carre(S, T, .05, .05), 41.1, 44.2, NOIR)
    r.fut(carre(S, T, .05, .75), carre(S, T, .05, .75), 43.0, 43.12, NOIR)
    # Façade : pignon, chaînages, trois baies, portail, horloge. Posée 6 cm devant le mur mesuré.
    f = F + .06
    contour = [(f, -6.9, SOL - .5), (f, 7.1, SOL - .5), (f, 7.1, 12.2), (f, T, 18.2), (f, -6.9, 12.2)]
    r.face(contour, JAUNE)
    for t0, t1 in ((-6.9, -5.9), (6.1, 7.1)):
        r.fut([(f + .28, t0), (f + .28, t1), (f - .4, t1), (f - .4, t0)], [(f + .22, t0), (f + .22, t1), (f - .4, t1), (f - .4, t0)], SOL - .5, 12.4, BLANC)
    for z0, z1, d in ((SOL - .5, SOL + .7, .16), (11.95, 12.25, .22)):     # soubassement et bandeau
        r.fut([(f + d, -6.9), (f + d, 7.1), (f, 7.1), (f, -6.9)], [(f + d, -6.9), (f + d, 7.1), (f, 7.1), (f, -6.9)], z0, z1, BLANC)
    for t0, t1 in ((-6.9, T), (7.1, T)):                                   # rives du pignon
        a, b = np.array([t0, 12.2]), np.array([t1, 18.2])
        e = np.array([0, .32])
        q = [(f + .14, *a), (f + .14, *b), (f + .14, *(b + e)), (f + .14, *(a + e))]
        r.face(q if t0 < t1 else q[::-1], BLANC)
    for t in (-4.3, 4.5):
        r.ogive(("s", f), t, 5.6, 1.75, 4.5, BRIQUE, .04)
        r.ogive(("s", f), t, 5.9, 1.10, 3.8, VITRE, .07)
    for k, (l, h) in enumerate(((3.6, 6.2), (3.0, 5.7), (2.5, 5.2))):      # portail à trois voussures
        r.ogive(("s", f), T, SOL, l, h, BLANC if k != 1 else (150, 148, 140, 255), .18 - .05 * k + .03 * (k == 2))
    r.ogive(("s", f), T, SOL, 1.9, 4.3, NOIR, .20)
    r.ogive(("s", f), T, 13.0, 2.7, 5.6, BRIQUE, .10)
    r.ogive(("s", f), T, 13.4, 1.9, 4.8, VITRE, .14)
    for cote, plan in ((1, ("s", S + 2.8)), (-1, ("s", S - 2.8))):         # horloge
        disque = [(plan[1] + cote * .06, T + cote * .72 * np.cos(a), 20.1 + .72 * np.sin(a)) for a in np.arange(16) * np.pi / 8]
        r.face(disque, BLANC)
        cadran = [(x + cote * .02, T + (t - T) * .8, 20.1 + (z - 20.1) * .8) for x, t, z in disque]
        r.face(cadran, (70, 66, 58, 255))
    # Longs pans : jaune, contreforts blancs et lancettes, devant les murs mesurés de la nef
    for mur, cote in ((7.45, 1), (-7.12, -1)):
        pts = [(0., mur + cote * .05, SOL - .5), (27.9, mur + cote * .05, SOL - .5), (27.9, mur + cote * .05, 11.9), (0., mur + cote * .05, 11.9)]
        r.face(pts[::-1] if cote > 0 else pts, JAUNE)
        for s in np.arange(1.2, 28, 4.35):
            q = [(s - .35, mur), (s + .35, mur), (s + .35, mur + cote * .75), (s - .35, mur + cote * .75)]
            h = [(s - .35, mur), (s + .35, mur), (s + .35, mur + cote * .45), (s - .35, mur + cote * .45)]
            r.fut(q if cote > 0 else q[::-1], h if cote > 0 else h[::-1], SOL - .5, 10.6, BLANC)
        for s in np.arange(1.2, 24, 4.35) + 2.17:
            r.ogive(("t", mur + cote * .05), s, 5.4, 1.6, 4.4, BRIQUE, .04, cote)
            r.ogive(("t", mur + cote * .05), s, 5.7, 1.0, 3.7, VITRE, .07, cote)


# ---------- mairie : a le long de la façade vers l'est, o vers le nord ; cotes lues sur 150 000 points laser de 2015
MAIRIE, LONG = np.array([227593.05, 8059158.42]), np.array([.99854, -.054])
A, O0, O1 = 23.25, -6.3, 9.3                                                # corps, sous la cassure du toit
SOL_M, REZ, ETAGE_M, CORNICHE = 3.0, 6.05, 10.25, 13.75                     # planchers et dessous de l'avant-toit
LUCARNES = [-.2 + k * 3.51 for k in range(-5, 6)]
OCRE, CREME = (140, 92, 42, 255), (165, 150, 118, 255)


def volume_mairie():
    """Faces (toit ?, anneaux) du volume : corps, socle des galeries, toit à croupes et égout relevé, avancée, lucarnes, flèche du clocheton."""
    N = np.array([-LONG[1], LONG[0]])
    faces = []

    def ajouter(toit, *p):
        p = np.array(p, "f8")
        faces.append((toit, [np.c_[MAIRIE + p[:, :1] * LONG + p[:, 1:2] * N, p[:, 2]]]))

    def murs(c, z0, z1):
        for (a0, b0), (a1, b1) in zip(c, c[1:] + c[:1]):
            ajouter(False, (a0, b0, z0), (a1, b1, z0), (a1, b1, z1), (a0, b0, z1))
    socle = [(-26.3, -9.5), (-5.9, -9.5), (-5.9, -12.5), (6.0, -12.5), (6.0, -9.5), (26.2, -9.5), (26.2, 12.6), (-26.3, 12.6)]
    murs(socle, SOL_M - .8, REZ - .05)
    ajouter(False, *[(*c, REZ - .05) for c in socle])                       # plancher de la galerie, pas un toit
    murs([(-A, O0), (A, O0), (A, O1), (-A, O1)], REZ - .1, 14.6)
    e, b, f0, f1 = [(-27.2, -10.5), (27.0, -10.5), (27.0, 13.5), (-27.2, 13.5)], [(-A, O0), (A, O0), (A, O1), (-A, O1)], (-16.1, 1.5, 22.4), (15.9, 1.5, 22.4)
    for i in range(4):                                                     # égout, puis versants
        j = (i + 1) % 4
        ajouter(True, (*e[i], 13.9), (*e[j], 13.9), (*b[j], 15.5), (*b[i], 15.5))
    ajouter(True, (*b[0], 15.5), (*b[1], 15.5), f1, f0)
    ajouter(True, (*b[2], 15.5), (*b[3], 15.5), f0, f1)
    ajouter(True, (*b[1], 15.5), (*b[2], 15.5), f1)
    ajouter(True, (*b[3], 15.5), (*b[0], 15.5), f0)
    ajouter(True, (-6.7, -13.4, 13.9), (6.7, -13.4, 13.9), (5., -9.9, 15.5), (-5., -9.9, 15.5))         # avancée centrale
    ajouter(True, (-5., -9.9, 15.5), (5., -9.9, 15.5), (5., O0, 15.5), (-5., O0, 15.5))
    ajouter(True, (-6.7, O0, 13.9), (-6.7, -13.4, 13.9), (-5., -9.9, 15.5), (-5., O0, 15.5))
    ajouter(True, (6.7, -13.4, 13.9), (6.7, O0, 13.9), (5., O0, 15.5), (5., -9.9, 15.5))

    def lucarne(vers, bord, large, faite, recul, penche):
        """vers : place (le long du bord, vers le dehors) -> (a, o). bord : distance du mur au bout du débord."""
        rive = 17.4
        ajouter(True, *[(*vers(x, y), z) for x, y, z in ((-large, .75, rive), (large, .75, rive), (0, .75 - recul, faite))])
        fond, haut = -(rive - 15.5) / penche - .1, -(faite - 15.5) / penche - .1
        for s in (1, -1):
            q = [(s * large, .75, rive), (s * large, fond, rive), (0, haut, faite), (0, .75 - recul, faite)]
            ajouter(True, *[(*vers(x, y), z) for x, y, z in (q if s > 0 else q[::-1])])
    pente, bout = 6.9 / 7.8, 6.9 / 7.25
    for c in LUCARNES:
        if abs(c) > 5:
            lucarne(lambda x, y: (c + x, O0 - y), .75, 1.4, 18.7, 1.35, pente)
        lucarne(lambda x, y: (c - x, O1 + y), .75, 1.4, 18.7, 1.35, pente)
    lucarne(lambda x, y: (x - .2, O0 - y), .75, 3.6, 20., 2.7, pente)
    for c in (-.35, 3.35):
        lucarne(lambda x, y: (A + y, c + x), .75, 1.4, 18.7, 1.35, bout)
        lucarne(lambda x, y: (-A - y, c - x), .75, 1.4, 18.7, 1.35, bout)
    o = rond(-.2, 1.5, 2.45)
    for i in range(8):
        ajouter(True, (*o[i], 25.6), (*o[(i + 1) % 8], 25.6), (-.2, 1.5, 31.6))
    return faces


def ecart(faces, centre, axe, garde):
    """Écart entre un toit modelé et les points laser qui le survolent, à la verticale. garde(a, o, z) : les points du bâtiment."""
    import laspy
    from commun import LIDAR
    p = []
    for f in (LIDAR / "sursol").glob("*.laz"):
        with laspy.open(f) as h:
            if h.header.x_min < centre[0] + 60 and h.header.x_max > centre[0] - 60 and h.header.y_min < centre[1] + 60 and h.header.y_max > centre[1] - 60:
                q = h.read()
                p.append(np.c_[q.x, q.y, q.z])
    p = np.concatenate(p)
    d = p[:, :2] - centre
    p = p[garde(d @ axe, d @ [-axe[1], axe[0]], p[:, 2])]
    haut = np.full(len(p), -np.inf)
    for toit, (c,) in faces:
        n = np.cross(c, np.roll(c, -1, 0)).sum(0)
        if toit and abs(n[2]) > 1e-6:
            k = shapely.contains_xy(shapely.Polygon(c[:, :2]), *p[:, :2].T)
            haut[k] = np.maximum(haut[k], c[0, 2] - ((p[k, :2] - c[0, :2]) @ n[:2]) / n[2])
    r = (p[:, 2] - haut)[np.isfinite(haut)]
    # les murs verticaux et les dessous de toit renvoient aussi le laser : seuls les points à moins de 2 m comptent
    r = r[np.abs(r) < 2]
    return {"points": len(r), "biais_m": round(float(np.median(r)), 3), "rmse_m": round(float(np.sqrt((r ** 2).mean())), 2),
            "sous_20_cm": round(float((np.abs(r) < .2).mean()), 2), "p90_m": round(float(np.percentile(np.abs(r), 90)), 2)}


def ecart_mairie():
    return ecart(volume_mairie(), MAIRIE, LONG, lambda a, o, z: (np.abs(a) < 26.5) & (o > -13) & (o < 13) & (z > 13.6) & ((np.hypot(a + .2, o - 1.5) > 2.9) | (z > 25.4)) & (z < 31.5))


# ---------- temple Siloama (Paofai) : a le long de la nef vers l'est depuis le coin nord-ouest, o vers la rue ; cotes lues sur 23 000 points laser
SILOAMA, NEF = np.array([226701.43, 8058477.86]), np.array([.90676, .42165])
CLOCHER = 38.35, -10.6                                                       # centre du clocher
FENETRES = [4.75, 7.65, 10.55, 17.1, 20.1, 23.1, 29.7, 32.7, 35.7]           # baies de la nef, lues sur une vue de rue calée sur la façade
PORCHES = 15., 27.5
ROSE, VERT = (155, 101, 82, 255), (44, 74, 34, 255)


def volume_siloama():
    """Faces (toit ?, anneaux) : nef à deux pans, fût carré du clocher, quatre pignons, flèche."""
    N = np.array([-NEF[1], NEF[0]])
    faces = []

    def ajouter(toit, *p):
        p = np.array(p, "f8")
        faces.append((toit, [np.c_[SILOAMA + p[:, :1] * NEF + p[:, 1:2] * N, p[:, 2]]]))
    a0, a1, o0, o1, bas, haut, faite = 1., 38.6, -20.15, -1.05, 2., 12.15, 17.05
    ajouter(False, (a0, o0, bas), (a1, o0, bas), (a1, o0, haut), (a0, o0, haut))
    ajouter(False, (a1, o1, bas), (a0, o1, bas), (a0, o1, haut), (a1, o1, haut))
    ajouter(False, (a1, o0, bas), (a1, o1, bas), (a1, o1, haut), (a1, -10.6, faite), (a1, o0, haut))
    ajouter(False, (a0, o1, bas), (a0, o0, bas), (a0, o0, haut), (a0, -10.6, faite), (a0, o1, haut))
    ajouter(True, (40.4, .9, 11.2), (-.8, .9, 11.2), (-.8, -10.6, 17.1), (40.4, -10.6, 17.1))
    ajouter(True, (-.8, -22.1, 11.2), (40.4, -22.1, 11.2), (40.4, -10.6, 17.1), (-.8, -10.6, 17.1))
    c, e = CLOCHER
    for k in range(4):                                                     # fût, puis les deux pans de chaque pignon
        u, v = [(1, 0), (0, 1), (-1, 0), (0, -1)][k], [(0, 1), (-1, 0), (0, -1), (1, 0)][k]
        q = lambda x, y, z: (c + u[0] * x + v[0] * y, e + u[1] * x + v[1] * y, z)
        ajouter(False, q(2.6, -2.6, bas), q(2.6, 2.6, bas), q(2.6, 2.6, 24.95), q(2.6, 0, 27.5), q(2.6, -2.6, 24.95))
        ajouter(True, q(3.3, -3.3, 24.3), q(3.3, 0, 27.6), q(0, 0, 27.6))
        ajouter(True, q(3.3, 0, 27.6), q(3.3, 3.3, 24.3), q(0, 0, 27.6))
    o = rond(c, e, 1.49)
    for i in range(8):
        ajouter(True, (*o[i], 26.2), (*o[(i + 1) % 8], 26.2), (c, e, 37.4))
    return faces


def ecart_siloama():
    return ecart(volume_siloama(), SILOAMA, NEF, lambda a, o, z: (a > -.7) & (a < 41.5) & (o > -22) & (o < .8) & (z > 11.) & ((np.hypot(a - CLOCHER[0], o - CLOCHER[1]) > 5.6) | (z > 24.2)))


# Volumes qui remplacent ceux de la reconstruction automatique : faces, altitude de la gouttière, écart au laser
MODELES = {"BD129334": (volume_mairie, 13.9, ecart_mairie), "BD83144": (volume_siloama, 11.2, ecart_siloama)}


def suite(nom, k):
    """Volume ou écart d'un monument de 86_monuments_2.py, chargé à la demande : ce fichier-là se sert de celui-ci."""
    return lambda: importlib.import_module("86_monuments_2").VOLUMES[nom][k]()


for ident, nom, rive in (("BD98678", "gare", 13.2), ("BD67442", "assemblee", 6.), ("BD62151", "presidence", 12.), ("BD94907", "poste", 13.4)):    # rive : médiane du toit modelé le long du contour
    MODELES[ident] = suite(nom, 0), rive, suite(nom, 1)
for ident, nom, rive in (("BD71974", "nord", 9.5), ("BD55996", "sud", 9.05)):       # passerelles de la gare maritime, dans 86b_passerelles.py
    MODELES[ident] = (lambda n=nom: importlib.import_module("86b_passerelles").volume(n)), rive, (lambda n=nom: importlib.import_module("86b_passerelles").ecart(n))

SANS_AJOUT = {*MODELES, "BD107755"}         # rien de déduit n'y est accroché. La cathédrale, elle, est dessinée autour du bâtiment de la BD carto


def mairie(tas):
    """Habillage de la mairie. s vers la façade sud, t vers l'est. Photos libres de 2017 et 2018 : deux galeries à colonnes et balustres,
    baies cintrées, lucarnes, clocheton à horloge. Déduits : nombre exact de baies et de colonnes sur les côtés et à l'arrière, escalier."""
    r = Repere(tas, *MAIRIE, (LONG[1], -LONG[0]))
    F, B = -O0, -O1

    def boite(s0, s1, t0, t1, z0, z1, c):
        q = [(s1, t0), (s1, t1), (s0, t1), (s0, t0)]
        r.fut(q, q, z0, z1, c)

    # Murs du corps et socle, 6 cm devant le volume
    boite(B - .06, F + .06, -A - .06, A + .06, REZ - .1, 14.0, OCRE)
    boite(-12.66, 9.56, -26.36, 26.26, SOL_M - .8, REZ - .3, OCRE)
    boite(9.5, 12.56, -5.96, 6.06, SOL_M - .8, REZ - .3, OCRE)
    for z0, z1 in ((REZ - .3, REZ), (ETAGE_M - .35, ETAGE_M), (CORNICHE - .4, CORNICHE + .05)):          # planchers et corniche
        boite(-12.8, 9.7, -26.5, 26.4, z0, z1, BLANC)
        boite(9.5, 12.7, -6.1, 6.2, z0, z1, BLANC)
    boite(-13.4, 10.4, -27.1, 26.9, CORNICHE + .02, 13.88, BLANC)
    boite(10.3, 13.3, -6.6, 6.6, CORNICHE + .02, 13.88, BLANC)

    def colonne(s, t, z0, z1):
        r.fut(carre(s, t, .24, .24), carre(s, t, .24, .24), z0, z0 + .95, BLANC)
        r.fut(rond(s, t, .17, 12), rond(s, t, .145, 12), z0 + .95, z1 - .5, BLANC, False)
        r.fut(rond(s, t, .15, 12), rond(s, t, .25, 12), z1 - .5, z1 - .4, BLANC, False)
        r.fut(carre(s, t, .25, .25), carre(s, t, .25, .25), z1 - .4, z1 - .3, BLANC)

    garde_corps = lambda a, b, z0, z1=None: balustrade(r, a, b, z0, z1)

    avant = [-25.9, -23., -19.4, -15.9, -12.4, -8.9, -5.6]
    cotes = [5.6, 1.9, -1.8, -5.5, -9.0]
    for z0, z1, bas in ((REZ, ETAGE_M - .05, True), (ETAGE_M, CORNICHE - .1, False)):
        tour = [(9.2, t) for t in avant] + [(12.2, -5.6), (12.2, -2.2), (12.2, 2.3), (12.2, 5.7)] + [(9.2, -t) for t in avant[::-1]] + \
            [(s, 25.9) for s in cotes] + [(-12.3, -t) for t in avant] + [(-12.3, -2.1), (-12.3, 2.1)][::-1] + [(-12.3, t) for t in avant[::-1]] + [(s, -25.9) for s in cotes[::-1]]
        for k, x in enumerate(tour):
            y = tour[(k + 1) % len(tour)]
            colonne(*x, z0, z1)
            if bas and x[0] == y[0] == 12.2 and abs(x[1]) < 3 and abs(y[1]) < 3:
                continue                                                    # l'escalier arrive ici
            if np.hypot(y[0] - x[0], y[1] - x[1]) > .8:
                garde_corps(x, y, z0)
                if x[0] == y[0] and k % 2 and x[0] > 0:                     # jardinières blanches
                    c, (h0, h1, h2) = (x[0] + .3, (x[1] + y[1]) / 2), z0 + np.array([.45, .985, 1.02])
                    bord, creux = carre(*c, .2, .5), carre(*c, .165, .465)
                    r.face([(*q, h0) for q in bord[::-1]], BLANC)
                    r.fut(bord, bord, h0, h2, BLANC, False)
                    for i in range(4):
                        a, b, d, e = bord[i], bord[i - 3], creux[i - 3], creux[i]
                        r.face([(*a, h2), (*b, h2), (*d, h2), (*e, h2)], BLANC)
                        r.face([(*d, h1), (*e, h1), (*e, h2), (*d, h2)], BLANC)
                    r.face([(*q, h1) for q in creux], (26, 18, 12, 255))
                    tas.fleurs += [(*r.monde([(c[0], c[1] + u, h1)])[0], np.arctan2(r.a[1], r.a[0])) for u in (-.12, .12)]

    def baie(vers, axe, z0, l, h, encadre=.16, arc=.2):
        """Baie cintrée à petits carreaux. vers(x, sortie) -> (s, t), x le long du mur, positif vers la gauche vue de dehors."""
        def plaque(l, h, z0, sortie, c, arc):
            x = np.linspace(l / 2, -l / 2, 9) if arc else np.array([l / 2, -l / 2])
            haut = z0 + h - arc * l * (2 * x / l) ** 2 if arc else np.full(2, z0 + h)
            p = [(-l / 2, z0), (l / 2, z0)] + list(zip(x, haut))
            q = [(*vers(axe + a, sortie), z) for a, z in p]
            m = r.monde(q)
            v = np.cross(m[1] - m[0], m[2] - m[1])
            dehors = r.monde([(*vers(axe, 1.), 0)])[0] - r.monde([(*vers(axe, 0.), 0)])[0]
            r.face(q if v @ dehors > 0 else q[::-1], c)
        plaque(l + 2 * encadre, h + encadre, z0, .05, BLANC, arc)
        plaque(l, h, z0 + .02, .08, VITRE, arc)
        for x in (-l / 2 + .04, 0, l / 2 - .04):
            def montant(a, s, x=x):
                return vers(a + x, s)
            q = [(*montant(axe + k * .04, .11), z) for k, z in ((-1, z0), (1, z0), (1, z0 + h - arc * l * (2 * abs(x) / l) ** 2), (-1, z0 + h - arc * l * (2 * abs(x) / l) ** 2))]
            m = r.monde(q)
            dehors = r.monde([(*vers(axe, 1.), 0)])[0] - r.monde([(*vers(axe, 0.), 0)])[0]
            r.face(q if np.cross(m[1] - m[0], m[2] - m[1]) @ dehors > 0 else q[::-1], BLANC)
        for z in np.arange(z0 + .55, z0 + h - .25, .55):
            q = [(*vers(axe + x, .10), y) for x, y in ((-l / 2, z), (l / 2, z), (l / 2, z + .05), (-l / 2, z + .05))]
            m = r.monde(q)
            dehors = r.monde([(*vers(axe, 1.), 0)])[0] - r.monde([(*vers(axe, 0.), 0)])[0]
            r.face(q if np.cross(m[1] - m[0], m[2] - m[1]) @ dehors > 0 else q[::-1], BLANC)

    devant, dos = (lambda x, e: (F + .06 + e, x)), (lambda x, e: (B - .06 - e, x))
    est, ouest = (lambda x, e: (x, A + .06 + e)), (lambda x, e: (x, -A - .06 - e))
    for z in (REZ, ETAGE_M):
        for c in LUCARNES + [-21.2, 21.2]:
            centre = abs(c) < .1
            baie(devant, c, z + (.0 if centre else .55), 2.0 if centre else 1.25, 3.1 if centre else 2.15)
            baie(dos, c, z + .55, 1.25, 2.15)
        for c in (3.9, .1, -3.7, -7.4):
            baie(est, c, z + .55, 1.25, 2.15)
            baie(ouest, c, z + .55, 1.25, 2.15)
    for c in LUCARNES:                                                      # soupiraux du socle
        if abs(c) > 6.5:
            baie(lambda x, e: (9.56 + e, x), c, SOL_M + 1.1, 1.1, 1.0)

    def lucarne(s0, s1, t0, t1, vers, axes, l):
        boite(s0, s1, t0, t1, 15.1, 17.46, CREME)
        for x in axes:
            baie(vers, x, 15.75, l, 1.35, .10, 0)
    for c in LUCARNES:
        if abs(c) > 5:
            lucarne(F - 2.4, F + .15, c - 1.05, c + 1.05, lambda x, e: (F + .15 + e, x), [c], 1.1)
        lucarne(B - .15, B + 2.4, c - 1.05, c + 1.05, lambda x, e: (B - .15 - e, x), [c], 1.1)
    lucarne(F - 2.4, F + .15, -3.0, 3.0, lambda x, e: (F + .15 + e, x), [-1.9, 0, 1.9], 1.2)
    for c in (.35, -3.35):
        lucarne(c - 1.05, c + 1.05, A - 2.2, A + .15, lambda x, e: (x, A + .15 + e), [c], 1.1)
        lucarne(c - 1.05, c + 1.05, -A - .15, -A + 2.2, lambda x, e: (x, -A - .15 - e), [c], 1.1)

    # Clocheton : huit pans, quatre horloges, une baie par pan
    c = np.array([-1.5, -.2])
    r.fut(rond(*c, 1.95), rond(*c, 1.80), 20.6, 25.35, BLANC)
    r.fut(rond(*c, 2.1), rond(*c, 2.35), 25.3, 25.62, BLANC)
    for i in range(8):
        a = i * np.pi / 4
        n, l = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        d = 1.88 * np.cos(np.pi / 8)
        q = [(*(c + n * (d + .02) + l * x), z) for x, z in ((-.32, 23.75), (.32, 23.75), (.32, 24.85), (0, 25.1), (-.32, 24.85))]
        r.face(q, VITRE)
        if i % 2 == 0:
            for rayon, e, teinte in ((.62, .05, BLANC), (.50, .08, (70, 66, 58, 255))):
                r.face([(*(c + n * (d + e) + l * rayon * np.cos(b)), 23.0 + rayon * np.sin(b)) for b in np.arange(16) * np.pi / 8], teinte)
    r.fut(rond(*c, .10, 6), rond(*c, .03, 6), 31.4, 33.2, NOIR)

    # Escalier : quatorze marches de l'avancée jusqu'à l'allée, évasé vers le bas
    for k in range(17):
        l = 3.2 + .07 * k
        boite(12.5 + .32 * k, 12.82 + .32 * k, -l, l, SOL_M - .8, REZ - .16 * (k + 1), BLANC)
    for s in (-1, 1):
        garde_corps((12.6, 3.3 * s), (17.9, 4.5 * s), REZ - .1, REZ - 2.75)


# Bords du Centre Vaima sous le grand toit, dans l'ordre du contour de la BD carto (le septième, au-dessus d'une aile basse, vient du laser) : départ et arrivée, en mètres depuis (227300, 8058800)
VAIMA = [((23., 79.6), (20.6, 78.4)), ((20.6, 78.4), (18.2, 82.5)), ((18.2, 82.5), (5.3, 75.4)), ((5.3, 75.4), (7.5, 70.9)), ((7.5, 70.9), (3.3, 68.6)), ((3.3, 68.6), (1.3, 64.8)),
         ((3.6, 64.), (-14.4, 53.6)), ((-13.7, 53.3), (-1.2, 30.7)), ((.9, 31.7), (15.9, 4.5)), ((16.4, 4.8), (26.2, 10.5)), ((30.1, 9.6), (35.8, -.4)), ((36.4, -1.3), (81.6, 24.1)),
         ((47.9, 62.1), (45.6, 66.3)), ((43.4, 66.9), (35.3, 62.5)), ((35.3, 62.5), (31.7, 68.8))]


def vaima(tas):
    """Façades du Centre Vaima. Mesurés au laser : planchers à 5,25, 8,25, 11,25 et 14,25 m, garde-corps à 12,5 et 15,5 m, gouttière à 17,8 m.
    D'après une photo libre : garde-corps blancs à frise, vitrages en bande, poteaux blancs. Déduits : leur écartement et le dessin de la frise.
    Ni enseigne ni marque. Posé devant le volume, qui garde son toit mesuré."""
    for p, q in np.array(VAIMA):
        L = np.hypot(*(q - p))
        u = (q - p) / L
        r = Repere(tas, *(p + (227300, 8058800)), (u[1], -u[0]))            # s : vers la rue ; t : le long du bord

        def boite(s, t0, t1, z0, z1, c=BLANC):
            b = [(s, t0), (s, t1), (-.05, t1), (-.05, t0)]
            r.fut(b, b, z0, z1, c)
        r.face([(.04, 0, 5.5), (.04, L, 5.5), (.04, L, 17.6), (.04, 0, 17.6)], VITRE)
        for z0, z1, s in ((5.2, 5.85, .55), (8.1, 8.45, .30), (11.15, 12.5, .42), (14.15, 15.5, .42), (17.35, 17.62, .95)):
            boite(s, -.02, L + .02, z0, z1)
        k = max(int(round(L / 4.6)), 1)
        for t in np.linspace(.2, L - .2, k + 1):
            boite(.50, t - .2, t + .2, 1.2, 17.4)
        for a, b in zip(np.linspace(.2, L - .2, k + 1)[:-1], np.linspace(.2, L - .2, k + 1)[1:]):
            m = max(int(round((b - a) / 1.2)), 1)
            for t in np.linspace(a, b, m + 1)[1:-1]:                         # montants des vitrages
                for z0, z1 in ((5.85, 8.1), (8.45, 11.15), (12.5, 14.15), (15.5, 17.35)):
                    boite(.10, t - .035, t + .035, z0, z1)
            for z in (11.15, 14.15):                                        # frise : crochets en léger relief
                for t in np.arange(a + .35, b - 1.05, 1.0):
                    for t0, t1, z0, z1 in ((0, .8, 1.05, 1.13), (0, .08, .30, 1.05), (.08, .55, .30, .38), (.47, .55, .38, .80), (.25, .47, .72, .80)):
                        boite(.46, t + t0, t + t1, z + z0, z + z1, (205, 203, 195, 255))


def siloama(tas):
    """Habillage du temple. Vues de rue libres de 2019 : lancettes blanches, porches, clocher à balcon et pignons, muret à balustres.
    Déduits : le côté sud, copié sur la façade nord, et les portes des petits porches de l'est."""
    r = Repere(tas, *SILOAMA, (NEF[1], -NEF[0]))                             # s = -o, t = a

    def boite(s0, s1, t0, t1, z0, z1, c):
        q = [(s1, t0), (s1, t1), (s0, t1), (s0, t0)]
        r.fut(q, q, z0, z1, c)
    PORTE = (26, 4, 6, 255)
    # Rives blanches sous le toit, soubassement, chaînes d'angle
    for s0, s1 in ((-.95, -.75), (21.95, 22.15)):
        boite(s0, s1, -.85, 40.45, 10.78, 11.2, BLANC)
    for s0, s1 in ((-.8, 1.05), (20.15, 22.)):                              # dessous de l'avant-toit
        boite(s0, s1, -.8, 40.4, 10.95, 11.05, BLANC)
    for t in (-.82, 40.32):                                                 # rives des pignons
        for a, b in (((-.9, 11.2), (10.6, 17.1)), ((22.1, 11.2), (10.6, 17.1))):
            q = [(a[0], t, a[1] - .32), (b[0], t, b[1] - .32), (b[0], t, b[1] + .02), (a[0], t, a[1] + .02)]
            r.face(q if (a[0] < b[0]) == (t < 0) else q[::-1], BLANC)
            r.face([(s, t + (.1 if t < 0 else -.1), z) for s, t, z in (q[::-1] if (a[0] < b[0]) == (t < 0) else q)], BLANC)
    boite(.95, 20.25, .9, 38.7, 2., 3.3, (120, 82, 68, 255))
    for s in (1.05, 20.15):
        for t in (1.0, 38.6):
            boite(s - .22, s + .22, t - .22, t + .22, 2., 11.3, BLANC)
    # Lancettes
    for plan, cote in ((1.05, -1), (20.15, 1)):
        for t in FENETRES:
            r.ogive(("s", plan), t, 4.75, 1.70, 6.05, BLANC, .06, cote)
            r.ogive(("s", plan), t, 5.0, 1.12, 5.45, VITRE, .10, cote)
            for z in (6.35, 7.7, 9.05):                                      # traverses, et montant
                q = [(plan + cote * .13, t + x * cote, y) for x, y in ((-.56, z), (.56, z), (.56, z + .07), (-.56, z + .07))]
                r.face(q, BLANC)
            r.face([(plan + cote * .13, t + x * cote, y) for x, y in ((-.035, 5.), (.035, 5.), (.035, 10.1), (-.035, 10.1))], BLANC)

    def porche(vers, large, prof, porte):
        """vers(x, y) -> (s, t) : x le long du mur, y vers le dehors."""
        def bloc(x0, x1, y0, y1, z0, z1, c):
            q = np.array([vers(x0, y0), vers(x1, y0), vers(x1, y1), vers(x0, y1)])
            q = q if tourne(q[1] - q[0], q[2] - q[1]) > 0 else q[::-1]
            r.fut(q, q, z0, z1, c)
        l = large / 2
        for s in (-1, 1):                                                    # deux pans très plats, rive blanche
            p = [np.array(vers(x, y)) for x, y in ((s * l, -.1), (s * l, prof), (0, prof), (0, -.1))]
            z = [7.12, 7.12, 7.7, 7.7]
            k = tourne(p[1] - p[0], p[2] - p[1]) > 0
            q = [(*a, b) for a, b in zip(p, z)]
            r.face(q if k else q[::-1], (92, 112, 80, 255))
            q = [(a, b, c - .2) for a, b, c in q]
            r.face(q[::-1] if k else q, BLANC)
            f = [(*p[1], 6.92), (*p[2], 7.5), (*p[2], 7.72), (*p[1], 7.14)]
            m = r.monde(f)
            dehors = r.monde([(*vers(0, 1.), 0)])[0] - r.monde([(*vers(0, 0.), 0)])[0]
            r.face(f if np.cross(m[1] - m[0], m[2] - m[1]) @ dehors > 0 else f[::-1], BLANC)
            bloc(s * (l - .75) - .13, s * (l - .75) + .13, prof - .5, prof - .24, 2.4, 6.98, BLANC)
        bloc(-l + .1, l - .1, prof - .48, prof - .26, 6.7, 6.95, BLANC)
        bloc(-l + .5, l - .5, 0, prof - .1, 2.2, 2.95, (150, 140, 128, 255))
        for k in range(2):
            bloc(-1.4, 1.4, prof - .1 + .32 * k, prof + .22 + .32 * k, 2.2, 2.8 - .17 * k, (150, 140, 128, 255))
        bloc(-porte / 2 - .18, porte / 2 + .18, .0, .07, 2.95, 5.75, BLANC)
        bloc(-porte / 2, porte / 2, .0, .10, 2.95, 5.55, PORTE)
    for t in PORCHES:
        porche(lambda x, y, t=t: (1.05 - y, t + x), 5.9, 3.4, 1.7)
        porche(lambda x, y, t=t: (20.15 + y, t + x), 5.9, 3.6, 1.7)
    for s in (6.45, 14.35):
        porche(lambda x, y, s=s: (s + x, 38.6 + y), 3.9, 2.9, 1.2)
    boite(7.6, 13.7, -2.5, 1., 2., 7.75, ROSE)                              # avant-corps ouest, vu au laser seulement
    boite(7.4, 13.9, -2.7, 1., 7.75, 7.95, BLANC)
    # Clocher : balcon, chaînes d'angle, lancettes, rives des pignons, croix
    c = np.array([-CLOCHER[1], CLOCHER[0]])
    r.fut(carre(*c, 2.7, 2.7), carre(*c, 3.6, 3.7), 20.75, 21.3, BLANC)
    r.fut(carre(*c, 3.8, 4.), carre(*c, 3.8, 4.), 21.3, 21.5, BLANC)
    k = [np.array(x) for x in carre(*c, 3.65, 3.85)]
    for a, b in zip(k, k[1:] + k[:1]):
        balustrade(r, a, b, 21.35)
    for s, t in carre(*c, 2.6, 2.6):
        r.fut(carre(s, t, .2, .2), carre(s, t, .2, .2), 2., 25., BLANC)
    for i in range(4):
        a = i * np.pi / 2
        n, l = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        for large, z0, h, teinte, e in ((1.65, 17.3, 3.3, BLANC, .06), (1.1, 17.5, 2.9, VITRE, .10)):
            x = np.linspace(0, np.pi / 3, 7)
            arc = [(-large / 2 + large * np.cos(y), h - large * np.sin(np.pi / 3) + large * np.sin(y)) for y in x]
            p = [(-large / 2, 0), (large / 2, 0)] + arc[1:] + [(-u, v) for u, v in arc[::-1][1:-1]]
            r.face([(*(c + n * (2.6 + e) + l * u), z0 + v) for u, v in p], teinte)
        for s in (-1, 1):
            q = [(*(c + n * 3.34 + l * s * u), z) for u, z in ((3.36, 23.95), (0, 27.31), (0, 27.66), (3.36, 24.3))]
            r.face(q if s < 0 else q[::-1], BLANC)
            q = [(*(c + n * 3.2 + l * s * u), z) for u, z in ((3.36, 23.95), (0, 27.31), (0, 27.66), (3.36, 24.3))]
            r.face(q[::-1] if s < 0 else q, BLANC)
    r.fut(rond(*c, .06, 6), rond(*c, .03, 6), 37.2, 38., BLANC)
    # Muret à balustres côté rue, ouvert devant les porches
    for t0, t1 in ((-3., 12.6), (17.4, 25.2), (29.8, 44.)):
        boite(-5.72, -5.38, t0, t1, 1.9, 2.95, BLANC)
        balustrade(r, (-5.55, t0), (-5.55, t1), 2.95)
        for t in np.linspace(t0, t1, int((t1 - t0) / 3.2) + 2):
            boite(-5.75, -5.35, t - .2, t + .2, 1.9, 4.05, BLANC)


# Trémie du boulevard Pomare, de la bouche vers le haut de chaque rampe : axe au milieu des deux chaussées
TREMIE = [((226948.2, 8058711.6), (226926.1, 8058680.8), (226908.6, 8058656.8)), ((226999.5, 8058751.3), (227020.9, 8058759.7), (227045.9, 8058766.7), (227072.9, 8058773.7))]
BETON = 104, 94, 82, 255


def rampes(z):
    """Les deux rampes de la trémie, lues sur le relief brut (noeuds tous les mètres) : axe, normales, fond, côtés (sens, pied et haut du mur, rue, creux), longueur."""
    sol = lambda q: ndi.map_coordinates(z, [CARRE_Y0 + CARRE - q[:, 1], q[:, 0] - CARRE_X0], order=1)
    for axe in TREMIE:
        p = R.points(shapely.LineString(axe), 1.)
        n = R.normales(p)[1]
        o = np.arange(-11, 11.01, .1)
        h = sol((p[:, None] + n[:, None] * o[None, :, None]).reshape(-1, 2)).reshape(len(p), -1)
        fond = np.median(h[:, abs(o) < 2], 1)
        cotes = []
        for s in (1, -1):
            v = (h if s > 0 else h[:, ::-1])[:, o >= 0]
            q = o[o >= 0]
            rue = np.median(v[:, q > 9], 1)
            creux = rue - fond
            pied = np.array([q[np.argmax(l > f + .28 * c)] for l, f, c in zip(v, fond, creux)])
            haut = np.array([q[np.argmax(l > f + .9 * c)] for l, f, c in zip(v, fond, creux)])
            franc = creux > .7                                     # plus haut, la marche se perd : le mur garde sa ligne
            u = np.arange(len(p))
            droite = lambda y: np.polyval(np.polyfit(u[franc], y[franc], 1), u)
            cotes.append((s, droite(pied), np.maximum(droite(haut), droite(pied) + .6), np.polyval(np.polyfit(u, rue, 2), u), creux))
        fin = min(int(np.argmax(np.minimum(cotes[0][4], cotes[1][4]) < .15)) or len(p), len(p))
        yield p, n, ndi.gaussian_filter1d(fond, 2), cotes, fin


def creuser_la_tremie(z):
    """Relief où la chaussée des rampes va d'un mur à l'autre : le laser a étalé la marche sur 3 m, ce qui laissait un talus au pied des murs. Déduit."""
    r = z.copy()
    for p, n, fond, cotes, fin in rampes(z):
        bord = [p[:fin] + s * n[:fin] * (pied[:fin, None] + 1.1) for s, pied, *_ in cotes]
        i, j = np.nonzero(R.S.rasterize([shapely.Polygon(np.r_[bord[0], bord[1][::-1]])], z.shape, transform=R.S.from_origin(CARRE_X0 - .5, CARRE_Y0 + CARRE + .5, 1, 1)))
        q = np.c_[CARRE_X0 + j, CARRE_Y0 + CARRE - i]
        k = ((q[:, None] - p[None, :fin]) ** 2).sum(-1).argmin(1)
        r[i, j] = np.minimum(z[i, j], fond[k])
    return r


def tremie(tas):
    """Passage souterrain sous le rond-point. Fond, niveau de la rue et place des murs : relief laser. Parapet de 0,9 m, muret central, linteau et
    les deux bouches : vues de rue de 2019. Le relief adoucit la marche sur 3 m : le mur est à son pied, une dalle couvre le reste."""
    with rasterio.open(PRODUITS / "relief_pilote.tif") as f:
        z = f.read(1)
    for p, n, fond, cotes, fin in rampes(z):
        k = slice(0, fin)
        u = R.longueurs(p[k])
        n3 = np.c_[n[k], np.zeros(fin)]
        plat = lambda bord, z, sens: R.ruban(tas, "Muret", bord, z, sens, u, (0, float(np.mean(np.abs(z[1] - z[0])))), BETON)
        for s, pied, haut, rue, _ in cotes:
            bord = lambda d: p[k] + s * n[k] * d[k, None]
            base, tete = fond[k] - .4, rue[k] + .9
            plat([bord(pied), bord(pied)], [base, tete], -s * n3)
            plat([bord(pied + .3), bord(pied + .3)], [rue[k] - .2, tete], s * n3)
            R.ruban(tas, "Muret", [bord(pied), bord(pied + .3)], [tete, tete], R.HAUT, u, (0, .3), BETON)
            R.ruban(tas, "Muret", [bord(pied + .3), bord(haut + .3)], [rue[k] + .02, rue[k] + .02], R.HAUT, u, (0, 1.5), (74, 72, 68, 255))
            plat([bord(pied - .45), bord(pied - .45)], [base, fond[k] + .3], -s * n3)                    # chasse-roue
            R.ruban(tas, "Muret", [bord(pied - .45), bord(pied)], [fond[k] + .3, fond[k] + .3], R.HAUT, u, (0, .45), BETON)
        milieu = (cotes[0][1] - cotes[1][1]) / 2
        for s in (1, -1):
            c = p[k] + n[k] * (milieu[k] + s * .22)[:, None]
            plat([c, c], [fond[k] - .3, fond[k] + .6], s * n3)
        R.ruban(tas, "Muret", [p[k] + n[k] * (milieu[k] - .22)[:, None], p[k] + n[k] * (milieu[k] + .22)[:, None]], [fond[k] + .6] * 2, R.HAUT, u, (0, .44), BETON)
        # Bouches : linteau, pile centrale, fond noir
        a = p[0] - p[1]
        r = Repere(tas, *p[0], a)                                  # s vers l'intérieur du tunnel, t en travers
        sens = np.sign(r.b @ n[0])
        g, d = sorted((sens * cotes[0][1][0], -sens * cotes[1][1][0]))
        m, bas, rue = sens * milieu[0], fond[0] - .3, float(np.mean([c[3][0] for c in cotes]))
        linteau = rue - .75
        face = lambda t0, t1, z0, z1, s0, c: r.face([(s0, t1, z0), (s0, t0, z0), (s0, t0, z1), (s0, t1, z1)], c)
        face(g, d, linteau, rue + .9, 0., BETON)
        for t0, t1 in ((g, m - .25), (m + .25, d)):
            face(t0, t1, bas, linteau, .02, (3, 3, 3, 255))
        face(m - .25, m + .25, bas, linteau, 0., BETON)
        r.face([(.3, g, rue + .9), (.3, d, rue + .9), (0, d, rue + .9), (0, g, rue + .9)], BETON)
        r.face([(.3, d, rue - .2), (.3, d, rue + .9), (.3, g, rue + .9), (.3, g, rue - .2)], BETON)
        r.face([(4.5, g - 1, rue + .02), (4.5, d + 1, rue + .02), (.3, d + 1, rue + .02), (.3, g - 1, rue + .02)], (74, 72, 68, 255))
        print(f"trémie : {fin} m de rampe, {d - g:.1f} m entre les murs, fond {fond[0]:.1f} m, rue {rue:.1f} m")


def ouvrages_en_mer(tas):
    """Ducs-d'albe et coffres d'amarrage : place, sens, taille et hauteur au laser. Déduits : la dalle sur pieux, les bittes, les défenses et l'échelle."""
    DESSUS, FLANC, PIEU, NOIR, FONTE = (70, 67, 60, 255), (56, 53, 46, 255), (44, 41, 35, 255), (8, 8, 9, 255), (150, 118, 20, 255)
    for e, n, sens, L, l, _, z, _ in importlib.import_module("43_port").lire()["ouvrages"]:
        r = Repere(tas, e, n, (np.cos(sens), np.sin(sens)))
        d = carre(0, 0, L / 2, l / 2)
        if z < 1.2 or min(L, l) < 3.8:                                       # coffre au ras de l'eau : un bloc
            r.fut(d, d, -3., z - .25, FLANC)
            r.fut(d, d, z - .25, z, DESSUS)
            continue
        fond = max(z - 1.35, .45)
        r.fut(d, d, fond, z - .12, FLANC, False)
        r.fut(d, carre(0, 0, L / 2 - .1, l / 2 - .1), z - .12, z, DESSUS)
        r.face([(*q, fond) for q in d[::-1]], FLANC)
        for s in np.linspace(-L / 2 + 1.1, L / 2 - 1.1, max(2, round(L / 3.2))):
            for t in np.linspace(-l / 2 + 1.1, l / 2 - 1.1, max(2, round(l / 3.2))):
                r.fut(rond(s, t, .38, 12), rond(s, t, .38, 12), -14., fond + .02, PIEU, False)
        for s in (-L / 4, L / 4) if L > 6 else (0.,):                        # bittes
            r.fut(rond(s, 0, .55, 12), rond(s, 0, .5, 12), z, z + .06, NOIR)
            r.fut(rond(s, 0, .26, 12), rond(s, 0, .21, 12), z + .06, z + .55, FONTE, False)
            r.fut(rond(s, 0, .38, 12), rond(s, 0, .34, 12), z + .55, z + .7, FONTE)
            r.face([(*q, z + .55) for q in rond(s, 0, .38, 12)[::-1]], FONTE)
        for k in (1, -1):                                                    # défenses de caoutchouc sur les deux grands côtés
            for s in np.linspace(-L / 2 + .9, L / 2 - .9, max(2, round(L / 2.6))):
                q = carre(s, k * (l / 2 + .14), .16, .14)
                r.fut(q, q, fond - .35, z - .2, NOIR)
        for t in (-.24, .24):                                                # échelle
            q = carre(L / 2 + .14, t, .03, .03)
            r.fut(q, q, -.8, z + .9, FONTE)
        for h in np.arange(-.6, z + .2, .3):
            q = carre(L / 2 + .14, 0, .02, .24)
            r.fut(q, q, h, h + .035, FONTE)


def main():
    tas = R.Tas("monuments")
    tas.fleurs = []                                                         # est, nord, altitude, cap : 93_bati.py y plante ses jardinières
    cathedrale(tas)
    mairie(tas)
    vaima(tas)
    siloama(tas)
    tremie(tas)
    ouvrages_en_mer(tas)
    np.save(R.S.SORTIE / "fleurs_monuments.npy", np.array(tas.fleurs))
    importlib.import_module("86_monuments_2").poser(tas)
    importlib.import_module("86b_passerelles").poser(tas)
    print("triangles :", tas.ecrire())
    return tas


if __name__ == "__main__":
    print({k: m[2]() for k, m in MODELES.items()}) if "ecart" in sys.argv else main()
