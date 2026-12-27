"""Passants : dix-sept personnages de la bibliothèque Microsoft Rocketbox (licence MIT), prêts à marcher en grand nombre dans Unreal.

Unreal anime mal soixante squelettes sur un petit processeur. Ici chaque personnage devient un maillage simple ; la place de ses os à chaque instant est
cuite dans une image (vie_poses.bin), et la matière M_Passant déplace les sommets. Le bassin est remis à la hauteur des jambes, pour que les pieds touchent le sol.
Les mouvements que Rocketbox ne donne pas ici (assis, au téléphone, devant un étal...) sont calculés par gestes.py ; zones à teinter, chapeaux et paréos : tenues.py.
Usage : python scripts/90_personnages.py [telecharger] [personnages] [nom...]      (les deux par défaut ; 1 Go à télécharger la première fois, puis 9 min)
Les fichiers téléchargés sont lus par un Python isolé (-I). Sorties : data/produits/modeles/passants/*.glb, *.png et passants.json, Content/Donnees/vie_poses.bin, docs/rapports/personnages.json
"""
import hashlib
import json
import struct
import subprocess
import sys
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if __name__ == "__main__" and not sys.flags.isolated:
    sys.exit(subprocess.run([sys.executable, "-I", "-X", "utf8", __file__, *sys.argv[1:]]).returncode)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import scipy.ndimage as ndi  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

import gestes as G  # noqa: E402
import tenues as H  # noqa: E402
from commun import DONNEES, PRODUITS, PROJET_UE, RAPPORTS  # noqa: E402
from maillage import ecrire_glb  # noqa: E402

SOURCE = DONNEES / "sources" / "rocketbox"
SORTIE = PRODUITS / "modeles" / "passants"
DEPOT = "microsoft/Microsoft-Rocketbox"

# Marques, textes et dessins à effacer (image de 2048, gauche haut droite bas) : « tissu » reprend l'étoffe voisine, à tant de pixels plus bas ; « flou » efface les coutures de poche qui imitent une marque
HAUT_GAUCHE, HAUT_DROITE = (110, 95, 300, 300), (1780, 95, 1980, 300)
PERSONNAGES = {
    # nom : (dossier, préfixe, femme, pieds nus dans les chaussures, retouches)
    "f01": ("Adults/Female_Adult_01", "f001", True, True, [("flou", (110, 1240, 310, 1430)), ("flou", (1710, 1240, 1910, 1430))]),
    "f02": ("Adults/Female_Adult_02", "f002", True, True, [("flou", (170, 1132, 290, 1216)), ("flou", (1758, 1132, 1878, 1216))]),
    "f03": ("Adults/Female_Adult_03", "f003", True, True, [("tissu", (515, 725, 690, 915), (170, 0))]),
    "f08": ("Adults/Female_Adult_08", "f008", True, False, [("tissu", (870, 960, 1200, 1270), -760), ("flou", (110, 1270, 300, 1440)), ("flou", (1610, 1270, 1800, 1440)), ("flou", (1058, 1668, 1110, 1738)), ("flou", (1912, 816, 1956, 856))]),
    "f13": ("Adults/Female_Adult_13", "f019", True, False, []),
    "f17": ("Adults/Female_Adult_17", "f006", True, True, [("flou", (1060, 1110, 1160, 1200)), ("flou", (1170, 1540, 1290, 1620))]),
    "ff2": ("Adults/Female_Party_02", "f022", True, True, [("tissu", (530, 595, 650, 700), 110), ("flou", (130, 1090, 320, 1230)), ("flou", (1740, 1090, 1930, 1230))]),
    "m01": ("Adults/Male_Adult_01", "m002", False, False, []),
    "m08": ("Adults/Male_Adult_08", "m014", False, False, [("flou", (150, 14, 236, 70)), ("flou", (115, 140, 275, 240)), ("flou", (1805, 145, 1935, 248))]),
    "m09": ("Adults/Male_Adult_09", "m017", False, False, [("tissu", (890, 1070, 1200, 1400), -850), ("flou", (1080, 1600, 1260, 1720)), ("tissu", (170, 1480, 270, 1740), (150, 0)), ("flou", HAUT_GAUCHE), ("flou", HAUT_DROITE)]),
    "m11": ("Adults/Male_Adult_11", "m001", False, False, [("flou", HAUT_GAUCHE), ("flou", HAUT_DROITE)]),
    "m12": ("Adults/Male_Adult_12", "m007", False, False, [("flou", HAUT_GAUCHE), ("flou", HAUT_DROITE)]),
    "m14": ("Adults/Male_Adult_14", "m012", False, False, [("flou", (146, 16, 222, 66))]),
    "m16": ("Adults/Male_Adult_16", "m019", False, False, [("tissu", (870, 1060, 1230, 1530), -870), ("flou", HAUT_GAUCHE), ("flou", HAUT_DROITE), ("flou", (640, 1820, 720, 1920)), ("flou", (1330, 1820, 1410, 1920)), ("tissu", (985, 845, 1065, 925), (-90, 0)), ("flou", (505, 1580, 607, 1668)), ("flou", (1441, 1580, 1543, 1668))]),
    "fs2": ("Professions/Sports_Female_02", "f013", True, False, []),
    "ms4": ("Professions/Sports_Male_04", "m026", False, False, []),
    "mw1": ("Professions/Wood_Male_01", "m110", False, False, [("flou", (110, 95, 280, 280)), ("flou", (1780, 95, 1950, 280))]),
}
A = "Assets/Animations/"
MARCHES = {True: A + "all_animations_max_motextr_xy/f_walk_neutral_01.max.fbx", False: A + "all_animations_max_motextr_xy/m_walk_neutral_01.max.fbx"}
ATTENTES = {True: A + "all_animations_max_motextr_static/f_idle_neutral_01.max.fbx", False: A + "all_animations_max_motextr_static/m_idle_neutral_01.max.fbx"}
CONVERSATION = A + "all_animations_max_motextr_static/m_gestic_talk_neutral_01.max.fbx"
PAR_SECONDE = 10                        # poses par seconde, debout ; la marche garde ses 30
OS = G.OS
# Repère de Rocketbox (y vers le haut, visage vers z) -> repère local d'Unreal : x devant, y à droite, z en haut
VERS_UE = np.array([[0, 0, 1], [-1, 0, 0], [0, 1, 0]], "f8")


