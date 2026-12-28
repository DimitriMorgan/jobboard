"""Suite de 80_monuments.py : les deux passerelles d'embarquement de la gare maritime, BD71974 (au nord) et BD55996 (au sud).

La reconstruction automatique en faisait deux murs pleins jusqu'au quai. Ici tout ce qui a une cote vient des points laser de 2015 : la file de
mâts, la couverture en V renversé, les ailes relevées à chaque mât, les planchers, les garde-corps, les escaliers, le couloir couvert incliné et
la plate-forme du nord, les deux rampes couvertes du sud. Le contour de la BD carto est à 1,4 m au nord de l'ouvrage vu par le laser ; il ne bouge pas.
Matières et couleurs : photos libres de 2025 prises depuis la rade (refs/index.csv), à l'œil.
Déduits : l'épaisseur du tablier, les consoles, les marches, le maillage des garde-corps, et les tours en treillis (porter(), rangées avec 97_port.py :
elles s'effacent dans la vue « Provenance »). Leur place s'appuie sur quelques échos laser sous le tablier.
Sorties : celles de 80_monuments.py, qui appelle poser() ; ce fichier ne s'écrit pas seul.
Usage : python scripts/86b_passerelles.py          (écart des toits et des planchers aux points laser, et nombre de triangles)
"""
import importlib

import numpy as np
import shapely

M = importlib.import_module("80_monuments")
N = importlib.import_module("86_monuments_2")
carre, rond, barre, boite, surface, dessus = M.carre, M.rond, N.barre, N.boite, N.surface, N.dessus

# Repère : s le long de l'axe, de la rade vers la gare ; t vers le nord. Mâts : premier et pas. Toile : faîte, pente, courbure. Plancher : altitude le long de s
PASSERELLES = {
    "nord": {"origine": (227172.0605, 8059446.5514), "axe": (.949259, .314496), "mats": (3.733, 4.372), "toile": (9.60, .80, .15), "debut": (-2.8, -1.45),
             "plancher": ((-3.5, 73.), (6.56, 6.56)), "ponton": 1.35, "trous": [(48.9, 50.5), (56., 57.6)]},
    "sud": {"origine": (227192.7694, 8059384.0046), "axe": (.949577, .313534), "mats": (3.432, 4.375), "toile": (9.58, .72, .13), "debut": (-3.2, -1.6),
            "plancher": ((-3.5, 32., 73.), (6.63, 6.60, 6.47)), "ponton": 1.43, "trous": [(-3.2, -1.6), (13., 14.4), (27.3, 28.6), (56., 57.6)]}}
FIN, FIN_TOILE, VOIE, BORD, RIVE_T = 72.5, 72.5, 2.3, 3.05, 2.7               # la galerie de la gare commence à s = 72,5
PLIS = [0., .7, 1.3, 2., RIVE_T]                                             # cassures de la toile, de chaque côté du faîte
AILE = [(.75, 9.12), (1.6, 9.46), (3.22, 10.07)]                             # dessus de l'aile, |t| et z ; elle baisse de 22 cm à 65 cm du mât
MATS = range(-1, 16)
SUPPORTS = (0, 4, 8, 12)                                                     # mâts posés sur une tour : photo de 2025 et échos à s = 4, 21 et 38
# Rampes couvertes du sud : (toit s, z), (plancher s, z), poteaux
CHAPEAUX = [([(-3.4, 9.18), (2.25, 11.67), (5.7, 11.71)], [(-3.2, 6.62), (-1.5, 6.62), (2.3, 9.05), (5.6, 9.05)], (-2., 2.3, 5.35)),
            ([(12.7, 9.13), (18.7, 11.59), (22.9, 11.63), (28.6, 9.38)], [(13., 6.62), (14.4, 6.62), (19., 9.05), (22.9, 9.05), (27.3, 6.62), (28.6, 6.62)], (13.7, 18.8, 22.6, 27.8))]
