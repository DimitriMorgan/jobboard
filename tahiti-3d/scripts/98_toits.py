"""Ce qui se pose sur les toits : tôles pliées des faîtages, des rives et des pieds de mur, chauffe-eau et panneaux solaires, acrotères des terrasses.

La forme et la hauteur des toits sont celles du laser : rien n'y touche, tout se pose dessus. Chaque arête du toit modelé est retrouvée par calcul, puis
habillée selon ce qu'elle est : faîtage ou arêtier (les deux pans descendent), noue (ils montent), rive (bord du toit), pied de mur (un toit plus haut).
Mesuré au laser de 2015 : la hauteur du muret d'une terrasse, si six mètres de bord sur dix en portent un. Seuls les côtés où le laser le montre comptent
comme mesurés : ils ont leurs propres tuiles (SM_murets_*), qui restent dans la vue de provenance.
Déduit : tout le reste, tous les chauffe-eau compris (le laser ne les distingue pas assez du bord des toits). Formes d'après l'orthophoto libre de la rue
Hamuta (docs/sources.md), à 2,5 cm, qui est hors du carré : elle dit à quoi ressemble un toit, pas ce que porte celui-ci. Comptage à l'œil, sur un seul
quartier : un chauffe-eau sur 17 bâtiments sur 20, des panneaux sur 4 ou 5 toits sur 22. On en pose moins, 55 % et 12 % : une vingtaine de toits ne vaut pas
pour toute la ville. Les autres fréquences sont au jugé. Places tirées au sort parmi celles qui conviennent.
Sorties : produits/gltf/habillage/SM_couverture_*.glb et SM_murets_*.glb, produits/gltf/habillage_couverture.json et _murets.json, docs/rapports/couverture.json
Usage : python scripts/98_toits.py             après 82_toitures.py, 87_volumes.py et 93_bati.py ; quelques minutes
"""
import importlib
import json
import zlib
from collections import Counter, defaultdict

import geopandas as gpd
import laspy
import numba
import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from commun import CARRE_X0, CARRE_Y0, PRODUITS, RAPPORTS, TRAVAIL

R = importlib.import_module("78_rues")
V87 = importlib.import_module("87_volumes")
hasard = V87.hasard
# Matière « Toit », bleu du sommet : 0 tôle ou étanchéité, sinon une pièce rapportée. Mêmes numéros dans ue/sol.py
PLI, CLAIRE, SOUDURE = 85, 170, 255
TERRASSE = .03              # pente au-dessous de laquelle un pan est une terrasse : la même que dans ue/sol.py
ONDE = .022                 # m : une tôle pliée passe au-dessus des ondes, et retombe dessus par son bord
ALU, INOX, NOIR, CUIVRE = (128, 130, 131), (150, 151, 150), (15, 16, 18), (92, 58, 40)


# ---------- les pans et leurs arêtes