# ---------------------------------------------------------------- téléchargement
def telecharger():
    """Seulement les fichiers utiles, chacun vérifié par l'empreinte que donne GitHub."""
    voulus = {"LICENSE.md", "README.md", CONVERSATION, *MARCHES.values(), *ATTENTES.values()}
    for d, p, *_ in PERSONNAGES.values():
        voulus |= {f"Assets/Avatars/{d}/Export/{d.split('/')[1]}.fbx"} | {f"Assets/Avatars/{d}/Textures/{p}_{t}.tga" for t in ("body_color", "body_normal", "head_color", "head_normal", "opacity_color")}
    if all((SOURCE / v).exists() for v in voulus if "opacity" not in v):
        return
    def lire(url):
        return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "asset-list/1.0"}), timeout=180).read()
    arbre = {x["path"]: x for x in json.loads(lire(f"https://api.github.com/repos/{DEPOT}/git/trees/master?recursive=1"))["tree"]}

    def un(v):
        f = SOURCE / v
        if v not in arbre or (f.exists() and f.stat().st_size == arbre[v]["size"]):
            return
        b = lire(f"https://raw.githubusercontent.com/{DEPOT}/master/{urllib.parse.quote(v)}")
        assert hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest() == arbre[v]["sha"], f"fichier abîmé : {v}"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(un, sorted(voulus)))


# ---------------------------------------------------------------- lecture d'un .fbx binaire
def lire_fbx(chemin):
    """Arbre d'un fichier FBX : [nom, valeurs, enfants]."""
    b = chemin.read_bytes()
    assert b[:18] == b"Kaydara FBX Binary"
    grand = struct.unpack_from("<I", b, 23)[0] >= 7500
    simples, listes = {"Y": "<h", "C": "<?", "I": "<i", "F": "<f", "D": "<d", "L": "<q"}, {"f": "<f4", "d": "<f8", "l": "<i8", "i": "<i4", "b": "u1"}

    def noeud(o):
        fin, n, _ = struct.unpack_from("<QQQ" if grand else "<III", b, o)
        o += 24 if grand else 12
        k = b[o]
        nom, o, v = b[o + 1:o + 1 + k].decode("latin1"), o + 1 + k, []
        if not fin:
            return None, o
        for _ in range(n):
            t, o = chr(b[o]), o + 1
            if t in simples:
                v.append(struct.unpack_from(simples[t], b, o)[0])
                o += struct.calcsize(simples[t])
            elif t in listes:
                m, serre, c = struct.unpack_from("<III", b, o)
                v.append(np.frombuffer(zlib.decompress(b[o + 12:o + 12 + c]) if serre else b[o + 12:o + 12 + c], listes[t], m))
                o += 12 + c
            else:
                m, = struct.unpack_from("<I", b, o)
                v.append(b[o + 4:o + 4 + m])
                o += 4 + m
        enfants = []
        while o < fin:
            x, o = noeud(o)
            if x is None:
                break
            enfants.append(x)
        return [nom, v, enfants], fin
    o, r = 27, []
    while True:
        x, o = noeud(o)
        if x is None:
            return {y[0]: y for y in r}
        r.append(x)


def enfant(x, nom):
    return next((f for f in x[2] if f[0] == nom), None)


def valeur(x, nom):
    return enfant(x, nom)[1][0]


def reglages(x):
    p = enfant(x, "Properties70")
    return {q[1][0].decode("latin1"): q[1][4:] for q in p[2]} if p else {}


def objets(f):
    """Objets par numéro, noms, et liens (enfant, parent, propriété)."""
    o = {x[1][0]: x for x in f["Objects"][2]}
    return o, {i: x[1][1].split(b"\0")[0].decode("latin1") for i, x in o.items() if len(x[1]) > 1 and isinstance(x[1][1], bytes)}, [(c[1][1], c[1][2], c[1][3].decode("latin1") if len(c[1]) > 3 else "") for c in f["Connections"][2]]


def tourner(d):
    """Matrices de rotation, angles x puis y puis z en degrés (... x 3)."""
    a = np.radians(np.asarray(d, "f8"))
    c, s = np.cos(a), np.sin(a)
    u, z = np.ones(a.shape[:-1]), np.zeros(a.shape[:-1])
    m = lambda *l: np.stack(l, -1).reshape(*a.shape[:-1], 3, 3)
    return m(c[..., 2], -s[..., 2], z, s[..., 2], c[..., 2], z, z, z, u) @ m(c[..., 1], z, s[..., 1], z, u, z, -s[..., 1], z, c[..., 1]) @ m(u, z, z, z, c[..., 0], -s[..., 0], z, s[..., 0], c[..., 0])