TOIT_C, SOL_C = (1.3, 4.72), (2.75, 4.6)
COULOIR = [(33.2, 7.5), (36.6, 7.56), (48.6, 9.08), (50.7, 9.12)], [(33.3, 4.78), (36.5, 4.88), (48.9, 6.42), (50.5, 6.46)]                  # nord : toit et plancher du couloir couvert
TOUR = 11.3, 15.5, 2.75, 4.3, 5.9                                            # nord : plate-forme basse, s0, s1, t0, t1, z
VOLEES = [(52.4, 3.86, 55.9, 6.52, 2.35, 4.3), (55.8, 1.32, 52.4, 3.86, .75, 2.4)]                    # escaliers : pied, tête (s, z), largeur
PALIERS = [(50.4, 52.4, .75, 4.3, 3.86), (55.9, 57.7, 2.3, 4.3, 6.53)]
BLANC_P, OMBRE_P, GRILLE, BLEU, DALLE, CREME, OCRE, BETON = ((172, 173, 168, 255), (138, 140, 137, 255), (58, 54, 49, 255), (13, 40, 84, 255), (104, 102, 96, 255), (170, 158, 134, 255), (140, 96, 44, 255), (104, 101, 92, 255))


def sol_quai(s, ponton):
    """Altitude sous la passerelle : ponton, puis quai de terre, tous deux au laser."""
    return ponton if s < 43.6 else float(np.interp(s, (44, 56, 60, 72), (1.33, 1.2, 1.05, 1.2)))


def emprise():
    """Place réelle des deux passerelles, escaliers compris : aucun arbre n'y pousse (76_planter.py)."""
    r = [M.Repere(None, *p["origine"], p["axe"]).monde([(s, t, 0) for s, t in ((-6, -5.2), (73, -5.2), (73, 5.2), (-6, 5.2))]) for p in PASSERELLES.values()]
    return shapely.multipolygons([shapely.Polygon(x[:, :2]) for x in r])


def toile(p, t):
    z, a, b = p["toile"]
    return z - a * abs(t) + b * t * t


def aile_courte(nom, k, cote):
    """Sous le palier des rampes du sud, l'aile n'est pas vue ; entière, elle le traverserait."""
    return nom == "sud" and k in (0, 4) and cote > 0


# ---------- volumes

def volume(nom):
    """Faces (toit ?, anneaux) : toile, ailes, toits des rampes et du couloir ; planchers et volées où l'on marche ; mâts. Rien ne descend jusqu'au quai."""
    p = PASSERELLES[nom]
    r, faces = M.Repere(None, *p["origine"], p["axe"]), []

    def ajouter(toit, q):
        faces.append((toit, [r.monde(dessus(q))]))

    def ruban(toit, ligne, t0, t1):
        for (a, z), (b, y) in zip(ligne, ligne[1:]):
            ajouter(toit, [(a, t0, z), (b, t0, y), (b, t1, y), (a, t1, z)])
    for c in (1, -1):
        for a, b in zip(PLIS, PLIS[1:]):
            q, z = (p["debut"][1], FIN_TOILE), (toile(p, a), toile(p, b))
            ajouter(True, [(q[0], c * a, z[0]), (q[1], c * a, z[0]), (q[1], c * b, z[1]), (q[0], c * b, z[1])])
        for k in MATS:
            s = p["mats"][0] + k * p["mats"][1]
            for (a, y), (b, z) in zip(AILE[:2] if aile_courte(nom, k, c) else AILE, AILE[1:]):
                for d in (.65, -.65):
                    ajouter(True, [(s, c * a, y), (s, c * b, z), (s + d, c * b, z - .22), (s + d, c * a, y - .22)])
    plancher = [(s, z) for s, z in zip(*p["plancher"])]
    plancher = [(p["debut"][0], plancher[0][1])] + plancher[1:-1] + [(FIN, plancher[-1][1])]
    ruban(False, plancher, -VOIE, VOIE)
    for c in (1, -1):
        for (a, z), (b, y) in zip(plancher, plancher[1:]):
            ajouter(False, [(a, c * VOIE, z), (b, c * VOIE, y), (b, c * BORD, y - .2), (a, c * BORD, z - .2)])
    for s0, z0, s1, z1, t0, t1 in VOLEES:
        ruban(False, sorted([(s0, z0 - .03), (s1, z1 - .03)]), t0, t1)
    for s0, s1, t0, t1, z in PALIERS:
        ruban(False, [(s0, z), (s1, z)], t0, t1)
    if nom == "sud":
        for toit, sol, _ in CHAPEAUX:
            ruban(True, toit, *TOIT_C)
            ruban(False, sol, *SOL_C)
            for u, v in zip(sol, sol[1:]):
                if u[1] == v[1] < 7:                                         # raccord des paliers bas au tablier
                    ruban(False, [u, v], VOIE, SOL_C[0])
    else:
        ruban(True, COULOIR[0], 2.45, 4.6)
        ruban(False, COULOIR[1], 2.6, 4.45)
        ruban(False, [(48.9, 6.44), (50.5, 6.46)], VOIE, 2.6)
        s0, s1, t0, t1, z = TOUR
        ruban(False, [(s0, z), (s1, z)], t0, t1)
    for k in MATS:                                                           # on ne traverse pas les mâts
        c = carre(p["mats"][0] + k * p["mats"][1], 0, .06, .06)
        for a, b in zip(c, c[1:] + c[:1]):
            faces.append((False, [r.monde([(*a, 6.2), (*b, 6.2), (*b, 11.75), (*a, 11.75)])]))
    return faces


