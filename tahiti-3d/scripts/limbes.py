"""Limbes : contour, pli et nervures des feuilles, pour 75_arbres_tahiti.py et 94_jardin.py. Se lance seul pour regarder les gabarits : python scripts/limbes.py

Une feuille est une forme opaque : son contour suit une courbe à moins de 0,8 mm près quand on peut la frôler, à 2,2 mm près plus haut dans l'arbre.
Le relief fin (nervures, cloques, taches) est une image par espèce, dessinée ici. Aucune photo.
Formes, nombre de nervures et de lobes : botanique courante, de mémoire, non mesurés. La taille des feuilles vient de REEL (75).
"""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.spatial import cKDTree

FIN, MOYEN, LEGER = (.0008, .22), (.0022, .36), (.0055, .50)          # écart au contour en m, puis plus long pas le long de la feuille
IMAGE = 512, 1024                                # largeur et longueur de l'image d'un limbe


# ---------------------------------------------------------------- contours
def courbe(points, n=240):
    """Courbe lisse par ces points, sans dépassement (paramètre centripète)."""
    p = np.asarray(points, "f8")
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** .5)]
    return CubicSpline(s, p, bc_type="natural")(np.linspace(0, s[-1], n))


def alleger(p, ecart, pas):
    """Douglas-Peucker, sans laisser un segment plus long que `pas`. p : n x 2, en m."""
    garde = np.zeros(len(p), bool)
    garde[[0, -1]] = True
    pile = [(0, len(p) - 1)]
    while pile:
        i, j = pile.pop()
        if j <= i + 1:
            continue
        d = p[j] - p[i]
        q = p[i + 1:j] - p[i]
        l = np.hypot(*d)
        e = np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]) / l if l > 1e-9 else np.hypot(*q.T)
        k = int(e.argmax())
        if e[k] > ecart:
            k += i + 1
        elif l > pas:
            k = (i + j) // 2
        else:
            continue
        garde[k] = True
        pile += [(i, k), (k, j)]
    return p[garde]


def bande(A, B, ia, ib):
    """Triangles entre deux lignes parcourues dans le même sens : on avance du côté qui donne la diagonale la plus courte. ia, ib : rangs des sommets."""
    T, i, j = [], 0, 0
    while i < len(A) - 1 or j < len(B) - 1:
        da = np.hypot(*(A[i + 1] - B[j])) if i < len(A) - 1 else np.inf
        db = np.hypot(*(B[j + 1] - A[i])) if j < len(B) - 1 else np.inf
        if da < db:
            T.append((ia[i], ib[j], ia[i + 1]))
            i += 1
        else:
            T.append((ia[i], ib[j], ib[j + 1]))
            j += 1
    return [t for t in T if len(set(t)) == 3]


def dents(c, nombre, creux, al, debut=.24, fin=.95):
    """Dents de scie tournées vers la pointe, le long d'un demi-contour (en m)."""
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    s /= s[-1]
    t = np.interp(s, np.r_[0, np.linspace(debut, fin, nombre + 1) + np.r_[0, al.normal(0, .2, nombre - 1), 0] * (fin - debut) / nombre, 1], np.r_[0, np.arange(nombre + 1), nombre])
    scie = np.where((s > debut) & (s < fin), (t % 1) ** 1.3 * al.uniform(.5, 1.2, nombre)[np.minimum(t.astype(int), nombre - 1)], 0)
    n = np.gradient(c, axis=0)
    n = np.stack([n[:, 1], -n[:, 0]], 1) / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    return c + n * (scie * creux * np.minimum(1, 3 * np.sin(np.pi * np.clip((s - debut) / (fin - debut), 0, 1))))[:, None]


def mordre(c, z, r):
    """Une chenille a mangé le bord : un arc rentré autour du point de hauteur z. c : demi-contour en m, x positif ; r : rayon."""
    k = int(np.abs(c[:, 1] - z).argmin())
    o = c[k]
    d = c - o
    l = np.hypot(*d.T)
    f = l < r
    if not f.any() or k < 8 or k > len(c) - 8:
        return c
    c = c.copy()
    dedans = np.array([-1., 0.])
    c[f] = c[f] + dedans * (np.sqrt(np.maximum(r * r - l[f] ** 2, 0)) * .9)[:, None]
    return c


