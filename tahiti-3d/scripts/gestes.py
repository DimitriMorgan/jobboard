"""Mouvements des passants fabriqués ici, à partir des cinq de Rocketbox déjà téléchargés (90_personnages.py) : assis, attablé, au téléphone, devant un étal...

Le haut du corps garde les petits mouvements enregistrés d'une vraie personne (souffle, balancement, gestes de la parole) ; les bras et les jambes sont placés par calcul :
on donne la place de la main ou du pied, le coude et le genou suivent. Aucune mesure : les postures sont réglées à l'œil sur l'assise du mobilier de 77_objets.py.
Repère de Rocketbox, en cm : x vers la gauche du personnage, y en haut, z devant lui.
"""
import numpy as np

OS = ["Pelvis", "Spine", "Spine1", "Spine2", "Neck", "Head"] + [f"{c} {o}" for c in "LR" for o in ("Clavicle", "UpperArm", "Forearm", "Hand", "Thigh", "Calf", "Foot", "Toe0",
     *(f"Finger{d}{p}" for d in range(5) for p in ("", "1")))]
I = {n: k for k, n in enumerate(OS)}
# Rang de chaque mouvement dans vie_poses.bin : le même que EGeste de TahitiPietons.h
GESTES = ("marche", "attend", "parle", "telephone", "ecran", "hanche", "etal", "assis", "assis_parle", "assis_ecran", "attable", "marche_ecran", "marche_panier")
ASSISE = 45.                                 # cm : bancs, chaises, et banc de l'abribus au-dessus de sa dalle
TABLE = 74.
AVANT, HAUT, GAUCHE = np.array([0., 0, 1]), np.array([0., 1, 0]), np.array([1., 0, 0])


def accroche(n):
    """L'os qui porte celui-ci, dans le corps et non dans le fichier."""
    c, _, q = n.partition(" ")
    if not q:
        return OS[I[n] - 1] if n != "Pelvis" else None
    return {"Clavicle": "Spine2", "UpperArm": f"{c} Clavicle", "Forearm": f"{c} UpperArm", "Hand": f"{c} Forearm", "Thigh": "Pelvis", "Calf": f"{c} Thigh", "Foot": f"{c} Calf",
            "Toe0": f"{c} Foot"}.get(q) or (f"{c} {q[:-1]}" if len(q) == 8 else f"{c} Hand")


PARENT = [I[accroche(n)] if n != "Pelvis" else -1 for n in OS]


def dessous(n):
    """Cet os et tous ceux qu'il porte."""
    r = {I[n]}
    for k, p in enumerate(PARENT):
        if p in r:
            r.add(k)
    return sorted(r)