def ecart(nom, planchers=False):
    """Écart à la verticale. Toits : points au-dessus des mains courantes ; planchers : points à moins de 50 cm, sans les rives ni la fente centrale."""
    p = PASSERELLES[nom]
    axe = M.Repere(None, *p["origine"], p["axe"]).a
    m = np.array(p["origine"]) + axe * 36

    def garde(a, t, z):
        s = a + 36
        libre = np.full(len(s), True)
        k = np.zeros(len(s), bool)
        if planchers:
            f = np.interp(s, *p["plancher"])
            return (s > p["debut"][0] + .1) & (s < 72) & (abs(t) > .6) & (abs(t) < 2.1) & (abs(z - f) < .5)
        for (toit, sol, _) in (CHAPEAUX if nom == "sud" else [(*COULOIR, 0)]):
            e = (s > toit[0][0]) & (s < toit[-1][0]) & (t > 0) & (t < 5)
            libre &= ~e
            k |= e & (t > (3.3 if nom == "sud" else 2.8)) & (t < 4.5) & (z > np.interp(s, *np.array(sol).T) + 1.6)
        mat = (abs(t) < .45) & (z > 9.75)
        d = (s - p["mats"][0] + p["mats"][1] / 2) % p["mats"][1] - p["mats"][1] / 2
        y = np.interp(abs(t), *np.array(AILE).T)                             # le laser traverse les ailes et voit aussi la toile en dessous : là, seuls les échos de l'aile comptent
        libre &= ~((abs(d) < .65) & (abs(t) > AILE[0][0]) & (z < (y + toile(p, np.minimum(abs(t), RIVE_T))) / 2))
        return k | (libre & (s > p["debut"][1]) & (s < FIN_TOILE) & (abs(t) < 3.2) & (z > 8.2) & (z < 10.4) & ~mat)
    faces = volume(nom)
    if planchers:
        faces = [(not t, c) for t, c in faces if not t and np.ptp(c[0][:, 2]) < 1.]
    return M.ecart(faces, m, axe, garde)


# ---------- habillage, quelques centimètres devant les volumes

def lisse(r, a, b, h=1.02, pas=1.46, lisses=(.12, .25, .38, .51, .64, .77), couleur=GRILLE):
    """Garde-corps droit ou en pente entre deux points (s, t, z) : poteaux, fils du grillage, main courante."""
    a, b = np.array(a, "f8"), np.array(b, "f8")
    n = max(int(round(np.hypot(*(b - a)[:2]) / pas)), 1)
    for x in np.linspace(0, 1, n + 1):
        q = a + (b - a) * x
        c = carre(q[0], q[1], .025, .025)
        r.fut(c, c, q[2] - .05, q[2] + h, couleur, False)
    for y in lisses:
        barre(r, a + (0, 0, h * y), b + (0, 0, h * y), .018, .018, couleur)
    barre(r, a + (0, 0, h), b + (0, 0, h), .06, .05, couleur)