def simple(taille, points, *, pli=.24, onde=(.05, 1.3), base=0., queue=0., scie=None, rangs=6, arque=0., graine=0, mors=0., niveau=FIN):
    """Feuille entière. points : demi-contour (x, z) de l'attache à la pointe, x de 0 à .5. pli : gouttière ; onde : (hauteur, nombre) des ondulations du bord."""
    al = np.random.default_rng(graine)
    W, L = taille
    V, T = [], []
    zm = np.linspace(base, 1, max(3, rangs if niveau is FIN else rangs - 2))[1:-1]
    milieu = np.r_[[[0, base]], np.c_[0 * zm, zm], [[0, 1]]] * [W, L]
    V += [list(p) for p in milieu]
    im = list(range(len(V)))
    phase = al.uniform(0, 6.28, 2)
    for i, cote in enumerate((-1, 1)):
        p = np.array(points, "f8")
        p[1:-1, 0] *= 1 + al.normal(0, .025, len(p) - 2) + cote * al.normal(0, .035)
        c = courbe(p * [W, L])
        if scie and niveau is FIN:
            c = dents(c, *scie, al)
        if mors and i == 0:
            c = mordre(c, L * al.uniform(.3, .75), mors)
        c = alleger(c, niveau[0], niveau[1] * L)
        ic = [im[0]] + list(range(len(V), len(V) + len(c) - 2)) + [im[-1]]
        V += [[cote * x, z] for x, z in c[1:-1]]
        t = bande(milieu, np.c_[c[:, 0], c[:, 1]], im, ic)
        T += [(a, d, b) for a, b, d in t] if cote > 0 else t
    P = np.array(V) / [W, L]
    x, z = P.T
    b = np.minimum(np.abs(x) / .5, 1)
    cote = np.where(x < 0, 0, 1)
    y = pli * np.abs(x) + onde[0] * np.sin(2 * np.pi * onde[1] * z + phase[cote]) * b ** 2 * np.sin(np.pi * np.clip(z, 0, 1)) ** .5 - arque * z ** 2
    S = np.c_[x, y, z, x + .5, z]
    if queue:                                    # pétiole : deux faces étroites
        k, e = len(S), .0016 / W
        S = np.r_[S, [[-e, 0, base, .5, base], [e, 0, base, .5, base], [-e, .02, base - queue, .5, base], [e, .02, base - queue, .5, base]]]
        T += [(k, k + 1, k + 3), (k, k + 3, k + 2)]
    return S, orienter(S, T)


def orienter(S, T):
    """Tous les triangles regardent le dessus de la feuille (y positif), comme les gabarits de 75."""
    T = np.array(T)
    a, b, c = (S[T[:, i]][:, [0, 2]] for i in range(3))
    s = (b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]
    T = T[np.abs(s) > 1e-9]
    s = s[np.abs(s) > 1e-9]
    return np.where(s[:, None] > 0, T[:, ::-1], T)


# Nervures des lobes de l'uru : naissance sur la nervure du milieu, direction (de la pointe vers le côté, en degrés), longueur et demi-largeur en parts de la longueur
LOBES_URU = [(.09, 74, .31, .068), (.25, 69, .45, .078), (.42, 61, .48, .078), (.58, 50, .34, .064)]


def nervure_lobe(lobe, W, L, t, allonge=1.):
    """Point d'une nervure de lobe (en m), courbée vers la pointe. t de 0 à 1."""
    r, angle, long, _ = lobe
    t = np.asarray(t, "f8")
    a = np.radians(angle) * (1 - .22 * t)
    return np.stack([np.sin(a) * long * L * allonge * t, r * L + np.cos(a) * long * L * allonge * t], -1)


