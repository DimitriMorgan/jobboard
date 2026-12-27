"""Images des façades, toutes fabriquées ici : intérieurs vus par les vitres, rideaux et stores, salissures des murs, tags, affichettes, fresques.

Aucun pixel ne vient d'une photo. Les lettrages sont inventés et illisibles, les motifs abstraits ; aucune marque, aucun visage.
  T_Bati_Interieurs  16 pièces, 4 x 4. Chacune est vue d'un point placé devant la fenêtre : la matière y retrouve l'endroit que touche le regard.
                     RVB couleur propre assombrie dans les coins, alpha : profondeur (0 à la vitre, 255 au mur du fond).
  T_Bati_Fonds       Les mêmes pièces sans leurs meubles : ce qu'on voit derrière eux quand on regarde de biais.
  T_Bati_Voiles      16 choses posées contre la vitre, 4 x 4 : rideaux, stores, affichettes, étalages. Alpha : ce qui cache la pièce.
  T_Bati_Salete      Raccordée sur ses bords. R coulures verticales, V moisissures, B fissures, A grandes plages de peinture. R, V et A : répartis de 0 à 1,
                     un seuil donne donc directement la part de mur couverte.
  T_Bati_Tags        4 x 4 : dix tags d'un trait, quatre lettrages pleins, deux feuilles de quatre affichettes.
  T_Bati_Fresques    4 bandes de 8 x 2 m.
Sorties : produits/unreal/matieres/T_Bati_*.png
Usage : python scripts/93_bati_images.py [interieurs] [voiles] [salete] [tags] [fresques]          (sans argument : tout, trois minutes)
"""
import importlib
import sys

import numba
import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi
from scipy.interpolate import splev, splprep

from commun import PRODUITS

SORTIE = PRODUITS / "unreal" / "matieres"
RECUL = 1.25                    # l'oeil fictif est à 1,25 profondeur de pièce devant la vitre : même nombre dans ue/bati.py
CASE = 512


def deposer(nom, a, mode=None):
    SORTIE.mkdir(parents=True, exist_ok=True)
    f = SORTIE / f"{nom}.png"
    essai = f.with_suffix(".tmp")
    Image.fromarray(np.clip(np.round(a), 0, 255).astype("u1"), mode).save(essai, "png")
    if f.exists() and f.read_bytes() == essai.read_bytes():            # une date qui bouge ferait tout réimporter
        essai.unlink()
    else:
        essai.replace(f)
    print(f, a.shape)


def srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055) * 255


# ---------------------------------------------------------------- intérieurs
@numba.njit(parallel=True, cache=True)
def toucher(O, D, B, loin):
    """Premier pavé touché par chaque rayon : distance, rang du pavé, axe de la face. Le pavé 0 est la pièce, vue du dedans."""
    n = len(O)
    T, K, A = np.full(n, loin), np.full(n, -1), np.zeros(n, np.int64)
    for i in numba.prange(n):
        for k in range(len(B)):
            t0, t1, a0, a1 = -1e9, 1e9, 0, 0
            for j in range(3):
                d = D[i, j] if abs(D[i, j]) > 1e-9 else 1e-9
                u, v = (B[k, j] - O[i, j]) / d, (B[k, j + 3] - O[i, j]) / d
                if u > v:
                    u, v = v, u
                if u > t0:
                    t0, a0 = u, j
                if v < t1:
                    t1, a1 = v, j
            if t0 > t1:
                continue
            t, a = (t1, a1) if k == 0 else (t0, a0)
            if 1e-4 < t < T[i]:
                T[i], K[i], A[i] = t, k, a
    return T, K, A


@numba.vectorize(["f8(f8, f8, f8)"], cache=True)
def brouille(a, b, c):
    h = (np.int64(a) * 374761393 + np.int64(b) * 668265263 + np.int64(c) * 2246822519) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65536.