def lire_pans(g):
    """Tous les pans : ceux des bâtiments (33_batiments.py) et leurs avancées (87_volumes.py), avec le pan plan dont chacun fait partie."""
    P, I, coul, uv, avancee, n = [], [], [], [], [], 0
    dossiers = [(t, False) for t in json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"]]
    dossiers += [(t, True) for t in json.loads((PRODUITS / "gltf" / "habillage_volumes.json").read_text(encoding="utf-8"))["tuiles"]]
    for t, dehors in dossiers:
        x = V87.lire(PRODUITS / "gltf" / t["fichier"]).get("Toit")
        if x is None:
            continue
        P.append(x["POSITION"] + (t["est"], t["nord"], 0.))
        I.append(x["I"] + n)
        coul.append(x["COLOR_0"])
        uv.append(x["TEXCOORD_0"].astype("f8"))
        avancee.append(np.full(len(x["I"]), dehors))
        n += len(P[-1])
    P, I, coul, uv, avancee = (np.concatenate(x) for x in (P, I, coul, uv, avancee))
    _, pan = connected_components(coo_matrix((np.ones(2 * len(I)), (np.r_[I[:, 0], I[:, 1]], np.r_[I[:, 1], I[:, 2]])), (n, n)), directed=False)
    t = P[I]
    N = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    aire = np.linalg.norm(N, axis=1) / 2
    bon = (aire > 1e-4) & (N[:, 2] > .15 * 2 * aire)            # ni triangle vide, ni toit presque vertical
    I, t, N, aire, avancee = (x[bon] for x in (I, t, N, aire, avancee))
    pan = pan[I[:, 0]]
    _, pan = np.unique(pan, return_inverse=True)
    m = pan.max() + 1
    grand = np.lexsort((-aire, pan))[np.r_[0, np.flatnonzero(np.diff(np.sort(pan))) + 1]]                 # le plus grand triangle de chaque pan donne son plan
    q = {"P": P, "I": I, "t": t, "pan": pan, "n": m, "aire": np.bincount(pan, aire, m), "g": -N[grand, :2] / N[grand, 2:], "o": t[grand, 0], "coul": coul[I[grand, 0]], "avancee": avancee[grand],
         "uv0": uv[I[grand, 0]]}
    c = t[grand].mean(1)
    q["bati"] = np.full(m, -1)
    i, j = shapely.STRtree(g.geometry.values).query(shapely.points(c[:, :2]), predicate="intersects")
    q["bati"][i] = j
    return q


def altitude(q, k, p):
    """Altitude du plan des pans k au-dessus des points p."""
    return q["o"][k, 2] + (q["g"][k] * (p[..., :2] - q["o"][k, :2])).sum(-1)


def aretes(q):
    """Bords des pans, coupés là où un voisin commence ou finit : bouts, pan, voisin à la même hauteur (-1 : aucun), nature du bord."""
    I, pan, P = q["I"], q["pan"], q["P"]
    e = np.concatenate([I[:, [0, 1]], I[:, [1, 2]], I[:, [2, 0]]])
    qui = np.tile(pan, 3)
    _, rang, nb = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
    k = nb[rang.ravel()] == 1
    e, qui = e[k], qui[k]
    a, b = P[e[:, 0]], P[e[:, 1]]
    L = np.hypot(*(b - a)[:, :2].T)
    k = L > .02
    a, b, qui, L = a[k], b[k], qui[k], L[k]
    traits = shapely.STRtree(shapely.linestrings(np.stack([a[:, :2], b[:, :2]], 1)))
    s = np.unique(np.round(P[np.unique(I), :2], 3), axis=0)
    i, j = traits.query(shapely.points(s), predicate="dwithin", distance=.012)
    t = ((s[i] - a[j, :2]) * (b - a)[j, :2]).sum(1) / L[j] ** 2
    k = (t * L[j] > .03) & ((1 - t) * L[j] > .03)
    j, t = np.r_[j[k], np.arange(len(a)), np.arange(len(a))], np.r_[t[k], np.zeros(len(a)), np.ones(len(a))]
    o = np.lexsort((t, j))
    j, t = j[o], t[o]
    k = np.flatnonzero((j[1:] == j[:-1]) & ((t[1:] - t[:-1]) * L[j[1:]] > .02))
    u, v, j = t[k], t[k + 1], j[k]
    A, B = a[j] + (b - a)[j] * u[:, None], a[j] + (b - a)[j] * v[:, None]
    qui, d = qui[j], (b - a)[j, :2] / L[j, None]
    dehors = np.c_[d[:, 1], -d[:, 0]]                       # l'intérieur du pan est à gauche
    milieu = (A + B) / 2
    tri = shapely.STRtree(shapely.polygons(q["t"][:, [0, 1, 2, 0], :2]))
    i, x = tri.query(shapely.points(milieu[:, :2] + .02 * dehors), predicate="intersects")
    autre = pan[x]
    k = autre != qui[i]
    i, autre = i[k], autre[k]
    dz = altitude(q, autre, milieu[i]) - milieu[i, 2]
    voisin, ecart, mur = np.full(len(A), -1), np.full(len(A), 9.), np.zeros(len(A), bool)
    o = np.argsort(-np.abs(dz))                             # le plus proche en hauteur s'écrit en dernier
    voisin[i[o]], ecart[i[o]] = autre[o], dz[o]
    np.logical_or.at(mur, i, (dz > .25) & (dz < 25) & ~q["avancee"][autre] & ~q["avancee"][qui[i]])        # sous l'avancée d'un voisin, il n'y a pas de mur
    colle = np.abs(ecart) < .07
    voisin[~colle] = -1
    return {"A": A, "B": B, "pan": qui, "voisin": voisin, "ecart": ecart, "mur": mur & ~colle, "dehors": dehors, "bord": j}


def nappes(q, e):
    """Pans dans le même plan, bout à bout : une seule nappe de tôles, avancée comprise. Rend la nappe de chaque pan, et met à jour bâtiment et surface."""
    k = e["voisin"] >= 0
    a, b = e["pan"][k], e["voisin"][k]
    plat = np.hypot(*(q["g"][a] - q["g"][b]).T) < .035
    _, r = connected_components(coo_matrix((np.ones(plat.sum()), (a[plat], b[plat])), (q["n"],) * 2), directed=False)
    aire = np.bincount(r, q["aire"])
    bati = np.full(len(aire), -1)
    o = np.argsort(q["aire"])
    o = o[q["bati"][o] >= 0]
    bati[r[o]] = q["bati"][o]
    q |= {"nappe": r, "grande": aire[r], "maison": np.where(q["avancee"], bati[r], np.where(q["bati"] >= 0, q["bati"], bati[r]))}
    return r


def recoller(e, k, cle):
    """Bouts d'un même bord et de même clé, mis bout à bout."""
    k = np.flatnonzero(k)
    if not len(k):
        return np.zeros((0, 2), int)
    suite = (e["bord"][k[1:]] == e["bord"][k[:-1]]) & (cle[k[1:]] == cle[k[:-1]]) & (np.abs(e["A"][k[1:]] - e["B"][k[:-1]]).max(1) < .03)
    debut = np.r_[0, np.flatnonzero(~suite) + 1]
    return np.c_[k[debut], k[np.r_[debut[1:] - 1, len(k) - 1]]]


# ---------- pose

class Pose:
    """Faces à quatre coins, gardées en tableaux, puis rangées par tuile et par matière."""
    def __init__(self):
        self.l, self.compte = defaultdict(list), Counter()

    def plaques(self, matiere, P, rvba, uv=None, nor=None):
        """P : n x 4 coins x 3, tournant à gauche vus du dehors. uv : n x 4 x 2, en mètres."""
        P = np.array(P, "f8")
        N = np.cross(P[:, 2] - P[:, 0], P[:, 3] - P[:, 1])
        x = np.minimum((np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]) * N).sum(1), (np.cross(P[:, 2] - P[:, 0], P[:, 3] - P[:, 0]) * N).sum(1)) < 0
        P[x, 2:] = P[x, 2:].mean(1)[:, None]                  # bord plus court que ses deux onglets : ils se croisent, on ferme en triangle
        N[x] = np.cross(P[x, 1] - P[x, 0], P[x, 2] - P[x, 0])
        l = np.linalg.norm(N, axis=1)
        k = l > 1e-6
        N = N[k] / l[k, None]
        if uv is None:
            u = P[k, 1] - P[k, 0]
            u = np.where((np.linalg.norm(u, axis=1) > 1e-4)[:, None], u, P[k, 2] - P[k, 3])
            u /= np.linalg.norm(u, axis=1)[:, None]
            d = P[k] - P[k, :1]
            uv = np.stack([(d * u[:, None]).sum(-1), (d * np.cross(N, u)[:, None]).sum(-1)], -1)
        else:
            uv = uv[k]
        self.l[matiere].append((P[k], np.repeat(N[:, None], 4, 1) if nor is None else nor[k], uv, np.broadcast_to(np.asarray(rvba, "u1").reshape(-1, 1, 4) if np.ndim(rvba) > 1 else np.asarray(rvba, "u1"), (len(P), 4, 4))[k]))

    def ecrire(self, tas):
        for m, l in self.l.items():
            P, N, UV, C = (np.concatenate(x) for x in zip(*l))
            if not len(P):
                continue
            c = np.floor((P.mean(1)[:, :2] - (CARRE_X0, CARRE_Y0)) / R.TUILE).astype(int)
            cle = c[:, 0] * 1000 + c[:, 1]
            o = np.argsort(cle, kind="stable")
            for k in np.split(o, np.flatnonzero(np.diff(cle[o])) + 1):
                i = np.arange(0, 4 * len(k), 4)[:, None]
                tas.d.setdefault((int(c[k[0], 0]), int(c[k[0], 1])), {}).setdefault(m, []).append(
                    (P[k].reshape(-1, 3), np.concatenate([i + (0, 1, 2), i + (0, 2, 3)]), N[k].reshape(-1, 3), UV[k].reshape(-1, 2), C[k].reshape(-1, 4)))


def coins(*p):
    return np.stack(p, 1)


# ---------- ce que le laser voit au-dessus des pans

@numba.njit(cache=True)
def poser_pans(z, qui, t, rang, pas):
    """Pan le plus haut de chaque maille. t : n triangles x 3 sommets x (est, nord, altitude), comptés du coin de la grille."""
    n = z.shape[0]
    for k in range(len(t)):
        a, b, c = t[k]
        d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(d) < 1e-9:
            continue
        for j in range(max(int(min(a[1], b[1], c[1]) / pas), 0), min(int(max(a[1], b[1], c[1]) / pas) + 1, n)):
            for i in range(max(int(min(a[0], b[0], c[0]) / pas), 0), min(int(max(a[0], b[0], c[0]) / pas) + 1, n)):
                x, y = (i + .5) * pas, (j + .5) * pas
                u = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / d
                v = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / d
                if u >= -1e-6 and v >= -1e-6 and u + v <= 1.000001:
                    h = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
                    if h > z[j, i]:
                        z[j, i] = h
                        qui[j, i] = rang[k]