def lobee(taille, *, graine=0, niveau=FIN, mors=0.):
    """Uru : quatre paires de lobes arrondis à pointe courte, sinus étroits et ronds, un grand lobe au bout. Chaque lobe est plié sur sa nervure, creusée dans le limbe."""
    al = np.random.default_rng(graine)
    W, L = taille
    V, T = [], []
    r = np.array([l[0] for l in LOBES_URU])
    milieu = np.r_[[[0, 0]], np.c_[0 * r, r * L], [[0, .76 * L], [0, L]]]
    V += [list(p) for p in milieu]
    fines = [.36, .70] if niveau is FIN else [.5]
    for cote in (-1, 1):
        lobes = [(a, b + al.normal(0, 1.5), l * (1 + al.normal(0, .05)), d * (1 + al.normal(0, .05))) for a, b, l, d in LOBES_URU]
        axes = [nervure_lobe(l, W, L, np.linspace(0, 1, 41)) for l in lobes]
        n = [np.stack([np.gradient(x[:, 1]), -np.gradient(x[:, 0])], 1) for x in axes]        # vers le bas de la feuille
        n = [x / np.linalg.norm(x, axis=1)[:, None] for x in n]
        au = lambda k, t, s: axes[k][int(round(t * 40))] + n[k][int(round(t * 40))] * s * lobes[k][3] * L
        # contour : bas du lobe, pointe arrondie, haut du lobe, sinus
        C, bornes = [[0, 0], [.006, .012 * L]], []
        for k in range(len(lobes)):
            C += [au(k, .30, 1.1)] if k == 0 else []
            C += [au(k, t, s) for t, s in (((.52, 1.06),) if k else ((.55, 1.08),))]
            C += [au(k, .74, .86), au(k, .90, .46)]
            bornes.append(len(C))
            C += [au(k, 1., 0), au(k, .92, -.40), au(k, .78, -.78), au(k, .60, -.98)]
            bas = au(k, .44, -.80)
            haut = au(k + 1, .40, .86) if k + 1 < len(lobes) else np.array([.115 * W, .775 * L])
            fond = np.array([.44, .42, .40, .44])[k] * (1 + al.normal(0, .06))
            s = .5 * (nervure_lobe(lobes[k], W, L, fond) + (nervure_lobe(lobes[k + 1], W, L, fond * .86) if k + 1 < len(lobes) else np.array([.035 * W, .75 * L])))
            C.append(s + .55 * (bas - s))
            bornes.append(len(C))
            C += [s, s + .55 * (haut - s)]
        C += [[.170 * W, .825 * L], [.165 * W, .875 * L], [.105 * W, .940 * L], [.038 * W, .983 * L], [0, L]]
        C = np.array(C)
        # la courbe passe par les bornes (pointes et sinus) : on la coupe là, chaque morceau garde ses propres points
        pas = np.linalg.norm(np.diff(C, axis=0), axis=1) ** .5
        q = np.r_[0, np.cumsum(pas)]
        f = CubicSpline(q, C, bc_type="natural")
        coupes = [0, *bornes, len(C) - 1]
        morceaux = [alleger(f(np.linspace(q[a], q[b], 60)), niveau[0], .09 * L) for a, b in zip(coupes[:-1], coupes[1:])]
        if mors and cote < 0:
            k = 2 * int(al.integers(1, 3))
            morceaux[k] = alleger(mordre(f(np.linspace(q[coupes[k]], q[coupes[k + 1]], 60)), morceaux[k][len(morceaux[k]) // 2][1], mors), niveau[0], .09 * L)

        def poser(pts):
            i = [len(V) + i for i in range(len(pts))]
            V.extend([cote * x, z] for x, z in pts)
            return i

        t_, suivant = [], 0
        for k in range(len(lobes)):
            veine = nervure_lobe(lobes[k], W, L, fines)
            veine[-1] = axes[k][int(round(fines[-1] * 40))]
            iv = [1 + k] + poser(veine)
            av = np.r_[[milieu[1 + k]], veine]
            bas, haut = morceaux[2 * k], morceaux[2 * k + 1]
            pointe = poser(bas[-1:])
            ib = [suivant] + poser(bas[1:-1]) + pointe
            fond = poser(haut[-1:])
            ih = pointe + poser(haut[1:-1]) + fond
            axe, ia = np.r_[av, bas[-1:]], iv + pointe
            if k == 0:                             # du pétiole au premier lobe, l'axe commence à l'attache
                axe, ia = np.r_[milieu[:1], axe], [0] + ia
            t_ += bande(axe, bas, ia, ib)
            t_ += bande(np.r_[av, bas[-1:]], haut[::-1], iv + pointe, ih[::-1])
            t_.append((1 + k, fond[0], 2 + k))
            suivant = fond[0]
        n0 = 1 + len(lobes)                        # le lobe du bout, plié sur la nervure du milieu
        bout = morceaux[-1]
        ib = [suivant] + poser(bout[1:-1]) + [n0 + 1]
        T += t_ + bande(milieu[n0:], bout, [n0, n0 + 1], ib)
    P = np.array(V)
    # relevé : gouttière générale, chaque lobe creusé sur sa nervure, pointes des lobes qui retombent
    q = np.concatenate([nervure_lobe(l, W, L, np.linspace(0, 1, 60)) for l in LOBES_URU] + [np.c_[np.zeros(80), np.linspace(0, L, 80)]])
    d, _ = cKDTree(q).query(np.c_[np.abs(P[:, 0]), P[:, 1]])
    ax = np.abs(P[:, 0])
    bosse = al.normal(0, .10, len(P)) * d
    y = .16 * ax + .55 * d + bosse - .55 * ax ** 2 / (W * .5) * al.uniform(.5, 1.)
    x, z = P[:, 0] / W, P[:, 1] / L
    S = np.c_[x, y / W, z, x + .5, z]
    return S, orienter(S, T)


def composee(paires, points, taille, *, niveau=FIN, graine=0, foliole=(.052, .110)):
    """Feuille pennée du tulipier : des folioles à contour courbe le long d'un axe, et une au bout. u, v : la place dans la foliole. Mêmes places que `pennee` (75)."""
    al = np.random.default_rng(graine)
    W, L = taille
    V, T = [], []
    e = .0016
    S = np.array([[-e / W, 0, 0, .5, 0], [e / W, 0, 0, .5, 0], [0, .01, .80, .5, .02]])         # le rachis
    V.append(S)
    T.append(np.array([(0, 2, 1)]))
    k = 3
    for z, c in [(.12 + .62 * i / (paires - 1), c) for i in range(paires) for c in (-1, 1)] + [(.76, 0)]:
        s, t = simple(foliole, points, pli=.30, onde=(.05, 1.2), rangs=4 if niveau is FIN else 3, graine=graine * 100 + k, niveau=niveau)
        a = np.array([.46 * c * W, 0, .10 * L]) if c else np.array([0, 0, .24 * L])
        d = a / np.linalg.norm(a)
        l = np.cross([0., 1., 0.], d)
        P = np.array([0, 0, z * L]) + s[:, 2:3] * a + s[:, :1] * foliole[0] * l
        P[:, 1] += s[:, 1] * foliole[0] - .10 * np.linalg.norm(a) * s[:, 2] ** 2 * al.uniform(.2, 1.6)
        q = np.c_[P[:, 0] / W, P[:, 1] / W, P[:, 2] / L, s[:, 3:]]
        V.append(q)
        T.append(orienter(q, t) + k)
        k += len(q)
    return np.concatenate(V), np.concatenate(T)


def plume(paires, avance=.10, large=.80):
    """Flamboyant de près : les mêmes pennes que `plume` (75), à bords presque parallèles et bout rond."""
    z = np.linspace(.10, .95, paires)
    l = .5 * np.sin(np.pi * np.clip(.16 + .74 * z, 0, 1)) ** .7
    demi = large * (z[1] - z[0]) / 2
    V, T = [[-.012, 0, 0, .5, 0], [.012, 0, 0, .5, 0], [0, .02, 1, .5, 1]], [(0, 1, 2)]
    for q, x in zip(z, l):
        for c in (-1, 1):
            k = len(V)
            axe = lambda t: np.array([c * x * t, .05 * np.sin(np.pi * .5 * t) - .03 * t * t, q + avance * (t - .16 * np.sin(np.pi * t))])
            V.append([*axe(0), .5, 0])
            for t, b in ((.16, .80), (.55, 1.), (.88, .66)):
                V += [[*(axe(t) - [0, .012, demi * b]), .5 - .5 * b, t], [*(axe(t) + [0, -.012, demi * b]), .5 + .5 * b, t]]
            V.append([*np.minimum(axe(1), [1, 1, 1]), .5, 1])
            T += [(k, k + 1, k + 2), (k + 1, k + 3, k + 4), (k + 1, k + 4, k + 2), (k + 3, k + 5, k + 6), (k + 3, k + 6, k + 4), (k + 5, k + 7, k + 6)]
    V = np.array(V, "f8")
    return V, orienter(V, T)


def petales(n=5, large=.27, coupe=.24, graine=0, rayon=.5, chevauche=.05, pointe=0., bord=.035):
    """Fleur ouverte : n pétales en cuiller, au bord froissé, chacun passant sur le suivant. L'axe est le relevé, le coeur à mi-longueur (75, `hibiscus`)."""
    al = np.random.default_rng(graine)
    r = np.array([.03, .16, .30, .41, .48])
    demi = np.array([.10, .50, .90, 1., .70]) * large
    u = np.linspace(-1, 1, 5)
    V, T = [], []
    for k in range(n):
        a = k * 2 * np.pi / n + al.normal(0, .06)
        p = al.uniform(0, 6.28)
        g = []
        for i, (q, d) in enumerate(zip(r, demi)):
            rr = q * (1 - (.07 if i == 3 else .13) * u ** 2 * (i > 2)) * rayon / .5 + (pointe * (1 - np.abs(u)) * .05 if i == 4 else 0)
            h = coupe * (q / .5) ** .75 * (1 + .20 * u ** 2) + chevauche * u * (q / .5) + bord * np.sin(3.1 * u + p + i) * (q / .48) ** 3
            g.append(np.stack([rr * np.cos(a) - u * d * np.sin(a), h, .5 + rr * np.sin(a) + u * d * np.cos(a)], -1))
        g = np.array(g).reshape(-1, 3)
        k0 = len(V)
        V += g.tolist()
        T += [t for i in range(4) for j in range(4) for t in ((k0 + 5 * i + j, k0 + 5 * i + j + 1, k0 + 5 * i + 6 + j), (k0 + 5 * i + j, k0 + 5 * i + 6 + j, k0 + 5 * i + 5 + j))]
    V = np.array(V)
    return np.c_[V, V[:, 0] + .5, V[:, 2]], orienter(V, T)


def colonne():
    """Le pistil de l'hibiscus et ses étamines : un tube fin, puis des grains tout autour."""
    a = np.arange(5) * 2 * np.pi / 5
    y, r = np.array([.02, .30, .50, .55]), np.array([.016, .012, .012, .020])
    V = [[q * np.cos(t), h, .5 + q * np.sin(t)] for h, q in zip(y, r) for t in a] + [[0, .575, .5]]
    T = [t for i in range(3) for j in range(5) for t in ((5 * i + j, 5 * i + 5 + j, 5 * i + (j + 1) % 5), (5 * i + (j + 1) % 5, 5 * i + 5 + j, 5 * i + 5 + (j + 1) % 5))]
    T += [(15 + j, 20, 15 + (j + 1) % 5) for j in range(5)]
    for k in range(14):
        h, t = .30 + .19 * k / 13, k * 2.4
        c, e = np.array([.040 * np.cos(t), h + .012, .5 + .040 * np.sin(t)]), .011
        o = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]) * e
        n = len(V)
        V += (c + o).tolist()
        T += [(n + i, n + j, n + l) for i, j, l in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5))]
    V = np.array(V)
    return np.c_[V, V[:, 0] + .5, V[:, 2]], np.array(T)


