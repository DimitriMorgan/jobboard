"""Textures du sol et des toits pour Unreal, à 50 cm, d'après 36_sol.py et 37_couleurs.py.

Dans data/produits/unreal/sol :
- T_Sol_Couleur.png  lumière réfléchie par le sol, sans arbres, sans toits, sans voitures. Où le laser n'a rien vu, touffes, terre et rigoles sont
                     déduites (etoffer), sans changer la couleur moyenne mesurée.
- T_Sol_Bord.png     distance au bord de chaussée, sur 8 m, seule dans son image : mêlée aux autres, la compression la fausse de 30 cm.
- T_Sol_Zones.png    à 1 m. Rouge : eau des rivières (0,5 = la rive) ; vert : 1 = rue à bordure, court ou canal, 0 = sous un couvert d'arbres fermé,
                     0,5 = ailleurs ; bleu, alpha : pente des bosses déduites, est et sud.
- T_Sol_Masques.png  rouge : distance au bord de chaussée (0,5 = le bord, 16 m d'amplitude, clair = dans la rue) ;
                     vert : herbe ; bleu : marquage au sol vu par le laser ;
                     alpha : 0,5 = trottoir du centre-ville, pour les carrés de terre des arbres (76c_pieds.py) ; la matière lit T_Sol_Trottoirs.
- T_Sol_Trottoirs.png  à 1 m. Rouge : largeur du trottoir, sur 8 m, lue en face de chaque point du bord de la rue ; vert : pavé ; bleu : pavés rouges, ou béton là où le vert est nul ;
                     alpha : âge du goudron, une valeur par rue. La largeur va jusqu'au mur ou à la clôture relevés ; le reste est déduit.
- T_Toits.png        couleur de chaque toit, avec le détail laser (lanterneaux, panneaux, joints).
- T_Canopee_D/N.png  grain et relief d'un vrai morceau de forêt au LiDAR, raccordable, pour les versants lointains.
"""
import importlib
import json
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import geopandas as gpd
import numba
import numpy as np
import rasterio
import shapely
from affine import Affine
from PIL import Image
from rasterio.features import rasterize
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from scipy.special import ndtri

from commun import CARRE, CARRE_X0, CARRE_Y0, PRODUITS, en_metres

S, C, R = (importlib.import_module(m) for m in ("36_sol", "37_couleurs", "78_rues"))
N = S.N
SORTIE = PRODUITS / "unreal" / "sol"
AMPLITUDE, FINE = 16.0, 8.0         # m : T_Sol_Masques, T_Sol_Bord
TROTTOIR = 3.2                      # m : largeur du trottoir le long des rues du centre-ville, sans mur à moins de LOIN_CENTRE
LARGEUR, LOIN_CENTRE, LOIN = 8.0, 7.2, 3.6          # m : largeur codée à fond dans T_Sol_Trottoirs ; jusqu'où l'on cherche un mur au bord du trottoir, au centre et ailleurs
# Revêtement des trottoirs, lu sur des photos : x, y, rayon où il se voit (m), nature. Partout ailleurs, 30 vues sur 30 le long du boulevard et de l'avenue du Prince Hinoi montrent du goudron ou du béton.
ROUGE, GRIS, BETON = "pavés rouges", "pavés gris", "béton"
VUS = ((227349, 8058890, 45, ROUGE),                    # briques en chevrons, rue Jeanne-d'Arc (Commons, 2012)
       (227332, 8058946, 45, ROUGE),                    # arrêt de bus du boulevard Pomare (Commons, 2012)
       (227320, 8058789, 45, GRIS),                     # rue du Général-de-Gaulle (Commons, 2012)
       (228529, 8059725, 22, ROUGE),                    # devanture de l'avenue du Prince Hinoi (Panoramax, 2019)
       (227294, 8059553, 45, BETON), (227323, 8059457, 45, BETON))                      # boulevard Pomare, côté port (Panoramax, 2025)
PART_DE_BETON = .2                  # îlots du centre au trottoir de béton : déduit
SOUS_LE_MUR = .25                   # m : le revêtement passe sous le mur, aucun jour au pied
EAU_BASSE = .45                     # m au-dessus du plus bas du lit : à cette hauteur, l'eau couvre les deux tiers du tracé, qui est celui de l'eau relevée
PENTE_BOSSES = .6                   # pente codée à fond dans T_Sol_Zones : la même que dans ue/sol.py
MARGE_TOIT = 4                      # mailles : la couleur déborde un peu, sinon le bord du toit prend celle du voisin
BRILLANCE_TOIT = .45                # part gardée des taches que le laser voit sur un toit
HERBE_SECHE, TERRE = np.array([.150, .112, .058], "f4"), np.array([.135, .080, .052], "f4")          # terre-pleins, lus sur les vues de rue de 2019
LATERITE = np.array([.150, .100, .064], "f4")           # terre nue des versants
CLARTE = np.array([.3, .6, .1], "f4")
LITIERE = np.array([.050, .038, .025], "f4")            # feuilles mortes sous la forêt : déduit, le satellite n'y voit que les cimes
GALETS, BASALTE, CANAL = (np.array(v, "f4") for v in ([.090, .084, .071], [.046, .045, .043], [.150, .142, .124]))    # lit des rivières : déduit
BANDE, MARGE = 512, 96              # mailles : le détail se calcule par bandes, qui débordent l'une sur l'autre
MOYENNE = 6                         # mailles : le détail déduit garde la couleur moyenne autour de chaque point, sur 3 m d'écart type
COTE_FORET = 512                    # mailles de 50 cm, soit 256 m


def srgb(c):
    c = np.clip(c, 0, 1)
    return (np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055) * 255).round().astype("u1")


def ecrire(nom, a):
    SORTIE.mkdir(parents=True, exist_ok=True)
    Image.fromarray(a).save(SORTIE / f"{nom}.png", compress_level=1)
    print(nom, a.shape, flush=True)


def voisine(c, vide, bon, portee):
    """Chaque maille vide prend la couleur de la bonne maille la plus proche. Rend celles qui n'en ont pas à cette portée (mailles)."""
    u = np.argwhere(vide)
    v = np.argwhere(bon & (ndi.maximum_filter(vide.view("u1"), 2 * portee + 1) > 0))
    d, k = cKDTree(v).query(u, workers=-1)
    c[u[:, 0], u[:, 1]] = c[v[k, 0], v[k, 1]]
    return u[d > portee].T


