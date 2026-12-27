"""Fabrique les images des panneaux d'affichage, banderoles, oriflammes, chevalets et panneaux de rue : une seule planche, lue par la matière M_Rue.

Tout est dessiné ici, en aplats et en dégradés : fruits, vagues, fleurs, motifs polynésiens abstraits, mots courants. Aucune marque, aucun nom réel, aucun
visage, aucune photo, aucun numéro de téléphone. Police : DejaVu, livrée avec matplotlib (licence libre).
Le motif « tapa » est une composition géométrique au hasard (triangles, losanges, feuilles, chevrons) : aucun motif ni tatouage existant n'est copié.
Sortie : produits/modeles/rue_mobilier/T_Rue_Visuels.png. Usage : python scripts/92_visuels.py, ou `visuels` dans 92_rue.py
"""
import os

import matplotlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

from commun import PRODUITS

SORTIE = PRODUITS / "modeles" / "rue_mobilier"
COTE, E = 4096, 2                       # image finale ; dessin au double, puis réduit
# genre : (coin haut gauche en points, taille d'une case, colonnes, nombre). Le rang est aussi celui de l'UV : u + 2 x genre
CASES = {"affiche": ((0, 0), (1024, 768), 4, 16), "banderole": ((0, 3072), (1024, 256), 4, 8), "oriflamme": ((0, 3584), (224, 512), 6, 6),
         "chevalet": ((1344, 3584), (320, 512), 5, 5), "rond": ((2944, 3584), (256, 256), 4, 4), "carre": ((2944, 3840), (256, 256), 4, 4)}
D = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
GRAS, ITAL, SERIF, FIN = (os.path.join(D, n) for n in ("DejaVuSans-Bold.ttf", "DejaVuSans-BoldOblique.ttf", "DejaVuSerif-BoldItalic.ttf", "DejaVuSans.ttf"))
BLANC, NOIR = (248, 247, 242), (24, 24, 26)


def fond(l, h, a, b, angle=90, puissance=1.):
    """Dégradé de a vers b ; angle 90 : de haut en bas."""
    x, y = np.meshgrid(np.linspace(-.5, .5, l), np.linspace(-.5, .5, h))
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    t = x * c + y * s
    t = ((t - t.min()) / np.ptp(t))[..., None] ** puissance
    return Image.fromarray((np.array(a) * (1 - t) + np.array(b) * t).round().astype("u1"))


def halo(im, x, y, r, couleur, force=1.):
    """Lueur ronde fondue dans le fond."""
    l, h = im.size
    X, Y = np.meshgrid(np.arange(l) - x, np.arange(h) - y)
    k = (np.exp(-(X ** 2 + Y ** 2) / (2 * r * r)) * force)[..., None]
    im.paste(Image.fromarray((np.asarray(im) * (1 - k) + np.array(couleur) * k).round().astype("u1")))


def volume(im, points, clair, sombre, lumiere=(-.35, -.45), force=1.):
    """Forme pleine éclairée d'un côté : fruit, pétale."""
    p = np.asarray(points, "f8")
    a, b = np.floor(p.min(0)).astype(int) - 2, np.ceil(p.max(0)).astype(int) + 2
    w, h = b - a
    m = Image.new("L", (int(w), int(h)))
    ImageDraw.Draw(m).polygon([tuple(q) for q in p - a], fill=255)
    X, Y = np.meshgrid(np.linspace(-1, 1, w), np.linspace(-1, 1, h))
    t = np.clip(np.hypot(X - lumiere[0], Y - lumiere[1]) / 1.45, 0, 1)[..., None] ** 1.3 * force
    im.paste(Image.fromarray((np.array(clair) * (1 - t) + np.array(sombre) * t).round().astype("u1")), tuple(int(v) for v in a), m)