# ---------------------------------------------------------------- espèces
# Demi-contours, de l'attache à la pointe : (x, z), x de 0 à .5
C_MANGUIER = [(0, 0), (.10, .035), (.28, .14), (.44, .32), (.50, .52), (.43, .72), (.25, .88), (.09, .96), (0, 1)]
C_GOYAVIER = [(0, 0), (.16, .02), (.36, .12), (.48, .32), (.50, .54), (.42, .77), (.25, .92), (.09, .985), (0, 1)]
C_JAMBOSIER = [(0, 0), (.14, .05), (.36, .20), (.50, .40), (.45, .60), (.27, .79), (.11, .92), (.03, .975), (0, 1)]
C_CROTON = [(0, 0), (.12, .03), (.33, .14), (.47, .36), (.49, .62), (.42, .82), (.24, .95), (.08, .992), (0, 1)]
C_MAPE = [(0, .015), (.17, 0), (.36, .08), (.48, .28), (.50, .52), (.43, .74), (.27, .89), (.10, .965), (0, 1)]
C_TIARE = [(0, 0), (.08, .05), (.24, .19), (.42, .40), (.50, .60), (.43, .79), (.25, .925), (.08, .985), (0, 1)]
C_BADAMIER = [(0, 0), (.09, .02), (.16, .12), (.31, .35), (.46, .58), (.50, .74), (.42, .89), (.22, .975), (.06, .985), (0, 1)]
C_PURAU = [(0, .11), (.10, .045), (.25, .0), (.41, .06), (.50, .22), (.485, .40), (.38, .60), (.21, .78), (.075, .91), (.02, .97), (0, 1)]
C_BOUGAINVILLIER = [(0, .11), (.12, .085), (.32, .10), (.47, .22), (.50, .38), (.41, .57), (.24, .76), (.09, .91), (.02, .975), (0, 1)]
C_HIBISCUS = [(0, 0), (.20, .01), (.39, .10), (.49, .27), (.47, .46), (.34, .67), (.17, .86), (.05, .97), (0, 1)]
C_FOLIOLE = [(0, 0), (.18, .03), (.40, .18), (.50, .40), (.45, .62), (.27, .82), (.09, .94), (0, 1)]
C_AUTI = [(0, 0), (.09, .06), (.11, .12), (.36, .34), (.47, .52), (.44, .68), (.27, .85), (.09, .96), (0, 1)]
C_BRACTEE = [(0, .02), (.17, .01), (.38, .13), (.49, .34), (.45, .58), (.27, .80), (.09, .94), (0, 1)]


