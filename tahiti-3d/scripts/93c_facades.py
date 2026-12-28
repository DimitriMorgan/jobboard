"""Images de près des façades, toutes fabriquées ici : ce qui est posé dans les loggias, et la peau des murs qui ne sont pas un enduit lisse.

  T_Bati_Loggias     Huit silhouettes découpées, tirées de nos propres modèles 3D. La loggia est creusée par la matière du mur (ue/bati.py), sans géométrie : on ne
                     peut rien y poser. La matière y dresse donc ces images, à 40 ou 75 cm du mur du fond. Chaque case montre 1,40 x 1,40 m, le bas au sol, vue
                     de face, en vraie grandeur : 0 deux chaises, 1 table et chaise, 2 étendoir garni, 3 grande plante en pot, 4 plante et climatiseur au sol,
                     5 cartons et casiers, 6 poubelle et diable, 7 présentoir garni. Les cases 0 à 4 vont aux logements, 3 à 7 aux galeries.
  T_Bati_Parements   Quatre parements raccordés, 2 x 2 : clins de 17 cm (3,40 m par image), panneaux de 1,22 m à couvre-joints (2,44 m), parpaings de 40 x 20 cm
                     (1,60 m), planches de 14 cm (2,24 m). R la teinte (0,8 vaut 1 ; moyenne 0,95), V et B la pente vers la droite et vers le haut.
Entrées : produits/modeles/bati (77_objets.py, 93_bati.py), produits/modeles/objets
Sorties : produits/unreal/matieres/T_Bati_Loggias.png (2048 x 1024) et T_Bati_Parements.png (2048 x 2048)
Usage : python scripts/93c_facades.py [loggias] [parements]          (sans argument : les deux, une demi-minute)
"""
import importlib
import sys

import numba
import numpy as np
from scipy import ndimage as ndi

from commun import PRODUITS

COTE, CASE, FIN = 1.40, 512, 3
BOIS, FER, GRIS, NOIR, CARTON = (.30, .20, .11), (.50, .50, .49), (.34, .34, .33), (.03, .03, .032), (.36, .24, .13)
LINGE = [(.80, .78, .73), (.34, .50, .70), (.60, .10, .08), (.10, .16, .34), (.80, .56, .12), (.72, .36, .42)]


@numba.njit(cache=True)
def dessiner(Q, C, n, im, fond):
    """Faces vues de face : Q (droite, haut, vers nous) en pixels, C couleur déjà éclairée. La plus proche gagne."""
    for k in range(len(Q)):
        a, b, c = Q[k, 0], Q[k, 1], Q[k, 2]
        s = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(s) < 1e-9:
            continue
        x0, x1 = max(int(min(a[0], b[0], c[0])), 0), min(int(max(a[0], b[0], c[0])) + 1, n - 1)
        y0, y1 = max(int(min(a[1], b[1], c[1])), 0), min(int(max(a[1], b[1], c[1])) + 1, n - 1)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                u = ((b[0] - a[0]) * (y + .5 - a[1]) - (b[1] - a[1]) * (x + .5 - a[0])) / s
                v = ((c[1] - a[1]) * (x + .5 - a[0]) - (c[0] - a[0]) * (y + .5 - a[1])) / s
                if u < 0 or v < 0 or u + v > 1:
                    continue
                z = a[2] + v * (b[2] - a[2]) + u * (c[2] - a[2])
                if z > fond[y, x]:
                    fond[y, x] = z
                    im[y, x, :3] = C[k]
                    im[y, x, 3] = 1