class Piece:
    """Une pièce : x de gauche à droite, y vers le haut, z depuis la vitre, en mètres. Des pavés, chacun avec sa couleur et son dessin."""

    def __init__(self, W, H, D, murs, sol, plafond=(.72, .71, .68), dessin_sol="carreaux"):
        self.dims = np.array([W, H, D])
        self.b, self.c = [(0, 0, 0, W, H, D)], [(murs, "piece")]
        self.sol, self.plafond, self.dessin_sol = sol, plafond, dessin_sol

    def pave(self, x0, x1, y0, y1, z0, z1, rvb, dessin="uni"):
        self.b.append((min(x0, x1), min(y0, y1), min(z0, z1), max(x0, x1), max(y0, y1), max(z0, z1)))
        self.c.append((rvb, dessin))

    def table(self, x0, x1, z0, z1, h, rvb, ep=.04):
        self.pave(x0, x1, h - ep, h, z0, z1, rvb)
        for x in (x0 + .03, x1 - .07):
            for z in (z0 + .03, z1 - .07):
                self.pave(x, x + .04, 0, h - ep, z, z + .04, rvb)

    def chaise(self, x, z, rvb, dos=1):
        self.table(x - .21, x + .21, z - .21, z + .21, .45, rvb, .03)
        self.pave(x - .21, x + .21, .45, .88, z + .18 * dos, z + .21 * dos, rvb)

    def etageres(self, x0, x1, z0, z1, h, n, rvb, dessin):
        """Meuble ouvert vers la vitre (ou vers la pièce) : montants, tablettes et ce qu'elles portent."""
        self.pave(x0, x0 + .03, 0, h, z0, z1, rvb), self.pave(x1 - .03, x1, 0, h, z0, z1, rvb)
        self.pave(x0, x1, 0, h, z1 - .02, z1, tuple(.7 * c for c in rvb))
        for k in range(n + 1):
            y = .08 + (h - .1) * k / n
            self.pave(x0, x1, y - .02, y, z0, z1, rvb)
            if k < n:
                self.pave(x0 + .04, x1 - .04, y, y + (h - .1) / n * .78, z0 + .05, z1 - .03, (1, 1, 1), dessin)

    def plante(self, x, z, h0, h1, r, k):
        """Un pied de feuillage : des touffes de tailles diverses autour de tiges fines."""
        rng = np.random.default_rng(k)
        for _ in range(26):
            a, y = rng.uniform(0, 6.28), rng.uniform(0, 1)
            d, e = r * rng.uniform(.15, .85) * (1 - .5 * abs(y - .45)), rng.uniform(.035, .10)
            cx, cy, cz = x + d * np.cos(a), h0 + (h1 - h0) * y, z + d * np.sin(a)
            v = rng.uniform(.5, 1.5)
            self.pave(cx - e, cx + e, cy - e * .8, cy + e * .8, cz - e, cz + e, (.035 * v, .13 * v, .025 * v), "feuilles")
        self.pave(x - .015, x + .015, h0 - .1, h1 * .9, z - .015, z + .015, (.10, .07, .03))

    def vide(self):
        """La même pièce sans meubles : ne restent que les murs et ce qui est accroché à plat au mur du fond."""
        r = Piece.__new__(Piece)
        r.__dict__ |= self.__dict__
        k = [i for i, b in enumerate(self.b) if i == 0 or (b[5] - b[2] < .07 and b[5] > self.dims[2] - .05)]
        r.b, r.c = [self.b[i] for i in k], [self.c[i] for i in k]
        return r

    def image(self, n=CASE, finesse=2):
        m = n * finesse
        u, v = np.meshgrid((np.arange(m) + .5) / m - .5, .5 - (np.arange(m) + .5) / m)
        s = RECUL
        D = np.stack([u, v, np.full_like(u, s)], -1).reshape(-1, 3)
        D = D / s * self.dims * [1, 1, 1]                                    # repère de la pièce réduite à un cube, puis en mètres
        O = np.stack([(u + .5), (v + .5), np.zeros_like(u)], -1).reshape(-1, 3) * self.dims
        B = np.array(self.b, "f8")
        T, K, A = toucher(O + D * 1e-6, D, B, 1e9)
        P = O + D * T[:, None]
        N = np.zeros_like(P)
        i = np.arange(len(P))
        N[i, A] = -np.sign(D[i, A])
        C = self.couleurs(P, K, A, N)
        # Coins sombres : part des alentours libres à 90 cm, seize directions tirées par point
        rng = np.random.default_rng(7)
        libre = np.zeros(len(P))
        tirages = 16
        reserve = rng.normal(size=(65537, 3)).astype("f4")
        reserve /= np.linalg.norm(reserve, axis=1)[:, None]
        for _ in range(tirages):
            d = reserve[(i * 40503 + rng.integers(65537)) % 65537] + N * 1.001
            d /= np.sqrt((d ** 2).sum(1))[:, None]
            t = toucher(P + N * .004, d, B, 9.)[0]
            libre += np.clip(t / .9, 0, 1) ** .5
        libre = (libre / tirages).reshape(m, m)
        libre = ndi.gaussian_filter(libre, 1.2).reshape(-1)
        jour = .80 + .20 * np.where(A == 1, np.where(N[:, 1] > 0, 1., .4), np.where(A == 2, 1., .7))        # le jour vient de la vitre
        C = C * (libre * jour)[:, None]
        z = np.clip(P[:, 2] / self.dims[2], 0, 1)
        q = np.c_[C, z].reshape(n, finesse, n, finesse, 4).mean((1, 3))
        return np.dstack([srgb(q[..., :3]), q[..., 3] * 255])

    def couleurs(self, P, K, A, N):
        C = np.zeros_like(P)
        for k in range(len(self.b)):
            s = K == k
            if not s.any():
                continue
            rvb, dessin = self.c[k]
            p, a = P[s], A[s]
            c = np.tile(np.asarray(rvb, "f8"), (len(p), 1))
            autre = np.where(a == 0, p[:, 2], p[:, 0])                       # le long de la face
            if dessin == "piece":
                bas, haut = (a == 1) & (N[s][:, 1] > 0), (a == 1) & (N[s][:, 1] < 0)
                c[haut] = self.plafond
                x, z = p[bas, 0], p[bas, 2]
                if self.dessin_sol == "carreaux":
                    j = np.minimum(np.abs(x / .4 - np.round(x / .4)), np.abs(z / .4 - np.round(z / .4))) < .02
                    c[bas] = np.asarray(self.sol) * np.where(j, .6, .92 + .12 * brouille(np.floor(x / .4), np.floor(z / .4), 3))[:, None]
                elif self.dessin_sol == "bois":
                    r = np.floor(x / .12)
                    c[bas] = np.asarray(self.sol) * (.75 + .4 * brouille(r, np.floor(z / 1.1 + 3 * brouille(r, 1, 1)), 5))[:, None]
                else:
                    c[bas] = self.sol
                plinthe = (a != 1) & (p[:, 1] < .08)
                c[plinthe] *= .7
            elif dessin == "livres":
                r = np.floor(autre / .035)
                h = brouille(r, np.floor(p[:, 1] * 3), k)
                tons = np.array([(.30, .05, .04), (.05, .10, .22), (.45, .40, .30), (.06, .16, .09), (.55, .54, .50), (.10, .08, .07), (.42, .24, .06)])
                c = tons[(brouille(r, 7, k) * 7).astype(int)] * (.7 + .5 * h)[:, None]
                c[(p[:, 1] - self.b[k][1]) > (self.b[k][4] - self.b[k][1]) * (.70 + .30 * brouille(r, 9, k))] = .03
            elif dessin == "boites":                                         # dossiers, cartons
                r, e = np.floor(autre / .28), np.floor(p[:, 1] / .5)
                c = np.array([(.42, .30, .17), (.50, .49, .46), (.10, .14, .22), (.36, .26, .15)])[(brouille(r, e, k) * 4).astype(int)] * (.8 + .3 * brouille(r, e, k + 9))[:, None]
                c[np.abs(autre / .28 - np.round(autre / .28)) < .04] *= .4
            elif dessin == "produits":                                       # rayons d'une boutique : paquets de toutes les couleurs, sans marque
                pas = .075 + .06 * brouille(np.floor(p[:, 1] / .4), k, 1)
                r = np.floor(autre / pas)
                h, h2 = brouille(r // 3, np.floor(p[:, 1] / .4), k), brouille(r, np.floor(p[:, 1] / .4), k + 5)
                tons = np.array([(.50, .05, .04), (.62, .60, .55), (.62, .42, .04), (.05, .16, .40), (.08, .30, .12), (.55, .22, .04), (.40, .08, .25), (.12, .34, .38), (.66, .66, .64)])
                c = tons[(h * 9).astype(int)] * (.75 + .4 * h2)[:, None]
                y = (p[:, 1] - self.b[k][1]) / (self.b[k][4] - self.b[k][1])
                c[(y > .35) & (y < .60)] = c[(y > .35) & (y < .60)] * .4 + .35
                c[np.abs(autre / pas - np.round(autre / pas)) < .06] *= .35
                c[y > .72 + .28 * brouille(r // 3, 11, k)] = .025
            elif dessin == "habits":                                         # portant : des pans verticaux
                r = np.floor(autre / .05)
                h = brouille(r // 2, 3, k)
                tons = np.array([(.55, .54, .50), (.06, .08, .16), (.46, .10, .10), (.05, .24, .26), (.60, .38, .10), (.10, .10, .10), (.45, .20, .32), (.20, .34, .16), (.62, .56, .44)])
                c = tons[(h * 9).astype(int)] * (.55 + .55 * np.abs(np.sin(autre / .05 * np.pi)))[:, None]
                c[(p[:, 1] - self.b[k][1]) < .25 * brouille(r // 2, 5, k)] = .03
            elif dessin == "placard":
                x = autre / .5
                c *= np.where((np.abs(x - np.round(x)) < .012) | (np.abs(p[:, 1] - .9) < .006), .35, 1.)[:, None]
            elif dessin == "rayures":
                c *= np.where(np.floor(autre / .11) % 2 < 1, 1., .35)[:, None]
            elif dessin == "tableau":
                x, y = (autre - autre.min()) / max(np.ptp(autre), 1e-6), (p[:, 1] - p[:, 1].min()) / max(np.ptp(p[:, 1]), 1e-6)
                e = (np.abs(x - .5) > .46) | (np.abs(y - .5) > .45)
                f = .5 + .5 * np.sin(7 * x + 5 * np.sin(4 * y + k)) * np.cos(6 * y + k)
                c = np.where(e[:, None], .06, (np.array([.08, .22, .30]) * (1 - f)[:, None] + np.array([.62, .44, .20]) * f[:, None]))
            elif dessin == "feuilles":
                c *= (.35 + 1.1 * brouille(np.floor((autre + p[:, 1]) / .035), np.floor((autre - p[:, 1]) / .05), k))[:, None]
            elif dessin == "ecran":
                c = np.where((np.abs(autre - autre.mean()) > np.ptp(autre) * .46)[:, None], .015, c)
            C[s] = c
        return C


BOIS, BOIS_C, BLANC, NOIR, GRIS, INOX = (.16, .085, .04), (.34, .22, .11), (.68, .67, .63), (.02, .02, .022), (.30, .30, .30), (.42, .43, .43)


def pieces():
    """Huit logements, quatre bureaux, quatre commerces : l'ordre sert à ue/bati.py. Dimensions : 3,4 x 2,7 x 3,8 m, et 4 x 3 x 7 m pour un commerce."""
    r = []
    # 0 séjour : canapé, table basse, télévision, tableau
    p = Piece(3.4, 2.7, 3.8, (.60, .54, .42), (.42, .38, .32))
    p.pave(.25, 2.35, .12, .42, 2.7, 3.55, (.10, .16, .20)), p.pave(.25, 2.35, .42, .82, 3.35, 3.65, (.10, .16, .20))
    p.pave(.25, .45, .12, .60, 2.7, 3.6, (.09, .14, .18)), p.pave(2.15, 2.35, .12, .60, 2.7, 3.6, (.09, .14, .18))
    p.pave(.55, .95, .45, .80, 3.2, 3.36, (.50, .16, .06)), p.pave(1.65, 2.05, .45, .80, 3.2, 3.36, (.60, .52, .30))
    p.table(.7, 1.8, 1.7, 2.2, .40, BOIS), p.pave(1.0, 1.3, .40, .46, 1.8, 2.05, BLANC)
    p.pave(.75, 1.85, 1.35, 2.05, 3.77, 3.79, BLANC, "tableau"), p.pave(2.75, 3.05, 0, .5, 3.2, 3.5, (.34, .16, .08)), p.plante(2.9, 3.35, .55, 1.75, .30, 1)
    r.append(p)
    # 1 chambre : lit, armoire, lampe
    p = Piece(3.4, 2.7, 3.8, (.36, .47, .46), (.30, .20, .11), dessin_sol="bois")
    p.pave(.5, 2.1, .1, .45, 1.6, 3.6, (.60, .58, .54)), p.pave(.5, 2.1, .45, .56, 1.6, 2.9, (.55, .20, .08), "rayures"), p.pave(.45, 2.15, 0, 1.05, 3.6, 3.68, BOIS)
    p.pave(.65, 1.2, .5, .66, 3.1, 3.5, BLANC), p.pave(1.4, 1.95, .5, .66, 3.1, 3.5, BLANC), p.pave(2.55, 3.38, 0, 2.15, 1.7, 3.1, BOIS_C, "placard")
    p.pave(2.2, 2.55, 0, .5, 3.3, 3.65, BOIS), p.pave(2.28, 2.46, .5, .82, 3.4, 3.56, (.70, .62, .42)), p.pave(.9, 1.7, 1.5, 2.0, 3.77, 3.79, BLANC, "tableau")
    r.append(p)
    # 2 cuisine : placards hauts et bas, réfrigérateur, table
    p = Piece(3.4, 2.7, 3.8, (.62, .60, .52), (.45, .44, .41))
    p.pave(.1, 2.5, 0, .88, 3.2, 3.78, (.55, .54, .50), "placard"), p.pave(.05, 2.55, .88, .92, 3.15, 3.79, (.10, .10, .10)), p.pave(.1, 2.5, 1.45, 2.15, 3.42, 3.79, (.55, .54, .50), "placard")
    p.pave(2.62, 3.3, 0, 1.75, 3.1, 3.75, (.62, .63, .62)), p.pave(2.62, 3.3, 1.14, 1.16, 3.09, 3.1, NOIR), p.pave(.1, 2.5, .92, 1.45, 3.785, 3.795, (.30, .42, .42), "rayures")
    p.table(.8, 2.1, 1.4, 2.2, .75, BOIS_C), p.chaise(1.1, 1.15, BLANC, -1), p.chaise(1.8, 2.5, BLANC), p.pave(1.3, 1.6, .75, .87, 1.7, 2.0, (.52, .30, .03))
    p.pave(1.1, 1.4, .92, 1.15, 3.35, 3.6, INOX)
    r.append(p)
    # 3 pièce presque vide : porte ouverte au fond, ventilateur sur pied, matelas roulé
    p = Piece(3.4, 2.7, 3.8, (.55, .55, .50), (.34, .30, .25))
    p.pave(1.9, 2.75, 0, 2.05, 3.78, 3.799, (.035, .032, .03)), p.pave(1.82, 1.9, 0, 2.12, 3.74, 3.799, BOIS), p.pave(2.75, 2.83, 0, 2.12, 3.74, 3.799, BOIS), p.pave(1.82, 2.83, 2.05, 2.12, 3.74, 3.799, BOIS)
    p.pave(.6, .64, 0, 1.0, 2.4, 2.44, GRIS), p.pave(.40, .84, .85, 1.25, 2.36, 2.46, (.40, .41, .42)), p.pave(.3, 1.3, 0, .35, 3.3, 3.75, (.36, .30, .42)), p.pave(2.95, 3.38, 0, .9, 2.2, 3.0, BOIS_C, "placard")
    r.append(p)
    # 4 séjour chargé : bibliothèque, plante, fauteuil
    p = Piece(3.4, 2.7, 3.8, (.60, .57, .50), (.26, .17, .09), dessin_sol="bois")
    p.etageres(.2, 1.9, 3.4, 3.78, 2.1, 5, BOIS, "livres"), p.pave(2.1, 3.0, .15, .45, 2.5, 3.3, (.36, .10, .06)), p.pave(2.1, 3.0, .45, 1.0, 3.2, 3.4, (.36, .10, .06))
    p.pave(2.1, 2.25, .15, .65, 2.5, 3.3, (.32, .09, .05)), p.pave(2.85, 3.0, .15, .65, 2.5, 3.3, (.32, .09, .05)), p.table(.6, 1.6, 1.2, 1.9, .42, BOIS_C)
    p.pave(.15, .5, 0, .4, 1.9, 2.25, (.55, .53, .48)), p.plante(.40, 2.08, .45, 1.6, .32, 2), p.pave(2.2, 2.9, 1.4, 1.95, 3.77, 3.79, BLANC, "tableau")
    r.append(p)
    # 5 repas : grande table, chaises en plastique, buffet
    p = Piece(3.4, 2.7, 3.8, (.62, .48, .30), (.42, .40, .36))
    p.table(.7, 2.6, 1.5, 2.4, .74, (.55, .53, .48))
    for x in (1.0, 1.65, 2.3):
        p.chaise(x, 1.25, (.62, .62, .60), -1), p.chaise(x, 2.65, (.62, .62, .60))
    p.pave(.4, 2.2, 0, .9, 3.35, 3.78, BOIS, "placard"), p.pave(.7, 1.6, .9, 1.45, 3.55, 3.62, NOIR), p.pave(2.5, 3.1, 1.3, 1.9, 3.77, 3.79, BLANC, "tableau"), p.pave(1.2, 1.5, .74, .95, 1.8, 2.1, (.10, .24, .30))
    r.append(p)
    # 6 chambre d'enfant : lits superposés, coffre
    p = Piece(3.4, 2.7, 3.8, (.60, .44, .42), (.46, .44, .40))
    for y in (.25, 1.35):
        p.pave(.15, 1.15, y, y + .10, 1.7, 3.7, BOIS_C), p.pave(.18, 1.12, y + .10, y + .24, 1.72, 3.68, (.10, .26, .42), "rayures"), p.pave(.25, 1.05, y + .24, y + .34, 3.2, 3.6, BLANC)
    for z in (1.7, 3.62):
        p.pave(.12, .2, 0, 1.95, z, z + .08, BOIS_C), p.pave(1.1, 1.18, 0, 1.95, z, z + .08, BOIS_C)
    p.etageres(1.6, 3.1, 3.4, 3.78, 1.2, 3, BLANC, "produits"), p.pave(2.2, 3.0, 0, .45, 2.2, 2.7, (.55, .35, .05)), p.pave(1.7, 2.9, 1.5, 2.1, 3.77, 3.79, BLANC, "tableau")
    r.append(p)
    # 7 débarras : cartons, planche à repasser, linge
    p = Piece(3.4, 2.7, 3.8, (.50, .48, .43), (.30, .28, .25))
    p.pave(.2, 1.7, 0, 1.4, 3.0, 3.75, (1, 1, 1), "boites"), p.pave(2.0, 2.7, 0, .8, 3.0, 3.6, (1, 1, 1), "boites"), p.table(1.2, 2.5, 1.7, 2.1, .85, INOX, .05)
    p.pave(2.4, 3.3, 1.0, 1.85, 3.5, 3.7, (1, 1, 1), "habits"), p.pave(2.4, 3.35, 1.86, 1.89, 3.58, 3.62, INOX), p.pave(1.4, 1.9, .85, 1.1, 1.75, 2.05, (.55, .5, .42))
    r.append(p)
    # 8 à 11 : bureaux
    p = Piece(3.6, 2.7, 4.6, (.62, .62, .60), (.12, .15, .20), dessin_sol="uni")
    for x, z in ((.3, 1.2), (1.95, 1.2), (.3, 3.0), (1.95, 3.0)):
        p.table(x, x + 1.35, z, z + .7, .74, (.58, .56, .50)), p.pave(x + .4, x + .95, .85, 1.18, z + .30, z + .34, NOIR), p.pave(x + .45, x + .9, .50, 1.05, z + .95, z + 1.02, (.05, .06, .10))
        p.pave(x + .45, x + .9, .42, .50, z + .60, z + 1.0, (.05, .06, .10)), p.pave(x + 1.05, x + 1.25, .74, .86, z + .15, z + .45, BLANC)
    p.pave(1.0, 2.6, 1.2, 2.1, 4.57, 4.59, (.70, .70, .68))
    r.append(p)
    p = Piece(3.6, 2.7, 4.6, (.60, .58, .53), (.20, .19, .18), dessin_sol="uni")
    p.etageres(.15, 1.75, 4.1, 4.58, 2.2, 5, (.50, .49, .46), "boites"), p.etageres(1.8, 3.4, 4.1, 4.58, 2.2, 5, (.50, .49, .46), "livres"), p.table(.9, 2.6, 1.8, 2.6, .74, BOIS)
    p.pave(1.4, 2.0, .86, 1.22, 2.2, 2.25, NOIR), p.pave(1.5, 2.0, .45, 1.15, 2.95, 3.03, NOIR), p.pave(2.15, 2.5, .74, .92, 1.95, 2.3, BLANC)
    r.append(p)
    p = Piece(3.6, 2.7, 4.6, (.55, .56, .58), (.14, .14, .15), dessin_sol="uni")
    p.table(.9, 2.7, 1.3, 3.6, .74, (.44, .30, .17))
    for z in (1.6, 2.3, 3.0):
        for x, d in ((.65, 0), (2.95, 0)):
            p.pave(x - .22, x + .22, .42, .50, z - .2, z + .2, NOIR), p.pave(x - .22 if x < 1 else x + .16, x - .16 if x < 1 else x + .22, .50, 1.0, z - .2, z + .2, NOIR)
    p.pave(.9, 2.7, 1.1, 2.1, 4.57, 4.59, (.74, .74, .73)), p.pave(3.1, 3.4, 0, .45, 4.1, 4.4, BLANC), p.plante(3.25, 4.25, .5, 1.7, .28, 3)
    r.append(p)
    p = Piece(3.6, 2.7, 4.6, (.64, .62, .56), (.36, .35, .33))                             # accueil : comptoir et chaises d'attente
    p.pave(.8, 2.9, 0, 1.1, 2.9, 3.4, BOIS_C, "placard"), p.pave(.75, 2.95, 1.1, 1.14, 2.85, 3.45, (.62, .62, .60)), p.pave(1.2, 1.7, 1.2, 1.55, 3.1, 3.14, NOIR), p.pave(.3, 3.3, 1.7, 2.2, 4.57, 4.59, (.06, .20, .26))
    for x in (.5, 1.1, 2.6, 3.2):
        p.chaise(x, 1.1, (.10, .14, .30))
    r.append(p)
    # 12 à 15 : commerces, profonds
    p = Piece(4., 3., 7., (.66, .65, .62), (.50, .48, .44))                                 # vêtements
    for x, z in ((.45, 1.2), (2.3, 1.6), (.5, 3.3), (2.4, 3.8)):
        p.pave(x, x + 1.2, .75, 1.5, z, z + .45, (1, 1, 1), "habits"), p.pave(x - .05, x + 1.25, 1.5, 1.53, z + .2, z + .24, INOX), p.pave(x - .05, x - .02, 0, 1.53, z + .2, z + .24, INOX), p.pave(x + 1.22, x + 1.25, 0, 1.53, z + .2, z + .24, INOX)
    p.etageres(.1, 3.9, 6.5, 6.95, 2.4, 4, (.60, .59, .56), "habits"), p.pave(2.9, 3.9, 0, 1.0, 5.2, 5.8, BOIS_C, "placard")
    r.append(p)
    p = Piece(4., 3., 7., (.66, .66, .63), (.56, .55, .52))                                 # alimentation : trois rayons et des vitrines froides
    for x in (.1, 1.55, 3.0):
        p.etageres(x, x + .85, 1.5, 5.2, 1.75, 4, (.56, .56, .54), "produits")
    p.pave(.1, 3.9, 0, 2.1, 6.3, 6.95, (.60, .61, .61)), p.pave(.2, 3.8, .25, 1.9, 6.27, 6.31, (1, 1, 1), "produits"), p.pave(.2, 1.3, 0, .95, .7, 1.2, (.30, .05, .04), "placard")
    r.append(p)
    p = Piece(4., 3., 7., (.62, .50, .32), (.30, .20, .11), dessin_sol="bois")              # snack : banquettes, comptoir, armoire froide. Rien de fin près de la vitre : le relief l'étirerait
    p.pave(.03, .50, 0, .45, 1.4, 4.4, (.33, .09, .05)), p.pave(.03, .14, .45, .95, 1.4, 4.4, (.33, .09, .05)), p.pave(3.2, 3.95, 0, 1.95, 3.6, 4.3, (.55, .55, .54)), p.pave(3.28, 3.87, .25, 1.8, 3.57, 3.61, (1, 1, 1), "produits")
    p.pave(.3, 3.2, 0, 1.1, 5.0, 5.6, (.10, .26, .28), "placard"), p.pave(.25, 3.25, 1.1, 1.15, 4.95, 5.65, BLANC), p.etageres(.3, 3.7, 6.6, 6.95, 2.1, 4, BOIS, "produits"), p.pave(.6, 3.0, 2.2, 2.75, 6.5, 6.54, (.05, .05, .05))
    r.append(p)
    p = Piece(4., 3., 7., (.68, .67, .65), (.60, .59, .57), dessin_sol="uni")              # présentoirs bas, comptoir vitré : bazar, téléphones, bijoux
    for x, z in ((.6, 1.3), (2.2, 1.3), (.6, 3.2), (2.2, 3.2)):
        p.pave(x, x + 1.2, 0, .85, z, z + .6, (.62, .61, .58)), p.pave(x + .04, x + 1.16, .85, 1.12, z + .04, z + .56, (1, 1, 1), "produits")
    p.etageres(.05, .5, .8, 6.5, 2.2, 5, (.55, .54, .50), "produits"), p.pave(.8, 3.6, 0, 1.0, 5.4, 5.9, (.20, .20, .21), "placard"), p.pave(.6, 3.7, 1.4, 2.5, 6.95, 6.98, (.06, .16, .34))
    r.append(p)
    return r


def interieurs():
    for nom, n, vide in (("Interieurs", CASE, False), ("Fonds", CASE // 2, True)):
        a = np.zeros((4 * n, 4 * n, 4))
        for i, p in enumerate(pieces()):
            a[i // 4 * n:(i // 4 + 1) * n, i % 4 * n:(i % 4 + 1) * n] = (p.vide() if vide else p).image(n)
        deposer(f"T_Bati_{nom}", a[..., :3] if vide else a, "RGB" if vide else "RGBA")


# ---------------------------------------------------------------- rideaux, stores, étalages contre la vitre
def toile(n=CASE * 2):
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def plis(n, rng, nb, creux=.45):
    """Clarté d'un tissu froncé, le long de sa largeur."""
    x = np.linspace(0, 1, n)
    x = x + sum(rng.uniform(-.012, .012) * np.sin(2 * np.pi * (k * x + rng.random())) for k in range(1, 7))
    return 1 - creux * (.5 + .5 * np.cos(2 * np.pi * nb * x)) ** 1.4 * (.7 + .3 * np.sin(2 * np.pi * 2.3 * x + 1))


def voiles():
    """0 à 7 logements, 8 à 11 bureaux, 12 à 15 commerces."""
    n, rng, cases = 2 * CASE, np.random.default_rng(931), []                                 # deux fois plus fin, réduit à la fin : bords lisses
    X, Y = np.meshgrid((np.arange(n) + .5) / n, 1 - (np.arange(n) + .5) / n)                  # Y vers le haut

    def rideau(couleur, gauche, droite, nb, bas=0., motif=None, opaque=1., liseré=None):
        """Deux pans : largeur du pan gauche et du pan droit, en part de fenêtre."""
        a = np.zeros((n, n, 4))
        for sens, large in ((0, gauche), (1, droite)):
            if large <= 0:
                continue
            x = X if sens == 0 else 1 - X
            bord = large * (1 + .05 * np.sin(9 * Y + sens) + .10 * (1 - Y) ** 2)
            m = (x < bord) & (Y > bas + .012 * np.sin(40 * x))
            p = plis(n, rng, nb * max(large, .15))[np.clip((x / np.maximum(bord, 1e-6) * n).astype(int), 0, n - 1)]
            c = np.asarray(couleur)[None, None] * p[..., None]
            if motif is not None:
                c = c * (1 - motif[..., None]) + motif[..., None] * np.asarray(liseré)[None, None] * p[..., None]
            a[m] = np.dstack([c, np.full((n, n), opaque)])[m]
        tringle = Y > .965
        a[tringle] = (.45, .44, .41, 1)
        return a
    # fleurs à cinq pétales : le motif des tissus de Tahiti, réduit à sa forme
    fleurs = np.zeros((n, n))
    for _ in range(46):
        cx, cy, r, t = rng.random(), rng.random(), rng.uniform(.035, .075), rng.random() * 6
        d, b = np.hypot(X - cx, Y - cy), np.arctan2(Y - cy, X - cx) + t
        fleurs = np.maximum(fleurs, np.clip((r * (.55 + .45 * np.abs(np.cos(2.5 * b))) - d) / .004, 0, 1) * np.clip((d - r * .16) / .003, 0, 1))
    voile = rideau((.62, .60, .55), .55, .52, 26, opaque=.80)
    cases += [rideau((.60, .57, .49), .22, .20, 30), voile, rideau((.42, .07, .05), .34, .12, 26, motif=fleurs, liseré=(.66, .60, .48)),
              rideau((.05, .22, .34), .52, .50, 24, motif=fleurs, liseré=(.60, .62, .56))]
    # stores vénitiens, à demi puis en entier
    for bas, ton in ((.45, (.62, .61, .57)), (.02, (.55, .50, .40))):
        a = np.zeros((n, n, 4))
        l = (Y / .028) % 1
        c = np.asarray(ton) * (.55 + .5 * l)[..., None]
        m = (Y > bas) & (l > .16)
        a[m] = np.dstack([c, np.ones((n, n))])[m]
        a[(np.abs(Y - bas) < .012)] = (*(.8 * v for v in ton), 1)
        for x in (.18, .82):
            a[(np.abs(X - x) < .003) & (Y > bas)] = (.4, .39, .36, 1)
        cases.append(a)
    # store à enrouleur, puis carton et tissu punaisés
    a = np.zeros((n, n, 4))
    m = Y > .38 + .01 * X
    a[m] = np.dstack([np.asarray((.58, .52, .38)) * (1 - .10 * np.abs(np.sin(5 * Y)) - .12 * (Y > .94))[..., None], np.ones((n, n))])[m]
    a[np.abs(Y - .385 - .01 * X) < .012] = (.40, .36, .26, 1)
    cases.append(a)
    a = rideau((.50, .47, .38), .47, 0, 7, .10)
    m = (X > .55) & (X < .98) & (Y < .62 + .03 * np.sin(6 * X))
    a[m] = np.dstack([np.asarray((.36, .25, .14)) * (.92 + .08 * np.sin(200 * X) - .3 * (np.abs(Y - .3) < .004))[..., None], np.ones((n, n))])[m]
    cases.append(a)
    # bureaux : bandes verticales, ouvertes puis fermées ; store baissé ; film dépoli à mi-hauteur
    for ouvre in (.45, .06):
        a = np.zeros((n, n, 4))
        l = (X / .055) % 1
        m = (l > ouvre) & (Y > .02 + .01 * np.sin(300 * X))
        a[m] = np.dstack([np.asarray((.56, .55, .50)) * (.72 + .35 * l)[..., None], np.ones((n, n))])[m]
        a[Y > .975] = (.5, .5, .48, 1)
        cases.append(a)
    a = np.zeros((n, n, 4))
    m = Y > .62
    a[m] = np.dstack([np.asarray((.50, .51, .50)) * (1 - .06 * np.sin(60 * Y))[..., None], np.ones((n, n))])[m]
    a[np.abs(Y - .62) < .010] = (.36, .36, .36, 1)
    cases.append(a)
    a = np.zeros((n, n, 4))
    m = (Y > .20) & (Y < .58)
    a[m] = (.52, .54, .54, .82)
    for y in (.20, .58):
        a[np.abs(Y - y) < .004] = (.60, .61, .60, .9)
    cases.append(a)
    # commerces : deux jeux de trois affichettes, six dessins différents ; un étalage ; les papiers d'une boutique fermée
    vifs = [(.52, .05, .04), (.66, .46, .04), (.05, .16, .42), (.06, .32, .14), (.60, .22, .04), (.45, .08, .28)]
    for jeu, places in enumerate((((.08, .42, .20), (.33, .50, .16), (.72, .36, .22)), ((.12, .34, .24), (.62, .52, .17), (.80, .50, .14)))):
        a = np.zeros((n, n, 4))
        for k, (x, y, cote) in enumerate(places):
            m = int(cote * n)
            q = affichette(np.random.default_rng(9350 + 3 * jeu + k), m, k + jeu) / 255
            i, j = n - int(y * n) - m, int(x * n)
            a[i:i + m, j:j + m] = np.dstack([np.where(q[..., :3] <= .04045, q[..., :3] / 12.92, ((q[..., :3] + .055) / 1.055) ** 2.4), q[..., 3] > .5])
        cases.append(a)
    a = np.zeros((n, n, 4))                                                                    # tablette et objets posés derrière la vitre
    for y in (.10, .34):
        a[(np.abs(Y - y) < .010)] = (.58, .57, .54, 1)
        x = .03
        while x < .93:
            w, h = rng.uniform(.03, .09), rng.uniform(.05, .17)
            t = np.asarray(vifs[rng.integers(6)] if rng.random() < .6 else (.62, .60, .55)) * rng.uniform(.6, 1.1)
            rond = rng.random() < .4
            m = (np.abs(X - x - w / 2) < w / 2 * (np.sqrt(np.clip(1 - ((Y - y - h * .5) / (h * .5)) ** 2, 0, 1)) if rond else 1)) & (Y > y + .010) & (Y < y + h)
            a[m] = np.dstack([t[None, None] * (.6 + .5 * np.clip(1 - np.abs(X - x - w * .4) / w * 1.6, 0, 1))[..., None], np.ones((n, n))])[m]
            x += w + rng.uniform(.01, .06)
    cases.append(a)
    a = np.zeros((n, n, 4))                                                                    # fermé : papier kraft et journaux
    for i in range(4):
        for j in range(3):
            x0, y0, d = i / 4 + rng.uniform(-.02, .0), j / 3 + rng.uniform(-.03, 0), rng.uniform(-.05, .05)
            m = (X > x0 + d * (Y - y0)) & (X < x0 + .27 + d * (Y - y0)) & (Y > y0) & (Y < y0 + .36)
            t = np.asarray((.34, .24, .14) if rng.random() < .6 else (.50, .49, .44)) * rng.uniform(.8, 1.1)
            lignes = np.where(((Y * 90) % 1 < .5) & (t[0] > .4), .72, 1.)
            a[m] = np.dstack([t[None, None] * lignes[..., None], np.ones((n, n))])[m]
    a[(X > .62) & (Y > .72)] = 0
    cases.append(a)
    cases = [a.reshape(CASE, 2, CASE, 2, 4) for a in cases]
    cases = [np.dstack([(a[..., :3] * a[..., 3:]).sum((1, 3)) / np.maximum(a[..., 3:].sum((1, 3)), 1e-6), a[..., 3].mean((1, 3))]) for a in cases]
    n = CASE
    page = np.zeros((4 * n, 4 * n, 4))
    for i, a in enumerate(cases):
        # Sous l'alpha nul, la couleur voisine : sinon un liseré noir entoure tout de loin
        vide = a[..., 3] < .01
        k = ndi.distance_transform_edt(vide, return_distances=False, return_indices=True)
        c = a[..., :3][k[0], k[1]]
        page[i // 4 * n:(i // 4 + 1) * n, i % 4 * n:(i % 4 + 1) * n] = np.dstack([srgb(c), a[..., 3] * 255])
    assert len(cases) == 16
    deposer("T_Bati_Voiles", page, "RGBA")


# ---------------------------------------------------------------- salissures
def rangs(a):
    """Répartition uniforme de 0 à 1 : un seuil s vaut alors une part de surface s."""
    r = np.empty(a.size)
    r[np.argsort(a, axis=None)] = np.arange(a.size) / a.size
    return r.reshape(a.shape)


def salete(n=2048):
    rng = np.random.default_rng(9300)
    bruit = importlib.import_module("77_objets").bruit
    # R coulures : fines et longues, avec des filets isolés plus noirs
    c = .60 * bruit(n, rng, 1.15, (14., 1.)) + .16 * bruit(n, rng, .9, (30., 1.)) + .24 * bruit(n, rng, 1.4)
    R = rangs(c)
    # V moisissures : nuages piquetés de points
    G = rangs(.70 * bruit(n, rng, 1.5) + .22 * bruit(n, rng, .75) + .05 * bruit(n, rng, .3))
    # B fissures : marches au hasard qui se ramifient
    S = 2
    im = Image.new("L", (n, n), 0)
    d = ImageDraw.Draw(im)

    def fendre(x, y, a, longueur, large):
        pas, points = 9., [(x, y)]
        for _ in range(int(longueur / pas)):
            a += rng.normal(0, .06)
            b = a + rng.normal(0, .55)                              # des dents, mais un cap tenu : une fissure ne serpente pas
            x, y = x + pas * np.cos(b), y + pas * np.sin(b)
            points.append((x, y))
            if rng.random() < .025 and longueur > 160:
                fendre(x, y, a + rng.choice((-1, 1)) * rng.uniform(.5, 1.2), longueur * rng.uniform(.2, .5), large * .7)
        for dx in (-n, 0, n):
            for dy in (-n, 0, n):
                q = [(a_ + dx, b_ + dy) for a_, b_ in points]
                d.line(q, fill=int(150 + 100 * large / 3), width=max(int(round(large)), 1), joint="curve")
    for _ in range(26):
        fendre(rng.uniform(0, n), rng.uniform(0, n), rng.choice((0, np.pi / 2, np.pi)) + rng.normal(0, .5), rng.uniform(200, 1100), rng.choice((1., 2., 3.), p=(.5, .35, .15)))
    B = np.asarray(im.filter(ImageFilter.GaussianBlur(.7)), "f8") / 255 * 1.25
    # A peinture : grandes plages aux bords nets, écaillées
    A = rangs(bruit(n, rng, 1.9) + .10 * bruit(n, rng, .9))
    deposer("T_Bati_Salete", np.dstack([R, G, np.clip(B, 0, 1), A]) * 255, "RGBA")


# ---------------------------------------------------------------- tags et fresques
def souple(points, n=60, boucle=False):
    """Courbe lisse par des points."""
    p = np.asarray(points, "f8")
    p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6]]
    k = min(3, len(p) - 1)
    t, _ = splprep(p.T, s=0, k=k, per=boucle)
    return np.stack(splev(np.linspace(0, 1, n), t), 1)


class Dessin:
    """Formes pleines (shapely) dessinées en trois fois plus fin, puis réduites."""

    def __init__(self, large, haut, fin=3):
        self.l, self.h, self.f = large, haut, fin
        self.im = Image.new("RGBA", (large * fin, haut * fin), (0, 0, 0, 0))

    def forme(self, g, rvba):
        rvba = tuple(int(round(v)) for v in rvba) + ((255,) if len(rvba) == 3 else ())
        masque = Image.new("L", self.im.size, 0)
        d = ImageDraw.Draw(masque)
        for p in shapely.get_parts(shapely.make_valid(g)):
            if p.geom_type != "Polygon" or p.area < 1:
                continue
            d.polygon([(x * self.f, y * self.f) for x, y in p.exterior.coords], fill=255)
            for t in p.interiors:
                d.polygon([(x * self.f, y * self.f) for x, y in t.coords], fill=0)
        self.im.paste(rvba, mask=masque)

    def fin(self):
        return np.asarray(self.im.resize((self.l, self.h), Image.BOX), "f8")


def signe(rng, x, y, h, w):
    """Un faux caractère : traits, boucles et retours, retournés et déformés au sort pour ne ressembler à aucune lettre. Rend une liste de lignes."""
    sx, sy, biais = rng.random() < .5, rng.random() < .5, rng.normal(0, .22)
    q = lambda a, b: (x + ((1 - a if sx else a) + biais * (b - .5)) * w + rng.normal(0, .10) * w, y - (1 - b if sy else b) * h + rng.normal(0, .08) * h)
    f = rng.integers(7)
    if f == 0:
        return [souple([q(0, 1), q(.1, .1), q(.5, 0), q(.9, .5), q(.5, .75), q(.15, .45)])]
    if f == 1:
        return [souple([q(.9, .95), q(.3, .85), q(.35, .5), q(.85, .35), q(.6, 0), q(0, .1)])]
    if f == 2:
        return [np.array([q(.05, 0), q(.15, 1), q(.55, .3), q(.9, 1), q(1., 0)])]
    if f == 3:
        return [souple([q(.5, 1), q(.05, .5), q(.5, 0), q(.95, .5), q(.55, .98), q(.3, .8)]), np.array([q(.2, .2), q(1.1, .75)])]
    if f == 4:
        return [np.array([q(0, .95), q(1., 1.), q(.1, .05), q(1.05, .0)])]
    if f == 5:
        return [souple([q(.1, 1), q(.05, .3), q(.45, .0), q(.9, .3), q(.95, 1.1)]), np.array([q(.95, .4), q(1.15, -.15)])]
    return [np.array([q(.1, 0), q(.2, 1)]), souple([q(.2, 1), q(.9, .85), q(.35, .5), q(1., .05)])]


def tag(rng, n, encre):
    """Signature d'un seul geste : 4 à 6 faux caractères penchés, une flèche ou un trait dessous, et des coulures."""
    D = Dessin(n, n)
    k = rng.integers(4, 7)
    w = n * .68 / k
    h, pente, gros = n * rng.uniform(.30, .42), rng.uniform(-.12, .12), n * rng.uniform(.012, .020)
    formes, bas = [], []
    for i in range(k):
        haut = h * rng.uniform(.8, 1.25)
        for l in signe(rng, n * .12 + i * w, n * .62 + rng.normal(0, .02) * n, haut, w * 1.25):
            l = np.c_[l[:, 0] - (l[:, 1] - n * .62) * .22, l[:, 1] + (l[:, 0] - n / 2) * pente]
            formes.append(shapely.LineString(l).buffer(gros * rng.uniform(.85, 1.2)))
            bas.append(l[l[:, 1].argmax()])
    if rng.random() < .7:
        y = n * .72
        l = souple([(n * .12, y), (n * .5, y + n * rng.uniform(-.02, .05)), (n * .9, y - n * .03)])
        l[:, 1] += (l[:, 0] - n / 2) * pente
        formes.append(shapely.LineString(l).buffer(gros * .9))
        if rng.random() < .5:
            a = l[-1]
            formes.append(shapely.LineString([a + (-n * .05, -n * .04), a, a + (-n * .055, n * .035)]).buffer(gros * .9))
    for b in bas:
        if rng.random() < .35:
            formes.append(shapely.LineString([b, b + (0, n * rng.uniform(.04, .20))]).buffer(gros * .28))
    D.forme(shapely.union_all(formes), encre)
    a = D.fin()
    # bombe : bord poudreux, manque de peinture par endroits
    alpha = ndi.gaussian_filter(a[..., 3], n * .0022)
    grain = rng.normal(size=(n, n))
    a[..., 3] = np.clip(alpha * (1 + .10 * ndi.gaussian_filter(grain, 1.2) * 3), 0, 255)
    a[..., :3] = encre[:3]
    return a


def bulles(rng, D, x0, x1, base, h, dedans, contour, ombre, k=5, dehors=None):
    """Lettrage gonflé et illisible : k corps tirés de `signe`, épaissis, cernés, ombrés, avec des reflets."""
    w = (x1 - x0) / k
    corps = []
    for i in range(k):
        l = signe(rng, x0 + i * w + w * .12, base + rng.normal(0, .04) * h, h * rng.uniform(.85, 1.1), w * .88)
        corps.append(shapely.union_all([shapely.LineString(a).buffer(w * rng.uniform(.15, .20), join_style="round") for a in l]))
    tout = shapely.union_all(corps)
    e = w * .055
    if dehors:
        D.forme(tout.buffer(e * 3.4), dehors)
    D.forme(shapely.affinity.translate(tout.buffer(e * 1.2), e * 2.2, e * 2.2), ombre)
    D.forme(tout.buffer(e * 1.2), contour)
    for i in rng.permutation(k):                                   # chaque lettre passe sur sa voisine
        D.forme(corps[i].buffer(e * 1.0), contour)
        D.forme(corps[i], dedans[0])
        b = corps[i].bounds
        for j, t in enumerate(dedans[1:]):                         # dégradé en deux ou trois tons, à la main
            y = b[1] + (b[3] - b[1]) * (.42 + .30 * j)
            bord = souple([(b[0] - 5, y), (b[0] + (b[2] - b[0]) * .35, y + h * .05), (b[0] + (b[2] - b[0]) * .7, y - h * .05), (b[2] + 5, y)], 30)
            D.forme(corps[i].intersection(shapely.Polygon([*bord, (b[2] + 5, b[3] + 5), (b[0] - 5, b[3] + 5)])), t)
        c = corps[i].buffer(-w * .075)
        if not c.is_empty:
            x = shapely.get_coordinates(shapely.get_parts(c)[0].exterior if c.geom_type != "Polygon" else c.exterior)
            m = x[(x[:, 0] < np.percentile(x[:, 0], 35)) & (x[:, 1] < np.percentile(x[:, 1], 45))]
            if len(m) > 3:
                D.forme(shapely.LineString(m).buffer(w * .018), (238, 236, 228))


def affichette(rng, n, genre=None):
    """Petite affiche abstraite : aplats, bandes, faux texte gris. Coins déchirés."""
    D = Dessin(n, n, 2)
    m, w = n * .06, n * rng.uniform(.58, .80)
    x0 = (n - w) / 2
    tons = [(196, 52, 40), (226, 168, 38), (38, 88, 150), (44, 128, 84), (212, 98, 44), (120, 46, 110), (30, 34, 44), (70, 160, 168)]
    f, g = [tons[i] for i in rng.permutation(len(tons))[:2]]
    papier = shapely.box(x0, m, x0 + w, n - m)
    for _ in range(rng.integers(0, 3)):
        c = (x0 if rng.random() < .5 else x0 + w, m if rng.random() < .5 else n - m)
        r = n * rng.uniform(.05, .16)
        papier = papier.difference(shapely.Polygon([(c[0] + r * np.cos(t) * rng.uniform(.7, 1.2), c[1] + r * np.sin(t) * rng.uniform(.7, 1.2)) for t in np.linspace(0, 6.28, 14)[:-1]]))
    D.forme(papier, (222, 218, 206) if rng.random() < .6 else f)
    k = rng.integers(3) if genre is None else genre % 3
    if k == 0:
        D.forme(papier.intersection(shapely.box(x0, m, x0 + w, m + n * .30)), f), D.forme(papier.intersection(shapely.Point(n / 2, n * .55).buffer(n * .16)), g)
    elif k == 1:
        for i in range(4):
            D.forme(papier.intersection(shapely.box(x0, m + n * (.08 + .13 * i), x0 + w, m + n * (.15 + .13 * i))), (f, g)[i % 2])
    else:
        D.forme(papier.intersection(shapely.Polygon([(x0, n * .7), (x0 + w, n * .25), (x0 + w, n * .55), (x0, n * .9)])), g)
    y = n * .74
    while y < n * .90:
        D.forme(papier.intersection(shapely.box(x0 + w * .1, y, x0 + w * rng.uniform(.5, .9), y + n * .012)), (70, 68, 64))
        y += n * .03
    return D.fin()


def tags():
    rng, n = np.random.default_rng(9310), CASE
    encres = [(16, 16, 18), (16, 16, 18), (26, 40, 92), (120, 22, 24), (16, 16, 18), (204, 202, 196), (22, 84, 60), (16, 16, 18), (92, 32, 96), (188, 190, 190)]
    page = np.zeros((4 * n, 4 * n, 4))
    cases = [tag(rng, n, e) for e in encres]
    pleins = [([(212, 214, 212), (176, 180, 182)], (18, 18, 22), (18, 18, 22), None), ([(238, 160, 52), (222, 92, 48), (170, 44, 60)], (24, 20, 26), (24, 20, 26), (232, 230, 220)),
              ([(96, 196, 190), (44, 130, 160)], (18, 26, 44), (18, 26, 44), None), ([(226, 122, 160), (176, 60, 130)], (30, 16, 40), (60, 30, 90), (236, 232, 224))]
    for d, c, o, b in pleins:
        D = Dessin(n, n)
        bulles(rng, D, n * .09, n * .90, n * .70, n * .40, d, c, o, 4, b)
        cases.append(D.fin())
    for _ in range(2):
        q = np.zeros((n, n, 4))
        for i in range(4):
            q[i // 2 * n // 2:(i // 2 + 1) * n // 2, i % 2 * n // 2:(i % 2 + 1) * n // 2] = affichette(rng, n // 2)
        cases.append(q)
    for i, a in enumerate(cases):
        vide = a[..., 3] < 8
        k = ndi.distance_transform_edt(vide, return_distances=False, return_indices=True)
        a[..., :3] = a[..., :3][k[0], k[1]]
        page[i // 4 * n:(i // 4 + 1) * n, i % 4 * n:(i % 4 + 1) * n] = a
    deposer("T_Bati_Tags", page, "RGBA")


def feuille(x, y, L, a, large=.22, lobes=0):
    """Contour d'une feuille ; lobes : échancrures d'une feuille de monstera."""
    t = np.linspace(0, 1, 60)
    r = L * large * np.sin(np.pi * t ** .8) * (1 - (.55 * (np.abs(np.sin(lobes * np.pi * t)) < .25) if lobes else 0))
    haut, bas = np.c_[t * L, r], np.c_[t[::-1] * L, -r[::-1]]
    q = np.r_[haut, bas]
    c, s = np.cos(a), np.sin(a)
    return shapely.make_valid(shapely.Polygon(q @ np.array([[c, s], [-s, c]]) + (x, y)))


def fleur(D, x, y, r, tons):
    for i in range(5):
        a = i * 2 * np.pi / 5 + .3
        D.forme(shapely.Point(x + r * .55 * np.cos(a), y + r * .55 * np.sin(a)).buffer(r * .48), tons[0])
        D.forme(feuille(x, y, r * .85, a, .16), tons[1])
    D.forme(shapely.Point(x, y).buffer(r * .16), tons[2])
    D.forme(shapely.LineString([(x, y), (x + r * .55, y - r * .5)]).buffer(r * .05), tons[2])


def fresques():
    """Quatre bandes de 2048 x 512, soit 8 x 2 m."""
    L, H, rng, r = 4 * CASE, CASE, np.random.default_rng(9327), []
    # 1 : vagues, soleil et lettrage
    D = Dessin(L, H, 2)
    D.forme(shapely.box(0, 0, L, H), (232, 176, 84))
    for i in range(18):                                                    # rayons
        a = np.pi * (i + .1) / 18
        D.forme(shapely.Polygon([(L * .76, H * .75), (L * .76 + 2200 * np.cos(a), H * .75 - 2200 * np.sin(a)), (L * .76 + 2200 * np.cos(a + .09), H * .75 - 2200 * np.sin(a + .09))]).intersection(shapely.box(0, 0, L, H)), (222, 120, 62))
    D.forme(shapely.Point(L * .76, H * .75).buffer(H * .40), (244, 226, 150))
    for k, t in enumerate(((32, 104, 132), (44, 146, 164), (22, 62, 96))):
        x = np.linspace(-20, L + 20, 400)
        y = H * (.60 + .13 * k) + H * .055 * np.sin(x / (90 + 30 * k) + k * 2) + H * .02 * np.sin(x / 37)
        D.forme(shapely.Polygon([*zip(x, y), (L + 20, H + 20), (-20, H + 20)]), t)
        D.forme(shapely.LineString(np.c_[x, y]).buffer(5), (226, 232, 226))
    bulles(rng, D, L * .06, L * .60, H * .80, H * .52, [(222, 74, 66), (178, 38, 62)], (22, 20, 30), (22, 20, 30), 6, (238, 234, 222))
    r.append(D.fin())
    # 2 : feuillage et grandes fleurs sur bleu nuit
    D = Dessin(L, H, 2)
    D.forme(shapely.box(0, 0, L, H), (24, 44, 72))
    for _ in range(150):
        x, y = rng.uniform(-40, L + 40), rng.uniform(H * .05, H * 1.1)
        t = [(34, 106, 74), (58, 142, 86), (22, 78, 70), (104, 168, 92), (30, 92, 104)][rng.integers(5)]
        l, a = rng.uniform(120, 300), rng.uniform(-np.pi, 0)
        D.forme(feuille(x, y, l, a, rng.uniform(.14, .30), rng.choice((0, 0, 6))), t)
        D.forme(shapely.LineString([(x, y), (x + l * .9 * np.cos(a), y + l * .9 * np.sin(a))]).buffer(2.4), (150, 196, 130))
    for i in range(9):
        fleur(D, L * (i + .5) / 9 + rng.uniform(-60, 60), H * rng.uniform(.25, .75), rng.uniform(75, 120), [((226, 92, 80), (246, 156, 120), (250, 214, 96)), ((238, 234, 224), (250, 246, 232), (244, 190, 70)), ((224, 128, 160), (244, 182, 196), (250, 214, 96))][i % 3])
    r.append(D.fin())
    # 3 : bandes de motifs géométriques, triangles, chevrons, dents
    D = Dessin(L, H, 2)
    D.forme(shapely.box(0, 0, L, H), (196, 184, 158))
    pan = L / 8
    fonds = [(118, 40, 32), (34, 36, 40), (206, 196, 170), (54, 88, 78)]
    for i in range(8):
        f = fonds[(i * 3 + i // 4) % 4]
        e = (214, 202, 176) if f != fonds[2] else (118, 40, 32)
        x0 = i * pan
        D.forme(shapely.box(x0 + 8, 8, x0 + pan - 8, H - 8), f)
        g = i % 4
        if g == 0:
            for a in range(6):
                for b in range(8):
                    x, y, d = x0 + 20 + a * (pan - 40) / 6, 26 + b * (H - 52) / 8, (pan - 40) / 6
                    D.forme(shapely.Polygon([(x, y + d * .9), (x + d / 2, y), (x + d, y + d * .9)]), e)
        elif g == 1:
            for b in range(7):
                y = 40 + b * (H - 60) / 7
                D.forme(shapely.LineString([(x0 + 22 + j * (pan - 44) / 6, y + (22 if j % 2 else 0)) for j in range(7)]).buffer(6), e)
        elif g == 2:
            for q in range(6):
                D.forme(shapely.Point(x0 + pan / 2, H / 2).buffer(pan * .44 - q * 19).difference(shapely.Point(x0 + pan / 2, H / 2).buffer(pan * .44 - q * 19 - 9)), e)
            for s in (-1, 1):
                for a in range(5):
                    x = x0 + 26 + a * (pan - 52) / 5
                    D.forme(shapely.Polygon([(x, H / 2 + s * (H / 2 - 20)), (x + (pan - 52) / 5, H / 2 + s * (H / 2 - 20)), (x + (pan - 52) / 10, H / 2 + s * (H / 2 - 74))]), e)
        else:
            for b in range(4):
                for a in range(3):
                    x, y = x0 + 34 + a * (pan - 68) / 3 + (pan - 68) / 6, 64 + b * (H - 70) / 4
                    D.forme(feuille(x, y + 46, 92, -np.pi / 2, .30), e), D.forme(feuille(x, y + 36, 62, -np.pi / 2, .16), f)
    r.append(D.fin())
    # 4 : grand lettrage sur violet, étoiles
    D = Dessin(L, H, 2)
    D.forme(shapely.box(0, 0, L, H), (70, 52, 130))
    for _ in range(9):
        x, y = rng.uniform(0, L), rng.uniform(0, H)
        D.forme(shapely.Point(x, y).buffer(rng.uniform(90, 220)).intersection(shapely.box(0, 0, L, H)), (88, 66, 152) if rng.random() < .5 else (54, 40, 108))
    for _ in range(70):
        x, y, q = rng.uniform(0, L), rng.uniform(0, H), rng.uniform(4, 15)
        D.forme(shapely.Polygon([(x + (q if i % 2 == 0 else q * .3) * np.cos(i * np.pi / 4), y + (q if i % 2 == 0 else q * .3) * np.sin(i * np.pi / 4)) for i in range(8)]), (236, 232, 240))
    bulles(rng, D, L * .04, L * .48, H * .86, H * .68, [(240, 150, 130), (214, 84, 96), (160, 44, 84)], (20, 14, 30), (20, 14, 30), 5, (238, 230, 214))
    bulles(rng, D, L * .52, L * .97, H * .86, H * .66, [(130, 206, 190), (58, 156, 164), (28, 92, 130)], (14, 20, 34), (14, 20, 34), 5, (238, 230, 214))
    r.append(D.fin())
    page = np.concatenate(r)
    # Le mur transparaît : la peinture a passé, plus au bas
    m = importlib.import_module("77_objets").bruit(2048, rng, 1.2)
    page[..., 3] = 255 * np.clip((m + .10 * rng.normal(size=m.shape) - .025) / .03, 0, 1)
    page[..., :3] = page[..., :3] * .90 + 18
    deposer("T_Bati_Fresques", page, "RGBA")


if __name__ == "__main__":
    for f in sys.argv[1:] or ("interieurs", "voiles", "salete", "tags", "fresques"):
        globals()[f]()