def niveaux(f, *a, varie=3, mors=0., **k):
    """Gabarits d'une forme : trois feuilles différentes de près, dont une rongée, et deux plus sobres pour le haut des arbres."""
    return {"fin": [f(*a, graine=i + 1, niveau=FIN, **k, **({"mors": mors} if i == varie - 1 and mors else {})) for i in range(varie)],
            "moyen": [f(*a, graine=i + 1, niveau=MOYEN, **k) for i in range(2)]}


def gabarits(reel):
    """forme : gabarits de près. reel : tailles des feuilles de 75."""
    bractee = [simple((.040, .036), C_BRACTEE, pli=.22, onde=(.10, 1.5), rangs=3, graine=i + 1, niveau=MOYEN) for i in range(2)]
    return {
        "uru": niveaux(lobee, reel["uru"][::-1], mors=.016) | {"haut": [lobee(reel["uru"][::-1], graine=3, niveau=LEGER)]},          # ses lobes se lisent encore à 10 m
        "manguier": niveaux(simple, reel["manguier"][::-1], C_MANGUIER, pli=.26, onde=(.10, 1.7), mors=.007),
        "goyavier": niveaux(simple, reel["goyavier"][::-1], C_GOYAVIER, pli=.28, onde=(.06, 1.4), rangs=5, mors=.007),
        "jambosier": niveaux(simple, reel["jambosier"][::-1], C_JAMBOSIER, pli=.24, onde=(.10, 1.6), rangs=5),
        "croton": niveaux(simple, (.052, .17), C_CROTON, pli=.24, onde=(.16, 2.1), rangs=6),
        "mape": niveaux(simple, reel["mape"][::-1], C_MAPE, pli=.22, onde=(.07, 1.8), mors=.010),
        "tiare": niveaux(simple, (.055, .115), C_TIARE, pli=.24, onde=(.05, 1.3), rangs=5),
        "badamier": niveaux(simple, reel["badamier"][::-1], C_BADAMIER, pli=.20, onde=(.06, 1.6), mors=.010),
        "purau": niveaux(simple, reel["purau"][::-1], C_PURAU, pli=.17, onde=(.06, 1.5), base=.11, queue=.40, rangs=5, mors=.010),
        "bougainvillier": niveaux(simple, (.05, .075), C_BOUGAINVILLIER, pli=.24, onde=(.07, 1.2), base=.11, queue=.30, rangs=4),
        "hibiscus_f": niveaux(simple, reel["hibiscus"][::-1], C_HIBISCUS, pli=.22, onde=(.06, 1.4), rangs=5, scie=(8, .0021), mors=.007),
        "tulipier": {"fin": [composee(5, C_FOLIOLE, reel["tulipier"][::-1], graine=i + 1, niveau=MOYEN) for i in range(2)], "moyen": [composee(5, C_FOLIOLE, reel["tulipier"][::-1], graine=3, niveau=LEGER)]},
        "plume_7": {"fin": [plume(7)], "moyen": [plume(7)]},
        "plume_9": {"fin": [plume(9)], "moyen": [plume(9)]},
        "auti": niveaux(simple, (.115, .42), C_AUTI, pli=.34, onde=(.05, 1.2), rangs=7, arque=.40),
        "fleur_hibiscus": {"fin": [petales(large=.235, coupe=.26, graine=i, chevauche=.06) for i in range(3)]},
        "colonne": {"fin": [colonne()]},
        "bractees": {"fin": [_trois(b, .54, .30) for b in bractee]},
        "etoile_tiare": {"fin": [petales(7, .085, .10, graine=i, chevauche=.02, pointe=1., bord=.012) for i in range(2)]},
    }


