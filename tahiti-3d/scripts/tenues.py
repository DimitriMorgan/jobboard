"""Tenues des passants : où sont le haut, le bas, la peau et les cheveux sur les images de Rocketbox, et ce que l'on ajoute (chapeau tressé, casquette, lunettes de soleil,
téléphone, panier tressé, fleur à l'oreille, paréo). Sert à 90_personnages.py ; les couleurs, elles, sont tirées par personne dans TahitiTenues.cpp.

Chaque zone est ramenée à un gris moyen de 25 % : l'application n'a plus qu'à multiplier par la couleur voulue, les plis et l'usure restent.
Les objets ajoutés sont dessinés ici, sans modèle ni marque. Ils sont dans le maillage de chacun, repliés en un point quand la personne n'en porte pas.
"""
import numba
import numpy as np
import scipy.ndimage as ndi
from PIL import Image
from scipy.spatial import ConvexHull

from gestes import GAUCHE, HAUT, I, OS, repere, unite

GRIS = .25
# État d'un sommet : 0 toujours là, 1 à 7 là si la personne porte l'objet, 8 caché sous un paréo. Même ordre que EObjet de TahitiTenues.h
CHAPEAU, CASQUETTE, LUNETTES, TELEPHONE, PANIER, FLEUR, PAREO, SOUS_PAREO = range(1, 9)
FLEURI = 128                                  # dans ce que peut porter un personnage : son haut va avec une étoffe à fleurs ou à carreaux
FLEURIS = {"f01", "f02", "f03", "f08", "f17", "ff2", "m01", "m08", "m11", "m14", "mw1"}
SANS_CHAPEAU = {"ff2", "mw1"}                 # cheveux trop volumineux ; casquette déjà là
TOUT_TISSU = {"m01"}                          # aucune peau peinte sur ses vêtements : le brun de son col n'en est pas
NUQUE = {"f01": (760, 800), "f13": (600, 870), "m16": (520, 760), "m08": (350, 680)}          # cheveux ras, ou de la couleur de la peau : là, tout ce qui est à cette distance du milieu et au-dessus de cette ligne en est
SANS_PAREO = {"f03"}                          # tunique large : le paréo y ferait une bosse
# Coin de l'image de la tête qui montrait l'intérieur de la bouche, jamais visible : les matières des objets y prennent place (pixels sur 1024)
COIN = (0, 828, 192, 1024)
MATIERES = {"paille": (6, 836, 116, 1016), "tissu": (126, 836, 186, 916), "noir": (126, 928, 150, 950), "vitre": (160, 928, 186, 950), "blanc": (126, 962, 150, 984), "jaune": (160, 962, 186, 984),
            "toile": (126, 996, 150, 1018), "verre": (160, 996, 186, 1018)}


def lineaire(a):
    return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)


def srvb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055)


# ---------------------------------------------------------------- zones
@numba.njit(cache=True)
def _peindre(S, T, val, img):
    H, L = img.shape
    for t in range(len(T)):
        ax, ay, bx, by, cx, cy = S[T[t, 0], 0], S[T[t, 0], 1], S[T[t, 1], 0], S[T[t, 1], 1], S[T[t, 2], 0], S[T[t, 2], 1]
        d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(d) < 1e-9:
            continue
        for y in range(max(0, int(min(ay, by, cy))), min(H - 1, int(max(ay, by, cy)) + 1) + 1):
            for x in range(max(0, int(min(ax, bx, cx))), min(L - 1, int(max(ax, bx, cx)) + 1) + 1):
                v, w = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / d, ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / d
                if v > -.02 and w > -.02 and v + w < 1.02:
                    img[y, x] = val[t]