def mouvement(chemin):
    """Orientation (images x os x 3 x 3) et place (images x os x 3) de chaque os, 30 images par seconde."""
    f = lire_fbx(chemin)
    o, nom, liens = objets(f)
    M = [i for i, x in o.items() if x[0] == "Model"]
    parent = {a: b for a, b, p in liens if a in M and b in M}
    noeuds = {a: (b, p) for a, b, p in liens if o.get(a, [""])[0] == "AnimationCurveNode" and p.startswith("Lcl")}
    courbes = {}
    for a, b, p in liens:
        if o.get(a, [""])[0] == "AnimationCurve" and b in noeuds:
            m, quoi = noeuds[b]
            courbes[m, quoi, "XYZ".index(p[-1])] = valeur(o[a], "KeyValueFloat")
    n = max(map(len, courbes.values()))
    R, T, pret = {}, {}, set()

    def poser(m):
        if m in pret:
            return
        pret.add(m)
        q = reglages(o[m])
        v = {}
        for quoi in ("Lcl Translation", "Lcl Rotation"):
            base = q.get(quoi, [0., 0., 0.])
            v[quoi] = np.stack([courbes.get((m, quoi, k), np.full(n, base[k])) for k in range(3)], 1).astype("f8")
        r = tourner(q.get("PreRotation", [0., 0., 0.])) @ tourner(v["Lcl Rotation"])
        if m in parent:
            poser(parent[m])
            p = parent[m]
            R[m], T[m] = R[p] @ r, T[p] + np.einsum("nij,nj->ni", R[p], v["Lcl Translation"])
        else:
            R[m], T[m] = r, v["Lcl Translation"]
    for m in M:
        poser(m)
    par_nom = {nom[m].replace("Bip01 ", ""): m for m in M if nom[m].startswith("Bip01 ")}
    ids = [par_nom[k] for k in OS]
    return np.stack([R[i] for i in ids], 1), np.stack([T[i] for i in ids], 1)


def silhouette(chemin):
    """Sommets, triangles par matière, poids et os au repos d'un personnage."""
    f = lire_fbx(chemin)
    o, nom, liens = objets(f)
    g = next(x for x in o.values() if x[0] == "Geometry" and enfant(x, "Vertices"))
    P = valeur(g, "Vertices").reshape(-1, 3)
    ou = {n: i for i, n in enumerate(OS)}
    W, R, T = np.zeros((len(P), len(OS))), np.zeros((len(OS), 3, 3)), np.zeros((len(OS), 3))
    cils = np.zeros(len(P))
    for a, b, _ in liens:
        if o.get(b, ["", [0, b"", b""]])[1][2:3] != [b"Cluster"] or o.get(a, [""])[0] != "Model":
            continue
        n, c = nom[a].replace("Bip01 ", ""), o[b]
        L = valeur(c, "TransformLink").reshape(4, 4).T
        monde = L @ valeur(c, "Transform").reshape(4, 4).T
        if n in ou:
            R[ou[n]], T[ou[n]] = L[:3, :3] / np.linalg.norm(L[:3, :3], axis=0), L[:3, 3]
        if "EyeBlink" in n and enfant(c, "Indexes"):
            np.add.at(cils, valeur(c, "Indexes"), valeur(c, "Weights"))
        while n not in ou:                                   # dernière phalange : avec la deuxième. Mâchoire, paupières, langue : avec la tête
            n = n[:-1] + "1" if "Finger" in n else "Head"
        if enfant(c, "Indexes"):
            np.add.at(W, (valeur(c, "Indexes"), ou[n]), valeur(c, "Weights"))
    P = P @ monde[:3, :3].T + monde[:3, 3]
    # Triangles
    k = valeur(g, "PolygonVertexIndex")
    fin = np.flatnonzero(k < 0)
    k = np.where(k < 0, ~k, k)
    debut = np.r_[0, fin[:-1] + 1]
    N = valeur(enfant(g, "LayerElementNormal"), "Normals").reshape(-1, 3) @ monde[:3, :3].T
    e = enfant(g, "LayerElementUV")
    U = valeur(e, "UV").reshape(-1, 2)[valeur(e, "UVIndex")]
    matiere = valeur(enfant(g, "LayerElementMaterial"), "Materials")
    matiere = np.broadcast_to(matiere, len(fin)) if len(matiere) == 1 else matiere
    coins, quoi = [], []
    for a, b, m in zip(debut, fin, matiere):
        for i in range(a + 1, b):
            coins.append((a, i, i + 1))
            quoi.append(m)
    noms = [nom[a] for a, b, _ in liens if o.get(a, [""])[0] == "Material"]
    coins, quoi = np.array(coins), np.array(quoi)
    garde = ~(np.array([n.endswith("opacity") for n in noms])[quoi] & (cils[k[coins]].mean(1) > .2))          # sans cils : le visage est effacé
    # L'intérieur de la bouche prend le ton des lèvres : pas de dents, pas de jour entre les lèvres. Sa place dans l'image sert aux objets portés (tenues.py)
    u = U[coins].mean(1) * (1, -1) + (0, 1)
    bouche = np.array([n.endswith("head") for n in noms])[quoi] & np.where(u[:, 1] > .80, u[:, 0] < .205, (u[:, 1] > .60) & (u[:, 0] < .13))
    if "Wood_Male" in str(chemin):
        bouche &= (u[:, 1] > .81) | (u[:, 0] < .085)
    nuque = np.array([n.endswith("head") for n in noms])[quoi] & (P[k[coins]].mean(1)[:, 2] < -3)
    bouche &= ~nuque                                         # des mèches de la nuque ont leur place tout contre celle de la bouche ; un coin qui déborde sur les matières des objets est rentré
    c = coins[nuque].ravel()
    c = c[(U[c, 1] < 1 - H.COIN[1] / 1024 + .003) & (U[c, 0] < (H.COIN[2] + 5) / 1024)]
    U[c, 0] = (H.COIN[2] + 5) / 1024
    U[coins[bouche]] = (.5, 1 - 860 / 2048)
    return P, N, U, k, coins[garde], quoi[garde], noms, W, R, T