def marche(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


@lru_cache(1)
def chaussee():
    return R.chaussee()


@lru_cache(1)
def terre_pleins():
    """0 : ailleurs, 1 : en herbe, 2 : en terre."""
    z = R.terre_pleins(chaussee()[0])
    t = R.en_terre(z)
    return np.where(S.dessiner(list(z[t])) > 0, 2, S.dessiner(list(z[~t])) > 0).astype("u1")


@lru_cache(1)
def distance():
    """Distance signée au bord de la chaussée (m, positive dans la rue) : au tracé lui-même jusqu'à 4 m, à la trame de 50 cm au-delà."""
    u = chaussee()[0]
    dans = S.dessiner([u]) > 0
    d = (ndi.distance_transform_edt(dans) - ndi.distance_transform_edt(~dans)).astype("f4") * S.PAS
    i, j = np.nonzero(np.abs(d) < 4.2)
    a, b = [], []
    for l in shapely.get_parts(shapely.segmentize(u, 1.).boundary):
        q = shapely.get_coordinates(l) - (CARRE_X0, CARRE_Y0 + CARRE)
        a.append(q[:-1]), b.append(q[1:])
    a, b = np.concatenate(a), np.concatenate(b)
    arbre, ab = cKDTree((a + b) / 2), b - a
    for k in range(0, len(i), 1 << 20):
        m, n = i[k:k + (1 << 20)], j[k:k + (1 << 20)]
        p = np.c_[(n + .5) * S.PAS, -(m + .5) * S.PAS]
        v = arbre.query(p, 4, workers=-1)[1]
        ap = p[:, None] - a[v]
        s = np.clip((ap * ab[v]).sum(-1) / np.maximum((ab[v] ** 2).sum(-1), 1e-9), 0, 1)
        d[m, n] = np.sqrt(((ap - s[..., None] * ab[v]) ** 2).sum(-1)).min(1) * np.where(dans[m, n], 1, -1)
    return d


# ---------- sol nu : détail déduit

@numba.njit(parallel=True, fastmath=True)
def couler(n, gx, gy, pas=9):
    """Bruit étiré le long de la plus grande pente : des rigoles de 5 m."""
    h, l = n.shape
    r = np.empty_like(n)
    for i in numba.prange(h):
        for j in range(l):
            t = n[i, j]
            for sens in (-1., 1.):
                y, x = float(i), float(j)
                for _ in range(pas):
                    a, b = min(max(int(y + .5), 0), h - 1), min(max(int(x + .5), 0), l - 1)
                    u, v = gx[a, b], gy[a, b]
                    k = sens / (np.sqrt(u * u + v * v) + 1e-6)
                    x, y = x + u * k, y + v * k
                    t += n[min(max(int(y + .5), 0), h - 1), min(max(int(x + .5), 0), l - 1)]
            r[i, j] = t / np.sqrt(2. * pas + 1)
    return r


@numba.njit(parallel=True)
def touffes(part, dy, dx, i0, pas, graine):
    """Buissons en dôme, au hasard d'une grille lâche : (hauteur de 0 à 1, ton de 0 à 1). part : chance qu'un buisson pousse là ; dy, dx : bords déchiquetés."""
    h, l = part.shape
    dome, ton = np.zeros((h, l), np.float32), np.zeros((h, l), np.float32)
    for i in numba.prange(h):
        t = np.empty(4)
        for j in range(l):
            y, x = i + dy[i, j], j + dx[i, j]
            ci, cj = int(np.floor((y + i0) / pas)), int(np.floor(x / pas))
            for a in range(ci - 1, ci + 2):
                for b in range(cj - 1, cj + 2):
                    k = np.uint64(a * 73856093 ^ b * 19349663 ^ graine * 83492791)
                    for q in range(4):
                        k = (k ^ (k >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9) + np.uint64(0x9E3779B97F4A7C15)
                        k ^= k >> np.uint64(31)
                        t[q] = (k >> np.uint64(12)) / 2. ** 52
                    u, v, r = (a + t[0]) * pas - i0, (b + t[1]) * pas, pas * (.30 + .55 * t[2])
                    e = 1 - ((y - u) ** 2 + (x - v) ** 2) / (r * r)
                    if e * (.55 + .45 * t[2]) > dome[i, j] and t[3] < part[min(max(int(u), 0), h - 1), min(max(int(v), 0), l - 1)]:
                        dome[i, j], ton[i, j] = e * (.55 + .45 * t[2]), t[3] / max(part[min(max(int(u), 0), h - 1), min(max(int(v), 0), l - 1)], 1e-6)
    return dome, ton


def bruit(genre, i0, i1, s):
    """Bruit lissé d'écart type 1, le même quelle que soit la bande demandée."""
    b = [np.random.default_rng((72, genre, k)).standard_normal((BANDE, N), "f4")[max(i0 - k * BANDE, 0):i1 - k * BANDE] for k in range(i0 // BANDE, (i1 - 1) // BANDE + 1)]
    b = np.concatenate(b)
    return ndi.gaussian_filter(b, s, truncate=3) * (2 * s * np.sqrt(np.pi)) if s else b


def etoffer_bande(k, c, z, nu, manque, lu):
    """Une bande de etoffer() : couleur, et pente des bosses vers l'est et le sud."""
    i0, i1 = max(k * BANDE - MARGE, 0), min((k + 1) * BANDE + MARGE, N)
    c, z, nu, manque, lu = (np.asarray(x[i0:i1]).astype("f4") for x in (c, z, nu, manque, lu))
    flou = lambda x, s: ndi.gaussian_filter(x, s, truncate=2.5)
    poids = np.maximum(flou(nu, MOYENNE), 1e-3)
    moyen = lambda x: np.dstack([flou(x[..., q] * nu, MOYENNE) / poids for q in range(3)])
    fin, m1, m3, m8, n1, n3 = (bruit(g, i0, i1, s) for g, s in enumerate((.5, 1.1, 3.5, 9, 2, 5)))
    gy, gx = np.gradient(flou(z, 8), S.PAS)                              # hors laser, le relief est en mètres entiers : ses marches ne sont pas des pentes
    pente = np.hypot(gx, gy)
    versant, creux = marche(.06, .30, pente) * (manque > .2), np.clip((flou(z, 18) - flou(z, 6)) / .6, -1.5, 1.5)          # un creux garde l'eau et l'herbe, une crête se dénude
    # Des ravines qui serpentent, par endroits seulement : d'un pas égal et droites dans la pente, elles faisaient des traînées de fumée
    devie = [pente * .9 * bruit(g, i0, i1, 7) for g in (7, 8)]
    file = couler(bruit(6, i0, i1, 1.6), (gx + devie[0]).astype("f4"), (gy + devie[1]).astype("f4"), 14)
    file /= file.std()
    ravine = np.exp(-(file / .22) ** 2) * marche(.3, 1.3, bruit(9, i0, i1, 14) + .6 * creux) * versant

    # Où est l'herbe : la teinte moyenne en dit la part, comme dans 37_couleurs.separer ; le hasard, la pente et le relief disent la place
    terre = C.MINERAL + (LATERITE - C.MINERAL) * versant[..., None]
    def part(x):
        t = x[..., 0] / np.maximum(x[..., 1], 1e-3)
        a, b = np.maximum(terre[..., 0] - t * terre[..., 1], 0), np.maximum(t * C.PELOUSE[1] - C.PELOUSE[0], 0)
        return a / np.maximum(a + b, 1e-4)
    vise = moyen(c)
    f = np.clip(part(vise), .03, .97)
    melange = C.PELOUSE * f[..., None] + terre * (1 - f[..., None])
    # Sur un versant, les 10 m du satellite mêlent l'ombre des arbres et les toits voisins : un gris qui n'existe pas. Le rouge sur le vert dit la part d'herbe
    # et de terre rouge, qui reprennent leur teinte. La clarté reste celle mesurée, sauf sous 60 % de ces matières : comme sur le plat (37_couleurs.separer),
    # c'est l'ombre des arbres prise dans la photo
    clarte, pleine = vise @ CLARTE, melange @ CLARTE
    juste = melange * ((clarte ** 4 + (.6 * pleine) ** 4) ** .25 / pleine)[..., None]
    juste = vise + (juste - vise) * (versant * (1 - marche(.06, .11, np.maximum(clarte, flou(c @ CLARTE, 1)))))[..., None]           # plus clair qu'une terre rouge : du béton ou du gravier, déjà juste
    c *= juste / np.maximum(vise, 1e-4)
    vise = moyen(c)
    u = (.40 * m1 + .70 * m3 + .75 * m8 + versant * (.25 * file + .50 * creux)) / np.sqrt(1.21 + .3 * versant ** 2) + 1.2 * (part(c) - f)
    herbe = 1 / (1 + np.exp(np.clip((ndtri(1 - f) - u) / .16, -30, 30)))[..., None]
    fourre = versant * marche(-.6, 1.6, .7 * n3 + .8 * m8 + .5 * creux) * (.25 + .75 * herbe[..., 0])
    dome, ton = (np.maximum(a, b) for a, b in zip(touffes(.75 * fourre, .7 * m1, .7 * n1, i0, 8, 1), touffes(.55 * fourre, .5 * m1, .5 * n1, i0, 4, 2)))
    sombre = np.maximum(marche(.7, 1.1, (.75 * n1 + .66 * n3)) * .35, marche(.02, .25, dome) * (1.25 - .7 * dome - .5 * ton))[..., None]                       # touffes hautes, fougères
    seche = (marche(-.2, 1.4, .8 * m8 - .5 * creux + .4 * n3) * versant)[..., None]
    v = C.PELOUSE * (1 + sombre * np.array([-.48, -.36, -.40], "f4")) * (1 + seche * np.array([.38, .14, -.05], "f4")) * np.exp(.11 * fin + .10 * m1)[..., None]
    caillou = 1 + (.10 + .35 * versant) * (marche(2.2, 2.7, fin) - .8 * marche(2.2, 2.7, -fin))
    t = terre * (np.exp(.10 * fin + .10 * n1 + .10 * file * versant - .30 * ravine) * caillou)[..., None]
    # Un pixel gris ou bleuté n'est ni terre ni herbe (ombre, toit voisin) : il garde sa teinte, seule la clarté varie, sinon la terre y vire au rose
    deux = v * herbe + t * (1 - herbe)
    ecart = np.abs(np.log(np.maximum(vise, 1e-4) / melange) - np.log(np.maximum(vise @ CLARTE, 1e-4) / (melange @ CLARTE))[..., None]).max(-1)
    gris = marche(.08, .32, ecart)[..., None]
    deux = deux / (melange @ CLARTE)[..., None] * (1 - gris) + ((deux @ CLARTE) / (melange @ CLARTE))[..., None] * vise / np.maximum(vise @ CLARTE, 1e-4)[..., None] * gris
    lu = lu.mean(-1)
    deux *= np.where(lu > 0, np.clip(lu * poids / np.maximum(flou(lu * nu, MOYENNE), 1e-4), .5, 1.8), 1)[..., None]        # le détail que le laser a vu reste par-dessus
    force = (manque * nu)[..., None]
    neuf = c * (1 - force) + deux * (vise @ CLARTE)[..., None] * force
    borne = [np.maximum(terre[..., q] / terre[..., 1], vise[..., q] / np.maximum(vise[..., 1], 1e-4)) * 1.1 for q in (0, 2)]
    for _ in range(4):
        neuf *= 1 + (np.clip(vise / np.maximum(moyen(neuf), 1e-4), .2, 5) - 1) * nu[..., None]
        for q, b in zip((0, 2), borne):                                  # sinon la terre rattrape seule le rouge qui manque à l'herbe, et vire au rose
            neuf[..., q] = np.where(nu > 0, np.minimum(neuf[..., q], neuf[..., 1] * b), neuf[..., q])
    bosse = (.05 * m1 + .16 * m3 + .30 * dome - .16 * ravine + .08 * herbe[..., 0]) * manque * nu        # m
    dy, dx = np.gradient(ndi.gaussian_filter(bosse, .8), S.PAS)
    s = np.s_[k * BANDE - i0:(k + 1) * BANDE - i0]
    return neuf[s].astype("f2"), -dx[s], -dy[s]


@lru_cache(1)
def etoffer():
    """Le satellite voit le sol à 10 m, le laser y ajoute le détail à 50 cm, mais pas sur les collines : rien entre 50 cm et 15 m, un dégradé d'aérographe.
    Touffes, terre nue, rigoles et cailloux y sont déduits. La couleur moyenne sur quelques mètres reste celle mesurée ; relief et teinte guident le reste."""
    c, z = S.lire("couleur_sol"), S.relief()
    nu = (np.array(S.lire("classes")) == C.OUVERT) & (terre_pleins() == 0)
    for s, k, _ in terrains() + terrains(True):
        nu[s] &= k == 0
    vu = C.flouter(np.isfinite(S.lire("brillance_sol")).astype("f4"), 6)
    usage = S.couche("mode_occupation_sol", ["niveau_3"])
    port = S.dessiner(list(usage[usage.niveau_3 == "Infrastructure de transport"].geometry)) > 0
    dur = (port & (z < 5)) | (S.dessiner([S.quartiers()["centre"]]) > 0)                 # béton et goudron : ni touffe ni motte
    manque = np.where(dur, .15, .30 + .70 * np.clip(1 - 1.4 * vu, 0, 1)).astype("f4")
    lu = S.lire("couleur_mesuree")
    neuf, bosses = np.empty((N, N, 3), "f2"), np.empty((N, N, 2), "f2")
    with ThreadPoolExecutor(2) as ex:
        for k, (n, x, y) in enumerate(ex.map(lambda k: etoffer_bande(k, c, z, nu, manque, lu), range(N // BANDE))):
            s = np.s_[k * BANDE:(k + 1) * BANDE]
            neuf[s], bosses[s] = n, np.dstack([x, y])
    neuf[~nu] = c[~nu]
    for s, k, _ in terrains(True):                                       # football : la couleur mesurée, sans les plaques de terre de 37_couleurs.py
        neuf[s] = np.where((k > .5)[..., None] & (lu[s].max(-1, keepdims=True) > 0), lu[s], neuf[s])
    return neuf, bosses


@lru_cache(1)
def couvert():
    """Part de sol sous un couvert d'arbres fermé, 0 à 1 : arbres vus par le laser et arbres semés (73_arbres.py), hors des jardins et des rues."""
    A = importlib.import_module("73_arbres")
    a = np.fromfile(PRODUITS / "unreal" / "arbres.bin", A.ARBRE_T, offset=8)
    x, y = en_metres(a).T
    u = (S.dessiner(list(shapely.buffer(shapely.points(x, y), a["r"], quad_segs=3))) > 0) | np.array(S.lire("arbres"))
    for s, k, _ in terrains():
        u[s] &= k == 0
    dense = marche(.5, .7, ndi.uniform_filter(u.astype("f4"), 81))                         # dans 20 m
    return ndi.gaussian_filter(u * dense * ((np.array(S.lire("classes")) == C.OUVERT) & (A.strates() > 0)), 2)


# ---------- terrains de sport

@lru_cache(2)
def terrains(foot=False):
    """[(fenêtre, part du terrain dans chaque maille, teinte)] des courts de tennis et plateaux multisports, ou des terrains de football. Contour relevé ;
    teinte : médiane du satellite dans le contour, clarté bornée à celle d'un enrobé ou d'une résine."""
    g, lu, r = S.couche("constructions_surfaciques", ["sous_categorie"]), S.lire("couleur_mesuree"), []
    for p in g.geometry[(g.sous_categorie == "TERRAIN_FOOT") & (g.area > 4000) if foot else g.sous_categorie.isin(["TERRAIN_TENNIS", "PLATEAU_MULTI_SPORT"])]:
        x0, y0, x1, y1 = p.bounds
        i, j = max(int((CARRE_Y0 + CARRE - y1) / S.PAS) - 1, 0), max(int((x0 - CARRE_X0) / S.PAS) - 1, 0)
        s = np.s_[i:min(int((CARRE_Y0 + CARRE - y0) / S.PAS) + 2, N), j:min(int((x1 - CARRE_X0) / S.PAS) + 2, N)]
        h, l = s[0].stop - i, s[1].stop - j
        fin = S.CADRE * Affine.translation(j, i) * Affine.scale(.25)
        k = rasterize([p], (4 * h, 4 * l), transform=fin, dtype="uint8").reshape(h, 4, l, 4).mean((1, 3), dtype="f4")
        v = np.array(lu[s])[k > .9].astype("f4")
        v = v[v.max(-1) > 0]
        if len(v):
            t = np.median(v, 0)
            r.append((s, k, t * np.clip(t @ CLARTE, .06, .22) / max(t @ CLARTE, 1e-3)))
    return r


# ---------- plages

@lru_cache(1)
def plages():
    """(part de sable par maille, [(contour, teinte)]). Le contour est relevé (2015). La teinte est la médiane des pixels du satellite dont 80 % au moins sont du
    sable sec sans arbre ; 37_couleurs.py la perdait, la séparant en gazon et en béton. Sur 10 m de large, un peu d'eau et d'herbe y entre encore."""
    g = S.couche("mode_occupation_sol", ["détail", "année_restitution"])
    g, vues, r = g.geometry[(g["détail"] == "Plage") & (g["année_restitution"] == 2015)], C.sentinel(), []
    sec = (S.relief() > .1) & ~np.array(S.lire("arbres")) & (np.array(S.lire("bati")) == 0)
    for p in g:
        pur = ndi.uniform_filter(((S.dessiner([p]) > 0) & sec).astype("f4"), 20).reshape(C.M, C.F, C.M, C.F).mean((1, 3)) > .8     # 10 m
        r.append((p, np.median(vues[pur], 0).astype("f4")))
        print("plage", np.round(p.centroid.coords[0]), int(pur.sum()), "mailles de 4 m, teinte", r[-1][1].round(3))
    m = S.dessiner(list(g)) > 0
    m |= (S.relief() < .6) & (ndi.distance_transform_edt(~m) < 16)       # entre le contour et l'eau, à moins de 8 m, c'est encore la plage
    return ndi.gaussian_filter(m.astype("f4"), 1.), r


def rivage(c):
    """Sable des plages, et sol des 40 derniers centimètres avant l'eau. 37_couleurs.py ne donne pas de couleur au sol sous 10 cm d'altitude, et le fond du lagon ne
    prend toute sa place qu'à -30 cm : un liseré noir suivait le rivage. La couleur la plus proche y descend, assombrie comme un sol mouillé (déduit)."""
    z, bas = S.relief(), np.array(S.lire("classes")) == C.EAU
    i, j = voisine(c, bas & (z > -.35), ~bas, 20)
    c[i, j] = S.lire("fond")[i, j]                                       # haut-fond, loin de toute terre
    part, lu = plages()[0], S.lire("couleur_mesuree")
    for p, teinte in plages()[1]:
        s = tuple(slice(max(a.start - 24, 0), a.stop + 24) for a in ndi.find_objects(S.dessiner([p]))[0])
        l = lu[s].astype("f4").mean(-1)
        vu = (l > 0).astype("f4")
        grain = np.where(l > 0, np.clip(l * ndi.gaussian_filter(vu, 6) / np.maximum(ndi.gaussian_filter(l, 6), 1e-4), .75, 1.3), 1)        # vu par le laser
        k = part[s][..., None]
        c[s] = c[s] * (1 - k) + teinte * grain[..., None] * k
    i, j = np.nonzero((z < .45) & (bas | (part > .1)) & (z > -.35))
    c[i, j] *= (.6 + .4 * marche(.1, .45, z[i, j]))[:, None]


# ---------- rivières

@lru_cache(1)
def rivieres():
    """Lit et eau des surfaces en eau de la BD carto. Le tracé est relevé. L'eau est déduite : elle occupe le bas du lit vu par le laser (EAU_BASSE), ou son milieu
    là où le relief est en mètres entiers. Les simples lignes (cours_eau) n'ont pas de largeur relevée : elles ne sont pas dessinées.
    Rend la hauteur au-dessus de l'eau basse (m, infinie hors du lit) et la nature : 1 galets, 2 canal, 3 bassin."""
    g, z = S.couche("surfaces_eau"), S.relief()
    nature = np.zeros((N, N), "u1")
    for v, k in ((1, (g.categorie == 4) & (g.artificiel != 2)), (2, (g.categorie == 4) & (g.artificiel == 2)), (3, (g.categorie == 2) & (g.sous_ouvrage == 0))):
        nature = np.maximum(nature, S.dessiner(list(g.geometry[k]), v))
    ouvrage = S.dessiner(list(g.geometry[g.sous_ouvrage != 0])) > 0
    libre = (nature > 0) & ~ouvrage
    w = libre.astype("f4")
    lisse = lambda x, s: C.flouter(np.where(libre, x, 0).astype("f4"), s) / np.maximum(C.flouter(w, s), 1e-3)
    bas = lisse(ndi.minimum_filter(np.where(libre, z, 9999), 21), 6)
    i = ndi.distance_transform_edt(~libre, return_distances=False, return_indices=True)
    bas = bas[i[0], i[1]]
    del i
    rive = ndi.distance_transform_edt(libre).astype("f4")
    cuvette = .75 * (1 - rive / np.maximum(lisse(ndi.maximum_filter(rive, 41), 10), 1))
    with rasterio.open(PRODUITS / "relief_pilote_source.tif") as s:
        laser = np.repeat(np.repeat(s.read(1)[:CARRE, :CARRE] <= 2, 2, 0), 2, 1)
    haut = np.where(libre, cuvette + (z - bas - cuvette) * lisse(laser, 6), z - bas)
    # Sous un pont, le relief redescend au lit ; sur une dalle, il reste à la hauteur de la rue voisine, et l'eau passe dessous sans se voir
    rue = np.array(S.lire("routes")) >= 2
    i = ndi.distance_transform_edt(~(rue & (nature == 0)), return_distances=False, return_indices=True)
    dalle = (rue | ouvrage) & (z[i[0], i[1]] - z < .8)
    del i
    dans = ~dalle & (libre | (ouvrage & (nature > 0) & (np.abs(z - bas) < .8)))
    return np.where(dans, np.maximum(haut, 0), np.inf).astype("f4"), nature


def traits(b):
    """De la peinture lue au laser, seulement ce qui ressemble à un trait : 4 m alignés, bien plus clairs que la chaussée à 1,25 m de part et d'autre.
    Le reste, goudron usé ou poussière, faisait des coulées blanches."""
    i, j = np.nonzero(b > .25)
    net, clair = np.zeros(len(i), "f4"), np.zeros(len(i), "f4")
    for a in np.arange(16) * np.pi / 16:
        u, v = np.sin(a), np.cos(a)
        m = [sum(b[np.clip((i + k * u + e * v + .5).astype(int), 0, N - 1), np.clip((j + k * v - e * u + .5).astype(int), 0, N - 1)] for k in range(-4, 5)) / 9 for e in (0, 2.5, -2.5)]
        x = m[0] - 1.3 * np.maximum(m[1], m[2])
        clair, net = np.where(x > net, m[0], clair), np.maximum(net, x)
    r = np.zeros_like(b)
    r[i, j] = np.minimum(1.3 * clair, 1) * marche(.28, .45, net)
    return r


def sans_peinture(c):
    """La couleur de la rue sans ses traits : lus au laser par mailles de 50 cm, ils y laissaient des halos pâles à côté de ceux de 78_rues.py."""
    rue = np.array(S.lire("routes")) >= 2
    l = (c @ CLARTE).astype("f4")
    sain = (rue & (np.array(S.lire("peinture")) < .02) & (l > 0)).astype("f4")
    alentour = C.flouter(l * sain, 8) / np.maximum(C.flouter(sain, 8), 1e-3)
    i, j = np.nonzero(rue & (l > 1.05 * alentour) & (alentour > .01))
    c[i, j] *= (1.05 * alentour[i, j] / l[i, j])[:, None]


def masques():
    b, h = np.array(S.lire("brillance_sol")), np.nan_to_num(np.array(S.lire("hauteur")))
    plante, d, (haut, nature) = terre_pleins(), distance(), rivieres()
    d = np.where(np.isfinite(haut), np.minimum(d, -3), d)                # le lit passe sous le pont
    rue = d > 0
    ecrire("T_Sol_Bord", (np.clip(d / FINE + .5, 0, 1) * 255).round().astype("u1"))
    plein = C.boucher(b, rue & np.isfinite(b) & (h < .4), (1, 3))
    alentour = C.flouter(np.where(rue, plein, 0).astype("f4"), 12) / np.maximum(C.flouter(rue.astype("f4"), 12), 1e-3)
    blanc = np.where(rue & (d > .3), np.clip((plein / np.maximum(alentour, 200) - 1.12) / .45, 0, 1), 0)
    S.garder("peinture", blanc.astype("f4"))                             # entière pour 78_rues.py, qui y cherche ses traits
    blanc = traits(blanc)
    del b, h, plein, alentour
    c, bosses = etoffer()
    vert = np.clip((c[..., 1].astype("f4") / np.maximum(c[..., 0].astype("f4"), .005) - .98) / .25, 0, 1)
    vert[plante == 1], vert[plante == 2] = .22, 0.                       # herbe rase et brûlée, la terre se voit au travers
    vert *= (1 - lit(haut)) * (1 - couvert()) * (1 - plages()[0])
    hors = (~rue).astype("f4")                                           # la pelouse va jusqu'au goudron : le noir de la rue n'entre pas dans le flou
    vert = ndi.gaussian_filter(vert * hors, 1.5) / np.maximum(ndi.gaussian_filter(hors, 1.5), .02)
    for s, k, _ in terrains():
        vert[s] *= 1 - k
    dur, pave = trottoirs(vert, d, plante > 0)
    ecrire("T_Sol_Masques", np.dstack([(x * 255 + a).astype("u1") for x, a in (
        (np.clip(d / AMPLITUDE + .5, 0, 1), .5), (vert * (1 - dur), 0), (blanc, 0), (np.maximum(pave, .14 * (plante > 0)), 0))]))
    demi = lambda x: x.reshape(N // 2, 2, N // 2, 2).mean((1, 3), dtype="f4")
    eau = np.where(np.isfinite(haut), np.where(nature == 3, 1, .5 + (EAU_BASSE - haut) / 1.2), 0)
    bordure = ndi.gaussian_filter(S.dessiner(list(shapely.get_parts(chaussee()[1].buffer(.8)))).astype("f4"), 1.)
    bordure = np.where(np.isfinite(haut), nature == 2, bordure).astype("f4")
    for s, k, _ in terrains():
        bordure[s] = np.maximum(bordure[s], k)
    pentes = [np.clip(demi(bosses[..., k]) / PENTE_BOSSES * .5 + .5, 0, 1) for k in (0, 1)]
    ecrire("T_Sol_Zones", (np.dstack([demi(np.clip(eau, 0, 1)), demi(.5 + .5 * bordure - .5 * couvert() * (1 - bordure)), *pentes]) * 255).round().astype("u1"))


def lit(haut):
    """Part du lit de rivière dans le sol, 0 à 1 : au-dessus de 1,2 m, la berge garde sa couleur."""
    return 1 - marche(.7, 1.2, haut)


def premier_mur(p, n, loin):
    """Distance de chaque point p au premier mur, clôture ou haie relevés dans la direction n ; infinie au-delà de loin."""
    g = S.couche("constructions_lineaires", ["sous_categorie"])
    lignes = [shapely.difference(g.geometry[g.sous_categorie.isin(["MUR", "CLOTURE", "HAIE", "MUR_SOUTENEMENT"])].values, R.SANS_MUR)]
    lignes += [shapely.boundary(shapely.force_2d(gpd.read_file(PRODUITS / f"{f}.gpkg", columns=[]).geometry.values)) for f in ("batiments", "batiments_osm")]
    a, b = [], []
    for l in shapely.get_parts(shapely.get_parts(np.concatenate(lignes))):
        q = shapely.get_coordinates(l)
        a.append(q[:-1]), b.append(q[1:])
    a, b = np.concatenate(a), np.concatenate(b)
    i, j = shapely.STRtree(shapely.linestrings(np.stack([a, b], 1))).query(shapely.linestrings(np.stack([p + .02 * n, p + loin * n], 1)), "intersects")
    e, w = b[j] - a[j], a[j] - p[i]
    croix = n[i, 0] * e[:, 1] - n[i, 1] * e[:, 0]
    d = np.where(np.abs(croix) > 1e-6, (w[:, 0] * e[:, 1] - w[:, 1] * e[:, 0]) / np.where(np.abs(croix) > 1e-6, croix, 1), (w * n[i]).sum(1))
    r = np.full(len(p), np.inf)
    np.minimum.at(r, i, np.maximum(d, 0))
    return r


def trottoirs(vert, d, plein):
    """T_Sol_Trottoirs. Un trottoir va jusqu'au mur, à la clôture ou à la haie relevés en face de lui ; devant une entrée, il continue tout droit ; sans mur, il
    garde une largeur courante. Il est de goudron, de béton pour quelques îlots du centre, et pavé seulement là où une photo le montre (VUS). Où l'herbe touche la rue, et sur un
    terre-plein (plein), il n'y en a pas.
    La largeur est la même d'un bord à l'autre du trottoir : lue à 1 m, elle donne pourtant une limite nette. Rend à 50 cm la part de sol dur et le code du centre."""
    P_, N_, L_, H_ = [], [], [], []
    centre = S.quartiers()["centre"]
    dedans = S.dessiner([centre]) > 0
    ici = lambda g, q: g[np.clip(((CARRE_Y0 + CARRE - q[:, 1]) / S.PAS).astype(int), 0, N - 1), np.clip(((q[:, 0] - CARRE_X0) / S.PAS).astype(int), 0, N - 1)]
    anneaux = [a for p in shapely.get_parts(chaussee()[0]) for a in (shapely.geometry.polygon.orient(p).exterior, *shapely.geometry.polygon.orient(p).interiors) if a.length > 4]
    for a in anneaux:
        k = max(int(a.length), 4)
        p = shapely.get_coordinates(shapely.line_interpolate_point(a, (np.arange(k) + .5) * a.length / k))
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        P_.append(p), N_.append(np.c_[t[:, 1], -t[:, 0]] / np.maximum(np.hypot(*t.T), 1e-9)[:, None])          # la rue est à gauche de son contour
    p, n = np.concatenate(P_), np.concatenate(N_)
    au_centre = ici(dedans, p + n)
    mur = premier_mur(p, n, LOIN_CENTRE)
    mur[~au_centre & (mur > LOIN)] = np.inf
    pelouse = np.mean([ici(vert, p + n * x) for x in (.6, 1.1, 1.6)], 0)
    terre = np.max([ici(plein, p + n * x) for x in (.4, .8, 1.2)], 0).astype("f4")
    debut = 0
    for q in P_:
        s = slice(debut, debut + len(q))
        debut += len(q)
        m = ndi.median_filter(mur[s], 3, mode="wrap")
        libre = ~np.isfinite(m)
        u = np.arange(len(q))
        r = np.where(au_centre[s], TROTTOIR, 2.1 + .2 * np.sin(q[:, 0] / 3.4) * np.sin(q[:, 1] / 4.1))
        if (~libre).any():
            v, k = u[~libre], np.count_nonzero(~libre)
            w = np.r_[v - len(q), v, v + len(q)]
            j = np.searchsorted(w, u)                                   # entrée : le vide entre deux murs, jusqu'à 12 m
            j = np.clip(j, 1, 3 * k - 1)
            entree = libre & (w[j] - w[j - 1] < 13)
            r = np.where(libre & ~entree, r, np.interp(u, w, np.tile(m[~libre] + SOUS_LE_MUR, 3)))
        herbe = ndi.uniform_filter1d(pelouse[s], 7, mode="wrap") > .55
        r = np.where(herbe & ~au_centre[s] | (ndi.uniform_filter1d(terre[s], 5, mode="wrap") > .5), 0, r)
        L_.append(r), H_.append(herbe)
    large = np.minimum(np.concatenate(L_), LARGEUR * .995)
    ilots = ndi.label((d <= 0) & dedans)[0]
    coule = np.random.default_rng(70).uniform(size=ilots.max() + 1) < PART_DE_BETON
    du_centre = au_centre & ~(np.concatenate(H_) & (pelouse > .8))
    coule = coule[ici(ilots, p + n * .8)] & du_centre
    pave, rouge = np.zeros(len(p), bool), np.zeros(len(p), bool)
    for x, y, rayon, nature in VUS:
        k = np.hypot(p[:, 0] - x, p[:, 1] - y) < rayon
        pave[k], rouge[k], coule[k] = nature != BETON, nature == ROUGE, nature == BETON
    arbre = cKDTree(p)

    def lire(i, j, pas):
        return arbre.query(np.c_[CARRE_X0 + (j + .5) * pas, CARRE_Y0 + CARRE - (i + .5) * pas], workers=2)[1]

    # A 1 m, pour la matière ; l'âge du goudron, lui, va d'une rue à l'autre
    M = N // 2
    dm = d.reshape(M, 2, M, 2).mean((1, 3))
    a = np.zeros((M, M, 4), "f4")
    a[..., 3] = .5
    i, j = np.nonzero((dm < 2) & (dm > -LARGEUR - 1.5))
    k = lire(i, j, 1.)
    a[i, j, 0], a[i, j, 1], a[i, j, 2] = large[k] / LARGEUR, pave[k], rouge[k] | coule[k]          # bleu sans vert : béton
    g = S.couche("routes", ["nom"])
    q, qui = shapely.get_coordinates(shapely.segmentize(shapely.force_2d(g.geometry.values), 4.), return_index=True)
    noms = g.nom.astype(str).where(g.nom.notna() & (g.nom.astype(str).str.len() > 3), g.index.astype(str)).values
    _, rang = np.unique(noms, return_inverse=True)
    age = np.random.default_rng(71).uniform(size=rang.max() + 1)
    i, j = np.nonzero(dm > -9)
    a[i, j, 3] = age[rang[qui[cKDTree(q).query(np.c_[CARRE_X0 + j + .5, CARRE_Y0 + CARRE - i - .5], workers=2)[1]]]]
    a[..., 3] = ndi.gaussian_filter(a[..., 3], 1.5)
    ecrire("T_Sol_Trottoirs", (a * 255).round().astype("u1"))
    dur, code = np.zeros((N, N), "f4"), np.zeros((N, N), "f4")
    i, j = np.nonzero((d < .5) & (d > -LARGEUR))
    k = lire(i, j, S.PAS)
    dur[i, j] = np.clip((large[k] + d[i, j]) / S.PAS + .5, 0, 1) * (large[k] > .3)
    code[i, j] = .5 * du_centre[k] * dur[i, j]
    bilan = {"km_de_bord": round(len(p) / 1000, 1), "jusqu_au_mur": round(float((np.isfinite(mur) & (large > 0)).mean()), 3), "sans_trottoir": round(float((large == 0).mean()), 3),
             "paves_km": round(float((pave & (large > 0)).sum()) / 1000, 2), "beton_km": round(float((coule & (large > 0)).sum()) / 1000, 1), "largeur_mediane_m": round(float(np.median(large[large > 0])), 2)}
    print("trottoirs", json.dumps(bilan), flush=True)
    return dur, code


def couleur():
    c = etoffer()[0].astype("f4")
    sans_peinture(c)
    i, j = np.nonzero(terre_pleins())                                    # teintes des vues de rue de 2019, avec le grain du calcul
    grain = np.clip(c[i, j].mean(-1, keepdims=True) / c[i, j].mean(), .75, 1.3)
    taches = np.clip(ndi.gaussian_filter(np.random.default_rng(71).standard_normal((N, N), "f4"), 5)[i, j] * 9 - .1, 0, 1)[:, None]
    c[i, j] = np.where(terre_pleins()[i, j][:, None] == 1, HERBE_SECHE * (1 - taches) + C.PELOUSE * taches, TERRE) * grain
    rivage(c)
    # Le contour des rues fait foi (78_rues.py), la couleur vient de leur trame : là où ils diffèrent, la maille prend la couleur la plus proche du bon côté
    d, lue = distance(), c.max(-1) > 0
    dans = d > 0
    juste = lue & (dans == ((np.array(S.lire("routes")) >= 2) & (terre_pleins() == 0)))
    for cote in (dans, ~dans):
        voisine(c, cote & ~juste & (np.abs(d) < 6), cote & juste, 14)
    del juste
    for s, k, t in terrains():
        c[s] = c[s] * (1 - k[..., None]) + t * k[..., None]
    # Au bord, elle changeait d'un coup d'une maille à l'autre, en escalier : chaque maille prend la part de rue qu'elle contient
    pres = np.abs(d) < 1.1
    k = np.clip(d / S.PAS + .5, 0, 1)[pres]
    r = dans & lue, ~dans & lue
    w = [ndi.gaussian_filter(x.astype("f4"), 1.5) for x in r]
    for q in range(3):
        rue, sol = (ndi.gaussian_filter(c[..., q] * x, 1.5)[pres] / np.maximum(y[pres], 1e-3) for x, y in zip(r, w))
        bon = np.minimum(w[0], w[1])[pres] > 2e-3                        # à moins de 2 m des deux matières
        c[..., q][pres] = np.where(bon, rue * k + sol * (1 - k), c[..., q][pres])
    sec = S.dessiner([importlib.import_module("60_preparer_unreal").fosses()]) > 0
    eau = np.where(sec, 0, np.clip(-S.relief() / .3, 0, 1))               # fond du lagon, sans l'eau : 39_lagon.py
    i, j = np.nonzero(eau)
    eau = eau[i, j][:, None]
    c[i, j] = c[i, j] * (1 - eau) + S.lire("fond")[i, j] * eau
    k = couvert()
    i, j = np.nonzero(k > .004)
    grain = np.clip(c[i, j].mean(-1) / np.maximum(C.flouter(c.mean(-1), 6)[i, j], 1e-3), .6, 1.6)
    k = k[i, j][:, None]
    c[i, j] = c[i, j] * (1 - k) + LITIERE * grain[:, None] * k
    haut, nature = rivieres()
    i, j = np.nonzero(np.isfinite(haut))
    fin, gros, plaque = (bruit(g, 0, N, s)[i, j] for g, s in ((10, .5), (11, 1.2), (12, 5)))
    galets = GALETS * np.exp(.22 * fin + .14 * plaque)[:, None]
    bloc = .6 * marche(1.1, 1.5, gros)[:, None]                               # blocs de basalte d'un mètre ou deux
    beton = CANAL * np.exp(.08 * fin + .16 * plaque)[:, None]
    n = np.where(nature[i, j][:, None] == 2, beton, np.where(nature[i, j][:, None] == 3, CANAL * .6, galets * (1 - bloc) + BASALTE * np.exp(.2 * fin)[:, None] * bloc))
    l = lit(haut[i, j])[:, None]
    c[i, j] = c[i, j] * (1 - l) + n * l
    ecrire("T_Sol_Couleur", np.concatenate([srgb(c[a:a + BANDE]) for a in range(0, N, BANDE)]))


def toits():
    bati = np.array(S.lire("bati"))
    d = np.array(S.lire("brillance_dessus"))
    table = json.loads((PRODUITS / "toits_couleur.json").read_text(encoding="utf-8"))
    rvb = np.array([[.3, .29, .27]] + [v["rvb"] for v in table.values()], "f4")
    laser = np.array([1400.] + [v["laser"] for v in table.values()], "f4")
    dans = bati > 0
    i = ndi.distance_transform_edt(~dans, return_distances=True, return_indices=True)
    pres, ij = i[0] <= MARGE_TOIT, i[1]
    b = bati[ij[0], ij[1]]
    bon = dans & np.isfinite(d)
    plein = C.boucher(d, bon, (1, 3))
    m = np.clip(plein[ij[0], ij[1]] / np.maximum(laser[b], 150), .35, 1.7)
    m = ndi.median_filter(m, 3)                 # un point laser isolé n'est pas un détail du toit
    # La brillance change aussi avec l'angle et la bande de vol : prise entière, elle peignait un camouflage. Atténuée ; la couleur moyenne de chaque toit ne bouge pas.
    t = np.bincount(b[dans], minlength=len(rvb)).clip(1)
    moyenne = np.bincount(b[dans], m[dans], len(rvb)) / t
    m = ndi.gaussian_filter(ndi.median_filter(m, 5) ** BRILLANCE_TOIT, .7)
    m *= (moyenne / np.maximum(np.bincount(b[dans], m[dans], len(rvb)) / t, 1e-3))[b]
    c = rvb[b] * m[..., None]
    c[~pres] = rvb[0]
    ecrire("T_Toits", srgb(np.clip(c, .015, .8)))


def canopee():
    """Le carré de forêt le plus dense du pilote, rendu raccordable par fondu de ses bords."""
    a, h = np.array(S.lire("arbres")), np.array(S.lire("hauteur"))
    p = a[:N // 64 * 64, :N // 64 * 64].reshape(N // 64, 64, N // 64, 64).mean((1, 3))
    k = COTE_FORET // 64 + 2
    dense = ndi.uniform_filter(p, k, origin=-(k // 2) + (k % 2 == 0), mode="constant")
    i, j = np.unravel_index(dense.argmax(), dense.shape)
    i, j = min(i * 64, N - k * 64), min(j * 64, N - k * 64)
    n, g = COTE_FORET, 128
    z = h[i:i + n + g, j:j + n + g]
    w = np.isfinite(z)
    z = np.where(w, z, ndi.gaussian_filter(np.nan_to_num(z), 3) / np.maximum(ndi.gaussian_filter(w.astype("f4"), 3), 1e-3))
    z = ndi.gaussian_filter(z, 1.0) - ndi.gaussian_filter(z, 60)
    f = np.clip(np.arange(g) / (g - 1), 0, 1)
    f = np.sqrt(f)
    q = z[:, :n].copy()
    q[:, :g] = q[:, :g] * f + z[:, n:] * np.sqrt(1 - f ** 2)
    r = q[:n].copy()
    r[:g] = r[:g] * f[:, None] + q[n:] * np.sqrt(1 - f ** 2)[:, None]
    r = ndi.zoom(np.pad(r, 8, mode="wrap"), 2, order=3)[16:-16, 16:-16]
    dx, dy = np.gradient(np.pad(r, 2, mode="wrap"), S.PAS / 2)[::-1]
    dx, dy = (np.clip(v[2:-2, 2:-2], -2.5, 2.5) for v in (dx, dy))
    v = np.dstack([-dx, -dy, np.ones_like(dx)])
    v /= np.linalg.norm(v, axis=-1, keepdims=True)
    ecrire("T_Canopee_N", ((v * .5 + .5) * 255).round().astype("u1"))
    # Le creux entre deux couronnes reçoit moins de lumière
    ombre = np.clip(.5 + .22 * (r - ndi.gaussian_filter(r, 8, mode="wrap")) / r.std(), .12, .95)
    ombre *= .5 / ombre.mean()
    ecrire("T_Canopee_D", np.repeat((np.clip(ombre, 0, 1) * 255).round().astype("u1")[..., None], 3, -1))
    print(f"forêt prise en est {S.CARRE_X0 + j * S.PAS:.0f}, nord {S.CARRE_Y0 + S.CARRE - i * S.PAS:.0f}, couverte à {100 * dense.max():.0f} %")


if __name__ == "__main__":
    import sys
    for f in sys.argv[1:] or ("masques", "couleur", "toits", "canopee"):
        globals()[f]()