def ilots(U, coins, k, W, cote):
    """Morceaux de l'image, un par pièce de vêtement cousue : numéro de chaque pixel (le plus proche, hors des pièces), et part de surface de chaque groupe d'os par pièce."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    cle = np.round(U * 4096).astype("i8")
    _, q = np.unique(cle, axis=0, return_inverse=True)
    q = q.reshape(-1)
    t = q[coins]
    n = q.max() + 1
    m = connected_components(coo_matrix((np.ones(len(t) * 2), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])), (n, n)), directed=False)[1]
    piece = m[t[:, 0]]
    noms, piece = np.unique(piece, return_inverse=True)
    S = np.c_[U[:, 0], 1 - U[:, 1]] * cote - .5
    img = np.full((cote, cote), -1, "i4")
    _peindre(S.astype("f8"), coins.astype("i8"), piece.astype("i8"), img)
    p = S[coins]
    (a, b), (c, d) = (p[:, 1] - p[:, 0]).T, (p[:, 2] - p[:, 0]).T
    aire = np.abs(a * d - b * c) / 2 + 1e-6
    groupe = lambda *o: W[:, [i for i, x in enumerate(OS) if any(y in x for y in o)]].sum(1)[k[coins]].mean(1)
    parts = np.stack([np.bincount(piece, aire * groupe(*g), len(noms)) for g in (("Spine", "Clavicle", "Neck", "UpperArm", "Pelvis"), ("Forearm",), ("Thigh", "Calf"), ("Hand", "Finger"), ("Foot", "Toe"))], 1)
    vide = img < 0
    i = ndi.distance_transform_edt(vide, return_distances=False, return_indices=True)
    return img[i[0], i[1]], parts, ~vide


def zones_corps(a, peau, pieces, parts, plein, nu_pieds, tout_tissu=False):
    """Haut, bas et peau de l'image du corps, de 0 à 1. Repeint au passage les chants laissés blancs."""
    n = len(parts)
    aire = parts.sum(1)
    groupe = np.argmax(np.c_[parts[:, 0] + parts[:, 1], parts[:, 2], parts[:, 3], parts[:, 4]], 1)          # haut, bas, main, pied
    lum = a.mean(2)
    vus = np.maximum(np.bincount(pieces[plein], minlength=n), 1)
    clair, chair = (np.bincount(pieces[plein], x[plein], n) / vus + 1e-3 for x in (lum, peau))
    moyenne = np.stack([np.bincount(pieces[plein], a[..., i][plein], n) / vus for i in range(3)], 1) + 1e-3
    teinte = moyenne / moyenne.sum(1, keepdims=True)
    haut, bas, chairs = (np.zeros(n, "f4") for _ in range(3))
    for g, dest in ((0, haut), (1, bas)):
        k = (groupe == g) & (chair < .75)
        if not k.any():
            continue
        ref = np.average(np.log(clair[k]), weights=aire[k])
        ton = np.average(teinte[k], axis=0, weights=aire[k])
        for i in np.flatnonzero(k):
            bijou = g == 0 and aire[i] < .02 * aire.sum() and parts[i, 1] + parts[i, 3] > .5 * aire[i] and np.abs(teinte[i] - ton).max() > .05           # montre, bracelet ; un revers de manche, lui, a la couleur du haut
            loin = abs(np.log(clair[i]) - ref)
            dest[i] = 0 if bijou or loin > 1.5 else 1
            if not bijou and loin > .7 and aire[i] < .004 * aire.sum():          # chant d'un rabat de poche, d'une manche : laissé blanc par le modèle, il dessinerait un trait
                a[pieces == i], dest[i] = np.exp(ref) * ton * 3, 1
    chairs[(groupe < 3) | nu_pieds] = 1
    p = peau * chairs[pieces] * (not tout_tissu)
    main = plein & (groupe == 3)[pieces]
    if main.any():
        p *= np.clip(ndi.gaussian_filter(lum, 3) / (.12 * lum[main].mean()) - 1.5, 0, 1)            # une étoffe brune et sombre n'est pas de la peau
    p[chair[pieces] > .75] = 1                               # un bras ou une jambe nue, taches comprises
    # Entre les morceaux, et sur les chants d'un pixel, l'image du modèle est blanche : on y prolonge le morceau voisin
    i = ndi.distance_transform_edt(~plein | (aire < 150)[pieces], return_distances=False, return_indices=True)
    a[:] = a[i[0], i[1]]
    flou = lambda x: ndi.gaussian_filter(x[i[0], i[1]].astype("f4"), 1.5)
    return flou(haut[pieces] * (1 - p)), flou(bas[pieces] * (1 - p)), flou(p)