class Case:
    """Une case : des faces (profondeur vers nous, droite, haut), en mètres, et leur couleur."""

    def __init__(self):
        self.P, self.N, self.C = [], [], []

    def pave(self, x0, x1, y0, y1, z0, z1, rvb):
        """x : vers nous ; y : à droite ; z : en haut."""
        q = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], "f8")
        for f, n in (((4, 6, 7, 5), (1, 0, 0)), ((1, 5, 7, 3), (0, 0, 1)), ((0, 4, 5, 1), (0, -1, 0)), ((2, 3, 7, 6), (0, 1, 0))):
            for t in ((0, 1, 2), (0, 2, 3)):
                self.P.append(q[[f[i] for i in t]]), self.N.append(n), self.C.append(rvb)
        return self

    def modele(self, dossier, nom, y, z=0., tour=0., x=0., ton=(1, 1, 1), taille=1.):
        """Un modèle posé en (y, z), tourné de `tour` degrés. `ton` remplit la part de couleur que ses sommets laissent à l'instance."""
        c, s = np.cos(np.radians(tour)), np.sin(np.radians(tour))
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        for m in importlib.import_module("87_volumes").lire(PRODUITS / "modeles" / dossier / f"{nom}.glb").values():
            p, n = m["POSITION"] * taille @ R.T + (x, y, z), m["NORMAL"] @ R.T
            k = m["COLOR_0"].astype("f8") / 255
            part = k[:, 3:] if dossier == "bati" else 0
            k = k[:, :3] * (1 - part + part * np.array(ton))
            self.P += list(p[m["I"]])
            self.N += list(n[m["I"]].mean(1))
            self.C += list(k[m["I"]].mean(1))
        return self

    def image(self):
        n = CASE * FIN
        P, N, C = np.array(self.P), np.array(self.N, "f8"), np.array(self.C, "f8")
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        N[N[:, 0] < 0] *= -1                                                # une feuille se voit des deux côtés
        jour = .50 + .30 * N[:, 0] + .34 * np.clip(N[:, 2], -.6, 1) + .10 * N[:, 1]
        jour *= .72 + .28 * np.clip(P[:, :, 2].mean(1) / .5, 0, 1)            # le sol d'une loggia est sombre
        Q = np.stack([(P[..., 1] / COTE + .5) * n, (1 - P[..., 2] / COTE) * n - 1, P[..., 0]], -1)
        im, fond = np.zeros((n, n, 4)), np.full((n, n), -1e9)
        dessiner(Q, C * jour[:, None], n, im, fond)
        a = im.reshape(CASE, FIN, CASE, FIN, 4).mean((1, 3))
        a[..., :3] /= np.maximum(a[..., 3:], 1e-6)
        vide = a[..., 3] < .02                                              # la couleur déborde de la découpe, sinon un liseré noir au loin
        k = ndi.distance_transform_edt(vide, return_distances=False, return_indices=True)
        a[..., :3] = a[..., :3][k[0], k[1]]
        return a