def plaque(r, q, couleur, e=.05, sous=None):
    """Plaque plane vue des deux côtés, avec sa tranche."""
    q = dessus(q)
    surface(r, q, couleur)
    surface(r, (q - (0, 0, e))[::-1], sous or couleur)
    for a, b in zip(q, np.roll(q, -1, 0)):
        r.face([a - (0, 0, e), b - (0, 0, e), b, a], sous or couleur)


def volee(r, s0, z0, s1, z1, t0, t1):
    """Marches de tôle entre deux limons."""
    n = int(round((z1 - z0) / .17))
    ds, dz = (s1 - s0) / n, (z1 - z0) / n
    for k in range(n):
        a, b = sorted((s0 + ds * k, s0 + ds * (k + 1)))
        boite(r, a, b, t0 + .03, t1 - .03, z0 + dz * (k + 1) - .05, z0 + dz * (k + 1), DALLE, True)
    for t in (t0, t1):
        barre(r, (s0, t, z0 - .02), (s1, t, z1 - .02), .06, .34, BLANC_P)
        lisse(r, (s0, t, z0 + .1), (s1, t, z1 + .1), pas=1.1)


def pied(r, s, t, haut, ponton, l=.09, couleur=BLANC_P, eau=False):
    """Tube jusqu'au ponton, au quai ou, hors du ponton, jusque sous l'eau."""
    bas = -1.6 if eau else sol_quai(s, ponton) - .12
    r.fut(rond(s, t, l, 8), rond(s, t, l, 8), bas, haut, couleur, False)
    if not eau:
        c = carre(s, t, .19, .19)
        r.fut(c, c, bas, bas + .16, BETON)


