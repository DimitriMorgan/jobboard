"""Monuments modelés un par un, d'après les points laser. La cathédrale Notre-Dame, et les ouvrages d'amarrage.

La reconstruction automatique des toits perd les pointes fines. Ici, chaque cote en hauteur et en largeur du clocher vient des points
LiDAR de 2015 (fût carré, corniches, tambour, flèche, croix). Le dessin (baies en ogive, horloge, pinacles) et les couleurs viennent de
photos libres (Wikimedia Commons, voir refs/index.csv), à l'oeil. Rien n'est copié dans l'application.
Sorties : produits/gltf/habillage/SM_monuments_*.glb, produits/gltf/habillage_monuments.json
Usage : python scripts/80_monuments.py
"""
import importlib

import numpy as np
import shapely

R = importlib.import_module("78_rues")
JAUNE, BLANC, ROUGE, BRIQUE, GRIS, NOIR, VITRE = ((150, 113, 47, 255), (180, 178, 169, 255), (42, 10, 8, 255), (52, 17, 11, 255), (92, 100, 106, 255), (7, 7, 8, 255), (62, 66, 72, 255))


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


def carre(cs, ct, ds, dt):
    return [(cs + ds, ct - dt), (cs + ds, ct + dt), (cs - ds, ct + dt), (cs - ds, ct - dt)]


def rond(cs, ct, r, n=8):
    a = (np.arange(n) + .5) * 2 * np.pi / n
    return np.c_[cs + r * np.cos(a), ct + r * np.sin(a)]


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


def ouvrages_en_mer(tas):
    """Ducs-d'albe et coffres d'amarrage : un bloc de béton à la place, au sens et à la hauteur que donne le laser."""
    for e, n, sens, L, l, _, z, _ in importlib.import_module("43_port").lire()["ouvrages"]:
        r = Repere(tas, e, n, (np.cos(sens), np.sin(sens)))
        c = carre(0, 0, L / 2, l / 2)
        r.fut(c, c, -3., z - .25, (84, 80, 72, 255))
        d = carre(0, 0, L / 2 + .1, l / 2 + .1)
        r.fut(d, d, z - .25, z, (112, 108, 98, 255))


def main():
    tas = R.Tas("monuments")
    cathedrale(tas)
    ouvrages_en_mer(tas)
    print("triangles :", tas.ecrire())
    return tas


if __name__ == "__main__":
    main()