def restes(q):
    """Points du laser classés « bâtiment » : place, pan qui les porte, hauteur au-dessus de ce pan."""
    XY, K, H = [], [], []
    COTE, PAS = 500, .25
    for f in sorted((TRAVAIL / "toits_points").glob("*.laz")):
        l = laspy.read(f)
        k = np.asarray(l.classification) == 6
        p = np.c_[np.asarray(l.x)[k], np.asarray(l.y)[k], np.asarray(l.z)[k]]
        del l
        if not len(p):
            continue
        case = np.floor(p[:, :2] / COTE).astype(int)
        for c in np.unique(case, axis=0):
            w = p[(case == c).all(1)]
            o = np.r_[c * COTE, 0.]
            t = q["t"] - o
            m = (t[:, :, :2].min(1) < COTE).all(1) & (t[:, :, :2].max(1) > 0).all(1)
            z, qui = np.full((int(COTE / PAS),) * 2, -99.), np.full((int(COTE / PAS),) * 2, -1, "i8")
            poser_pans(z, qui, t[m], q["pan"][m].astype("i8"), PAS)
            i, j = ((w[:, :2] - o[:2]) / PAS).astype(int).clip(0, len(z) - 1).T
            pan = qui[j, i]
            k = pan >= 0
            XY.append(w[k, :2])
            K.append(pan[k].astype("i4"))
            H.append((w[k, 2] - altitude(q, pan[k], w[k])).astype("f4"))
    return np.concatenate(XY), np.concatenate(K), np.concatenate(H)


def acroteres(q, b, k, reste):
    """Hauteur du muret de chaque terrasse, lue sur les points du laser le long de son bord : le plus haut de chaque mètre. Et les côtés où il se voit : la moitié de leurs mètres au moins."""
    XY, pan, h = reste
    nap = np.zeros(q["nappe"].max() + 1, bool)
    nap[b["nappe"][k]] = True
    s = nap[q["nappe"][pan]] & (h > -.5) & (h < 1.7)
    xy, n, h = XY[s], q["nappe"][pan[s]], h[s]
    k = np.flatnonzero(k)
    arbre = shapely.STRtree(shapely.linestrings(np.stack([b["A"][k, :2], b["B"][k, :2]], 1)))
    (i, j), d = arbre.query_nearest(shapely.points(xy), max_distance=1.6, return_distance=True, all_matches=False)
    j = k[j]
    bon = (b["nappe"][j] == n[i]) & (d < b["fond"][j] + .45) & (d > b["fond"][j] - .15)
    i, j = i[bon], j[bon]
    t = ((xy[i] - b["A"][j, :2]) * b["t"][j]).sum(1)
    case = np.unique(np.c_[n[i], j, np.floor(t)].astype("i8"), axis=0, return_inverse=True)
    haut = np.full(len(case[0]), -9.)
    np.maximum.at(haut, case[1].ravel(), h[i])
    r = {}
    for m in np.unique(case[0][:, 0]):
        x = haut[case[0][:, 0] == m]
        r[int(m)] = (float(np.median(x[x > .22])) if (x > .22).any() else 0., float((x > .22).mean()), len(x))
    n = len(b["L"])
    return r, np.bincount(case[0][haut > .22, 1], minlength=n) >= np.maximum(np.bincount(case[0][:, 1], minlength=n) / 2, .5)


# ---------- tôles pliées et murets

RIEN, FAITAGE, NOUE, RIVE, SOLIN, EGOUT, MURET = range(7)
LARGE = np.array([0., .155, .16, .115, .12, 0., .15])      # m, largeur de chaque pièce sur le pan


def bords(q, e, g, interdit):
    """Les bords d'une nappe, bout à bout, avec ce que chacun reçoit."""
    pan, v = e["pan"], e["voisin"]
    G, D = q["g"], e["dehors"]
    s1, s2 = (G[pan] * D).sum(1), np.where(v >= 0, (G[v] * D).sum(1), 0.)
    raide = np.hypot(*G[pan].T)
    dedans = (v >= 0) & ((np.hypot(*(G[pan] - G[v]).T) < .035) | (q["nappe"][pan] == q["nappe"][v]))
    f = np.full(len(pan), RIEN)
    f[(v >= 0) & (s2 < s1 - .10)] = FAITAGE
    f[(v >= 0) & (s2 > s1 + .10)] = NOUE
    libre = (v < 0) & ~e["mur"]
    f[(v < 0) & e["mur"]] = SOLIN
    f[libre & (raide > TERRASSE)] = RIVE
    f[libre & (raide > TERRASSE) & (s1 < -.5 * raide)] = EGOUT
    f[libre & (raide <= TERRASSE)] = MURET
    f[interdit[pan]] = RIEN
    f[(v >= 0) & interdit[v]] = RIEN
    r = recoller(e, ~dedans, f * 1000000 + np.where(v >= 0, v, -1) + 10 * 1000000 * pan)
    a, b = r.T
    A, B = e["A"][a], e["B"][b]
    t = (B - A)[:, :2]
    L = np.hypot(*t.T)
    k = L > .02
    a, A, B, t, L = a[k], A[k], B[k], t[k] / L[k, None], L[k]
    p = pan[a]
    m = np.c_[-t[:, 1], t[:, 0]]
    x = {"A": A, "B": B, "t": t, "m": m, "L": L, "pan": p, "nappe": q["nappe"][p], "voisin": v[a], "fait": f[a], "ecart": np.where(v[a] >= 0, e["ecart"][a], 0.), "bati": q["maison"][p]}
    x["fond"] = np.where(q["avancee"][p], np.minimum(q["aire"][p] / L, 1.6), 0.)              # profondeur de l'avancée, du mur au bord
    x["coul"] = q["coul"][p].copy()
    # Le bord suivant de la même nappe part du bout de celui-ci
    cle = x["nappe"] * 5.
    d, s = cKDTree(np.c_[A[:, :2], cle]).query(np.c_[B[:, :2], cle], k=2, distance_upper_bound=.05)
    s = np.where(s[:, 0] == np.arange(len(s)), s[:, 1], s[:, 0])
    x["suivant"] = np.where(s < len(A), s, -1)
    x["avant"] = np.full(len(A), -1)
    k = x["suivant"] >= 0
    x["avant"][x["suivant"][k]] = np.flatnonzero(k)
    return x