def zones_tete(a, chair_, nom, plein, oeil):
    """Couvre-chef, peau et cheveux de l'image de la tête : deux couleurs apprises sur le visage et sur le sommet du crâne, et le grain, plus fort dans les cheveux.
    chair_ : part de peau d'après la seule couleur ; oeil : place du globe de l'œil, peint comme la peau."""
    l = np.log(ndi.gaussian_filter(a, (2, 2, 0)) + .02)
    y = l.mean(2)
    grain = np.sqrt(np.maximum(ndi.gaussian_filter(y * y, 7) - ndi.gaussian_filter(y, 7) ** 2, 0))
    F = np.stack([l[..., 0], l[..., 1] - l[..., 0], l[..., 2] - l[..., 0], np.log(grain + .01)], -1)
    Y, X = np.ogrid[:a.shape[0], :a.shape[1]]
    chair = plein & ((((X - 1024) / 300) ** 2 + ((Y - 700) / 250) ** 2 < 1) | ((np.abs(X - 1024) < 420) & (np.abs(Y - 1100) < 90)))
    toison = plein & (Y < 230) & (np.abs(X - 1024) > 330) if nom != "mw1" else plein & (Y > 560) & (Y < 800) & (np.abs(X - 1024) > 640)
    if nom == "m14":                                         # chauve sur le dessus : ses cheveux sont sur les côtés
        toison = plein & (Y > 300) & (Y < 560) & (np.abs(X - 1024) > 520) & (np.abs(X - 1024) < 900)
    s = []
    for m in (chair, toison):
        x = F[m][::37]
        C = np.cov(x.T) + np.diag([.02, .003, .006, .02])
        e = F - x.mean(0)
        s.append(-.5 * np.einsum("...i,ij,...j->...", e, np.linalg.inv(C), e) - .5 * np.log(np.linalg.det(C)))
    c = ndi.gaussian_filter(np.clip((s[1] - s[0]) / 6 + .5, 0, 1).astype("f4"), 4)
    c = np.clip((c - .25) / .5, 0, 1)
    # Au bord d'un morceau, le grain trompe : on reprend ce qui est décidé un peu plus loin du bord. Cheveux bien plus sombres que la peau : la couleur suffit
    i = ndi.distance_transform_edt(ndi.distance_transform_edt(plein) < 20, return_distances=False, return_indices=True)
    c = c[i[0], i[1]]
    ys, yt = y[chair].mean(), y[toison].mean()
    if yt < ys - .7:
        c = c * (1 - np.clip(chair_ * 1.6 - .3, 0, 1) * np.clip((y - .6 * ys - .4 * yt) / (.15 * (ys - yt)), 0, 1))
    b = c > .5
    if nom in NUQUE:
        b |= (np.abs(X - 1024) > NUQUE[nom][0]) & (Y > 300) & (Y < NUQUE[nom][1])
    # Ni îlot de cheveux sur la peau, ni trou dans les cheveux
    for sens, taille in ((True, 9000), (False, 40000)):
        lab, n = ndi.label(b == sens)
        petit = np.bincount(lab.ravel(), minlength=n + 1) < taille
        petit[0] = False
        b = np.where(petit[lab], not sens, b)
    if nom == "m08":                                         # tempes rasées : passage doux
        c = ndi.gaussian_filter(b.astype("f4"), 26)
    elif yt < ys - .35:                                      # lisière de cheveux foncés : à cet endroit, ce qui est clair est de la peau, ce qui est sombre une mèche
        b = ndi.maximum_filter(b, 61) if nom == "m14" else b
        bord = np.where(b, ndi.distance_transform_edt(b) < 24, ndi.distance_transform_edt(~b) < 40)
        c = np.where(bord, np.clip((ys - y) / (.55 * (ys - yt)) - .25, 0, 1), b)
    else:                                                    # cheveux de la même clarté que la peau : contour simplifié, sinon il se voit en taches sous une autre couleur
        c = np.clip((ndi.gaussian_filter(b.astype("f4"), 18) - .5) * 2.5 + .5, 0, 1)
    c[(((X - 1024) / 330) ** 2 + ((Y - 700) / 290) ** 2 < (1 if nom != "f03" else .45)) & (Y > 520)] = 0
    if nom.startswith("f"):                                  # en bas à droite, les longues mèches ; au milieu, le bas du cou
        cou = (Y < 1730) & (X > 740) & (X < 1290)
        c = np.where((Y > 1600) & ((X > 900) | (nom in ("f03", "f08", "ff2"))) & ~cou, 1, c)
    for x in (490, 1550) if nom not in ("f03", "f08") else ():             # l'oreille a du grain, comme des cheveux ; ces deux-là les ont couvertes
        c = np.where((((X - x) / 75) ** 2 + ((Y - 725) / 135) ** 2 < 1) & (chair_ > .4), 0, c)
    if nom not in ("f03", "f08"):                            # sous le menton : une barbe naissante reste dans le ton de la peau
        c = np.where((np.abs(X - 1024) < 390) & (Y > 950) & (Y < 1560), 0, c)
    c[(X - oeil[0]) ** 2 + (Y - oeil[1]) ** 2 < oeil[2] ** 2] = 0
    c = ndi.gaussian_filter(c.astype("f4"), 2.5)
    coiffe = ((Y < 430) | ((Y > 1440) & (X > 600)) | ((Y > 1660) & (X > 392)) | ((Y > 1520) & (X > 470) & ((X - oeil[0]) ** 2 + (Y - oeil[1]) ** 2 > 130 ** 2))) & (nom == "mw1")          # sa casquette : de la couleur du bas
    return coiffe.astype("f4"), (1 - c) * ~coiffe, c * ~coiffe


def unir(a, poids, plein, nuance, clairs, gris=GRIS):
    """Ramène une zone (image linéaire) à un gris moyen. nuance : part des écarts de couleur gardés ; tous pour la peau, presque aucun pour une étoffe, sinon le col blanc d'un haut vert devient rose. clairs : au-delà, les points clairs sont écrasés : un liseré de peau au bord de cheveux noirs."""
    w = (poids > .8) & plein
    if w.sum() < 500:
        return a
    m = np.array([np.average(a[..., i][w]) for i in range(3)]) + 1e-3
    y = np.array((.3, .55, .15), "f4")
    clair = (a @ y / (m @ y))[..., None]
    b = gris * (clair + nuance * (a / m - clair))
    b = np.where(b > clairs, clairs + .2 * np.tanh((b - clairs) / .6), b).clip(0)
    return a * (1 - poids[..., None]) + b * poids[..., None]