def cases():
    rng = np.random.default_rng(9340)
    yield Case().modele("bati", "chaise", -.32, tour=18, ton=(.86, .85, .82)).modele("bati", "chaise", .34, tour=-24, x=-.1, ton=(.86, .85, .82))
    c = Case().modele("bati", "table", .22, ton=(.86, .85, .82)).modele("bati", "chaise", -.30, tour=65, ton=(.10, .30, .17))
    yield c
    # Étendoir pliant : deux pieds croisés, des fils, du linge à cheval
    c = Case()
    for y in (-.60, .58):
        for k in range(24):
            t = k / 24
            for s in (-1, 1):
                c.pave(s * (.30 - .60 * t) - .012, s * (.30 - .60 * t) + .012, y, y + .022, t * .98, t * .98 + .05, FER)
    for x in (-.30, -.10, .10, .30):
        c.pave(x - .003, x + .003, -.62, .62, .985, .993, FER)
    y = -.56
    for i in range(6):
        l = rng.uniform(.13, .24)
        if y + l > .58:
            break
        h, x = rng.uniform(.26, .58), rng.choice((-.10, .10, .30))
        ton = np.array(LINGE[i % len(LINGE)])
        for k in range(14):                                                # des plis
            o = .012 * np.sin(k * 1.7 + i)
            c.pave(x + o, x + o + .012, y + l * k / 14, y + l * (k + 1) / 14, .99 - h - .012 * np.sin(k * .5 + i), 1.0, ton * (.86 + .14 * np.sin(k * 1.7 + i + 1)))
        y += l + rng.uniform(.01, .05)
    yield c
    yield Case().modele("bati", "plante_b", 0, ton=(1, 1, 1))
    yield Case().modele("bati", "plante_a", .42, ton=(1, 1, 1)).modele("objets", "climatiseur", -.17)
    # Cartons et casiers à bouteilles
    c = Case()
    for y0, y1, z0, z1, ton in ((-.62, -.10, 0, .40, CARTON), (-.55, -.14, .40, .72, (.40, .28, .16)), (-.06, .34, 0, .30, CARTON)):
        c.pave(-.2, .2, y0, y1, z0, z1, ton).pave(.2, .203, (y0 + y1) / 2 - .025, (y0 + y1) / 2 + .025, z0, z1, (.46, .36, .22)).pave(.2, .202, y0, y1, z1 - .012, z1, (.20, .13, .07))
    for k, ton in enumerate(((.50, .06, .05), (.07, .16, .34), (.50, .06, .05))):
        y = .36 if k < 2 else .02
        z = {0: 0, 1: .29, 2: .30}[k]
        c.pave(-.15, .15, y, y + .32, z, z + .27, ton)
        for i in range(4):
            c.pave(.15, .152, y + .03 + .07 * i, y + .08 + .07 * i, z + .05, z + .20, tuple(.35 * v for v in ton))
    yield c
    c = Case().modele("objets", "poubelle", -.30)
    for y in (.18, .50):
        c.pave(0, .03, y, y + .03, .10, 1.22, (.42, .06, .05))
    for z in (.30, .62, .94, 1.20):
        c.pave(0, .03, .18, .53, z, z + .025, (.42, .06, .05))
    yield c.pave(0, .30, .16, .55, .04, .06, (.42, .06, .05)).pave(.02, .22, .12, .17, 0, .22, NOIR).pave(.02, .22, .54, .59, 0, .22, NOIR)
    # Présentoir à trois tablettes
    c = Case()
    for y in (-.56, .53):
        c.pave(-.18, .18, y, y + .03, 0, 1.24, (.62, .61, .58))
    for i, z in enumerate((.12, .50, .88)):
        c.pave(-.18, .22, -.56, .56, z, z + .03, (.62, .61, .58))
        y = -.52
        while y < .42:
            l, h = rng.uniform(.05, .13), rng.uniform(.12, .27)
            c.pave(-.05, rng.uniform(.10, .20), y, y + l, z + .03, z + .03 + h, np.array(LINGE[rng.integers(6)]) * rng.uniform(.6, 1.1))
            y += l + rng.uniform(.004, .03)
    yield c.pave(-.2, .22, -.58, .58, 1.22, 1.30, (.10, .30, .34))