# ---------------------------------------------------------------- mouvement d'un personnage
def adapter(Rm, Tm, R0, T0, W, P, marche):
    """Le mouvement d'un squelette donné à un autre : mêmes orientations, longueurs du personnage. Rend les matrices de peau (images x os x 3 x 4) et la vitesse de marche."""
    i = {n: k for k, n in enumerate(OS)}
    jambe = lambda T: sum(np.linalg.norm(T[..., i[a], :] - T[..., i[b], :], axis=-1).mean() for a, b in (("L Thigh", "L Calf"), ("L Calf", "L Foot")))
    T = np.zeros_like(Tm)
    T[:, 0] = Tm[:, 0] * (jambe(T0) / jambe(Tm))
    for n in OS[1:]:
        k, p = i[n], i[G.accroche(n)]
        T[:, k] = T[:, p] + np.einsum("nij,j->ni", Rm[:, p], R0[p].T @ (T0[k] - T0[p]))
    S = np.einsum("nkij,kjl->nkil", Rm, R0.transpose(0, 2, 1))
    D = T - np.einsum("nkij,kj->nki", S, T0)
    pieds = W[:, [i[f"{c} {o}"] for c in "LR" for o in ("Foot", "Toe0")]].sum(1) > .9
    Q = lambda: np.einsum("nkij,vk,vj->nvi", S, W[pieds], P[pieds]) + np.einsum("nki,vk->nvi", D, W[pieds])
    q = Q()
    vitesse = 0.
    if marche:                                               # sur place : c'est l'application qui avance, à cette vitesse exactement
        n = len(T) - 1
        vitesse = (T[-1, 0, 2] - T[0, 0, 2]) * 30 / n
        D -= (np.arange(n + 1) / n)[:, None, None] * (T[-1, 0] - T[0, 0]) * (1, 0, 1)
        q = Q()
    sol = q[:, :, 1].min(1)
    if marche:
        sol[:-1] = ndi.gaussian_filter1d(sol[:-1], .7, mode="wrap")
        sol[-1] = sol[0]
    else:
        sol = ndi.gaussian_filter1d(sol, 8, mode="nearest")
    D[:, :, 1] -= sol[:, None]
    q = Q()
    # Ce qui reste de glissement, pied posé
    glisse = 0.
    if marche:
        bas = (q[:-1, :, 1] < .5) & (q[1:, :, 1] < .5)
        d = (q[1:, :, 2] - q[:-1, :, 2]) * 30 + vitesse
        glisse = float(np.median(np.abs(d[bas])))
    return np.concatenate([VERS_UE @ S @ VERS_UE.T, (D @ VERS_UE.T)[..., None]], -1), vitesse, {"glissement_median_cm_s": round(glisse, 1), "sous_le_sol_max_cm": round(float(-q[:, :, 1].min()), 2)}


def boucler(Rm, Tm, duree, pas, depart=0.):
    """Extrait un mouvement debout qui revient sans saut à son début : fondu sur la dernière seconde. depart : en secondes, s'il en reste assez."""
    n = min(int(duree * 30), len(Rm) - 31)
    d = min(int(depart * 30), len(Rm) - 31 - n)
    Rm, Tm = Rm[d:], Tm[d:]
    f = np.clip((np.arange(n + 1) - (n - 30)) / 30, 0, 1)
    f = f * f * (3 - 2 * f)
    R, T = Rm[:n + 1].copy(), Tm[:n + 1].copy()
    # À la fin, on rejoint les poses d'avant le début, prolongées par la première
    for k in range(n - 30, n + 1):
        R[k] = (1 - f[k]) * R[k] + f[k] * Rm[0]
        T[k] = (1 - f[k]) * T[k] + f[k] * Tm[0]
        u, _, v = np.linalg.svd(R[k])
        R[k] = u @ v
    return R[::pas], T[::pas]


# ---------------------------------------------------------------- images
def peau(a):
    """Part de peau de chaque point, d'après sa couleur."""
    m, M = a.min(2), a.max(2)
    d = np.maximum(M - m, 1e-3)
    teinte = np.where(M == a[..., 0], 60 * (a[..., 1] - a[..., 2]) / d, 180)
    sat = d / np.maximum(M, 1e-3)
    p = np.clip((teinte + 2) / 6, 0, 1) * np.clip((34 - teinte) / 5, 0, 1) * np.clip((sat - .16) / .1, 0, 1) * np.clip((.78 - sat) / .1, 0, 1) * np.clip((M - .22) / .15, 0, 1)
    return ndi.gaussian_filter(ndi.median_filter(p, 5), 2)


