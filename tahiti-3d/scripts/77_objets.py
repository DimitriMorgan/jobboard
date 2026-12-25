"""Fabrique les objets courants de la ville et du port (véhicules, bateaux, mobilier, balises), en géométrie pleine.

Usage : python scripts/77_objets.py [produire] [controler] [planche]
Sans argument : tout. Pas de trou alpha : tout ce qui se voit est modelé, pour Nanite. Deux images seulement, fabriquées ici elles aussi et lues par la
matière des véhicules : T_Salissures.png et T_Plaques.png.

Les proportions sont celles d'objets courants, écrites DE MÉMOIRE : rien n'a été mesuré sur place, aucun
modèle réel n'est copié. Pas de marque, pas de logo, pas de personnage. Les plaques portent de faux caractères flous, jamais un numéro.

Repère glTF : Y vers le haut, mètres, avant vers +X, droite vers +Z. Origine au sol, au centre de l'emprise
(au pied du mât, à l'axe de la tour de la grue, sous la caisse de la roulotte) ; à la flottaison pour ce qui flotte.
Abribus et roulotte s'ouvrent vers +Z ; feu, panneau, climatiseur et chauffe-eau regardent vers +X. Matières, dans cet ordre : Peinture, Verre, Sombre, Metal, Clair, Lampe.
Couleurs de sommets (RGBA 8 bits linéaire) : RVB couleur propre (multiplicateur de la teinte de l'instance
pour Peinture, couleur de la lumière pour Lampe), A occultation ambiante (255 ouvert).
Véhicules, deux exceptions lues par la matière M_Vehicule (ue/habillage.py) :
  Peinture : RVB = 1 - (projections de boue, coulures, rouille possible) ; la couleur vient de l'instance seule.
  Clair à B = 255 : face d'une plaque ; R de gauche à droite et V de haut en bas donnent la position dans l'image des plaques.
"""
import importlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import mapbox_earcut
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import map_coordinates, spline_filter
from scipy.spatial import cKDTree

from commun import DONNEES, PRODUITS
from maillage import ecrire_glb

m74 = importlib.import_module("74_modeles")           # tube, maillage, lecture des accesseurs
m75 = importlib.import_module("75_arbres_tahiti")     # tampon de profondeur
unite, numba, projeter = m74.unite, m74.numba, m75.projeter

SORTIE = PRODUITS / "modeles" / "objets"
PLANCHE = DONNEES.parent / "tmp" / "modeles" / "objets.png"
LICENCE = "fabriqué pour le projet"
MATIERES = ["Peinture", "Verre", "Sombre", "Metal", "Clair", "Lampe"]
RUGOSITE = {"Peinture": .35, "Verre": .08, "Sombre": .75, "Metal": .4, "Clair": .55, "Lampe": .3}

# Réflectances linéaires
PLEIN = (1, 1, 1)                                     # Peinture : la teinte de l'instance, telle quelle
PNEU, PLASTIQUE, JOINT = (.014, .014, .015), (.028, .028, .030), (.006, .006, .006)
VITRE, CHROME, ALU, ACIER = (.012, .016, .018), (.60, .61, .62), (.46, .47, .48), (.27, .28, .29)
BLANC, GRIS, BETON, BOIS = (.76, .76, .74), (.42, .42, .41), (.35, .335, .31), (.115, .072, .043)
PHARE, FEU, ORANGE = (1., .94, .82), (.75, .012, .006), (1., .28, .012)
GRISAILLE = (.046, .046, .047)                        # plastique noir passé au soleil
CLIGNOTANT, CATADIOPTRE, RECUL = (.46, .14, .016), (.30, .010, .008), (.56, .57, .56)      # éteints la nuit : hors de l'emplacement Lampe
NOIR_P = (.012, .012, .013)                           # noir des panneaux
CARENE = (.13, .018, .014)                            # peinture sous-marine


# ---------------------------------------------------------------- courbes et distances
def contour(points, pas=.02):
    """Polygone fermé aux coins arrondis, à partir de (u, v) ou (u, v, rayon)."""
    q = np.array([p[:2] for p in points], "f8")
    r = []
    for i, p in enumerate(points):
        a, b = q[i - 1] - q[i], q[(i + 1) % len(q)] - q[i]
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        a, b = a / la, b / lb
        demi = np.arccos(np.clip(a @ b, -1, 1)) / 2
        t = min(p[2] / np.tan(demi), .49 * la, .49 * lb) if len(p) > 2 and demi < 1.565 else 0
        if t < 1e-4:
            r.append(q[i][None])
            continue
        rayon = t * np.tan(demi)
        c = q[i] + unite(a + b) * rayon / np.sin(demi)
        u, v = (q[i] + a * t - c) / rayon, (q[i] + b * t - c) / rayon
        ang = np.pi - 2 * demi
        n = max(2, int(np.ceil(max(ang / .2, min(ang * rayon / pas, ang / .03)))) + 1)
        s = np.linspace(0, ang, n)[:, None]
        r.append(c + rayon * (np.sin(ang - s) * u + np.sin(s) * v) / np.sin(ang))
    return np.concatenate(r)


@numba.njit(cache=True)
def distance(u, v, C):
    """Distance signée au polygone C, négative dedans."""
    r = np.empty(len(u))
    n = len(C)
    for i in range(len(u)):
        d, dedans = 1e18, False
        for k in range(n):
            ax, ay = C[k - 1]
            bx, by = C[k]
            ex, ey, px, py = bx - ax, by - ay, u[i] - ax, v[i] - ay
            t = min(1., max(0., (px * ex + py * ey) / (ex * ex + ey * ey + 1e-18)))
            d = min(d, (px - t * ex) ** 2 + (py - t * ey) ** 2)
            if (ay > v[i]) != (by > v[i]) and u[i] < ex * (v[i] - ay) / (by - ay) + ax:
                dedans = not dedans
        r[i] = -np.sqrt(d) if dedans else np.sqrt(d)
    return r


def champ(points, pas=.0125, marge=.5):
    """Distance signée à un contour, en fonction lisse de (u, v) : les reflets ne montrent pas les facettes."""
    C = contour(points)
    mini = C.min(0) - marge
    n = ((np.ptp(C, axis=0) + 2 * marge) / pas).astype(int) + 2
    U, V = np.meshgrid(*[mini[k] + pas * np.arange(n[k]) for k in (0, 1)], indexing="ij")
    k = spline_filter(distance(U.ravel(), V.ravel(), C).reshape(U.shape))
    return lambda u, v: map_coordinates(k, [(u - mini[0]) / pas, (v - mini[1]) / pas], order=3, prefilter=False, mode="nearest")


def dans(points, u="x", v="y"):
    """Zone d'une surface : ce qui se projette dans le contour. `u`, `v` parmi x, y, z et a (|z|)."""
    C = contour(points)
    lire = {"x": lambda P: P[:, 0], "y": lambda P: P[:, 1], "z": lambda P: P[:, 2], "a": lambda P: np.abs(P[:, 2])}
    return lambda P: distance(lire[u](P), lire[v](P), C)


def arrondi(r, *d):
    """Intersection de volumes, arête arrondie au rayon r."""
    D = np.stack(np.broadcast_arrays(*d))
    return np.minimum(D.max(0), -r) + np.sqrt((np.maximum(D + r, 0) ** 2).sum(0))


def fondre(a, b, k):
    """Union de volumes, raccordés sur une largeur k."""
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def rampe(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- maillage : normales, découpe
@numba.njit(cache=True)
def _normales(P, I, seuil):
    """Normale de chaque coin : somme des faces du sommet qui font un angle faible avec la sienne."""
    n = len(I)
    F, U, R = np.empty((n, 3)), np.empty((n, 3)), np.zeros((n, 3, 3))
    debut = np.zeros(len(P) + 1, np.int64)
    for t in range(n):
        a, b = P[I[t, 1]] - P[I[t, 0]], P[I[t, 2]] - P[I[t, 0]]
        F[t] = np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])
        U[t] = F[t] / (np.sqrt((F[t] ** 2).sum()) + 1e-30)
        for k in range(3):
            debut[I[t, k] + 1] += 1
    debut = np.cumsum(debut)
    place, liste = debut.copy(), np.empty(3 * n, np.int64)
    for t in range(n):
        for k in range(3):
            liste[place[I[t, k]]] = t
            place[I[t, k]] += 1
    for t in range(n):
        for k in range(3):
            for g in liste[debut[I[t, k]]:debut[I[t, k] + 1]]:
                if g == t or (U[t] * U[g]).sum() > seuil:
                    R[t, k] += F[g]
            R[t, k] /= np.sqrt((R[t, k] ** 2).sum()) + 1e-30
    return R


def souder(P, tol=1e-5):
    """Numéro commun aux sommets confondus."""
    _, premier, i = np.unique(np.round(P / tol).astype("i8"), axis=0, return_index=True, return_inverse=True)
    return premier, i.ravel()


def aires(P, I):
    return np.linalg.norm(np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]), axis=1) / 2


def lisser(P, I, angle=40):
    """Soude les sommets, retire les triangles plats, puis sépare les normales aux arêtes plus vives que `angle`."""
    premier, i = souder(P)
    P, I = P[premier], i[I]
    I = I[(I[:, 0] != I[:, 1]) & (I[:, 1] != I[:, 2]) & (I[:, 2] != I[:, 0])]
    I = I[aires(P, I) > 1e-10]
    N = _normales(P, I, np.cos(np.radians(angle))).reshape(-1, 3)
    cle = np.c_[I.ravel(), np.round(N * 1000).astype("i8")]
    _, premier, i = np.unique(cle, axis=0, return_index=True, return_inverse=True)
    return P[I.ravel()[premier]], N[premier], i.reshape(-1, 3)


def sommets_ajoutes(I, coupe, n):
    """`coupe` (m x 3) : arêtes 01, 12, 20 à couper. Rend le numéro du nouveau sommet de chacune (-1 sinon) et ses deux bouts."""
    E = np.stack([I, np.roll(I, -1, axis=1)], -1)[coupe]
    paires, i = np.unique(np.sort(E, axis=1), axis=0, return_inverse=True)
    M = np.full(I.shape, -1)
    M[coupe] = n + i.ravel()
    return M, paires


def subdiviser(I, M):
    """Découpe les triangles selon leurs arêtes coupées. Rend les triangles et le numéro de leur parent."""
    k = (M >= 0).sum(1)
    T, parent = [I[k == 0]], [np.flatnonzero(k == 0)]

    def tourner(s, r):
        j = (r[:, None] + np.arange(3)) % 3
        return (*np.take_along_axis(I[s], j, 1).T, *np.take_along_axis(M[s], j, 1).T)

    s = np.flatnonzero(k == 1)
    a, b, c, m, _, _ = tourner(s, np.argmax(M[s] >= 0, axis=1))
    T += [np.stack([a, m, c], 1), np.stack([m, b, c], 1)]
    parent += [s, s]
    s = np.flatnonzero(k == 2)                         # a : sommet entre les deux arêtes coupées
    a, b, c, ab, _, ca = tourner(s, (np.argmax(M[s] < 0, axis=1) + 2) % 3)
    T += [np.stack([a, ab, ca], 1), np.stack([ab, b, c], 1), np.stack([ab, c, ca], 1)]
    parent += [s, s, s]
    s = np.flatnonzero(k == 3)
    a, b, c, ab, bc, ca = tourner(s, np.zeros(len(s), int))
    T += [np.stack(x, 1) for x in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))]
    parent += [s] * 4
    return np.concatenate(T), np.concatenate(parent)


@numba.njit(cache=True)
def _simplifier(P, N, I, z, maxi, cosinus):
    """Supprime en place les sommets inutiles : là où la surface tourne peu, et le long des limites de zone presque droites.
    Les sommets restants ne bougent pas. Rend les triangles gardés."""
    vivant = np.ones(len(I), np.bool_)
    for _ in range(14):
        debut = np.zeros(len(P) + 1, np.int64)
        for t in range(len(I)):
            if vivant[t]:
                for k in range(3):
                    debut[I[t, k] + 1] += 1
        debut = np.cumsum(debut)
        place, liste = debut.copy(), np.empty(debut[-1], np.int64)
        for t in range(len(I)):
            if vivant[t]:
                for k in range(3):
                    liste[place[I[t, k]]] = t
                    place[I[t, k]] += 1
        fige = np.zeros(len(P), np.bool_)
        fait = 0
        for v in range(len(P)):
            T = liste[debut[v]:debut[v + 1]]
            m = len(T)
            if fige[v] or m < 3 or m > 24:
                continue
            suiv, prec = np.empty(m, np.int64), np.empty(m, np.int64)
            for i in range(m):
                k = 0 if I[T[i], 0] == v else 1 if I[T[i], 1] == v else 2
                suiv[i], prec[i] = I[T[i], (k + 1) % 3], I[T[i], (k + 2) % 3]
            if fige[suiv].any():
                continue
            limite = np.zeros(m, np.bool_)             # l'arête v-suiv[i] sépare-t-elle deux zones ?
            nb = 0
            for i in range(m):
                for j in range(m):
                    if prec[j] == suiv[i] and z[T[j]] != z[T[i]]:
                        limite[i] = True
                        nb += 1
            if nb not in (0, 2):
                continue
            if nb == 2:
                a, b = np.flatnonzero(limite)
                a, b = P[suiv[a]] - P[v], P[suiv[b]] - P[v]
                if (a * b).sum() > -cosinus * np.sqrt((a * a).sum() * (b * b).sum()):
                    continue
            choix, meilleur = -1, .04
            for i in range(m):
                if nb and not limite[i]:
                    continue
                u, pire = suiv[i], 1.
                for j in range(m):
                    if suiv[j] == u or prec[j] == u:
                        continue
                    a, b = P[suiv[j]] - P[u], P[prec[j]] - P[u]
                    n = np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])
                    l = np.sqrt((n * n).sum()) + 1e-30
                    c = P[prec[j]] - P[suiv[j]]
                    long2 = max((a * a).sum(), (b * b).sum(), (c * c).sum())
                    n /= l
                    if long2 > maxi * maxi or min((n * N[u]).sum(), (n * N[suiv[j]]).sum(), (n * N[prec[j]]).sum()) < cosinus:
                        pire = -1.
                        break
                    pire = min(pire, l / long2)
                if pire > meilleur:                    # une seule paire de voisins communs, sinon la surface se pince
                    communs = 0
                    for t in liste[debut[u]:debut[u + 1]]:
                        for k in range(3):
                            if I[t, k] != u and I[t, k] != v and (suiv == I[t, k]).any():
                                communs += 1
                    if communs == 4:
                        choix, meilleur = u, pire
            if choix < 0:
                continue
            for i in range(m):
                if suiv[i] == choix or prec[i] == choix:
                    vivant[T[i]] = False
                else:
                    for k in range(3):
                        if I[T[i], k] == v:
                            I[T[i], k] = choix
            fige[suiv] = True
            fait += 1
        if not fait:
            break
    return vivant


class Objet:
    """Morceaux rangés par matière."""

    def __init__(self):
        self.m = {k: [] for k in MATIERES}
        self.usure = None                              # (P, N) -> poussière, coulures, rouille : véhicules seulement

    def ajouter(self, mat, couleur, P, I, N=None, lisse=40):
        P, I = np.asarray(P, "f8"), np.asarray(I, "i8")
        if N is None:
            P, N, I = lisser(P, I, lisse)
        self.m[mat].append((P, N, I, np.broadcast_to(np.asarray(couleur, "f8"), P.shape)))

    def deplacer(self, d, cap=0., depuis=None):
        """Tourne autour de Y puis déplace les morceaux ajoutés depuis la marque `depuis`."""
        R = np.array([[np.cos(cap), 0, np.sin(cap)], [0, 1, 0], [-np.sin(cap), 0, np.cos(cap)]])
        for k, liste in self.m.items():
            for i in range(depuis[k] if depuis else 0, len(liste)):
                P, N, I, C = liste[i]
                liste[i] = (P @ R.T + d, N @ R.T, I, C)

    def marque(self):
        return {k: len(v) for k, v in self.m.items()}


class Peau:
    """Surface lisse découpée en zones le long de courbes ; chaque zone a sa matière et son enfoncement."""

    def __init__(self, P, N, I, mat="Peinture", couleur=PLEIN):
        self.P, self.N, self.I = P, N, I
        self.w = souder(P)[1]                          # les sommets confondus portent le même numéro
        self.z = np.zeros(len(I), int)
        self.zones = [(mat, couleur, None, None)]

    def fendre(self, f, actif):
        """Coupe les triangles actifs (et leurs voisins, pour rester jointif) le long de f = 0. Rend actif et f < 0."""
        d = f(self.P)
        d = np.where(np.abs(d) < 8e-4, 0., d)
        s = np.sign(d)
        suivant = np.roll(self.I, -1, axis=1)
        coupe = s[self.I] * s[suivant] < 0
        if (coupe & actif[:, None]).any():
            w, n = self.w, self.w.max() + 1
            a, b = w[self.I], w[suivant]
            cle = np.minimum(a, b) * n + np.maximum(a, b)
            coupe &= np.isin(cle, cle[coupe & actif[:, None]])
            M, paires = sommets_ajoutes(self.I, coupe, len(self.P))
            t = (d[paires[:, 0]] / (d[paires[:, 0]] - d[paires[:, 1]]))[:, None]
            self.P = np.r_[self.P, self.P[paires[:, 0]] * (1 - t) + self.P[paires[:, 1]] * t]
            self.N = np.r_[self.N, unite(self.N[paires[:, 0]] * (1 - t) + self.N[paires[:, 1]] * t)]
            a, b = w[paires].T
            self.w = np.r_[w, n + np.unique(np.minimum(a, b) * n + np.maximum(a, b), return_inverse=True)[1]]
            d = np.r_[d, np.zeros(len(paires))]
            self.I, parent = subdiviser(self.I, M)
            self.z, actif = self.z[parent], actif[parent]
        return actif & (d[self.I].sum(1) < 0)

    def zone(self, *f, mat="Sombre", couleur=PLASTIQUE, creux=0., forme=None, paroi=("Sombre", JOINT), sur=None):
        """Nouvelle zone là où toutes les f sont négatives, prise sur les zones `sur`. `forme` (P, N) -> P remplace
        l'enfoncement de `creux` mètres sous la surface."""
        actif = np.ones(len(self.I), bool) if sur is None else np.isin(self.z, sur)
        for g in f:
            actif = self.fendre(g, actif)
        self.z[actif] = len(self.zones)
        self.zones.append((mat, couleur, forme or (creux and (lambda P, N: P - N * creux)) or None, paroi))
        return len(self.zones) - 1

    def joint(self, f, *masques, large=.006, creux=.010, sur=(0,)):
        """Fente sombre le long de f = 0, là où les masques sont négatifs."""
        e = large / 2
        return self.zone(lambda P: f(P) - e, lambda P: -f(P) - e, *masques, couleur=(.05, .05, .052), creux=creux, sur=sur)

    def poser(self, o, maille=.25):
        if self.w.max() + 1 == len(self.P):            # surface sans arête vive : on l'allège
            ok = _simplifier(self.P, self.N, self.I, self.z, maille, np.cos(np.radians(13)))
            self.I, self.z = self.I[ok], self.z[ok]
        places = [self.P if z[2] is None else z[2](self.P, self.N) for z in self.zones]
        for k, (mat, couleur, forme, _) in enumerate(self.zones):
            I = self.I[self.z == k]
            if not len(I):
                continue
            u, i = np.unique(I, return_inverse=True)
            P, I = places[k][u], i.reshape(-1, 3)
            plat = aires(P, I) < 1e-10
            f = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
            # une forme qui projette sur un plan n'a plus les normales de la surface
            garde = forme is None or np.median((unite(f) * self.N[u][I[:, 0]]).sum(1)[~plat]) > .97
            o.ajouter(mat, couleur, P, I[~plat], self.N[u] if garde else None)
        # parois entre zones de niveaux différents
        w = self.w
        E = np.stack([self.I, np.roll(self.I, -1, axis=1)], -1).reshape(-1, 2)
        z = np.repeat(self.z, 3)
        cle = w[E[:, 0]] * (w.max() + 1) + w[E[:, 1]]
        inverse = w[E[:, 1]] * (w.max() + 1) + w[E[:, 0]]
        ordre = np.argsort(cle)
        j = np.clip(np.searchsorted(cle[ordre], inverse), 0, len(cle) - 1)
        voisin = ordre[j]
        ok = (cle[voisin] == inverse) & (z != z[voisin]) & (z > z[voisin])   # chaque paire une fois
        for k1 in np.unique(z[ok]):
            for k2 in np.unique(z[voisin[ok & (z == k1)]]):
                e = E[ok & (z == k1) & (z[voisin] == k2)]
                a1, b1, a2, b2 = places[k1][e[:, 0]], places[k1][e[:, 1]], places[k2][e[:, 0]], places[k2][e[:, 1]]
                if np.abs(a1 - a2).max() < 1e-6:
                    continue
                n = len(e)
                q = np.arange(n)
                mat, couleur = self.zones[k1][3]
                o.ajouter(mat, couleur, np.concatenate([b1, a1, a2, b2]),
                          np.r_[np.stack([q, q + n, q + 2 * n], 1), np.stack([q, q + 2 * n, q + 3 * n], 1)])


def reseau(f, mini, maxi, pas, tours=3):
    """Surface f = 0 en quadrilatères réguliers (« surface nets »), sommets ramenés sur la surface, normales du gradient."""
    axes = [np.linspace(a, b, int(np.ceil((b - a) / p)) + 1) for a, b, p in zip(mini, maxi, np.broadcast_to(pas, 3))]
    dim = np.array([len(a) for a in axes])
    h = np.array([a[1] - a[0] for a in axes])
    G = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
    v = f(G).reshape(dim)
    s = v < 0
    somme, compte, quads = np.zeros((*dim, 3)), np.zeros(dim), []
    for k in range(3):
        e = np.eye(3, dtype=int)
        u, w = e[(k + 1) % 3], e[(k + 2) % 3]
        c = np.argwhere(np.diff(s.astype("i1"), axis=k) != 0)
        c = c[(c[:, (k + 1) % 3] > 0) & (c[:, (k + 2) % 3] > 0)]
        v0, v1 = v[tuple(c.T)], v[tuple((c + e[k]).T)]
        p = np.array(mini) + (c + (v0 / (v0 - v1))[:, None] * e[k]) * h
        cases = [c - u - w, c - w, c, c - u]
        for q in cases:
            np.add.at(somme, tuple(q.T), p)
            np.add.at(compte, tuple(q.T), 1)
        q = np.stack([np.ravel_multi_index(tuple(q.T), dim) for q in cases], 1)
        quads.append(np.where((v0 < 0)[:, None], q, q[:, ::-1]))
    quads = np.concatenate(quads)
    u, i = np.unique(quads, return_inverse=True)
    Q = i.reshape(-1, 4)
    P = (somme.reshape(-1, 3)[u] / compte.ravel()[u][:, None])

    def gradient(P, e=.003):
        return np.stack([f(P + d) - f(P - d) for d in np.eye(3) * e], 1) / (2 * e)

    def ramener(P):
        for _ in range(3):
            g = gradient(P)
            P = P - g * np.clip(f(P) / np.maximum((g ** 2).sum(1), .05), -.05, .05)[:, None]
        return P

    P = ramener(P)
    bouts = np.concatenate([Q[:, [0, 1]], Q[:, [1, 2]], Q[:, [2, 3]], Q[:, [3, 0]]])
    n = np.bincount(bouts[:, 0], minlength=len(P))[:, None]
    for _ in range(tours):                             # mailles régularisées dans le plan tangent
        moyenne = np.stack([np.bincount(bouts[:, 0], P[bouts[:, 1], k], len(P)) for k in range(3)], 1) / n
        P = ramener(P + .6 * (moyenne - P))
    court = np.linalg.norm(P[Q[:, 0]] - P[Q[:, 2]], axis=1) < np.linalg.norm(P[Q[:, 1]] - P[Q[:, 3]], axis=1)
    I = np.where(court[:, None], Q[:, [0, 1, 2, 0, 2, 3]], Q[:, [0, 1, 3, 1, 2, 3]]).reshape(-1, 3)
    return P, unite(gradient(P)), I


# ---------------------------------------------------------------- formes simples
def orienter(P, I):
    """Faces vers l'extérieur d'un volume fermé."""
    P, I = np.asarray(P, "f8"), np.asarray(I, "i8")
    return P, I if np.einsum("ij,ij->", P[I[:, 0]] - P.mean(0), np.cross(P[I[:, 1]] - P.mean(0), P[I[:, 2]] - P.mean(0))) > 0 else I[:, ::-1]


def boite(centre, dims, biseau=0.):
    """Pavé, arêtes abattues de `biseau`."""
    d = np.array(dims, "f8") / 2
    if not biseau:
        s = np.array([[i, j, k] for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)])
        q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        return s * d + centre, [t for a, b, c, e in q for t in ((a, b, c), (a, c, e))]
    P, I = [], []
    b = min(biseau, .45 * d.min() * 2)
    num = {}
    for axe in range(3):
        for s in np.ndindex(2, 2, 2):
            s = np.array(s) * 2 - 1
            r = s * (d - b)
            r[axe] = s[axe] * d[axe]
            num[axe, tuple(s)] = len(P)
            P.append(r)
    for axe in range(3):
        u, v = (axe + 1) % 3, (axe + 2) % 3
        for s in (-1, 1):
            def coin(a, b_):
                c = [0, 0, 0]
                c[axe], c[u], c[v] = s, a, b_
                return num[axe, tuple(c)]
            q = [coin(-1, -1), coin(1, -1), coin(1, 1), coin(-1, 1)][::s]
            I += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
            for t in (-1, 1):                          # arêtes parallèles à `axe`
                c1, c2 = [0, 0, 0], [0, 0, 0]
                c1[axe], c2[axe] = -1, 1
                c1[u] = c2[u] = s
                c1[v] = c2[v] = t
                q = [num[u, tuple(c1)], num[u, tuple(c2)], num[v, tuple(c2)], num[v, tuple(c1)]][::-s * t]
                I += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    for s in np.ndindex(2, 2, 2):
        s = tuple(np.array(s) * 2 - 1)
        I.append([num[0, s], num[1, s], num[2, s]][::int(np.prod(s))])
    return np.array(P) + centre, np.array(I)


def prisme(points, e0, e1, axe="z", biseau=0.):
    """Contour extrudé de e0 à e1 le long de `axe`. Contour donné en (x, y) pour z, (x, z) pour y, (z, y) pour x."""
    C = contour(points)
    C = C[np.linalg.norm(C - np.roll(C, 1, axis=0), axis=1) > 1e-5]
    if (np.roll(C[:, 0], 1) * C[:, 1] - C[:, 0] * np.roll(C[:, 1], 1)).sum() < 0:
        C = C[::-1]
    n = len(C)
    a, b = unite(C - np.roll(C, 1, axis=0)), unite(np.roll(C, -1, axis=0) - C)
    dehors = np.stack([a[:, 1] + b[:, 1], -a[:, 0] - b[:, 0]], 1)
    dedans = C - biseau * dehors * (2 / np.maximum((dehors ** 2).sum(1), .5))[:, None]
    s = np.sign(e1 - e0)
    niveaux = [(dedans, e0), (C, e0 + s * biseau), (C, e1 - s * biseau), (dedans, e1)] if biseau else [(C, e0), (C, e1)]
    iu, iv, iw = {"z": (0, 1, 2), "y": (0, 2, 1), "x": (2, 1, 0)}[axe]
    P = np.zeros((len(niveaux) * n, 3))
    for k, (c, w) in enumerate(niveaux):
        P[k * n:(k + 1) * n, iu], P[k * n:(k + 1) * n, iv], P[k * n:(k + 1) * n, iw] = c[:, 0], c[:, 1], w
    cap = mapbox_earcut.triangulate_float64(niveaux[0][0], np.array([n], "u4")).astype(int).reshape(-1, 3)
    return orienter(P, np.r_[bandes(len(niveaux), n), _sens(cap, C, False), _sens(cap, C, True) + (len(niveaux) - 1) * n])