def _trois(b, rayon, monte):
    """Trois bractées de bougainvillier autour d'un coeur, relevées."""
    V, T = [], []
    for k in range(3):
        a = k * 2 * np.pi / 3 + .2
        r, l = b[0][:, 2] * rayon, b[0][:, 0] * .62
        V.append(np.c_[r * np.sin(a) + l * np.cos(a), monte * b[0][:, 2] ** .8 + b[0][:, 1] * .5, .5 + r * np.cos(a) - l * np.sin(a), .5 + .1 * b[0][:, 0], .5 + .5 * b[0][:, 2]])        # plus sombre au coeur seulement
        T.append(b[1] + k * len(b[0]))
    V = np.concatenate(V)
    return V, orienter(V, np.concatenate(T))


# ---------------------------------------------------------------- images : nervures, cloques, taches
def _pennees(contour_, n, angle, montee, W, L, boucle=True, debut=.05, fin=.92, al=None):
    """Nervures secondaires : de part et d'autre du milieu, courbées vers la pointe, réunies en arceaux près du bord."""
    c = courbe(np.array(contour_) * [W, L])
    haut = np.argsort(c[:, 1])
    large = PchipInterpolator(*_uniques(c[haut, 1], c[haut, 0]))
    r = []
    for cote in (-1, 1):
        for i in range(n):
            z0 = (debut + (fin - debut) * (i + .5 * (cote > 0) * .7) / n + al.normal(0, .12 / n)) * L
            t = np.linspace(0, 1, 24)
            a = np.radians(angle * (1 + al.normal(0, .04))) * (1 - montee * t)
            p = np.c_[np.cumsum(np.sin(a)), np.cumsum(np.cos(a))] - [np.sin(a[0]), np.cos(a[0])]
            p = p / 23 * W * .75 + [0, z0]
            bord = .90 * large(np.clip(p[:, 1], 0, L))
            k = np.flatnonzero(p[:, 0] > bord)
            if len(k):
                k = k[0]
                if boucle:                          # près du bord, elle file vers la suivante
                    s = np.linspace(0, 1, 10)[1:]
                    z = p[k, 1] + s * .9 * (fin - debut) / n * L
                    p = np.r_[p[:k], np.c_[(.90 - .05 * np.sin(np.pi * s)) * large(np.clip(z, 0, L)), z]]
                else:
                    p = p[:k]
            r.append(p * [cote, 1])
    return r


def _uniques(x, y):
    _, k = np.unique(x, return_index=True)
    return x[k], y[k]


def _bruit(al, forme, taille):
    """Bruit lisse entre 0 et 1. taille : largeur des taches, en pixels (lignes, colonnes)."""
    b = sum(ndi.gaussian_filter(al.normal(0, 1, forme), [t / 2.5 / 2 ** k for t in taille], mode="wrap") * np.sqrt(np.prod(taille)) / 2 ** k / 2 ** k for k in range(4))
    return ndi.uniform_filter(b, 3).argsort(axis=None).argsort().reshape(forme) / b.size