def images(nom, d, prefixe, pieds_nus, retouches, corps):
    """Textures réduites à 1024 au plus, sans marque ; vêtements, peau et cheveux y sont gris, et leurs zones dans T_*_zones : la couleur de chacun vient de l'application.
    corps : U, k, coins, quoi, noms, W et P du personnage."""
    U, k, coins, quoi, noms, W, P = corps
    t = SOURCE / "Assets/Avatars" / d / "Textures"
    for f in sorted(t.glob(f"{prefixe}_*.tga")):
        genre = f.stem[len(prefixe) + 1:]
        i = Image.open(f)
        if genre == "body_color":
            i = i.convert("RGB")
            assert i.size == (2048, 2048)
            for facon, r, *ecart in retouches:
                if facon == "flou":
                    morceau = i.crop(r).filter(ImageFilter.GaussianBlur(11))
                else:
                    dx, dy = ecart[0] if isinstance(ecart[0], tuple) else (0, ecart[0])
                    morceau = i.crop((r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy))
                    morceau = Image.fromarray(np.uint8(np.clip(np.asarray(morceau, "f4") + ndi.gaussian_filter(contour(np.asarray(i.crop(r), "f4") - np.asarray(morceau, "f4")), (20, 20, 0)), 0, 255)))
                masque = Image.new("L", morceau.size)
                masque.paste(255, (12, 12, morceau.width - 12, morceau.height - 12))
                i.paste(morceau, r[:2], masque.filter(ImageFilter.GaussianBlur(6)))
        if genre == "head_color":
            assert i.size == (2048, 2048)
            i = Image.fromarray(np.uint8(255 * np.clip(effacer_visage(np.asarray(i.convert("RGB"), "f4") / 255, nom), 0, 1)))
        if genre == "body_normal":                           # ni broderie ni lettre en creux sous une marque effacée
            i, u = i.convert("RGB"), i.width / 2048
            for _, c, *_ in retouches:
                c = [round(v * u) for v in c]
                i.paste(i.crop(c).filter(ImageFilter.GaussianBlur(11 * u)), c[:2])
        if genre == "head_normal":                           # les plis des lèvres et des paupières aussi : il ne reste que le relief du maillage
            a = np.asarray(i.convert("RGB"), "f4")
            u = i.width / 2048
            m = zone(a.shape, [v * u for v in VISAGE], .16)[..., None]
            i = Image.fromarray(np.uint8(np.clip(a * (1 - m) + ndi.gaussian_filter(a, (60 * u, 60 * u, 0)) * m, 0, 255)))
        if genre in ("body_color", "head_color"):
            a = np.asarray(i.convert("RGB"), "f4") / 255
            p, partie = peau(a), next(m for m, x in enumerate(noms) if x.endswith(genre[:4]))
            pieces, parts, plein = H.ilots(U, coins[quoi == partie], k, W, 2048)
            z = np.zeros((2048, 2048, 4), "f4")              # haut, bas, peau, cheveux
            if genre == "body_color":
                z[..., 0], z[..., 1], z[..., 2] = H.zones_corps(a, p, pieces, parts, plein, pieds_nus, nom in H.TOUT_TISSU)
            else:
                z[..., 1], z[..., 2], z[..., 3] = H.zones_tete(a, p, nom, plein, OEIL_MW1 if nom == "mw1" else OEIL)
            a = H.lineaire(a)
            for c, (nuance, clairs) in enumerate(((.12, .8), (.15, .8), (1., .5), (.3, .45))):
                a = H.unir(a, z[..., c], plein, nuance, clairs)
            petit = lambda x, n: x.reshape(n, 2048 // n, n, 2048 // n, -1).mean((1, 3))
            a, z = H.srvb(petit(a, 1024)), petit(z, 512)
            if genre == "head_color":
                a = raccorder_cou(a, z, nom, U, P[k], coins, quoi, noms)
                H.coin(a, z, np.ones((1024, 1024, 3), "f4"))
            z[..., 3] = z[..., 3].clip(.004, 1)              # Unreal repeint les pixels tout à fait transparents d'un PNG
            Image.fromarray(np.uint8(255 * z.clip(0, 1) + .5), "RGBA").save(SORTIE / f"T_{nom}_{genre[:4]}_zones.png")
            Image.fromarray(np.uint8(255 * a + .5)).save(SORTIE / f"T_{nom}_{genre}.png")
            continue
        taille = {"body": 1024, "head": 512, "opacity": 512}[genre.split("_")[0]]
        i = i.convert("RGBA" if genre == "opacity_color" else "RGB")
        if "opacity" in genre:                               # les bords transparents prennent la couleur des mèches : pas de liseré
            a = np.asarray(i, "f4")
            w = a[..., 3:] / 255
            flou = lambda x: ndi.gaussian_filter(x, (12, 12, 0))
            c = np.where(w > .5, a[..., :3], flou(a[..., :3] * w) / np.maximum(flou(w), 1e-3))
            c = 255 * H.srvb(H.unir(H.lineaire(c / 255), np.ones(c.shape[:2], "f4"), w[..., 0] > .5, .3, .45))
            i = Image.fromarray(np.uint8(np.clip(np.concatenate([c, a[..., 3:]], 2), 0, 255)), "RGBA")
        i = i.resize((min(taille, i.width), min(taille, i.height)), Image.LANCZOS)
        if genre == "head_normal":
            a = np.asarray(i, "f4").copy() / 255
            H.coin(np.ones((1024, 1024, 3), "f4"), np.ones((512, 512, 4), "f4"), a)
            i = Image.fromarray(np.uint8(255 * a + .5))
        i.save(SORTIE / f"T_{nom}_{genre}.png")


def raccorder_cou(a, z, nom, U, P, coins, quoi, noms):
    """La peau du cou prend peu à peu le ton de celle du buste : chaque image a été ramenée au gris de son côté, la couture se verrait. a : image de la tête (1024) ; celle du corps est déjà écrite."""
    corps = [np.asarray(Image.open(SORTIE / f"T_{nom}_body_{x}.png"), "f4") / 255 for x in ("color", "zones")]
    tete, buste = (np.unique(coins[quoi == next(m for m, x in enumerate(noms) if x.endswith(g))]) for g in ("head", "body"))
    d, j = cKDTree(P[buste]).query(P[tete])
    i = np.flatnonzero(d < .05)
    j = j[i]
    ou = lambda c, n: np.clip(((U[c] * (1, -1) + (0, 1)) * n).astype(int), 0, n - 1).T
    (x, y), (u, v) = ou(tete[i], 1024), ou(buste[j], 1024)
    ici, la = (H.lineaire(ndi.uniform_filter(m[..., :3], (7, 7, 1))) for m in (a, corps[0]))
    bon = (z[y // 2, x // 2, 2] > .8) & (corps[1][v // 2, u // 2, 2] > .8)
    if bon.sum() < 8:                                        # col fermé : rien à raccorder
        return a
    ecart = np.log(la[v[bon], u[bon]] / ici[y[bon], x[bon]].clip(1e-3)).clip(-.7, .7)
    Y, X = np.mgrid[4:1024:8, 4:1024:8]
    d2 = (X[..., None] - x[bon]) ** 2 + (Y[..., None] - y[bon]) ** 2
    w = 1 / (d2 + 400.)
    champ = (w @ ecart / w.sum(-1, keepdims=True)) * np.clip(1.08 - np.sqrt(d2.min(-1)) / 170, 0, 1)[..., None] ** 1.5
    champ = ndi.zoom(champ, (8, 8, 1), order=1)
    peau_ = np.repeat(np.repeat(z[..., 2:3], 2, 0), 2, 1)
    return H.srvb(H.lineaire(a) * np.exp(champ * peau_))


# Le visage dans l'image de la tête, la même pour tous (2048) : gauche, haut, droite, bas ; la barbe du bûcheron descend plus bas ; l'œil est un disque (centre et rayon) : autour, ce sont déjà des mèches
VISAGE, BARBE, OEIL, OEIL_MW1 = (690, 390, 1358, 985), 1150, (539, 1909, 122), (387, 1468, 122)


def zone(forme, r, bord):
    """Ovale fondu, de 0 à 1."""
    y, x = np.ogrid[:forme[0], :forme[1]]
    d = (np.abs((2 * x - r[0] - r[2]) / (r[2] - r[0])) ** 2.6 + np.abs((2 * y - r[1] - r[3]) / (r[3] - r[1])) ** 2.6) ** (1 / 2.6)
    return np.clip((1 - d) / bord, 0, 1).astype("f4")


def effacer_visage(a, nom):
    """Aucun visage dans les images (docs/brief.md, règle 5) : yeux, sourcils, nez peint et bouche disparaissent sous le ton de la peau voisine. Cheveux et oreilles restent."""
    r = VISAGE[:3] + ((BARBE,) if nom == "mw1" else VISAGE[3:])
    m = zone(a.shape, r, .16)
    # Une mèche qui vient du crâne passe devant : elle se reconnaît à ce qu'elle dépasse de la zone
    sombre = ndi.gaussian_filter(a.max(2), 2) < .30
    lab, n = ndi.label(sombre)
    dehors = np.bincount(lab.ravel(), (m <= 0).ravel(), n + 1) > 4000
    dehors[0] = False
    meche = ndi.gaussian_filter(ndi.binary_dilation(dehors[lab] & (zone(a.shape, (760, 470, 1290, 960), .1) < .5), iterations=3).astype("f4"), 3)
    # Ton de la peau, d'après ce qui entoure les traits
    p = (peau(a) > .6) & (a.max(2) > .35)
    w = (p * (1 - zone(a.shape, (740, 430, 1310, r[3] - 20), .05)) * (zone(a.shape, (420, 150, 1630, 1300), .3) > 0)).astype("f4")
    petit = lambda x: ndi.zoom(x, (.125, .125, 1)[:x.ndim], order=1)
    W, C = petit(w), petit(a * w[..., None])
    s = 14
    fond = ndi.gaussian_filter(C, (s, s, 0)) + 1e-4 * C.sum((0, 1)) / max(W.sum(), 1)
    fond /= (ndi.gaussian_filter(W, s) + 1e-4)[..., None]
    fond = ndi.zoom(fond, (8, 8, 1), order=1)
    assert fond.shape == a.shape
    grain = (np.random.default_rng(90).normal(0, .010, a.shape[:2]).astype("f4"))[..., None]
    creux = np.zeros(a.shape[:2], "f4")                      # juste une ombre douce à la place des yeux et sous le nez, la même pour tous
    for x, y, rx, ry, f in ((880, 570, 75, 40, .22), (1168, 570, 75, 40, .22), (1024, 770, 60, 26, .12), (1024, 830, 85, 16, .10)):
        Y, X = np.ogrid[:a.shape[0], :a.shape[1]]
        creux += f * np.exp(-((X - x) / rx) ** 2 - ((Y - y) / ry) ** 2)
    k = (m * (1 - meche))[..., None]
    a = a * (1 - k) + np.clip(fond * (1 - creux[..., None]) + grain, 0, 1) * k
    x, y, r = OEIL_MW1 if nom == "mw1" else OEIL
    o = ((X - x) ** 2 + (Y - y) ** 2 < r * r)[..., None]     # le globe de l'œil : même ton, à l'ombre
    return np.where(o, fond[570, 1024] * .62, a).astype("f4")


def contour(ecart):
    """Prolonge à l'intérieur d'un morceau l'écart de couleur mesuré sur son bord."""
    h, l = ecart.shape[:2]
    bord = np.ones((h, l), bool)
    bord[14:-14, 14:-14] = False
    k = ndi.distance_transform_edt(~bord, return_distances=False, return_indices=True)
    doux = ndi.uniform_filter(ecart, (9, 9, 0))
    return doux[k[0], k[1]]


# ---------------------------------------------------------------- un personnage
def sources():
    """Les cinq mouvements enregistrés : la marche et l'attente de chacun, la parole."""
    return {s: mouvement(SOURCE / f) for s, f in MARCHES.items()}, {s: mouvement(SOURCE / f) for s, f in ATTENTES.items()}, mouvement(SOURCE / CONVERSATION)


def mouvements(corps, femme, rang, marche, calme, paroles, seuls=G.GESTES):
    """Toutes les poses d'un personnage, dans l'ordre de gestes.GESTES : les poses, (première ligne, durée, vitesse) et un contrôle par geste."""
    pas = 30 // PAR_SECONDE
    al = np.random.default_rng(900 + rang)
    style = al.uniform(.55, .95) if femme else al.uniform(.80, 1.30), al.uniform(-1.5, 3.5), al.uniform(-3, 6), al.uniform(.6, 1.5)
    extrait = lambda duree: boucler(*calme[femme], duree, pas, al.uniform(0, 20))
    lignes, bandes, notes = [], [], {}
    for geste in seuls:
        if geste.startswith("assis") or geste == "attable":
            Rm, _ = boucler(*paroles, 14, pas, 4.) if geste == "assis_parle" else extrait(11)
            q, v, note = asseoir(corps, Rm, geste, 90 + rang)
        else:
            if geste.startswith("marche"):
                Rm, Tm = marche[femme]
                Rm = G.ancrer(corps, G.allure(corps, Rm, Tm, style), Tm)
                if geste != "marche":
                    Rm, Tm = getattr(G, geste)(corps, Rm, Tm, np.linspace(0, 1, len(Rm)))
                    Rm[-1] = Rm[0]                           # le dernier instant est le premier
            elif geste in ("attend", "parle"):
                Rm, Tm = boucler(*(calme[femme] if geste == "attend" else paroles), 14 if geste == "attend" else 20, pas)
            else:
                Rm, Tm = G.debout(corps, geste, *extrait(11))
            q, v, note = adapter(Rm, Tm, corps.R0, corps.T0, corps.W, corps.P, geste.startswith("marche"))
        bandes.append((sum(map(len, lignes)), len(q) - 1, v))
        lignes.append(q)
        notes[geste] = note
    return np.concatenate(lignes).astype("<f2"), bandes, notes       # lignes x os x 3 x 4


def lire_corps(d):
    P, N, U, k, coins, quoi, noms, W, R0, T0 = silhouette(SOURCE / "Assets/Avatars" / d / "Export" / f"{d.split('/')[1]}.fbx")
    oublies = W.sum(1) < .01                                 # un sommet oublié suit son voisin
    if oublies.any():
        W[oublies] = W[~oublies][cKDTree(P[~oublies]).query(P[oublies])[1]]
    W /= W.sum(1, keepdims=True)
    W4, code = quatre_os(W)
    return P, N, U, k, coins, quoi, noms, W, code, G.Corps(R0, T0, W4, P)


def personnages(seuls=()):
    SORTIE.mkdir(parents=True, exist_ok=True)
    enregistres = sources()
    H.etoffes(SORTIE / "T_etoffes.png")
    bilan, tetes, blocs = {}, [], []
    for rang, (nom, (d, prefixe, femme, pieds_nus, retouches)) in enumerate(PERSONNAGES.items()):
        if seuls and nom not in seuls:
            continue
        P, N, U, k, coins, quoi, noms, W, code, corps = lire_corps(d)
        R0, T0 = corps.R0, corps.T0
        poses, bandes, notes = mouvements(corps, femme, rang, *enregistres)
        # Maillage : un sommet par position, normale et place dans l'image
        parties = []
        V = P @ VERS_UE.T / 100
        gl = lambda a: a[:, [0, 2, 1]]
        numero = {x: next((m for m, y in enumerate(noms) if y.endswith(x)), -1) for x in ("body", "head")}
        ajouts = H.objets(nom, femme, P, U, k, coins, quoi, numero["head"], numero["body"], W, R0, T0)
        couvert = H.cacher_sous_pareo(P, k, coins, W, T0) & (femme and nom not in H.SANS_PAREO) & (quoi == numero["body"])
        for m in np.unique(quoi):
            c, etat = coins[quoi == m].reshape(-1), np.repeat(couvert[quoi == m] * H.SOUS_PAREO, 3)
            cle = np.c_[k[c], np.round(U[c] * 8192), np.round(N[c] * 64), etat].astype("i8")
            _, premier, tri = np.unique(cle, axis=0, return_index=True, return_inverse=True)
            c, etat = c[premier], etat[premier]
            n = N[c] @ VERS_UE.T
            s = k[c]
            x = {"nom": noms[m].split("_")[-1], "sommets": gl(V[s]), "triangles": tri.reshape(-1, 3), "normales": gl(n), "uv": np.c_[U[c][:, 0], 1 - U[c][:, 1]], "uv1": code[s][:, :2] + np.c_[64. * etat, 0 * etat], "uv2": code[s][:, 2:]}
            if m == numero["head"]:
                Po, No, Uo, To, Wo, etat = ajouts
                co = quatre_os(Wo)[1]
                x["triangles"] = np.r_[x["triangles"], To + len(s)]
                x |= {c: np.r_[x[c], y] for c, y in (("sommets", gl(Po @ VERS_UE.T / 100)), ("normales", gl(No @ VERS_UE.T)), ("uv", Uo), ("uv1", co[:, :2] + np.c_[64. * etat, 0 * etat]), ("uv2", co[:, 2:]))}
            parties.append(x)
        ecrire_glb(SORTIE / f"{nom}.glb", parties)
        images(nom, d, prefixe, pieds_nus, retouches, (U, k, coins, quoi, noms, W, P))
        haut = float(V[:, 2].max())
        tetes.append((nom, femme, poses.shape, bandes, haut, sum(1 << e - 1 for e in range(1, 8) if (ajouts[5] == e).any()) | H.FLEURI * (nom in H.FLEURIS)))
        blocs.append(poses.tobytes())
        bilan[nom] = {"source": d, "triangles": len(coins), "triangles_objets": len(ajouts[3]), "taille_m": round(float(np.ptp(V[:, 2])), 2), "vitesse_marche_m_s": round(bandes[0][2] / 100, 2), **notes}
        print(nom, json.dumps(bilan[nom], ensure_ascii=False), flush=True)
    if seuls:
        return
    # « TPOS », version, nombre, os, mouvements ; puis par personnage nom, femme, lignes, hauteur, objets qu'il peut porter, et ses mouvements (première ligne, durée en lignes, m/s) ; puis les poses en demi-flottants, os par os
    sortie = PROJET_UE / "Content" / "Donnees" / "vie_poses.bin"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with open(sortie, "wb") as f:
        f.write(struct.pack("<4s4I", b"TPOS", 2, len(tetes), len(OS), len(G.GESTES)))
        for nom, femme, forme, bandes, h, porte in tetes:
            f.write(struct.pack("<8s2IfI", nom.encode(), int(femme), forme[0], h, porte) + b"".join(struct.pack("<2If", a, n, v / 100) for a, n, v in bandes))
        for b in blocs:
            f.write(b)
    sortie.with_name("licence_rocketbox.txt").write_bytes((SOURCE / "LICENSE.md").read_bytes())             # la licence MIT accompagne l'application
    r = {"bibliotheque": f"https://github.com/{DEPOT}", "licence": "MIT, Copyright (c) 2020 Microsoft", "poses_mo": round(sortie.stat().st_size / 1e6, 1), "images_mo": round(sum(x.stat().st_size for x in SORTIE.glob("*.png")) / 1e6), "personnages": bilan}
    (RAPPORTS / "personnages.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")


def quatre_os(W):
    """Quatre os par sommet, au plus : leurs poids, et « numéro + poids » dans un seul nombre."""
    o = np.argsort(-W, 1)[:, :4]
    w = np.take_along_axis(W, o, 1)
    w /= w.sum(1, keepdims=True)
    W4 = np.zeros_like(W)
    np.put_along_axis(W4, o, w, 1)
    return W4, (o + np.minimum(w, .999)).astype("f4")


def asseoir(corps, Rm, geste, graine):
    """Poses assises, prêtes à écrire, et leur contrôle : semelles et assise, en cm."""
    R, T = G.assoir(corps, Rm, geste, graine)
    S, D = G.matrices(corps, R, T)
    V = G.poser(corps, R[::7], T[::7])
    pieds = corps.W[:, [G.I[f"{c} {o}"] for c in "LR" for o in ("Foot", "Toe0")]].sum(1) > .9
    siege = (corps.W[:, 0] > .5) & (corps.P[:, 1] < corps.T0[0, 1])
    note = {"semelles_cm": [round(float(x), 1) for x in (V[:, pieds, 1].min(1).min(), V[:, pieds, 1].min(1).max())], "assise_cm": round(float(np.percentile(V[:, siege, 1], 1)), 1)}
    return np.concatenate([VERS_UE @ S @ VERS_UE.T, (D @ VERS_UE.T)[..., None]], -1), 0., note


if __name__ == "__main__":
    demandes = sys.argv[1:] or ["telecharger", "personnages"]
    if "telecharger" in demandes:
        telecharger()
    noms_ = [x for x in demandes if x in PERSONNAGES]           # quelques-uns seulement : pour essayer, sans écrire vie_poses.bin
    if "personnages" in demandes or noms_:
        personnages(noms_)