def passerelle(tas, nom):
    p = PASSERELLES[nom]
    r = M.Repere(tas, *p["origine"], p["axe"])
    zs = lambda s: float(np.interp(s, *p["plancher"]))
    s0, pas = p["mats"]
    debut, dt = p["debut"]
    mats = [s0 + k * pas for k in MATS]

    # Tablier : deux voies, rives inclinées, poutre centrale bleue, consoles blanches
    coupes = [debut] + [s for s in mats if debut + .5 < s < FIN - .5] + [FIN]
    for a, b in zip(coupes, coupes[1:]):
        y, z = zs(a), zs(b)
        for c in (1, -1):
            fente = .35 if a > 0 else 0.
            for t0, t1, d0, d1, coul in ((fente, VOIE, .03, .03, DALLE), (VOIE, BORD, .03, -.17, BLANC_P)):
                surface(r, dessus([(a, c * t0, y + d0), (b, c * t0, z + d0), (b, c * t1, z + d1), (a, c * t1, y + d1)]), coul)
            surface(r, dessus([(a, c * BORD, y - .33), (b, c * BORD, z - .33), (b, c * .32, z - .5), (a, c * .32, y - .5)])[::-1], OMBRE_P)
            q = [(a, c * BORD, y - .33), (b, c * BORD, z - .33), (b, c * BORD, z - .17), (a, c * BORD, y - .17)]
            r.face(q if c < 0 else q[::-1], BLANC_P)
            if fente:                                                       # joues de la fente
                q = [(a, c * fente, y - .32), (b, c * fente, z - .32), (b, c * fente, z + .03), (a, c * fente, y + .03)]
                r.face(q if c > 0 else q[::-1], BLEU)
        barre(r, (a, 0, y - .58), (b, 0, z - .58), .7, .56, BLEU)
        if a > 0:
            surface(r, dessus([(a, -.35, y - .29), (b, -.35, z - .29), (b, .35, z - .29), (a, .35, y - .29)]), BLEU)
        for s in (a, (a + b) / 2):                                           # consoles
            for c in (1, -1):
                h = zs(s)
                q = [(s, c * .3, h - .84), (s, c * .3, h - .45), (s, c * 2.95, h - .3), (s, c * 2.95, h - .42)]
                for e, sens in ((.05, 1), (-.05, -1)):
                    x = np.array(q) + (e, 0, 0)
                    n = np.cross(x[1] - x[0], x[2] - x[0])
                    r.face(x if n[0] * sens > 0 else x[::-1], BLANC_P)
                x = np.array(q)[[0, 3]]
                surface(r, dessus([x[0] + (.05, 0, 0), x[0] - (.05, 0, 0), x[1] - (.05, 0, 0), x[1] + (.05, 0, 0)])[::-1], BLANC_P)
    for s, sens in ((debut, -1), (FIN, 1)):                                  # bouts du tablier
        h = zs(s)
        q = [(s, -BORD, h - .33), (s, -BORD, h - .17), (s, -VOIE, h + .03), (s, VOIE, h + .03), (s, BORD, h - .17), (s, BORD, h - .33), (s, .35, h - .5), (s, .35, h - .86), (s, -.35, h - .86), (s, -.35, h - .5)]
        surface(r, q if sens < 0 else q[::-1], BLANC_P)

    # Garde-corps : rives, ouverts devant les escaliers et les rampes ; double lisse au milieu
    def file(t, trous):
        x = [debut + .15] + [v for q in trous for v in q] + [FIN - .1]
        for a, b in zip(x[::2], x[1::2]):
            if b - a > .3:
                arrets = [a] + [s for s in p["plancher"][0] if a < s < b] + [b]
                for u, v in zip(arrets, arrets[1:]):
                    lisse(r, (u, t, zs(u) + .03), (v, t, zs(v) + .03))
    file(-VOIE, [])
    file(VOIE, [(max(a, debut + .15), b) for a, b in p["trous"]])
    lisse(r, (debut + .15, -VOIE, zs(debut) + .03), (debut + .15, VOIE, zs(debut) + .03))
    for t in (.3, -.3):
        for u, v in ((.1, 32.), (32., FIN - 1.2)):
            lisse(r, (u, t, zs(u) + .03), (v, t, zs(v) + .03), lisses=(.45,), pas=pas / 2, couleur=BLEU)

    # Mâts, bras, ailes
    for k, s in zip(MATS, mats):
        r.fut(carre(s, 0, .13, .13), carre(s, 0, .12, .12), zs(s) - .5, 9.7, BLANC_P, False)
        r.fut(carre(s, 0, .12, .12), carre(s, 0, .07, .07), 9.7, 11.8, BLANC_P)
        for c in (1, -1):
            barre(r, (s, c * .05, toile(p, .05) - .12), (s, c * 1.3, toile(p, 1.3) - .10), .10, .16, BLANC_P)
            barre(r, (s, c * 1.3, toile(p, 1.3) - .10), (s, c * (RIVE_T - .05), toile(p, RIVE_T) - .07), .09, .11, BLANC_P)
            aile = AILE[:2] if aile_courte(nom, k, c) else AILE
            barre(r, (s, c * .05, 9.0), (s, c * aile[1][0], aile[1][1] - .09), .11, .17, BLANC_P)
            if len(aile) > 2:
                barre(r, (s, c * aile[1][0], aile[1][1] - .09), (s, c * aile[-1][0], aile[-1][1] - .05), .09, .11, BLANC_P)
            for (a, y), (b, z) in zip(aile, aile[1:]):
                for d in (.66, -.66):
                    plaque(r, np.array([(s, c * a, y), (s, c * b, z), (s + d, c * b, z - .22), (s + d, c * a, y - .22)]) + (0, 0, .03), BLANC_P, .045, OMBRE_P)

    # Couverture : un panneau par demi-travée, nervures dessus, pannes dessous
    joints = [dt] + [s for m in mats for s in (m, m + pas / 2) if dt + .4 < s < FIN_TOILE - .4] + [FIN_TOILE]
    for a, b in zip(joints, joints[1:]):
        for c in (1, -1):
            for t0, t1 in zip(PLIS, PLIS[1:]):
                q = dessus([(a, c * t0, toile(p, t0)), (b, c * t0, toile(p, t0)), (b, c * t1, toile(p, t1)), (a, c * t1, toile(p, t1))])
                surface(r, q + (0, 0, .03), BLANC_P)
                surface(r, (q - (0, 0, .025))[::-1], OMBRE_P)
            for s in np.linspace(a, b, 4)[:-1]:
                for t0, t1 in ((0., 1.3), (1.3, RIVE_T)):
                    u, v = np.array((s, c * t0, toile(p, t0) + .045)), np.array((s, c * t1, toile(p, t1) + .045))
                    barre(r, u, v, .035, .045, BLANC_P)
    for c in (1, -1):
        for t, l, e, d in ((RIVE_T, .07, .16, -.03), (1.3, .06, .10, -.07)):
            barre(r, (dt, c * t, toile(p, t) + d), (FIN_TOILE, c * t, toile(p, t) + d), l, e, BLANC_P)
        for s in (dt, FIN_TOILE):                                            # bouts de la couverture
            for t0, t1 in zip(PLIS, PLIS[1:]):
                barre(r, (s, c * t0, toile(p, t0)), (s, c * t1, toile(p, t1)), .06, .12, BLANC_P)
    barre(r, (dt, 0, p["toile"][0] + .05), (FIN_TOILE, 0, p["toile"][0] + .05), .16, .05, BLANC_P)

    # Escaliers : du tablier à un palier, puis au quai sous le tablier
    for v in VOLEES:
        volee(r, *v)
    for a, b, t0, t1, z in PALIERS:
        plaque(r, [(a, t0, z + .03), (b, t0, z + .03), (b, t1, z + .03), (a, t1, z + .03)], DALLE, .22, BLANC_P)
    (a, b, t0, t1, z), (e, f, u0, u1, y) = PALIERS
    lisse(r, (a, t0, z), (a, t1, z), pas=1.1)
    lisse(r, (a, t1, z), (b, t1, z), pas=1.1)
    lisse(r, (a, t0, z), (b, t0, z), pas=1.1)
    lisse(r, (e, u1, y), (f, u1, y), pas=1.1)
    lisse(r, (f, VOIE, y), (f, u1, y), pas=1.1)
    for s, t, z in ((a + .15, t0 + .1, z), (a + .15, t1 - .1, z), (b - .1, t1 - .1, z), (f - .15, u1 - .1, y), (e + .15, u1 - .1, y)):
        pied(r, s, t, z - .15, p["ponton"], .07)
    # Traverse vue de part et d'autre du tablier, et ses jambes
    s = 58.75
    boite(r, s - .42, s + .42, -4.75, 4.8, 6., zs(s) - .1, BLANC_P, True)
    for t in (-4.55, 4.6):
        pied(r, s, t, 6.02, p["ponton"], .13)

    if nom == "sud":
        for toit, sol, poteaux in CHAPEAUX:
            chapeau(r, p, toit, sol, poteaux)
    else:
        couloir(r, p)
        plate_forme(r, p)