def loggias():
    images = importlib.import_module("93_bati_images")
    page = np.zeros((2 * CASE, 4 * CASE, 4))
    for i, c in enumerate(cases()):
        page[i // 4 * CASE:(i // 4 + 1) * CASE, i % 4 * CASE:(i % 4 + 1) * CASE] = c.image()
    page[..., :3] = images.srgb(page[..., :3])
    page[..., 3] *= 255
    images.deposer("T_Bati_Loggias", page, "RGBA")


def parements(n=1024):
    """Chaque peau part d'un relief en millimètres : la pente s'en déduit, l'ombre des joints aussi. Ligne 0 en haut."""
    rng = np.random.default_rng(9350)
    bruit = importlib.import_module("77_objets").bruit

    def peau(cote, relief, teinte):
        pas = cote * 1000 / n                                               # mm par pixel
        dx = (np.roll(relief, -1, 1) - np.roll(relief, 1, 1)) / (2 * pas)
        dy = (np.roll(relief, 1, 0) - np.roll(relief, -1, 0)) / (2 * pas)   # vers le haut
        creux = np.clip(ndi.gaussian_filter(relief, 9 / pas, mode="wrap") - relief, 0, None)
        teinte = teinte * (1 - np.clip(creux * .13, 0, .62))
        return np.dstack([teinte * .95 / teinte.mean() * .8, np.clip(.502 - dx * .5, 0, 1), np.clip(.502 - dy * .5, 0, 1)])

    x, y = (np.arange(n) + .5) / n, 1 - (np.arange(n) + .5) / n               # y : hauteur depuis le bas
    X, Y = np.meshgrid(x, y)
    fil = lambda ay, ax: bruit(n, rng, 1.1, (ay, ax))                        # veines étirées : 1, 26 le long, 26, 1 debout
    r = []
    # Clins : 20 lames. La rive basse déborde de 12 mm ; joints bout à bout au hasard, deux clous tous les 60 cm
    rang, f = np.floor(Y * 20).astype(int), (Y * 20) % 1
    relief, ton = 12 * (1 - f) + 2.4 * (fil(1., 26.) - .5), .92 + .12 * rng.random(20)[rang] + .07 * (fil(1., 18.) - .5)
    relief -= 5 * np.clip(1 - f * .17 / .008, 0, 1)                          # arête basse adoucie
    for k in range(20):
        l = rang == k
        for q in rng.random(rng.integers(1, 3)):
            d = np.abs((X - q + .5) % 1 - .5) * 3400
            relief[l & (d < 2.6)] -= 4
        for q in (np.arange(6) + rng.random() * .3) / 6:
            d = np.hypot(((X - q + .5) % 1 - .5) * 3400, (f - .17) * 170)
            ton[l & (d < 5)] *= .72
    r.append(peau(3.40, relief, ton))
    # Panneaux : couvre-joints de 45 x 10 mm, à cheval sur les bords pour que le raccord tombe dessous
    d = np.abs((X * 2 + .5) % 1 - .5) * 1220
    relief = 10 * np.clip((25 - d) / 4, 0, 1) + 1.6 * (fil(20., 1.) - .5) * (d > 26)
    ton = .96 + .05 * rng.random(2)[np.floor(X * 2).astype(int)] + .09 * (fil(14., 1.) - .5) + .05 * (d < 24)
    v = np.hypot(np.abs(d - 60), (((Y * 8 + .5) % 1) - .5) * 305)
    ton = np.where(v < 5, ton * .75, ton)
    r.append(peau(2.44, relief, ton))
    # Parpaings : 4 x 8, joints creux de 10 mm, grain ouvert, un badigeon qui bouche à moitié
    rang = np.floor(Y * 8).astype(int)
    u = X * 4 + .5 * (rang % 2)
    d = np.minimum(np.abs((u + .5) % 1 - .5) * 400, np.abs((Y * 8 + .5) % 1 - .5) * 200)
    grain = bruit(n, rng, .8)
    trous = np.clip((grain - .90) / .10, 0, 1)
    relief = -4.5 * np.clip((8.5 - d + 3 * (bruit(n, rng, 1.2) - .5)) / 5, 0, 1) - 1.4 * trous + 1.0 * (bruit(n, rng, 1.0) - .5)
    ton = .90 + .15 * rng.random((8, 4))[rang, np.floor(u).astype(int) % 4] + .10 * (bruit(n, rng, 1.4) - .5) - .07 * trous
    r.append(peau(1.60, relief, ton))
    # Planches verticales : 16, jointives, bords arrondis, noeuds
    rang, f = np.floor(X * 16).astype(int), (X * 16) % 1
    d = np.minimum(f, 1 - f) * 140
    relief = -7 * np.clip(1 - d / 4.5, 0, 1) ** 1.5 + 1.8 * (fil(30., 1.) - .5)
    ton = .92 + .12 * rng.random(16)[rang] + .14 * (fil(22., 1.) - .5)
    for _ in range(40):
        a, b = rng.random(2)
        q = np.hypot(((X - a + .5) % 1 - .5) * 2240, ((Y - b + .5) % 1 - .5) * 2240 * .6)
        ton = np.where(q < rng.uniform(5, 11), ton * .8, ton)
    r.append(peau(2.24, relief, ton))
    page = np.concatenate([np.concatenate(r[:2], 1), np.concatenate(r[2:], 1)])
    importlib.import_module("93_bati_images").deposer("T_Bati_Parements", np.dstack([page, np.ones((2 * n, 2 * n))]) * 255, "RGBA")


if __name__ == "__main__":
    for f in sys.argv[1:] or ("loggias", "parements"):
        globals()[f]()