def dessiner(contour_, W, L, al, *, secondaires=(), base=(), n=9, angle=55, montee=.35, boucle=True, maille=.0055, cloque=1., boursouffle=.0011, milieu=.0016):
    """Image RVBA d'un limbe : pente en travers et en long (dessus de la feuille), nervures claires (moyenne .25), champ des taches (0 à 1)."""
    l, h = IMAGE
    dx, dz = W / l, L / h
    traits = [Image.new("L", (l * 2, h * 2)) for _ in range(2)]
    d1, d2 = (ImageDraw.Draw(t) for t in traits)
    px = lambda p: [((x / W + .5) * l * 2, z / L * h * 2) for x, z in p]
    d1.line(px([(0, 0), (0, L)]), fill=255, width=2)
    for p in base:
        d1.line(px(p), fill=255, width=2)
    for p in [*secondaires, *(_pennees(contour_, n, angle, montee, W, L, boucle, al=al) if n else [])]:
        d2.line(px(p), fill=255, width=2)
    loin = [ndi.distance_transform_edt(np.asarray(t.resize((l * 2, h * 2))) < 128, sampling=(dz / 2, dx / 2))[::2, ::2] for t in traits]
    z, x = (np.mgrid[:h, :l] + .5) * np.array([dz, dx])[:, None, None]
    x = x - W / 2
    c = courbe(np.array(contour_) * [W, L]) if contour_ else np.c_[np.full(100, W / 2), np.linspace(0, L, 100)]
    vers_bord = np.clip(np.abs(x) / np.interp(z[:, 0], *_uniques(c[:, 1], c[:, 0]))[:, None].clip(W * .05), 0, 1)
    effile = 1 - .75 * np.maximum(z / L, np.where(np.abs(x) > .02 * W, vers_bord, 0) if len(base) else 0)          # une nervure s'amincit vers la pointe
    d1, d2 = loin
    # réseau : mailles tendues entre les secondaires, puis de plus petites dedans
    reseau = []
    for m in (maille, maille * .36):
        g = np.stack(np.meshgrid(np.arange(-W / 2 - m, W / 2 + m, m), np.arange(-m, L + m, m * 1.1)), -1).reshape(-1, 2)
        g += al.uniform(-.42, .42, g.shape) * m
        q, _ = cKDTree(g).query(np.c_[x.ravel(), z.ravel()], k=2)
        reseau.append((q[:, 1] - q[:, 0]).reshape(h, l) / m)
    prof = lambda d, w: np.exp(-(d / w) ** 2)
    v1, v2 = prof(d1, milieu * effile + 2e-4), prof(d2, milieu * .42 * (.4 + .6 * effile) * (1 - .55 * vers_bord) + 1.2e-4) * (1 - .55 * vers_bord ** 2)
    v3, v4 = prof(reseau[0], .10), prof(reseau[1], .16)
    veine = np.maximum.reduce([v1, .72 * v2, .22 * v3, .10 * v4])
    entre = np.minimum(d1, d2)
    bosse = boursouffle * (1 - np.exp(-entre / (3.2 * boursouffle))) + boursouffle * .22 * np.minimum(reseau[0], .8)
    haut = .7 * cloque * bosse - .0006 * v1 - .00022 * v2 - .00004 * v3 + .00025 * _bruit(al, (h, l), (90, 60))
    sx, sz = np.gradient(ndi.gaussian_filter(haut, .8), dz, dx)[::-1]
    bord, _ = cKDTree(np.r_[c, c * [-1, 1]]).query(np.c_[x.ravel(), z.ravel()])
    bord = np.exp(-bord.reshape(h, l) / (.09 * W))
    grain = _bruit(al, (h, l), (70, 45))
    points = np.zeros((h, l))
    for _ in range(26):                                      # piqûres rondes
        r, o = al.uniform(.0006, .0022), (al.uniform(-.45, .45) * W, al.uniform(.05, .95) * L)
        points = np.maximum(points, np.clip(1.25 - np.hypot(x - o[0], z - o[1]) / r, 0, 1) * al.uniform(.6, 1))
    tache = np.clip(.62 * grain + .34 * bord * (.4 + .9 * _bruit(al, (h, l), (160, 60))) + .42 * points + .12 * z / L - .10, 0, 1)
    veine = np.clip(veine + .25 - veine.mean(), 0, 1)
    return np.clip(np.stack([.5 + .6 * sx, .5 + .6 * sz, veine, tache], -1), 0, 1)


def _palmees(contour_, W, L, angles, attache, al):
    """Nervures en éventail depuis l'attache, courbées vers la pointe."""
    c = courbe(np.array(contour_) * [W, L])
    r = []
    for a, long in angles:
        for cote in (-1, 1):
            t = np.linspace(0, 1, 30)
            b = np.radians(a + al.normal(0, 2)) * (1 - .30 * t)
            r.append((np.c_[np.cumsum(np.sin(b)), np.cumsum(np.cos(b))] / 30 * long * L + [0, attache * L]) * [cote, 1])
    return r