def chapeau(r, p, toit, sol, poteaux):
    """Rampe couverte vers une porte haute : toit clair, tôle ajourée sur les pentes, planchers, tubes verticaux."""
    (t0, t1), (u0, u1) = TOIT_C, SOL_C
    zt, zp = (lambda s, l=np.array(l).T: float(np.interp(s, *l)) for l in (toit, sol))
    for (a, y), (b, z) in zip(toit, toit[1:]):
        plaque(r, np.array([(a, t0, y), (b, t0, z), (b, t1, z), (a, t1, y)]) + (0, 0, .03), CREME if abs(z - y) < .3 else (156, 142, 116, 255), .06, OMBRE_P)
        for s in np.arange(a + .4, b - .1, .55):                             # nervures
            barre(r, (s, t0, zt(s) + .05), (s, t1, zt(s) + .05), .05, .05, CREME)
        for t in (t0, t1):
            barre(r, (a, t, y - .06), (b, t, z - .06), .07, .22, BLANC_P)
    for s in (toit[0][0], toit[-1][0]):
        barre(r, (s, t0, zt(s) - .06), (s, t1, zt(s) - .06), .07, .22, BLANC_P)
    for (a, y), (b, z) in zip(sol, sol[1:]):
        plaque(r, np.array([(a, u0, y), (b, u0, z), (b, u1, z), (a, u1, y)]) + (0, 0, .03), DALLE, .2, BLANC_P)
        if abs(y - z) > .1:
            for s in np.arange(min(a, b) + .3, max(a, b), .4):               # tasseaux contre la glissade
                barre(r, (s, u0 + .15, zp(s) + .04), (s, u1 - .15, zp(s) + .04), .04, .04, GRILLE)
        elif y < 7:
            plaque(r, np.array([(a, VOIE, y), (b, VOIE, y), (b, u0, y), (a, u0, y)]) + (0, 0, .028), DALLE, .2, BLANC_P)
        lisse(r, (a, u1, y + .03), (b, u1, z + .03), pas=1.2)
        if y > 7 or z > 7:
            lisse(r, (a, u0, y + .03), (b, u0, z + .03), pas=1.2)
    for s in (sol[0][0], sol[-1][0]):
        lisse(r, (s, u0, zp(s) + .03), (s, u1, zp(s) + .03), pas=1.2)
    for s in poteaux:
        for t in (u0 - .02, u1 - .22):
            for d in ((-.16, .16) if zt(s) > 11 else (0.,)):
                pied(r, s + d, t, zt(s) - .05, p["ponton"], .075)
        barre(r, (s, u0 - .1, zp(s) - .25), (s, u1, zp(s) - .25), .1, .16, BLANC_P)
        barre(r, (s, t0 + .05, zt(s) - .12), (s, t1 - .05, zt(s) - .12), .1, .14, BLANC_P)
    for (s, z), (e, y) in zip(toit, toit[1:]):                               # tôle ajourée ocre aux deux bouts des pentes
        if abs(y - z) > .3:
            x = s if z < y else e
            for h in np.arange(.12, .75, .12):
                barre(r, (x, u0, min(z, y) - .1 - h), (x, u1, min(z, y) - .1 - h), .03, .05, OCRE)