# ---------------------------------------------------------------- matières des objets
def coin(image, zones, relief):
    """Peint les matières des objets dans l'image de la tête (1024), la carte des zones (r haut, v bas, b peau, a cheveux) et le relief, tous de 0 à 1."""
    al = np.random.default_rng(97)
    x0, y0, x1, y1 = COIN
    image[y0:y1, x0:x1] = (.05, .05, .05)
    h, l = zones.shape[0] / 1024, relief.shape[0] / 1024
    zones[int(y0 * h):, int(x0 * h):int(x1 * h)] = 0
    relief[int(y0 * l):, int(x0 * l):int(x1 * l)] = (.5, .5, 1)

    def poser(nom, m, ecart=5):
        a, b, c, d = MATIERES[nom]
        image[b - ecart:d + ecart, a - ecart:c + ecart] = np.pad(m, ((ecart, ecart), (ecart, ecart), (0, 0)), "edge") if m.ndim == 3 else m
    # Pandanus tressé : brins de 7 pixels en biais, dessus-dessous
    a, b, c, d = MATIERES["paille"]
    Y, X = np.mgrid[:d - b, :c - a].astype("f8")
    u, v = (X + Y) / 7., (X - Y + 400) / 7.
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    fu, fv = u - i, v - j
    dessus = (i // 2 + j // 2) % 2 == 0
    bord = np.where(dessus, np.abs(fu - .5), np.abs(fv - .5)) * 2
    ton = np.where(dessus, al.uniform(.78, 1.12, 200)[i % 200], al.uniform(.72, 1.08, 200)[j % 200])
    sombre = np.where(dessus, al.random(200)[i % 200] < .10, al.random(200)[j % 200] < .10)
    m = np.array((.52, .39, .21)) * (ton * (1 - .55 * bord ** 3))[..., None]
    m = np.where(sombre[..., None], m * (.42, .34, .30), m)
    poser("paille", srvb(m + al.normal(0, .012, m.shape)))
    # Étoffe unie, plis doux : sa couleur et son dessin viennent de l'application
    a, b, c, d = MATIERES["tissu"]
    Y, X = np.mgrid[:d - b, :c - a].astype("f8")
    m = GRIS * (1 + .16 * np.sin(X * .42 + 1.3 * np.sin(Y * .05)) + .08 * np.sin(X * .95 + Y * .06)) + al.normal(0, .006, X.shape)
    poser("tissu", srvb(np.repeat(m[..., None], 3, 2)))
    zones[int((b - 5) * h):int((d + 5) * h), int((a - 5) * h):int((c + 5) * h)] = (0, 1, 0, 0)
    # Toile de la casquette : la couleur du bas, passée. À gauche la couture entre deux pans, en bas l'ourlet et sa piqûre
    a, b, c, d = MATIERES["toile"]
    m = .72 * GRIS + al.normal(0, .012, (d - b, c - a))
    m[:, 0] *= .45
    m[:, 1] *= 1.18
    m[-5, :] *= .70
    m[-1, :] *= .60
    poser("toile", srvb(np.repeat(m[..., None], 3, 2)))
    zones[int((b - 5) * h):int((d + 5) * h), int((a - 5) * h):int((c + 5) * h)] = (0, .8, 0, 0)
    for nom, t in (("noir", (.012, .012, .014)), ("vitre", (.10, .16, .24)), ("blanc", (.72, .70, .64)), ("jaune", (.62, .36, .03)), ("verre", (.018, .014, .012))):
        poser(nom, np.array(srvb(np.array(t))))


def etoffes(chemin, n=512):
    """Dessins des étoffes, sans couleur : r grandes fleurs d'hibiscus, v feuillage, b carreaux, a petites fleurs de tiaré. Se répète sans couture. Inventés."""
    al = np.random.default_rng(65)
    e = 3
    N = n * e
    Y, X = np.mgrid[:N, :N].astype("f4") / N
    R, V, A = (np.zeros((N, N), "f4") for _ in range(3))

    def local(cx, cy, angle, taille):
        """Les pixels autour d'un point, d'un bord à l'autre de l'image, et leur place dans le motif."""
        d = np.arange(-int(1.1 * taille * N), int(1.1 * taille * N) + 1)
        i, j = int(cy * N), int(cx * N)
        dx, dy = (d[None] + j) / N - cx, (d[:, None] + i) / N - cy
        c, s = np.cos(angle), np.sin(angle)
        return np.ix_((d + i) % N, (d + j) % N), (dx * c + dy * s) / taille, (-dx * s + dy * c) / taille

    def fleur(x, y, petales, creux):
        r, t = np.hypot(x, y), np.arctan2(y, x)
        q = np.abs(np.cos(petales / 2 * t))
        bord = .30 + .70 * q ** creux + .03 * np.sin(17 * t)
        plein = np.clip((bord - r) * 40, 0, 1)
        nervure = np.clip(1 - np.abs(np.abs(((t * petales / 2 / np.pi) % 1) - 0.) * 2 - 0.) * 22, 0, 1) * (r < .75) * (r > .18)
        return plein * (1 - .55 * nervure) * np.clip((r - .10) * 30, 0, 1)
    centres = []
    for _ in range(4000):
        p, t = al.random(2), al.uniform(.135, .185)
        if all(np.hypot(*((p - q + .5) % 1 - .5)) > (t + u) * 1.02 for q, u in centres):
            centres.append((p, t))
        if len(centres) == 9:
            break
    for p, t in centres:                                     # feuilles d'abord, les fleurs passent devant
        for k in range(3):
            a = al.uniform(0, 6.28)
            w, x, y = local(p[0] + np.cos(a) * t * 1.15, p[1] + np.sin(a) * t * 1.15, a, t * .85)
            large = .40 * np.sqrt(np.clip(1 - x * x, 0, 1)) * (1 - .3 * x)
            decoupe = 1 - .75 * np.clip(np.cos(x * 22 - np.abs(y) * 9) - .35, 0, 1) * (np.abs(y) > .09)
            V[w] = np.maximum(V[w], np.clip((large * decoupe - np.abs(y)) * 30, 0, 1) * (np.abs(y) > .012))
    for p, t in centres:
        w, x, y = local(*p, al.uniform(0, 6.28), t)
        f = fleur(x, y, 5, .55)
        V[w] *= 1 - np.clip((1.02 - np.hypot(x, y)) * 20, 0, 1) * (f > .02)
        R[w] = np.maximum(R[w], f)
    petits = []
    for _ in range(9000):
        p, t = al.random(2), al.uniform(.050, .066)
        if all(np.hypot(*((p - q + .5) % 1 - .5)) > .15 for q in petits):
            petits.append(p)
            w, x, y = local(*p, al.uniform(0, 6.28), t)
            A[w] = np.maximum(A[w], fleur(x, y, 7, 1.6))
    raie = lambda c, w: np.clip((w - np.abs(((c * 4) % 1) - .5)) * 60, 0, 1)
    B = .5 * (raie(X, .16) + raie(Y, .16)) + .35 * np.maximum(raie(X + .125, .02), raie(Y + .125, .02))
    a = np.stack([R, V, np.clip(B, 0, 1), A], 2)
    a = a.reshape(n, e, n, e, 4).mean((1, 3))
    a[..., 3] = a[..., 3].clip(.004, 1)                      # Unreal repeint les pixels tout à fait transparents d'un PNG
    Image.fromarray(np.uint8(255 * a + .5), "RGBA").save(chemin)


# ---------------------------------------------------------------- objets
class Objets:
    """Triangles ajoutés à la partie « tête » d'un personnage. Places en cm dans sa pose de repos ; chaque sommet dit son os, son état, son image."""

    def __init__(self):
        self.P, self.N, self.U, self.T, self.o, self.e, self.n = [], [], [], [], [], [], 0

    def ajouter(self, etat, matiere, os, P, T, uv, N=None, poids=None):
        """os : un nom, ou None avec poids (sommets x os). uv de 0 à 1 dans la matière."""
        P, T, uv = np.asarray(P, "f8"), np.asarray(T, "i8"), np.asarray(uv, "f8")
        if N is None:
            n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
            N = np.zeros_like(P)
            for i in range(3):
                np.add.at(N, T[:, i], n)
        a, b, c, d = MATIERES[matiere]
        W = np.zeros((len(P), len(OS)))
        if poids is None:
            W[:, I[os]] = 1
        else:
            W = poids
        self.P.append(P), self.N.append(unite(N)), self.T.append(T + self.n), self.o.append(W), self.e.append(np.full(len(P), etat))
        self.U.append(np.c_[a + (c - a) * uv[:, 0], b + (d - b) * uv[:, 1]] / 1024)
        self.n += len(P)

    def nappe(self, etat, matiere, os, G, uv, ferme=False, retourne=False, **k):
        """Surface tendue sur une grille de points (lignes x colonnes x 3)."""
        h, l = G.shape[:2]
        q = np.arange(h * l).reshape(h, l)
        a, b, c, d = q[:-1, :-1].ravel(), q[:-1, 1:].ravel(), q[1:, 1:].ravel(), q[1:, :-1].ravel()
        T = np.r_[np.c_[a, b, c], np.c_[a, c, d]]
        self.ajouter(etat, matiere, os, G.reshape(-1, 3), T[:, ::-1] if retourne else T, uv.reshape(-1, 2), **k)

    def pave(self, etat, matiere, os, c, axes, demi, faces=None):
        """Boîte : centre, trois axes (colonnes), demi-côtés. faces : {numéro: matière} pour en changer une."""
        for f in range(6):
            i, s = f // 2, 1 - 2 * (f % 2)
            u, v = (i + 1) % 3, (i + 2) % 3
            p = [c + axes[:, i] * s * demi[i] + axes[:, u] * a * demi[u] + axes[:, v] * b * s * demi[v] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            self.ajouter(etat, (faces or {}).get(f, matiere), os, p, [(0, 1, 2), (0, 2, 3)], [(0, 0), (1, 0), (1, 1), (0, 1)])

    def rendre(self):
        return tuple(np.concatenate(x) for x in (self.P, self.N, self.U, self.T, self.o, self.e))


def _reperer(U, P, k, pts):
    """Place, dans la pose de repos, de points donnés sur l'image de la tête (pixels sur 2048)."""
    from scipy.spatial import cKDTree
    d, i = cKDTree(np.c_[U[:, 0], 1 - U[:, 1]] * 2048).query(np.asarray(pts, "f8"), k=3)
    w = 1 / (d + 1)
    return (P[k[i]] * (w / w.sum(1, keepdims=True))[..., None]).sum(1)


def objets(nom, femme, P, U, k, coins, quoi, tete, corps, W, R0, T0):
    """Tout ce que peut porter ce personnage. tete, corps : numéros des matières."""
    o = Objets()
    ct, cc = np.unique(coins[quoi == tete]), np.unique(coins[quoi == corps])
    Ut, kt = U[ct], k[ct]
    oeil_d, oeil_g, oreille_d, oreille_g, front = _reperer(Ut, P, kt, [(880, 570), (1168, 570), (500, 690), (1548, 690), (1024, 330)])
    if oeil_g[0] < oeil_d[0]:
        oeil_d, oeil_g, oreille_d, oreille_g = oeil_g, oeil_d, oreille_g, oreille_d
    crane = P[np.unique(k[np.unique(coins[quoi != corps])])]
    crane = crane[crane[:, 1] > oeil_g[1] - 14]
    milieu = (oeil_g + oeil_d) / 2
    # Lunettes de soleil : deux verres galbés, la barre, les branches jusqu'aux oreilles
    ecart, z = max(abs(oeil_g[0] - oeil_d[0]) / 2, 2.9), max(oeil_g[2], oeil_d[2]) + 1.5
    nez = P[(np.abs(P[:, 0]) < 1.2) & (np.abs(P[:, 1] - milieu[1] + .3) < .9)][:, 2].max() + .35
    y = milieu[1] - .2
    a = np.linspace(0, 2 * np.pi, 15)[:-1]
    for s in (1, -1):
        c, q = np.cos(a), np.sin(a)
        f = lambda r, dz=0.: np.stack([s * ecart + 2.75 * r * np.sign(c) * np.abs(c) ** .72, y + 2.05 * r * np.sign(q) * np.abs(q) ** .8 - .25 * r * (q < 0), 0 * a + dz], 1)
        galbe = lambda p: p + np.c_[0 * p[:, 0], 0 * p[:, 0], max(z, nez) - .045 * np.maximum(np.abs(p[:, 0]) - 1.5, 0) ** 2]
        V = np.r_[[[s * ecart, y, .35]], f(.55, .25), f(1.)]
        V = galbe(V)
        n = len(a)
        i = np.arange(n)
        j = (i + 1) % n
        T = np.r_[np.c_[0 * i, 1 + i, 1 + j], np.c_[1 + i, 1 + n + i, 1 + n + j], np.c_[1 + i, 1 + n + j, 1 + j]]
        o.ajouter(LUNETTES, "verre", "Head", V, T if s > 0 else T, np.full((len(V), 2), .5))
        o.nappe(LUNETTES, "noir", "Head", np.stack([galbe(f(1.)), galbe(f(1.16, .05)), galbe(f(1.10, -.45))], 0)[:, np.r_[i, 0]], np.full((3, n + 1, 2), .5), retourne=True)
        coin_, oreille = np.array([s * (ecart + 3.0), y + 1.1, max(z, nez) - .045 * (ecart + 1.5) ** 2]), (oreille_g if s > 0 else oreille_d) * [1, 0, 1] + [s * .5, y + .9, 0]
        L = np.array([coin_, coin_ * .5 + oreille * .5 + [s * .5, 0, 0], oreille, oreille + [0, -2.2, -1.8]])
        o.nappe(LUNETTES, "noir", "Head", np.stack([L + [0, .33, 0], L - [0, .33, 0]], 0), np.full((2, 4, 2), .5), retourne=s > 0)
    b = np.array([[x, y + .75 + h, max(nez + .15, z + .1)] for h in (.28, -.28) for x in (-ecart + 2.4, 0, ecart - 2.4)]).reshape(2, 3, 3)
    b[:, 1, 2] += .25
    o.nappe(LUNETTES, "noir", "Head", b, np.full((2, 3, 2), .5), retourne=True)
    # Couvre-chefs : la calotte passe à 8 mm au moins de tous les cheveux
    if nom not in SANS_CHAPEAU:
        bas = milieu[1] + 5.2
        m = crane[crane[:, 1] > bas - .5]
        haut = m[:, 1].max() + 1.2
        cz = (m[:, 2].max() + m[:, 2].min()) / 2
        rx, rz = np.abs(m[:, 0]).max(), (m[:, 2].max() - m[:, 2].min()) / 2
        a = np.linspace(0, 2 * np.pi, 29)
        profil = []
        for v in np.linspace(0, 1, 8):                       # rayon de la calotte à chaque hauteur, mesuré sur les cheveux
            y_ = bas + (haut - bas) * np.sin(v * np.pi / 2)
            q = m[np.abs(m[:, 1] - y_) < 2.2]
            r = np.hypot(q[:, 0] / rx, (q[:, 2] - cz) / rz).max() if len(q) else 0
            profil.append([y_, r])
        profil = np.array(profil)
        profil[:, 1] = np.maximum.accumulate(profil[::-1, 1])[::-1]
        anneau = lambda y_, r, tombe=0.: np.stack([(rx * r + .8) * np.sin(a), y_ + tombe * np.cos(2 * a), cz + (rz * r + .8) * np.cos(a)], 1)
        tour = np.linspace(0, 7, len(a))
        dent = np.abs((tour + 1) % 2 - 1)                    # la même bande de tressage, aller et retour : pas de couture
        # Chapeau de pandanus : calotte haute et plate, large bord un peu tombant devant et derrière
        k_ = [(profil[0, 0], profil[0, 1] * 1.02), (profil[2, 0] + 1.5, profil[0, 1] * 1.0), (haut + .7, profil[0, 1] * .89), (haut + 1.6, profil[0, 1] * .76), (haut + 1.8, .40), (haut + 1.5, 0.)]
        G = np.stack([anneau(y_, r) if r else np.tile([0, y_, cz], (len(a), 1)) for y_, r in k_])
        uv = np.stack([np.stack([dent * .9 + .05, np.full(len(a), v)], 1) for v in (.98, .72, .48, .38, .20, .02)])
        o.nappe(CHAPEAU, "paille", "Head", G, uv)
        bord = [(profil[0, 0] + .05, 0), (profil[0, 0] - .3, 4.), (profil[0, 0] - 1.1, 8.2), (profil[0, 0] - 1.6, 9.4)]
        B = np.stack([np.stack([(rx * profil[0, 1] * 1.02 + .8 + e) * np.sin(a), y_ - .10 * e * np.cos(2 * a) * (e > 0) + .02 * e * np.sin(3 * a), cz + (rz * profil[0, 1] * 1.02 + .8 + e) * np.cos(a)], 1) for y_, e in bord])
        uv = np.stack([np.stack([dent * .9 + .05, np.full(len(a), v)], 1) for v in (.02, .40, .80, .96)])
        o.nappe(CHAPEAU, "paille", "Head", B, uv, retourne=True)
        o.nappe(CHAPEAU, "paille", "Head", B - [0, .35, 0], uv, retourne=False)
        R_ = np.stack([anneau(profil[0, 0] + h, profil[0, 1] * 1.035 + .012) for h in (.2, 2.6)])                              # ruban
        o.nappe(CHAPEAU, "noir", "Head", R_, np.full((2, len(a), 2), .5))
        # Casquette : calotte ronde qui passe au-dessus des cheveux, et visière
        cime, base = haut + 1., profil[0, 0] - .8
        q = np.c_[np.hypot(m[:, 0] / rx, (m[:, 2] - cz) / rz), (m[:, 1] - base) / (cime - base)]
        q = q[(q[:, 1] > 0) & (q[:, 1] < .93)]
        r0 = np.clip(np.percentile(q[:, 0] / (1 - q[:, 1] ** 2.5) ** .4, 98), profil[0, 1], profil[0, 1] * 1.14)
        k_ = [(base + (cime - base) * v, r0 * (1 - v ** 2.5) ** .4) for v in (0, .2, .4, .58, .74, .87, .96, 1)]
        G = np.stack([anneau(y_, r) if r else np.tile([0, y_, cz], (len(a), 1)) for y_, r in k_])
        pans = np.abs((np.linspace(0, 14, len(a)) + 1) % 2 - 1)            # sept pans, une couture entre deux
        pli = np.stack([np.stack([1 - pans, np.full(len(a), v)], 1) for v in (1, .72, .55, .42, .32, .22, .12, .05)])
        o.nappe(CASQUETTE, "toile", "Head", G, pli)
        t = np.linspace(-1, 1, 11)
        av = []
        for e in (0., .5, 1.):
            g, avance = t * 1.02, np.cos(t * np.pi / 2) ** .7
            x = (rx * r0 + .8) * np.sin(g)
            z_ = cz + (rz * r0 + .8) * np.cos(g) + e * 8.2 * avance
            av.append(np.stack([x, base + .1 - e * avance * (1.6 + 1.3 * t * t), z_], 1))
        av = np.array(av)
        uv = np.stack([np.stack([.55 + .4 * t, np.full(len(t), e)], 1) for e in (.1, .5, 1.)])
        o.nappe(CASQUETTE, "toile", "Head", av, uv, retourne=True)
        o.nappe(CASQUETTE, "toile", "Head", av - [0, .3, 0], uv)
    # Fleur de tiaré au-dessus de l'oreille
    if femme:
        c = oreille_g + [.6, 3.6, 1.8]
        m = crane[np.abs(crane - c)[:, 1:].max(1) < 2.4]
        c[0] = max(c[0], m[:, 0].max() + .3 if len(m) else 0)
        A = repere(unite(np.array([.80, .22, .55])), HAUT)
        for i in range(7):
            t = 2 * np.pi * i / 7
            u, v = A[:, 1] * np.cos(t) + A[:, 2] * np.sin(t), -A[:, 1] * np.sin(t) + A[:, 2] * np.cos(t)
            q = [c + A[:, 0] * .3, c + u * 1.3 + v * .75 + A[:, 0] * .75, c + u * 2.7 + A[:, 0] * .35, c + u * 1.3 - v * .75 + A[:, 0] * .75]
            o.ajouter(FLEUR, "blanc", "Head", q + q, [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7)], np.full((8, 2), .5), N=np.r_[np.tile(A[:, 0] + u * .3, (4, 1)), np.tile(-A[:, 0], (4, 1))])
        o.pave(FLEUR, "jaune", "Head", c + A[:, 0] * .7, A, (.3, .4, .4))
    # Téléphone dans la main droite, panier au bout de la gauche : placés d'après la paume
    for cote, s in (("R", -1), ("L", 1)):
        main, base = T0[I[f"{cote} Hand"]], T0[I[f"{cote} Finger2"]]
        doigts = unite(base - main)
        paume = unite(np.cross(doigts, T0[I[f"{cote} Finger1"]] - T0[I[f"{cote} Finger4"]]) * s)
        travers = np.cross(doigts, paume)
        if cote == "R":
            axes = np.stack([paume, doigts, np.cross(paume, doigts)], 1)
            o.pave(TELEPHONE, "noir", "R Hand", base + paume * 2.6 + doigts * 1.2, axes, (.42, 7.3, 3.5), {0: "vitre"})
        else:
            # Panier de pandanus : ovale, évasé, deux anses. Vertical quand la main pend, doigts vers le bas
            b = base + doigts * 3.0 + paume * 1.8
            bas_, avant = doigts, travers * (1 if (travers @ np.array([0, 0, 1.])) > 0 else -1)
            cote_ = np.cross(bas_, avant)
            a = np.linspace(0, 2 * np.pi, 21)
            dent = np.abs((np.linspace(0, 6, len(a)) + 1) % 2 - 1) * .9 + .05
            g = lambda h, L, l: b + bas_ * h + np.outer(np.cos(a), avant) * L + np.outer(np.sin(a), cote_) * l
            G = np.stack([g(14, 19, 8.5), g(24, 18, 8.5), g(35, 15.5, 7.5), g(37, 13, 6), g(37.2, .1, .1)])
            uv = np.stack([np.stack([dent, np.full(len(a), v)], 1) for v in (.02, .32, .66, .74, .95)])
            o.nappe(PANIER, "paille", "L Hand", G, uv)
            o.nappe(PANIER, "paille", "L Hand", np.stack([g(14, 19, 8.5), g(14.2, 17.6, 7.4), g(25, 16, 7)]), uv[:3], retourne=True)
            o.nappe(PANIER, "tissu", "L Hand", np.stack([g(19, 17, 7.6), g(16.5, 9, 4), g(16., .1, .1)]), uv[:3], retourne=True)            # ce qu'il contient
            t = np.linspace(-1, 1, 9)
            for f in (-1, 1):
                L_ = b + np.outer(14.5 - 14.3 * np.cos(t * np.pi / 2) ** .8, bas_) + np.outer(t * 10, avant) + np.outer((1 - np.cos(t * np.pi / 2)) * 6.4 * f + .5 * f, cote_)
                for e in (cote_, avant):
                    for d in (1, -1):
                        o.nappe(PANIER, "paille", "L Hand", np.stack([L_ + e * .55 + (avant if e is cote_ else cote_) * .0, L_ - e * .55]), np.stack([np.stack([(t + 1) / 2, np.full(9, v)], 1) for v in (.1, .2)]), retourne=d < 0)
    if femme and nom not in SANS_PAREO:
        pareo(o, nom, P, k[cc], W, T0)
    return o.rendre()


def pareo(o, nom, P, k, W, T0):
    """Paréo noué à la taille, jusqu'aux chevilles : tendu autour des deux jambes ; il suit leur mouvement."""
    k = np.unique(k)
    jambes = W[:, [i for i, x in enumerate(OS) if "Thigh" in x or "Calf" in x or x == "Pelvis"]].sum(1) > .55
    V = P[k][jambes[k]]
    hanche, genou, cheville = T0[I["Pelvis"], 1], (T0[I["L Calf"], 1] + T0[I["R Calf"], 1]) / 2, (T0[I["L Foot"], 1] + T0[I["R Foot"], 1]) / 2
    n = 33
    a = np.linspace(-np.pi, np.pi, n)
    hauteurs = np.linspace(hanche + 7, cheville + 3, 15)
    D = np.stack([np.sin(a), np.cos(a)], 1)                  # 0 : devant
    G, w = np.zeros((len(hauteurs), n, 3)), np.zeros((len(hauteurs), n, len(OS)))
    for i, y in enumerate(hauteurs):
        q = next(q for e in (5, 8, 12, 18, 30, 60) if len(q := V[np.abs(V[:, 1] - y) < e][:, [0, 2]]) > 11)           # peu de points entre deux rangs du maillage
        q = q[ConvexHull(q).vertices]
        c = np.array([0., q[:, 1].mean()])
        s = np.array([((q - c) @ d).max() for d in D])         # appui de l'enveloppe, puis rayon de l'ellipse qui la suit
        rx, rz = s[np.abs(np.abs(a) - np.pi / 2) < .1].max(), max(s[np.abs(a) < .1].max(), s[np.abs(a) > 3.0].max())
        v = i / (len(hauteurs) - 1)
        jeu = .35 + 3.4 * min(v * 5, 1) + 1.5 * v
        plis = (.25 + 1.1 * v) * np.sin(7 * a + 1.5 * np.sin(3 * v)) * (1 + .5 * np.sin(3 * a)) * min(v * 4, 1)
        x, z = (rx + jeu + plis) * D[:, 0], c[1] + (rz + jeu + plis) * D[:, 1]
        G[i] = np.stack([x, np.full(n, y) + 1.2 * np.sin(2 * a + 1) * v * v, z], 1)
        f = np.clip((x + 8) / 16, 0, 1)
        f = f * f * (3 - 2 * f)
        b = np.clip((hanche + 3 - y) / 16, 0, 1)
        t = np.clip((genou + 9 - y) / 18, 0, 1)
        for cote, part in (("L", f), ("R", 1 - f)):
            w[i, :, I[f"{cote} Thigh"]] = b * part * (1 - t)
            w[i, :, I[f"{cote} Calf"]] = b * part * t
        w[i, :, 0] = 1 - b
    G[:, 0, 0], G[:, -1, 0] = -.002, .002                      # la couture, derrière : l'image s'y arrête et reprend
    G[:, 0, 2] = G[:, -1, 2] = (G[:, 0, 2] + G[:, -1, 2]) / 2
    u = np.abs((np.linspace(0, 3, n) + 1) % 2 - 1) * .9 + .05
    uv = np.stack([np.stack([u, np.full(n, v)], 1) for v in np.linspace(.03, .97, len(hauteurs))])
    w = w.reshape(-1, len(OS))
    o.nappe(PAREO, "tissu", None, G, uv, poids=w, retourne=True)
    dedans = G[-3:] * [.97, 1, .97]
    o.nappe(PAREO, "tissu", None, dedans, uv[-3:], poids=w.reshape(len(hauteurs), n, -1)[-3:].reshape(-1, len(OS)), retourne=False)


def cacher_sous_pareo(P, k, coins, W, T0):
    """Triangles des jambes que le paréo couvre."""
    c = P[k[coins]].mean(1)
    jambe = W[:, [i for i, x in enumerate(OS) if "Thigh" in x or "Calf" in x or "Foot" in x]].sum(1)[k[coins]].mean(1) > .5
    return jambe & (c[:, 1] > (T0[I["L Foot"], 1] + 7)) & (c[:, 1] < T0[I["Pelvis"], 1] - 2)