def images(reel):
    """nom de l'image : pixels. Une par espèce que l'on frôle, une pour les folioles, une rayée pour les palmes, une pour le bananier (répétée quatre fois en long)."""
    al = np.random.default_rng(7575)
    r = {}
    W, L = reel["uru"][::-1]
    lobes = [nervure_lobe(l, W, L, np.linspace(0, .97, 30)) * [c, 1] for l in LOBES_URU for c in (-1, 1)]
    branches = []
    for l in LOBES_URU:                                       # du lobe vers ses bords
        axe = nervure_lobe(l, W, L, np.linspace(0, 1, 41))
        for i, t in enumerate(np.arange(5, 38, 4)):
            for s in (-1, 1):
                d = np.gradient(axe, axis=0)[t]
                d = d / np.hypot(*d)
                n = np.array([d[1], -d[0]]) * s
                k = np.linspace(0, 1, 8)[:, None]
                p = axe[t] + (n * .75 + d * .65 + d * .5 * k) * k * l[3] * L * 1.1
                branches += [p, p * [-1, 1]]
    r["uru"] = dessiner(None, W, L, al, secondaires=branches, base=lobes, n=0, maille=.0085, boursouffle=.0018, milieu=.0030)
    for nom, taille, c, k in (("manguier", reel["manguier"][::-1], C_MANGUIER, dict(n=17, angle=66, montee=.32, maille=.0042, boursouffle=.0006, milieu=.0014)),
                              ("goyavier", reel["goyavier"][::-1], C_GOYAVIER, dict(n=13, angle=62, montee=.30, maille=.0036, boursouffle=.0011, milieu=.0012)),
                              ("jambosier", reel["jambosier"][::-1], C_JAMBOSIER, dict(n=17, angle=60, montee=.35, maille=.0034, boursouffle=.0004, milieu=.0011)),
                              ("mape", reel["mape"][::-1], C_MAPE, dict(n=11, angle=62, montee=.40, maille=.0060, boursouffle=.0011, milieu=.0020)),
                              ("badamier", reel["badamier"][::-1], C_BADAMIER, dict(n=8, angle=62, montee=.42, maille=.0060, boursouffle=.0010, milieu=.0020)),
                              ("foliole", (.055, .115), C_FOLIOLE, dict(n=8, angle=60, montee=.40, maille=.0042, boursouffle=.0009, milieu=.0011))):
        r[nom] = dessiner(c, *taille, al, **k)
    W, L = reel["purau"][::-1]
    r["purau"] = dessiner(C_PURAU, W, L, al, base=_palmees(C_PURAU, W, L, ((30, .72), (62, .52), (100, .42), (138, .22)), .11, al), n=5, angle=50, montee=.3, boucle=False,
                          maille=.0050, boursouffle=.0009, milieu=.0014)
    W, L = reel["hibiscus"][::-1]
    r["hibiscus"] = dessiner(C_HIBISCUS, W, L, al, base=_palmees(C_HIBISCUS, W, L, ((36, .55), (66, .33)), .0, al), n=6, angle=46, montee=.25, boucle=False,
                             maille=.0034, boursouffle=.0009, milieu=.0009)
    # rayures : le bananier a des nervures fines du milieu vers le bord, la palme et l'auti dans leur longueur
    h, l = IMAGE[::-1]
    z, x = np.mgrid[:h, :l] / np.array([h, l])[:, None, None]
    for nom, long in (("bananier", False), ("palme", True)):
        s = x if long else z + .10 * np.abs(x - .5)              # en travers du limbe, elles montent un peu vers la pointe
        trait = sum(a * np.cos(2 * np.pi * f * s + p) for f, a, p in (((26, .5, .3), (9, .35, 1.), (52, .3, 2.)) if long else ((44, .5, .3), (11, .35, 1.), (88, .3, 2.)))) / 1.15
        doux = _bruit(al, (h, l), (400, 8) if long else (10, 220))
        v = np.clip(.5 + .5 * trait, 0, 1) ** 2 * .55 + .25 * doux
        d = np.abs(x - .5)
        v = np.maximum(v, np.exp(-(d / (.05 if long else .018)) ** 2))
        g = np.gradient(ndi.gaussian_filter(trait, 1, mode="wrap"), axis=1 if long else 0) * (.35 if long else .45) * (1 - np.exp(-(d / .03) ** 2))          # la nervure du milieu est lisse
        g2 = np.gradient(ndi.gaussian_filter(doux, 6, mode="wrap"))
        sx, sz = (g + 3 * g2[1], 3 * g2[0]) if long else (3 * g2[1], g + 3 * g2[0])
        tache = np.clip(.60 * _bruit(al, (h, l), (90, 60)) + .42 * np.clip((d - .36) / .14, 0, 1) ** 2 * (.5 + .8 * _bruit(al, (h, l), (120, 40))), 0, 1)
        r[nom] = np.clip(np.stack([.5 + .6 * sx, .5 + .6 * sz, np.clip(v + .25 - v.mean(), 0, 1), tache], -1), 0, 1)
    return r


def ecrire_images(dossier, reel):
    """T_Limbe_<nom>.png ; un fichier inchangé garde sa date, Unreal ne le réimporte pas."""
    import io
    for nom, a in images(reel).items():
        b = io.BytesIO()
        Image.fromarray((a * 255).round().astype("u1"), "RGBA").save(b, "PNG")
        f = dossier / f"T_Limbe_{nom}.png"
        if not f.exists() or f.read_bytes() != b.getvalue():
            f.write_bytes(b.getvalue())


def planche(A):
    """Les gabarits à leurs proportions, et ce qu'ils couvrent par rapport à la forme sobre qu'ils remplacent."""
    F, i = gabarits(A.REEL), 0
    aire = lambda S, T: float(np.abs(np.linalg.det(np.concatenate([S[T][..., [0, 2]], np.ones((*T.shape, 1))], -1))).sum() / 2)
    page = Image.new("RGB", (6 * 330, -(-sum(len(v[k]) for v in F.values() for k in v) // 6) * 330), (255, 255, 255))
    d = ImageDraw.Draw(page)
    for nom, f in F.items():
        W, L = A.REEL.get({"hibiscus_f": "hibiscus"}.get(nom, nom), (1, 1 if nom.startswith(("fl", "col", "br", "et")) else .4))[::-1]
        sobre = aire(*(np.array(x, t) for x, t in zip(A.FEUILLES[A.SOBRE[nom]], ("f8", "i8")))) if nom in A.SOBRE else 0
        for niveau, l in f.items():
            for S, T in l:
                e = 300 / max(L, W)
                q = S[:, [0, 2]] * [e * W, -e * L] + [i % 6 * 330 + 165, i // 6 * 330 + 320]
                for t in T:
                    d.polygon([tuple(q[k]) for k in t], fill=(150, 200, 130), outline=(60, 120, 50))
                d.text((i % 6 * 330 + 5, i // 6 * 330 + 2), f"{nom} {niveau} {len(T)} tri" + (f", aire {aire(S, T) / sobre:.2f}" if sobre else ""), fill=(0, 0, 0))
                i += 1
    f = A.PLANCHE.parent / "limbes.png"
    f.parent.mkdir(parents=True, exist_ok=True)
    page.save(f)
    print(f, page.size)


if __name__ == "__main__":
    import importlib
    planche(importlib.import_module("75_arbres_tahiti"))