def couloir(r, p):
    """Couloir couvert incliné du nord : toit, plancher et rives au laser ; il débouche sur le tablier."""
    toit, sol = COULOIR
    zt, zp = (lambda s, l=np.array(l).T: float(np.interp(s, *l)) for l in (toit, sol))
    for (a, y), (b, z) in zip(toit, toit[1:]):
        plaque(r, np.array([(a, 2.45, y), (b, 2.45, z), (b, 4.6, z), (a, 4.6, y)]) + (0, 0, .03), BLANC_P, .07, OMBRE_P)
        for t in (2.45, 4.6):
            barre(r, (a, t, y - .05), (b, t, z - .05), .06, .2, BLANC_P)
    for s in np.arange(33.8, 50.6, .8):
        barre(r, (s, 2.45, zt(s) + .05), (s, 4.6, zt(s) + .05), .05, .05, BLANC_P)
    for s in (toit[0][0], toit[-1][0]):
        barre(r, (s, 2.45, zt(s) - .05), (s, 4.6, zt(s) - .05), .06, .2, BLANC_P)
    for (a, y), (b, z) in zip(sol, sol[1:]):
        plaque(r, np.array([(a, 2.6, y), (b, 2.6, z), (b, 4.45, z), (a, 4.45, y)]) + (0, 0, .03), DALLE, .18, BLANC_P)
        for t in (2.6, 4.45):
            barre(r, (a, t, y - .1), (b, t, z - .1), .1, .3, BLANC_P)
            if t > 3 or b < 49:
                lisse(r, (a, t, y + .03), (b, t, z + .03))
    plaque(r, np.array([(48.9, VOIE, 6.45), (50.5, VOIE, 6.45), (50.5, 2.6, 6.45), (48.9, 2.6, 6.45)]) + (0, 0, .03), DALLE, .2, BLANC_P)
    for s in (sol[0][0], sol[-1][0]):
        lisse(r, (s, 2.6, zp(s) + .03), (s, 4.45, zp(s) + .03), pas=.95)
    for s in np.linspace(33.4, 50.4, 8):                                    # montants du couloir
        for t in (2.55, 4.5):
            c = carre(s, t, .045, .045)
            r.fut(c, c, zp(s) - .1, zt(s) - .05, BLANC_P, False)
    for s in (34.2, 42.3, 50.):
        for t in (2.75, 4.3):
            pied(r, s, t, zp(s) - .15, p["ponton"], .1, eau=t > 4 and s < 43.6)
        barre(r, (s, 2.6, zp(s) - .26), (s, 4.45, zp(s) - .26), .12, .2, BLANC_P)