def onglet(b, w, bout):
    """Écart, à un bout de chaque bord, entre ce bord et la ligne parallèle à la distance w vers l'intérieur : à la rencontre de la ligne du bord voisin."""
    o = b["suivant" if bout else "avant"]
    m1, w1 = b["m"], w
    m2, w2 = np.where((o >= 0)[:, None], b["m"][o], 0.), np.where(o >= 0, w[o], 0.)
    det = m1[:, 0] * m2[:, 1] - m1[:, 1] * m2[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        x = np.c_[w1 * m2[:, 1] - w2 * m1[:, 1], m1[:, 0] * w2 - m2[:, 0] * w1] / det[:, None]
    bon = (np.abs(det) > .12) & (np.hypot(*np.nan_to_num(x, nan=99., posinf=99., neginf=-99.).T) < 2.6 * np.maximum(np.abs(w1), .02))
    bon &= np.abs((np.nan_to_num(x, nan=99., posinf=99., neginf=-99.) * b["t"]).sum(1)) < np.maximum(.6 * b["L"], .03)      # bord trop court pour son onglet : coupé droit
    return np.where(bon[:, None], x, m1 * w1[:, None])


def pliages(V, M, q, b, muret, lu, peint):
    """Faîtières, noues, rives, solins, débords des tôles à l'égout, murets et couvertines. M reçoit les murets lus au laser, V tout le reste."""
    g = q["g"][b["pan"]]
    travers = np.sqrt(1 + (g * b["m"]).sum(1) ** 2)
    etroit = np.minimum(1., .33 * q["grande"][b["pan"]] / np.maximum(b["L"], .3) / .16)
    w = LARGE[b["fait"]] / travers * etroit
    fin = b["fait"] == MURET
    haut, retrait = muret[:, 0], muret[:, 1]
    w[fin] = np.where(haut[fin] > .2, .15, .13) + retrait[fin]
    w[fin & (haut <= 0)] = 0.
    dehors = np.select([b["fait"] == RIVE, b["fait"] == EGOUT, fin & (haut > 0)], [-.014, -.045, -.004 + retrait], 0.)
    vA, vB = onglet(b, w, 0), onglet(b, w, 1)
    oA, oB = onglet(b, dehors, 0), onglet(b, dehors, 1)
    toit = b["coul"].copy()
    toit[:, 2] = PLI
    n = len(w)

    def pt(P, v, dz):
        """Point du pan, à v du bout, soulevé de dz."""
        return np.c_[P[:, :2] + v, P[:, 2] + (g * v).sum(1) + dz]
    long = np.linalg.norm(b["B"] - b["A"], axis=1)
    depart = hasards(b["A"][:, 0], b["A"][:, 1]) * 2.

    def poser(k, P, v0, v1, rvba=None, matiere="Toit"):
        """uv d'une pièce : u le long, à partir d'un départ tiré au sort, v en travers."""
        P = coins(*P)[k]
        uv = np.stack([np.c_[depart[k], v0 * np.ones(k.sum())], np.c_[depart[k] + long[k], v0 * np.ones(k.sum())], np.c_[depart[k] + long[k], v1 * np.ones(k.sum())], np.c_[depart[k], v1 * np.ones(k.sum())]], 1)
        V.plaques(matiere, P, toit[k] if rvba is None else rvba, uv)
    A, B, zero = b["A"], b["B"], np.zeros((n, 2))
    # Faîtage et arêtier : un bourrelet sur l'arête, une aile sur chaque pan, un bord retombé
    k = b["fait"] == FAITAGE
    dz = np.maximum(b["ecart"], 0)
    cA, cB = pt(A, zero, .046 + dz), pt(B, zero, .046 + dz)
    fA, fB = pt(A, vA * .22, ONDE + .008), pt(B, vB * .22, ONDE + .008)
    hA, hB, lA, lB = pt(A, vA, ONDE), pt(B, vB, ONDE), pt(A, vA, -.004), pt(B, vB, -.004)
    poser(k, (cA, cB, fB, fA), 0., .035)
    poser(k, (fA, fB, hB, hA), .035, .155)
    poser(k, (hA, hB, lB, lA), .155, .18)
    rA, rB = pt(A, zero, 0 * dz), pt(B, zero, 0 * dz)
    seul = k & np.isin(np.where(b["suivant"] >= 0, b["fait"][b["suivant"]], RIEN), (RIEN, RIVE, EGOUT, SOLIN))
    poser(seul, (rB, lB, hB, cB), 0., .05)
    seul = k & np.isin(np.where(b["avant"] >= 0, b["fait"][b["avant"]], RIEN), (RIEN, RIVE, EGOUT, SOLIN))
    poser(seul, (lA, rA, cA, hA), 0., .05)
    # Noue : une tôle plate, au ras des ondes
    k = b["fait"] == NOUE
    poser(k, (pt(A, zero, .009), pt(B, zero, .009), pt(B, vB, .012), pt(A, vA, .012)), 0., .16)
    poser(k, (pt(A, vA, .012), pt(B, vB, .012), pt(B, vB * 1.02, -.004), pt(A, vA * 1.02, -.004)), .16, .175)
    # Rive : une aile sur le toit, une retombée devant la planche
    k = b["fait"] == RIVE
    eA, eB = pt(A, oA, ONDE + .004), pt(B, oB, ONDE + .004)
    poser(k, (hA, hB, lB, lA), .115, .14)
    poser(k, (eA, eB, hB, hA), 0., .115)
    poser(k, (eA - (0, 0, .092), eB - (0, 0, .092), eB, eA), .14, .235)
    # Solin : une bande relevée contre le mur
    k = b["fait"] == SOLIN
    pA, pB = b["m"] * .008, b["m"] * .008
    poser(k, (hA, hB, lB, lA), .12, .145)
    poser(k, (pt(A, pA, ONDE), pt(B, pB, ONDE), hB, hA), 0., .12)
    poser(k, (pt(A, pA, .15), pt(B, pB, .15), pt(B, pB, ONDE), pt(A, pA, ONDE)), .145, .275)
    # Égout : les tôles dépassent de la planche de rive, au-dessus de la gouttière
    k = b["fait"] == EGOUT
    dA, dB = pt(A, oA, 0), pt(B, oB, 0)
    P = coins(dA, dB, B, A)[k]
    V.plaques("Toit", P, b["coul"][k], repere(q, b["pan"][k], P))
    bas = (0, 0, .016)
    poser(k, (dA - bas, dB - bas, dB, dA), 0., .016)
    V.plaques("Bati", coins(A - bas, B - bas, dB - bas, dA - bas)[k], (70, 69, 66, 255))
    # Muret de terrasse et sa couvertine
    k = fin & (haut > 0)
    H = np.maximum(haut - .03, .03)
    enduit = np.c_[peint, np.full(n, 255)]
    xA, xB, yA, yB = onglet(b, dehors - .03 * k, 0), onglet(b, dehors - .03 * k, 1), onglet(b, w + .03 * k, 0), onglet(b, w + .03 * k, 1)
    metal = np.where((hasards(b["nappe"], 3 + 0 * b["nappe"]) < .55)[:, None], (118, 120, 119, 255), np.clip(enduit * (1.06, 1.06, 1.06, 1), 0, 255)).astype("u1")
    for ou, i in ((M, k & lu), (V, k & ~lu)):
        ou.plaques("Bati", coins(pt(A, oA, -.02), pt(B, oB, -.02), pt(B, oB, H), pt(A, oA, H))[i], enduit[i])
        ou.plaques("Bati", coins(pt(B, vB, -.01), pt(A, vA, -.01), pt(A, vA, H), pt(B, vB, H))[i], enduit[i])
        for P in ((pt(A, xA, H - .025), pt(B, xB, H - .025), pt(B, xB, H + .03), pt(A, xA, H + .03)), (pt(A, xA, H + .03), pt(B, xB, H + .03), pt(B, yB, H + .03), pt(A, yA, H + .03)),
                  (pt(B, yB, H - .025), pt(A, yA, H - .025), pt(A, yA, H + .03), pt(B, yB, H + .03)), (pt(B, xB, H - .025), pt(A, xA, H - .025), pt(A, oA, H - .025), pt(B, oB, H - .025))):
            ou.plaques("Bati", coins(*P)[i], metal[i])
    for c, nom in ((FAITAGE, "faitages_m"), (NOUE, "noues_m"), (RIVE, "rives_m"), (SOLIN, "solins_m"), (EGOUT, "egouts_m")):
        V.compte[nom] = float(b["L"][b["fait"] == c].sum()) / (2 if c in (FAITAGE, NOUE) else 1)
    V.compte["murets_mesures_m"], V.compte["releves_deduits_m"] = float(b["L"][k & lu].sum()), float(b["L"][k & ~lu].sum())
    return {"vA": vA, "vB": vB, "oA": oA, "oB": oB}


def hasards(x, y):
    """Tirage entre 0 et 1, le même à chaque calcul, à partir de deux nombres."""
    m = 0xFFFFFFFF
    h = (np.floor(np.asarray(x) * 100).astype("i8") * 374761393 + np.floor(np.asarray(y) * 100).astype("i8") * 668265263) & m
    h = ((h ^ (h >> 13)) * 1274126177) & m
    return (h ^ (h >> 16)) / 4294967296.


def repere(q, k, P):
    """Repère des tôles de 33_batiments.py en des points du pan k : le long de l'horizontale, puis le long de la pente."""
    n = np.c_[-q["g"][k], np.ones(len(k))]
    n /= np.linalg.norm(n, axis=1)[:, None]
    u = np.where((n[:, 2] < .999)[:, None], np.cross([0, 0, 1.], n), [1., 0, 0])
    u /= np.linalg.norm(u, axis=1)[:, None]
    d = P - q["o"][k][:, None]
    return q["uv0"][k][:, None] + np.stack([(d * u[:, None]).sum(-1), (d * np.cross(n, u)[:, None]).sum(-1)], -1)


def peintures(g):
    """Peinture des murs de chaque bâtiment : celle de ue/bati.py, pour que le muret soit de la couleur de la façade."""
    B = importlib.import_module("33_batiments")
    MURS = np.array([(.62, .59, .53), (.58, .52, .41), (.66, .65, .62), (.50, .46, .39), (.55, .47, .29), (.50, .35, .27), (.40, .46, .37), (.39, .45, .48)])
    TOLES = np.array([(.52, .53, .52), (.30, .33, .34), (.17, .28, .22), (.18, .26, .37)])
    r = []
    for i, f in zip(g.id_bati, g.facade):
        if i in B.FICHES:
            c = np.array(B.FICHES[i][1]["murs"], "f8")
            r.append((c @ (.3, .6, .1) * .28 + c * .72) * .92)
        else:
            h = (zlib.crc32(i.encode()) % 256) / 255 * 157.7 % 1
            r.append(TOLES[int(h * 3.99)] if f == "atelier" else MURS[int(h ** 1.5 * 7.99)])
    return (np.clip(np.array(r), 0, 1) * 255).round()


# ---------- équipements : gabarits dans le repère du pan (u le long, v vers le haut de la pente, w au-dessus)

def boite(u0, u1, v0, v1, w0, w1, fond=False):
    """Boîte sans dessous."""
    a, b, c, d = (u0, v0), (u1, v0), (u1, v1), (u0, v1)
    r = [[(*x, w0), (*y, w0), (*y, w1), (*x, w1)] for x, y in ((a, b), (b, c), (c, d), (d, a))] + [[(*x, w1) for x in (a, b, c, d)]]
    return np.array(r + ([[(*x, w0) for x in (d, c, b, a)]] if fond else []), "f8")


def vitrage(u0, u1, v0, v1, w0, w1, bord, coupes=()):
    """Caisson vitré : (cadre, vitres), côte à côte et jamais superposés, pour ne pas clignoter de loin."""
    plat = lambda a, b, c, d: [(a, c, w1), (b, c, w1), (b, d, w1), (a, d, w1)]
    a, b, x = u0 + bord, u1 - bord, [v0 + bord, *(y for v in coupes for y in (v - .005, v + .005)), v1 - bord]
    cadre = [plat(u0, u1, v0, x[0]), plat(u0, u1, x[-1], v1), plat(u0, a, x[0], x[-1]), plat(b, u1, x[0], x[-1])] + [plat(a, b, *x[i:i + 2]) for i in range(1, len(x) - 1, 2)]
    return np.concatenate([boite(u0, u1, v0, v1, w0, w1)[:4], cadre]), np.array([plat(a, b, *x[i:i + 2]) for i in range(0, len(x), 2)], "f8")


def barre(a, b, r):
    """Barre carrée entre deux points."""
    a, b = np.array(a, "f8"), np.array(b, "f8")
    d = (b - a) / np.linalg.norm(b - a)
    s = np.cross(d, (0, 0, 1.) if abs(d[2]) < .9 else (1., 0, 0))
    s *= r / np.linalg.norm(s)
    h = np.cross(s, d)
    c = [s + h, h - s, -s - h, s - h]
    return np.array([[a + c[(i + 1) % 4], a + c[i], b + c[i], b + c[(i + 1) % 4]] for i in range(4)])


def cylindre(u0, u1, v, w, r, n=12):
    """Ballon couché le long de u, à bouts bombés : faces et normales."""
    t = np.arange(n + 1) * 2 * np.pi / n
    c = np.c_[0 * t, np.cos(t), np.sin(t)]
    F, N = [], []
    x = [(u0 - .07, .45 * r, (-.9, .44)), (u0 - .02, .88 * r, (-.6, .8)), (u0 + .04, r, (0., 1.)), (u1 - .04, r, (0., 1.)), (u1 + .02, .88 * r, (.6, .8)), (u1 + .07, .45 * r, (.9, .44))]
    p = [np.array([a, v, w]) + b * c for a, b, _ in x]
    m = [np.c_[np.full(n + 1, q[0]), q[1] * c[:, 1:]] for _, _, q in x]
    for i in range(5):
        for k in range(n):
            F.append([p[i][k], p[i][k + 1], p[i + 1][k + 1], p[i + 1][k]])
            N.append([m[i][k], m[i][k + 1], m[i + 1][k + 1], m[i + 1][k]])
    for q, sens in ((p[0], -1), (p[5], 1)):
        for k in range(1, n - 2, 2):
            f = [q[0], q[k], q[k + 1], q[k + 2]]
            F.append(f if sens > 0 else f[::-1])
            N.append([(sens, 0, 0)] * 4)
    return np.array(F), np.array(N, "f8")


def pencher(F, pente, v0=0., w0=0.):
    """Tourne autour de l'horizontale v = v0, w = w0."""
    c, s = np.cos(pente), np.sin(pente)
    v, w = F[..., 1] - v0, F[..., 2] - w0
    return np.stack([F[..., 0], v0 + v * c - w * s, w0 + v * s + w * c], -1)


def chauffe_eau(terrasse):
    """Deux capteurs sombres et leur ballon en tête, posés sur deux rails ; sur une terrasse, penchés de 17 degrés sur un châssis. 2,1 m sur 2,7 m."""
    r = []
    for u in (-1.03, .02):
        cadre, vitre = vitrage(u, u + 1.01, 0., 2., .07, .15, .035)
        r += [("Bati", ALU, cadre, None), ("Vitre", (4, 5, 10), vitre, None)]
    for u in (-.62, .62):
        r.append(("Bati", INOX, boite(u - .025, u + .025, -.04, 2.62, -.012 if not terrasse else .03, .07), None))
        r.append(("Bati", INOX, boite(u - .03, u + .03, 2.12, 2.56, .07, .17), None))
    F, N = cylindre(-.93, .93, 2.34, .39, .265)
    r.append(("Ballon", None, F, N))
    r.append(("Bati", CUIVRE, barre((1.0, 1.98, .11), (1.0, 2.30, .30), .014), None))
    r.append(("Bati", (22, 22, 23), barre((-1.05, .06, .10), (-1.05, 2.30, .16), .016), None))
    if terrasse:
        a = np.radians(17)
        r = [(m, c, pencher(F, a), None if N is None else pencher(N, a)) for m, c, F, N in r]
        for u in (-.62, .62):
            for v in (.05, 1.2, 2.5):
                r.append(("Bati", INOX, boite(u - .022, u + .022, v * np.cos(a) - .022, v * np.cos(a) + .022, -.02, v * np.sin(a) + .05), None))
            r.append(("Bati", INOX, boite(u - .02, u + .02, -.02, 2.45, -.02, .025), None))
    return r


def panneau(terrasse):
    """Un panneau photovoltaïque de 1,04 m sur 1,72 m, cadre clair, avec son bout de rails."""
    cadre, vitre = vitrage(-.51, .51, .01, 1.71, .075, .115, .025, (.86,))
    r = [("Bati", (120, 122, 123), cadre, None), ("Vitre", (3, 5, 14), vitre, None)]
    r += [("Bati", INOX, boite(-.52, .52, v - .02, v + .02, -.012 if not terrasse else .03, .075), None) for v in (.36, 1.36)]
    if terrasse:
        a = np.radians(12)
        r = [(m, c, pencher(F, a), N) for m, c, F, N in r]
        r += [("Bati", INOX, boite(-.02, .02, v * np.cos(a) - .02, v * np.cos(a) + .02, -.02, v * np.sin(a) + .06), None) for v in (.36, 1.36)]
    return r


def event(_):
    """Sortie de ventilation : un tuyau et son chapeau, dressés, sur une collerette."""
    n, r = 8, []
    t = np.arange(n + 1) * 2 * np.pi / n
    c = np.c_[np.cos(t), np.sin(t)]
    for r0, r1, w0, w1 in ((.13, .06, .004, .03), (.05, .05, 0., .42), (.075, .075, .40, .50), (.075, .01, .50, .53)):
        r.append(("Bati", (96, 97, 95), np.array([[(*c[k] * r0, w0), (*c[k + 1] * r0, w0), (*c[k + 1] * r1, w1), (*c[k] * r1, w1)] for k in range(n)]), None))
    return r


def monter(V, gabarit, O, U, W3, N3, ballon=None):
    """Pose un gabarit en chaque point O, avec ses trois axes."""
    for m, c, F, N in gabarit:
        n, k = len(O), len(F)
        M = np.stack([U, W3, N3], 1)                          # n x 3 axes x 3
        P = (O[:, None, None] + np.einsum("kjc,ncx->nkjx", F, M)).reshape(-1, 4, 3)
        nor = None if N is None else np.einsum("kjc,ncx->nkjx", N, M).reshape(-1, 4, 3)
        if m == "Ballon":
            V.plaques("Bati", P, np.repeat(np.c_[ballon, np.full(n, 255)], k, 0), nor=nor)
        else:
            V.plaques(m, P, (*c, 255), nor=nor)


def axes(g, vers=None):
    """Repère d'un pan de pente g : u horizontal, v vers le haut de la pente ou, sur une terrasse, dans la direction `vers`, w normal au pan."""
    n = np.r_[-g, 1.] / np.sqrt(1 + g @ g)
    v = np.r_[g, 0.] if vers is None else np.r_[vers, 0.]
    v = v - (v @ n) * n
    v /= np.linalg.norm(v)
    return np.cross(v, n), v, n


class Places:
    """Cherche où poser un équipement sur les pans d'un bâtiment, sans toucher un bord ni un autre équipement."""
    def __init__(self, q, genes):
        self.q, self.genes = q, cKDTree(genes[:, :2])
        self.rayons = genes[:, 2]
        k = np.flatnonzero(~q["avancee"][q["pan"]])
        o = k[np.argsort(q["nappe"][q["pan"][k]], kind="stable")]
        n = q["nappe"][q["pan"][o]]
        d = np.r_[0, np.flatnonzero(np.diff(n)) + 1]
        self.tri = {int(n[a]): o[a:b] for a, b in zip(d, np.r_[d[1:], len(o)])}
        self.formes, self.pris = {}, defaultdict(list)

    def forme(self, m, marge):
        if (m, marge) not in self.formes:
            f = shapely.union_all(shapely.polygons(self.q["t"][self.tri[m]][:, [0, 1, 2, 0], :2]), grid_size=.001).buffer(-marge)
            shapely.prepare(f)
            self.formes[m, marge] = f
        return self.formes[m, marge]

    def chercher(self, m, k, vers, du, dv, graine, marge=.35, haut=1.):
        """m : nappe ; k : son plus grand pan ; du, dv : demi-largeur et longueur. Rend l'origine (milieu du bas) et les axes, ou rien."""
        f = self.forme(m, marge)
        if f.is_empty:
            return None
        u, v, n = axes(self.q["g"][k], vers)
        o = self.q["o"][k]
        c = shapely.get_coordinates(f) - o[:2]
        A = np.linalg.inv(np.c_[u[:2], v[:2]])
        b = c @ A.T
        a0, a1 = np.arange(b[:, 0].min() + du, b[:, 0].max() - du + .01, .35), np.arange(b[:, 1].min(), b[:, 1].max() - dv + .01, .35)
        if not len(a0) or not len(a1) or len(a0) * len(a1) > 60000:
            return None
        x, y = (z.ravel() for z in np.meshgrid(a0, a1))
        coins_ = np.stack([np.c_[x + s, y + t] @ np.c_[u[:2], v[:2]].T + o[:2] for s, t in ((-du, 0), (du, 0), (du, dv), (-du, dv))], 1)
        bon = shapely.contains_properly(f, shapely.polygons(coins_[:, [0, 1, 2, 3, 0]]))
        if not bon.any():
            return None
        x, y, coins_ = x[bon], y[bon], coins_[bon]
        r = shapely.polygons(coins_[:, [0, 1, 2, 3, 0]])
        libre = np.ones(len(x), bool)
        for i in self.genes.query_ball_point(coins_.mean((0, 1)), 40.):
            libre &= ~shapely.dwithin(r, shapely.Point(self.genes.data[i]), self.rayons[i])
        for p in self.pris[m]:
            libre &= ~shapely.dwithin(r, p, .3)
        if not libre.any():
            return None
        x, y, r = x[libre], y[libre], r[libre]
        i = int((haut * (y - y.min()) / max(np.ptp(y), 1) * 2 + hasards(np.round(x * 3), graine + 0 * x) * 1.2 - .06 * np.abs(x - x.mean())).argmax())
        self.pris[m].append(r[i])
        p = np.r_[np.c_[u[:2], v[:2]] @ (x[i], y[i]) + o[:2], 0.]
        p[2] = altitude(self.q, k, p)
        return p, u, v, n


def equiper(V, q, g, interdit):
    """Chauffe-eau, panneaux photovoltaïques, sorties de ventilation. Tous déduits : fréquences choisies (voir l'en-tête), places tirées parmi celles qui conviennent."""
    A91 = importlib.import_module("91_trottoirs")
    noms, p, _ = A91.instances("bati")
    k = np.isin(noms, ("antenne", "parabole"))
    t = np.load(TRAVAIL / "toitures.npy")
    P = Places(q, np.concatenate([np.c_[p[k], np.full(k.sum(), .45)], np.c_[t[:, :2], np.hypot(t[:, 3], t[:, 4]) / 2 + .3]]))
    chefs = {}                                               # par bâtiment : ses nappes, avec le plus grand pan de chacune
    o = np.argsort(-q["aire"])
    o = o[~q["avancee"][o] & ~interdit[o] & (q["maison"][o] >= 0)]
    n, premier = np.unique(q["nappe"][o], return_index=True)
    for m, i in zip(n, o[premier]):
        if q["grande"][i] > 7:
            chefs.setdefault(int(q["maison"][i]), []).append((int(m), int(i)))
    pose = defaultdict(list)
    for b, l in chefs.items():
        genre, aire = g.facade.iloc[b], sum(q["grande"][i] for _, i in l)
        if genre == "abri" or aire < 35:
            continue
        h = lambda n: float(hasards(b * 1.37, n * 7.1))
        pans = []
        for m, i in l:
            gr = q["g"][i]
            s = np.hypot(*gr)
            if s > .75:
                continue
            if s < TERRASSE:                                    # terrasse : aligné sur le bâtiment, tourné vers le nord
                f = shapely.get_coordinates(shapely.minimum_rotated_rectangle(P.forme(m, .01))) if not P.forme(m, .01).is_empty else np.zeros((0, 2))
                if len(f) < 5:
                    continue
                d = f[1] - f[0]
                d = d / max(np.hypot(*d), 1e-6)
                c = [d, -d, np.r_[-d[1], d[0]], np.r_[d[1], -d[0]]]
                pans.append((1.0 + .3 * min(q["grande"][i], 100) / 100, m, i, min(c, key=lambda x: x[1])))
            else:
                pans.append((-gr[1] / s + .5 * min(q["grande"][i], 60) / 60 + .5 * h(m % 97), m, i, None))
        pans.sort(key=lambda x: -x[0])
        # Panneaux photovoltaïques, d'abord : ils prennent le grand pan
        if h(1) < {"maison": .12, "immeuble": .12, "atelier": .12}[genre]:
            rangs = [(c, r) for c in range(10, 2, -1) for r in (3, 2, 1) if c * r <= (24 if genre == "maison" else 40)]
            rangs.sort(key=lambda x: -x[0] * x[1] + 6 * h(x[0] * 3 + x[1]))
            for _, m, i, vers in pans[:2]:
                x = next((y for c, r in rangs[:14] if (y := (P.chercher(m, i, vers, c * .52, r * 1.72 + (0 if vers is None else .5 * (r - 1)), b, .4, .6), c, r))[0]), None)
                if x:
                    (p, u, v, n), c, r = x
                    pas = 1.72 if vers is None else 2.2
                    for a in range(c):
                        for e in range(r):
                            pose["panneau", vers is not None].append((p + u * (a - (c - 1) / 2) * 1.04 + v * e * pas, u, v, n, b))
                    V.compte["toits_a_panneaux"] += 1
                    break
        part = {"maison": .55, "immeuble": .45, "atelier": .08}[genre]
        if h(2) < part:
            nb = 1 if genre != "immeuble" or aire < 120 else 2 + int(h(3) * 5)
            fait = False
            while nb and not fait:
                for _, m, i, vers in pans[:3]:
                    x = P.chercher(m, i, vers, nb * 1.15 - .05, 2.72, b + 1)
                    if x:
                        p, u, v, n = x
                        for a in range(nb):
                            pose["chauffe_eau", vers is not None].append((p + u * (a - (nb - 1) / 2) * 2.3, u, v, n, b))
                        fait = True
                        break
                nb -= 1
            V.compte["chauffe_eau_sans_place"] += not fait
        if genre == "maison" and h(4) < .35:
            for _, m, i, vers in pans[::-1][:2]:
                x = P.chercher(m, i, vers, .15, .3, b + 2, .45, .5)
                if x:
                    p, u, v, n = x
                    pose["event", False].append((p + v * .15, *axes(np.zeros(2), (0., 1.)), b))
                    break
    for (nom, terrasse), l in sorted(pose.items()):
        O, U, W3, N3 = (np.array([x[k] for x in l]) for k in range(4))
        b = np.array([x[4] for x in l])
        h = hasards(b, 5 + 0 * b)
        ballon = np.array([(150, 150, 146), INOX, (118, 117, 112), (30, 44, 66)])[np.searchsorted([.55, .82, .95], h)]
        monter(V, {"panneau": panneau, "chauffe_eau": chauffe_eau, "event": event}[nom](terrasse), O, U, W3, N3, ballon)
        V.compte[nom + ("_sur_terrasse" if terrasse else "")] = len(l)
    return P, pose


def translucides(V, q, g, interdit, P):
    """Plaques translucides des hangars : une rangée dans le pan, chacune prenant exactement la place d'une tôle de ue/sol.py."""
    o = np.argsort(-q["aire"])
    o = o[~q["avancee"][o] & ~interdit[o] & (q["maison"][o] >= 0)]
    n, premier = np.unique(q["nappe"][o], return_index=True)
    F, C, UV = [], [], []
    for m, i in zip(n, o[premier]):
        b = q["maison"][i]
        s = np.hypot(*q["g"][i])
        if g.facade.iloc[b] != "atelier" or q["grande"][i] < 90 or not TERRASSE < s < .6 or hasards(b * 1.37, 63.9) > .5:
            continue
        T = q["coul"][i, 1] / 255.
        kx, ky, kz = ((T * a + c) % 1 for a, c in ((97.31, .13), (61.73, .71), (211.9, .37)))
        if kx >= .86:
            continue
        large = .76 if kx < .40 else 4 * (.25 if kz < .6 else 1 / 3)
        panne = (82 + (125 - 82) * kz) / 100
        u, v, _ = axes(q["g"][i])
        f = P.forme(int(m), .25)
        if f.is_empty:
            continue
        c = np.c_[shapely.get_coordinates(f), np.zeros(len(shapely.get_coordinates(f)))]
        c[:, 2] = altitude(q, np.full(len(c), i), c)
        c = q["uv0"][i] + np.c_[(c - q["o"][i]) @ u, (c - q["o"][i]) @ v]
        bas, long = (np.floor((c[:, 1].min() + .42 * np.ptp(c[:, 1])) / panne) + .5) * panne, 2 * panne + .1
        pas = 4 + int(hasards(b * 1.37, 71.) * 3)
        for a in np.arange(np.ceil(c[:, 0].min() / large) + 2, c[:, 0].max() / large - 1, pas):
            w = np.array([(a * large, bas), ((a + 1) * large, bas), ((a + 1) * large, bas + long), (a * large, bas + long)])
            p = q["o"][i] + (w[:, :1] - q["uv0"][i, 0]) * u + (w[:, 1:] - q["uv0"][i, 1]) * v
            if f.covers(shapely.Polygon(p[:, :2])) and not any(shapely.intersects(x, shapely.Polygon(p[:, :2])) for x in P.pris[int(m)]):
                F.append(p + axes(q["g"][i])[2] * .016)
                UV.append(w)
                C.append((*q["coul"][i, :2], CLAIRE, q["coul"][i, 3]))
    if F:
        V.plaques("Toit", np.array(F), np.array(C), np.array(UV))
    V.compte["plaques_translucides"] = len(F)


def soudures(V, q, g, interdit, P):
    """Lés d'étanchéité des terrasses : un cordon tous les mètres, dans la longueur du bâtiment."""
    o = np.argsort(-q["aire"])
    o = o[~q["avancee"][o] & ~interdit[o] & (q["maison"][o] >= 0) & (np.hypot(*q["g"][o].T) < TERRASSE)]
    n, premier = np.unique(q["nappe"][o], return_index=True)
    F, C = [], []
    for m, i in zip(n, o[premier]):
        if q["grande"][i] < 15:
            continue
        f = P.forme(int(m), .16)
        c = shapely.get_coordinates(shapely.minimum_rotated_rectangle(f))
        if f.is_empty or len(c) < 5:
            continue
        a, b = c[1] - c[0], c[2] - c[1]
        a, b, la, lb = (a, b, *np.hypot(*np.c_[a, b])) if np.hypot(*a) > np.hypot(*b) else (b, -a, *np.hypot(*np.c_[b, a]))
        if lb < 1.2:
            continue
        a, d = a / la, c[:4].mean(0)
        b = np.array([-a[1], a[0]])                           # à gauche de a : le cordon regarde le ciel
        y = np.arange(-lb / 2 + .5 + .5 * hasards(m, 17.3), lb / 2 - .3, 1.)
        l = shapely.get_parts(shapely.intersection(f, shapely.linestrings(np.stack([d + y[:, None] * b - a * la, d + y[:, None] * b + a * la], 1))))
        l = l[(shapely.get_type_id(l) == 1) & (shapely.length(l) > .6)]
        if not len(l):
            continue
        x = shapely.get_coordinates(l).reshape(-1, 2, 2)
        k = ((x[:, 1] - x[:, 0]) @ a) < 0
        x[k] = x[k][:, ::-1]
        p = np.stack([x[:, 0] - b * .035, x[:, 1] - b * .035, x[:, 1] + b * .035, x[:, 0] + b * .035], 1)
        F.append(np.concatenate([p, altitude(q, np.full(len(p), i)[:, None], p)[..., None] + .005], -1))
        C.append(np.tile((*q["coul"][i, :2], SOUDURE, q["coul"][i, 3]), (len(p), 1)))
    F, C = np.concatenate(F), np.concatenate(C)
    V.plaques("Toit", F, C)
    V.compte["soudures_m"] = float(np.linalg.norm(F[:, 1] - F[:, 0], axis=1).sum())


def controler(q):
    """Relit les tuiles écrites : écart de chaque sommet au toit, et distance hors du toit."""
    P = []
    for t in [t for n in ("couverture", "murets") for t in json.loads((PRODUITS / "gltf" / f"habillage_{n}.json").read_text(encoding="utf-8"))["tuiles"]]:
        x = V87.lire(PRODUITS / "gltf" / t["fichier"])
        for nom, y in x.items():
            c = y["COLOR_0"]
            P.append(np.c_[y["POSITION"] + (t["est"], t["nord"], 0.), np.full(len(c), nom == "Toit"), c[:, 2] == PLI])
    P = np.concatenate(P)
    s = P[:: max(len(P) // 400000, 1)]
    arbre = shapely.STRtree(shapely.polygons(q["t"][:, [0, 1, 2, 0], :2]))
    # Deux toits se superposent au bord d'une avancée : c'est au plus proche en hauteur, à 13 cm à la ronde (un coin d'onglet déborde de 12), que la pièce doit toucher
    i, j = arbre.query(shapely.points(s[:, :2]), predicate="dwithin", distance=.13)
    dz, pres = np.abs(s[i, 2] - altitude(q, q["pan"][j], s[i])), np.full(len(s), 99.)
    np.minimum.at(pres, i, dz)
    i, loin = arbre.query_nearest(shapely.points(s[:, :2]), return_distance=True, all_matches=False)
    loin = loin[np.argsort(i[0])]
    k = s[:, 3] > 0
    c = lambda x: np.percentile(x, [50, 95, 99.9, 100]).round(3).tolist()
    return {"sommets_controles": len(s), "toles_pliees": {"ecart_au_toit_m_centiles_50_95_99.9_100": c(pres[k]), "hors_du_toit_m": c(loin[k])},
            "equipements_et_murets": {"ecart_au_toit_m_centiles_50_95_99.9_100": c(pres[~k]), "hors_du_toit_m": c(loin[~k])}}


def main():
    g = gpd.read_file(PRODUITS / "batiments.gpkg")
    B, T31 = importlib.import_module("33_batiments"), importlib.import_module("31_toits")
    q = lire_pans(g)
    e = aretes(q)
    nappes(q, e)
    # Ni monument dessiné à la main, ni cuve, ni éclat de toit
    hors = np.r_[g.id_bati.isin(B.MODELES).values | np.array([T31.rondeur(p) > .93 and len(p.exterior.coords) > 15 for p in g.geometry]), True]
    interdit = hors[q["maison"]] | (q["grande"] < 3)
    b = bords(q, e, g, interdit)
    # Murets : partout sur les immeubles et les ateliers ; sur une maison, un simple relevé
    genre = np.array([*g.facade, ""], object)[b["bati"]]
    terrasse = (b["fait"] == MURET) & np.isin(genre, ("immeuble", "atelier", "maison")) & (q["grande"][b["pan"]] > 25)
    au_laser = np.r_[(g.source_hauteur == "lidar_2015").values, False][b["bati"]]
    terrasse &= au_laser | (genre == "immeuble")
    reste = restes(q)
    mesure, visible = acroteres(q, b, terrasse & au_laser, reste)
    muret, vus, montre = np.zeros((len(b["L"]), 2)), 0, np.zeros(len(b["L"]), bool)
    muret[terrasse, 0] = .10 + .06 * hasards(b["bati"][terrasse], 9 + 0 * b["bati"][terrasse])
    for m, (h, part, n) in mesure.items():
        if part > .6 and n >= 8:
            k = terrasse & (b["nappe"] == m)
            muret[k, 0], montre[k] = np.clip(h, .25, 1.4), visible[k]    # un côté que le laser ne montre pas suit les autres, et compte comme déduit
            muret[k & (b["fond"] > .2), 1] = b["fond"][k & (b["fond"] > .2)]
            vus += 1
    V, M = Pose(), Pose()
    V.compte["terrasses_a_muret_mesure"], V.compte["terrasses_a_releve_deduit"] = vus, len(np.unique(b["nappe"][terrasse])) - vus
    P = np.r_[peintures(g), [[150, 148, 142]]][b["bati"]]
    pliages(V, M, q, b, muret, montre, P)
    P, pose = equiper(V, q, g, interdit)
    translucides(V, q, g, interdit, P)
    soudures(V, q, g, interdit, P)
    tas, mesures = R.Tas("couverture"), R.Tas("murets")
    V.ecrire(tas)
    M.ecrire(mesures)
    bilan = {k: round(v) for k, v in sorted(V.compte.items())} | {"triangles": int(tas.ecrire()), "triangles_murets_mesures": int(mesures.ecrire())} | controler(q)
    (RAPPORTS / "couverture.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(bilan, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