def unite(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def rotation(axe, degres):
    """Matrices de rotation autour d'un axe fixe ; degres : un nombre ou un par image."""
    a = np.radians(np.asarray(degres, "f8"))
    x, y, z = unite(np.asarray(axe, "f8"))
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(a)[..., None, None] * K + (1 - np.cos(a))[..., None, None] * (K @ K)


def autour(axe, angle):
    """Une rotation par image : axe (n x 3), angle en radians (n)."""
    axe = unite(axe)
    K = np.zeros((len(axe), 3, 3))
    K[:, 0, 1], K[:, 0, 2], K[:, 1, 0], K[:, 1, 2], K[:, 2, 0], K[:, 2, 1] = -axe[:, 2], axe[:, 1], axe[:, 2], -axe[:, 0], -axe[:, 1], axe[:, 0]
    return np.eye(3) + np.sin(angle)[:, None, None] * K + (1 - np.cos(angle))[:, None, None] * (K @ K)


def repere(d, h):
    """Trois axes droits : le long de d, puis h redressé, puis leur produit (colonnes)."""
    d = unite(d)
    h = unite(h - (h * d).sum(-1, keepdims=True) * d)
    return np.stack([d, h, np.cross(d, h)], -1)


class Corps:
    """Squelette au repos d'un personnage : orientations R0 et places T0 de ses os."""

    def __init__(self, R0, T0, W, P):
        self.R0, self.T0, self.W, self.P = R0, T0, W, P
        self.pied = float(np.mean([T0[I[f"{c} Foot"], 1] for c in "LR"]))
        self.main0 = {}
        for c in "LR":
            m = unite(T0[I[f"{c} Finger2"]] - T0[I[f"{c} Hand"]])
            n = np.cross(m, T0[I[f"{c} Finger1"]] - T0[I[f"{c} Finger4"]]) * (1 if c == "L" else -1)      # la paume, vers le bas au repos
            self.main0[c] = repere(m, n)

    def long(self, a, b):
        return float(np.linalg.norm(self.T0[I[a]] - self.T0[I[b]]))

    def places(self, R, bassin):
        """Place de chaque os (images x os x 3), bassin donné."""
        T = np.zeros(R.shape[:2] + (3,))
        T[:, 0] = bassin
        for k in range(1, len(OS)):
            p = PARENT[k]
            T[:, k] = T[:, p] + np.einsum("nij,j->ni", R[:, p], self.R0[p].T @ (self.T0[k] - self.T0[p]))
        return T


def pencher(R, os, Q):
    """Tourne un os et tout ce qu'il porte."""
    R = R.copy()
    k = dessous(os)
    R[:, k] = (Q if Q.ndim == 3 else Q[None])[:, None] @ R[:, k]
    return R


def plier(corps, R, T, haut, bas, bout, cible, vers, charniere):
    """Deux os et leur articulation, pour que `bout` arrive à `cible` ; `vers` : le côté où pointe le coude ou le genou. Rend l'orientation des deux os et la place atteinte.
    charniere : axe de la pliure au repos ; il suit la pliure, et la peau ne se vrille pas."""
    a, b = corps.long(haut, bas), corps.long(bas, bout)
    S = T[:, I[haut]]
    d = np.broadcast_to(cible, S.shape) - S
    L = np.clip(np.linalg.norm(d, axis=1), abs(a - b) + 1, (a + b) * .995)
    u = unite(d)
    p = unite(np.broadcast_to(vers, S.shape) - (np.broadcast_to(vers, S.shape) * u).sum(1, keepdims=True) * u)
    c = np.clip((a * a + L * L - b * b) / (2 * a * L), -1, 1)
    coude = S + u * (a * c)[:, None] + p * (a * np.sqrt(1 - c * c))[:, None]
    atteint = S + u * L[:, None]
    d1, d2 = unite(coude - S), unite(atteint - coude)
    h = np.cross(d1, d2)
    r = []
    for os, d_, suite in ((haut, d1, bas), (bas, d2, bout)):
        d0 = unite(corps.T0[I[suite]] - corps.T0[I[os]])
        r.append(repere(d_, h) @ repere(d0, charniere).T @ corps.R0[I[os]])
    return r[0], r[1], atteint


def bras(corps, R, bassin, c, cible, coude, doigts, paume, serre=0.):
    """Main de ce côté à `cible` (le poignet), doigts vers `doigts`, paume vers `paume`. serre : fermeture des doigts, en degrés par phalange."""
    n = len(R)
    T = corps.places(R, bassin)
    # Bras pendant, le coude se plie vers l'avant : l'axe est perpendiculaire au bras et à l'avant
    d0 = unite(corps.T0[I[f"{c} Forearm"]] - corps.T0[I[f"{c} UpperArm"]])
    H, A, _ = plier(corps, R, T, f"{c} UpperArm", f"{c} Forearm", f"{c} Hand", cible, coude, np.cross(d0, AVANT))
    main = repere(np.broadcast_to(np.asarray(doigts, "f8"), (n, 3)), np.broadcast_to(np.asarray(paume, "f8"), (n, 3))) @ corps.main0[c].T @ corps.R0[I[f"{c} Hand"]]
    # L'avant-bras prend la moitié de la torsion du poignet
    neutre = A @ corps.R0[I[f"{c} Forearm"]].T @ corps.R0[I[f"{c} Hand"]]
    axe = unite(np.einsum("nij,j->ni", A @ corps.R0[I[f"{c} Forearm"]].T, unite(corps.T0[I[f"{c} Hand"]] - corps.T0[I[f"{c} Forearm"]])))
    Q = main @ neutre.transpose(0, 2, 1)
    v = np.stack([Q[:, 2, 1] - Q[:, 1, 2], Q[:, 0, 2] - Q[:, 2, 0], Q[:, 1, 0] - Q[:, 0, 1]], 1)
    tors = 2 * np.arctan2((v * axe).sum(1) / 2, 1 + np.trace(Q, axis1=1, axis2=2)) if n else np.zeros(0)
    A = autour(axe, .6 * np.clip(tors, -2.2, 2.2)) @ A
    R = R.copy()
    ancienne = R[:, I[f"{c} Hand"]].copy()
    R[:, I[f"{c} UpperArm"]], R[:, I[f"{c} Forearm"]], R[:, I[f"{c} Hand"]] = H, A, main
    lat = main @ corps.R0[I[f"{c} Hand"]].T @ corps.main0[c]                       # doigts, paume, travers
    for k in dessous(f"{c} Hand")[1:]:
        R[:, k] = main @ ancienne.transpose(0, 2, 1) @ R[:, k]
        q = OS[k].split("Finger")[1]
        if serre and q[0] != "0":
            R[:, k] = autour(np.cross(lat[:, :, 0], lat[:, :, 1]), np.full(n, np.radians(serre * len(q)))) @ R[:, k]
    return R


def lisse(t, *cles):
    """Valeur qui passe par des points (instant de 0 à 1, valeur), avec arrêts, et reboucle."""
    x, y = np.array([k[0] for k in cles]), np.array([k[1] for k in cles], "f8")
    y = y.reshape(len(x), -1)
    k = np.clip(np.searchsorted(x, t, "right") - 1, 0, len(x) - 2)
    f = np.clip((t - x[k]) / (x[k + 1] - x[k]), 0, 1)
    f = (f * f * (3 - 2 * f))[:, None]
    return y[k] * (1 - f) + y[k + 1] * f


# ---------------------------------------------------------------- debout
def _bassin(corps, T):
    jambe = lambda T: sum(np.linalg.norm(T[..., I[a], :] - T[..., I[b], :], axis=-1).mean() for a, b in (("L Thigh", "L Calf"), ("L Calf", "L Foot")))
    return T[:, 0] * (jambe(corps.T0) / jambe(T))


def _tete(corps, R, B):
    """Place de la tête et axes du visage : à gauche, en haut, devant."""
    T = corps.places(R, B)
    return T, R[:, I["Head"]] @ corps.R0[I["Head"]].T


def _axes(R, corps, os="Spine2"):
    return R[:, I[os]] @ corps.R0[I[os]].T


def telephone(corps, R, T, t):
    """Téléphone à l'oreille droite, tête un peu penchée ; l'autre bras reste libre."""
    B = _bassin(corps, T)
    R = pencher(R, "Neck", rotation(AVANT, 5.) @ rotation(GAUCHE, 5 + 3 * np.sin(2 * np.pi * t)))
    T, V = _tete(corps, R, B)
    f = lambda *v: np.einsum("nij,j->ni", V, np.array(v, "f8"))
    return bras(corps, R, B, "R", T[:, I["Head"]] + f(-11.5, .5, 3.2), f(-.55, -.8, .30), f(.10, .95, -.12), f(1, .05, .18), 24), T


def ecran(corps, R, T, t, c="R"):
    """Regarde son téléphone, tenu devant la poitrine."""
    B = _bassin(corps, T)
    R = pencher(pencher(R, "Spine2", rotation(GAUCHE, 5.)), "Neck", rotation(GAUCHE, 14.))
    R = pencher(R, "Head", rotation(GAUCHE, 15 + 3 * np.sin(2 * np.pi * t) ** 3))
    T1, V = corps.places(R, B), _axes(R, corps)
    f = lambda *v: np.einsum("nij,j->ni", V, np.array(v, "f8"))
    s = -1 if c == "R" else 1
    poignet = T1[:, I["Spine2"]] + f(s * 9, -7, 25)
    return bras(corps, R, B, c, poignet, f(s * .45, -.85, -.25), f(-s * .35, .72, .55), f(-s * .15, .55, -.80), 26), T


def hanche(corps, R, T, t):
    """Une main sur la hanche, comme quelqu'un qui écoute."""
    B = _bassin(corps, T)
    T1, V = corps.places(R, B), _axes(R, corps, "Pelvis")
    large = np.percentile(np.abs(corps.P[corps.W[:, 0] > .5, 0]), 96)
    f = lambda *v: np.einsum("nij,j->ni", V, np.array(v, "f8"))
    return bras(corps, R, B, "L", T1[:, 0] + f(large + 4.5, 10.5, -1.5), f(.75, .1, -.65), f(-.45, -.62, .62), f(-.80, -.42, -.40), 8), T


def etal(corps, R, T, t):
    """Penché sur un étal : la main droite va d'un fruit à l'autre et en soulève un."""
    B = _bassin(corps, T) + [0, 0, -4]
    q = lisse(t, (0, 0.), (.2, 1.), (.75, 1.), (1, 0.))[:, 0]
    R = pencher(R, "Spine", rotation(GAUCHE, 9 + 4 * q))
    R = pencher(pencher(R, "Spine2", rotation(GAUCHE, 4 + 2 * q)), "Neck", rotation(GAUCHE, 14. + 3 * q))
    R = pencher(R, "Head", rotation(HAUT, lisse(t, (0, 0.), (.2, -9.), (.45, 8.), (.75, 8.), (1, 0.))[:, 0]))
    main = lisse(t, (0, (-14, 88, 33)), (.14, (-16, 88, 48)), (.20, (-16, 84, 50)), (.28, (-16, 84, 50)), (.40, (4, 90, 46)), (.46, (4, 85, 49)), (.52, (4, 85, 49)), (.64, (-3, 104, 36)),
                 (.80, (-3, 105, 36)), (.92, (-14, 88, 33)), (1, (-14, 88, 33)))
    main[:, 1] *= corps.T0[I["Head"], 1] / 160
    R = bras(corps, R, B, "R", main, (-.75, -.45, -.5), unite(np.array([.25, -.18, .95])), (.25, -.95, 0.), 18)
    l = corps.long("L UpperArm", "L Forearm") + corps.long("L Forearm", "L Hand")
    gauche = corps.places(R, B)[:, I["L UpperArm"]] + np.c_[np.full(len(q), 5.), np.full(len(q), -.965 * l), 5 - 5 * q]           # l'autre bras pend
    return bras(corps, R, B, "L", gauche, (.45, 0, -.9), (0, -1, .14), (-1, 0, .05), 14), T


def debout(corps, genre, R, T):
    """Mouvement debout modifié ; se cale ensuite sur le sol comme les autres."""
    return {"telephone": telephone, "ecran": ecran, "hanche": hanche, "etal": etal}[genre](corps, R, T, np.linspace(0, 1, len(R)))


# ---------------------------------------------------------------- marche
def allure(corps, R, T, style):
    """La marche enregistrée, à la manière de chacun. style : ampleur des bras, buste (degrés en avant), tête, roulis du buste. Les jambes ne changent pas : le pied ne glisse pas plus."""
    bras_, buste, tete, roule = style
    R = R.copy()
    moyen = lambda k: _moyenne(R[:, k])
    for c in "LR":
        R = _amplifier(R, f"{c} UpperArm", bras_)
    R = _amplifier(R, "Spine2", roule)
    R = pencher(R, "Spine", rotation(GAUCHE, buste))
    return pencher(R, "Neck", rotation(GAUCHE, tete - buste))


def ancrer(corps, R, T, tours=4):
    """Le pied posé ne glisse plus : pendant l'appui, la cheville suit exactement le sol qui défile ; le genou s'adapte, et l'écart se résorbe pendant que le pied est en l'air."""
    n, B = len(R) - 1, _bassin(corps, T)
    f = np.arange(n + 1)[:, None] / n
    B = B - f * (B[-1] - B[0]) * (1, 0, 1)
    v = (_bassin(corps, T)[-1, 2] - _bassin(corps, T)[0, 2]) / n
    R = R.copy()
    R[-1] = R[0]
    B[-1] = B[0]
    peaux = {c: corps.W[:, [I[f"{c} Foot"], I[f"{c} Toe0"]]].sum(1) > .9 for c in "LR"}
    for _ in range(tours):
        T1 = corps.places(R, B)
        q = {c: poser(Partie(corps, peaux[c]), R, T1) for c in "LR"}
        sol = np.minimum(q["L"][:, :, 1].min(1), q["R"][:, :, 1].min(1))[:, None]
        for c in "LR":
            d = np.diff(q[c], axis=0)[:, :, [0, 2]] + (0, v)
            h = np.maximum(q[c][:-1, :, 1] - sol[:-1], q[c][1:, :, 1] - sol[1:])
            w = np.clip(1.2 - h, 0, 1)
            appui = w.sum(1) > 1
            # Les trous d'une image dans un appui, et les appuis d'une image, n'en sont pas
            appui = (appui | (np.roll(appui, 1) & np.roll(appui, -1))) & (np.roll(appui, 1) | np.roll(appui, -1))
            if appui.all() or not appui.any():
                continue
            s = (d * w[..., None]).sum(1) / np.maximum(w.sum(1), 1e-6)[:, None]
            debut = int(np.flatnonzero(appui & ~np.roll(appui, 1))[0])
            o = np.roll(np.arange(n), -debut)
            O, i = np.full((n, 2), np.nan), 0
            while i < n:                                     # image par image depuis un début d'appui ; o : le vrai numéro
                if not appui[o[i]]:
                    i += 1
                    continue
                j = i
                x = [np.zeros(2)]
                while j < n and appui[o[j]]:
                    x.append(x[-1] - s[o[j]])
                    j += 1
                x = np.array(x) - np.mean(x, 0)
                for k in range(i, j + 1):
                    O[o[k % n]] = x[k - i]
                i = j + 1
            plein = np.flatnonzero(~np.isnan(O[:, 0]))
            for a, b in zip(plein, np.r_[plein[1:], plein[0] + n]):
                for k in range(a + 1, b):
                    g = (k - a) / (b - a)
                    g = g * g * (3 - 2 * g)
                    O[k % n] = O[a] * (1 - g) + O[b % n] * g
            O = np.r_[O, O[:1]]
            cheville = T1[:, I[f"{c} Foot"]] + np.c_[O[:, 0], 0 * O[:, 0], O[:, 1]]
            hanche_, genou = T1[:, I[f"{c} Thigh"]], T1[:, I[f"{c} Calf"]]
            vers = genou - (hanche_ + T1[:, I[f"{c} Foot"]]) / 2 + 2 * _axes(R, corps, f"{c} Foot")[:, :, 2] * (1, 0, 1)
            R[:, I[f"{c} Thigh"]], R[:, I[f"{c} Calf"]], _ = plier(corps, R, T1, f"{c} Thigh", f"{c} Calf", f"{c} Foot", cheville, vers, GAUCHE)
    return R


class Partie:
    """Quelques sommets d'un corps, pour poser()."""

    def __init__(self, corps, k):
        self.R0, self.T0, self.W, self.P = corps.R0, corps.T0, corps.W[k], corps.P[k]


def _moyenne(R):
    u, _, v = np.linalg.svd(R.mean(0))
    return u @ v


def _amplifier(R, os, f):
    """Écart d'un os à sa pose moyenne, multiplié par f ; ce qu'il porte suit."""
    if abs(f - 1) < 1e-3:
        return R
    m = _moyenne(R[:, I[os]])
    Q = R[:, I[os]] @ m.T
    v = np.stack([Q[:, 2, 1] - Q[:, 1, 2], Q[:, 0, 2] - Q[:, 2, 0], Q[:, 1, 0] - Q[:, 0, 1]], 1)
    a = np.arctan2(np.linalg.norm(v, axis=1), np.trace(Q, axis1=1, axis2=2) - 1)
    return pencher(R, os, autour(v + 1e-9, a * (f - 1)))


def marche_ecran(corps, R, T, t):
    return ecran(corps, _amplifier(R, "Spine2", .6), T, t)


def marche_panier(corps, R, T, t):
    """Un panier au bout du bras gauche, qui balance à peine."""
    B = _bassin(corps, T)
    R = _amplifier(_amplifier(R, "L UpperArm", .3), "R UpperArm", 1.15)
    R = pencher(R, "Spine", rotation(AVANT, -2.))
    T1 = corps.places(R, B)
    a = T1[:, I["L UpperArm"]]
    l = corps.long("L UpperArm", "L Forearm") + corps.long("L Forearm", "L Hand")
    z = .35 * (T1[:, I["L Hand"], 2] - a[:, 2]) + .03 * l
    c = a + np.c_[np.full(len(a), 7.), np.full(len(a), -l * .975), z]
    return bras(corps, R, B, "L", c, (.35, 0, -1), (-.06, -1, .06), (-1, 0, .10), 34), T


# ---------------------------------------------------------------- assis
def assoir(corps, R, genre, graine):
    """Assis à 45 cm. L'origine est le milieu de l'assise ; le dos touche le dossier du banc. Rend les orientations et les places."""
    al = np.random.default_rng(graine)
    n, t = len(R), np.linspace(0, 1, len(R))
    penche = {"assis": -9., "assis_parle": -4., "assis_ecran": -3., "attable": 7.}[genre]
    R = R.copy()
    # Le haut du corps enregistré, remis de face
    cap = np.arctan2(*_axes(R, corps, "Spine")[:, [0, 2], 2].mean(0))
    R = pencher(R, "Pelvis", rotation(HAUT, -np.degrees(cap)))
    R = pencher(R, "Spine", rotation(GAUCHE, penche))
    R = pencher(R, "Neck", rotation(GAUCHE, -penche * .7 + (14 if genre == "assis_ecran" else 0)))
    if genre == "assis_ecran":
        R = pencher(R, "Head", rotation(GAUCHE, 14 + 3 * np.sin(2 * np.pi * t) ** 3))
    if genre == "assis":                                     # regarde passer les gens
        R = pencher(R, "Neck", rotation(HAUT, lisse(t, (0, 0.), (.12, 16.), (.38, 18.), (.52, -14.), (.80, -10.), (1, 0.))[:, 0]))
    R[:, 0] = rotation(GAUCHE, -14.) @ corps.R0[0]
    cuisse, tibia = corps.long("L Thigh", "L Calf"), corps.long("L Calf", "L Foot")
    bassin = np.array([0., ASSISE + 9, 0])
    ecart = {"L": al.uniform(8, 13), "R": al.uniform(8, 13)}
    avance = {"L": al.uniform(-3, 8), "R": al.uniform(-3, 8)}
    if genre == "attable":
        avance = {c: v - 4 for c, v in avance.items()}
    fesses = (corps.W[:, [0, I["L Thigh"], I["R Thigh"]]].sum(1) > .9)
    dos = corps.W[:, [I["Spine"], I["Spine1"], I["Spine2"], 0]].sum(1) > .8
    for tour in range(5):
        T = corps.places(R, np.broadcast_to(bassin, (n, 3)))
        for c, s in (("L", 1), ("R", -1)):
            hanche_ = T[:, I[f"{c} Thigh"]]
            pied = np.array([s * (abs(hanche_[0, 0]) * .4 + ecart[c]), corps.pied, hanche_[0, 2] + cuisse * .97 + avance[c]])
            H, A, _ = plier(corps, R, T, f"{c} Thigh", f"{c} Calf", f"{c} Foot", pied, (s * .10, .75, .65), GAUCHE)
            R[:, I[f"{c} Thigh"]], R[:, I[f"{c} Calf"]] = H, A
            for o in ("Foot", "Toe0"):
                R[:, I[f"{c} {o}"]] = rotation(HAUT, s * (6 + ecart[c] * .5)) @ corps.R0[I[f"{c} {o}"]]
        T = corps.places(R, np.broadcast_to(bassin, (n, 3)))
        V = poser(corps, R[:1], T[:1])[0]
        siege = V[fesses & (V[:, 2] < T[0, I["L Thigh"], 2] + 10)]
        bassin = bassin + [0, ASSISE - .7 - np.percentile(siege[:, 1], 1.), 0]
        # Dossier du banc : il monte en s'inclinant
        W_ = V[dos & (V[:, 1] > ASSISE + 4) & (V[:, 1] < ASSISE + 40)]
        creux = -16.5 - (np.minimum(W_[:, 1], 84) - 43.5) * .235 - W_[:, 2]
        bassin = bassin + [0, 0, np.percentile(creux, 99) + .3 + (3 if genre == "attable" else 0)]
    B = np.broadcast_to(bassin, (n, 3))
    T = corps.places(R, B)
    # Les mains
    dessus = {c: _dessus_de_cuisse(corps, R, T, c) for c in "LR"}
    if genre in ("assis", "assis_ecran"):
        for c, s in (("L", 1), ("R", -1)):
            if genre == "assis_ecran" and c == "R":
                continue
            p, h = dessus[c]
            k = al.uniform(.42, .60)
            q = T[:, I[f"{c} Thigh"]] * (1 - k) + T[:, I[f"{c} Calf"]] * k
            cible = np.c_[q[:, 0] + s * 1.5, np.full(n, h + 3.2), q[:, 2]]
            R = bras(corps, R, B, c, cible, (s * .75, -.25, -.6), (-s * .28, -.12, .95), (-s * .12, -1, -.05), 6)
        if genre == "assis_ecran":
            f = lambda *v: np.einsum("nij,j->ni", _axes(R, corps), np.array(v, "f8"))
            c = T[:, I["Spine2"]] + f(-7, -13, 27)
            R = bras(corps, R, B, "R", c, (-.55, -.8, -.25), f(.35, .70, .58), f(.15, .60, -.78), 26)
    if genre == "attable":
        for c, s in (("L", 1), ("R", -1)):
            x, z = al.uniform(9, 15), al.uniform(37, 43)
            leve = lisse(t, (0, 0.), (.30, 0.), (.38, 1.), (.50, 1.), (.60, 0.), (1, 0.))[:, :1] if c == "R" else 0
            cible = np.array([[s * x, TABLE + 3.4, z]]) * (1 - leve) + np.array([[s * x, TABLE + 17, z - 7]]) * leve
            R = bras(corps, R, B, c, np.broadcast_to(cible, (n, 3)), (s * .8, -.35, -.5), (-s * .42, 0, .90), (-s * .25, -.95, 0), 14)
    if genre == "assis_parle":                               # les gestes de la parole, mais jamais dans les cuisses
        for c, s in (("L", 1), ("R", -1)):
            T = corps.places(R, B)
            m = T[:, I[f"{c} Hand"]].copy()
            p, h = dessus[c]
            bas = h + 3.2
            leve = np.clip((m[:, 2] - T[:, I["Spine"], 2] - 10) / 12, 0, 1)
            m[:, 1] += 13 * leve * leve * (3 - 2 * leve)         # assis, on parle avec les mains au-dessus des genoux
            m[:, 1] = bas + np.logaddexp(0, (m[:, 1] - bas) / 3) * 3 - 3 * np.log(2) * np.exp(-np.maximum(m[:, 1] - bas, 0) / 6)
            m[:, 1] = np.maximum(m[:, 1], bas)
            m[:, 2] = np.maximum(m[:, 2], T[:, I["Spine"], 2] + 19)
            m[:, 0] = s * np.maximum(s * m[:, 0], 4)
            v = R[:, I[f"{c} Hand"]] @ corps.R0[I[f"{c} Hand"]].T @ corps.main0[c]
            pose = np.exp(-np.maximum(m[:, 1] - bas, 0) / 5)[:, None]
            doigts, paume = unite(v[:, :, 0] * (1 - pose) + np.array([-s * .28, -.10, .95]) * pose), unite(v[:, :, 1] * (1 - pose) + np.array([-s * .12, -1, -.05]) * pose)
            R = bras(corps, R, B, c, m, (s * .75, -.4, -.5), doigts, paume, 6)
    return R, corps.places(R, B)


def _dessus_de_cuisse(corps, R, T, c):
    V = poser(corps, R[:1], T[:1])[0]
    k = corps.W[:, I[f"{c} Thigh"]] > .8
    a, b = T[0, I[f"{c} Thigh"], 2], T[0, I[f"{c} Calf"], 2]
    z = (V[:, 2] - a) / (b - a)
    m = k & (z > .35) & (z < .7)
    return m, float(np.percentile(V[m, 1], 97))


def poser(corps, R, T):
    """Sommets du personnage dans ces poses (images x sommets x 3)."""
    S = np.einsum("nkij,kjl->nkil", R, corps.R0.transpose(0, 2, 1))
    D = T - np.einsum("nkij,kj->nki", S, corps.T0)
    return np.einsum("nkij,vk,vj->nvi", S, corps.W, corps.P) + np.einsum("nki,vk->nvi", D, corps.W)


def matrices(corps, R, T):
    S = np.einsum("nkij,kjl->nkil", R, corps.R0.transpose(0, 2, 1))
    return S, T - np.einsum("nkij,kj->nki", S, corps.T0)