def plate_forme(r, p):
    """Plate-forme basse du nord, sur quatre pieds : une passerelle de bord s'y pose."""
    a, b, t0, t1, z = TOUR
    plaque(r, np.array([(a, t0, z), (b, t0, z), (b, t1, z), (a, t1, z)]) + (0, 0, .03), DALLE, .2, BLEU)
    coins = [(a, t0), (b, t0), (b, t1), (a, t1)]
    for x, y in zip(coins, coins[1:] + coins[:1]):
        lisse(r, (*x, z + .03), (*y, z + .03), pas=1.2)
    q = [(a + .12, t0 + .12), (b - .12, t0 + .12), (b - .12, t1 - .12), (a + .12, t1 - .12)]
    for x, y in zip(q, q[1:] + q[:1]):
        pied(r, *x, z - .15, p["ponton"], .08, BLEU)
        for h in (3.3, z - .3):
            barre(r, (*x, h), (*y, h), .07, .1, BLEU)
        barre(r, (*x, 1.7), (*y, 3.3), .05, .05, BLEU)
        barre(r, (*y, 3.3), (*x, z - .3), .05, .05, BLEU)


def tours(tas):
    """Tours carrées en treillis bleu sous la poutre centrale, sur un dé de béton. Vues en photo, place confirmée par quelques échos ; section et dessin déduits."""
    n = 0
    for p in PASSERELLES.values():
        r = M.Repere(tas, *p["origine"], p["axe"])
        for k in SUPPORTS:
            s = p["mats"][0] + k * p["mats"][1]
            bas, haut = sol_quai(s, p["ponton"]), float(np.interp(s, *p["plancher"])) - .84
            boite(r, s - .85, s + .85, -.72, .72, bas - .2, bas + .3, BETON)          # à 3 cm du pied de l'escalier
            c = carre(s, 0, .55, .55)
            for x in c:
                q = carre(*x, .06, .06)
                r.fut(q, q, bas + .3, haut, BLEU, False)
            niveaux = np.linspace(bas + .38, haut - .06, 5)
            for x, y in zip(c, c[1:] + c[:1]):
                for z in niveaux:
                    barre(r, (*x, z), (*y, z), .06, .08, BLEU)
                for i, (z0, z1) in enumerate(zip(niveaux, niveaux[1:])):
                    barre(r, (*x, z0), (*y, z1), .05, .05, BLEU)
                    barre(r, (*y, z0), (*x, z1), .045, .045, BLEU)
            boite(r, s - .7, s + .7, -.6, .6, haut - .02, haut + .1, BLEU, True)
            n += 1
    return n


def poser(tas):
    for nom in PASSERELLES:
        passerelle(tas, nom)


if __name__ == "__main__":
    for nom in PASSERELLES:
        tas = M.R.Tas("essai")
        passerelle(tas, nom)
        print(nom, sum(len(x[1]) for d in tas.d.values() for l in d.values() for x in l), "triangles", "toits", ecart(nom), "planchers", ecart(nom, True))