def _sens(I, C, direct):
    a, b = C[I[:, 1]] - C[I[:, 0]], C[I[:, 2]] - C[I[:, 0]]
    return np.where(((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 0)[:, None] == direct, I, I[:, ::-1])


def bandes(n, m, ferme=False):
    """Triangles entre n anneaux fermés de m points."""
    i, j = [x.ravel() for x in np.meshgrid(np.arange(n if ferme else n - 1), np.arange(m), indexing="ij")]
    a, b, c, d = i * m + j, i * m + (j + 1) % m, (i + 1) % n * m + (j + 1) % m, (i + 1) % n * m + j
    return np.r_[np.stack([a, b, c], 1), np.stack([a, c, d], 1)]


def anneaux(A):
    """Volume tendu entre des anneaux (n x m x 3) ; chaque bout est cousu d'un bord à l'autre, le point j face au point m-1-j."""
    A = np.asarray(A, "f8")
    n, m = A.shape[:2]
    j = np.arange((m - 1) // 2)
    k = m - 1 - j
    bout = np.r_[np.stack([j, k, j + 1], 1), np.stack([j + 1, k, k - 1], 1)[: (m - 2) // 2]]
    return orienter(A.reshape(-1, 3), np.r_[bandes(n, m), bout, bout[:, ::-1] + (n - 1) * m])


def tour(profil, cotes=24, axe="y", centre=(0, 0, 0), ferme=False):
    """Volume de révolution : profil (rayon, position le long de l'axe) ; `ferme` : le profil est une boucle."""
    profil = np.array(profil, "f8")
    if not ferme:
        profil = np.r_[[[0, profil[0, 1]]], profil, [[0, profil[-1, 1]]]]
    a = np.arange(cotes) * 2 * np.pi / cotes
    P = np.stack([profil[:, :1] * np.cos(a), np.repeat(profil[:, 1:], cotes, 1), profil[:, :1] * np.sin(a)], -1).reshape(-1, 3)
    P = P[:, {"x": [1, 0, 2], "y": [0, 1, 2], "z": [0, 2, 1]}[axe]]
    P, I = orienter(P, bandes(len(profil), cotes, ferme))
    return P + centre, I


def barre(points, r, cotes=8):
    """Tube plein le long d'une ligne brisée ; `r` constant ou par point."""
    C = np.asarray(points, "f8")
    m = m74.Maillage()
    m74.tube(m, C, np.broadcast_to(np.asarray(r, "f8"), len(C)), cotes)
    return anneaux(m.P[0].reshape(len(C), cotes + 1, 3)[:, :-1])


def galet(centre, demi, rond=2.5, n=16):
    """Pavé très arrondi : `rond` 2 donne un ellipsoïde, plus grand se rapproche du pavé."""
    e = 2 / rond
    a, b = np.linspace(-np.pi / 2, np.pi / 2, n // 2 + 1), np.arange(n) * 2 * np.pi / n

    def p(x):
        return np.sign(x) * np.abs(x) ** e
    A = np.stack(np.broadcast_arrays(p(np.cos(a))[:, None] * p(np.cos(b)), p(np.sin(a))[:, None], p(np.cos(a))[:, None] * p(np.sin(b))), -1)
    return anneaux(A * np.array(demi) + centre)


def courbe(points, n=24):
    """Ligne souple passant par les points."""
    p = np.array(points, "f8")
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return PchipInterpolator(s, p)(np.linspace(0, s[-1], n))


def suite(points):
    """Fonction douce de y passant par des couples (y, valeur)."""
    p = np.array(sorted(points), "f8")
    f = PchipInterpolator(p[:, 0], p[:, 1])
    return lambda x: f(np.clip(x, p[0, 0], p[-1, 0]))


# ---------------------------------------------------------------- véhicules : la carrosserie
VOITURES = {}
VOITURES["citadine"] = dict(
    L=4.0, W=1.75, H=1.48, essieux=(1.17, -1.37), r=.315, pneu=.20, passage=.045, galbe=(.27, .15), pas=(.050, .036, .040),
    bas=[(-1.86, .23, .08), (-1.55, .185, .2), (1.6, .17, .2), (1.93, .21, .08), (2.0, .40, .15), (1.985, .58, .15), (1.90, .765, .13),
         (1.45, .915, .9), (.95, .985, .5), (.4, .955, .4), (-1.0, .975, .6), (-1.80, 1.0, .10), (-1.95, .90, .1), (-1.965, .66, .05),
         (-2.0, .585, .05), (-2.0, .36, .12)],
    haut=[(1.05, .70), (1.03, .95, .05), (.26, 1.415, .35), (-.25, 1.48, 1.6), (-1.15, 1.463, 1.5), (-1.74, 1.385, .05), (-1.92, .95, .05), (-1.88, .70)],
    flanc=[(.17, -.12), (.26, -.05), (.40, -.014), (.54, 0), (.66, -.010), (.80, -.003), (.90, -.024), (.97, -.065)],
    plan=[(-2.0, .075), (-1.4, .012), (0, 0), (1.2, .012), (2.0, .10)],
    pavillon=[(.90, .795), (1.0, .785), (1.25, .705), (1.48, .60)],
    ceinture=[(-1.6, 1.035), (1.0, .985)], vitres=(-1.42, .35, 1.2), montants=(-.24,), portes=(.80, -.24, -1.10), bas_porte=.27,
    capot=(1.80, .96, .70, .60), hayon=(.60, .60, 1.40), choc=.62,
    phare=[(.44, .635, .03), (.82, .61, .04), (1.0, .645, .02), (1.0, .85, .02), (.80, .85, .05), (.47, .735, .04)], phare_x=1.62,
    paraboles=((.695, .738, .062), (.565, .692, .038)), jour=((.50, .660), (.66, .645), (.80, .655)), clignotant=(.800, .035, .030), brouillard=(.69, .385, .040),
    plis=((.735, .865, .011), (.40, .43, .008)), trappe=(-1.50, .865), baguette=(.515, .022), stop_haut=1.352, antenne=(-1.35, 0.), essuie_ar=(1.115, .42),
    calandre=[(-.40, .62, .02), (.40, .62, .02), (.44, .70, .02), (-.44, .70, .02)], prise=[(-.60, .27, .05), (.60, .27, .05), (.52, .43, .05), (-.52, .43, .05)],
    feu=[(.56, .70, .03), (1.0, .68, .03), (1.0, .985, .03), (.64, .985, .05)], feu_x=-1.70, plaque=.70, jante="enjoliveur",
    feu_parts=(("y", .52, 1, "stop"), ("y", .27, .49, "recul"), ("y", 0, .24, "clignotant")))

VOITURES["berline"] = VOITURES["citadine"] | dict(
    L=4.65, W=1.82, H=1.45, essieux=(1.42, -1.31), r=.33, pneu=.215,
    bas=[(-2.2, .25, .1), (-1.7, .185, .2), (1.9, .17, .2), (2.25, .21, .08), (2.325, .38, .15), (2.31, .56, .15), (2.22, .735, .13), (1.75, .875, 1.),
         (1.12, .945, .5), (.5, .92, .4), (-1.2, .955, .6), (-1.75, 1.015, .5), (-2.24, 1.035, .06), (-2.295, .90, .08), (-2.29, .66, .05), (-2.325, .60, .05),
         (-2.325, .36, .12)],
    haut=[(1.18, .66), (1.15, .90, .05), (.30, 1.375, .5), (-.25, 1.45, 1.8), (-.95, 1.415, 1.6), (-1.86, 1.0, .3), (-1.9, .66)],
    plan=[(-2.325, .085), (-1.4, .012), (0, 0), (1.4, .012), (2.325, .10)],
    pavillon=[(.86, .835), (.96, .825), (1.2, .745), (1.45, .63)],
    ceinture=[(-1.6, 1.01), (1.1, .955)], vitres=(-1.40, .9, 1.3), montants=(-.22,), portes=(.93, -.22, -1.10), bas_porte=.27,
    capot=(2.10, 1.06, .72, .64), hayon=(.62, .66, .99), hayon_haut=1., malle=(.68, -2.27, -1.83), choc=.60, lunette=.06, bandeau=.155, montant_a=.08,
    phare=[(.48, .605, .02), (.84, .585, .04), (1.0, .625, .02), (1.0, .795, .02), (.80, .80, .05), (.51, .70, .03)], phare_x=1.88,
    paraboles=((.735, .695, .054), (.612, .662, .034)), jour=((.545, .628), (.69, .614), (.82, .625)), clignotant=(.75, .030, .022), brouillard=(.72, .325, .038),
    plis=((.70, .865, .012), (.36, .39, .009)), trappe=(-1.66, .84), baguette=None, stop_haut=None, antenne=(-.98, 0.), essuie_ar=None, jante="fines",
    calandre=[(-.43, .50, .03), (.43, .50, .03), (.47, .69, .03), (-.47, .69, .03)], prise=[(-.66, .25, .04), (.66, .25, .04), (.58, .37, .04), (-.58, .37, .04)],
    feu=[(.46, .755, .02), (1.0, .71, .02), (1.0, .925, .02), (.50, .915, .03)], feu_x=-1.98, plaque=.78, plaque_av=.43,
    feu_parts=(("a", .48, 1, "stop"), ("a", .25, .45, "clignotant"), ("a", 0, .22, "recul")))
VOITURES["suv"] = VOITURES["citadine"] | dict(
    L=4.5, W=1.85, H=1.70, essieux=(1.33, -1.33), r=.36, pneu=.235, passage=.055, bouclier=True, galbe=(.26, .15),
    bas=[(-2.12, .33, .1), (-1.7, .25, .2), (1.8, .23, .2), (2.17, .29, .1), (2.25, .48, .15), (2.235, .72, .15), (2.16, .96, .12), (1.6, 1.075, 1.),
         (1.12, 1.115, .4), (.6, 1.07, .4), (-1.0, 1.09, .6), (-2.04, 1.13, .1), (-2.20, 1.0, .1), (-2.215, .76, .05), (-2.25, .69, .05), (-2.25, .46, .12)],
    haut=[(1.26, .8), (1.23, 1.07, .05), (.46, 1.60, .35), (-.15, 1.665, 1.8), (-1.3, 1.645, 1.6), (-1.99, 1.555, .05), (-2.17, 1.07, .05), (-2.12, .8)],
    flanc=[(.23, -.11), (.33, -.05), (.50, -.014), (.66, 0), (.80, -.012), (.94, -.004), (1.03, -.022), (1.10, -.06)],
    plan=[(-2.25, .07), (-1.4, .012), (0, 0), (1.3, .012), (2.25, .09)],
    pavillon=[(1.0, .85), (1.12, .84), (1.4, .755), (1.67, .665)],
    ceinture=[(-1.8, 1.165), (1.1, 1.115)], vitres=(-1.72, .35, 1.4), montants=(-.22, -1.13), portes=(.92, -.22, -1.13), bas_porte=.40, bandeau_av=.15,
    capot=(2.02, 1.08, .76, .68), capot_y=.90, hayon=(.66, .72, 1.58), choc=.72, lunette=.06, bandeau=.20,
    phare=[(.50, .785, .02), (.84, .765, .04), (1.0, .80, .02), (1.0, .975, .02), (.80, .98, .05), (.53, .90, .03)], phare_x=1.84,
    paraboles=((.745, .872, .056), (.618, .842, .036)), jour=((.56, .806), (.70, .792), (.84, .803)), clignotant=(.925, .030, .024), brouillard=(.745, .47, .044),
    plis=((.885, 1.00, .012), (.52, .54, .010)), trappe=(-1.62, 1.0), baguette=None, stop_haut=1.535, antenne=(-1.62, 0.), essuie_ar=(1.265, .45), jante="larges", pare_chocs=(.50, .56),
    calandre=[(-.45, .70, .03), (.45, .70, .03), (.49, .90, .03), (-.49, .90, .03)], prise=[(-.66, .33, .05), (.66, .33, .05), (.58, .50, .05), (-.58, .50, .05)],
    feu=[(.60, .80, .03), (1.0, .78, .03), (1.0, 1.115, .03), (.69, 1.115, .05)], feu_x=-1.92, plaque=.82, plaque_av=.60, barres=1.69,
    feu_parts=(("y", .50, 1, "stop"), ("y", .27, .47, "recul"), ("y", 0, .24, "clignotant")))
VOITURES["pickup"] = VOITURES["suv"] | dict(
    L=5.3, W=1.87, H=1.82, essieux=(1.72, -1.38), r=.39, pneu=.255, passage=.065, galbe=(.24, .05), arete=.055, pas=(.063, .045, .051),
    bas=[(-2.60, .52, .05), (-2.2, .43, .1), (2.2, .37, .2), (2.55, .41, .1), (2.65, .58, .12), (2.635, .82, .12), (2.59, 1.045, .10), (2.42, 1.135, .15),
         (1.75, 1.19, 1.), (1.24, 1.215, .4), (.9, 1.165, .3), (-.9, 1.175, .3), (-2.59, 1.205, .04), (-2.62, 1.12, .03), (-2.62, .75, .03), (-2.65, .70, .03),
         (-2.65, .56, .04)],
    haut=[(1.36, .9), (1.33, 1.16, .05), (.64, 1.755, .32), (.2, 1.82, 1.5), (-.55, 1.80, 1.2), (-.86, 1.70, .10), (-.985, 1.14, .05), (-.96, .9)],
    flanc=[(.37, -.11), (.48, -.045), (.62, -.012), (.78, 0), (.95, -.012), (1.08, -.006), (1.15, -.022), (1.21, -.05)],
    plan=[(-2.65, .02), (-1.4, 0), (0, 0), (1.7, .006), (2.65, .09)],
    pavillon=[(1.10, .855), (1.2, .845), (1.45, .765), (1.82, .645)],
    ceinture=[(-1., 1.235), (1.2, 1.205)], vitres=(-.80, .10, 1.6), montants=(.14,), portes=(1.10, .14, -.895), bas_porte=.52, base_av=.035, bandeau_av=.12, porte_arriere=False,
    capot=(2.38, 1.17, .80, .72), capot_y=1.02, hayon=(.80, .73, 1.3), hayon_haut=1., hayon_x=-2.3, choc=.80, lunette=.03, bandeau=.17, montant_a=.09,
    phare=[(.58, .845, .03), (1.0, .865, .02), (1.0, 1.05, .02), (.60, 1.05, .04)], phare_x=2.27, phare_fond=.045,
    paraboles=((.765, .950, .064), (.652, .945, .036)), jour=None, clignotant=(.955, .022, .062), brouillard=(.735, .575, .042),
    plis=((.985, 1.03, .010), (.62, .62, .007)), trappe=(-2.13, 1.0), baguette=(.70, .024), stop_haut=1.645, antenne=(1.22, -.74), essuie_ar=None, bavettes=True, rouille=.75,
    catadioptre=(.70, .63), pare_chocs=(.545, .50),
    calandre=[(-.53, .80, .03), (.53, .80, .03), (.55, 1.03, .03), (-.55, 1.03, .03)], prise=[(-.62, .47, .05), (.62, .47, .05), (.54, .66, .05), (-.54, .66, .05)],
    feu=[(.80, .78, .02), (1.0, .78, .02), (1.0, 1.10, .02), (.80, 1.10, .02)], feu_x=-2.50, plaque=.64, plaque_av=.72, poignee=1.09, benne=(-2.55, -1.04, .775, .74),
    feu_parts=(("y", .36, .68, "stop"), ("y", .71, 1, "clignotant"), ("y", 0, .33, "recul")), jante="six", barres=None)
VOITURES["fourgon"] = VOITURES["citadine"] | dict(
    L=5.3, W=2.0, H=2.3, essieux=(1.70, -1.60), r=.345, pneu=.215, passage=.05, galbe=(.26, .05), pare_brise=.17, pas=(.060, .049, .054), bombe=.05,
    bas=[(-2.60, .36, .06), (-2.2, .27, .1), (2.1, .24, .2), (2.52, .28, .08), (2.65, .48, .14), (2.64, .76, .12), (2.55, 1.02, .14), (2.10, 1.19, .6),
         (1.85, 1.23, .3), (1.3, 1.19, .3), (-2.57, 1.19, .05), (-2.61, 1.1, .05), (-2.61, .62, .03), (-2.65, .58, .03), (-2.65, .40, .06)],
    haut=[(2.10, .9), (2.07, 1.17, .05), (1.30, 2.10, .4), (.70, 2.295, .9), (-2.30, 2.30, .4), (-2.57, 2.22, .10), (-2.615, 1.1, .05), (-2.6, .9)],
    flanc=[(.24, -.10), (.36, -.03), (.52, -.004), (.70, 0), (.90, -.010), (1.05, -.004), (1.16, -.018), (1.24, -.04)],
    plan=[(-2.65, .01), (-1.4, 0), (0, 0), (1.7, .01), (2.65, .11)],
    pavillon=[(1.05, .955), (1.2, .955), (1.7, .915), (2.1, .86), (2.3, .80)],
    ceinture=[(-2.6, 1.30), (1.9, 1.27)], vitres=(.58, .0, 1.80), montants=(), portes=(1.55, .47), bas_porte=.38, porte_arriere=False, bandeau=.17, bandeau_av=.27,
    capot=(2.44, 2.02, .82, .78), capot_y=.98, hayon=(.86, .66, 2.12), hayon_haut=.93, hayon_x=-2.3, choc=.64, tole=(1, 0, 1, 0, 1), montant_a=.07,
    phare=[(.60, .79, .03), (1.0, .80, .03), (1.0, 1.07, .03), (.74, 1.03, .05)], phare_x=2.18,
    paraboles=((.795, .910, .064), (.683, .858, .036)), jour=None, clignotant=(1.0, .030, .032), brouillard=(.78, .43, .042),
    plis=(), trappe=None, baguette=(.60, .040), stop_haut=2.185, antenne=(1.05, 0.), essuie_ar=None, catadioptre=(.80, .50), pare_chocs=(.635, .635),
    calandre=[(-.52, .72, .03), (.52, .72, .03), (.56, .86, .03), (-.56, .86, .03)], prise=[(-.68, .34, .05), (.68, .34, .05), (.60, .52, .05), (-.60, .52, .05)],
    feu=[(.84, .80, .02), (1.1, .80, .02), (1.1, 1.30, .02), (.84, 1.30, .02)], feu_x=-2.50, plaque=.80, plaque_av=.60, poignee=1.12, jante="tole",
    feu_parts=(("y", .54, 1, "stop"), ("y", .29, .51, "clignotant"), ("y", 0, .26, "recul")), retro=(1.58, 1.42), retro_taille=1.35)

# Trois silhouettes de plus, courantes sur les vues de rue libres : le petit SUV, le pick-up double cabine récent, la fourgonnette
VOITURES["suv_petit"] = VOITURES["suv"] | dict(
    L=4.2, W=1.80, H=1.60, essieux=(1.28, -1.28), r=.345, pneu=.225,
    bas=[(-1.98, .32, .1), (-1.6, .25, .2), (1.7, .23, .2), (2.03, .28, .1), (2.10, .47, .15), (2.085, .72, .15), (2.01, .945, .10), (1.50, 1.045, 1.),
         (1.06, 1.085, .4), (.55, 1.05, .4), (-1.0, 1.085, .6), (-1.90, 1.12, .1), (-2.06, 1.0, .08), (-2.07, .74, .05), (-2.10, .67, .05), (-2.10, .45, .12)],
    haut=[(1.16, .8), (1.13, 1.04, .05), (.38, 1.525, .35), (-.15, 1.60, 1.6), (-1.05, 1.56, 1.6), (-1.72, 1.445, .08), (-2.03, 1.06, .06), (-1.98, .8)],
    plan=[(-2.1, .075), (-1.3, .010), (0, .004), (1.25, .008), (2.1, .09)],
    pavillon=[(1.0, .825), (1.10, .815), (1.35, .735), (1.60, .63)],
    ceinture=[(-1.7, 1.20), (-.6, 1.115), (1.0, 1.085)], vitres=(-1.32, 1.0, 1.3), montants=(-.20,), portes=(.84, -.20, -1.02), bas_porte=.42,
    capot=(1.87, 1.0, .74, .66), capot_y=.86, hayon=(.62, .70, 1.46), hayon_x=-1.5, choc=.70, lunette=.0, bandeau=.20,
    phare=[(.47, .795, .02), (.80, .765, .04), (1.0, .80, .03), (1.0, .955, .03), (.80, .955, .04), (.52, .885, .03)], phare_x=1.70,
    paraboles=((.715, .850, .048), (.600, .838, .034)), jour=((.55, .882), (.68, .915), (.80, .938)), clignotant=(.82, .028, .018), brouillard=(.72, .47, .044),
    calandre=[(-.41, .66, .03), (.41, .66, .03), (.45, .84, .04), (-.45, .84, .04)], prise=[(-.58, .34, .04), (.58, .34, .04), (.64, .52, .05), (-.64, .52, .05)],
    feu=[(.47, .925, .03), (1.0, .885, .03), (1.0, 1.075, .03), (.53, 1.065, .04)], feu_x=-1.72, plaque=.80, plaque_av=.60, barres=1.59, barres_x=(.25, -1.35),
    feu_parts=(("a", .50, 1, "stop"), ("a", .26, .47, "clignotant"), ("a", 0, .23, "recul")),
    plis=((.80, .99, .013), (.52, .56, .010)), trappe=(-1.50, .93), stop_haut=1.445, antenne=(-1.20, 0.), essuie_ar=(1.20, .40), jante="doubles", pare_chocs=(.56, .62))
VOITURES["pickup_recent"] = VOITURES["pickup"] | dict(
    L=5.35, W=1.92, H=1.84, essieux=(1.74, -1.45), r=.40, pneu=.265, passage=.07, bouclier=True, arete=.05,
    bas=[(-2.625, .54, .05), (-2.2, .45, .1), (2.25, .39, .2), (2.58, .44, .08), (2.675, .60, .10), (2.665, .90, .10), (2.64, 1.115, .07), (2.50, 1.19, .12),
         (1.80, 1.245, 1.), (1.26, 1.265, .4), (.9, 1.225, .3), (-.95, 1.235, .3), (-2.61, 1.27, .04), (-2.645, 1.18, .03), (-2.64, .77, .03), (-2.675, .72, .03),
         (-2.675, .58, .04)],
    haut=[(1.40, .9), (1.37, 1.21, .05), (.66, 1.775, .30), (.2, 1.84, 1.5), (-.60, 1.81, 1.2), (-.95, 1.70, .10), (-1.06, 1.19, .05), (-1.03, .9)],
    flanc=[(.39, -.10), (.50, -.04), (.64, -.010), (.80, 0), (.98, -.010), (1.12, -.004), (1.20, -.018), (1.27, -.045)],
    plan=[(-2.675, .015), (-1.4, 0), (0, .004), (1.8, .004), (2.675, .065)],
    pavillon=[(1.12, .88), (1.22, .87), (1.5, .785), (1.84, .665)],
    ceinture=[(-1.1, 1.305), (1.2, 1.255)], vitres=(-.88, .10, 1.6), montants=(.12,), portes=(1.12, .12, -.96), bas_porte=.54,
    capot=(2.46, 1.21, .80, .73), capot_y=1.10, hayon=(.82, .75, 1.2), choc=.70,
    phare=[(.62, .925, .02), (1.0, .895, .02), (1.0, 1.085, .03), (.62, 1.095, .02)], phare_x=2.27,
    paraboles=((.815, 1.005, .050), (.710, 1.010, .044)), jour=((.645, 1.065), (.640, .960), (.70, .945), (.84, .935)), clignotant=(1.0, .016, .050), brouillard=(.80, .60, .042),
    calandre=[(-.56, .73, .04), (.56, .73, .04), (.585, 1.10, .05), (-.585, 1.10, .05)], prise=[(-.68, .47, .04), (.68, .47, .04), (.62, .62, .04), (-.62, .62, .04)],
    feu=[(.80, .80, .02), (1.1, .80, .02), (1.1, 1.17, .02), (.80, 1.17, .02)], feu_x=-2.52, plaque=.66, plaque_av=.66, poignee=1.14, benne=(-2.575, -1.11, .79, 1.232),
    feu_parts=(("y", .50, 1, "stop"), ("y", .28, .47, "clignotant"), ("y", 0, .25, "recul")),
    plis=((1.03, 1.06, .012), (.66, .66, .010)), trappe=(-2.17, 1.04), baguette=None, stop_haut=1.655, antenne=(.0, 0.), rouille=0., arceau=False, dx=-.065, dy=.05, jante="larges", pare_chocs=(.64, .50))
VOITURES["fourgonnette"] = VOITURES["fourgon"] | dict(
    L=4.4, W=1.83, H=1.83, essieux=(1.42, -1.30), r=.325, pneu=.205, galbe=(.25, .06), pare_brise=.15, pas=(.055, .043, .047), bombe=.04,
    bas=[(-2.15, .33, .06), (-1.8, .25, .1), (1.75, .21, .2), (2.10, .25, .08), (2.20, .44, .14), (2.185, .68, .12), (2.11, .92, .13), (1.62, 1.06, .7),
         (1.25, 1.11, .4), (.8, 1.07, .3), (-2.12, 1.08, .05), (-2.16, 1.0, .05), (-2.165, .58, .03), (-2.20, .54, .03), (-2.20, .37, .06)],
    haut=[(1.50, .8), (1.47, 1.05, .05), (.72, 1.70, .40), (.15, 1.825, 1.0), (-1.75, 1.83, .5), (-2.08, 1.74, .10), (-2.165, 1.0, .05), (-2.15, .8)],
    flanc=[(.21, -.11), (.32, -.04), (.46, -.008), (.62, 0), (.80, -.010), (.93, -.003), (1.02, -.018), (1.10, -.045)],
    plan=[(-2.2, .02), (-1.4, 0), (0, 0), (1.4, .010), (2.2, .10)],
    pavillon=[(.95, .865), (1.08, .86), (1.45, .80), (1.83, .70)],
    ceinture=[(-2.1, 1.14), (1.4, 1.08)], vitres=(.02, .0, 1.50), portes=(1.10, .02), bas_porte=.34, bandeau=.15, bandeau_av=.19,
    capot=(2.03, 1.38, .76, .72), capot_y=.86, hayon=(.76, .62, 1.68), hayon_haut=.90, hayon_x=-1.9, choc=.60, tole=(.72, -.34, .79, .02, .88),
    phare=[(.54, .715, .03), (.86, .695, .03), (1.1, .735, .03), (1.1, .965, .03), (.68, .925, .06)], phare_x=1.78,
    paraboles=((.755, .825, .058), (.640, .775, .034)), clignotant=(.895, .026, .026), brouillard=(.71, .385, .040),
    calandre=[(-.46, .64, .03), (.46, .64, .03), (.50, .77, .03), (-.50, .77, .03)], prise=[(-.60, .30, .05), (.60, .30, .05), (.52, .46, .05), (-.52, .46, .05)],
    feu=[(.77, .72, .02), (1.1, .72, .02), (1.1, 1.18, .02), (.77, 1.18, .02)], feu_x=-2.05, plaque=.74, plaque_av=.545, poignee=1.0, jante="enjoliveur",
    baguette=(.52, .034), stop_haut=1.735, antenne=(.45, 0.), catadioptre=(.70, .45), retro=(1.14, 1.20), retro_taille=1.12, pare_chocs=(.595, .595))


def carrosserie(v):
    """Volume implicite : profil de caisse et pavillon vus de côté, largeurs vues de face et de dessus, arêtes arrondies."""
    bas, haut = champ(v["bas"]), champ(v["haut"])
    flanc, plan, pavillon = suite(v["flanc"]), suite(v["plan"]), suite(v["pavillon"])
    L, W = v["L"], v["W"]
    galbe_av, galbe_ar = v["galbe"]
    passage = v["r"] + v["passage"]

    def largeur(x, y):
        d = np.min([np.hypot(x - e, y - v["r"]) for e in v["essieux"]], axis=0)
        aile = v.get("aile", .016) * np.exp(-((d - passage - .02) / .07) ** 2)
        pli = 0.
        for av, ar, creux in v.get("plis", ()):        # arête vive le long du flanc : hauteur à l'avant et à l'arrière, retrait au-dessus
            h = y - av + (av - ar) * (.5 - x / L)
            pli = pli + creux * np.where(h > 0, 1 - np.exp(-np.maximum(h, 0) / .035), .5 - .5 * np.exp(np.minimum(h, 0) / .09))
        return W / 2 - .016 + flanc(y) - plan(x) + aile - pli

    def profils(P):
        x, y, a = P[:, 0], P[:, 1], np.abs(P[:, 2])
        q = a / (W / 2)
        xb = x + galbe_av * q ** 3 * rampe(x, .5, L / 2) - galbe_ar * q ** 3 * rampe(-x, .7, L / 2)
        yb = y + v.get("bombe", .05) * q ** 2 * rampe(y, .5 * v["H"], .6 * v["H"])
        xh = x + v.get("pare_brise", .13) * q ** 2 * rampe(x, -.6, .4) - .07 * q ** 2 * rampe(-x, .8, 1.8)
        return bas(xb, yb), a - largeur(x, y), haut(xh, y + .035 * q ** 2), a - pavillon(y)

    def volume(P):
        b, cb, h, ch = profils(P)
        return fondre(arrondi(v.get("arete", .075), b, cb), arrondi(.085, h, ch * .95), .035)

    return volume, profils


def cote(volume, x, y, cap=1.):
    """|z| du flanc à la verticale et à la longueur données."""
    z = np.linspace(cap * 1.3, .2, 400)
    d = volume(np.stack([np.full(400, x), np.full(400, y), z], 1))
    return float(z[np.argmax(d < 0)])


def devant(volume, y, z, sens=1, loin=6.2):
    """x de la face avant (ou arrière) à cette hauteur et cet écart."""
    x = np.linspace(loin, .1, 4000) * sens
    d = volume(np.stack([x, np.full(4000, y), np.full(4000, z)], 1))
    return float(x[np.argmax(d < 0)])


def haut_a(volume, x, z):
    y = np.linspace(3.6, .3, 1600)
    d = volume(np.stack([np.full(1600, x), y, np.full(1600, z)], 1))
    return float(y[np.argmax(d < 0)])


def x_sup(a):
    return lambda P: a - P[:, 0]


def x_inf(a):
    return lambda P: P[:, 0] - a


def y_sup(a):
    return lambda P: a - P[:, 1]


def y_inf(a):
    return lambda P: P[:, 1] - a


def z_sup(a):
    return lambda P: a - np.abs(P[:, 2])


def z_inf(a):
    return lambda P: np.abs(P[:, 2]) - a


def cercle(x, y, r):
    return lambda P: np.hypot(P[:, 0] - x, P[:, 1] - y) - r


def plan_a(axe, valeur):
    """Forme de zone : tout se projette sur un plan (fond de passage de roue, de benne, de cockpit)."""
    def f(P, N):
        Q = P.copy()
        Q[:, axe] = valeur if np.ndim(valeur) == 0 else np.sign(P[:, axe]) * valeur[0]
        return Q
    return f


# Branches des jantes : nombre, écarts de part et d'autre du rayon, demi-largeurs au moyeu, au milieu et au bord (en rayons de jante)
RAYONS = {"doubles": (5, (-.17, .17), (.050, .042, .055)), "larges": (5, (0,), (.150, .095, .150)), "six": (6, (0,), (.125, .085, .165)), "fines": (9, (0,), (.052, .040, .062))}


def roue(o, x, z, r, large, jante="doubles", s=None, jumelee=False):
    """Pneu, jante et disque. `z` : milieu du pneu ; la face visible regarde vers l'extérieur."""
    s = s or np.sign(z)
    rj, w = r * (.70 if jante in RAYONS else .68 if jante == "enjoliveur" else .62), large / 2
    c = (x, r, z)
    flanc = [(rj - .004, .72 * w), (rj + .010, .90 * w), (rj + .3 * (r - rj), 1.0 * w), (rj + .65 * (r - rj), 1.0 * w), (r * .975, .88 * w), (r - .003, .74 * w)]
    demi = flanc + [(r, .40 * w), (r - .008, .36 * w), (r - .008, .26 * w), (r, .22 * w)]
    pneu = demi + [(a, -b) for a, b in demi[::-1]]
    o.ajouter("Sombre", PNEU, *tour(pneu, 28, "z", c, ferme=True), lisse=35)

    def t(profil, cotes=24):
        return tour([(a, s * b) for a, b in profil], cotes, "z", c)
    couronne = [(rj + .004, .74 * w), (rj - .002, .90 * w), (rj - .014, .90 * w), (rj - .022, .80 * w), (rj - .030, .30 * w), (rj - .030, -.72 * w), (rj + .004, -.72 * w)]
    o.ajouter("Metal", ALU, *tour([(a, s * b) for a, b in couronne], 32, "z", c, ferme=True))
    if jante in RAYONS:
        nombre, ecarts, demis = RAYONS[jante]
        o.ajouter("Sombre", JOINT, *t([(rj - .02, -.2 * w), (rj - .02, .02 * w)]))
        o.ajouter("Metal", ACIER, *t([(.66 * rj, .02 * w), (.66 * rj, .16 * w), (.36 * rj, .17 * w), (.34 * rj, .34 * w)]))
        o.ajouter("Metal", ALU, *t([(.24 * rj, .35 * w), (.24 * rj, .70 * w), (.20 * rj, .76 * w), (.13 * rj, .74 * w), (.12 * rj, .80 * w), (.05 * rj, .82 * w)], 24))
        for i in range(nombre):
            for e in ecarts:
                a = i * 2 * np.pi / nombre + np.pi / 2
                d, l = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
                A = []
                for q, demi_l, avant, dos in zip((.18, .55, .985), demis, (.72, .76, .86), (.40, .46, .55)):
                    m = d * q * rj + l * e * rj * (.45 + .9 * q)
                    A.append([[*(m + l * k * rj), s * f * w] for k, f in ((-demi_l, dos), (-demi_l, avant - .06), (-demi_l * .55, avant),
                                                                          (demi_l * .55, avant), (demi_l, avant - .06), (demi_l, dos))])
                P, I = anneaux(A)
                o.ajouter("Metal", ALU, P + c, I, lisse=30)
            a += np.pi / nombre
            o.ajouter("Metal", ACIER, *tour([(.026 * rj, s * .60 * w), (.026 * rj, s * .79 * w)], 6, "z",
                                            np.array(c) + [np.cos(a) * .165 * rj, np.sin(a) * .165 * rj, 0]))
    elif jante == "enjoliveur":                        # enjoliveur de plastique gris, sept ouvertures allongées
        gris = tuple(np.array(ALU) * .55)
        o.ajouter("Clair", gris, *t([(rj - .02, .45 * w), (.93 * rj, .80 * w), (.75 * rj, .88 * w), (.45 * rj, .80 * w), (.24 * rj, .74 * w), (.20 * rj, .82 * w), (.05 * rj, .84 * w)], 36))
        for i in range(7):
            a = i * 2 * np.pi / 7
            d, l = np.array([np.cos(a), np.sin(a), 0]), np.array([-np.sin(a), np.cos(a), 0])
            A = [[np.array(c) + d * q * rj + l * k * demi_l * rj + [0, 0, s * h * w] for k, h in ((-1, .5), (-1, f), (1, f), (1, .5))]
                 for q, demi_l, f in ((.42, .060, .815), (.60, .125, .860), (.82, .165, .872), (.90, .130, .845))]
            o.ajouter("Sombre", JOINT, *anneaux(A), lisse=30)
    else:                                              # jante en tôle : voile bombé, trous d'aération, écrous
        b = .15 if jumelee else .55
        voile = [(rj - .025, (b - .25) * w), (.80 * rj, b * w), (.55 * rj, (b + .12) * w), (.42 * rj, (b - .02) * w), (.30 * rj, (b - .02) * w), (.27 * rj, (b + .22) * w),
                 (.14 * rj, (b + .30) * w)]
        o.ajouter("Metal", tuple(np.array(ALU) * .85), *t([(rj - .025, (b - .5) * w)] + voile))
        for i in range(10 if jumelee else 8):
            a = i * 2 * np.pi / (10 if jumelee else 8)
            p = np.array(c) + [np.cos(a) * .72 * rj, np.sin(a) * .72 * rj, 0]
            o.ajouter("Sombre", JOINT, *tour([(.085 * rj, s * (b - .2) * w), (.085 * rj, s * (b + .075) * w)], 12, "z", p))
            p = np.array(c) + [np.cos(a + .3) * .355 * rj, np.sin(a + .3) * .355 * rj, 0]
            o.ajouter("Metal", CHROME, *tour([(.032 * rj, s * (b - .1) * w), (.032 * rj, s * (b + .07) * w)], 6, "z", p))


def retroviseur(o, x, y, z, s, taille=1.):
    """Coque peinte, miroir vers l'arrière, pied noir."""
    c = np.array([x, y, s * (z + .115 * taille)])
    o.ajouter("Peinture", PLEIN, *galet(c, np.array([.062, .072, .105]) * taille, 3.2, 20))
    o.ajouter("Sombre", PLASTIQUE, *galet(c - np.array([-.002, .034, 0]) * taille, np.array([.063, .042, .103]) * taille, 3.2, 16))
    o.ajouter("Clair", CLIGNOTANT, *galet(c + np.array([.050, -.002, s * .055]) * taille, np.array([.014, .007, .042]) * taille, 2.6, 10))
    o.ajouter("Sombre", PLASTIQUE, *boite(c - [.052 * taille, 0, 0], np.array([.03, .105, .165]) * taille, .012))
    o.ajouter("Metal", (.35, .37, .40), *boite(c - [.066 * taille, 0, 0], np.array([.008, .088, .148]) * taille, .003))
    o.ajouter("Sombre", PLASTIQUE, *barre([[x + .02, y - .06 * taille, s * (z - .06)], [x + .01, y - .045 * taille, s * (z + .08 * taille)]], .022, 8))


def passages(peau, v):
    """Quatre passages de roue creusés, avec leur ourlet."""
    fond = v["W"] / 2 - v["pneu"] - .14
    R = v["r"] + v["passage"]
    for e in v["essieux"]:
        if v.get("bouclier"):                          # élargisseurs d'aile noirs
            peau.zone(cercle(e, v["r"], R + .065), z_sup(fond), couleur=PLASTIQUE, creux=-.012, paroi=("Sombre", PLASTIQUE))
        else:
            peau.zone(cercle(e, v["r"], R + .022), z_sup(fond), mat="Peinture", couleur=PLEIN, creux=-.006, paroi=("Peinture", PLEIN))
        peau.zone(cercle(e, v["r"], R), z_sup(fond), couleur=JOINT, forme=plan_a(2, [fond]), paroi=("Sombre", PNEU))


def optique(peau, *f, couleur, marge=.016, creux=.006, sur=(0,), fond=("Metal", CHROME)):
    """Bloc optique en creux : entourage sombre, réflecteur, partie lumineuse. La première f est la distance au contour."""
    a = peau.zone(*f, couleur=JOINT, creux=creux, sur=sur)
    b = peau.zone(lambda P: f[0](P) + .008, *[lambda P, g=g: g(P) + .008 for g in f[1:]], mat=fond[0], couleur=fond[1], creux=creux, sur=(a,))
    return peau.zone(lambda P: f[0](P) + marge, *[lambda P, g=g: g(P) + marge for g in f[1:]], mat="Lampe", couleur=couleur, creux=creux + .004, sur=(b,))


def parabole(o, volume, z, y, r, sens=1, recul=.008, ampoule=.42, couleur=PHARE):
    """Réflecteur chromé et son ampoule, juste sous le galbe de la carrosserie. Les deux côtés."""
    a = np.linspace(0, 2 * np.pi, 9)[:-1]
    x = [abs(devant(volume, y + r * np.sin(k), abs(z + r * np.cos(k)), sens)) for k in a]
    x = .7 * min(x) + .3 * np.mean(x) - recul
    for s in (-1, 1):
        o.ajouter("Metal", CHROME, *tour([(q * r, sens * (x + d * r)) for q, d in ((1, -.95), (1, 0), (.92, 0), (.80, -.36), (.52, -.66), (.10, -.80))], 22, "x", (0, y, s * z)), lisse=50)
        if ampoule:
            o.ajouter("Lampe", couleur, *galet((sens * (x - .52 * r), y, s * z), np.array([.55, 1, 1]) * ampoule * r, 2, 14))


def phares(o, peau, volume, v, sur=(0,)):
    """Boîtier sombre creusé dans l'aile, réflecteurs, feu de jour, clignotant. Pas de glace : Nanite ne rend pas la transparence."""
    d = dans(v["phare"], "a", "y")
    n = peau.zone(d, x_sup(v["phare_x"]), couleur=JOINT, creux=.004, sur=sur)
    k = v.get("phare_fond", .040)                      # le fond, brillant, est dans l'emplacement Lampe : il garde l'éclat d'une glace
    peau.zone(lambda P: d(P) + .008, x_sup(v["phare_x"] + .008), mat="Lampe", couleur=(.21, .215, .225), forme=lambda P, N: P - N * k - [.6 * k, 0, 0], paroi=("Metal", ALU), sur=(n,))
    for z, y, r in v["paraboles"]:
        parabole(o, volume, z, y, r)
    for s in (-1, 1):
        if v.get("jour"):
            q = courbe([(z, y) for z, y in v["jour"]], 14)
            q = [(x, y, s * z) for z, y in q for x in [devant(volume, y, z) - .010] if x > v["phare_x"] + .03]
            o.ajouter("Lampe", PHARE, *barre(q, .0075, 6))
        if v.get("clignotant"):
            y, dz, dy = v["clignotant"]                # au coin extérieur du boîtier
            q = np.array([(0, b, a) for a in np.linspace(.3, v["W"] / 2, 60) for b in np.linspace(y - .08, y + .08, 9)])
            q = q[d(q) < -max(dy, dz) - .004]
            q = q[[v["phare_x"] + .03 + dz < devant(volume, b, a) < v["L"] / 2 + .05 for _, b, a in q]]
            _, y, z = q[np.argmax(q[:, 2] - .3 * np.abs(q[:, 1] - y))]
            o.ajouter("Clair", CLIGNOTANT, *galet((min(devant(volume, y, z + e * dz) for e in (-1, 0, 1)) - .024, y, s * z), (.014, .8 * dy, .8 * dz), 3, 12))
    if v.get("brouillard"):                              # antibrouillard au fond d'une niche ronde
        z, y, r = v["brouillard"]
        c = lambda P: np.hypot(np.abs(P[:, 2]) - z, P[:, 1] - y) - 1.45 * r
        peau.zone(c, x_sup(v["essieux"][0] + v["r"]), couleur=PLASTIQUE, forme=lambda P, N: P - N * .012 - [.018, 0, 0], paroi=("Sombre", PLASTIQUE))
        parabole(o, volume, z, y, r, recul=.004, ampoule=.40, couleur=RECUL)


def feux(peau, v):
    """Feu arrière : fond rouge sombre, puis ses compartiments en léger relief. `feu_parts` : axe, début et fin en parts du bloc, genre."""
    c = np.array([p[:2] for p in v["feu"]])
    d, arriere = dans(v["feu"], "a", "y"), x_inf(v["feu_x"])
    n = peau.zone(d, arriere, couleur=JOINT, creux=.004)
    r = peau.zone(lambda P: d(P) + .005, lambda P: arriere(P) + .005, mat="Lampe", couleur=(.20, .005, .003), creux=.001, sur=(n,), paroi=("Lampe", (.20, .005, .003)))
    mini, maxi = c.min(0), np.minimum(c.max(0), [v["W"] / 2, 9])
    for axe, a, b, genre in v["feu_parts"]:
        k = "ay".index(axe)
        lire = (lambda P: np.abs(P[:, 2])) if k == 0 else (lambda P: P[:, 1])
        a, b = mini[k] + a * (maxi[k] - mini[k]), mini[k] + b * (maxi[k] - mini[k])
        mat, couleur = {"stop": ("Lampe", FEU), "recul": ("Clair", RECUL), "clignotant": ("Clair", CLIGNOTANT)}[genre]
        peau.zone(lambda P: d(P) + .013, lambda P: a - lire(P), lambda P: lire(P) - b, lambda P: arriere(P) + .013, mat=mat, couleur=couleur, creux=.005, sur=(r,),
                  paroi=("Lampe", (.20, .005, .003)))


def sur_face(volume, y, z, dims, sens=1, sortie=0., biseau=.002):
    """Pavé mince posé sur la face avant (ou arrière), à sa pente. Rend aussi le passage du repère de la face à celui du véhicule."""
    x = [devant(volume, y + k, abs(z), sens) for k in (-.05, .05)]
    a = np.arctan2(x[1] - x[0], .10)

    def placer(P):
        P = np.asarray(P, "f8")
        return np.stack([P[:, 0] * np.cos(a) + P[:, 1] * np.sin(a) + np.mean(x) + sens * sortie, P[:, 1] * np.cos(a) - P[:, 0] * np.sin(a) + y, P[:, 2] + z], 1)
    P, I = boite((0, 0, 0), dims, biseau)
    return placer(P), I, placer


def immatriculer(o, placer, sens, epais, haut=.11, large=.52, coupe=((0, 1),)):
    """Face d'une plaque : la couleur des sommets y porte la position dans l'image des plaques (R vers la droite, G vers le bas, B = 1)."""
    h = haut / len(coupe)
    for i, (u0, u1) in enumerate(coupe):
        y = haut / 2 - i * h
        P = [(sens * epais, y, sens * large / 2), (sens * epais, y, -sens * large / 2), (sens * epais, y - h, -sens * large / 2), (sens * epais, y - h, sens * large / 2)]
        P = placer(P)
        n = np.cross(P[1] - P[0], P[2] - P[0])
        n /= np.linalg.norm(n)
        I = np.array([(0, 1, 2), (0, 2, 3)])
        if n[0] * sens < 0:
            n, I = -n, I[:, ::-1]
        o.ajouter("Clair", [(u0, 0, 1), (u1, 0, 1), (u1, 1, 1), (u0, 1, 1)], P, I, np.tile(n, (4, 1)))


def decaler(x, y, z=0.):
    return lambda P: np.asarray(P, "f8") + [x, y, z]


def usure(v, rouille=0.):
    """Où la peinture se salit : projections des roues et poussière de l'arrière (R), coulures sous les vitres et les rebords (V), rouille possible (B)."""
    ceinture = suite(v["ceinture"])
    L, R = v["L"], v["r"] + v["passage"]

    def f(P, N):
        x, y = P[:, 0], P[:, 1]
        jet, bord = np.zeros(len(P)), np.zeros(len(P))
        for e in set(v["essieux"]):
            d, derriere = np.hypot(x - e, y - v["r"]) - R, e - x - .75 * R
            jet = np.maximum(jet, np.where(derriere > 0, np.exp(-np.maximum(derriere, 0) / .32), 0) * np.clip(1.15 - y / (v["r"] + .8 * R), 0, 1))
            bord = np.maximum(bord, np.exp(-np.maximum(d, 0) / .045))
        cul = rampe(-x, L / 2 - .40, L / 2 - .08) * np.clip(1.1 - y / (.70 * v["H"]), 0, 1)
        r = np.maximum.reduce([jet, .55 * bord, .75 * cul])
        c = ceinture(x)
        g = np.where(y < c, np.exp(-np.maximum(c - y, 0) / .30), 0) * (np.abs(N[:, 1]) < .6)
        b = np.zeros(len(P))
        if rouille:
            bas = np.exp(-np.maximum(y - v["bas_porte"], 0) / .07)
            rebord = np.exp(-np.abs(y - v["bas"][-1][1] - .62) / .03) * (x < -1.) if "benne" in v else 0
            b = rouille * np.clip(np.maximum.reduce([bas, .9 * bord, .7 * rebord + 0 * x]) + .18, 0, 1)
        return np.stack([r, g, b], 1)
    return f


def benne(o, peau, v):
    """Benne ouverte du pick-up, jour derrière la cabine, arceau et marchepieds."""
    x0, x1, l, fond = v["benne"]
    dx, dy = v.get("dx", 0.), v.get("dy", 0.)          # décalage par rapport au premier pick-up
    peau.zone(dans([(x0 + .02, -l, .05), (x1, -l, .05), (x1, l, .05), (x0 + .02, l, .05)], "x", "z"), y_sup(min(fond + .1, 1.21)), couleur=PLASTIQUE, forme=plan_a(1, fond),
              paroi=("Sombre", PLASTIQUE))
    peau.joint(x_inf(-.965 + dx), y_sup(.53 + dy), y_inf(1.185 + dy), large=.022, creux=.05)
    peau.zone(y_inf(.70), x_inf(-2.42), couleur=PLASTIQUE, creux=-.004, paroi=("Sombre", PLASTIQUE), sur=(0,))
    if fond < 1.:
        for s in (-1, 1):                              # dessus des passages de roue, vus depuis la benne
            o.ajouter("Sombre", PLASTIQUE, *boite((v["essieux"][1], fond + .07, s * (l - .115)), (1.0, .16, .27), .04))
        for k in range(9):                             # nervures du plancher
            o.ajouter("Sombre", PLASTIQUE, *boite(((x0 + x1) / 2, fond + .006, (k - 4) * .165), (x1 - x0 - .08, .016, .05), .005))
    else:                                              # benne fermée par une bâche tendue : arceaux dessous, à peine marqués
        for x in np.linspace(x0, x1, 6)[1:-1]:
            o.ajouter("Sombre", PLASTIQUE, *boite((x, fond + .001, 0), (.045, .010, 2 * l - .06), .004))
    for s in (-1, 1):
        if v.get("arceau", True):
            o.ajouter("Sombre", PLASTIQUE, *barre(courbe([(-1.12, 1.17, s * .80), (-1.16, 1.50, s * .74), (-1.17, 1.63, s * .62), (-1.17, 1.65, 0)], 14), .032, 10))
            o.ajouter("Sombre", PLASTIQUE, *barre([(-1.16, 1.52, s * .73), (-1.85, 1.20, s * .81)], .026, 10))
        o.ajouter("Sombre", PLASTIQUE, *barre(courbe([(1.08, .50 + .5 * dy, s * .74), (1.0, .43 + .5 * dy, s * .90), (.8, .425 + .5 * dy, s * .925), (-.65, .425 + .5 * dy, s * .925),
                                                      (-.85, .43 + .5 * dy, s * .90), (-.93, .50 + .5 * dy, s * .74)], 16), .036, 10))


def flancs_de_fourgon(peau, v):
    """Porte latérale coulissante et son rail, portes arrière battantes, panneaux emboutis. `tole` : échelle et décalage en long, en haut, échelle en large."""
    ex, dx, ey, dy, ez = v["tole"]
    droite, fin = z_sup(.3), x_inf(-.434 * v["L"])

    def flanc(*c):
        return dans([(x * ex + dx, y * ey + dy, q) for x, y, q in c])

    def dos(*c):
        return dans([(z * ez, y * ey + dy, q) for z, y, q in c], "z", "y")
    peau.joint(flanc((.40, .36, .07), (-.86, .36, .07), (-.86, 2.12, .10), (.40, 2.12, .10)), droite)
    peau.zone(flanc((-.80, 1.135, .01), (-2.30, 1.135, .01), (-2.30, 1.17, .01), (-.80, 1.17, .01)), droite, couleur=JOINT, creux=.02, sur=(0,))
    for a, b, y0, y1 in ((.28, -.74, 1.32, 1.98), (-.98, -2.36, 1.32, 1.98), (.28, -.74, .66, 1.02)):
        peau.zone(flanc((a, y0, .07), (b, y0, .07), (b, y1, .07), (a, y1, .07)), droite, mat="Peinture", couleur=PLEIN, creux=.010, paroi=("Peinture", PLEIN), sur=(0,))
    peau.joint(lambda P: P[:, 2], fin, y_sup(.67 * ey + dy), y_inf(2.1 * ey + dy))
    for y in (.75, 1.5):
        for s in (-1, 1):
            h = .35 if y < 1 else .52
            peau.zone(dos((s * .10, y, .05), (s * .74, y, .05), (s * (.74 if y < 1 else .70), y + h, .05), (s * .10, y + h, .05)), fin, mat="Peinture" if y < 1 else "Verre",
                      couleur=PLEIN if y < 1 else VITRE, creux=.010, paroi=("Peinture", PLEIN) if y < 1 else ("Sombre", JOINT), sur=(0,))


def accessoires(o, volume, v):
    """Ce qui casse la surface lisse : catadioptres, répétiteurs, antenne, feu stop haut, essuie-glace arrière, vignette, bavettes."""
    L, W, H = v["L"], v["W"], v["H"]
    ceinture = suite(v["ceinture"])
    for s in (-1, 1):
        z, y = v.get("catadioptre", (.36 * W, v["bas_porte"] + .14))
        o.ajouter("Clair", CATADIOPTRE, *sur_face(volume, y, s * z, (.012, .035, .13), -1, .002)[:2])
        x, y = v["portes"][0] + .17, float(ceinture(v["portes"][0])) - .20
        o.ajouter("Clair", CLIGNOTANT, *galet((x, y, s * (cote(volume, x, y) + .001)), (.032, .013, .007), 3, 10))
        if v.get("bavettes"):
            for e in v["essieux"]:
                x = e - v["r"] - v["passage"] - .01
                o.ajouter("Sombre", PNEU, *boite((x, v["r"] * .92, s * (W / 2 - v["pneu"] / 2 - .02)), (.012, .34, v["pneu"] + .03), .004))
    if v.get("stop_haut"):                               # troisième feu, sous le bord du toit
        o.ajouter("Clair", CATADIOPTRE, *sur_face(volume, v["stop_haut"], 0., (.02, .022, .30), -1, .004, .006)[:2])
    if v.get("antenne"):
        x, z = v["antenne"]
        y = haut_a(volume, x, abs(z))
        if z:                                          # fouet sur l'aile, sinon aileron court sur le toit
            o.ajouter("Sombre", JOINT, *barre([(x, y - .01, z), (x - .10, y + .42, z)], [.004, .002], 5))
        o.ajouter("Sombre", PLASTIQUE, *galet((x, y + .004, z), (.055, .030, .018) if not z else (.018, .018, .018), 2.2, 12))
    if v.get("essuie_ar"):
        y, l = v["essuie_ar"]
        q = [(devant(volume, y + h, abs(z), -1, L) - .014, y + h, z) for z, h in zip(np.linspace(.02, -l, 6), np.linspace(0, .035, 6))]
        o.ajouter("Sombre", JOINT, *barre(q, .008, 5))
        o.ajouter("Sombre", PLASTIQUE, *galet(np.array(q[0]) + [-.004, 0, 0], (.022, .026, .028), 2.6, 12))
    yb = float(ceinture(.9)) + v.get("base_av", 0.) + .085
    o.ajouter("Clair", (.34, .42, .36), *sur_face(volume, yb, .36 * W, (.003, .070, .070), 1, .001, .001)[:2])       # vignette d'assurance, sans texte


def voiture(o, nom):
    v = VOITURES[nom]
    volume, profils = carrosserie(v)
    L, W, H = v["L"], v["W"], v["H"]
    peau = Peau(*reseau(volume, (-L / 2 - .1, .05, -W / 2 - .1), (L / 2 + .1, H + .1, W / 2 + .1), v["pas"]))
    ceinture = suite(v["ceinture"])
    seuil = v["bas_porte"] - .03

    def toit(P):
        return profils(P)[2]

    peau.zone(y_inf(seuil), couleur=PLASTIQUE)                                      # bas de caisse et dessous
    passages(peau, v)
    if "benne" in v:
        benne(o, peau, v)
    # ---- vitrages : bandeau noir en creux, puis chaque vitre
    ar, pente, av = v["vitres"]
    bande = peau.zone(lambda P: arrondi(.035, toit(P) + .072, ceinture(P[:, 0]) - P[:, 1], ar + (P[:, 1] - 1) * pente - P[:, 0], P[:, 0] - av),
                      lambda P: .35 * W - np.abs(P[:, 2]), couleur=JOINT, creux=.006, paroi=("Sombre", JOINT))
    bornes = [av + 1, *v["montants"], ar - 1]
    for a, b in zip(bornes, bornes[1:]):
        if a > av:
            a = v["portes"][0] - .30 if v.get("triangle") else a                    # petite vitre fixe devant la porte
        peau.zone(lambda P: arrondi(.03, toit(P) + .088, ceinture(P[:, 0]) + .016 - P[:, 1], ar + .016 + (P[:, 1] - 1) * pente - P[:, 0],
                                    P[:, 0] - a + .035, b + .035 - P[:, 0]), mat="Verre", couleur=VITRE, creux=.013, sur=(bande,))
    pavillon = suite(v["pavillon"])
    for sens in (1, -1):
        if sens < 0 and "lunette" not in v and "benne" not in v and v.get("tole"):
            continue
        base = ceinture(sens * 9.) + (v.get("base_av", 0.) if sens > 0 else v.get("lunette", .05))
        haut_vitre = H - (v.get("bandeau_av", .085) if sens > 0 else v.get("bandeau", .165))

        def lunette(P, m=0.):
            return arrondi(.05, np.abs(P[:, 2]) - pavillon(P[:, 1]) + v.get("montant_a", .062) + m, base + m - P[:, 1], P[:, 1] - haut_vitre + m,
                           v.get("milieu", 0) - sens * P[:, 0])
        n = peau.zone(lunette, couleur=JOINT, creux=.004)
        peau.zone(lambda P: lunette(P, .022), mat="Verre", couleur=VITRE, creux=.007, sur=(n,))
    # ---- faces avant et arrière
    phares(o, peau, volume, v)
    feux(peau, v)
    for c, creux in ((v["calandre"], .022), (v["prise"], .035)):
        n = peau.zone(dans(c, "z", "y"), x_sup(L * .3), couleur=PLASTIQUE, creux=.004, paroi=("Sombre", PLASTIQUE))
        d = dans(c, "z", "y")
        peau.zone(lambda P: d(P) + .018, couleur=JOINT, creux=creux, sur=(n,), paroi=("Sombre", PLASTIQUE))
        q = np.array([p[:2] for p in c])
        y0, y1 = q[:, 1].min() + .03, q[:, 1].max() - .03
        for y in np.linspace(y0, y1, max(2, int((y1 - y0) / .035) + 1)):            # lames horizontales, au galbe de la face
            demi = np.interp(y, *np.sort(np.abs(q[q[:, 0] > 0])[:, ::-1], axis=0).T) - .03
            z = np.linspace(-demi, demi, 9)
            x = np.array([devant(volume, y, abs(k)) for k in z]) - .012
            o.ajouter("Sombre", PLASTIQUE, *barre(np.stack([x, 0 * z + y, z], 1), .007, 6))
    # ---- joints d'ouvrants
    avant, *milieux, arriere = v["portes"]
    bas_p = v["bas_porte"]
    for k, (a, b) in enumerate(zip((avant, *milieux), (*milieux, arriere))):
        fin = v["essieux"][1]
        c = [(a, bas_p, .07), (b, bas_p, .07), (b, 2.6), (a, 2.6)]
        if k and v.get("porte_arriere", True):                                      # la porte arrière contourne le passage de roue
            r = v["r"] + v["passage"] + .05
            c = [(a, bas_p, .07), (fin + r + .02, bas_p, .1), (fin + r * .82, v["r"] + r * .62, .3), (b, v["r"] + r + .10, .12), (b, 2.6), (a, 2.6)]
        d = dans(c)
        peau.joint(lambda P, d=d: np.maximum(d(P), toit(P) + .024), z_sup(.30 * W))
        yp = v.get("poignee", ceinture(0.) - .085)
        xp = b + .16
        for s in (-1, 1):
            zp = cote(volume, xp, yp)
            o.ajouter("Peinture", PLEIN, *galet((xp, yp, s * (zp + .018)), (.095, .014, .012), 3, 12))
            o.ajouter("Sombre", JOINT, *galet((xp, yp, s * (zp - .006)), (.075, .024, .012), 3, 12))
    if "capot" in v:
        x1, x0, l1, l0 = v["capot"]
        peau.joint(lambda P: np.maximum.reduce([np.abs(P[:, 2]) - l1 + (l1 - l0) * (P[:, 0] - x0) / (x1 - x0), P[:, 0] - x1 + .14 * P[:, 2] ** 2, x0 - .06 - P[:, 0]]),
                   y_sup(v.get("capot_y", .5 * H)), x_sup(x0 - .1))
    if "hayon" in v:
        l, y0, y1 = v["hayon"]
        peau.joint(dans([(-l, y0, .06), (l, y0, .06), (l * v.get("hayon_haut", .96), y1, .06), (-l * v.get("hayon_haut", .96), y1, .06)], "z", "y"), x_inf(v.get("hayon_x", -L * .36)))
    if "malle" in v:                                   # dessus du coffre, dans le prolongement de la face arrière
        l, x0, x1 = v["malle"]
        peau.joint(lambda P: np.maximum.reduce([np.abs(P[:, 2]) - l, x0 - P[:, 0], P[:, 0] - x1]), y_sup(.985), x_inf(-1.6))
    if v.get("tole"):
        flancs_de_fourgon(peau, v)
    yc = v["choc"]
    peau.joint(y_inf(yc), x_sup(v["essieux"][0] + .3), z_sup(.6 * W / 2))
    peau.joint(y_inf(yc), x_inf(v["essieux"][1] - .3), z_sup(.72 * W / 2))
    if v.get("trappe"):                                  # trappe à carburant, à droite
        x, y = v["trappe"]
        peau.joint(dans([(x - .085, y - .08, .02), (x + .085, y - .08, .02), (x + .085, y + .08, .02), (x - .085, y + .08, .02)]), lambda P: .3 - P[:, 2], large=.004)
    if v.get("baguette"):                                # baguette de protection des portes
        y, h = v["baguette"]
        x0, x1 = v["essieux"][1] + v["r"] + v["passage"] + .07, v["portes"][0] - .02
        n = peau.zone(dans([(x0, y - h, .01), (x1, y - h, .01), (x1, y + h, .01), (x0, y + h, .01)]), z_sup(.3 * W), couleur=PLASTIQUE, creux=-.009, paroi=("Sombre", PLASTIQUE), sur=(0,))
        for b in v["portes"][1:-1]:
            peau.joint(x_inf(b), z_sup(.3 * W), sur=(n,))
    if "pare_chocs" in v:                              # plastique brut des utilitaires et des tout-terrain
        for h, f in zip(v["pare_chocs"], (x_sup(v["essieux"][0] + v["r"]), x_inf(v["essieux"][1] - v["r"]))):
            peau.zone(y_inf(h), f, couleur=GRISAILLE, sur=(0,))
    # ---- plaques, catadioptres, bas de pare-chocs
    yp = v["plaque"]
    peau.zone(dans([(-.29, yp - .075, .02), (.29, yp - .075, .02), (.29, yp + .075, .02), (-.29, yp + .075, .02)], "z", "y"), x_inf(-L * .4),
              mat="Peinture", couleur=PLEIN, creux=.022, paroi=("Peinture", PLEIN))
    for sens, y in ((-1, yp), (1, v.get("plaque_av", .50))):
        P, I, placer = sur_face(volume, y, 0., (.008, .11, .52), sens, .008 if sens > 0 else -.012, .003)
        o.ajouter("Clair", (.45, .45, .44), P, I)
        immatriculer(o, placer, sens, .006)
        o.ajouter("Sombre", PLASTIQUE, *sur_face(volume, y, 0., (.012, .126, .536), sens, .002 if sens > 0 else -.018, .004)[:2])
    peau.zone(y_inf(seuil + .10), x_inf(-L * .42), z_inf(.62 * W / 2), couleur=PLASTIQUE, creux=.012, paroi=("Sombre", PLASTIQUE), sur=(0,))
    peau.poser(o)
    if v.get("barres"):                                # barres de toit
        for s in (-1, 1):
            x = np.linspace(*v.get("barres_x", (.35, -1.75)), 12)
            y = np.array([haut_a(volume, k, .62) for k in x]) + .035 * np.sin(np.linspace(0, np.pi, 12)) ** .3
            o.ajouter("Metal", ALU, *barre(np.stack([x, np.minimum(y, v["barres"]), 0 * x + s * .62], 1), .014, 8))
    accessoires(o, volume, v)
    o.usure = usure(v, v.get("rouille", 0.))
    # ---- roues, rétroviseurs, essuie-glaces, échappement
    for e in v["essieux"]:
        for s in (-1, 1):
            roue(o, e, s * (W / 2 - v["pneu"] / 2 - .022), v["r"], v["pneu"], v["jante"], s)
    xr, yr = v.get("retro", (v["portes"][0] - .13, float(ceinture(.6)) + .035))
    for s in (-1, 1):
        retroviseur(o, xr, yr, cote(volume, xr, yr), s, v.get("retro_taille", 1.))
    y0 = float(ceinture(.9)) + v.get("base_av", 0.) + .02
    for z0, z1 in ((-.10, -.62), (.50, -.04)):
        q = np.array([[devant(volume, y0 + h, z, 1, 3.) + .012, y0 + h, z] for z, h in zip(np.linspace(z0, z1, 7) * W / 1.75, np.linspace(0, .045, 7))])
        o.ajouter("Sombre", JOINT, *barre(q, .007, 5))
    o.ajouter("Metal", ACIER, *tour([(.026, 0), (.03, .16), (.024, .16), (.022, .05)], 14, "x", (-L / 2 + .03, seuil + .015, .42 * W / 1.75), ferme=False))
    return volume




def camion(o):
    """Porteur à cabine avancée et caisse fermée."""
    v = dict(L=7.5, W=2.36, H=2.5, essieux=(2.62, 2.62), r=.43, passage=.09, galbe=(.10, 0), aile=.0, arete=.10, pare_brise=.10, bombe=0.,
             bas=[(2.02, .62, .05), (3.30, .56, .1), (3.70, .56, .06), (3.75, .72, .08), (3.74, 1.10, .3), (3.71, 1.42, .1), (3.6, 1.46, .1), (2.02, 1.46, .05)],
             haut=[(2.02, 1.2), (3.70, 1.2), (3.70, 1.42, .1), (3.50, 2.38, .16), (3.2, 2.50, .3), (2.10, 2.52, .12), (2.02, 2.40, .1)],
             flanc=[(.56, -.02), (.8, 0), (1.46, -.004)], plan=[(2, 0), (3.2, 0), (3.75, .03)], pavillon=[(1.3, 1.165), (1.6, 1.16), (2.5, 1.07)],
             phare=[(.74, .72, .03), (1.10, .72, .03), (1.10, .88, .03), (.74, .88, .03)], phare_x=3.4, paraboles=((.845, .80, .058), (.965, .80, .048)), ceinture=[(2, 1.5), (3.7, 1.5)])
    volume, _ = carrosserie(v)
    peau = Peau(*reseau(volume, (1.9, .4, -1.3), (3.95, 2.7, 1.3), .055))
    peau.zone(y_inf(.70), couleur=PLASTIQUE)
    for sens in (-1, 1):
        d = dans([(2.40, 1.50, .05), (3.42, 1.50, .05), (3.26, 2.26, .08), (2.40, 2.26, .06)])
        n = peau.zone(d, lambda P: .5 - sens * P[:, 2], couleur=JOINT, creux=.006)
        peau.zone(lambda P: d(P) + .02, mat="Verre", couleur=VITRE, creux=.014, sur=(n,))
    pav = suite(v["pavillon"])

    def pare_brise(P, m=0.):
        return arrondi(.06, np.abs(P[:, 2]) - pav(P[:, 1]) + .07 + m, 1.47 + m - P[:, 1], P[:, 1] - 2.29 + m, 3.3 - P[:, 0])
    n = peau.zone(pare_brise, couleur=JOINT, creux=.004)
    peau.zone(lambda P: pare_brise(P, .025), mat="Verre", couleur=VITRE, creux=.008, sur=(n,))
    peau.zone(cercle(2.62, .43, .54), z_sup(.72), couleur=JOINT, forme=plan_a(2, [.72]), paroi=("Sombre", PNEU))
    peau.zone(cercle(2.62, .43, .60), z_sup(.72), y_sup(.4), couleur=PLASTIQUE, creux=-.012, paroi=("Sombre", PLASTIQUE), sur=(0, 1))
    n = peau.zone(dans([(-.78, .98, .03), (.78, .98, .03), (.78, 1.30, .03), (-.78, 1.30, .03)], "z", "y"), x_sup(3.4), couleur=PLASTIQUE, creux=.012)
    for y in (1.04, 1.11, 1.18, 1.25):
        o.ajouter("Sombre", PLASTIQUE, *boite((devant(volume, y, 0) + .002, y, 0), (.03, .032, 1.50), .01))
    n = peau.zone(y_inf(.90), x_sup(3.25), couleur=PLASTIQUE, creux=-.012, paroi=("Sombre", PLASTIQUE), sur=(0, 1))
    phares(o, peau, volume, v, (n,))
    o.usure = usure(v)
    peau.zone(dans([(1.02, .96, .02), (1.3, .96, .02), (1.3, 1.10, .02), (1.02, 1.10, .02)], "a", "y"), x_sup(3.4), mat="Lampe", couleur=ORANGE, creux=.004)
    peau.joint(dans([(2.32, .74, .05), (3.12, 1.05, .1), (3.48, 1.12, .06), (3.46, 1.50, .05), (3.30, 2.34, .08), (2.32, 2.34, .06)]), z_sup(.6), sur=(0,))
    peau.poser(o)
    for s in (-1, 1):
        o.ajouter("Sombre", JOINT, *galet((2.48, 1.38, s * 1.18), (.09, .022, .014), 3, 12))
        # rétroviseurs hauts sur bras tubulaires
        o.ajouter("Sombre", PLASTIQUE, *barre([(3.42, 2.28, s * 1.06), (3.62, 2.24, s * 1.27), (3.62, 1.62, s * 1.27), (3.50, 1.54, s * 1.13)], .014, 8))
        o.ajouter("Sombre", PLASTIQUE, *boite((3.60, 1.98, s * 1.30), (.08, .40, .20), .03))
        o.ajouter("Metal", (.35, .37, .40), *boite((3.558, 1.98, s * 1.30), (.01, .35, .16), .003))
        for y in (.50, .78):
            o.ajouter("Sombre", PLASTIQUE, *boite((2.02 + .02, y, s * .98), (.34, .05, .34), .015))
        q = [[devant(volume, 1.52 + h, s * .1 + z, 1, 4.) + .012, 1.52 + h, s * .1 + z] for z, h in zip(np.linspace(0, .62, 7) - .25, np.linspace(0, .06, 7))]
        o.ajouter("Sombre", JOINT, *barre(q, .009, 5))
    # châssis
    for s in (-1, 1):
        o.ajouter("Sombre", PLASTIQUE, *boite((-.75, .90, s * .42), (5.9, .22, .08), .01))
        roue(o, 2.62, s * 1.02, .43, .27, "tole", s)
        roue(o, -2.05, s * 1.04, .43, .25, "tole", s, jumelee=True)
        roue(o, -2.05, s * .76, .43, .25, "tole", s, jumelee=True)
        o.ajouter("Sombre", PLASTIQUE, *prisme([(np.cos(a) * r - 2.05, np.sin(a) * r + .43) for r, k in ((.50, 1), (.53, -1)) for a in np.linspace(.35, np.pi - .35, 13)[::k]],
                                               s * .62, s * 1.17))
        for y in (.55, .78):
            o.ajouter("Metal", ALU, *boite((.25, y, s * 1.13), (2.7, .10, .035), .01))
        for x in (-.95, .25, 1.45):
            o.ajouter("Sombre", PLASTIQUE, *boite((x, .76, s * 1.09), (.05, .52, .05), .008))
        o.ajouter("Lampe", FEU, *boite((-3.70, .80, s * .93), (.05, .12, .30), .01))
        o.ajouter("Lampe", ORANGE, *boite((-3.70, .80, s * .73), (.05, .12, .08), .01))
        o.ajouter("Sombre", PNEU, *boite((-2.68, .52, s * .9), (.02, .44, .54), .006))
        for x in (-3.6, -1.9, -.2, 1.6):
            o.ajouter("Lampe", ORANGE, *boite((x, 1.04, s * 1.205), (.09, .035, .02), .006))
    o.ajouter("Metal", ACIER, *barre([(2.62, .43, -.9), (2.62, .43, .9)], .06, 10))
    o.ajouter("Metal", ACIER, *barre([(-2.05, .43, -.7), (-2.05, .43, .7)], .08, 10))
    o.ajouter("Sombre", PLASTIQUE, *galet((-2.05, .43, 0), (.2, .2, .2), 2, 14))
    o.ajouter("Metal", ALU, *tour([(.26, -.45), (.28, -.43), (.28, .43), (.26, .45)], 22, "x", (.9, .68, .80)))
    o.ajouter("Sombre", PLASTIQUE, *boite((.9, .68, -.80), (.7, .42, .42), .03))
    o.ajouter("Sombre", PLASTIQUE, *boite((-3.60, .55, 0), (.10, .12, 2.2), .02))
    for s in (-1, 1):
        o.ajouter("Sombre", PLASTIQUE, *boite((-3.58, .72, s * .5), (.07, .30, .08), .01))
    for x, y, s in ((-3.71, .72, -1), (3.765, .66, 1)):
        o.ajouter("Clair", (.45, .45, .44), *boite((x, y, 0), (.02, .11, .52), .003))
        immatriculer(o, decaler(x, y), s, .012)
    # caisse : panneaux clairs, cornières, portes arrière et leurs crémones
    x0, x1, y0, y1, l = -3.72, 1.86, 1.06, 2.97, 1.17
    o.ajouter("Clair", BLANC, *boite(((x0 + x1) / 2, (y0 + y1) / 2, 0), (x1 - x0, y1 - y0, 2 * l), .01))
    for s in (-1, 1):
        for y, h in ((y0, .12), (y1 - .02, .10)):
            o.ajouter("Metal", ALU, *boite(((x0 + x1) / 2, y, s * l), (x1 - x0 + .06, h, .06), .012))
        for x in (x0, x1):
            o.ajouter("Metal", ALU, *boite((x, (y0 + y1) / 2, s * (l - .01)), (.08, y1 - y0 + .06, .08), .015))
        for x in np.linspace(x0, x1, 10)[1:-1]:
            o.ajouter("Clair", BLANC, *boite((x, (y0 + y1) / 2, s * l), (.05, y1 - y0 - .1, .022), .005))
        for z in (.30, .78):
            o.ajouter("Metal", CHROME, *barre([(x0 - .035, y0 + .04, s * z), (x0 - .035, y1 - .06, s * z)], .015, 8))
            o.ajouter("Metal", ALU, *boite((x0 - .035, 1.55, s * (z - .08)), (.02, .03, .22), .005))
        for y in (1.25, 1.75, 2.25, 2.75):
            o.ajouter("Metal", ALU, *boite((x0 - .02, y, s * (l - .10)), (.03, .06, .24), .006))
    for x in (x0, x1):
        for y in (y0, y1 - .02):
            o.ajouter("Metal", ALU, *boite((x, y, 0), (.08, .12, 2 * l), .012))
    o.ajouter("Sombre", JOINT, *boite((x0 - .008, (y0 + y1) / 2, 0), (.02, y1 - y0 - .12, .014)))


def bus(o):
    """Autobus urbain à plancher bas, trois portes à droite, girouette éteinte."""
    L, W, r = 11.5, 2.55, .48
    x0, x1 = -L / 2, L / 2
    profil = champ([(x0 + .04, .34, .06), (x1 - .10, .30, .10), (x1, .52, .15), (x1, 1.05, .5), (x1 - .10, 2.55, .8), (x1 - .22, 2.93, .16), (x1 - .8, 2.97, .5),
                    (x0 + .3, 2.97, .3), (x0 + .04, 2.86, .12), (x0, 1.4, .3), (x0, .5, .1)], .02)
    flanc = suite([(.3, -.03), (.5, 0), (1.25, 0), (1.8, -.015), (2.7, -.06), (3., -.09)])
    essieux = (3.05, -2.95)

    def volume(P):
        a = np.abs(P[:, 2])
        q = a / (W / 2)
        return arrondi(.11, profil(P[:, 0] + .22 * q ** 3 * rampe(P[:, 0], 4, 5.7) - .08 * q ** 3 * rampe(-P[:, 0], 5, 5.7), P[:, 1] + .03 * q ** 2 * rampe(P[:, 1], 2, 3)),
                       a - W / 2 - flanc(P[:, 1]))
    peau = Peau(*reseau(volume, (x0 - .2, .15, -1.45), (x1 + .2, 3.15, 1.45), (.10, .075, .075)))
    peau.zone(y_inf(.42), couleur=PLASTIQUE)
    for e in essieux:
        peau.zone(cercle(e, r, r + .10), z_sup(.72), couleur=JOINT, forme=plan_a(2, [.72]), paroi=("Sombre", PNEU))
    portes = [(5.05, 3.95), (.55, -.75), (-4.05, -5.05)]
    for s in (-1, 1):
        cote_ = lambda P, s=s: .6 - s * P[:, 2]
        n = peau.zone(dans([(x0 + .35, 1.22, .08), (5.05, 1.22, .08), (4.98, 2.62, .08), (x0 + .40, 2.62, .08)]), cote_, couleur=JOINT, creux=.005)
        bornes = [4.95, 3.86, 2.6, 1.35, .62, -.82, -2.1, -3.2, -4.0, -5.15] if s > 0 else [4.95, 3.86, 2.6, 1.3, 0, -1.3, -2.6, -3.9, -5.15]
        for a, b in zip(bornes, bornes[1:]):
            peau.zone(dans([(a - .03, 1.27, .06), (b + .03, 1.27, .06), (b + .03, 2.57, .06), (a - .03, 2.57, .06)]), cote_, mat="Verre", couleur=VITRE, creux=.010, sur=(n,))
            if a - b > 1.1:                            # imposte coulissante
                peau.zone(dans([(a - .10, 2.24, .01), (b + .10, 2.24, .01), (b + .10, 2.265, .01), (a - .10, 2.265, .01)]), cote_, couleur=JOINT, creux=.004, sur=(len(peau.zones) - 1,))
        if s > 0:
            for a, b in portes:
                n = peau.zone(dans([(a, .40, .04), (b, .40, .04), (b, 2.66, .04), (a, 2.66, .04)]), cote_, couleur=PLASTIQUE, creux=.035, paroi=("Sombre", JOINT))
                m = (a + b) / 2
                for c, d in ((a - .07, m + .04), (m - .04, b + .07)):
                    peau.zone(dans([(c, .52, .05), (d, .52, .05), (d, 2.56, .05), (c, 2.56, .05)]), cote_, mat="Verre", couleur=VITRE, creux=.045, sur=(n,))
                    o.ajouter("Metal", (.62, .45, .05), *barre([((c if c == a - .07 else d) * .5 + m * .5 + .0, .95, 1.262), ((c if c == a - .07 else d) * .5 + m * .5, 1.75, 1.245)], .014, 8))
        for x in np.r_[np.arange(4.9, -5.3, -1.13)]:
            peau.joint(x_inf(x), cote_, y_sup(.44), y_inf(1.12), sur=(0,))
        peau.joint(y_inf(1.12), cote_, x_inf(4.98), x_sup(x0 + .1), sur=(0,))
    n = peau.zone(lambda P: arrondi(.12, np.abs(P[:, 2]) - 1.13, 1.0 - P[:, 1], P[:, 1] - 2.86, 5.0 - P[:, 0]), couleur=JOINT, creux=.004)
    peau.zone(lambda P: arrondi(.12, np.abs(P[:, 2]) - 1.09, 1.04 - P[:, 1], P[:, 1] - 2.50, 5.0 - P[:, 0]), mat="Verre", couleur=VITRE, creux=.009, sur=(n,))
    peau.zone(dans([(-.85, 2.55, .03), (.85, 2.55, .03), (.85, 2.80, .03), (-.85, 2.80, .03)], "z", "y"), x_sup(5.), mat="Verre", couleur=(.02, .015, .008), creux=.02, sur=(n,))
    n = peau.zone(lambda P: arrondi(.12, np.abs(P[:, 2]) - 1.02, 1.55 - P[:, 1], P[:, 1] - 2.60, P[:, 0] + 5.4), couleur=JOINT, creux=.004)
    peau.zone(lambda P: arrondi(.12, np.abs(P[:, 2]) - .98, 1.59 - P[:, 1], P[:, 1] - 2.56, P[:, 0] + 5.4), mat="Verre", couleur=VITRE, creux=.009, sur=(n,))
    phares(o, peau, volume, dict(phare=[(.70, .58, .06), (1.4, .60, .05), (1.4, .82, .05), (.78, .80, .06)], phare_x=5.25, paraboles=((.95, .70, .070), (.81, .69, .045))))
    o.usure = usure(dict(L=L, H=3.1, essieux=essieux, r=r, passage=.10, ceinture=[(-6, 1.22), (6, 1.22)]))
    for y0, y1, c in ((.80, 1.10, FEU), (1.14, 1.28, ORANGE), (1.32, 1.42, PHARE)):
        optique(peau, dans([(1.02, y0, .03), (1.4, y0, .03), (1.4, y1, .03), (1.02, y1, .03)], "a", "y"), x_inf(-5.60), couleur=c, marge=.012)
    n = peau.zone(dans([(-.85, .62, .05), (.85, .62, .05), (.85, 1.32, .05), (-.85, 1.32, .05)], "z", "y"), x_inf(-5.4), couleur=PLASTIQUE, creux=.02)
    peau.joint(y_inf(.56), x_sup(5.2), sur=(0,))
    peau.poser(o, .45)
    for y in np.arange(.70, 1.28, .07):
        o.ajouter("Sombre", PLASTIQUE, *boite((x0 + .012, y, 0), (.03, .035, 1.62), .008))
    for x, y, s in ((x0 - .008, .48, -1), (devant(volume, .45, 0) + .004, .45, 1)):
        o.ajouter("Clair", (.45, .45, .44), *boite((x, y, 0), (.02, .11, .52), .003))
        immatriculer(o, decaler(x, y), s, .012)
    for e, large, jum in ((essieux[0], .29, False), (essieux[1], .27, True)):
        for s in (-1, 1):
            roue(o, e, s * 1.09, r, large, "tole", s, jumelee=jum)
            if jum:
                roue(o, e, s * .80, r, large, "tole", s, jumelee=True)
    for x, l in ((1.6, 2.2), (-3.4, 1.7)):             # climatisation sur le toit
        P, I = boite((x, 3.0, 0), (l, .20, 1.7), .06)
        o.ajouter("Clair", BLANC, P, I, lisse=60)
        for k in np.linspace(-.35, .35, 3):
            o.ajouter("Sombre", PLASTIQUE, *tour([(.17, 0), (.17, .012), (.05, .02)], 18, "y", (x + k * l * .8, 3.085, 0)))
    for s in (-1, 1):                                  # rétroviseurs en oreille
        o.ajouter("Sombre", PLASTIQUE, *barre(courbe([(5.42, 2.72, s * 1.02), (5.68, 2.70, s * 1.24), (5.74, 2.50, s * 1.36), (5.74, 2.36, s * 1.38)], 10), .022, 8))
        o.ajouter("Sombre", PLASTIQUE, *galet((5.74, 2.16, s * 1.38), (.07, .24, .12), 4, 16))
        o.ajouter("Metal", (.35, .37, .40), *boite((5.675, 2.16, s * 1.38), (.01, .38, .17), .003))
        y = 1.08
        q = [[devant(volume, y + h, z, 1, 6.) + .015, y + h, z] for z, h in zip(np.linspace(s * .08, s * .9, 8), np.linspace(0, .10, 8))]
        o.ajouter("Sombre", JOINT, *barre(q, .011, 5))


def pave(P, c, d, r, angle=0.):
    """Distance à un pavé arrondi tourné de `angle` autour de Z."""
    q = P - np.array(c)
    x, y = q[:, 0] * np.cos(angle) + q[:, 1] * np.sin(angle), q[:, 1] * np.cos(angle) - q[:, 0] * np.sin(angle)
    q = np.abs(np.stack([x, y, q[:, 2]], 1)) - (np.array(d) - r)
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - r


def scooter(o):
    av, ar, r = .665, -.60, .235

    def volume(P):
        a = np.abs(P[:, 2])
        tablier = pave(P, (.44, .62, 0), (.055, .30, .20), .05, .28) + .35 * a ** 2           # tablier incliné, bombé
        nez = pave(P, (.53, .70, 0), (.085, .20, .085), .075, .28)
        plancher = pave(P, (.13, .285, 0), (.27, .045, .17), .04)
        corps = pave(P, (-.42, .56, 0), (.40, .125, .135 + 0 * 1), .11, -.16)
        sous_selle = pave(P, (-.22, .46, 0), (.11, .22, .125), .09, .12)
        f = fondre(fondre(tablier, nez, .05), plancher, .07)
        return fondre(f, fondre(corps, sous_selle, .10), .06)
    peau = Peau(*reseau(volume, (-1., .15, -.3), (.8, 1.1, .3), .021))
    peau.zone(y_sup(.31), y_inf(.36), x_sup(-.08), x_inf(.36), couleur=PLASTIQUE, creux=.004)
    peau.zone(y_inf(.285), couleur=PLASTIQUE)
    peau.zone(dans([(.02, .36, .02), (.36, .36, .02), (.62, .95, .02), (.40, .95, .02)]), lambda P: P[:, 0] - .30 - .29 * (P[:, 1] - .33), y_sup(.36), couleur=PLASTIQUE, creux=.004, sur=(0,))
    optique(peau, dans([(-.10, .55, .03), (.10, .55, .03), (.10, .645, .03), (-.10, .645, .03)], "z", "y"), x_inf(-.70), couleur=FEU, marge=.007)
    optique(peau, dans([(.10, .70, .015), (.19, .72, .015), (.19, .76, .015), (.10, .77, .015)], "a", "y"), x_sup(.40), couleur=ORANGE, marge=.006)
    peau.joint(lambda P: P[:, 1] - .565 + .16 * (P[:, 0] + .42), x_inf(-.14), large=.006, creux=.008)
    peau.joint(dans([(.02, .40, .03), (.12, .40, .03), (.12, .9, .03), (-.1, .9, .03)]), x_inf(-.05), y_inf(.66), large=.006, creux=.008)
    peau.poser(o, .10)
    # roues et freins
    for x, large in ((av, .105), (ar, .115)):
        w = large / 2
        a = np.arange(12) * 2 * np.pi / 12
        o.ajouter("Sombre", PNEU, *tour([(r - .052 + .052 * np.cos(k), w * np.sin(k)) for k in a], 32, "z", (x, r, 0), ferme=True))
        rj = r - .072
        o.ajouter("Metal", ALU, *tour([(rj + .010, -.8 * w), (rj + .010, .8 * w), (rj - .012, .62 * w), (rj - .016, -.62 * w)], 32, "z", (x, r, 0), ferme=True))
        o.ajouter("Metal", ACIER, *tour([(.045, -.9 * w), (.045, .9 * w)], 16, "z", (x, r, 0)))
        for i in range(5):
            b = i * 2 * np.pi / 5
            d = np.array([np.cos(b), np.sin(b), 0])
            o.ajouter("Metal", ALU, *anneaux([[np.array([x, r, 0]) + d * q + np.array([-d[1], d[0], 0]) * l * i_ + np.array([0, 0, .45 * w * j])
                                               for i_, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for q, l in ((.035, .020), (rj - .005, .013))]), lisse=30)
        o.ajouter("Metal", CHROME, *tour([(.095, -.003), (.095, .003)], 24, "z", (x, r, -w - .012)))
    # garde-boue avant : croissant suivant la roue
    A = []
    for b in np.linspace(.25, 2.55, 16):
        d = np.array([np.cos(b), np.sin(b), 0])
        k = np.linspace(-1, 1, 7)
        l = .068 * min(1., .55 + 2 * np.sin((b - .25) / 2.3 * np.pi))
        haut = [d * (r + .038 - .030 * abs(j) ** 2.5) + [0, 0, j * l] for j in k]
        A.append(np.array([*haut, *[p - d * .008 for p in haut[::-1]]]) + [av, r, 0])
    o.ajouter("Peinture", PLEIN, *anneaux(A))
    for s in (-1, 1):
        o.ajouter("Metal", ACIER, *barre([(av, r, s * .072), (.575, .56, s * .072)], .017, 10))
        o.ajouter("Sombre", PLASTIQUE, *galet((av - .01, r + .02, s * .072), (.03, .06, .022), 3, 12))
    o.ajouter("Metal", ACIER, *barre([(.60, .50, 0), (.455, .93, 0)], .028, 10))
    # guidon, compteur, phare
    P, I = galet((.43, .955, 0), (.12, .072, .135), 2.6, 22)
    o.ajouter("Peinture", PLEIN, P, I)
    P, I = galet((.525, .955, 0), (.038, .050, .080), 2.8, 18)
    o.ajouter("Lampe", PHARE, P, I)
    o.ajouter("Metal", CHROME, *galet((.512, .955, 0), (.040, .060, .092), 2.8, 18))
    o.ajouter("Sombre", JOINT, *boite((.365, 1.005, 0), (.08, .03, .13), .012))
    for s in (-1, 1):
        o.ajouter("Metal", ACIER, *barre(courbe([(.42, .96, s * .08), (.40, .985, s * .18), (.36, .985, s * .24)], 8), .012, 8))
        o.ajouter("Sombre", PNEU, *barre([(.375, .985, s * .215), (.33, .982, s * .345)], .019, 10))
        o.ajouter("Metal", CHROME, *barre(courbe([(.425, .985, s * .19), (.435, .975, s * .26), (.405, .97, s * .34)], 8), .006, 6))
        o.ajouter("Sombre", PLASTIQUE, *boite((.385, .985, s * .20), (.05, .045, .05), .012))
        o.ajouter("Sombre", PLASTIQUE, *barre(courbe([(.39, .99, s * .19), (.40, 1.05, s * .22), (.385, 1.09, s * .27)], 8), .006, 6))
        o.ajouter("Sombre", PLASTIQUE, *galet((.38, 1.10, s * .285), (.016, .045, .062), 2.8, 14))
        o.ajouter("Metal", (.35, .37, .40), *galet((.367, 1.10, s * .285), (.006, .037, .053), 2.8, 14))
    # selle biplace, poignée, bavette, plaque
    A = []
    for x, y, l, h in ((-.03, .69, .055, .02), (-.09, .705, .10, .045), (-.22, .715, .125, .055), (-.36, .725, .135, .055), (-.42, .755, .135, .06), (-.60, .785, .125, .055),
                       (-.72, .795, .095, .045), (-.77, .79, .05, .02)):
        k = np.arange(16) * 2 * np.pi / 16
        A.append(np.stack([np.full(16, x), y + h * np.sign(np.sin(k)) * np.abs(np.sin(k)) ** .8, l * np.sign(np.cos(k)) * np.abs(np.cos(k)) ** .6], 1))
    o.ajouter("Sombre", PLASTIQUE, *anneaux(A), lisse=60)
    o.ajouter("Metal", ACIER, *barre(courbe([(-.62, .74, -.15), (-.84, .79, -.12), (-.89, .80, 0), (-.84, .79, .12), (-.62, .74, .15)], 16), .013, 8))
    o.ajouter("Sombre", PLASTIQUE, *prisme([(-.76, .60), (-.92, .33, .02), (-.935, .335, .02), (-.80, .62)], -.075, .075))
    P, I = boite((0, 0, 0), (.006, .17, .16), .002)
    b = -.52

    def placer(P):
        P = np.asarray(P, "f8")
        return np.stack([P[:, 0] * np.cos(b) - P[:, 1] * np.sin(b) - .895, P[:, 0] * np.sin(b) + P[:, 1] * np.cos(b) + .43, P[:, 2]], 1)
    o.ajouter("Clair", (.45, .45, .44), placer(P), I)
    immatriculer(o, placer, -1, .005, .16, .15, ((0, .47), (.47, 1)))
    # moteur oscillant, échappement à droite, amortisseur, béquille
    o.ajouter("Sombre", PLASTIQUE, *prisme([(-.10, .22, .04), (-.10, .36, .05), (-.40, .38, .06), (-.68, .31, .06), (-.68, .18, .06), (-.40, .15, .05)], -.16, -.075, biseau=.012))
    o.ajouter("Metal", ACIER, *prisme([(-.06, .22, .03), (-.06, .38, .03), (-.34, .38, .03), (-.34, .20, .03)], -.08, .09, biseau=.012))
    o.ajouter("Metal", ACIER, *barre(courbe([(-.10, .25, .08), (-.22, .17, .11), (-.40, .20, .125)], 10), .018, 8))
    o.ajouter("Metal", ACIER, *barre([(-.38, .20, .125), (-.42, .205, .13), (-.72, .295, .145), (-.80, .32, .148), (-.81, .323, .148)], [.02, .048, .052, .040, .022], 14))
    o.ajouter("Sombre", PLASTIQUE, *barre([(-.45, .235, .165), (-.70, .31, .178)], [.030, .032], 10))
    o.ajouter("Metal", CHROME, *barre([(-.62, .27, -.10), (-.56, .52, -.10)], .024, 10))
    for s in (-1, 1):
        o.ajouter("Metal", ACIER, *barre([(-.18, .20, s * .06), (-.26, .012, s * .14), (-.31, .012, s * .16)], .011, 8))


# ---------------------------------------------------------------- bateaux
VOILE, ANTIDERAPANT, TECK, HAUBAN = (.70, .69, .65), (.55, .55, .53), (.21, .125, .062), (.33, .34, .35)
MARINE = (.018, .030, .070)


def coque(largeurs, pont, quille, etrave, tableau, plein=2.6, bouchain=None, n=46, m=13, bouge=.03, fin=None):
    """Coque tendue entre tableau (s = 0) et étrave (s = 1). largeurs, pont, quille : demi-largeur, hauteur du livet, fond le long de s ;
    etrave, tableau : x selon la hauteur ; plein : rondeur des sections ; bouchain : (hauteur, part de largeur) le long de s.
    Rend la surface et la demi-largeur en (x, y)."""
    f = {k: suite(v) if isinstance(v, list) else (lambda x, v=v: np.full(np.shape(x), float(v))) for k, v in
         dict(b=largeurs, h=pont, k=quille, e=etrave, t=tableau, p=plein).items()}
    if bouchain:
        yb, pb = [suite([(s, v[i]) for s, *v in bouchain]) for i in (0, 1)]

    def section(s, y):
        """Demi-largeur à la station s et à la hauteur y."""
        h, k = f["h"](s), f["k"](s)
        t = np.clip((y - k) / np.maximum(h - k, 1e-6), 0, 1)
        if not bouchain:
            return f["b"](s) * t ** (1 / f["p"](s))
        c = np.clip((yb(s) - k) / np.maximum(h - k, 1e-6), .02, .98)
        return f["b"](s) * np.where(t < c, t / c * pb(s), pb(s) + (1 - pb(s)) * (np.maximum(t - c, 0) / (1 - c)) ** .8)

    s = 1 - (1 - np.linspace(0, 1, n)) ** 1.25
    A = []
    for q in s:
        h, k = float(f["h"](q)), float(f["k"](q))
        t = np.linspace(0, 1, m) ** 1.6
        if bouchain:
            t[m // 2] = np.clip((yb(q) - k) / (h - k), .02, .98)
            t = np.r_[np.linspace(0, t[m // 2], m // 2 + 1), np.linspace(t[m // 2], 1, m - m // 2)[1:]]
        y = k + (h - k) * t
        z = section(q, y)
        d = np.linspace(-1, 1, 9)[1:-1]
        y = np.r_[y[::-1], y[1:], h + bouge * float(f["b"](q)) * (1 - d ** 2)]
        z = np.r_[-z[::-1], z[1:], -d * float(f["b"](q))]
        A.append(np.stack([f["t"](y) + q * (f["e"](y) - f["t"](y)), y, z], 1))
    P, N, I = lisser(*anneaux(A), 32)
    if fin:                                            # maille serrée entre deux hauteurs, pour des hublots nets
        P, N, I, _ = affiner(P, N, I, P, .10, lambda M: (M[:, 1] > fin[0]) & (M[:, 1] < fin[1]))
    peau = Peau(P, N, I)
    return peau, lambda x, y: section(np.clip((x - f["t"](y)) / (f["e"](y) - f["t"](y)), 0, 1), y)


def pont_seul(h, marge=.05):
    """Au ras du livet et au-dessus : le pont, sans le haut du bordé."""
    return lambda P: h(P[:, 0]) - marge - P[:, 1]


def livet(demi, h, x, s, dedans=0., dessus=0.):
    """Points du bord du pont aux longueurs x, du côté s."""
    y = h(x)
    return np.stack([x, y + dessus, s * np.maximum(demi(x, y) - dedans, .0)], 1)


def fond_de_coque(demi, y, marge=.05):
    """Forme d'un cockpit : le plancher se resserre peu à peu, sans pli, pour rester dans la coque."""
    def f(P, N):
        limite = np.maximum(demi(P[:, 0], np.full(len(P), y)) - marge, 1e-3)
        z, a = np.abs(P[:, 2]), .75 * limite
        z = np.where(z < a, z, a + (limite - a) * (1 - np.exp(-np.maximum(z - a, 0) / (limite - a))))
        return np.stack([P[:, 0], np.full(len(P), y), np.sign(P[:, 2]) * z], 1)
    return f


def carene(peau, y=.05, liston=.11, couleur=CARENE, bande=MARINE):
    peau.zone(y_inf(y), couleur=couleur)
    if liston:
        peau.zone(y_inf(liston), y_sup(y), couleur=bande)


def rouf(stations, mat="Clair", couleur=BLANC, m=26, rond=3.2):
    """Superstructure arrondie : (x, bas, haut, demi-largeur en bas, en haut) le long du bateau."""
    A = []
    a = np.linspace(0, np.pi, m)
    for x, y0, y1, l0, l1 in stations:
        c, s = np.sign(np.cos(a)) * np.abs(np.cos(a)) ** (2 / rond), np.abs(np.sin(a)) ** (2 / rond)
        A.append(np.stack([np.full(m, x), y0 + (y1 - y0) * s, c * (l0 + (l1 - l0) * s)], 1))
    P, N, I = lisser(*anneaux(A), 42)
    P, N, I, _ = affiner(P, N, I, P, .30)              # mailles assez fines pour y découper des vitres
    return Peau(P, N, I, mat, couleur)


def filieres(o, bords, haut, r=.012, lisses=(1., .55)):
    """Chandeliers et filières le long d'une ligne de pont."""
    bords = np.asarray(bords)
    for p in bords:
        o.ajouter("Metal", CHROME, *barre([p, p + [0, haut, 0]], r, 6))
    for k in lisses:
        o.ajouter("Metal", CHROME, *barre(bords + [0, haut * k, 0], r * (.9 if k == 1 else .6), 5))


def hors_bord(o, x, y, z=0., taille=1.):
    """Moteur hors-bord vertical ; (x, y) : haut du tableau."""
    def p(a):
        return np.array(a) * taille + [x, y, z]
    for (c, d, r), mat, couleur in (((( -.30, .33, 0), (.27, .22, .19), 3.2), "Sombre", (.05, .052, .056)), (((-.28, .16, 0), (.25, .07, .18), 3.5), "Metal", ACIER),
                                    (((-.30, -.78, 0), (.30, .075, .075), 2.2), "Sombre", (.05, .052, .056))):
        o.ajouter(mat, couleur, *galet(p(c), np.array(d) * taille, r, 20))
    P, I = anneaux([[p((-.30 + a, h, b)) for a, b in ((-.17 * k, 0), (-.06 * k, .075 * k), (.15 * k, .06 * k), (.20 * k, 0), (.15 * k, -.06 * k), (-.06 * k, -.075 * k))]
                    for h, k in ((.14, 1.15), (-.2, 1.), (-.5, .95), (-.78, .8))])
    o.ajouter("Sombre", (.05, .052, .056), P, I, lisse=50)
    o.ajouter("Sombre", (.05, .052, .056), *boite(p((-.34, -.56, 0)), np.array((.42, .022, .24)) * taille, .008))
    o.ajouter("Sombre", (.05, .052, .056), *prisme([p((-.40, -.80, 0))[:2], p((-.18, -.80, 0))[:2], p((-.30, -1.06, 0))[:2], p((-.42, -1.06, 0))[:2]], z - .012 * taille, z + .012 * taille))
    o.ajouter("Metal", ACIER, *boite(p((-.03, .0, 0)), np.array((.16, .34, .26)) * taille, .02))
    for k in range(3):
        a = k * 2 * np.pi / 3
        d, l = np.array([0, np.cos(a), np.sin(a)]), np.array([0, -np.sin(a), np.cos(a)])
        c = p((-.64, -.78, 0))
        A = [[c + taille * (d * q + l * w * u + np.array([1, 0, 0]) * (w * u * .7 + e)) for u, e in ((-1, -.006), (1, -.006), (1, .006), (-1, .006))]
             for q, w in ((.03, .03), (.10, .075), (.17, .045))]
        o.ajouter("Metal", ACIER, *anneaux(A))
    o.ajouter("Metal", ACIER, *barre([p((-.58, -.78, 0)), p((-.72, -.78, 0))], [.045 * taille, .02 * taille], 10))


def profil_porteur(corde, epais, n=9):
    """Demi-tour de section profilée (safran, quille) : points (x, z), bord d'attaque vers +X."""
    t = np.linspace(0, 1, n) ** 1.5
    e = epais * 2.6 * (.2969 * np.sqrt(t) - .126 * t - .3516 * t ** 2 + .2843 * t ** 3 - .1015 * t ** 4)
    x = corde * (.4 - t)
    return np.r_[np.stack([x, e], 1), np.stack([x, -e], 1)[-2:0:-1]]


def aileron(o, etages, mat="Sombre", couleur=CARENE):
    """Aileron immergé : (y, x du quart avant, corde, épaisseur)."""
    A = []
    for y, x, corde, e in etages:
        q = profil_porteur(corde, e)
        A.append(np.stack([q[:, 0] + x, np.full(len(q), y), q[:, 1]], 1))
    o.ajouter(mat, couleur, *anneaux(A), lisse=50)


def greement(o, xm, y0, y1, bome, ye, xe, zc, yc, arriere, etages):
    """Mât, bôme et grand-voile ferlée, génois roulé, barres de flèche et haubans."""
    o.ajouter("Metal", ALU, *barre([(xm, y0, 0), (xm, y0 + .6 * (y1 - y0), 0), (xm - .05, y1, 0)], [.095, .09, .06], 12))
    yb, l = bome
    o.ajouter("Metal", ALU, *barre([(xm - .12, yb, 0), (xm - l, yb + .05, 0)], .075, 10))
    A = []                                             # voile lovée dans son étui sur la bôme
    for i, t in enumerate(np.linspace(0, 1, 26)):
        a = np.arange(14) * 2 * np.pi / 14
        h = (.36 - .20 * t) * (.35 if i in (0, 25) else 1) * (1 + .05 * (i % 2))
        w = (.17 - .06 * t) * (.5 if i in (0, 25) else 1) * (1 + .06 * (i % 3 == 0))
        A.append(np.stack([np.full(14, xm - .16 - t * (l - .35)), yb + .06 + h + h * np.sin(a), w * np.cos(a) * (1 - .35 * np.sin(a))], 1))
    o.ajouter("Sombre", MARINE, *anneaux(A), lisse=70)
    haut = np.array([xm - .02, y0 + (y1 - y0) * .93, 0])
    pied = np.array([xe, ye, 0])
    o.ajouter("Metal", HAUBAN, *barre([pied, haut], .008, 5))
    d = haut - pied
    o.ajouter("Clair", VOILE, *barre([pied + d * k for k in (.03, .06, .4, .8, .95)], [.03, .085, .10, .06, .025], 10))
    o.ajouter("Sombre", MARINE, *barre([pied + d * k for k in (.045, .06, .35)], [.045, .089, .1035], 10))
    o.ajouter("Sombre", PLASTIQUE, *tour([(.09, 0), (.10, .03), (.10, .11), (.09, .14)], 14, "y", pied))
    for s in (-1, 1):
        points = [np.array([xm - .25, yc, s * zc])]
        for k, w in etages:
            y = y0 + (y1 - y0) * k
            bout = np.array([xm - .22, y + .06, s * w])
            o.ajouter("Metal", ALU, *barre([(xm, y, 0), bout], [.035, .02], 6))
            points.append(bout)
        points.append(np.array([xm - .02, y0 + (y1 - y0) * .97, 0]))
        o.ajouter("Metal", HAUBAN, *barre(points, .008, 5))
        o.ajouter("Metal", HAUBAN, *barre([(xm + .15, yc, s * (zc - .05)), (xm, y0 + (y1 - y0) * etages[0][0] - .1, 0)], .007, 5))
        if arriere:
            o.ajouter("Metal", HAUBAN, *barre([(arriere[0], arriere[1], s * arriere[2]), (xm - .05, y1 - .05, 0)], .007, 5))
    o.ajouter("Sombre", PLASTIQUE, *barre([(xm - .05, y1 - .02, 0), (xm - .05, y1 + .35, 0)], .008, 5))
    o.ajouter("Lampe", PHARE, *tour([(.03, 0), (.035, .06), (.02, .09)], 10, "y", (xm - .05, y1, .06)))


def barre_a_roue(o, x, y, z, r):
    c = np.array([x, y, z])
    a = np.linspace(0, 2 * np.pi, 29)
    o.ajouter("Metal", CHROME, *barre(c + np.stack([.10 * np.sin(a), r * np.sin(a), r * np.cos(a)], 1), .014, 6))
    for k in range(5):
        b = k * 2 * np.pi / 5
        o.ajouter("Metal", CHROME, *barre([c, c + [.10 * np.sin(b), r * np.sin(b), r * np.cos(b)]], .008, 5))


def voilier(o):
    h = suite([(-6, 1.02), (0, 1.06), (6, 1.28)])
    peau, demi = coque([(0, 1.50), (.25, 1.86), (.5, 1.95), (.7, 1.66), (.86, .98), (.95, .42), (1, .0)], [(0, 1.02), (.5, 1.06), (1, 1.28)],
                       [(0, .02), (.2, -.28), (.5, -.55), (.8, -.42), (1, -.10)], [(-.5, 5.35), (0, 5.72), (1.3, 6.0)], [(-.3, -5.55), (0, -5.75), (1.1, -6.0)],
                       plein=[(0, 3.2), (.5, 2.9), (.8, 2.0), (1, 1.5)], fin=(.50, .78))
    carene(peau)
    pont = pont_seul(h)
    zp = peau.zone(lambda P: np.abs(P[:, 2]) - demi(P[:, 0], h(P[:, 0])) + .05, pont, mat="Clair", couleur=ANTIDERAPANT, creux=.012, paroi=("Clair", BLANC))
    a = peau.zone(dans([(-5.98 + .55, -1.12, .12), (-1.55, -1.12, .12), (-1.55, 1.12, .12), (-5.98 + .55, 1.12, .12)], "x", "z"), pont, mat="Clair", couleur=TECK, forme=plan_a(1, .86),
                  paroi=("Clair", BLANC), sur=(zp,))
    peau.zone(dans([(-5.98 + .55, -.52, .08), (-1.75, -.42, .08), (-1.75, .42, .08), (-5.98 + .55, .52, .08)], "x", "z"), pont, mat="Clair", couleur=TECK, forme=plan_a(1, .46),
              paroi=("Clair", BLANC), sur=(a,))
    for x in (3.6, 2.6, -.3, -2.6):                    # hublots de coque
        peau.zone(dans([(x, .56, .06), (x + .75, .56, .06), (x + .75, .72, .06), (x, .72, .06)]), z_sup(.5), mat="Verre", couleur=VITRE, creux=.012, sur=(0,))
    peau.poser(o)
    r = rouf([(x, .95, float(h(x)) + .02 + g, w, w * .80) for x, g, w in
                 ((-1.62, .30, 1.12), (-1.6, .50, 1.18), (-1.0, .56, 1.26), (0, .54, 1.28), (1.0, .47, 1.18), (2.0, .34, .98), (2.8, .18, .74), (3.3, .05, .5), (3.35, .0, .45))])
    r.zone(dans([(-1.2, 1.19, .05), (.9, 1.21, .05), (2.0, 1.27, .03), (.9, 1.42, .1), (-1.2, 1.46, .06)]), z_sup(.5), mat="Verre", couleur=VITRE, creux=.008)
    r.poser(o)
    for x, y, l in ((.3, 1.62, .5), (2.05, 1.51, .55), (4.2, 1.26, .55)):
        o.ajouter("Clair", BLANC, *boite((x, y - .01, 0), (l, .05, l), .015))
        o.ajouter("Verre", VITRE, *boite((x, y + .005, 0), (l - .08, .05, l - .08), .01))
    r = rouf([(x, 1.35, y, w, w * .82) for x, y, w in ((-1.98, 2.10, 1.14), (-1.9, 2.16, 1.17), (-1.5, 2.18, 1.18), (-1.15, 2.10, 1.14), (-.80, 1.72, 1.04), (-.68, 1.52, 1.0))],
             "Sombre", MARINE, rond=2.8)               # capote de descente
    r.zone(lambda P: arrondi(.05, np.abs(P[:, 2]) - .62, 1.64 - P[:, 1], P[:, 1] - 2.00), x_sup(-1.2), mat="Verre", couleur=VITRE, creux=.004)
    r.poser(o)
    aileron(o, [(-.42, .15, 2.1, .13), (-1.0, .05, 1.75, .12), (-1.75, -.10, 1.45, .11)])
    o.ajouter("Sombre", CARENE, *galet((-.15, -1.86, 0), (1.25, .17, .22), 2.1, 20))
    aileron(o, [(-.05, -4.95, .62, .06), (-.8, -5.0, .52, .05), (-1.5, -5.05, .36, .035)])
    greement(o, .75, 1.5, 17.6, (2.95, 5.0), 1.36, 5.72, 1.72, 1.10, (-5.6, 1.1, 1.05), ((.33, 1.05), (.64, .75)))
    for s in (-1, 1):
        x = np.array([-5.3, -3.9, -2.4, -.9, .7, 2.2, 3.6, 4.7])
        filieres(o, livet(demi, h, x, s, .07), .62)
        t = livet(demi, h, np.array([4.7, 5.3, 5.75]), s, .06)
        o.ajouter("Metal", CHROME, *barre(courbe([t[0] + [0, .62, 0], t[1] + [0, .66, 0], [5.98, 1.95, s * .10], [6.0, 1.95, 0]], 16), .014, 7))
        o.ajouter("Metal", CHROME, *barre([t[1], t[1] + [0, .66, 0]], .013, 6))
        o.ajouter("Metal", CHROME, *barre(courbe([[-5.3, 1.64, s * 1.45], [-5.75, 1.66, s * 1.35], [-5.85, 1.66, s * .55]], 12), .014, 7))
        for z in (1.35, .55):
            o.ajouter("Metal", CHROME, *barre([(-5.80, 1.02, s * z), (-5.80, 1.66, s * z)], .013, 6))
        o.ajouter("Sombre", PLASTIQUE, *barre(livet(demi, h, np.linspace(-5.95, 5.9, 30), s, .0, -.06), .025, 6))
        barre_a_roue(o, -4.55, 1.35, s * .70, .42)
        o.ajouter("Clair", BLANC, *boite((-4.48, .92, s * .70), (.18, .90, .24), .05))
        for x in (-2.0, -3.4):
            o.ajouter("Metal", CHROME, *tour([(.085, 0), (.06, .05), (.055, .10), (.075, .15), (.06, .17)], 14, "y", (x, 1.04, s * 1.28)))
    o.ajouter("Metal", ACIER, *barre([(5.6, 1.33, 0), (6.03, 1.30, 0), (6.08, 1.02, 0)], .03, 6))
    o.ajouter("Clair", TECK, *boite((-3.55, 1.12, 0), (1.1, .05, .5), .015))
    o.ajouter("Clair", BLANC, *boite((-3.55, .78, 0), (.18, .66, .12), .03))


def catamaran(o):
    h = suite([(-6.5, .95), (-5.4, 1.05), (-4.9, 1.52), (0, 1.56), (6.5, 1.66)])
    zc = 2.72
    for s in (-1, 1):
        peau, demi = coque([(0, .62), (.2, .78), (.5, .86), (.75, .74), (.92, .36), (1, .0)], [(0, .55), (.06, .62), (.10, 1.0), (.13, 1.50), (.5, 1.56), (1, 1.68)],
                           [(0, -.02), (.25, -.40), (.5, -.62), (.85, -.55), (1, -.35)], [(-.6, 6.05), (0, 6.25), (1.7, 6.5)], [(-.4, -6.35), (1.6, -6.5)],
                           plein=[(0, 3.4), (.5, 3.2), (.85, 2.2), (1, 1.6)], fin=(.78, 1.19))
        peau.P[:, 2] += s * zc
        carene(peau)
        for x in (-3.6, -1.4, .9, 3.1):
            peau.zone(dans([(x, .85, .08), (x + 1.1, .85, .08), (x + 1.1, 1.12, .08), (x, 1.12, .08)]), lambda P: .3 - s * (P[:, 2] - s * zc), mat="Verre", couleur=VITRE, creux=.012, sur=(0,))
        peau.zone(lambda P: np.abs(P[:, 2] - s * zc) - demi(P[:, 0], h(P[:, 0])) + .07, pont_seul(h), x_sup(-4.9), mat="Clair", couleur=ANTIDERAPANT, creux=.01, paroi=("Clair", BLANC), sur=(0,))
        peau.poser(o)
        aileron(o, [(-.45, .1, 2.2, .14), (-1.15, .0, 1.7, .12)])
        P, I = (o.m["Sombre"][-1][0] + [0, 0, s * zc], o.m["Sombre"][-1][2])
        o.m["Sombre"][-1] = (P, *o.m["Sombre"][-1][1:])
        aileron(o, [(-.1, -5.2, .5, .05), (-1.05, -5.2, .36, .04)])
        o.m["Sombre"][-1] = (o.m["Sombre"][-1][0] + [0, 0, s * zc], *o.m["Sombre"][-1][1:])
        x = np.array([-4.5, -3.0, -1.4, .2, 1.8, 3.4, 4.8, 5.9])
        b = livet(demi, h, x, s, .08)
        b[:, 2] = s * (zc + np.abs(b[:, 2]))
        filieres(o, b, .62)
        o.ajouter("Metal", CHROME, *barre(courbe([b[-1] + [0, .62, 0], [6.42, 2.32, s * zc], [6.05, 2.30, s * (zc - .28)], [5.75, 2.28, s * (zc - .32)]], 14), .014, 7))
        o.ajouter("Metal", CHROME, *barre([[5.75, 1.64, s * (zc - .32)], [5.75, 2.28, s * (zc - .32)]], .013, 6))
        for k in range(4):                             # marches des jupes
            o.ajouter("Clair", TECK, *boite((-6.18 + .30 * k, .62 + .235 * k, s * zc), (.34, .06, 1.0), .02))
            o.ajouter("Clair", BLANC, *boite((-6.10 + .30 * k + .06, .50 + .235 * k, s * zc), (.34, .22, 1.06), .03))
    # nacelle, roof panoramique et taud rigide
    P, I = prisme([(-5.0, 1.30, .10), (-5.0, .90, .20), (-4.4, .76, .3), (2.2, .74, .5), (3.15, 1.15, .4), (3.2, 1.56, .10)] + [(-5.0, 1.56, .05)], -2.3, 2.3)
    o.ajouter("Clair", BLANC, P, I)
    r = rouf([(x, 1.40, y, w, w * k) for x, y, w, k in ((-2.05, 2.86, 2.45, .90), (-2.0, 2.95, 2.5, .92), (-.6, 3.02, 2.55, .91), (.8, 2.98, 2.50, .88), (1.6, 2.72, 2.40, .84), (2.4, 2.18, 2.2, .82),
                                                       (3.0, 1.72, 2.0, .82), (3.15, 1.56, 1.9, .82))], rond=4.5, m=34)
    for f in (z_sup(1.7), x_sup(1.35)):
        r.zone(lambda P: arrondi(.08, 1.86 - P[:, 1], P[:, 1] - 2.60 + .0 * P[:, 0], P[:, 0] - 2.35, -1.75 - P[:, 0]), f, mat="Verre", couleur=VITRE, creux=.01, sur=(0,))
    r.poser(o)
    o.ajouter("Verre", VITRE, *boite((-2.06, 2.12, 0), (.05, 1.35, 3.4), .01))
    P, I = prisme([(-5.35, -2.45, .4), (-1.6, -2.5, .1), (-1.6, 2.5, .1), (-5.35, 2.45, .4)], 2.94, 3.07, "y", biseau=.035)
    o.ajouter("Clair", BLANC, P, I)
    for s in (-1, 1):
        for x in (-4.95, -3.4):
            o.ajouter("Metal", CHROME, *barre([(x, 1.5, s * 2.25), (x + .06, 2.96, s * 2.3)], .035, 8))
        o.ajouter("Clair", BLANC, *boite((-3.5, 1.72, s * 2.05), (2.6, .36, .62), .06))
        o.ajouter("Sombre", MARINE, *boite((-3.5, 1.94, s * 2.05), (2.5, .10, .56), .03))
        o.ajouter("Sombre", PLASTIQUE, *boite((4.65, 1.44, s * .93), (2.85, .025, 1.80), 0))   # filets avant
    o.ajouter("Clair", BLANC, *boite((-4.75, 1.72, 0), (.55, .36, 3.0), .06))
    o.ajouter("Sombre", MARINE, *boite((-4.75, 1.94, 0), (.5, .10, 2.9), .03))
    o.ajouter("Clair", TECK, *boite((-3.6, 2.12, .4), (1.2, .05, 1.5), .02))
    o.ajouter("Clair", BLANC, *boite((-3.6, 1.8, .4), (.2, .6, .2), .03))
    o.ajouter("Metal", ALU, *barre([(6.05, 1.44, -2.65), (6.05, 1.44, 2.65)], .11, 12))
    o.ajouter("Clair", BLANC, *boite((4.7, 1.45, 0), (2.8, .10, .34), .03))
    greement(o, 1.05, 2.9, 19.2, (4.1, 5.9), 1.62, 6.0, 3.3, 1.56, None, ((.42, 1.3),))
    barre_a_roue(o, -2.55, 2.35, 1.6, .40)
    o.ajouter("Metal", CHROME, *barre([(-5.1, 1.5, -1.6), (-5.9, 2.3, -1.6)], .035, 8))
    o.ajouter("Metal", CHROME, *barre([(-5.1, 1.5, 1.6), (-5.9, 2.3, 1.6)], .035, 8))
    A = [np.stack([np.full(16, 0) + -5.95 + .55 * np.cos(np.arange(16) * np.pi / 8) * k, 1.95 + .22 * np.sin(np.arange(16) * np.pi / 8) * k, np.full(16, z)], 1)
         for z, k in ((-1.65, .2), (-1.5, .8), (-1.0, 1), (0, 1), (1.0, 1), (1.4, .75), (1.62, .2))]
    o.ajouter("Sombre", (.10, .105, .11), *anneaux(A), lisse=60)      # annexe pneumatique sous bossoirs


def vedette(o):
    h = suite([(-4, .88), (0, .98), (4, 1.32)])
    peau, demi = coque([(0, 1.20), (.3, 1.32), (.55, 1.34), (.75, 1.10), (.9, .60), (1, 0)], [(0, .88), (.5, .98), (1, 1.34)], [(0, -.42), (.6, -.45), (.85, -.25), (1, .30)],
                       [(-.4, 2.8), (0, 3.15), (.6, 3.65), (1.35, 4.0)], [(-.5, -3.62), (.9, -3.70)], bouchain=[(0, -.08, .90), (.5, .02, .88), (.8, .28, .70), (1, .62, .5)], m=15)
    carene(peau, .10, .17)
    pont = pont_seul(h)
    peau.zone(dans([(-3.25, -.98, .12), (-.12, -1.04, .06), (-.12, 1.04, .06), (-3.25, .98, .12)], "x", "z"), pont, mat="Clair", couleur=ANTIDERAPANT, forme=fond_de_coque(demi, .28, .12), paroi=("Clair", BLANC))
    peau.poser(o)
    # cabine avant et poste sous taud rigide
    r = rouf([(x, .90, y, w, w * .84) for x, y, w in ((-.22, 1.30, .82), (-.2, 1.52, .90), (.4, 1.50, .92), (1.2, 1.44, .85), (2.0, 1.36, .66), (2.6, 1.28, .44), (2.9, 1.20, .3))])
    r.zone(dans([(.15, 1.16, .05), (1.5, 1.18, .05), (1.2, 1.32, .05), (.15, 1.36, .05)]), z_sup(.4), mat="Verre", couleur=VITRE, creux=.008)
    r.poser(o)
    o.ajouter("Verre", VITRE, *boite((1.75, 1.42, 0), (.46, .05, .46), .015))
    o.ajouter("Clair", BLANC, *boite((-.35, .88, 0), (.55, 1.2, 1.5), .08))
    for z0, z1 in ((-.80, -.03), (.03, .80)):          # pare-brise incliné
        A = [[(x, y, z) for z in (z0 * k, z1 * k)] + [(x - .03, y + .01, z) for z in (z1 * k, z0 * k)] for x, y, k in ((.32, 1.50, 1.), (-.10, 2.12, .92))]
        o.ajouter("Verre", VITRE, *anneaux(A), lisse=20)
    for s in (-1, 1):
        A = [[(x, 1.50 + (0 if x > -.6 else .02), s * (.84 + e)) for e in (0, .02)] + [(x - .34 * (x > -.6), y, s * (.77 + e)) for e in (.02, 0)] for x, y in ((.30, 2.12), (-.95, 2.12))]
        o.ajouter("Verre", VITRE, *anneaux(A), lisse=20)
        o.ajouter("Clair", BLANC, *barre([(.36, 1.46, s * .84), (-.08, 2.16, s * .77)], .028, 8))
        o.ajouter("Clair", BLANC, *barre([(-1.0, .9, s * .92), (-1.12, 2.18, s * .80)], .030, 8))
        o.ajouter("Clair", BLANC, *barre([(-2.05, .9, s * .95), (-1.75, 2.18, s * .82)], .030, 8))
        filieres(o, livet(demi, h, np.array([.6, 1.5, 2.4, 3.1, 3.55]), s, .07), .42, .013, (1.,))
        o.ajouter("Metal", CHROME, *barre(courbe([livet(demi, h, np.array([3.55]), s, .07)[0] + [0, .42, 0], [3.92, 1.72, s * .08], [3.94, 1.72, 0]], 10), .013, 6))
        o.ajouter("Sombre", PLASTIQUE, *barre(livet(demi, h, np.linspace(-3.68, 3.985, 26), s, -.005, -.04), .03, 8))
        for x in (-1.0, -2.2):
            o.ajouter("Metal", CHROME, *barre([(x, 2.24, s * .5), (x - .16, 2.62, s * .5)], .024, 8))
        o.ajouter("Clair", BLANC, *boite((-1.05, .62, s * .42), (.50, .60, .50), .06))
        o.ajouter("Sombre", (.10, .105, .11), *boite((-1.05, .98, s * .42), (.50, .14, .50), .05))
        o.ajouter("Sombre", (.10, .105, .11), *boite((-1.32, 1.24, s * .42), (.10, .46, .48), .04))
    o.ajouter("Clair", BLANC, *boite((-.95, 2.21, 0), (2.25, .085, 1.90), .035))
    o.ajouter("Metal", CHROME, *barre(courbe([(-.4, 2.25, -.5), (-.55, 2.65, -.4), (-.55, 2.65, .4), (-.4, 2.25, .5)], 16), .02, 8))
    o.ajouter("Clair", BLANC, *tour([(.20, 0), (.24, .05), (.22, .15), (.10, .19)], 18, "y", (-.55, 2.67, 0)))
    o.ajouter("Clair", BLANC, *boite((-3.05, .62, 0), (.42, .66, 1.9), .05))
    barre_a_roue(o, -.68, 1.32, .42, .17)
    for z in (-.42, .42):
        hors_bord(o, -3.68, .52, z, .95)


def poti_marara(o):
    """Bateau de pêche polynésien : étrave haute, poste de pilotage debout tout à l'avant, manche vertical, un gros hors-bord."""
    h = suite([(-3.1, .66), (0, .80), (1.8, 1.12), (3.2, 1.42)])
    peau, demi = coque([(0, .88), (.3, 1.00), (.6, 1.03), (.8, .84), (.92, .50), (1, 0)], [(0, .66), (.45, .80), (.75, 1.10), (1, 1.42)], [(0, -.30), (.6, -.36), (.85, -.15), (1, .45)],
                       [(-.35, 1.9), (0, 2.35), (.7, 2.95), (1.42, 3.25)], [(-.4, -2.62), (.7, -2.72)], bouchain=[(0, .00, .84), (.5, .08, .82), (.8, .38, .66), (1, .8, .5)], m=15)
    carene(peau, .10, None)
    peau.zone(lambda P: P[:, 1] - h(P[:, 0]) + .16, lambda P: h(P[:, 0]) - .24 - P[:, 1], mat="Clair", couleur=BLANC, sur=(0,))
    a = peau.zone(lambda P: np.abs(P[:, 2]) - demi(P[:, 0], h(P[:, 0])) + .001, y_sup(.60), lambda P: h(P[:, 0]) - .004 - P[:, 1], mat="Clair", couleur=(.50, .56, .55), sur=(0,))
    peau.zone(lambda P: np.maximum(dans([(-2.25, -1.2, .02), (.85, -1.2, .02), (.85, 1.2, .02), (-2.25, 1.2, .02)], "x", "z")(P), np.abs(P[:, 2]) - demi(P[:, 0], h(P[:, 0])) + .10), pont_seul(h),
              mat="Clair", couleur=(.50, .56, .55), forme=fond_de_coque(demi, .20, .07), paroi=("Clair", (.50, .56, .55)), sur=(a,))
    peau.zone(dans([(1.18, -.44, .10), (2.02, -.36, .10), (2.02, .36, .10), (1.18, .44, .10)], "x", "z"), pont_seul(h), mat="Clair", couleur=(.50, .56, .55), forme=fond_de_coque(demi, .42, .07),
              paroi=("Clair", (.50, .56, .55)), sur=(a,))
    peau.poser(o)
    # hiloire et pupitre du poste avant, manche de direction, main courante
    P, I = prisme([(2.02, 1.10, .02), (2.18, 1.12, .02), (2.06, 1.72, .05), (1.98, 1.72, .03)], -.36, .36, biseau=.015)
    o.ajouter("Peinture", PLEIN, P, I)
    o.ajouter("Verre", VITRE, *prisme([(2.045, 1.70), (2.065, 1.70), (2.015, 1.86), (1.995, 1.86)], -.34, .34))
    for s in (-1, 1):
        o.ajouter("Peinture", PLEIN, *prisme([(1.14, 1.02, .02), (2.08, 1.08, .02), (2.03, 1.55, .05), (1.14, 1.26, .06)], s * .42, s * .455, biseau=.008))
        o.ajouter("Metal", CHROME, *barre(courbe([(1.15, 1.24, s * .438), (1.16, 1.40, s * .438), (1.45, 1.52, s * .438), (1.95, 1.68, s * .40)], 14), .015, 7))
        o.ajouter("Sombre", PNEU, *barre(livet(demi, h, np.linspace(-2.68, 3.235, 24), s, -.006, -.045), .028, 7))
        for x in (-1.9, -1.2):
            o.ajouter("Metal", CHROME, *barre([(x, .70, s * .93), (x - .10, 1.08, s * .99)], .022, 8))
    o.ajouter("Metal", CHROME, *barre([(1.66, .42, .16), (1.64, 1.36, .16)], .018, 8))
    o.ajouter("Sombre", PNEU, *galet((1.64, 1.40, .16), (.032, .055, .032), 2, 12))
    o.ajouter("Clair", (.50, .56, .55), *boite((.62, .55, 0), (.30, .06, 1.72), .015))
    o.ajouter("Clair", (.50, .56, .55), *boite((-2.05, .52, 0), (.34, .06, 1.60), .015))
    P, I = boite((-.55, .42, 0), (.95, .44, .52), .035)  # glacière
    o.ajouter("Clair", BLANC, P, I)
    o.ajouter("Clair", (.10, .22, .40), *boite((-.55, .665, 0), (.99, .07, .56), .02))
    o.ajouter("Sombre", (.33, .02, .01), *boite((-1.45, .33, .45), (.42, .26, .26), .03))   # nourrice d'essence
    for k, z in enumerate((-.84, -.78)):               # cannes et harpon rangés le long du bord
        o.ajouter("Clair", TECK, *barre([(-1.9, .74 + .03 * k, z), (1.1, 1.02 + .03 * k, z + .05)], .014, 6))
    o.ajouter("Metal", CHROME, *boite((2.75, 1.33, 0), (.16, .03, .05), .01))
    hors_bord(o, -2.68, .42, 0., .95)


def barque(o):
    h = suite([(-2.25, .46), (0, .48), (2.25, .74)])
    peau, demi = coque([(0, .72), (.35, .85), (.6, .84), (.85, .52), (1, 0)], [(0, .46), (.5, .48), (1, .74)], [(0, -.10), (.5, -.16), (.85, -.08), (1, .22)],
                       [(-.15, 1.65), (.3, 2.08), (.75, 2.25)], [(-.15, -2.12), (.5, -2.25)], bouchain=[(0, -.02, .82), (.5, -.02, .80), (.8, .14, .7), (1, .4, .6)], n=40)
    carene(peau, .03, None, couleur=(.05, .055, .06))
    peau.zone(lambda P: np.maximum.reduce([np.abs(P[:, 2]) - demi(P[:, 0], h(P[:, 0])) + .035, P[:, 0] - 1.22, -2.02 - P[:, 0]]), pont_seul(h), mat="Clair", couleur=GRIS,
              forme=fond_de_coque(demi, .07, .035), paroi=("Clair", GRIS))
    peau.poser(o)
    for x in (-1.45, -.35, .75):
        l = float(demi(np.array([x - .13, x + .13]), np.array([.32, .32])).min())
        o.ajouter("Clair", TECK, *boite((x, .34, 0), (.26, .035, 2 * l - .05), .01))
    for s in (-1, 1):
        o.ajouter("Sombre", PNEU, *barre(livet(demi, h, np.linspace(-2.23, 2.22, 22), s, .0, -.02), .022, 7))
        o.ajouter("Metal", CHROME, *barre([(.25, .46, s * .825), (.25, .60, s * .825)], .012, 6))
        o.ajouter("Clair", TECK, *barre([(-1.75, .385, s * .34), (.55, .385, s * .40)], .02, 8))      # avirons couchés sur les bancs
        o.ajouter("Clair", TECK, *boite((.72, .385, s * .405), (.52, .02, .13), .008))
    for x in np.linspace(-1.8, 1.0, 7):                # varangues
        l = float(demi(np.array([x - .02, x + .02]), np.array([.06, .06])).min())
        o.ajouter("Clair", GRIS, *boite((x, .08, 0), (.04, .04, 2 * l - .10), .008))
    hors_bord(o, -2.2, .40, 0., .62)


def rang_de_vitres(o, x0, x1, y, z, large, haut, pas):
    """Fenêtres en saillie de 2 cm le long d'un flanc."""
    for x in np.arange(min(x0, x1) + pas / 2, max(x0, x1), pas):
        o.ajouter("Verre", VITRE, *boite((x, y, z), (large, haut, .06), .02))


def garde_corps(o, points, haut=1.05, pas=1.8, r=.022):
    p = np.array(points, "f8")
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    q = np.stack([np.interp(np.linspace(0, s[-1], max(2, int(s[-1] / pas) + 1)), s, p[:, k]) for k in range(3)], 1)
    for a in q:
        o.ajouter("Clair", BLANC, *barre([a, a + [0, haut, 0]], r, 4))
    for k in (1, .66, .33):
        o.ajouter("Clair", BLANC, *barre(p + [0, haut * k, 0], r * (1.2 if k == 1 else .7), 4))


def ferry(o):
    """Transbordeur catamaran : pont voitures fermé, deux ponts passagers, passerelle, rampe arrière."""
    zc = 5.7
    for s in (-1, 1):
        peau, _ = coque([(0, 2.0), (.3, 2.25), (.65, 2.2), (.85, 1.4), (.95, .6), (1, .0)], [(0, 4.2), (1, 4.6)], [(0, -1.2), (.3, -2.2), (.8, -2.1), (1, -1.2)],
                           [(-2, 28.5), (0, 30), (4.6, 32.4)], [(-2, -31.8), (4, -32.4)], plein=[(0, 5), (.6, 4), (1, 1.8)], n=40, bouge=0.)
        peau.P[:, 2] += s * zc
        carene(peau, .45, .75, bande=(.02, .06, .16))
        peau.poser(o)
        for k in range(5):
            o.ajouter("Sombre", PNEU, *boite((-27 + k * 11.5, 2.9, s * 7.98), (9.5, .22, .16), .05))
    # tunnel, pont garage et son avancée
    o.ajouter("Peinture", PLEIN, *prisme([(-31.6, 2.2, .3), (-31.6, 5.2, .1), (24.5, 5.2, .3), (28.6, 4.5, .5), (24, 2.5, 1.5), (18, 1.9, 1.)], -7.75, 7.75, biseau=.12))
    P, I = prisme([(-31.2, -7.85, .3), (16, -7.85, 7), (26.2, -3.4, 5), (26.2, 3.4, 5), (16, 7.85, 7), (-31.2, 7.85, .3)], 5.0, 7.9, "y", biseau=.10)
    o.ajouter("Peinture", PLEIN, P, I)
    P, I = prisme([(-24, -7.5, .4), (13, -7.5, 6), (22.6, -3.2, 5), (22.6, 3.2, 5), (13, 7.5, 6), (-24, 7.5, .4)], 7.8, 10.6, "y", biseau=.10)
    o.ajouter("Clair", BLANC, P, I)
    for y, z, a, b in ((6.75, 7.86, -26, 14.5), (9.35, 7.51, -21.5, 11.5)):
        for s in (-1, 1):
            o.ajouter("Sombre", (.02, .05, .13), *boite(((a + b) / 2, y, s * (z - .02)), (b - a + .8, 1.35, .06), .02))
            rang_de_vitres(o, a, b, y, s * (z + .01), 1.55, 1.05, 1.85)
    for x0, x1, xa, z0, z1, y in ((17.2, 16, 26.23, 7.88, 3.4, 6.25), (14.2, 13, 22.63, 7.53, 3.2, 8.85)):       # baies panoramiques
        P, I = prisme([(x0 - 8, -z0 + .5), (x1, -z0, 7 if y < 7 else 6), (xa, -z1, 5), (xa, z1, 5), (x1, z0, 7 if y < 7 else 6), (x0 - 8, z0 - .5)], y, y + 1.05, "y")
        o.ajouter("Verre", VITRE, P, I)
        for z in np.linspace(-2.4, 2.4, 5):
            o.ajouter("Clair", BLANC, *boite((xa, y + .52, z), (.08, 1.05, .12)))
    # passerelle vitrée
    P, I = prisme([(6.5, -4.9, .3), (13.5, -4.9, 2), (15.8, -2.4, 2), (15.8, 2.4, 2), (13.5, 4.9, 2), (6.5, 4.9, .3)], 10.5, 13.1, "y", biseau=.10)
    o.ajouter("Clair", BLANC, P, I)
    P, I = prisme([(8.6, -4.95, .3), (13.55, -4.95, 2), (15.86, -2.42, 2), (15.86, 2.42, 2), (13.55, 4.95, 2), (8.6, 4.95, .3)], 11.45, 12.5, "y", biseau=.02)
    o.ajouter("Verre", VITRE, P, I)
    P, I = prisme([(6.2, -5.3, .3), (13.8, -5.3, 2), (16.3, -2.6, 2), (16.3, 2.6, 2), (13.8, 5.3, 2), (6.2, 5.3, .3)], 13.05, 13.3, "y", biseau=.06)
    o.ajouter("Clair", BLANC, P, I)
    for k in range(9):
        a = np.linspace(-1, 1, 9)[k]
        o.ajouter("Clair", BLANC, *barre([(15.9, 11.4, a * 2.3), (15.9, 12.55, a * 2.3)], .045, 4))
    for x, y, zs in ((-24.01, 9.35, (-5.6, -3.7, 3.7, 5.6)), (6.49, 12.0, (-3.4, 3.4))):       # arrière des salons et de la passerelle
        for z in zs:
            o.ajouter("Verre", VITRE, *boite((x, y, z), (.07, .95, 1.5), .02))
        for s in (-1, 1):
            o.ajouter("Sombre", (.10, .11, .12), *boite((x, y - .40, s * .95), (.08, 2.0, .9), .02))
    # rampe arrière relevée
    o.ajouter("Sombre", (.09, .095, .10), *boite((-31.45, 5.0, 0), (.5, 5.0, 10.4), .08))
    for z in np.linspace(-4.6, 4.6, 8):
        o.ajouter("Metal", ACIER, *boite((-31.78, 5.0, z), (.22, 4.8, .22), .04))
    for s in (-1, 1):
        o.ajouter("Metal", ACIER, *barre([(-31.6, 7.4, s * 5.4), (-30.2, 9.9, s * 5.6)], .06, 6))
        o.ajouter("Clair", BLANC, *boite((-29.9, 9.0, s * 5.9), (.9, 2.4, .9), .08))
        # cheminées, radeaux, canot, garde-corps
        P, I = prisme([(-19.5, 10.5), (-15.0, 10.5), (-15.6, 13.6, .5), (-18.9, 14.1, .4)], s * 4.6, s * 6.4, biseau=.15)
        o.ajouter("Peinture", PLEIN, P, I)
        o.ajouter("Sombre", PLASTIQUE, *boite((-17.2, 13.95, s * 5.5), (2.6, .5, 1.3), .1))
        for k in range(3):
            o.ajouter("Metal", ACIER, *barre([(-16.4 - .8 * k, 14.0, s * 5.5), (-16.5 - .8 * k, 14.7, s * 5.5)], .17, 10))
        for k in range(5):
            o.ajouter("Clair", BLANC, *barre([(-12.5 + 2.2 * k, 11.15, s * 7.0), (-12.4 + 2.2 * k, 11.15, s * 7.0), (-11.1 + 2.2 * k, 11.15, s * 7.0), (-11.0 + 2.2 * k, 11.15, s * 7.0)], [.28, .38, .38, .28], 12))
            o.ajouter("Metal", ACIER, *boite((-11.75 + 2.2 * k, 10.75, s * 7.0), (1.0, .35, .5), .04))
        garde_corps(o, [(-23.8, 10.6, s * 5.0), (-23.8, 10.6, s * 7.35), (12.4, 10.6, s * 7.35), (15.5, 10.6, s * 6.4), (18, 10.6, s * 5.2)])
        garde_corps(o, [(-31.0, 7.9, s * 5.6), (-31.0, 7.9, s * 7.7), (-24.2, 7.9, s * 7.7)])
        garde_corps(o, [(26.6, 5.1, s * 3.2), (28.2, 4.6, s * 1.6), (28.4, 4.55, 0)], pas=1.4)
    # taud arrière, bancs du pont supérieur, mât radar
    o.ajouter("Clair", BLANC, *boite((-6.0, 13.0, 0), (17.5, .16, 11.0), .05))
    for x in np.linspace(-14.2, 2.2, 6):
        for z in (-5.2, 5.2):
            o.ajouter("Clair", BLANC, *barre([(x, 10.55, z), (x, 12.95, z)], .06, 6))
    for x in np.linspace(-13, 1, 8):
        for z in (-2.6, 2.6):
            o.ajouter("Sombre", (.02, .06, .16), *boite((x, 11.0, z), (.45, .10, 3.6), .03))
            o.ajouter("Sombre", (.02, .06, .16), *boite((x - .24, 11.3, z), (.08, .55, 3.6), .03))
    for s in (-1, 1):
        o.ajouter("Clair", BLANC, *barre([(9.2, 13.2, s * 1.1), (8.4, 17.6, s * .25)], .10, 8))
    o.ajouter("Clair", BLANC, *barre([(8.4, 13.2, 0), (8.35, 19.2, 0)], [.12, .05], 8))
    for y, l in ((15.2, 2.2), (16.8, 1.5)):
        o.ajouter("Clair", BLANC, *boite((8.75, y, 0), (.8, .08, 1.6), .02))
        o.ajouter("Clair", BLANC, *boite((8.95, y + .32, 0), (.16, .14, l), .04))
    o.ajouter("Clair", BLANC, *galet((10.6, 13.95, 2.6), (.55, .65, .55), 2, 18))
    for s, c in ((-1, FEU), (1, (.02, .75, .12))):
        o.ajouter("Lampe", c, *boite((14.4, 12.95, s * 4.75), (.35, .22, .15), .03))
    o.ajouter("Lampe", PHARE, *tour([(.12, 0), (.14, .22), (.08, .28)], 10, "y", (8.36, 19.1, 0)))


def caisson(o, x, y, z, couleur, long=6.058):
    """Conteneur simplifié pour les piles."""
    H, l = 2.591, 2.438
    o.ajouter("Clair", couleur, *boite((x, y + H / 2, z), (long - .06, H - .06, l - .08), 0))
    n = int(long / .45)
    for s in (-1, 1):
        for q in x + (np.arange(n) - (n - 1) / 2) * long / (n + .4):
            o.ajouter("Clair", couleur, *boite((q, y + H / 2, z + s * (l / 2 - .03)), (.20, H - .3, .05), 0))
        for w in (.06, H - .06):
            o.ajouter("Clair", couleur, *boite((x, y + w, z + s * (l / 2 - .05)), (long, .12, .10), 0))
        for q in (-1, 1):
            o.ajouter("Clair", couleur, *boite((x + q * (long / 2 - .06), y + H / 2, z + s * (l / 2 - .06)), (.12, H, .12), 0))
    for k in (-.8, -.35, .35, .8):
        o.ajouter("Metal", ALU, *barre([(x - long / 2 + .0, y + .15, z + k), (x - long / 2, y + H - .15, z + k)], .03, 5))


def grue_de_bord(o, x, y, sens, leve=.42):
    """Grue de pont : fût, cabine, flèche en caisson posée vers l'horizontale."""
    jaune = (.42, .34, .20)
    o.ajouter("Clair", jaune, *barre([(x, y, 0), (x, y + 8.5, 0)], [1.25, 1.1], 20))
    o.ajouter("Clair", jaune, *tour([(1.6, 0), (1.6, .5)], 24, "y", (x, y + 8.5, 0)))
    o.ajouter("Clair", jaune, *boite((x - sens * .3, y + 10.4, 0), (3.2, 2.9, 2.7), .15))
    o.ajouter("Verre", VITRE, *boite((x + sens * 1.6, y + 10.2, 1.0), (.9, 1.6, .9), .1))
    a, d = np.array([x + sens * 1.2, y + 9.8, 0]), np.array([np.cos(leve) * sens, np.sin(leve), 0])
    n = np.array([-d[1], d[0], 0]) * sens
    A = [[a + d * q + n * w * i + np.array([0, 0, l * j]) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for q, w, l in ((0, .5, .75), (3, .62, .75), (14, .5, .5), (21, .28, .32))]
    o.ajouter("Clair", jaune, *anneaux(A), lisse=20)
    bout, haut = a + d * 21, np.array([x - sens * .9, y + 12.8, 0])
    o.ajouter("Clair", jaune, *barre([(x - sens * .2, y + 11.6, 0), haut], .25, 8))
    for z in (-.35, .35):
        o.ajouter("Metal", ACIER, *barre([haut + [0, 0, z], bout + [0, 0, z * .6]], .035, 5))
        o.ajouter("Metal", ACIER, *barre([bout + [0, 0, z * .5], bout + [0, -5.5, z * .5]], .03, 5))
    o.ajouter("Sombre", (.45, .28, .02), *boite(bout - [0, 6.0, 0], (.5, 1.0, .9), .08))


def cargo(o):
    """Caboteur porte-conteneurs : château arrière, deux grues de bord."""
    h = suite([(-50, 5.2), (35, 5.2), (38, 7.6), (50, 8.4)])
    peau, demi = coque([(0, 6.9), (.12, 8.0), (.7, 8.0), (.86, 5.9), (.95, 2.9), (1, .0)], [(0, 5.2), (.82, 5.2), (.86, 7.5), (1, 8.4)], [(0, .6), (.06, -1.5), (.16, -5.0), (.9, -5.0), (1, -4.6)],
                       [(-5, 44.5), (-2, 45), (0, 45.6), (4, 47.5), (8.4, 50)], [(-5, -44), (0, -48.4), (5.2, -50)], plein=[(0, 2.4), (.15, 5), (.7, 9), (.9, 3), (1, 1.6)], n=64, m=17, bouge=0.)
    carene(peau, .5, None, couleur=(.17, .022, .016))
    peau.zone(lambda P: np.abs(P[:, 2]) - demi(P[:, 0], h(P[:, 0])) + .05, y_sup(5.), lambda P: h(P[:, 0]) - .12 - P[:, 1], mat="Clair", couleur=(.10, .055, .040), sur=(0,))
    peau.poser(o)
    o.ajouter("Sombre", (.17, .022, .016), *galet((46.2, -3.3, 0), (4.2, 1.5, 1.35), 2, 22))
    aileron(o, [(.4, -46.5, 4.2, .5), (-4.6, -46.2, 3.6, .4)], couleur=(.17, .022, .016))
    for k in range(4):
        a = k * np.pi / 2 + .4
        o.ajouter("Metal", (.35, .22, .08), *boite((-43.9, -2.9 + 1.0 * np.cos(a), 1.0 * np.sin(a)), (.22, .9 + .8 * abs(np.cos(a)), .9 + .8 * abs(np.sin(a))), .08))
    for s in (-1, 1):                                  # pavois avant et arrière, garde-corps, écubiers
        q = livet(demi, h, np.linspace(37.6, 49.6, 18), s, .08)
        A = [[p + [0, -.1, 0], p + [0, 1.15, 0], p + [0, 1.15, -s * .12], p + [0, -.1, -s * .12]] for p in q]
        o.ajouter("Peinture", PLEIN, *anneaux(A))
        garde_corps(o, livet(demi, h, np.linspace(-49.5, 34, 30), s, .25), 1.1, 2.6, .03)
        z = [s * float(demi(np.array([42.6]), np.array([y]))[0]) for y in (5.6, 4.7)]
        o.ajouter("Sombre", JOINT, *galet((42.6, 5.6, z[0]), (.5, .5, .25), 2, 14))
        o.ajouter("Metal", ACIER, *galet((42.6, 4.7, z[1]), (.5, .8, .28), 3, 12))
    # panneaux de cale et piles de conteneurs
    palette = [(.045, .11, .24), (.26, .055, .025), (.30, .31, .31), (.055, .15, .085), (.38, .17, .03), (.52, .52, .50), (.10, .035, .03)]
    al = np.random.default_rng(12)
    for x0, x1 in ((-24.5, -7.5), (-1.5, 15.5), (20.8, 33.2)):
        files = 3 if x0 > 20 else 5
        o.ajouter("Clair", (.16, .20, .17), *boite(((x0 + x1) / 2, 5.95, 0), (x1 - x0, 1.6, 2.52 * files), .1))
        for x in np.linspace(x0, x1, int((x1 - x0) / 2.4)):
            o.ajouter("Clair", (.16, .20, .17), *boite((x, 6.2, 0), (.25, 1.3, 2.52 * files + .3), .04))
        for c in range(files):
            niveaux = int(al.integers(1, 4))
            n = int((x1 - x0) / 6.1)
            for k in range(n):
                x = (x0 + x1) / 2 + (k - (n - 1) / 2) * 6.15
                for e in range(niveaux - (al.random() < .3)):
                    caisson(o, x, 6.8 + 2.6 * e, (c - files // 2) * 2.5, palette[int(al.integers(len(palette)))])
    grue_de_bord(o, -4.5, 5.2, -1, .30)
    grue_de_bord(o, 18.3, 5.2, 1, .26)
    # château, passerelle, cheminée
    for k, (x0, x1, l) in enumerate(((-44.5, -29.5, 7.0), (-43.5, -29.6, 6.7), (-42.6, -29.7, 6.7), (-41.8, -29.8, 6.7), (-41, -29.9, 6.7))):
        y = 5.2 + 2.75 * k
        o.ajouter("Clair", BLANC, *boite(((x0 + x1) / 2, y + 1.38, 0), (x1 - x0, 2.76, 2 * l), .08))
        o.ajouter("Clair", BLANC, *boite(((x0 + x1) / 2 - .4, y + 2.75, 0), (x1 - x0 + 1.4, .12, 2 * l + .9), .03))
        for z in np.arange(-l + 1.1, l - .5, 1.9):
            o.ajouter("Verre", VITRE, *boite((x1 + .01, y + 1.65, z), (.07, .75, .65), .02))
            if abs(z) > 2.4:
                o.ajouter("Verre", VITRE, *boite((x0 - .01, y + 1.65, z), (.07, .75, .65), .02))
        o.ajouter("Sombre", (.10, .11, .12), *boite((x0 - .01, y + 1.08, 0), (.08, 2.0, .95), .02))
        for s in (-1, 1):
            rang_de_vitres(o, x0 + 1, x1 - 1, y + 1.65, s * (l + .01), .65, .75, 2.1)
            if k:
                garde_corps(o, [(x0 - 1.0, y + .06, s * (l + .38)), (x1 + .1, y + .06, s * (l + .38))], 1.05, 2.4, .028)
    y = 5.2 + 2.75 * 5
    o.ajouter("Clair", BLANC, *boite((-34, y + 1.4, 0), (8, 2.8, 11.6), .1))
    o.ajouter("Clair", BLANC, *boite((-31.6, y + .55, 0), (2.6, 1.1, 16.6), .08))
    for s in (-1, 1):
        rang_de_vitres(o, -37.6, -30.4, y + 1.75, s * 5.81, 1.1, 1.0, 1.35)
    for z in np.arange(-5.2, 5.3, 1.3):
        o.ajouter("Verre", VITRE, *boite((-29.99, y + 1.75, z), (.08, 1.0, 1.1), .02))
    o.ajouter("Clair", BLANC, *boite((-33.9, y + 2.9, 0), (9, .16, 12.6), .04))
    P, I = prisme([(-44.6, 18.9), (-40.2, 18.9), (-40.8, 25.2, .6), (-44.0, 24.6, .6)], -2.1, 2.1, biseau=.25)
    o.ajouter("Peinture", PLEIN, P, I)
    o.ajouter("Sombre", PLASTIQUE, *boite((-42.4, 24.9, 0), (2.6, 1.0, 3.2), .2))
    for z in (-.8, 0, .8):
        o.ajouter("Metal", ACIER, *barre([(-42.4, 25.2, z), (-42.6, 26.4, z)], .22, 10))
    o.ajouter("Clair", BLANC, *barre([(-34.5, y + 2.9, 0), (-34.5, y + 9.4, 0)], [.28, .10], 10))
    for q, l in ((4.6, 2.8), (6.4, 2.0)):
        o.ajouter("Clair", BLANC, *boite((-34.1, y + q, 0), (1.2, .1, 2.2), .03))
        o.ajouter("Clair", BLANC, *boite((-33.8, y + q + .4, 0), (.2, .18, l), .05))
    o.ajouter("Sombre", (.55, .10, .01), *galet((-48.0, 10.2, 0), (2.9, 1.15, 1.2), 2.8, 20))       # canot de sauvetage en chute libre
    for s in (-1, 1):
        o.ajouter("Metal", ACIER, *barre([(-49.4, 5.2, s * 1.1), (-49.6, 9.3, s * 1.1)], .14, 6))
        o.ajouter("Metal", ACIER, *barre([(-46.2, 5.2, s * 1.1), (-45.6, 9.6, s * 1.1), (-50.0, 8.8, s * 1.1)], .12, 6))
        for x in (40.5, 43.5):
            o.ajouter("Sombre", PLASTIQUE, *tour([(.28, 0), (.28, .7), (.36, .78)], 14, "y", (x, float(h(x)), s * 1.3)))
    o.ajouter("Clair", GRIS, *boite((41.8, 8.3, 0), (2.2, 1.0, 2.6), .1))
    o.ajouter("Clair", BLANC, *barre([(45.6, 8.1, 0), (45.6, 14.5, 0)], [.22, .10], 8))
    o.ajouter("Lampe", PHARE, *tour([(.16, 0), (.2, .3), (.1, .4)], 10, "y", (45.6, 14.5, 0)))
    o.ajouter("Lampe", PHARE, *tour([(.16, 0), (.2, .3), (.1, .4)], 10, "y", (-34.5, y + 9.4, 0)))


# ---------------------------------------------------------------- port
def conteneur(o, L):
    """Conteneur maritime : tôles nervurées, cadre, coins de levage, portes à crémones vers -X."""
    H, l = 2.591, 2.438 / 2
    x0 = L / 2

    def nervures(a, b, creux, pas=.278):
        """Ligne brisée trapézoïdale de a à b, entre 0 et -creux."""
        n = int(round((b - a) / pas))
        p = (b - a) / n
        q = [(a, 0.)]
        for k in range(n):
            u = a + k * p
            q += [(u + .13 * p, 0), (u + .37 * p, -creux), (u + .63 * p, -creux), (u + .87 * p, 0)]
        return q + [(b, 0.)]

    for s in (-1, 1):
        q = [(u, s * (l - .012 + d)) for u, d in nervures(-x0 + .10, x0 - .10, .036)]
        o.ajouter("Peinture", PLEIN, *prisme(q + [(x0 - .10, s * (l - .09)), (-x0 + .10, s * (l - .09))], .14, H - .08, "y"), lisse=20)
    q = [(z, x0 - .012 + d) for z, d in nervures(-l + .10, l - .10, .040, .25)]
    P, I = prisme(q + [(l - .10, x0 - .09), (-l + .10, x0 - .09)], .14, H - .08, "y")
    o.ajouter("Peinture", PLEIN, *orienter(P[:, [2, 1, 0]], I), lisse=20)
    q = [(x, H - .012 + d) for x, d in nervures(-x0 + .10, x0 - .10, .020, .21)]
    o.ajouter("Peinture", PLEIN, *prisme(q + [(x0 - .10, H - .08), (-x0 + .10, H - .08)], -l + .06, l - .06), lisse=20)
    o.ajouter("Sombre", (.055, .042, .032), *boite((0, .16, 0), (L - .2, .05, 2 * l - .16)))
    for x in np.arange(-x0 + .45, x0 - .3, .61):
        o.ajouter("Sombre", (.055, .042, .032), *boite((x, .085, 0), (.06, .11, 2 * l - .16)))
    for s in (-1, 1):
        o.ajouter("Peinture", PLEIN, *boite((0, .09, s * (l - .035)), (L - .3, .15, .06), .008))
        o.ajouter("Peinture", PLEIN, *boite((0, H - .05, s * (l - .035)), (L - .3, .07, .06), .008))
        for x in (-1.03, 1.03):                        # passages de fourches
            o.ajouter("Sombre", JOINT, *boite((x, .085, s * (l - .031)), (.36, .115, .06), .004))
        for t in (-1, 1):
            o.ajouter("Peinture", PLEIN, *boite((t * (x0 - .055), H / 2, s * (l - .065)), (.105, H - .2, .125), .012))
            for y in (.059, H - .059):
                o.ajouter("Metal", ACIER, *boite((t * (x0 - .089), y, s * (l - .081)), (.178, .118, .162), .008))
                o.ajouter("Sombre", JOINT, *galet((t * (x0 - .089), y, s * (l - .008)), (.045, .032, .0095), 3, 12))
                o.ajouter("Sombre", JOINT, *galet((t * (x0 - .008), y, s * (l - .081)), (.0095, .032, .036), 3, 12))
            o.ajouter("Sombre", JOINT, *galet((t * (x0 - .089), H - .008, s * (l - .081)), (.055, .0095, .032), 3, 12))
    for t in (-1, 1):
        o.ajouter("Peinture", PLEIN, *boite((t * (x0 - .055), .09, 0), (.10, .15, 2 * l - .3), .012))
        o.ajouter("Peinture", PLEIN, *boite((t * (x0 - .055), H - .06, 0), (.10, .11, 2 * l - .3), .012))
    # portes
    x = -x0 + .05
    o.ajouter("Sombre", JOINT, *boite((x + .02, H / 2, 0), (.03, H - .30, 2 * l - .25)))
    for s in (-1, 1):
        c = s * (l - .13) / 2 + s * .004
        o.ajouter("Peinture", PLEIN, *boite((x, H / 2, c), (.05, H - .33, l - .155), .008))
        for y in (.48, .98, 1.58, 2.10):               # panneaux emboutis
            o.ajouter("Peinture", PLEIN, *boite((x - .022, y + .02, c), (.03, .30, l - .30), .014))
        for y in (.35, .95, 1.60, 2.25):
            o.ajouter("Peinture", PLEIN, *boite((x - .02, y, s * (l - .10)), (.05, .16, .10), .01))
        for k in (.36, .80):
            z = s * (l * k + .03)
            o.ajouter("Metal", ALU, *barre([(x - .058, .13, z), (x - .058, H - .13, z)], .017, 8))
            for y in (.17, .55, 1.25, 1.95, H - .17):
                o.ajouter("Metal", ACIER, *boite((x - .045, y, z), (.05, .07, .085), .008))
            o.ajouter("Metal", ALU, *barre([(x - .075, 1.12, z), (x - .085, 1.10, z - s * .10), (x - .075, 1.08, z - s * .34)], .012, 6))


def treillis(o, a, b, la, lb, n, r, mat="Peinture", couleur=PLEIN):
    """Poutre à quatre membrures entre a et b, section carrée de la à lb, n panneaux."""
    a, b = np.array(a, "f8"), np.array(b, "f8")
    d = unite(b - a)
    u = unite(np.cross(d, [0, 0, 1.] if abs(d[2]) < .9 else [1., 0, 0]))
    v = np.cross(d, u)
    t = np.linspace(0, 1, n + 1)[:, None]
    C, L = a + (b - a) * t, (la + (lb - la) * t) / 2
    m = [C + L * (i * u + j * v) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for k in range(4):
        o.ajouter(mat, couleur, *barre(m[k][[0, -1]], r, 6))
        p, q = m[k], m[(k + 1) % 4]
        for i in range(n):
            o.ajouter(mat, couleur, *barre([p[i], q[i + 1]] if i % 2 else [q[i], p[i + 1]], r * .6, 4))
            if i:
                o.ajouter(mat, couleur, *barre([p[i], q[i]], r * .55, 4))


def grue_quai(o):
    """Grue mobile portuaire sur pneus, stabilisateurs sortis, tour et flèche relevable."""
    chassis, clair = (.35, .36, .37), (.60, .60, .58)
    o.ajouter("Peinture", PLEIN, *boite((0, 1.75, 0), (15.5, .95, 2.6), .12))
    o.ajouter("Peinture", PLEIN, *boite((0, 2.35, 0), (5.2, .7, 4.4), .15))
    for x in np.r_[np.linspace(-7.0, -3.1, 4), np.linspace(3.1, 7.0, 4)]:
        for s in (-1, 1):
            roue(o, x, s * 1.75, .62, .46, "tole", s, jumelee=True)
            roue(o, x, s * 1.22, .62, .46, "tole", s, jumelee=True)
            o.ajouter("Peinture", PLEIN, *boite((x, 1.42, s * 1.5), (1.15, .06, 1.15), .02))
        o.ajouter("Sombre", PLASTIQUE, *barre([(x, .62, -1.5), (x, .62, 1.5)], .13, 8))
    for x in (-5.9, 5.9):                              # stabilisateurs
        P, I = boite((x * .33, 1.75, 0), (1.0, .85, 5.0), .08)
        o.ajouter("Peinture", PLEIN, P, I)
        for s in (-1, 1):
            o.ajouter("Clair", clair, *anneaux([[np.array([x * k, 1.75, s * z]) + [dx, dy, 0] for dx, dy in ((-.4, -.32), (.4, -.32), (.4, .32), (-.4, .32))] for k, z in ((.33, 2.2), (.86, 5.6))]), lisse=20)
            o.ajouter("Clair", clair, *boite((x * .88, 1.78, s * 5.7), (1.0, .95, 1.0), .08))
            o.ajouter("Metal", CHROME, *barre([(x * .88, 1.6, s * 5.7), (x * .88, .3, s * 5.7)], .17, 14))
            o.ajouter("Sombre", chassis, *boite((x * .88, .14, s * 5.7), (2.0, .28, 2.0), .05))
    o.ajouter("Sombre", PLASTIQUE, *tour([(1.55, 0), (1.55, .45), (1.45, .5)], 32, "y", (0, 2.68, 0)))
    # superstructure tournante : contrepoids, salle des machines, tour, cabine
    o.ajouter("Peinture", PLEIN, *boite((-1.4, 3.65, 0), (7.6, 1.0, 3.2), .12))
    o.ajouter("Clair", clair, *boite((-3.4, 5.1, 0), (3.6, 2.2, 3.1), .10))
    for z in np.linspace(-1.2, 1.2, 9):
        o.ajouter("Sombre", PLASTIQUE, *boite((-5.21, 5.1, z), (.05, 1.5, .16), .01))
    for s in (-1, 1):
        for x in (-4.6, -3.4, -2.2):
            o.ajouter("Sombre", PLASTIQUE, *boite((x, 5.2, s * 1.56), (.9, 1.3, .05), .01))
        garde_corps(o, [(-5.0, 6.2, s * 1.45), (-1.7, 6.2, s * 1.45)], 1.0, 1.1, .025)
    o.ajouter("Sombre", chassis, *boite((-5.9, 4.0, 0), (1.5, 2.1, 3.3), .12))
    A = [[(x + i * l / 2, y, j * l / 2) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for x, l, y in ((.6, 1.9, 4.1), (.45, 1.6, 11.), (.3, 1.3, 19.5))]
    o.ajouter("Peinture", PLEIN, *anneaux(A), lisse=20)
    o.ajouter("Clair", clair, *boite((2.05, 12.9, .15), (1.7, .16, 1.9), .04))
    o.ajouter("Clair", clair, *boite((1.75, 14.1, .15), (1.0, 2.3, 1.7), .08))
    o.ajouter("Verre", VITRE, *boite((2.32, 14.05, .15), (.85, 1.95, 1.55), .06))
    o.ajouter("Clair", clair, *boite((2.0, 15.2, .15), (1.7, .12, 1.9), .04))
    for k, y in enumerate(np.linspace(5.2, 18.6, 44)):  # échelle de la tour
        o.ajouter("Metal", ACIER, *barre([(-.62 + .012 * k * .55, y, -.25), (-.62 + .012 * k * .55, y, .25)], .018, 4))
    for z in (-.27, .27):
        o.ajouter("Metal", ACIER, *barre([(-.63, 5.0, z), (-.36, 18.8, z)], .028, 4))
    # flèche en treillis, vérin, tête de tour, câbles, palonnier
    pied, bout = np.array([1.5, 11.6, 0]), np.array([21.5, 34.6, 0])
    d = unite(bout - pied)
    n = np.array([-d[1], d[0], 0])
    treillis(o, pied + d * 2.5, bout - d * 1.5, 1.9, .9, 15, .085)
    for s in (-1, 1):
        for w in (-1, 1):
            o.ajouter("Peinture", PLEIN, *barre([pied + [0, 0, s * .75], pied + d * 2.5 + n * w * .95 + [0, 0, s * .95]], .11, 6))
            o.ajouter("Peinture", PLEIN, *barre([bout - d * 1.5 + n * w * .45 + [0, 0, s * .45], bout + [0, 0, s * .2]], .08, 6))
        o.ajouter("Metal", CHROME, *barre([(1.4, 6.2, s * .55), pied + d * 7 - n * .6 + [0, 0, s * .55]], .13, 10))
        o.ajouter("Peinture", PLEIN, *barre([(1.4, 6.2, s * .55), np.array([1.4, 6.2, s * .55]) * .45 + (pied + d * 7 - n * .6 + [0, 0, s * .55]) * .55], .21, 12))
        o.ajouter("Peinture", PLEIN, *barre([(.3, 19.4, s * .5), (.0, 22.0, s * .3)], .14, 6))
        o.ajouter("Sombre", PLASTIQUE, *tour([(.55, -.06), (.55, .06)], 20, "z", (.0, 22.0, s * .3)))
        o.ajouter("Sombre", PLASTIQUE, *tour([(.45, -.06), (.45, .06)], 20, "z", bout + [0, 0, s * .25]))
        for q in (-.05, .05):
            o.ajouter("Metal", ACIER, *barre([(.0, 22.5, s * .3 + q), bout + [0, .42, s * .25 + q]], .022, 4))
            o.ajouter("Metal", ACIER, *barre([bout + [.42, 0, s * .25 + q], (21.92, 9.2, s * .35 + q)], .022, 4))
        o.ajouter("Metal", ACIER, *barre([(-.5, 22.1, s * .3), (-2.8, 6.2, s * .3)], .022, 4))
    o.ajouter("Sombre", (.50, .30, .015), *boite((21.92, 8.7, 0), (.7, 1.1, 1.1), .1))
    o.ajouter("Metal", ACIER, *barre([(21.92, 8.2, 0), (21.92, 7.5, 0)], .12, 8))
    o.ajouter("Sombre", (.50, .30, .015), *boite((21.92, 7.3, 0), (6.0, .35, .5), .06))
    for x in (-1, 1):
        o.ajouter("Sombre", (.50, .30, .015), *boite((21.92 + x * 2.95, 7.2, 0), (.22, .3, 2.44), .04))
        for z in (-1.13, 1.13):
            o.ajouter("Metal", ACIER, *boite((21.92 + x * 2.95, 6.95, z), (.18, .25, .18), .02))
    o.ajouter("Lampe", FEU, *tour([(.12, 0), (.12, .2), (.06, .26)], 10, "y", bout + [0, .4, 0]))
    for s in (-1, 1):
        o.ajouter("Lampe", PHARE, *boite((1.4, 18.6, s * .6), (.25, .3, .4), .03))


def chariot(o):
    """Chariot à flèche télescopique et palonnier, pour empiler les conteneurs."""
    noir = (.045, .046, .05)
    o.ajouter("Peinture", PLEIN, *prisme([(-3.9, 1.0, .2), (-3.9, 2.1, .35), (-3.0, 2.35, .2), (-.6, 2.2, .2), (2.1, 1.75, .3), (2.5, 1.35, .2), (2.5, .85, .1), (-3.2, .75, .2)], -1.05, 1.05, biseau=.08))
    o.ajouter("Sombre", noir, *prisme([(-4.15, .75, .15), (-4.25, 1.9, .3), (-3.6, 2.0, .2), (-3.3, .75, .1)], -1.55, 1.55, biseau=.10))
    for s in (-1, 1):
        roue(o, 1.75, s * 1.72, .80, .62, "tole", s, jumelee=True)
        roue(o, 1.75, s * 1.02, .80, .62, "tole", s, jumelee=True)
        roue(o, -2.45, s * 1.30, .74, .58, "tole", s)
        o.ajouter("Peinture", PLEIN, *prisme([(np.cos(a) * r + 1.75, np.sin(a) * r + .80) for r, k in ((.92, 1), (.98, -1)) for a in np.linspace(.35, np.pi - .2, 13)[::k]], s * .72, s * 2.05))
        o.ajouter("Peinture", PLEIN, *prisme([(np.cos(a) * r - 2.45, np.sin(a) * r + .74) for r, k in ((.85, 1), (.91, -1)) for a in np.linspace(.2, np.pi - .35, 13)[::k]], s * 1.0, s * 1.60))
        o.ajouter("Sombre", noir, *boite((-.3, 1.30, s * 1.42), (1.9, .85, .72), .06))
        for k in range(3):
            o.ajouter("Sombre", noir, *boite((.62, .55 + .32 * k, s * 1.45), (.36, .05, .5), .015))
        garde_corps(o, [(-1.2, 1.75, s * 1.72), (.55, 1.75, s * 1.72)], .95, .9, .018)
        o.ajouter("Lampe", PHARE, *boite((2.52, 1.55, s * .85), (.08, .14, .22), .02))
        o.ajouter("Lampe", FEU, *boite((-4.27, 1.55, s * 1.25), (.06, .14, .26), .02))
    o.ajouter("Metal", ACIER, *barre([(1.75, .8, -1.2), (1.75, .8, 1.2)], .2, 10))
    o.ajouter("Metal", ACIER, *barre([(-2.45, .74, -1.2), (-2.45, .74, 1.2)], .17, 10))
    # cabine vitrée
    P, I = prisme([(-1.55, 2.15), (.15, 2.10, .05), (.30, 2.8, .1), (.0, 3.75, .12), (-1.45, 3.75, .12)], -.75, .75, biseau=.05)
    o.ajouter("Sombre", noir, P, I)
    for s in (-1, 1):
        o.ajouter("Verre", VITRE, *prisme([(-1.38, 2.35, .05), (.02, 2.32, .05), (.12, 2.8, .1), (-.10, 3.60, .06), (-1.32, 3.60, .06)], s * .745, s * .765))
    o.ajouter("Verre", VITRE, *anneaux([[(x + e, y, z) for e, z in ((0, -.62), (.03, -.62), (.03, .62), (0, .62))] for x, y in ((.165, 2.25), (.295, 2.8), (.06, 3.58))]), lisse=20)
    o.ajouter("Verre", VITRE, *boite((-1.515, 3.05, 0), (.03, .95, 1.2), .01))
    o.ajouter("Clair", GRIS, *boite((-.72, 3.80, 0), (1.55, .09, 1.55), .03))
    o.ajouter("Lampe", ORANGE, *tour([(.07, 0), (.07, .10), (.03, .14)], 12, "y", (-1.25, 3.84, .55)))
    # flèche, vérins, tête et palonnier
    a, b = np.array([-3.35, 3.05, 0]), np.array([4.55, 4.15, 0])
    d = unite(b - a)
    n = np.array([-d[1], d[0], 0])

    def caisson_(p, q, h, l, couleur, mat="Peinture"):
        coins = ((-1, -.75), (-.8, -1), (.8, -1), (1, -.75), (1, .75), (.8, 1), (-.8, 1), (-1, .75))
        o.ajouter(mat, couleur, *anneaux([[c + n * i * h / 2 + np.array([0, 0, j * l / 2]) for i, j in coins] for c in (p, q)]), lisse=20)
    for s in (-1, 1):
        o.ajouter("Peinture", PLEIN, *prisme([(-3.8, 2.0), (-2.6, 2.0), (-3.05, 3.35, .15), (-3.65, 3.35, .15)], s * .82, s * 1.0, biseau=.02))
        p, q = np.array([1.3, 1.75, s * .86]), a + d * 5.6 + [0, .72, s * .47]
        o.ajouter("Metal", CHROME, *barre([p, q], .085, 12))
        o.ajouter("Sombre", noir, *barre([p, p * .42 + q * .58], .13, 12))
        o.ajouter("Metal", ACIER, *tour([(.14, -.09), (.14, .09)], 16, "z", q))
    o.ajouter("Metal", ACIER, *barre([a + [0, 0, -1.02], a + [0, 0, 1.02]], .11, 12))
    # la flèche passe au-dessus de la cabine
    caisson_(a + [0, .95, 0], a + d * 6.6 + [0, .95, 0], .72, .70, PLEIN)
    caisson_(a + d * 6.5 + [0, .95, 0], b + [0, .95, 0], .56, .54, GRIS, "Clair")
    caisson_(a + d * 6.45 + [0, .95, 0], a + d * 6.75 + [0, .95, 0], .80, .78, PLEIN)
    for s in (-1, 1):
        o.ajouter("Peinture", PLEIN, *boite(a + [0, .45, s * .30], (.7, 1.1, .10), .02))
    t = b + [.1, .85, 0]
    o.ajouter("Sombre", noir, *boite(t + [.05, -.35, 0], (.75, 1.1, .7), .08))
    o.ajouter("Metal", ACIER, *tour([(.55, 0), (.55, .22)], 24, "y", t + [.05, -1.15, 0]))
    y = t[1] - 1.35
    x = t[0] + .05
    o.ajouter("Sombre", (.50, .30, .015), *boite((x, y, 0), (1.1, .42, 2.8), .06))
    for s in (-1, 1):
        o.ajouter("Sombre", (.50, .30, .015), *boite((x + s * .28, y, 0), (.22, .30, 5.7), .03))
        o.ajouter("Sombre", (.50, .30, .015), *boite((x, y, s * 2.93), (2.44, .32, .22), .04))
        for w in (-1, 1):
            o.ajouter("Metal", ACIER, *boite((x + w * 1.13, y - .25, s * 2.93), (.18, .26, .18), .02))
    o.deplacer((-.81, 0, 0))


# ---------------------------------------------------------------- rue
def lanterne(o, x, y, sens=1):
    """Lanterne plate à diodes, verre vers le bas."""
    P, I = prisme([(x - sens * .08, y - .01, .02), (x + sens * .52, y + .0, .02), (x + sens * .50, y + .045, .03), (x + sens * .02, y + .095, .04)], -.13, .13, biseau=.022)
    o.ajouter("Metal", (.17, .175, .18), P, I, lisse=50)
    o.ajouter("Lampe", PHARE, *boite((x + sens * .30, y - .012, 0), (.34, .016, .19), .004))
    for k in range(5):
        o.ajouter("Metal", (.17, .175, .18), *boite((x + sens * (.14 + .06 * k), y + .085 - .005 * k, 0), (.012, .035, .17), .003))


def lampadaire(o, tetes=1):
    gris = (.17, .175, .18)
    H = 7.93
    o.ajouter("Metal", gris, *barre([(0, .02, 0), (0, 1.2, 0), (0, H - .35, 0)], [.088, .085, .048], 16))
    o.ajouter("Metal", gris, *boite((0, .012, 0), (.36, .024, .36), .006))
    for x in (-.13, .13):
        for z in (-.13, .13):
            o.ajouter("Metal", ACIER, *tour([(.018, .02), (.018, .06)], 6, "y", (x, 0, z)))
    o.ajouter("Metal", (.12, .125, .13), *boite((-.084, .85, 0), (.012, .36, .085), .004))
    for s in ((1,), (1, -1))[tetes - 1]:
        C = courbe([(0, H - .75, 0), (0, H - .36, 0), (s * .16, H - .16, 0), (s * .55, H - .06, 0), (s * 1.15, H - .045, 0)], 18)
        o.ajouter("Metal", gris, *barre(C, np.linspace(.042, .028, 18), 12))
        lanterne(o, s * 1.12, H - .06, s)


def lanterne_double(o):
    """Mât blanc à pied évasé et deux grandes lanternes, comme sur les vues de rue du boulevard Pomare. Hauteur : mâts isolés vus par le laser."""
    blanc = (.62, .62, .58)
    o.ajouter("Clair", blanc, *tour([(.36, 0), (.36, .10), (.31, .14), (.30, .30), (.24, .42), (.20, .75), (.155, 1.25), (.19, 1.30), (.19, 1.36), (.13, 1.42), (.10, 1.75), (.12, 1.79), (.085, 1.86),
                                     (.065, 6.55), (.10, 6.60), (.10, 6.66), (.06, 6.74), (.05, 7.55), (.075, 7.62), (.03, 7.72), (.005, 8.0)], 20))
    for s, h in ((1, .35), (-1, 0)):                                      # l'une un peu plus haut que l'autre
        C = courbe([(0, 6.35 + h * .4, 0), (s * .22, 6.30 + h, 0), (s * .48, 6.42 + h, 0), (s * .60, 6.66 + h, 0), (s * .61, 6.86 + h, 0)], 16)
        o.ajouter("Clair", blanc, *barre(C, .028, 8))
        o.ajouter("Clair", blanc, *barre([(s * .04, 7.05 + h * .5, 0), (s * .52, 6.72 + h, 0)], .016, 6))
        x, bas, haut = s * .61, 6.95 + h, 7.62 + h
        o.ajouter("Clair", blanc, *tour([(.05, bas - .10), (.17, bas - .03), (.17, bas)], 6, "y", (x, 0, 0)), lisse=20)
        o.ajouter("Lampe", (1., .56, .17), *tour([(.145, bas - .004), (.255, haut + .004)], 6, "y", (x, 0, 0)), lisse=20)
        for k in np.arange(6) * np.pi / 3:
            c, d = np.cos(k), np.sin(k)
            o.ajouter("Clair", blanc, *barre([(x + .155 * c, bas - .01, .155 * d), (x + .27 * c, haut + .01, .27 * d)], .016, 5))
        o.ajouter("Clair", blanc, *tour([(.31, haut), (.31, haut + .035), (.14, haut + .23), (.075, haut + .27), (.08, haut + .32), (.02, haut + .38), (.006, haut + .46)], 6, "y", (x, 0, 0)), lisse=20)


def barriere_croix(o):
    """Barrière blanche à croix de Saint-André, 1,9 m : bord de trottoir du boulevard Pomare, d'après les vues de rue."""
    blanc = (.58, .55, .52)
    for x in (-.95, .95):
        o.ajouter("Clair", blanc, *boite((x, .53, 0), (.09, 1.06, .09), .012))
    for y in (.24, .96):
        o.ajouter("Clair", blanc, *boite((0, y, 0), (1.84, .07, .055), .008))
    for s in (1, -1):
        o.ajouter("Clair", blanc, *barre([(-.90, .60 - s * .33, s * .012), (.90, .60 + s * .33, s * .012)], .026, 6))


def isolateur(o, x, y, z):
    o.ajouter("Metal", ACIER, *barre([(x, y, z), (x, y + .10, z)], .011, 6))
    o.ajouter("Clair", (.40, .30, .22), *tour([(.045, .07), (.050, .09), (.030, .11), (.046, .13), (.030, .155), (.034, .18), (.022, .20)], 14, "y", (x, y, z)))


def poteau_bois(o):
    o.ajouter("Sombre", BOIS, *barre([(0, 0, 0), (.01, 4.5, 0), (0, 8.95, 0)], [.135, .118, .092], 14))
    o.ajouter("Metal", ACIER, *tour([(.10, 0), (.10, .02), (.02, .05)], 14, "y", (0, 8.95, 0)))
    o.ajouter("Sombre", tuple(np.array(BOIS) * 1.15), *boite((.13, 8.42, 0), (.10, .12, 1.9), .01))
    for s in (-1, 1):
        o.ajouter("Metal", ACIER, *barre([(.13, 8.38, s * .62), (.10, 7.85, 0)], .014, 6))
        isolateur(o, .13, 8.48, s * .85)
        isolateur(o, .13, 8.48, s * .42)
    for y in (7.35, 7.15, 6.95):                       # basse tension : ferrure et tasseaux
        o.ajouter("Clair", BLANC, *tour([(.028, -.03), (.034, -.02), (.022, 0), (.034, .02), (.028, .03)], 12, "y", (.155, y, 0)))
    o.ajouter("Metal", ACIER, *boite((.125, 7.15, 0), (.02, .56, .05), .004))
    o.ajouter("Metal", ACIER, *barre([(.115, 8.45, 0), (.16, 8.45, 0)], .015, 6))
    for y in (6.6, 7.6):
        o.ajouter("Metal", ACIER, *tour([(.124 - .006 * (y - 6.6), -.02), (.124 - .006 * (y - 6.6), .02)], 14, "y", (.005, y, 0)))
    o.ajouter("Sombre", PLASTIQUE, *barre([(-.13, .1, .03), (-.118, 4.5, .03), (-.10, 6.6, .03)], .012, 6))
    o.ajouter("Metal", GRIS, *boite((.137, 2.0, 0), (.006, .16, .10), .002))


def poteau_beton(o):
    """Poteau en béton armé : deux membrures reliées par un voile mince à alvéoles, plus étroit en tête."""
    H = 9.
    for s in (-1, 1):
        A = [[(i * b, y, s * a - s * j * e) for i, j in ((-1, 0), (1, 0), (1, 1), (-1, 1))] for y, a, b, e in ((0, .19, .135, .075), (H, .095, .08, .045))]
        o.ajouter("Clair", BETON, *anneaux(A), lisse=20)
    A = [[(i * .022, y, j * a) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for y, a in ((0, .13), (H, .06))]
    o.ajouter("Clair", tuple(np.array(BETON) * .92), *anneaux(A), lisse=20)
    for y in np.arange(.45, 8.9, .78):
        t = y / H
        o.ajouter("Clair", BETON, *boite((0, y, 0), (2 * (.125 - .05 * t), .17, 2 * (.13 - .07 * t)), .02))
    o.ajouter("Clair", BETON, *boite((0, .18, 0), (.268, .36, .374), .01))
    o.ajouter("Clair", BETON, *boite((0, H - .10, 0), (.165, .20, .195), .01))
    o.ajouter("Metal", ACIER, *boite((.12, 8.62, 0), (.08, .08, 1.6), .008))
    for z in (-.7, -.28, .28, .7):
        isolateur(o, .12, 8.66 - .02, z)
    for y in (7.2, 7.45, 7.7):
        o.ajouter("Clair", BLANC, *tour([(.028, -.03), (.034, -.02), (.022, 0), (.034, .02), (.028, .03)], 12, "y", (.145, y, 0)))
    o.ajouter("Metal", ACIER, *boite((.108, 7.45, 0), (.02, .68, .05), .004))


def abribus(o):
    """Abri ouvert vers +Z, côté chaussée ; panneau et affichage sans texte."""
    gris = (.12, .125, .13)
    o.ajouter("Clair", BETON, *boite((0, .03, 0), (4.0, .06, 1.56), .01))
    for x in (-1.85, 0, 1.85):
        o.ajouter("Metal", gris, *boite((x, 1.23, -.66), (.08, 2.36, .08), .012))
    for x in (-1.85, 1.85):
        o.ajouter("Metal", gris, *boite((x, 1.23, .42), (.08, 2.36, .08), .012))
        o.ajouter("Metal", gris, *boite((x, 2.36, -.10), (.07, .09, 1.25), .012))
    o.ajouter("Metal", gris, *boite((0, 2.36, -.66), (3.78, .09, .07), .012))
    o.ajouter("Metal", gris, *boite((0, 2.36, .42), (3.78, .09, .07), .012))
    P, I = prisme([(-.78, 2.40, .02), (.80, 2.40, .02), (.80, 2.44, .02), (0., 2.50, .8), (-.78, 2.45, .02)], -2.0, 2.0, "x", biseau=.012)
    o.ajouter("Clair", (.62, .63, .63), P, I)
    for a, b in ((-1.79, -.06), (.06, 1.79)):
        o.ajouter("Verre", (.05, .065, .068), *boite(((a + b) / 2, 1.27, -.66), (b - a, 1.90, .014), .003))
        o.ajouter("Clair", (.62, .63, .63), *boite(((a + b) / 2, 1.42, -.650), (b - a, .05, .01), .002))
    o.ajouter("Verre", (.05, .065, .068), *boite((-1.85, 1.27, -.12), (.014, 1.90, .98), .003))
    P, I = boite((1.85, 1.30, -.12), (.16, 1.95, 1.00), .03)          # caisson d'affichage vierge
    o.ajouter("Metal", gris, P, I)
    for s in (-1, 1):
        o.ajouter("Lampe", (.80, .82, .80), *boite((1.85 + s * .078, 1.30, -.12), (.012, 1.72, .84), .004))
    for k in range(4):
        o.ajouter("Clair", TECK, *boite((-.35, .50, -.52 + .105 * k), (2.3, .035, .085), .010))
    for x in (-1.3, -.35, .6):
        o.ajouter("Metal", gris, *boite((x, .27, -.36), (.05, .42, .30), .01))
    o.ajouter("Lampe", PHARE, *boite((0, 2.385, -.1), (1.6, .03, .09), .006))
    o.ajouter("Metal", gris, *barre([(1.62, .06, .62), (1.62, 2.38, .62)], .03, 10))
    o.ajouter("Clair", BLANC, *boite((1.62, 1.55, .655), (.32, .55, .02), .006))


def banc(o):
    fonte = (.020, .028, .024)
    for x in (-.72, .72):
        P, I = prisme([(-.22, 0, .02), (-.14, 0, .02), (-.12, .36, .05), (.14, .37, .05), (.17, 0, .02), (.25, 0, .02), (.24, .40, .03), (.20, .425, .02), (-.17, .41, .02),
                       (-.27, .84, .02), (-.33, .84, .02), (-.235, .40, .05)], x - .025, x + .025, "x", biseau=.007)
        o.ajouter("Metal", fonte, P, I)
        o.ajouter("Metal", fonte, *barre(courbe([(x, .42, .21), (x, .60, .23), (x, .635, .14), (x, .62, -.10), (x, .60, -.20)], 16), .016, 8))
    for z, y in ((.19, .437), (.10, .432), (.01, .430), (-.08, .430), (-.155, .435)):
        o.ajouter("Clair", TECK, *boite((0, y, z), (1.8, .032, .078), .009))
    for y in (.545, .645, .745, .82):
        P, I = boite((0, 0, 0), (1.8, .075 if y < .8 else .05, .030), .009)
        o.ajouter("Clair", TECK, P @ np.array([[1, 0, 0], [0, np.cos(.22), -np.sin(.22)], [0, np.sin(.22), np.cos(.22)]]) + [0, y, -.165 - (y - .435) * .235], I)


def poubelle(o):
    vert = (.018, .050, .032)
    o.ajouter("Metal", vert, *tour([(.20, 0), (.215, .02), (.215, .05), (.18, .07)], 24))
    a = np.arange(28) * 2 * np.pi / 28
    for k in a:                                        # lames verticales autour du bac
        c, s = np.cos(k), np.sin(k)
        o.ajouter("Metal", vert, *barre(np.array([(.195 * c, .06, .195 * s), (.235 * c, .28, .235 * s), (.245 * c, .55, .245 * s), (.255 * c, .74, .255 * s)]), .0155, 5))
    o.ajouter("Sombre", PLASTIQUE, *tour([(.17, .06), (.205, .28), (.215, .55), (.232, .70), (.240, .74)], 24))
    o.ajouter("Metal", vert, *tour([(.235, .72), (.272, .72), (.278, .74), (.272, .765), (.235, .765)], 28, ferme=True))
    for k in np.arange(3) * 2 * np.pi / 3 + .4:
        o.ajouter("Metal", vert, *barre([(.24 * np.cos(k), .75, .24 * np.sin(k)), (.24 * np.cos(k), .93, .24 * np.sin(k))], .013, 8))
    o.ajouter("Metal", vert, *tour([(.27, .92), (.275, .935), (.22, .985), (.10, 1.015), (.03, 1.02), (.03, 1.045), (.015, 1.05)], 28))


def feu_tricolore(o):
    """Feu regardant vers +X ; vert allumé."""
    noir = (.016, .017, .018)
    o.ajouter("Metal", (.17, .175, .18), *barre([(0, 0, 0), (0, 3.30, 0)], .052, 14))
    o.ajouter("Metal", (.17, .175, .18), *tour([(.13, 0), (.13, .03), (.075, .05), (.065, .30)], 18))
    o.ajouter("Metal", (.17, .175, .18), *tour([(.055, 3.30), (.03, 3.33)], 14))
    eteint = [(.085, .004, .003), (.10, .040, .003)]
    x = .20
    o.ajouter("Sombre", noir, *boite((x - .02, 2.72, 0), (.16, .98, .30), .035))
    P, I = prisme([(z * .29, 2.72 + y * .60, .08) for z, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], x - .035, x - .02, "x")
    o.ajouter("Sombre", noir, P, I)
    for k, y in enumerate((3.03, 2.72, 2.41)):
        if k < 2:
            o.ajouter("Verre", eteint[k], *galet((x + .058, y, 0), (.022, .102, .102), 2, 20))
        else:
            o.ajouter("Lampe", (.03, .85, .28), *galet((x + .058, y, 0), (.022, .102, .102), 2, 20))
        A = []                                         # visière en demi-tube
        for d in (0, .19):
            b = np.linspace(-.25, np.pi + .25, 17)
            r = .118 - .05 * d
            A.append([(x + .05 + d * (.55 + .45 * np.sin(max(0, min(np.pi, j)))), y + (r + e) * np.sin(j), (r + e) * np.cos(j)) for e, q in ((0, 1), (-.006, -1)) for j in b[::q]])
        o.ajouter("Sombre", noir, *anneaux(A), lisse=50)
    for y in (2.35, 3.09):
        o.ajouter("Metal", ACIER, *boite((.07, y, 0), (.12, .035, .05), .006))
    # répétiteur piéton vers -Z, bouton d'appel
    o.ajouter("Sombre", noir, *boite((0, 2.28, -.15), (.26, .46, .15), .025))
    o.ajouter("Verre", eteint[0], *boite((0, 2.385, -.228), (.18, .18, .012), .004))
    o.ajouter("Lampe", (.03, .85, .28), *boite((0, 2.175, -.228), (.18, .18, .012), .004))
    o.ajouter("Sombre", (.50, .30, .015), *boite((0, 1.08, -.07), (.09, .17, .06), .012))


def panneau(o):
    """Panneau rond cerclé de rouge, sans symbole, face vers +X."""
    o.ajouter("Metal", GRIS, *barre([(0, 0, 0), (0, 2.62, 0)], .030, 12))
    o.ajouter("Clair", BETON, *tour([(.13, 0), (.12, .035), (.05, .05)], 16))
    y = 2.32
    o.ajouter("Metal", ACIER, *tour([(.315, .034), (.325, .040), (.325, .052), (.315, .056)], 40, "x", (0, y, 0)))
    o.ajouter("Clair", (.52, .010, .012), *tour([(.310, .05), (.310, .0585)], 40, "x", (0, y, 0)))
    o.ajouter("Clair", BLANC, *tour([(.225, .05), (.225, .0605)], 40, "x", (0, y, 0)))
    for h in (-.13, .13):
        o.ajouter("Metal", ACIER, *boite((.012, y + h, 0), (.06, .035, .34), .006))


def poteau_de_panneau(o, haut):
    o.ajouter("Metal", GRIS, *barre([(0, 0, 0), (0, haut, 0)], .030, 12))
    o.ajouter("Clair", BETON, *tour([(.13, 0), (.12, .035), (.05, .05)], 16))


def plaque(o, points, x, couleur, epais=.0025, mat="Clair"):
    o.ajouter(mat, couleur, *prisme(points, x, x + epais, "x"))


def panneau_stop(o):
    """Stop réglementaire, face vers +X. Vu de face, la gauche est du côté +Z."""
    y0, R = 2.30, .40 / np.cos(np.pi / 8)
    poteau_de_panneau(o, 2.55)
    def huit(r):
        return [(r * np.cos(a), y0 + r * np.sin(a)) for a in np.pi / 8 + np.arange(8) * np.pi / 4]
    plaque(o, huit(R), .036, ACIER, .014, "Metal")
    plaque(o, huit(R - .004), .050, BLANC)
    plaque(o, huit(R - .035), .0525, (.52, .010, .012))
    L, H, e = .115, .27, .036
    traits = {"S": [(0, H - e, L, H), (0, H / 2 - e / 2, L, H / 2 + e / 2), (0, 0, L, e), (0, H / 2, e, H), (L - e, 0, L, H / 2)],
              "T": [(0, H - e, L, H), (L / 2 - e / 2, 0, L / 2 + e / 2, H)],
              "O": [(0, 0, e, H), (L - e, 0, L, H), (0, H - e, L, H), (0, 0, L, e)],
              "P": [(0, 0, e, H), (0, H - e, L, H), (0, H / 2 - e / 2, L, H / 2 + e / 2), (L - e, H / 2, L, H)]}
    for k, lettre in enumerate("STOP"):
        g = -.29 + k * .155
        for a, b, c, d in traits[lettre]:
            plaque(o, [(-(g + a), y0 - H / 2 + b), (-(g + c), y0 - H / 2 + b), (-(g + c), y0 - H / 2 + d), (-(g + a), y0 - H / 2 + d)], .055, BLANC)


def panneau_sens_interdit(o):
    y = 2.32
    poteau_de_panneau(o, 2.62)
    o.ajouter("Metal", ACIER, *tour([(.315, .034), (.325, .040), (.325, .052), (.315, .056)], 40, "x", (0, y, 0)))
    o.ajouter("Clair", (.52, .010, .012), *tour([(.310, .05), (.310, .0585)], 40, "x", (0, y, 0)))
    plaque(o, [(-.235, y - .055), (.235, y - .055), (.235, y + .055), (-.235, y + .055)], .0585, BLANC)


def panneau_pietons(o):
    """Carré bleu du passage piéton (type C20a) : triangle blanc, passant noir en marche, bandes au sol. Silhouette dessinée pour le projet."""
    y = 2.32
    poteau_de_panneau(o, 2.62)
    c = .30

    def carre(q, r):
        return [(-q, y - q, r), (q, y - q, r), (q, y + q, r), (-q, y + q, r)]
    plaque(o, carre(c, .03), .034, ACIER, .016, "Metal")
    plaque(o, carre(c - .002, .028), .050, BLANC, .002)
    plaque(o, carre(c - .014, .020), .052, (.010, .065, .30), .002)
    plaque(o, [(-.255, y - .200, .012), (.255, y - .200, .012), (0, y + .235, .012)], .054, BLANC, .002)

    def encre(*q):                                     # repère du dessin : u vers la droite vue de face, v vers le haut, en cm depuis le centre
        plaque(o, [(-1.18 * p[0] / 100, y + p[1] / 100, *[k / 100 for k in p[2:]]) for p in q], .056, NOIR_P, .002)
    a = np.linspace(0, 2 * np.pi, 19)[:-1]
    encre(*zip(-.7 + 2.05 * np.cos(a), 9.7 + 2.45 * np.sin(a)))                                                         # tête
    encre((-2.6, 7.0, .8), (1.0, 7.1, .9), (1.9, 1.2, .6), (1.9, -2.6, .5), (-1.5, -2.6, .5), (-1.9, 1.2, .6))         # buste penché vers la marche
    encre((-1.7, 6.9, .5), (-3.2, 5.9, .5), (-6.4, 1.4, .5), (-5.0, .3, .5), (-1.4, 3.6, .4))                          # bras avant
    encre((.6, 6.9, .5), (2.7, 5.7, .5), (5.6, 1.8, .5), (4.3, .6, .5), (1.2, 3.3, .4))                                # bras arrière
    encre((-1.5, -2.2, .4), (1.0, -2.2, .4), (-2.6, -8.0, .4), (-4.8, -14.6, .3), (-7.6, -14.6, .3), (-7.4, -13.4, .3), (-6.4, -13.2, .2), (-4.7, -7.6, .4))   # jambe avant
    encre((-.8, -2.2, .4), (1.9, -2.2, .4), (4.0, -7.4, .4), (7.6, -12.6, .3), (7.2, -14.4, .3), (5.9, -14.0, .3), (2.0, -8.0, .4))                          # jambe arrière
    for k in range(6):                                 # bandes du passage, en perspective
        u = -17.5 + 6.2 * k
        encre((u, -18.6), (u + 3.2, -18.6), ((u + 3.2) * .86, -16.0), (u * .86, -16.0))


def borne(o):
    o.ajouter("Metal", (.045, .048, .052), *tour([(.085, 0), (.085, .025), (.060, .035), (.057, .70), (.066, .715), (.066, .745), (.057, .76), (.057, .84), (.052, .87), (.030, .895), (.008, .90)], 28))
    o.ajouter("Clair", BLANC, *tour([(.0585, .60), (.0600, .605), (.0600, .675), (.0585, .68)], 28))


def potelet_jaune(o):
    o.ajouter("Clair", (.42, .215, .012), *tour([(.042, 0), (.042, .86), (.036, .885), (.012, .895)], 24))
    o.ajouter("Metal", (.045, .048, .052), *tour([(.0425, .70), (.0432, .702), (.0432, .77), (.0425, .772)], 24))


def cabane_roulotte(o):
    """Roulotte de restauration : comptoir ouvert vers +Z sous un auvent relevé, attelage vers +X."""
    L, y0, y1, l = 4.4, .52, 2.72, 1.02
    P, I = prisme([(-L / 2, y0, .10), (L / 2, y0, .10), (L / 2, y1, .28), (-L / 2, y1, .28)], -l, l, biseau=.035)
    P, N, I = lisser(P, I, 40)
    P, N, I, _ = affiner(P, N, I, P, .35)
    P, N, I, _ = affiner(P, N, I, P, .08, lambda M: (M[:, 0] > 1.25) & (M[:, 0] < 2.0) & (M[:, 2] > .9))      # porte et hublot
    peau = Peau(P, N, I)
    avant = lambda P: .5 - P[:, 2]
    peau.zone(dans([(-1.72, 1.32, .03), (1.10, 1.32, .03), (1.10, 2.42, .03), (-1.72, 2.42, .03)]), avant, mat="Clair", couleur=(.50, .50, .47), forme=plan_a(2, -.62), paroi=("Clair", (.42, .42, .40)))
    peau.zone(y_inf(1.02), y_sup(.94), couleur=(.42, .20, .02), mat="Clair", creux=-.002, sur=(0,))
    peau.joint(dans([(1.32, .66, .04), (1.95, .66, .04), (1.95, 2.42, .06), (1.32, 2.42, .06)]), avant)
    peau.zone(dans([(1.42, 1.60, .05), (1.85, 1.60, .05), (1.85, 2.24, .05), (1.42, 2.24, .05)]), avant, mat="Verre", couleur=VITRE, creux=.01, sur=(0,))
    peau.zone(dans([(-1.2, 1.60, .05), (.6, 1.60, .05), (.6, 2.24, .05), (-1.2, 2.24, .05)]), lambda P: .5 + P[:, 2], mat="Verre", couleur=VITRE, creux=.01, sur=(0,))
    peau.poser(o, .5)
    o.ajouter("Sombre", JOINT, *boite((1.40, 1.42, l + .01), (.10, .03, .03), .006))
    # comptoir, plan de travail, matériel
    P, I = boite((-.31, 1.30, l + .14), (3.0, .045, .42), .012)
    o.ajouter("Clair", TECK, P, I)
    for x in (-1.6, -.31, .98):
        o.ajouter("Metal", ACIER, *barre([(x, 1.28, l + .30), (x, 1.02, l + .01)], .012, 6))
    o.ajouter("Metal", ALU, *boite((-.31, 1.30, -.38), (2.75, .06, .46), .01))
    o.ajouter("Metal", ALU, *prisme([(-1.55, 2.30), (-.15, 2.30), (-.35, 2.05), (-.35, 1.98), (-1.35, 1.98), (-1.35, 2.05)], -.61, -.15, biseau=.006))
    o.ajouter("Sombre", PLASTIQUE, *boite((-.85, 1.40, -.40), (.90, .14, .38), .015))
    o.ajouter("Clair", BLANC, *boite((.72, 1.66, -.42), (.50, .70, .36), .03))
    for k in range(6):
        o.ajouter("Clair", ((.40, .02, .015), (.50, .30, .02), (.05, .15, .05))[k % 3], *tour([(.032, 0), (.034, .13), (.014, .17), (.012, .21)], 10, "y", (-1.5 + .09 * k, 1.322, l + .05)))
    # auvent relevé : toile rayée sur cadre, vérins
    a, b = np.array([0, 2.46, l + .01]), np.array([0, 2.80, l + 1.18])
    d = unite(b - a)
    e = np.array([0, d[2], -d[1]]) * .018
    for k in range(12):
        x0, x1 = -1.80 + 3.0 * k / 12, -1.80 + 3.0 * (k + 1) / 12
        o.ajouter("Clair" if k % 2 else "Peinture", BLANC if k % 2 else PLEIN, *anneaux([[(x, *(q + s * e)[1:]) for x, s in ((x0, -1), (x1, -1), (x1, 1), (x0, 1))] for q in (a, b)]), lisse=20)
        P, I = prisme([(x0, b[1] - .20, .06), (x1, b[1] - .20, .06), (x1, b[1] + .02), (x0, b[1] + .02)], b[2] - .004, b[2] + .008)
        o.ajouter("Clair" if k % 2 else "Peinture", BLANC if k % 2 else PLEIN, P, I)
    for x in (-1.72, 1.12):
        o.ajouter("Metal", ACIER, *barre([(x, 1.95, l + .02), (x, 2.70, l + .92)], .013, 6))
    for k in range(8):                                 # guirlande
        o.ajouter("Lampe", (1., .72, .38), *galet((-1.62 + .38 * k, 2.56 - .03 * (k % 2), l + 1.12), (.030, .038, .030), 2, 10))
    o.ajouter("Sombre", JOINT, *barre([(-1.75, 2.62, l + 1.12), (1.15, 2.62, l + 1.12)], .006, 5))
    # châssis, essieu, attelage, béquilles, gaz, cheminée, ardoise vierge
    o.ajouter("Sombre", PLASTIQUE, *boite((0, .47, 0), (L - .3, .10, 1.7), .02))
    for s in (-1, 1):
        roue(o, -.35, s * .93, .31, .18, "tole", s)
        o.ajouter("Sombre", PLASTIQUE, *prisme([(np.cos(t) * r - .35, np.sin(t) * r + .31) for r, k in ((.36, 1), (.385, -1)) for t in np.linspace(.1, np.pi - .1, 13)[::k]], s * .84, s * 1.06))
        o.ajouter("Sombre", PLASTIQUE, *barre([(1.95, .47, s * .55), (2.55, .44, .0)], .035, 6))
        for x in (-1.95, 1.75):
            o.ajouter("Metal", ACIER, *barre([(x, .48, s * .80), (x, .03, s * .80)], .024, 8))
            o.ajouter("Metal", ACIER, *boite((x, .015, s * .80), (.16, .03, .16), .005))
        o.ajouter("Lampe", FEU, *boite((-L / 2 - .005, .72, s * .82), (.03, .10, .22), .008))
    o.ajouter("Metal", ACIER, *barre([(-.35, .31, -.85), (-.35, .31, .85)], .03, 8))
    o.ajouter("Metal", ACIER, *barre([(2.4, .0, 0), (2.4, .62, 0)], .028, 8))
    for z in (-.18, .18):
        o.ajouter("Clair", (.45, .46, .47), *tour([(.12, 0), (.145, .03), (.145, .42), (.09, .50), (.05, .52), (.05, .58)], 18, "y", (2.02 + .28, .52, z)))
    o.ajouter("Metal", ALU, *tour([(.09, 0), (.09, .22), (.14, .22), (.14, .25), (.03, .30)], 16, "y", (-.85, y1 - .02, -.35)))
    P, I = prisme([(-2.1, .03), (-1.55, .03), (-1.55, .95, .03), (-2.1, .95, .03)], -.012, .012, biseau=.004)
    for t in (-1, 1):
        o.ajouter("Sombre", (.022, .026, .025), np.stack([P[:, 0] + .35, P[:, 1], P[:, 2] + 1.95 + t * (.95 - P[:, 1]) * .24], 1), I)


def parasol(o):
    n = 8
    R, y0, y1 = 1.40, 2.02, 2.42
    a = np.arange(n * 4) * 2 * np.pi / (n * 4)
    creux = 1 - .045 * np.sin(np.arange(n * 4) * np.pi / 4) ** 2      # la toile rentre entre les baleines
    A = []
    for k, e in ((1., 0), (.66, 0), (.33, 0), (.012, 0), (.012, -.012), (.33, -.012), (.66, -.012), (1., -.012)):
        r = R * k * (1 - (1 - creux) * k)
        A.append(np.stack([r * np.cos(a), 0 * a + y1 - (y1 - y0) * k ** 1.15 + e, r * np.sin(a)], 1))
    A = np.array(A)
    P, I = A.reshape(-1, 3), bandes(len(A), n * 4, ferme=True)
    o.ajouter("Peinture", PLEIN, *orienter(P, I), lisse=30)
    for k in range(n * 4):                             # lambrequin
        p, q = A[0][k], A[0][(k + 1) % (n * 4)]
        v = unite(np.array([p[0], 0, p[2]])) * .006
        o.ajouter("Peinture", (.80, .80, .80), *anneaux([[p, q, q + v, p + v], [p - [0, .13, 0], q - [0, .13, 0], q + v - [0, .13, 0], p + v - [0, .13, 0]]]), lisse=20)
    o.ajouter("Clair", TECK, *barre([(0, .05, 0), (0, y1 + .02, 0)], .024, 12))
    o.ajouter("Clair", TECK, *galet((0, y1 + .055, 0), (.032, .05, .032), 2, 12))
    for k in range(n):
        d = np.array([np.cos(k * 2 * np.pi / n), 0, np.sin(k * 2 * np.pi / n)])
        o.ajouter("Clair", TECK, *barre([d * .04 + [0, y1 - .05, 0], d * R * .5 + [0, y1 - (y1 - y0) * .5 ** 1.15 - .024, 0], d * R * .97 + [0, y0 - .005, 0]], .011, 5))
        o.ajouter("Clair", TECK, *barre([d * .04 + [0, 1.86, 0], d * R * .5 + [0, y1 - (y1 - y0) * .5 ** 1.15 - .03, 0]], .010, 5))
    o.ajouter("Clair", TECK, *tour([(.05, 1.80), (.05, 1.90)], 14))
    o.ajouter("Clair", BETON, *tour([(.27, 0), (.28, .02), (.28, .06), (.24, .09), (.05, .10), (.045, .30), (.035, .31)], 28))


def reservoir_eau(o):
    """Citerne de jardin en polyéthylène nervuré, sur dalle."""
    o.ajouter("Clair", BETON, *boite((0, .06, 0), (1.45, .12, 1.45), .02))
    q = [(.55, .12), (.575, .15)]
    for k in range(5):
        y = .27 + .21 * k
        q += [(.575, y - .05), (.592, y - .03), (.592, y + .03), (.575, y + .05)]
    q += [(.575, 1.30), (.55, 1.38), (.42, 1.47), (.24, 1.52), (.235, 1.55)]
    o.ajouter("Peinture", PLEIN, *tour(q, 40), lisse=30)
    o.ajouter("Sombre", PLASTIQUE, *tour([(.255, 1.53), (.26, 1.545), (.26, 1.585), (.235, 1.60), (.06, 1.61)], 32))
    for k in range(12):
        a = k * np.pi / 6
        o.ajouter("Sombre", PLASTIQUE, *boite((.262 * np.cos(a), 1.565, .262 * np.sin(a)), (.022, .03, .022), .004))
    o.ajouter("Metal", (.40, .27, .09), *barre([(.56, .24, 0), (.68, .24, 0), (.71, .20, 0)], .017, 8))
    o.ajouter("Sombre", (.30, .015, .01), *boite((.645, .285, 0), (.08, .014, .02), .004))
    o.ajouter("Clair", GRIS, *barre([(0, 1.44, .58 - .12), (0, 1.52, .56), (0, 1.40, .64), (0, .12, .64)], .025, 8))


def climatiseur(o):
    """Unité extérieure, grille vers +X."""
    c = (.68, .68, .65)
    y0, H, L, e = .08, .55, .80, .29
    for z in (-.27, .27):
        o.ajouter("Sombre", PLASTIQUE, *boite((0, .04, z), (.34, .08, .06), .01))
    P, N, I = lisser(*boite((0, y0 + H / 2, 0), (e, H, L), .012), 60)
    P, N, I, _ = affiner(P, N, I, P, .07)
    peau = Peau(P, N, I, "Clair", c)
    zc, r = -.10, .225
    peau.zone(lambda P: np.hypot(P[:, 1] - y0 - H / 2, P[:, 2] - zc) - r, x_sup(.1), couleur=JOINT, forme=plan_a(0, e / 2 - .06), paroi=("Clair", c))
    peau.joint(lambda P: P[:, 2] - .19, x_sup(0.), large=.004, creux=.004)
    for y in np.arange(y0 + .08, y0 + .30, .035):      # ouïes de côté
        peau.zone(lambda P, y=y: np.abs(P[:, 1] - y) - .008, lambda P: np.abs(P[:, 0]) - .10, lambda P: .39 - P[:, 2], couleur=JOINT, creux=.008, sur=(0,))
    peau.poser(o)
    m = np.array([e / 2, y0 + H / 2, zc])
    for k in range(3):                                 # pales
        a = np.linspace(0, 1.5, 7) + k * 2 * np.pi / 3
        A = [[m + [-.030 + .022 * (i - 3) / 3 - .004 * t, q * np.sin(b), q * np.cos(b)] for t, s in ((0, 1), (1, -1)) for i, b in list(enumerate(a))[::s]] for q in (.05, .20)]
        o.ajouter("Sombre", (.05, .05, .052), *anneaux(A), lisse=60)
    o.ajouter("Sombre", (.05, .05, .052), *tour([(.055, -.05), (.055, -.012), (.03, -.004)], 18, "x", m))
    b = np.linspace(0, 2 * np.pi, 41)
    for q in np.linspace(.045, .225, 9):
        o.ajouter("Clair", c, *barre(m + np.stack([0 * b + .004 + .006 * (q < .2), q * np.sin(b), q * np.cos(b)], 1), .0024, 4))
    for k in range(10):
        a = k * 2 * np.pi / 10
        o.ajouter("Clair", c, *barre([m + [.012, .04 * np.sin(a), .04 * np.cos(a)], m + [.004, .23 * np.sin(a), .23 * np.cos(a)]], .003, 4))
    o.ajouter("Clair", c, *tour([(.046, 0), (.046, .010), (.03, .016)], 18, "x", m))
    P, I = boite((0, y0 + .14, L / 2 + .02), (.13, .20, .05), .012)
    o.ajouter("Clair", (.55, .55, .53), P, I)
    for y, r in ((.13, .011), (.18, .014)):
        o.ajouter("Metal", (.40, .27, .09), *barre([(.02, y0 + y - .04, L / 2 + .03), (.02, y0 + y - .04, L / 2 + .075)], r * 1.4, 8))
        o.ajouter("Sombre", PLASTIQUE, *barre(courbe([(.02, y0 + y - .04, L / 2 + .07), (-.05, y0 + y - .05, L / 2 + .085), (-.15, y0 + y - .03, L / 2 + .075)], 10), r * 1.5, 8))


def chauffe_eau_solaire(o):
    """Deux capteurs plans et ballon horizontal en tête, sur châssis ; face au soleil vers +X."""
    pente = np.radians(18)
    c, s = np.cos(pente), np.sin(pente)

    def poser(P):                                      # repère du capteur : u vers le haut de la pente (-X)
        return np.stack([.95 - P[:, 0] * c + P[:, 1] * s, .10 + P[:, 0] * s + P[:, 1] * c, -P[:, 2]], 1)
    for z in (-.53, .53):
        for mat, k, P, I in (("Metal", ALU, *boite((1.0, .045, z), (2.0, .09, 1.0), .008)), ("Verre", (.010, .013, .030), *boite((1.0, .088, z), (1.93, .012, .93), .003))):
            o.ajouter(mat, k, poser(P), I)
        for q in np.linspace(-.4, .4, 9):
            P, I = boite((1.0, .0945, z + q), (1.86, .003, .006))
            o.ajouter("Verre", (.030, .034, .050), poser(P), I)
    H = .10 + 2.0 * s
    x = .95 - 2.0 * c
    y = H + .33
    for z in (-.95, .95):
        P, I = boite((1.0, -.02, z), (2.05, .04, .04), .005)
        o.ajouter("Metal", ALU, poser(P), I)
        o.ajouter("Metal", ALU, *barre([(x + .10, 0, z), (x + .10, H + .10, z)], .022, 4))
        o.ajouter("Metal", ALU, *barre([(x + .10, .02, z), (.93, .02, z)], .022, 4))
        o.ajouter("Metal", ALU, *barre([(x + .10, H * .75, z), (-.1, .03, z)], .018, 4))
        o.ajouter("Metal", ALU, *boite((.93, .05, z), (.05, .10, .05), .006))
    for z in (-.62, .62):
        o.ajouter("Metal", ALU, *prisme([(x - .30, H + .02), (x + .30, H + .02), (x + .24, H + .16, .04), (x - .24, H + .16, .04)], z - .03, z + .03))
    o.ajouter("Clair", (.70, .70, .68), *tour([(.10, -1.0), (.22, -.985), (.275, -.93), (.285, -.87), (.285, .87), (.275, .93), (.22, .985), (.10, 1.0)], 32, "z", (x, y, 0)))
    for z in (-.88, .88):
        o.ajouter("Metal", ALU, *tour([(.288, -.02), (.292, -.015), (.292, .015), (.288, .02)], 32, "z", (x, y, z)))
    for z in (-1.0, 1.0):
        o.ajouter("Sombre", PLASTIQUE, *tour([(.09, -.02), (.09, .02)], 16, "z", (x, y, z)))
        P = poser(np.array([[1.96, .05, -z * 1.02]]))
        o.ajouter("Metal", (.33, .16, .08), *barre(courbe([P[0] - [0, 0, z * .04], P[0] + [-.02, .06, z * .02], (x + .10, y - .12, z * 1.03), (x, y - .10, z * .99)], 14), .013, 8))
    o.deplacer((.13, 0, 0))


def antenne_mat(o):
    """Pylône triangulaire en treillis, trois panneaux relais, faisceau hertzien, échelle et armoire."""
    H, r0, r1 = 14.0, .62, .30
    o.ajouter("Clair", BETON, *boite((0, .10, 0), (2.0, .20, 2.0), .03))
    b = np.arange(3) * 2 * np.pi / 3 + np.pi / 6
    n = 17
    y = np.linspace(.20, H, n + 1)
    r = r0 + (r1 - r0) * (y - .2) / (H - .2)
    m = [np.stack([r * np.cos(k), y, r * np.sin(k)], 1) for k in b]
    for k in range(3):
        p, q = m[k], m[(k + 1) % 3]
        o.ajouter("Metal", GRIS, *barre(p[[0, -1]], .036, 8))
        o.ajouter("Metal", GRIS, *boite(p[0] + [0, .012, 0], (.2, .025, .2), .005))
        for i in range(n):
            o.ajouter("Metal", GRIS, *barre([p[i], q[i + 1]] if i % 2 else [q[i], p[i + 1]], .016, 5))
            o.ajouter("Metal", GRIS, *barre([p[i + 1], q[i + 1]], .016, 5))
    o.ajouter("Metal", GRIS, *barre([(0, H - 1.2, 0), (0, 14.55, 0)], .04, 8))
    o.ajouter("Metal", CHROME, *barre([(0, 14.5, 0), (0, 15.0, 0)], [.014, .004], 6))
    for h in (H - .15, H - 1.55):
        for k in range(3):
            o.ajouter("Metal", GRIS, *barre([(r1 * .5 * np.cos(b[k]), h, r1 * .5 * np.sin(b[k])), (.78 * np.cos(b[k]), h, .78 * np.sin(b[k]))], .024, 6))
    for k in range(3):                                 # panneaux relais, coffret derrière chacun
        c, s = np.cos(b[k]), np.sin(b[k])
        o.ajouter("Metal", GRIS, *barre([(.78 * c, H - 2.0, .78 * s), (.78 * c, H + .25, .78 * s)], .028, 8))
        depuis = o.marque()
        P, I = boite((.13, 0, 0), (.13, 2.0, .29), .035)
        o.ajouter("Clair", BLANC, P, I, lisse=60)
        o.ajouter("Clair", (.55, .55, .54), *boite((-.13, -.35, 0), (.14, .52, .32), .02))
        for t in (-.08, 0, .08):
            o.ajouter("Sombre", PLASTIQUE, *barre(courbe([(.11, -1.0, t), (.05, -1.18, t), (-.12, -.9, t * .6), (-.13, -.62, t)], 10), .009, 5))
        for t in (-.7, .7):
            o.ajouter("Metal", ACIER, *boite((.03, t, 0), (.10, .05, .08), .008))
        o.deplacer((.80 * c, H - .85, .80 * s), -b[k], depuis)
    o.ajouter("Clair", BLANC, *tour([(.06, 0), (.30, .08), (.31, .10), (.31, .20), (.29, .22), (.05, .25)], 28, "x", (.36, 11.2, .10)))
    o.ajouter("Metal", ACIER, *barre([(.24, 11.2, -.25), (.24, 11.2, .30)], .03, 8))
    p = np.stack([np.interp([0.4, 13.8], y, r) * .5 * np.cos(b[1] + np.pi / 3), [0.4, 13.8], np.interp([0.4, 13.8], y, r) * .5 * np.sin(b[1] + np.pi / 3)], 1) * [1.12, 1, 1.12]
    t = np.array([-np.sin(b[1] + np.pi / 3), 0, np.cos(b[1] + np.pi / 3)]) * .17
    for s in (-1, 1):
        o.ajouter("Metal", GRIS, *barre(p + s * t, .016, 5))
    for q in np.linspace(.01, .99, 46):
        x = p[0] + (p[1] - p[0]) * q
        o.ajouter("Metal", GRIS, *barre([x - t, x + t], .011, 4))
    o.ajouter("Clair", (.52, .53, .52), *boite((.35, .85, 1.45), (.75, 1.30, .60), .02))
    o.ajouter("Clair", BETON, *boite((.35, .10, 1.45), (.95, .20, .80), .02))
    o.ajouter("Sombre", JOINT, *boite((.35, .87, 1.752), (.012, 1.12, .006)))
    o.ajouter("Sombre", PLASTIQUE, *boite((.42, .95, 1.755), (.03, .12, .02), .004))
    o.ajouter("Clair", GRIS, *boite((.12, .35, .80), (.14, .06, .75), .01))
    o.ajouter("Lampe", FEU, *tour([(.05, 0), (.055, .10), (.025, .14)], 12, "y", (.0, 14.52, .0)))


# ---------------------------------------------------------------- balisage maritime (AIEA/AISM, région A : bâbord rouge)
def balise(o, voyant, couleurs, forme):
    """Bouée lumineuse : flotteur lesté, corps, voyant, feu. `couleurs` : (corps, bande, voyant, feu)."""
    corps, bande, sommet, feu = couleurs
    o.ajouter("Peinture", bande, *tour([(.62, -.55), (.85, -.42), (.92, -.10), (.92, .32), (.86, .42), (.30, .47)], 36))
    o.ajouter("Sombre", PNEU, *tour([(.925, .02), (.955, .05), (.955, .17), (.925, .20)], 36))
    o.ajouter("Metal", ACIER, *tour([(.10, -1.75), (.10, -.55)], 14))
    o.ajouter("Sombre", CARENE, *tour([(.24, -1.95), (.30, -1.90), (.30, -1.62), (.24, -1.57)], 20))
    if forme == "cylindre":
        o.ajouter("Peinture", corps, *tour([(.55, .44), (.58, .47), (.58, 1.78), (.55, 1.81), (.12, 1.84)], 32))
    elif forme == "cone":
        o.ajouter("Peinture", corps, *tour([(.60, .44), (.62, .47), (.62, .56), (.20, 1.84), (.12, 1.87)], 32))
    else:
        o.ajouter("Peinture", corps, *tour([(.48, .44), (.50, .47), (.32, 1.30)], 32))
        o.ajouter("Peinture", sommet, *tour([(.325, 1.30), (.22, 1.80), (.12, 1.86)], 32))
    for k in range(3):                                 # anneaux de levage et réflecteur radar
        a = k * 2 * np.pi / 3
        b = np.linspace(0, np.pi, 9)
        d = np.array([np.cos(a), 0, np.sin(a)])
        o.ajouter("Metal", ACIER, *barre(d * .74 + np.stack([0 * b, .43 + .11 * np.sin(b), 0 * b], 1) + np.cos(b)[:, None] * np.array([-d[2], 0, d[0]]) * .08, .016, 6))
    o.ajouter("Metal", ACIER, *barre([(0, 1.8, 0), (0, 2.05, 0)], .05, 10))
    y = 2.05
    if voyant == "cylindre":
        o.ajouter("Peinture", sommet, *tour([(.17, y), (.18, y + .01), (.18, y + .39), (.17, y + .40)], 24))
        y += .40
    elif voyant == "cone":
        o.ajouter("Peinture", sommet, *tour([(.21, y), (.21, y + .02), (.035, y + .40)], 24))
        y += .40
    else:                                              # cardinale nord : deux cônes pointe en haut
        for _ in range(2):
            o.ajouter("Peinture", sommet, *tour([(.21, y), (.21, y + .02), (.035, y + .38)], 24))
            y += .44
    o.ajouter("Metal", ACIER, *barre([(0, y - .02, 0), (0, y + .14, 0)], .035, 8))
    y += .14
    o.ajouter("Sombre", PLASTIQUE, *tour([(.10, y), (.11, y + .02), (.11, y + .07), (.085, y + .09)], 20))
    o.ajouter("Lampe", feu, *tour([(.075, y + .085), (.08, y + .10), (.08, y + .20), (.06, y + .235)], 20))
    o.ajouter("Sombre", PLASTIQUE, *tour([(.085, y + .23), (.085, y + .25), (.02, y + .27)], 20))
    o.ajouter("Metal", CHROME, *barre([(0, y + .26, 0), (0, y + .34, 0)], [.006, .002], 5))


# ---------------------------------------------------------------- catalogue
def teintes(*t):
    return [{"couleur": list(c), "poids": p} for p, c in t]


BLANCHE, GRISE, ARGENT, NOIRE, ROUGE, BLEUE = (.78, .78, .76), (.13, .135, .14), (.42, .43, .44), (.012, .012, .014), (.33, .012, .010), (.018, .060, .19)
# Parts comptées à l'œil sur 181 véhicules des vues de rue libres de 2019 et 2025 (Panoramax, refs/index.csv) : un ordre de grandeur, pas une statistique du parc
AUTOS = teintes((.38, BLANCHE), (.21, ARGENT), (.15, GRISE), (.09, NOIRE), (.08, BLEUE), (.05, (.20, .16, .10)), (.04, ROUGE))
COQUES = teintes((.85, BLANCHE), (.10, (.018, .030, .070)), (.05, GRISE))
VIVES = teintes((.35, (.02, .16, .36)), (.25, BLANCHE), (.15, (.45, .30, .02)), (.15, (.03, .22, .12)), (.10, ROUGE))
BOITES = teintes((.25, (.045, .11, .24)), (.25, (.26, .055, .025)), (.15, (.30, .31, .31)), (.10, (.055, .15, .085)), (.10, (.38, .17, .03)), (.10, BLANCHE), (.05, NOIRE))
# Balisage de la région A : la couleur est dans les sommets, l'instance reste blanche
ROUGE_B, VERT_B, JAUNE_B, NOIR_B = (.52, .010, .012), (.012, .20, .050), (.62, .42, .010), (.014, .014, .015)

# nom : (famille, fonction, arguments, dimensions visées x, y, z (None : libre), teintes)
OBJETS = {
    "citadine": ("vehicule", voiture, ("citadine",), (4.0, 1.48, 1.75), AUTOS),
    "berline": ("vehicule", voiture, ("berline",), (4.65, 1.45, 1.82), AUTOS),
    "suv": ("vehicule", voiture, ("suv",), (4.5, 1.70, 1.85), AUTOS),
    "pickup": ("vehicule", voiture, ("pickup",), (5.3, 1.82, 1.87), AUTOS),
    "fourgon": ("vehicule", voiture, ("fourgon",), (5.3, 2.3, 2.0), AUTOS),
    "camion": ("vehicule", camion, (), (7.5, 3.0, 2.4), teintes((.6, BLANCHE), (.15, BLEUE), (.1, ROUGE), (.15, ARGENT))),
    "bus": ("vehicule", bus, (), (11.5, 3.1, 2.55), teintes((.6, BLANCHE), (.2, (.45, .20, .02)), (.2, (.02, .16, .20)))),
    "scooter": ("vehicule", scooter, (), (1.9, 1.15, .7), teintes((.3, NOIRE), (.25, BLANCHE), (.15, GRISE), (.15, ROUGE), (.15, BLEUE))),
    "voilier": ("bateau", voilier, (), (12., None, 3.9), COQUES),
    "catamaran": ("bateau", catamaran, (), (13., None, 7.2), COQUES),
    "vedette": ("bateau", vedette, (), (8., None, 2.7), COQUES),
    "poti_marara": ("bateau", poti_marara, (), (6.5, None, 2.1), VIVES),
    "barque": ("bateau", barque, (), (4.5, None, 1.6), VIVES),
    "ferry": ("bateau", ferry, (), (65., None, 16.), COQUES),
    "cargo": ("bateau", cargo, (), (100., None, 16.), teintes((.4, (.020, .045, .11)), (.3, (.015, .016, .018)), (.2, (.02, .09, .07)), (.1, (.20, .02, .015)))),
    "conteneur_20": ("port", conteneur, (6.058,), (6.058, 2.591, 2.438), BOITES),
    "conteneur_40": ("port", conteneur, (12.192,), (12.192, 2.591, 2.438), BOITES),
    "grue_quai": ("port", grue_quai, (), (None, 35., None), teintes((.6, (.45, .30, .02)), (.4, (.02, .12, .30)))),
    "chariot": ("port", chariot, (), (None, 5.4, 6.1), teintes((.5, (.50, .28, .015)), (.5, (.42, .03, .012)))),
    "lampadaire": ("rue", lampadaire, (), (None, 8., None), []),
    "lampadaire_double": ("rue", lampadaire, (2,), (None, 8., None), []),
    "lanterne_double": ("rue", lanterne_double, (), (None, 8.43, None), []),
    "barriere_croix": ("rue", barriere_croix, (), (1.99, 1.06, .09), []),
    "panneau_stop": ("rue", panneau_stop, (), (None, None, .80), []),
    "panneau_sens_interdit": ("rue", panneau_sens_interdit, (), (None, None, .65), []),
    "panneau_pietons": ("rue", panneau_pietons, (), (None, None, .60), []),
    "poteau_bois": ("rue", poteau_bois, (), (None, 9., None), []),
    "poteau_beton": ("rue", poteau_beton, (), (None, 9., None), []),
    "abribus": ("rue", abribus, (), (4., 2.5, 1.6), []),
    "banc": ("rue", banc, (), (1.8, .85, None), []),
    "poubelle": ("rue", poubelle, (), (.55, 1.05, .55), []),
    "feu_tricolore": ("rue", feu_tricolore, (), (None, 3.33, None), []),
    "panneau": ("rue", panneau, (), (None, 2.65, .65), []),
    "borne": ("rue", borne, (), (.17, .9, .17), []),
    "potelet_jaune": ("rue", potelet_jaune, (), (.087, .895, .087), []),
    "cabane_roulotte": ("rue", cabane_roulotte, (), (None, 3., None), VIVES),
    "parasol": ("rue", parasol, (), (2.8, 2.5, 2.8), teintes((.3, (.55, .50, .40)), (.25, BLANCHE), (.2, (.45, .05, .02)), (.25, (.02, .16, .30)))),
    "reservoir_eau": ("rue", reservoir_eau, (), (1.45, 1.6, 1.45), teintes((.45, (.03, .10, .05)), (.35, NOIRE), (.20, (.42, .36, .25)))),
    "climatiseur": ("rue", climatiseur, (), (None, .63, .9), []),
    "chauffe_eau_solaire": ("rue", chauffe_eau_solaire, (), (None, None, 2.1), []),
    "antenne_mat": ("rue", antenne_mat, (), (None, 15., None), []),
    "balise_babord": ("balise", balise, ("cylindre", (ROUGE_B, ROUGE_B, ROUGE_B, FEU), "cylindre"), (None, None, 1.9), []),
    "balise_tribord": ("balise", balise, ("cone", (VERT_B, VERT_B, VERT_B, (.02, .85, .20)), "cone"), (None, None, 1.9), []),
    "bouee_cardinale": ("balise", balise, ("cones", (JAUNE_B, JAUNE_B, NOIR_B, PHARE), "cardinale"), (None, None, 1.9), []),
    "suv_petit": ("vehicule", voiture, ("suv_petit",), (4.2, 1.60, 1.80), AUTOS),                 # toujours à la fin : les rangs comptent
    "pickup_recent": ("vehicule", voiture, ("pickup_recent",), (5.35, 1.84, 1.92), AUTOS),
    "fourgonnette": ("vehicule", voiture, ("fourgonnette",), (4.4, 1.83, 1.83), AUTOS),
}


def produire():
    SORTIE.mkdir(parents=True, exist_ok=True)
    images()
    fiches = {"borne": fabriquer("borne")}             # le premier compile les noyaux, les autres les relisent
    with ProcessPoolExecutor(6) as ex:
        lourds = sorted(OBJETS, key=lambda n: OBJETS[n][0] not in ("vehicule", "bateau"))
        fiches |= zip(lourds, ex.map(fabriquer, lourds))
    doc = {"unites": "mètres, Y vers le haut (glTF), avant vers +X ; dimensions_m dans l'ordre x (longueur), y (hauteur), z (largeur) ; origine au sol, ou à la flottaison pour bateaux et balises",
           "couleurs_de_sommets": "RVB linéaire propre (multiplicateur de la teinte pour Peinture, lumière pour Lampe), A occultation (255 ouvert). Véhicules : RVB de Peinture = "
                                  "1 - (projections, coulures, rouille possible) ; plaque = Clair à B 255, R et V y donnent la position dans T_Plaques.png",
           "proportions": "objets courants, écrites de mémoire, non mesurées sur place", "objets": [fiches[n] for n in OBJETS]}
    (SORTIE / "objets.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    for f in doc["objets"]:
        x, y, z = f["dimensions_m"]
        print(f"{f['nom']:20} {x:7.2f} x {z:6.2f} x {y:6.2f} m {f['triangles']:7} tri  {', '.join(f['matieres'])}")


def fabriquer(nom):
    famille, fonction, args, vise, couleurs = OBJETS[nom]
    o = Objet()
    fonction(o, *args)
    return finir(o, nom, {"famille": famille, "vise_m": vise, "teintes": couleurs, "licence": LICENCE})


# ---------------------------------------------------------------- images des véhicules : salissures et plaques
def bruit(n, rng, pente, etire=(1., 1.)):
    """Bruit fractal raccordé sur ses bords, ramené à une répartition uniforme de 0 à 1."""
    k = np.fft.fftfreq(n) * n
    f = np.hypot(k[:, None] * etire[0], k[None] * etire[1])
    f[0, 0] = 1e9
    a = np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, n))) * f ** -pente).real
    r = np.empty(n * n)
    r[np.argsort(a, axis=None)] = np.arange(n * n) / (n * n)
    return r.reshape(n, n)


def salissures(n=1024):
    """Une image de 1,6 m de côté, raccordée : R poussière et gouttes de boue, V coulures vers le bas, B taches de rouille, A gouttes d'eau séchées."""
    rng = np.random.default_rng(77)
    q = np.arange(-9, 10)

    def semer(a, nombre, dessin):
        for _ in range(nombre):
            i, j = rng.integers(0, n, 2)
            np.maximum.at(a, ((i + q[:, None]) % n, (j + q[None]) % n), dessin())

    eclat = np.zeros((n, n))
    semer(eclat, 1500, lambda: np.clip(min(7., 1 + 1.9 * rng.exponential()) - np.hypot(q[:, None] * rng.uniform(.6, 1), q[None]), 0, 1) * rng.uniform(.4, 1))
    amas = .85 * (.62 * bruit(n, rng, 1.35) + .38 * bruit(n, rng, .55)) + .35 * eclat
    coul = np.zeros((n, n))
    for _ in range(420):                               # une coulure serpente à peine, et s'épuise
        i, j, long_, large = rng.integers(0, n), rng.uniform(0, n), int(rng.uniform(60, 520)), rng.uniform(.7, 3.2)
        k = np.arange(long_)
        c = j + np.cumsum(rng.normal(0, .10, long_))
        force = rng.uniform(.25, 1) * (1 - k / long_) ** .7 * np.clip(k / 12, 0, 1)
        cols = np.round(c).astype(int)[:, None] + q
        np.maximum.at(coul, ((i + k)[:, None] % n, cols % n), force[:, None] * np.exp(-((cols - c[:, None]) / large) ** 2))
    coul = .8 * coul + .30 * bruit(n, rng, 1.1, (9., 1.)) ** 2
    rouille = .60 * bruit(n, rng, 1.7) + .28 * bruit(n, rng, .9) + .12 * bruit(n, rng, .3)
    eau = .35 * bruit(n, rng, .8)

    def anneau():
        d, r = np.hypot(q[:, None], q[None]), rng.uniform(1.6, 6.5)
        return (np.exp(-((d - r) / .8) ** 2) + .25 * (d < r)) * rng.uniform(.25, 1)
    semer(eau, 2600, anneau)
    return (np.clip(np.stack([amas, coul, rouille, eau], -1), 0, 1) * 255).round().astype("u1")


# Traits de faux caractères, dans une case de 4 x 6 : l'allure d'un caractère de loin, mais ni un chiffre ni une lettre
FAUX = [[(0, 0, 4, 0), (4, 0, 4, 2), (4, 2, 1, 3), (1, 3, 1, 6), (3, 5, 4, 6)], [(0, 1, 0, 6), (0, 1, 3, 1), (4, 2, 4, 5), (1, 4, 4, 4), (2, 5, 2, 6)],
        [(0, 0, 4, 0), (0, 0, 1, 3), (1, 3, 4, 3), (0, 6, 4, 6), (2, 3, 0, 6)], [(4, 0, 4, 4), (0, 0, 0, 3), (0, 3, 4, 2), (0, 6, 4, 5), (2, 3, 2, 5)],
        [(0, 0, 4, 0), (4, 0, 1, 3), (0, 3, 4, 4), (4, 4, 4, 6), (0, 4, 0, 6)], [(0, 0, 0, 6), (0, 6, 4, 6), (2, 1, 4, 1), (4, 1, 4, 4), (2, 3, 4, 4)],
        [(1, 0, 4, 0), (0, 1, 0, 4), (0, 4, 4, 4), (3, 2, 3, 6), (0, 6, 2, 6)], [(0, 0, 4, 1), (4, 1, 4, 3), (0, 3, 4, 3), (0, 3, 0, 6), (3, 4, 3, 6)]]


def immatriculations(e=4):
    """Trente-deux plaques fictives de 256 x 64 : six faux caractères, un vide, un septième, comme la suite de chiffres et la lettre d'une plaque
    polynésienne (format écrit de mémoire). Trop flou pour être lu. Clair : encre, liseré et vis."""
    rng = np.random.default_rng(987)
    encre, bord = Image.new("L", (256 * e, 2048 * e)), Image.new("L", (256 * e, 2048 * e))
    d, b = ImageDraw.Draw(encre), ImageDraw.Draw(bord)
    for k in range(32):
        x0, y0 = 0, k * 64 * e
        for i in (0, 1, 2, 3, 4, 5, 6.75):
            for a, c, f, g in FAUX[rng.integers(0, len(FAUX))]:
                p = [(x0 + (18 + 27.5 * i + u / 4 * 17.5) * e, y0 + (13 + w / 6 * 38) * e) for u, w in ((a, c), (f, g))]
                d.line(p, fill=255, width=int(5.4 * e))
                for u, w in p:
                    d.ellipse([u - 2.7 * e, w - 2.7 * e, u + 2.7 * e, w + 2.7 * e], fill=255)
        b.rectangle([x0 + 2 * e, y0 + 2 * e, x0 + 254 * e, y0 + 62 * e], outline=90, width=int(1.6 * e))
        for u in (40, 216):
            b.ellipse([x0 + (u - 3) * e, y0 + 4 * e, x0 + (u + 3) * e, y0 + 10 * e], fill=110)
    encre = np.asarray(encre.filter(ImageFilter.GaussianBlur(4.6 * e)).resize((256, 2048), Image.BOX), "f4") * 1.5
    return np.clip(np.maximum(encre, np.asarray(bord.resize((256, 2048), Image.BOX), "f4")), 0, 255).round().astype("u1")


def images():
    for nom, a in (("T_Salissures", salissures()), ("T_Plaques", immatriculations())):
        f = SORTIE / f"{nom}.png"
        essai = f.with_suffix(".tmp")
        Image.fromarray(a).convert("RGBA" if a.ndim > 2 else "RGB").save(essai, "png")
        deposer(essai, f)


def deposer(essai, f):
    """Remplace f par le fichier d'essai, sauf s'ils sont identiques : une date qui bouge ferait tout réimporter dans Unreal."""
    if f.exists() and f.read_bytes() == essai.read_bytes():
        essai.unlink()
    else:
        essai.replace(f)


# ---------------------------------------------------------------- finition : occultation, écriture
def affiner(P, N, I, C, maxi, ou=None):
    """Coupe les arêtes plus longues que `maxi`, partout ou là où `ou` (milieu des arêtes) est vrai."""
    for _ in range(7):
        A, B = P[I], P[np.roll(I, -1, axis=1)]
        coupe = np.linalg.norm(A - B, axis=2) > maxi
        if ou:
            coupe &= ou(((A + B) / 2).reshape(-1, 3)).reshape(coupe.shape)
        if not coupe.any():
            break
        M, q = sommets_ajoutes(I, coupe, len(P))
        P = np.r_[P, (P[q[:, 0]] + P[q[:, 1]]) / 2]
        N = np.r_[N, unite(N[q[:, 0]] + N[q[:, 1]])]
        C = np.r_[C, (C[q[:, 0]] + C[q[:, 1]]) / 2]
        I, _ = subdiviser(I, M)
    return P, N, I, C


def directions(n):
    i = np.arange(n) + .5
    y = 1 - 2 * i / n
    a = np.pi * (1 + 5 ** .5) * i
    return np.stack([np.sqrt(1 - y * y) * np.cos(a), y, np.sqrt(1 - y * y) * np.sin(a)], 1)


def base_de(d):
    u = unite(np.cross([0.03, 1, .02], d))
    return np.stack([u, np.cross(d, u), d])


def profondeurs(T, d, taille):
    """Carte de profondeur des triangles T vus depuis la direction d, et ce qu'il faut pour y projeter un point."""
    B = base_de(d)
    Q = T @ B.T
    mini, maxi = Q.reshape(-1, 3).min(0), Q.reshape(-1, 3).max(0)
    e = (taille - 4) / max(maxi[0] - mini[0], maxi[1] - mini[1])
    S = (Q - [mini[0], mini[1], 0]) * [e, e, 1] + [2, 2, 0]
    sens = (S[:, 1, 0] - S[:, 0, 0]) * (S[:, 2, 1] - S[:, 0, 1]) - (S[:, 2, 0] - S[:, 0, 0]) * (S[:, 1, 1] - S[:, 0, 1])
    z, F = np.full((taille, taille), -np.inf), np.zeros((taille, taille, 1))
    projeter(S, np.repeat(np.sign(sens), 3).reshape(-1, 3, 1), z, F)
    return z, F[..., 0], lambda P: (P @ B.T - [mini[0], mini[1], 0]) * [e, e, 1] + [2, 2, 0], 1 / e


@numba.njit(cache=True)
def _visibles(T, P, N, D, B, taille):
    """Pour chaque sommet, moyenne des directions D dégagées, pondérée par le cosinus."""
    vu, total = np.zeros(len(P)), np.full(len(P), 1e-9)
    z = np.empty((taille, taille))
    S = np.empty((3, 3))
    for k in range(len(D)):
        b = B[k]
        mini, maxi = np.full(3, 1e18), np.full(3, -1e18)
        for t in range(len(T)):
            for i in range(3):
                for j in range(2):
                    q = b[j, 0] * T[t, i, 0] + b[j, 1] * T[t, i, 1] + b[j, 2] * T[t, i, 2]
                    mini[j], maxi[j] = min(mini[j], q), max(maxi[j], q)
        e = (taille - 4) / max(maxi[0] - mini[0], maxi[1] - mini[1])
        z[:] = -1e18
        for t in range(len(T)):
            for i in range(3):
                for j in range(3):
                    S[i, j] = b[j, 0] * T[t, i, 0] + b[j, 1] * T[t, i, 1] + b[j, 2] * T[t, i, 2]
                    if j < 2:
                        S[i, j] = (S[i, j] - mini[j]) * e + 2
            ux, uy, uz = S[1, 0] - S[0, 0], S[1, 1] - S[0, 1], S[1, 2] - S[0, 2]
            vx, vy, vz = S[2, 0] - S[0, 0], S[2, 1] - S[0, 1], S[2, 2] - S[0, 2]
            d = ux * vy - vx * uy
            if abs(d) < 1e-9:
                continue
            for py in range(int(np.ceil(min(S[0, 1], S[1, 1], S[2, 1]) - .5)), int(max(S[0, 1], S[1, 1], S[2, 1]) - .5) + 1):
                for px in range(int(np.ceil(min(S[0, 0], S[1, 0], S[2, 0]) - .5)), int(max(S[0, 0], S[1, 0], S[2, 0]) - .5) + 1):
                    x, y = px + .5 - S[0, 0], py + .5 - S[0, 1]
                    u, v = (x * vy - vx * y) / d, (ux * y - x * uy) / d
                    if u >= 0 and v >= 0 and u + v <= 1:
                        z[py, px] = max(z[py, px], S[0, 2] + u * uz + v * vz)
        for i in range(len(P)):
            w = N[i, 0] * D[k, 0] + N[i, 1] * D[k, 1] + N[i, 2] * D[k, 2]
            if w > .1:
                Q = P[i] + N[i] * 1.2 / e
                px = int((b[0, 0] * Q[0] + b[0, 1] * Q[1] + b[0, 2] * Q[2] - mini[0]) * e + 2)
                py = int((b[1, 0] * Q[0] + b[1, 1] * Q[1] + b[1, 2] * Q[2] - mini[1]) * e + 2)
                total[i] += w
                if not (0 <= px < taille and 0 <= py < taille) or b[2, 0] * Q[0] + b[2, 1] * Q[1] + b[2, 2] * Q[2] + 1.5 / e > z[py, px]:
                    vu[i] += w
    return vu / total


def occultation(P, N, T, sol):
    """Part du ciel et des alentours visible de chaque sommet (soixante-quatre directions)."""
    if sol:                                            # le sol, à l'aplomb de l'objet seulement
        a, b = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
        q = np.array([[a[0], 0, a[2]], [b[0], 0, a[2]], [b[0], 0, b[2]], [a[0], 0, b[2]]])
        T = np.r_[T, q[[[0, 1, 2], [0, 2, 3]]]]
    D = directions(64)
    return np.clip(_visibles(T, P, N, D, np.stack([base_de(d) for d in D]), 560), .06, 1)


def voisinage(P, N, a):
    """Moyenne sur les sommets proches de même orientation : efface les taches."""
    k = min(12, len(P))
    i = cKDTree(P + .05 * N).query(P + .05 * N, k)[1]
    w = np.einsum("ij,ikj->ik", N, N[i]) > .8
    return (a[i] * w).sum(1) / w.sum(1)


def finir(o, nom, fiche):
    """Assemble, met à la longueur visée, cuit l'occultation, écrit le GLB."""
    parties = []
    tout = np.concatenate([P for liste in o.m.values() for P, *_ in liste])
    if fiche["famille"] == "bateau":                   # moteurs et balcons compris ; la flottaison ne bouge pas
        e = fiche["vise_m"][0] / np.ptp(tout[:, 0])
        d = np.array([(tout[:, 0].min() + tout[:, 0].max()) / 2, 0, 0])
        o.m = {k: [((P - d) * e, N, I, C) for P, N, I, C in liste] for k, liste in o.m.items()}
    maxi = max(.25, np.ptp(tout, axis=0).max() / 8)
    for mat in MATIERES:
        if not o.m[mat]:
            continue
        P, N, I, C = [], [], [], []
        n = 0
        for p, nn, i, c in o.m[mat]:
            p, nn, i, c = affiner(p, nn, i, np.array(c), maxi)
            if mat == "Peinture" and o.usure:
                c = 1 - np.clip(o.usure(p, nn), 0, 1)
            P.append(p); N.append(nn); I.append(i + n); C.append(c)
            n += len(p)
        parties.append([mat, *map(np.concatenate, (P, N, I, C))])
    T = np.concatenate([P[I] for _, P, _, I, _ in parties])
    A = occultation(np.concatenate([p[1] for p in parties]), np.concatenate([p[2] for p in parties]), T,
                    fiche["famille"] not in ("bateau", "balise"))
    A = [voisinage(p[1], p[2], a) for p, a in zip(parties, np.split(A, np.cumsum([len(p[1]) for p in parties])[:-1]))]
    sortie = [{"nom": mat, "sommets": P, "triangles": I, "normales": N, "rugosite": RUGOSITE[mat], "couleur": PLEIN,
               "couleurs": np.round(np.c_[np.clip(C, 0, 1), a] * 255).astype("u1")} for (mat, P, N, I, C), a in zip(parties, A)]
    ecrire_glb(SORTIE / f"{nom}.tmp", sortie)
    deposer(SORTIE / f"{nom}.tmp", SORTIE / f"{nom}.glb")
    b = np.concatenate([p["sommets"] for p in sortie])
    return fiche | {"nom": nom, "fichier": f"{nom}.glb", "dimensions_m": np.round(np.ptp(b, axis=0), 3).tolist(),
                    "triangles": int(sum(len(p["triangles"]) for p in sortie)), "matieres": [p["nom"] for p in sortie]}


# ---------------------------------------------------------------- contrôle
def fautes_de(f):
    """Défauts mesurés sur le GLB écrit."""
    r = []
    G = lire(f["nom"])
    if f["matieres"] != [m for m in MATIERES if m in f["matieres"]]:
        r.append("ordre des matières")
    plats = envers = total = 0
    for I, A in G:
        if I.min() < 0 or I.max() >= len(A):
            return [*r, "indices"]
        if not np.isfinite(A).all():
            return [*r, "valeurs non finies"]
        P, N = A[:, :3], A[:, 3:6]
        if np.abs(np.linalg.norm(N, axis=1) - 1).max() > 2e-3:
            r.append("normales non unitaires")
        a = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
        s = np.linalg.norm(a, axis=1)
        plats += (s < 2e-9).sum()
        envers += (((a[:, None] * N[I]).sum(2) < 0).any(1) & (s > 1e-7)).sum()
        total += len(I)
    if plats > .005 * total:
        r.append(f"{plats / total:.2%} triangles plats")
    if envers > .005 * total:
        r.append(f"{envers / total:.2%} normales du mauvais côté")
    # un trou ou une face retournée montre un envers : on le cherche de vingt-six côtés
    T = np.concatenate([A[I][..., :3] for I, A in G])
    vus = dos = 0
    for d in directions(26):
        z, sens, *_ = profondeurs(T, d, 500)
        vus += (z > -np.inf).sum()
        dos += (sens < 0).sum()
    if dos > .001 * vus:
        r.append(f"envers visibles : {dos / vus:.2%} des pixels")
    P = T.reshape(-1, 3)
    bas, haut = P.min(0), P.max(0)
    if f["famille"] in ("bateau", "balise"):
        if not bas[1] < 0 < haut[1]:
            r.append("flottaison")
    elif abs(bas[1]) > .01:
        r.append(f"base à y = {bas[1]:.3f}")
    mesure = haut - bas
    if f["famille"] == "vehicule":                     # largeur sans les rétroviseurs, qui sont dans la moitié haute
        mesure[2] = np.ptp(P[P[:, 1] < .5 * haut[1], 2]) if f["nom"] != "scooter" else mesure[2]
    for axe, vise, m in zip("xyz", f["vise_m"], mesure):
        if vise and abs(m / vise - 1) > .03:
            r.append(f"{axe} = {m:.2f} m au lieu de {vise}")
    return r


def controler():
    fiches = json.loads((SORTIE / "objets.json").read_text(encoding="utf-8"))["objets"]
    with ProcessPoolExecutor(6) as ex:
        fautes = {f["nom"]: r for f, r in zip(fiches, ex.map(fautes_de, fiches)) if r}
    print(len(fiches), "objets contrôlés ; défauts :", json.dumps(fautes, ensure_ascii=False, indent=1) if fautes else "aucun")


# ---------------------------------------------------------------- planche
SOLEIL = unite(np.array([.35, .72, .62]))


def lire(nom):
    """Triangles du GLB écrit : position, normale, couleur propre, occultation, numéro de matière (n x 3 x 11)."""
    b = (SORTIE / f"{nom}.glb").read_bytes()
    n = int.from_bytes(b[12:16], "little")
    d, donnees = json.loads(b[20:20 + n]), b[28 + n:]
    r = []
    for p in d["meshes"][0]["primitives"]:
        x = {k: m74.accesseur(d, donnees, i) for k, i in p["attributes"].items()}
        I = m74.accesseur(d, donnees, p["indices"]).astype("i8").reshape(-1, 3)
        k = MATIERES.index(d["materials"][p["material"]]["name"])
        r.append((I, np.c_[x["POSITION"], x["NORMAL"], x["COLOR_0"] / 255., np.full(len(x["POSITION"]), k)].astype("f8")))
    return r


def ciel(d):
    """Luminance du décor dans la direction d : sol clair, horizon bâti sombre, ciel."""
    y = d[..., 1:2]
    haut = np.array([.72, .80, .90]) * (1 - np.clip(y, 0, 1) ** .5) + np.array([.16, .32, .68]) * np.clip(y, 0, 1) ** .5
    bas = np.array([.30, .29, .27])
    f = rampe(y, -.02, .05)
    return (bas * (1 - f) + haut * f) * (1 - .55 * np.exp(-((y - .03) / .07) ** 2))


def srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055) * 255


def image(nom, largeur, hauteur, azimut=.62, site=.24, teinte=None, passant=True):
    """L'objet vu de trois quarts : soleil, ombre portée, ciel, reflets. À côté, une silhouette de 1,75 m."""
    famille, teintes_ = OBJETS[nom][0], OBJETS[nom][4]
    teinte = np.array(teinte or (teintes_[0]["couleur"] if teintes_ else PLEIN))
    auto = famille == "vehicule"
    T = np.concatenate([A[I] for I, A in lire(nom)])
    mini, maxi = T[..., :3].reshape(-1, 3).min(0), T[..., :3].reshape(-1, 3).max(0)
    c = np.array([np.cos(azimut) * np.cos(site), np.sin(site), np.sin(azimut) * np.cos(site)])     # vers l'observateur
    droite = unite(np.cross([0, 1, 0], c))
    dessus = np.cross(c, droite)
    flotte = famille in ("bateau", "balise")
    if passant:
        coins = np.array([[x, 0, z] for x in (mini[0], maxi[0]) for z in (mini[2], maxi[2])])
        pied = droite * ((coins @ droite).max() + .55) + unite(c * [1, 0, 1]) * .2
        L, rect = [], [(-.17, -.02, 0, .86), (.02, .17, 0, .86), (-.23, .23, .80, 1.46), (-.30, -.22, .75, 1.42), (.22, .30, .75, 1.42)]
        for x0, x1, y0, y1 in rect:
            L.append(contour([(x0, y0, .04), (x1, y0, .04), (x1, y1, .07), (x0, y1, .07)]))
        a = np.linspace(0, 2 * np.pi, 20)[:-1]
        L.append(np.stack([.105 * np.cos(a), 1.62 + .13 * np.sin(a)], 1))
        for C in L:
            P = pied + C[:, :1] * droite + C[:, 1:] * [0, 1, 0]
            i = np.arange(1, len(C) - 1)
            A = np.c_[P, np.tile(c, (len(P), 1)), np.tile([.10, .11, .13, 1, 2], (len(P), 1))]
            T = np.r_[T, A[np.stack([0 * i, i, i + 1], 1)]]
    P = T[..., :3]
    milieu = (P.reshape(-1, 3).min(0) + P.reshape(-1, 3).max(0)) / 2
    recul = 2.6 * np.linalg.norm(np.ptp(P.reshape(-1, 3), axis=0)) / 1.4
    oeil = milieu + c * recul
    V = np.stack([(P - oeil) @ droite, (P - oeil) @ dessus, -(P - oeil) @ c], -1)
    q = V[..., :2] / V[..., 2:]
    a, b = q.reshape(-1, 2).min(0), q.reshape(-1, 2).max(0)
    e = min(largeur * .94 / (b[0] - a[0]), hauteur * .90 / (b[1] - a[1]))
    o = np.array([largeur / 2 - e * (a[0] + b[0]) / 2, hauteur / 2 + e * (a[1] + b[1]) / 2])
    S = np.stack([o[0] + e * q[..., 0], o[1] - e * q[..., 1], 1 / V[..., 2]], -1)
    z, G = np.full((hauteur, largeur), -np.inf), np.zeros((hauteur, largeur, 11))
    projeter(S, T, z, G)
    vide = z == -np.inf
    # rayon de chaque pixel, et le plan y = 0
    X, Y = np.meshgrid(np.arange(largeur) + .5, np.arange(hauteur) + .5)
    D = ((X - o[0]) / e)[..., None] * droite - ((Y - o[1]) / e)[..., None] * dessus - c
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(D[..., 1] < 0, -oeil[1] / D[..., 1], np.inf)
    ombre, _, vers, px = profondeurs(P, SOLEIL, 1800)

    def soleil(P, marge):
        q = vers(P)
        i = np.nan_to_num(q[..., :2]).astype(int)
        r = 0.
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                j = i + [dx, dy]
                dedans = ((j >= 0) & (j < 1800)).all(-1)
                j = np.clip(j, 0, 1799)
                r = r + ((q[..., 2] + marge > ombre[j[..., 1], j[..., 0]]) | ~dedans) / 9
        return r[..., None]

    N, vue = unite(G[..., 3:6]), -unite(D)
    col, A, mat = G[..., 6:9], G[..., 9:10], np.round(G[..., 10]).astype(int)
    sale = (1 - col[..., :1]) * .5
    col = np.where((auto & (mat == 4) & (col[..., 2] > .99))[..., None], .55, col)                    # plaques : l'image des caractères n'est pas lue ici
    col = np.where((mat == 0)[..., None], teinte * (1 - sale) + np.array([.165, .135, .100]) * sale if auto else col * teinte, col)
    nl = np.maximum((N * SOLEIL).sum(-1, keepdims=True), 0)
    nv = np.clip((N * vue).sum(-1, keepdims=True), 0, 1)
    R = 2 * nv * N - vue
    direct = nl * soleil(G[..., :3] + N * px * 1.5, 1.5 * px)
    diffus = col * (1.15 * direct * np.array([1, .95, .87]) + A * (.62 + .38 * N[..., 1:2]) * np.array([.36, .42, .50]))
    reflet = ciel(R) * np.sqrt(A)
    eclat = np.maximum((R * SOLEIL).sum(-1, keepdims=True), 0) ** 220 * (direct > .02) * 3
    fresnel = (1 - nv) ** 5
    force = np.array([.04, .06, .015, .0, .025, .05])[mat][..., None]
    lum = diffus + (reflet + eclat) * (force + (1 - force) * fresnel * np.array([.8, .9, .15, 0, .3, .5])[mat][..., None])
    metal = (mat == 3)[..., None]
    lum = np.where(metal, col * (reflet * .9 + 1.2 * direct + eclat * .3), lum)
    fond = ciel(unite(D))
    lum = np.where(vide[..., None], fond, lum)
    Q = oeil + np.where(np.isfinite(t), t, 0)[..., None] * D
    plan = np.isfinite(t) & (1 / np.maximum(t, 1e-9) > z)          # t est la profondeur : D avance de 1 vers le fond
    if flotte:
        eau = np.array([.02, .17, .20])
        lum = np.where(plan[..., None], np.where(vide[..., None], .75 * eau + .25 * fond[::-1], .5 * eau + .5 * lum), lum)
    else:
        sol = np.array([.26, .255, .245]) * (1.5 * SOLEIL[1] * soleil(Q, .02 + px) + .40)
        loin = np.clip(t / recul - 1.2, 0, 1)[..., None]
        lum = np.where(plan[..., None], sol * (1 - loin) + fond * loin, lum)
    return srgb(lum * .95)


def vignette(f):
    n = list(OBJETS).index(f["nom"])
    teinte = f["teintes"][n % len(f["teintes"])]["couleur"] if f["teintes"] else None
    azimut = {"bateau": .70, "rue": .95}.get(f["famille"], .62)
    im = Image.fromarray(image(f["nom"], 1280, 960, azimut, teinte=teinte).astype("u1")).resize((640, 480), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    x, y, z = f["dimensions_m"]
    d.text((6, 4), f"{f['nom']}  {x:.2f} x {z:.2f} x {y:.2f} m  {f['triangles'] / 1000:.1f} k", fill=(0, 0, 0), font=ImageFont.load_default(16))
    d.rectangle([0, 0, 639, 479], outline=(40, 40, 40))
    return im


def planche():
    fiches = json.loads((SORTIE / "objets.json").read_text(encoding="utf-8"))["objets"]
    with ProcessPoolExecutor(6) as ex:
        images = list(ex.map(vignette, fiches))
    page = Image.new("RGB", (6 * 640, -(-len(images) // 6) * 480), (255, 255, 255))
    for i, im in enumerate(images):
        page.paste(im, (i % 6 * 640, i // 6 * 480))
    PLANCHE.parent.mkdir(parents=True, exist_ok=True)
    page.save(PLANCHE)
    print(PLANCHE)


if __name__ == "__main__":
    for etape in sys.argv[1:] or ["produire", "controler", "planche"]:
        globals()[etape]()