def texte(im, mot, boite, couleur, police=GRAS, bord=None, epais=0, ombre=None, cadrer="c", serrer=1.):
    """Le mot tient dans la boîte (x0, y0, x1, y1) : hauteur donnée, resserré s'il le faut. serrer : largeur maximale par rapport à la normale."""
    x0, y0, x1, y1 = boite
    f = ImageFont.truetype(police, 400)
    g = ImageDraw.Draw(im).textbbox((0, 0), mot, font=f, stroke_width=epais * 4)
    w, h = g[2] - g[0], g[3] - g[1]
    m, c = Image.new("L", (w, h)), Image.new("L", (w, h))
    ImageDraw.Draw(m).text((-g[0], -g[1]), mot, font=f, fill=255)
    ImageDraw.Draw(c).text((-g[0], -g[1]), mot, font=f, fill=255, stroke_width=epais * 4)
    e = (y1 - y0) / h
    W, H = int(min(w * e * serrer, x1 - x0)), int(y1 - y0)
    if w * e * serrer > (x1 - x0) * 1.35:                  # trop long : on réduit aussi la hauteur
        H = int(H * 1.35 * (x1 - x0) / (w * e * serrer))
    m, c = (i.resize((max(W, 1), max(H, 1)), Image.LANCZOS) for i in (m, c))
    x = int({"c": (x0 + x1 - W) / 2, "g": x0, "d": x1 - W}[cadrer])
    y = int((y0 + y1 - H) / 2)
    if ombre:
        im.paste(Image.new("RGB", (W, H), ombre), (x + H // 16, y + H // 16), c)
    if bord:
        im.paste(Image.new("RGB", (W, H), bord), (x, y), c)
    im.paste(Image.new("RGB", (W, H), couleur), (x, y), m)


def tapa(l, h, encre, papier, rng, pas=None, vieux=.0):
    """Quadrillage de motifs géométriques, chacun tiré au hasard."""
    im = Image.new("RGB", (l, h), papier)
    d = ImageDraw.Draw(im)
    pas = pas or h // 5
    for j in range(-(-h // pas)):
        genre = rng.integers(0, 6)
        for i in range(-(-l // pas) + 1):
            g = genre if rng.random() < .6 else rng.integers(0, 6)
            x, y, p = i * pas, j * pas, pas
            t = max(2, p // 26)
            if g == 0:                                      # dents
                for k in range(4):
                    for m in range(3):
                        a, b = x + k * p / 4, y + m * p / 3
                        d.polygon([(a + p * .02, b + p * .30), (a + p * .23, b + p * .30), (a + p * .125, b + p * .05)], fill=encre)
            elif g == 1:                                    # losanges emboîtés
                for k, q in enumerate((.48, .36, .24, .12)):
                    d.polygon([(x + p / 2, y + p / 2 - p * q), (x + p / 2 + p * q, y + p / 2), (x + p / 2, y + p / 2 + p * q), (x + p / 2 - p * q, y + p / 2)], fill=papier if k % 2 else encre)
            elif g == 2:                                    # quatre feuilles
                d.rectangle([x, y, x + p, y + p], fill=encre)
                for k in range(4):
                    a = np.radians(45 + 90 * k)
                    s = np.linspace(0, np.pi, 14)
                    u = np.r_[np.c_[s / np.pi, .17 * np.sin(s)], np.c_[s[::-1] / np.pi, -.17 * np.sin(s[::-1])]] * p * .62 + [p * .04, 0]
                    q = np.c_[u[:, 0] * np.cos(a) - u[:, 1] * np.sin(a), u[:, 0] * np.sin(a) + u[:, 1] * np.cos(a)] + [x + p / 2, y + p / 2]
                    d.polygon([tuple(v) for v in q], fill=papier)
            elif g == 3:                                    # chevrons
                for k in range(5):
                    b = y + k * p / 5
                    d.line([(x, b + p * .16), (x + p / 2, b), (x + p, b + p * .16)], fill=encre, width=t * 2, joint="curve")
            elif g == 4:                                    # vagues
                s = np.linspace(0, 1, 30)
                for k in range(4):
                    d.line([(x + p * u, y + p * (.14 + .24 * k + .07 * np.sin(4 * np.pi * u))) for u in s], fill=encre, width=t * 2, joint="curve")
            else:                                           # damier fin et point
                for k in range(4):
                    for m in range(4):
                        if (k + m) % 2:
                            d.rectangle([x + k * p / 4, y + m * p / 4, x + (k + 1) * p / 4, y + (m + 1) * p / 4], fill=encre)
            d.rectangle([x, y, x + p, y + p], outline=encre, width=t)
    return im


def feuille(im, x, y, long, large, angle, clair, sombre, nervure=True):
    s = np.linspace(0, np.pi, 30)
    e = np.sin(s) ** .8 * large / 2
    u = np.r_[np.c_[s / np.pi * long, e], np.c_[s[::-1] / np.pi * long, -e[::-1]]]
    c, q = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    R = np.array([[c, q], [-q, c]])
    volume(im, u @ R + [x, y], clair, sombre, (-.2, -.6))
    if nervure:
        d = ImageDraw.Draw(im)
        w = max(2, int(large / 40))
        d.line([(x, y), tuple(np.array([long * .97, 0]) @ R + [x, y])], fill=sombre, width=w * 2)
        for t in np.linspace(.14, .86, 9):
            k = np.sin(np.pi * t) ** .8 * large * .46
            for o in (-1, 1):
                d.line([tuple(np.array([long * t, 0]) @ R + [x, y]), tuple(np.array([long * min(t + .09, 1), o * k]) @ R + [x, y])], fill=sombre, width=w)


def palme(im, x, y, long, angle, couleur, sombre, courbe=.35):
    d = ImageDraw.Draw(im)
    s = np.linspace(0, 1, 26)
    a = np.radians(angle)
    base = np.c_[np.cos(a) * s, np.sin(a) * s + courbe * s ** 2] * long + [x, y]
    d.line([tuple(p) for p in base], fill=sombre, width=max(2, int(long / 70)))
    for k in range(2, 26):
        t = base[k] - base[k - 1]
        b = np.arctan2(t[1], t[0])
        l = long * .34 * np.sin(np.pi * (.12 + .84 * s[k])) + long * .03
        for o in (-1, 1):
            f = b + o * (1.15 - .55 * s[k])
            p, q = base[k], base[k] + l * np.array([np.cos(f), np.sin(f) + .25])
            n = np.array([-(q - p)[1], (q - p)[0]]) / l * long * .014
            d.polygon([tuple(p + n), tuple(p - n), tuple(q)], fill=couleur if o > 0 else sombre)


def hibiscus(im, x, y, r, clair, sombre, angle=0.):
    for k in range(5):
        a = np.radians(angle + 72 * k)
        s = np.linspace(-1, 1, 40)
        bord = 1 + .05 * np.sin(s * 14)
        u = np.c_[np.r_[0, (.62 + .40 * np.cos(s * np.pi / 2)) * bord], np.r_[0, .54 * np.sin(s * np.pi / 2) * bord]] * r
        volume(im, np.c_[u[:, 0] * np.cos(a) - u[:, 1] * np.sin(a), u[:, 0] * np.sin(a) + u[:, 1] * np.cos(a)] + [x, y], clair, sombre, (-.3, -.3))
        d = ImageDraw.Draw(im)
        for t in (-.18, 0, .18):
            d.line([(x, y), (x + r * .8 * np.cos(a + t), y + r * .8 * np.sin(a + t))], fill=sombre, width=max(1, int(r / 60)))
    halo(im, x, y, r * .16, tuple(int(c * .55) for c in sombre), .9)
    d = ImageDraw.Draw(im)
    a = np.radians(angle + 36)
    q = (x + r * .75 * np.cos(a), y + r * .75 * np.sin(a))
    d.line([(x, y), q], fill=(250, 214, 92), width=max(2, int(r / 14)))
    for k in range(9):
        t = .55 + .05 * k
        for o in (-1, 1):
            c = (x + (q[0] - x) * t * 1.3 - o * r * .05 * np.sin(a), y + (q[1] - y) * t * 1.3 + o * r * .05 * np.cos(a))
            d.ellipse([c[0] - r / 34, c[1] - r / 34, c[0] + r / 34, c[1] + r / 34], fill=(255, 190, 40))


def ovale(x, y, a, b, angle=0., pointe=0., n=70):
    s = np.linspace(0, 2 * np.pi, n)[:-1]
    u = np.c_[a * np.cos(s), b * np.sin(s) * (1 + pointe * np.cos(s))]
    c, q = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    return np.c_[u[:, 0] * c - u[:, 1] * q, u[:, 0] * q + u[:, 1] * c] + [x, y]


def mangue(im, x, y, r, angle=-25):
    volume(im, ovale(x, y, r, r * .76, angle, .16), (255, 196, 64), (196, 58, 26), (-.45, -.35))
    halo(im, x - r * .35, y - r * .32, r * .13, (255, 236, 190), .55)
    ImageDraw.Draw(im).line([(x + r * .84 * np.cos(np.radians(angle)), y + r * .84 * np.sin(np.radians(angle))), (x + r * 1.08 * np.cos(np.radians(angle)), y + r * 1.1 * np.sin(np.radians(angle)))],
                            fill=(92, 62, 30), width=max(3, int(r / 14)))


def ananas(im, x, y, r):
    for a in np.linspace(-158, -22, 13):
        feuille(im, x, y - r * 1.0, r * (1.35 - .45 * abs(a + 90) / 68), r * .20, a, (92, 160, 62), (28, 82, 40), False)
    volume(im, ovale(x, y, r * 1.22, r * .82, 90), (246, 178, 44), (158, 84, 22), (-.4, -.35))
    m = Image.new("L", im.size)
    ImageDraw.Draw(m).polygon([tuple(p) for p in ovale(x, y, r * 1.20, r * .80, 90)], fill=150)
    t = Image.new("RGB", im.size, (128, 70, 20))
    k = Image.new("L", im.size)
    d = ImageDraw.Draw(k)
    for i in np.arange(-3, 3.1, .3):
        for s in (-1, 1):
            d.line([(x + i * r - s * r * 1.3, y - r * 1.4), (x + i * r + s * r * 1.3, y + r * 1.4)], fill=255, width=max(2, int(r / 28)))
    im.paste(t, (0, 0), Image.fromarray((np.asarray(m) / 255. * np.asarray(k)).astype("u1")))


def pasteque(im, x, y, r, angle):
    for q, c in ((1., (38, 104, 48)), (.955, (170, 206, 130)), (.90, (236, 238, 206)), (.86, (226, 44, 52))):
        s = np.radians(np.linspace(angle, angle + 180, 60))
        ImageDraw.Draw(im).polygon([(x + r * q * np.cos(t), y + r * q * np.sin(t)) for t in s], fill=c)
    rng = np.random.default_rng(int(r + angle * 7))
    d = ImageDraw.Draw(im)
    for _ in range(26):
        a, q = np.radians(angle + rng.uniform(12, 168)), r * rng.uniform(.25, .76)
        p = np.array([x + q * np.cos(a), y + q * np.sin(a)])
        d.polygon([tuple(v) for v in ovale(*p, r * .035, r * .018, np.degrees(a))], fill=(36, 20, 16))


def citron(im, x, y, r):
    d = ImageDraw.Draw(im)
    for q, c in ((1., (104, 164, 42)), (.93, (226, 238, 178)), (.86, (176, 214, 86))):
        d.ellipse([x - r * q, y - r * q, x + r * q, y + r * q], fill=c)
    for k in range(9):
        a = 2 * np.pi * k / 9
        d.line([(x, y), (x + r * .86 * np.cos(a), y + r * .86 * np.sin(a))], fill=(232, 242, 194), width=max(2, int(r / 22)))


def vagues(im, y0, couleurs, amp, rng, creux=1.):
    l, h = im.size
    x = np.arange(0, l + 8, 8)
    d = ImageDraw.Draw(im)
    for k, c in enumerate(couleurs):
        f = rng.uniform(1.2, 2.2, 3) * creux
        y = y0 + (h - y0) * k / len(couleurs) + amp * (np.sin(x / l * 2 * np.pi * f[0] + rng.uniform(0, 6)) + .4 * np.sin(x / l * 2 * np.pi * f[1] * 2.3 + rng.uniform(0, 6)))
        d.polygon([(0, h), *zip(x, y), (l, h)], fill=c)
        d.line(list(zip(x, y)), fill=tuple(min(255, int(v * .6 + 110)) for v in c), width=max(3, int(amp / 9)))


def ile(im, x, y, l, h, couleur, rng):
    s = np.linspace(0, 1, 60)
    p = np.maximum(0, np.sin(np.pi * s) ** .8 * (.55 + .45 * np.exp(-((s - .42) / .09) ** 2) + .25 * np.exp(-((s - .66) / .07) ** 2)))
    p += gaussian_filter(rng.normal(size=60), 1.5) * .05 * np.sin(np.pi * s)
    ImageDraw.Draw(im).polygon([*zip(x + l * s, y - h * p), (x + l, y), (x, y)], fill=couleur)


def bande(im, y0, y1, couleur):
    ImageDraw.Draw(im).rectangle([0, y0, im.size[0], y1], fill=couleur)


# ---------------------------------------------------------------- 16 affiches
def affiche(k):
    l, h = 1024 * E, 768 * E
    rng = np.random.default_rng(9200 + k)
    if k == 0:
        im = fond(l, h, (255, 214, 92), (244, 142, 34), 70)
        halo(im, l * .30, h * .42, h * .40, (255, 244, 196), .8)
        for a, x in ((-30, .02), (-62, .10), (205, .62), (228, .56)):
            feuille(im, l * .31 + (x - .3) * l * .12, h * .60, h * .46, h * .18, a, (96, 168, 72), (24, 92, 52))
        ananas(im, l * .28, h * .62, h * .21)
        mangue(im, l * .13, h * .76, h * .15)
        mangue(im, l * .42, h * .78, h * .14, -150)
        citron(im, l * .285, h * .89, h * .075)
        texte(im, "FRUITS", (l * .56, h * .16, l * .96, h * .38), (176, 40, 24), bord=BLANC, epais=4)
        texte(im, "DU PAYS", (l * .56, h * .42, l * .96, h * .62), BLANC, bord=(176, 40, 24), epais=4)
        texte(im, "chaque matin", (l * .62, h * .70, l * .95, h * .79), (98, 34, 18), SERIF)
    elif k == 1:
        im = fond(l, h, (18, 96, 168), (126, 214, 226), 90)
        halo(im, l * .76, h * .26, h * .20, (255, 248, 214), 1.)
        ile(im, l * .04, h * .52, l * .60, h * .30, (18, 74, 104), rng)
        vagues(im, h * .50, [(40, 158, 186), (24, 132, 174), (14, 104, 152), (8, 74, 122)], h * .018, rng, 1.6)
        texte(im, "LAGON", (l * .05, h * .62, l * .58, h * .86), BLANC, ITAL, ombre=(6, 52, 92))
        texte(im, "sorties en mer", (l * .64, h * .76, l * .95, h * .86), (255, 232, 140), SERIF)
    elif k == 2:
        im = tapa(l, h, (150, 24, 26), (242, 226, 196), rng, h // 5)
        ImageDraw.Draw(im).rectangle([l * .10, h * .24, l * .90, h * .76], fill=(150, 24, 26), outline=(242, 226, 196), width=14)
        texte(im, "SOLDES", (l * .14, h * .29, l * .86, h * .57), (255, 214, 60))
        texte(im, "TOUT DOIT PARTIR", (l * .16, h * .61, l * .84, h * .71), BLANC)
    elif k == 3:
        im = fond(l, h, (252, 252, 250), (232, 232, 228))
        bande(im, 0, h * .20, (200, 24, 30))
        bande(im, h * .84, h, (200, 24, 30))
        d = ImageDraw.Draw(im)
        c = (200, 24, 30)
        d.polygon([(l * .055, h * .52), (l * .20, h * .29), (l * .345, h * .52)], fill=c)
        d.rectangle([l * .09, h * .51, l * .31, h * .75], fill=c)
        d.rectangle([l * .17, h * .58, l * .23, h * .75], fill=(250, 250, 248))
        texte(im, "À LOUER", (l * .39, h * .29, l * .95, h * .54), (24, 26, 34))
        texte(im, "LOCAL COMMERCIAL", (l * .39, h * .60, l * .95, h * .72), (24, 26, 34))
        texte(im, "S'ADRESSER SUR PLACE", (l * .20, h * .88, l * .80, h * .96), BLANC)
    elif k == 4:
        im = fond(l, h, (92, 30, 146), (226, 42, 118), 25)
        d = ImageDraw.Draw(im)
        for i, r in enumerate(np.linspace(.12, .95, 8)):
            c = tuple(int(v) for v in np.array([255, 170, 60]) * (1 - i / 9) + np.array([200, 40, 130]) * i / 9)
            d.arc([l * .20 - h * r, h * .78 - h * r, l * .20 + h * r, h * .78 + h * r], -88, -4, fill=c, width=int(h * .045))
        d.ellipse([l * .20 - h * .05, h * .73, l * .20 + h * .05, h * .83], fill=BLANC)
        texte(im, "INTERNET", (l * .40, h * .14, l * .96, h * .36), BLANC)
        texte(im, "ILLIMITÉ", (l * .54, h * .42, l * .96, h * .60), (255, 208, 72))
        texte(im, "partout dans les îles", (l * .52, h * .80, l * .96, h * .90), BLANC, SERIF)
    elif k == 5:
        im = fond(l, h, (26, 34, 52), (92, 112, 136), 90)
        halo(im, l * .5, h * .52, h * .36, (206, 218, 230), .7)
        bande(im, h * .70, h, (22, 24, 30))
        d = ImageDraw.Draw(im)
        q = lambda p: [(l * (.16 + .68 * x), h * (.74 - .42 * y)) for x, y in p]
        d.polygon(q([(0, .10), (.01, .42), (.10, .52), (.27, .56), (.40, .92), (.46, .97), (.72, .97), (.80, .90), (.90, .58), (.985, .52), (1., .40), (1., .10)]), fill=(206, 32, 30))
        d.polygon(q([(.31, .57), (.42, .88), (.555, .90), (.555, .57)]), fill=(30, 38, 50))
        d.polygon(q([(.585, .57), (.585, .90), (.71, .90), (.77, .85), (.84, .57)]), fill=(30, 38, 50))
        d.line(q([(.02, .40), (.98, .44)]), fill=(150, 16, 18), width=8)
        for x in (.20, .82):
            for r, c in ((.115, (14, 14, 16)), (.078, (176, 180, 186)), (.03, (40, 42, 46))):
                d.ellipse([l * (.16 + .68 * x) - h * r, h * .72 - h * r, l * (.16 + .68 * x) + h * r, h * .72 + h * r], fill=c)
        texte(im, "OCCASIONS", (l * .05, h * .06, l * .72, h * .24), BLANC, ITAL)
        texte(im, "RÉVISÉES", (l * .72, h * .87, l * .96, h * .96), (255, 206, 60), ITAL)
    elif k == 6:
        im = fond(l, h, (12, 132, 128), (178, 226, 176), 60)
        for i in range(26):
            x, y, r = rng.uniform(0, l), rng.uniform(0, h), rng.uniform(.01, .05) * h
            halo(im, x, y, r, (222, 250, 236), .5)
        d = ImageDraw.Draw(im)
        for x, c0, c1 in ((.20, (255, 170, 40), (238, 96, 26)), (.40, (244, 88, 104), (190, 24, 62))):
            p = [(l * (x - .085), h * .28), (l * (x + .085), h * .28), (l * (x + .062), h * .94), (l * (x - .062), h * .94)]
            d.polygon(p, fill=(224, 246, 244))
            p = [(l * (x - .076), h * .36), (l * (x + .076), h * .36), (l * (x + .056), h * .92), (l * (x - .056), h * .92)]
            volume(im, p, c0, c1, (-.5, -.6))
            for i in range(3):
                a = [(l * (x - .045 + .04 * i), h * (.40 + .06 * (i % 2))), (l * (x - .005 + .04 * i), h * (.41 + .06 * (i % 2))), (l * (x - .010 + .04 * i), h * (.47 + .06 * (i % 2))), (l * (x - .047 + .04 * i), h * (.46 + .06 * (i % 2)))]
                d.polygon(a, fill=(252, 226, 200))
            d.line([(l * (x + .02), h * .60), (l * (x + .075), h * .13)], fill=BLANC, width=int(h * .016))
            citron(im, l * (x - .075), h * .27, h * .075)
        texte(im, "BIEN", (l * .54, h * .18, l * .94, h * .42), BLANC, ITAL, ombre=(8, 84, 84))
        texte(im, "FRAIS", (l * .54, h * .46, l * .96, h * .74), (255, 236, 96), ITAL, ombre=(8, 84, 84))
    elif k == 7:
        im = fond(l, h, (250, 224, 226), (240, 146, 170), 40)
        for x, y, a, r in ((.10, .15, 40, .5), (.32, .70, 120, .5), (.02, .8, -20, .45), (.42, .2, 170, .4)):
            feuille(im, l * x, h * y, h * r, h * r * .4, -a, (86, 160, 92), (22, 88, 60))
        hibiscus(im, l * .20, h * .40, h * .27, (252, 92, 118), (186, 14, 60), 12)
        hibiscus(im, l * .40, h * .74, h * .20, (255, 214, 96), (226, 112, 26), 50)
        hibiscus(im, l * .085, h * .82, h * .15, (255, 250, 246), (232, 130, 160), 80)
        texte(im, "FLEURS", (l * .52, h * .22, l * .95, h * .44), (160, 16, 58), SERIF)
        texte(im, "& couronnes", (l * .54, h * .50, l * .95, h * .66), (90, 26, 52), SERIF)
        texte(im, "SUR COMMANDE", (l * .60, h * .78, l * .94, h * .86), (160, 16, 58))
    elif k == 8:
        im = fond(l, h, (22, 18, 48), (118, 30, 96), 100)
        for a in range(-170, 0, 12):
            d = ImageDraw.Draw(im)
            b, c = np.radians(a), np.radians(a + 5)
            d.polygon([(l * .5, h * 1.02), (l * .5 + l * np.cos(b), h * 1.02 + l * np.sin(b)), (l * .5 + l * np.cos(c), h * 1.02 + l * np.sin(c))], fill=(164, 40, 108) if (a // 12) % 2 else (64, 28, 92))
        for x, a in ((-.02, -58), (-.03, -20), (.0, -88), (1.02, -122), (1.03, -160), (1.0, -92)):
            palme(im, l * x, h * 1.02, h * .85, a, (30, 150, 120), (12, 84, 84), .15)
        texte(im, "FESTIVAL", (l * .13, h * .16, l * .87, h * .44), (255, 206, 72))
        texte(im, "MUSIQUES & DANSES", (l * .20, h * .50, l * .80, h * .61), BLANC)
        texte(im, "SAMEDI SOIR", (l * .33, h * .70, l * .67, h * .80), (96, 232, 214))
    elif k == 9:
        im = fond(l, h, (226, 240, 250), (120, 182, 224), 90)
        halo(im, l * .18, h * .18, h * .3, BLANC, .8)
        d = ImageDraw.Draw(im)
        d.ellipse([-l * .2, h * .66, l * 1.2, h * 1.9], fill=(96, 164, 78))
        d.ellipse([-l * .5, h * .78, l * .9, h * 1.9], fill=(70, 138, 66))
        d.rectangle([l * .12, h * .47, l * .38, h * .78], fill=(250, 246, 234))
        d.polygon([(l * .09, h * .48), (l * .17, h * .28), (l * .33, h * .28), (l * .41, h * .48)], fill=(196, 62, 44))
        d.rectangle([l * .22, h * .58, l * .28, h * .78], fill=(60, 96, 132))
        for x in (.145, .305):
            d.rectangle([l * x, h * .55, l * (x + .05), h * .66], fill=(98, 160, 196), outline=(60, 96, 132), width=8)
        palme_x = l * .46
        d.line([(palme_x, h * .80), (palme_x + l * .015, h * .42)], fill=(122, 92, 62), width=int(h * .022))
        for a in (-170, -140, -100, -60, -25, 5):
            palme(im, palme_x + l * .015, h * .42, h * .24, a, (66, 146, 66), (30, 96, 52), .45)
        texte(im, "VOTRE MAISON", (l * .50, h * .12, l * .96, h * .30), (18, 62, 112))
        texte(im, "c'est maintenant", (l * .62, h * .33, l * .96, h * .42), (18, 62, 112), SERIF)
    elif k == 10:
        im = Image.new("RGB", (l, h), (250, 249, 246))
        c = [(214, 36, 48), (242, 124, 34), (252, 202, 52), (110, 178, 72), (24, 146, 158), (38, 88, 164), (120, 58, 142)]
        d = ImageDraw.Draw(im)
        for i, q in enumerate(c):
            x0 = l * (.03 + i * .136)
            y = h * (.50 + .10 * np.sin(i * 1.7) + .05 * rng.random())
            d.rectangle([x0, 0, x0 + l * .125, y], fill=q)
            for g in range(3):
                x = x0 + l * .125 * (.18 + .3 * g)
                y1 = y + h * rng.uniform(.03, .15)
                d.rectangle([x, y - 10, x + l * .018, y1], fill=q)
                d.ellipse([x - 3, y1 - l * .012, x + l * .018 + 3, y1 + l * .012], fill=q)
        texte(im, "PEINTURE", (l * .06, h * .74, l * .60, h * .92), (30, 32, 38))
        texte(im, "intérieur · extérieur", (l * .64, h * .80, l * .95, h * .88), (90, 92, 98), FIN)
    elif k == 11:
        im = fond(l, h, (16, 58, 92), (24, 142, 162), 110)
        halo(im, l * .32, h * .42, h * .3, (120, 214, 220), .5)
        d = ImageDraw.Draw(im)
        s = np.linspace(0, np.pi, 50)
        for x, y, r, c0, c1 in ((.29, .44, .29, (198, 216, 226), (52, 86, 118)), (.26, .76, .20, (252, 156, 96), (186, 52, 38))):
            X, Y, L = l * x, h * y, h * r
            volume(im, np.r_[np.c_[X - L * np.cos(s), Y - L * .36 * np.sin(s) ** .85], np.c_[X + L * np.cos(s), Y + L * .34 * np.sin(s) ** .9]], c0, c1, (-.2, -.7))
            d.polygon([(X + L * .90, Y), (X + L * 1.36, Y - L * .34), (X + L * 1.22, Y), (X + L * 1.36, Y + L * .34)], fill=c1)
            d.polygon([(X - L * .12, Y - L * .34), (X + L * .22, Y - L * .62), (X + L * .34, Y - L * .28)], fill=c1)
            d.arc([X - L * .74, Y - L * .28, X - L * .40, Y + L * .28], -70, 70, fill=c1, width=int(L * .03))
            d.ellipse([X - L * .80, Y - L * .10, X - L * .70, Y], fill=(16, 18, 24))
        texte(im, "POISSON", (l * .57, h * .22, l * .96, h * .42), BLANC)
        texte(im, "DU JOUR", (l * .60, h * .48, l * .96, h * .66), (255, 208, 84))
        texte(im, "ARRIVAGE CE MATIN", (l * .58, h * .80, l * .95, h * .88), BLANC)
    elif k == 12:
        im = fond(l, h, (92, 34, 92), (255, 174, 76), 90, 1.2)
        halo(im, l * .66, h * .58, h * .15, (255, 246, 196), 1.)
        ile(im, l * .02, h * .66, l * .52, h * .40, (72, 34, 74), rng)
        ile(im, l * .62, h * .66, l * .44, h * .22, (112, 48, 78), rng)
        vagues(im, h * .66, [(196, 96, 76), (142, 60, 82), (88, 36, 76)], h * .012, rng, 2.4)
        d = ImageDraw.Draw(im)
        n = (34, 16, 40)
        d.polygon([(l * .58, h * .79), (l * .82, h * .79), (l * .79, h * .825), (l * .61, h * .825)], fill=n)
        d.polygon([(l * .69, h * .34), (l * .70, h * .775), (l * .81, h * .74)], fill=(250, 226, 190))
        d.line([(l * .695, h * .33), (l * .70, h * .79)], fill=n, width=12)
        texte(im, "ESCAPADES", (l * .05, h * .10, l * .62, h * .28), BLANC, SERIF)
        texte(im, "d'une île à l'autre", (l * .08, h * .31, l * .50, h * .41), (255, 222, 160), SERIF)
    elif k == 13:
        im = tapa(l, h, (30, 24, 24), (206, 158, 96), rng, h // 4)
        d = ImageDraw.Draw(im)
        for r, c in ((.42, (30, 24, 24)), (.40, (206, 158, 96)), (.37, (158, 34, 28))):
            d.ellipse([l * .5 - h * r, h * .5 - h * r, l * .5 + h * r, h * .5 + h * r], fill=c)
        texte(im, "ARTISANAT", (l * .5 - h * .33, h * .38, l * .5 + h * .33, h * .54), BLANC)
        texte(im, "nacre · bois · tressage", (l * .5 - h * .29, h * .58, l * .5 + h * .29, h * .65), (255, 220, 160), FIN)
    elif k == 14:
        im = fond(l, h, (60, 176, 104), (16, 116, 84), 60)
        for x, y, r, a in ((.10, .20, .24, 20), (.33, .52, .36, -14), (.08, .78, .26, 200)):
            pasteque(im, l * x, h * y, h * r, a)
        d = ImageDraw.Draw(im)
        s = np.linspace(0, 2 * np.pi, 37)[:-1]
        d.polygon([(l * .76 + h * (.40 if i % 2 else .34) * np.cos(t), h * .48 + h * (.40 if i % 2 else .34) * np.sin(t)) for i, t in enumerate(s)], fill=(255, 220, 48))
        texte(im, "PROMO", (l * .60, h * .26, l * .92, h * .46), (196, 26, 34))
        texte(im, "-30 %", (l * .60, h * .50, l * .92, h * .72), (196, 26, 34))
    else:
        im = fond(l, h, (216, 238, 246), (250, 252, 246))
        d = ImageDraw.Draw(im)
        bande(im, h * .80, h, (92, 168, 88))
        for i, (c, s) in enumerate((((48, 142, 70), (28, 96, 46)), ((236, 190, 40), (190, 142, 18)), ((62, 112, 176), (34, 70, 122)))):
            x = l * (.06 + .155 * i)
            d.polygon([(x, h * .40), (x + l * .13, h * .40), (x + l * .116, h * .86), (x + l * .014, h * .86)], fill=c)
            d.rounded_rectangle([x - l * .006, h * .33, x + l * .136, h * .41], 18, fill=s)
            for g in (.34, .66):
                d.line([(x + l * .13 * g, h * .46), (x + l * (.13 * g * .9 + .006), h * .82)], fill=s, width=9)
        texte(im, "LE TRI", (l * .56, h * .18, l * .95, h * .42), (28, 96, 46))
        texte(im, "c'est facile !", (l * .56, h * .48, l * .95, h * .64), (34, 70, 122), SERIF)
    return im


# ---------------------------------------------------------------- 8 banderoles, 6 oriflammes, 5 chevalets
def banderole(k):
    l, h = 1024 * E, 256 * E
    rng = np.random.default_rng(9300 + k)
    c0, c1, t0, t1, mot, petit = [((206, 28, 34), (170, 16, 26), (255, 222, 60), BLANC, "GRANDE BRADERIE", "VENDREDI · SAMEDI · DIMANCHE"),
                                  ((250, 249, 244), (232, 232, 226), (20, 74, 150), (206, 28, 34), "OUVERT LE DIMANCHE", "DE 6 H À 11 H"),
                                  ((255, 208, 44), (248, 176, 22), (30, 30, 34), (190, 26, 30), "À LOUER", "BUREAUX ET MAGASINS"),
                                  ((16, 118, 146), (24, 164, 170), BLANC, (255, 226, 110), "FÊTE DU QUARTIER", "MUSIQUE · JEUX · GRILLADES"),
                                  ((36, 132, 66), (20, 96, 52), BLANC, (255, 226, 96), "VENTE DE FRUITS", "ANANAS · MANGUES · PASTÈQUES"),
                                  None,
                                  ((232, 80, 30), (206, 40, 60), BLANC, (255, 232, 150), "NOUVELLE COLLECTION", "VENEZ ESSAYER"),
                                  ((248, 247, 242), (238, 236, 228), (150, 22, 72), (40, 42, 50), "GRANDE KERMESSE", "ENTRÉE LIBRE")][k] or (None,) * 6
    if c0 is None:
        im = tapa(l, h, (246, 240, 224), (16, 92, 126), rng, h // 3)
        ImageDraw.Draw(im).rectangle([l * .27, h * .20, l * .73, h * .80], fill=(16, 92, 126), outline=(246, 240, 224), width=12)
        texte(im, "BIENVENUE", (l * .30, h * .30, l * .70, h * .70), (246, 240, 224))
        return im
    im = fond(l, h, c0, c1, 90 if k % 2 else 0)
    if k in (0, 6):
        d = ImageDraw.Draw(im)
        for i in range(0, 14):
            x = l * i / 13
            d.polygon([(x, 0), (x + 60, 0), (x + 30, 46)], fill=t0)
            d.polygon([(x + 60, h), (x + 120, h), (x + 90, h - 46)], fill=t0)
    if k == 3:
        im.paste(tapa(int(l * .11), h, (246, 240, 224), (12, 86, 112), rng, h // 4), (0, 0))
        im.paste(tapa(int(l * .11), h, (246, 240, 224), (12, 86, 112), rng, h // 4), (int(l * .89), 0))
    if k == 4:
        ananas(im, l * .065, h * .62, h * .25)
        pasteque(im, l * .925, h * .38, h * .33, 10)
    if k == 7:
        hibiscus(im, l * .065, h * .5, h * .30, (240, 72, 112), (170, 10, 60), 10)
        hibiscus(im, l * .935, h * .5, h * .30, (255, 196, 70), (220, 96, 20), 40)
    m = .15 if k in (3, 4, 7) else .05
    texte(im, mot, (l * m, h * .15, l * (1 - m), h * .62), t0)
    texte(im, petit, (l * (m + .1), h * .70, l * (.9 - m), h * .86), t1)
    return im


def oriflamme(k):
    l, h = 224 * E, 512 * E
    rng = np.random.default_rng(9400 + k)
    if k == 0:
        im = fond(l, h, (255, 196, 60), (226, 54, 60))
        im.paste(tapa(l, int(h * .30), (255, 240, 214), (190, 32, 44), rng, l // 3), (0, int(h * .70)))
        hibiscus(im, l * .5, h * .34, l * .36, (255, 252, 246), (240, 150, 150), 20)
    elif k == 1:
        im = fond(l, h, (150, 220, 236), (30, 122, 176))
        halo(im, l * .62, h * .16, l * .16, (255, 250, 214), 1.)
        ile(im, -l * .2, h * .40, l * 1.3, h * .22, (18, 82, 112), rng)
        vagues(im, h * .40, [(44, 164, 190), (24, 132, 172), (14, 100, 148), (8, 70, 118), (6, 52, 92)], h * .012, rng)
    elif k == 2:
        im = tapa(l, h, (24, 26, 30), (240, 234, 218), rng, l // 2)
        bande(im, h * .36, h * .64, (176, 26, 32))
        texte(im, "SOLEIL", (l * .08, h * .43, l * .92, h * .57), BLANC)
    elif k == 3:
        im = fond(l, h, (12, 92, 84), (52, 164, 108))
        for y, a in ((1.02, -100), (1.02, -72), (1.02, -122), (.75, -160), (.75, -18)):
            palme(im, l * .5, h * y, h * .52, a, (142, 212, 118), (24, 116, 82), .1)
        texte(im, "NATURE", (l * .10, h * .10, l * .90, h * .20), BLANC)
    elif k == 4:
        im = fond(l, h, (44, 22, 90), (214, 40, 122))
        d = ImageDraw.Draw(im)
        for i in range(9):
            x, y, r = rng.uniform(0, l), rng.uniform(h * .25, h), rng.uniform(.10, .34) * l
            d.ellipse([x - r, y - r, x + r, y + r], outline=(255, 190, 80) if i % 2 else (96, 220, 220), width=int(l * .03))
        texte(im, "FÊTES", (l * .10, h * .07, l * .90, h * .18), BLANC)
    else:
        im = fond(l, h, (250, 248, 242), (236, 232, 220))
        for i, c in enumerate(((206, 34, 40), (244, 150, 36), (20, 132, 150))):
            im.paste(tapa(l, int(h * .16), (250, 248, 242), c, rng, l // 3), (0, int(h * (.08 + .30 * i))))
    return im


def chevalet(k):
    l, h = 320 * E, 512 * E
    rng = np.random.default_rng(9500 + k)
    if k in (0, 1, 3):                                      # ardoise : craie, traits d'écriture
        im = fond(l, h, (40, 44, 44), (30, 33, 33))
        a = np.asarray(im).astype("f4") + gaussian_filter(rng.normal(size=(h, l)), (30, 60))[..., None] * 260
        im = Image.fromarray(np.clip(a, 0, 255).astype("u1"))
        d = ImageDraw.Draw(im)
        titre, lignes = {0: ("MENU", ("Poisson grillé", "Poulet coco", "Salade du lagon", "Dessert maison")), 1: ("OUVERT", ("Petit déjeuner", "Jus de fruits", "Casse-croûte", "Gâteaux")),
                         3: ("PLAT DU JOUR", ("Poisson cru", "lait de coco", "riz, uru", "citron vert"))}[k]
        texte(im, titre, (l * .10, h * .07, l * .90, h * .19), [(255, 226, 120), (150, 226, 190), (255, 178, 150)][k % 3], SERIF)
        d.line([(l * .14, h * .225), (l * .86, h * .23)], fill=(226, 226, 220), width=6)
        for i, m in enumerate(lignes):
            texte(im, m, (l * .12, h * (.29 + .145 * i), l * .88, h * (.365 + .145 * i)), (232, 232, 226), SERIF, cadrer="g")
            d.line([(l * .12, h * (.392 + .145 * i)), (l * (.60 + .07 * (i % 3)), h * (.390 + .145 * i))], fill=(120, 124, 122), width=4)
        s = np.linspace(0, 2 * np.pi, 60)
        d.line([(l * .5 + l * .17 * np.cos(t), h * .915 + h * .022 * np.sin(t * 3)) for t in s], fill=(150, 226, 190), width=6, joint="curve")
        a = np.asarray(im).astype("f4")
        a *= .82 + .18 * np.clip(gaussian_filter(rng.random((h, l)), 1.2)[..., None] * 8 - 3, 0, 1)
        return Image.fromarray(a.astype("u1"))
    if k == 2:
        im = fond(l, h, (255, 222, 236), (244, 116, 152))
        d = ImageDraw.Draw(im)
        d.polygon([(l * .30, h * .52), (l * .70, h * .52), (l * .5, h * .90)], fill=(214, 150, 82))
        for i in range(5):
            d.line([(l * (.32 + .08 * i), h * .53), (l * (.44 + .05 * i), h * .74)], fill=(172, 108, 52), width=5)
        for x, y, c0, c1 in ((.38, .46, (250, 214, 150), (222, 150, 80)), (.62, .46, (255, 170, 190), (222, 70, 112)), (.5, .37, (240, 252, 236), (120, 196, 140))):
            volume(im, ovale(l * x, h * y, l * .17, l * .17), c0, c1)
        texte(im, "GLACES", (l * .08, h * .07, l * .92, h * .20), (170, 20, 74))
        return im
    im = fond(l, h, (255, 218, 44), (252, 188, 24))
    ImageDraw.Draw(im).rectangle([l * .05, h * .03, l * .95, h * .97], outline=(196, 24, 30), width=16)
    texte(im, "PROMO", (l * .10, h * .12, l * .90, h * .30), (196, 24, 30))
    texte(im, "2 = 1", (l * .14, h * .38, l * .86, h * .60), (30, 30, 34))
    texte(im, "AUJOURD'HUI", (l * .14, h * .72, l * .86, h * .80), (196, 24, 30))
    return im


# ---------------------------------------------------------------- 4 ronds et 4 carrés de signalisation courante
ROUGE, BLEU = (196, 20, 28), (18, 74, 158)


def rond(k):
    n = 256 * E
    im = Image.new("RGB", (n, n), (150, 152, 154))
    d = ImageDraw.Draw(im)
    disque = lambda r, c: d.ellipse([n / 2 - r * n / 2, n / 2 - r * n / 2, n / 2 + r * n / 2, n / 2 + r * n / 2], fill=c)
    if k == 0:                                              # limite 30
        disque(1.02, ROUGE), disque(.72, BLANC)
        texte(im, "30", (n * .22, n * .31, n * .78, n * .69), NOIR)
    elif k == 1:                                            # stationnement interdit
        disque(1.02, ROUGE), disque(.76, BLEU)
        d.line([(n * .24, n * .24), (n * .76, n * .76)], fill=ROUGE, width=int(n * .10))
    elif k == 2:                                            # contournement obligatoire par la droite, au nez d'un îlot
        disque(1.02, BLANC), disque(.95, BLEU)
        d.line([(n * .27, n * .27), (n * .62, n * .62)], fill=BLANC, width=int(n * .125))
        d.polygon([(n * .775, n * .775), (n * .755, n * .41), (n * .41, n * .755)], fill=BLANC)
    else:                                                   # interdit de tourner à gauche
        disque(1.02, ROUGE), disque(.76, BLANC)
        d.line([(n * .60, n * .72), (n * .60, n * .42), (n * .42, n * .42)], fill=NOIR, width=int(n * .085), joint="curve")
        d.polygon([(n * .26, n * .42), (n * .43, n * .29), (n * .43, n * .55)], fill=NOIR)
        d.line([(n * .24, n * .24), (n * .76, n * .76)], fill=ROUGE, width=int(n * .09))
    return im


def carre(k):
    n = 256 * E
    im = Image.new("RGB", (n, n), BLANC)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([n * .03, n * .03, n * .97, n * .97], n * .06, fill=BLEU)
    if k == 0:                                              # stationnement
        texte(im, "P", (n * .26, n * .16, n * .76, n * .84), BLANC)
    elif k == 1:                                            # impasse
        d.rectangle([n * .43, n * .34, n * .57, n * .84], fill=BLANC)
        d.rectangle([n * .24, n * .18, n * .76, n * .34], fill=ROUGE)
    elif k == 2:                                            # arrêt d'autocar
        d.rounded_rectangle([n * .22, n * .26, n * .78, n * .70], n * .05, fill=BLANC)
        for x in (.27, .44, .61):
            d.rectangle([n * x, n * .32, n * (x + .12), n * .47], fill=BLEU)
        for x in (.34, .66):
            d.ellipse([n * (x - .07), n * .63, n * (x + .07), n * .77], fill=BLANC, outline=BLEU, width=int(n * .02))
    else:                                                   # sens unique
        d.rectangle([n * .43, n * .40, n * .57, n * .84], fill=BLANC)
        d.polygon([(n * .5, n * .14), (n * .74, n * .44), (n * .26, n * .44)], fill=BLANC)
    return im


def vieillir(im, k, genre):
    """Le soleil délave, la pluie coule, le papier est collé par lés : jamais une image neuve."""
    if genre in ("rond", "carre"):
        return im
    rng = np.random.default_rng(9600 + k)
    a = np.asarray(im).astype("f4") / 255
    h, l = a.shape[:2]
    g = a.mean(2, keepdims=True)
    fane = rng.uniform(.04, .26) if genre != "chevalet" else .05
    a = a * (1 - fane) + (g * .5 + .42) * fane
    tache = gaussian_filter(rng.normal(size=(h // 8, l // 8)), 14)
    tache = np.asarray(Image.fromarray((tache / np.abs(tache).max() * .5 + .5).astype("f4")).resize((l, h), Image.BICUBIC))[..., None]
    a *= .93 + .10 * tache
    coule = gaussian_filter(rng.normal(size=(h // 4, l // 2)), (40, 1.4))
    coule = np.asarray(Image.fromarray(np.clip(coule / np.abs(coule).max(), 0, 1).astype("f4")).resize((l, h), Image.BICUBIC))[..., None]
    a *= 1 - .16 * coule * np.linspace(1, .4, h)[:, None, None]
    if genre == "affiche":                                  # lés de papier
        for x in np.linspace(0, l, 5)[1:-1].astype(int):
            a[:, x - 1:x + 2] *= .90
            a[:, x + 2:x + 8] *= 1.02
        y = h // 2
        a[y - 1:y + 2] *= .91
    if genre in ("banderole", "oriflamme"):                 # ourlet
        b = int(min(l, h) * .035)
        for s in (np.s_[b:b + 3], np.s_[-b - 3:-b]):
            a[s] *= .86
            a[:, s] *= .86
    return Image.fromarray((np.clip(a, 0, 1) * 255).round().astype("u1"))


def cases(genre):
    """Rectangles (x0, y0, x1, y1) des visuels d'un genre, en points."""
    (x, y), (l, h), col, n = CASES[genre]
    return [(x + l * (k % col), y + h * (k // col), x + l * (k % col) + l, y + h * (k // col) + h) for k in range(n)]


def visuels():
    page = Image.new("RGB", (COTE, COTE), (120, 120, 118))
    for genre in CASES:
        for k, (x0, y0, x1, y1) in enumerate(cases(genre)):
            page.paste(vieillir(globals()[genre](k), k, genre).resize((x1 - x0, y1 - y0), Image.LANCZOS), (x0, y0))
    SORTIE.mkdir(parents=True, exist_ok=True)
    f = SORTIE / "T_Rue_Visuels.png"
    if not f.exists() or not np.array_equal(np.asarray(Image.open(f).convert("RGB")), np.asarray(page)):
        page.save(f)
    print(f, {g: c[3] for g, c in CASES.items()})


if __name__ == "__main__":
    visuels()
