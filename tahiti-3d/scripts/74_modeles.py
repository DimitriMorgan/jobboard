"""Prépare les modèles de végétation et de mobilier que l'application instancie par dizaines de milliers.

Usage : python scripts/74_modeles.py [telecharger] [inspecter] [produire] [planche]
Sans argument : tout. Les modèles libres viennent de Poly Haven (CC0) ; les cocotiers et le palmier de
jardin, faute de modèle libre, sont construits ici.
"""
import datetime
import hashlib
import json
import os
import shutil
import struct
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("NUMBA_NUM_THREADS", "4")

import numba
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from commun import BRUT, DONNEES, PRODUITS

MODELES = BRUT / "modeles"
MANIFESTE = MODELES / "manifeste.json"
SORTIE = PRODUITS / "modeles"
PLANCHE = DONNEES.parent / "tmp" / "modeles" / "planche.png"
API = "https://api.polyhaven.com/files/"
LICENCE = "CC0 1.0 (Poly Haven)"
# Volontairement anonyme : rien ne doit désigner le projet ni une personne auprès d'un service tiers.
AGENT = {"User-Agent": "asset-list/1.0"}
IDS = ["island_tree_01", "island_tree_02", "island_tree_03", "jacaranda_tree", "tree_small_02", "pachira_aquatica_01",
       "searsia_burchellii", "searsia_lucida", "shrub_01", "shrub_02", "shrub_03", "shrub_04", "fern_02",
       "grass_medium_01", "grass_bermuda_01", "street_lamp_01", "street_lamp_02", "modular_electricity_poles",
       "modular_chainlink_fence", "covered_car"]
VERROU = threading.Lock()       # le manifeste est relu puis réécrit : un seul fil à la fois


def noter(cle, infos):
    with VERROU:
        m = json.loads(MANIFESTE.read_text(encoding="utf-8")) if MANIFESTE.exists() else {}
        m[cle] = m.get(cle, {}) | infos
        MANIFESTE.write_text(json.dumps(m, indent=1, ensure_ascii=False), encoding="utf-8")


def lire_url(url, debut=0):
    e = AGENT | ({"Range": f"bytes={debut}-"} if debut else {})
    return urllib.request.urlopen(urllib.request.Request(url, headers=e), timeout=60)


def empreinte(chemin):
    h = hashlib.md5()
    with open(chemin, "rb") as f:
        while bloc := f.read(1 << 22):
            h.update(bloc)
    return h.hexdigest()


def recuperer(fichier):
    """Un fichier, repris là où il s'était arrêté et accepté seulement si son md5 est le bon."""
    dest, url, md5 = fichier
    if dest.exists() and empreinte(dest) == md5:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for essai in range(6):
        try:
            debut = part.stat().st_size if part.exists() else 0
            with lire_url(url, debut) as r, open(part, "ab" if r.status == 206 else "wb") as f:
                while bloc := r.read(1 << 20):
                    f.write(bloc)
            if empreinte(part) != md5:
                part.unlink()
                raise OSError("md5 faux")
            part.replace(dest)
            return
        except OSError as e:
            if essai == 5:
                raise
            print("nouvel essai :", dest.name, e, flush=True)
            time.sleep(2 ** essai)


def fichiers_de(ident):
    """Le glTF 2k et ses pièces, plus la carte d'opacité : Poly Haven la sert à part, le glTF ne la cite pas."""
    with lire_url(API + ident) as r:
        d = json.load(r)
    g = d["gltf"]["2k"]["gltf"]
    liste = {f"{ident}_2k.gltf": g} | g["include"]
    for cle, v in d.items():
        if cle.lower() in ("alpha", "opacity", "leaves_alpha", "posts_alpha", "wire_alpha"):
            f = v["2k"]["png"]
            liste["textures/" + f["url"].rsplit("/", 1)[1]] = f
    dossier = (MODELES / ident).resolve()
    for nom in liste:  # les noms viennent du réseau : aucun ne doit sortir du dossier
        if not (dossier / nom).resolve().is_relative_to(dossier):
            raise ValueError("chemin refusé : " + nom)
    noter(ident, {"source": "https://polyhaven.com/a/" + ident, "licence": LICENCE,
                  "recupere_le": datetime.datetime.now(datetime.UTC).isoformat(),
                  "fichiers": {n: {"url": f["url"], "octets": f["size"], "md5": f["md5"]} for n, f in liste.items()}})
    return [(dossier / n, f["url"], f["md5"]) for n, f in liste.items()]


def telecharger():
    MODELES.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as fils:
        tout = [f for liste in fils.map(fichiers_de, IDS) for f in liste]
        for i, _ in enumerate(fils.map(recuperer, tout), 1):
            if i % 20 == 0 or i == len(tout):
                print(f"{i}/{len(tout)} fichiers vérifiés", flush=True)
    print(f"{sum(f[0].stat().st_size for f in tout) / 1e6:.0f} Mo dans {MODELES}")


# ---------------------------------------------------------------- lecture et inspection des modèles libres
TYPES = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
# Ces fichiers alignent plusieurs sujets côte à côte : un GLB chacun.
PAR_NOEUD = ["fern_02", "grass_medium_01", "grass_bermuda_01", "searsia_burchellii", "searsia_lucida",
             "shrub_02", "shrub_03"]
PAR_VIDE = ["shrub_01", "shrub_04"]     # un seul objet, mais plusieurs touffes séparées par du vide


def accesseur(d, b, i):
    a = d["accessors"][i]
    v = d["bufferViews"][a["bufferView"]]
    k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    t = np.dtype(TYPES[a["componentType"]])
    pas = v.get("byteStride", k * t.itemsize)
    debut = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    brut = np.frombuffer(b, "u1", (a["count"] - 1) * pas + k * t.itemsize, debut)
    if pas != k * t.itemsize:
        brut = brut[(np.arange(a["count"])[:, None] * pas + np.arange(k * t.itemsize)).ravel()]
    return np.frombuffer(brut.tobytes(), t).reshape(-1, k)


def rotation(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def lire_noeuds(ident):
    """Objets du fichier, placés comme dans la scène : {nom: [parties]}. La mosaïque d'UV est cuite dans
    les coordonnées, pour ne pas dépendre de l'extension KHR_texture_transform à l'import."""
    d = json.loads((MODELES / ident / f"{ident}_2k.gltf").read_text(encoding="utf-8"))
    b = (MODELES / ident / d["buffers"][0]["uri"]).read_bytes()
    objets = {}
    for n in d["nodes"]:
        if "mesh" not in n:
            continue
        assert "children" not in n and "matrix" not in n, "hiérarchie non prévue : " + ident
        R, S, T = rotation(n.get("rotation", [0, 0, 0, 1])), np.array(n.get("scale", [1, 1, 1])), np.array(n.get("translation", [0, 0, 0]))
        parties = []
        for p in d["meshes"][n["mesh"]]["primitives"]:
            m = d["materials"][p["material"]]
            info = m["pbrMetallicRoughness"].get("baseColorTexture", {})
            tt = info.get("extensions", {}).get("KHR_texture_transform", {})
            uv = accesseur(d, b, p["attributes"][f"TEXCOORD_{tt.get('texCoord', info.get('texCoord', 0))}"]).astype("f8")
            if tt:
                c, s = np.cos(tt.get("rotation", 0)), np.sin(tt.get("rotation", 0))
                uv = (uv * tt.get("scale", [1, 1])) @ np.array([[c, -s], [s, c]]) + tt.get("offset", [0, 0])
            P = accesseur(d, b, p["attributes"]["POSITION"]) @ (R * S).T + T
            N = accesseur(d, b, p["attributes"]["NORMAL"]) @ (R / S).T
            N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
            parties.append({"mat": matiere(ident, d, m), "P": P.astype("f4"), "N": N.astype("f4"), "uv": uv.astype("f4"),
                            "I": accesseur(d, b, p["indices"]).astype("i8").reshape(-1, 3)})
        objets[n["name"]] = parties
    return objets


def matiere(ident, d, m):
    """Matière du glTF d'origine, complétée de sa carte d'opacité."""
    def image(info):
        return d["images"][d["textures"][info["index"]]["source"]]["uri"].rsplit("/", 1)[1] if info else None
    pbr = m["pbrMetallicRoughness"]
    couleur = image(pbr.get("baseColorTexture"))
    base = couleur.replace("_diff_2k.jpg", "")
    alpha = next((f"{base}_{s}_2k.png" for s in ("alpha", "opacity") if (MODELES / ident / "textures" / f"{base}_{s}_2k.png").exists()), None)
    nom = m["name"]
    if "glass" in nom:
        mode, role = "BLEND", "verre"
    elif nom.endswith(("_leaves", "_twigs")) and alpha:
        mode, role = "MASK", "feuille masquée"
    elif nom.endswith("_wire"):
        mode, role = "MASK", "grillage masqué"
    elif m.get("alphaMode") in ("MASK", "BLEND") or ident in ("shrub_01", "shrub_02", "shrub_03", "shrub_04", "fern_02"):
        mode, role = "MASK", "herbe masquée" if "grass" in ident else "feuille masquée"
    else:
        mode = "OPAQUE"
        role = next((r for c, r in (("trunk", "écorce"), ("bark", "écorce"), ("branches", "branches"), ("bulb", "ampoule"), ("lamp", "métal"),
                                    ("pole", "métal et pièces"), ("fence", "métal"), ("car", "bâche et roues"), ("tree", "écorce"),
                                    ("searsia", "écorce")) if c in nom), "opaque")
    # Une herbe posée sur des cartes découpées : l'alpha sert même si le glTF d'origine ne le dit pas
    if "grass" in ident:
        mode, role = "MASK", "herbe masquée"
    return {"nom": nom, "role": role, "mode": mode, "source": ident, "couleur": couleur,
            "alpha": alpha if mode != "OPAQUE" else None, "normale": image(m.get("normalTexture")),
            "orm": image(pbr.get("metallicRoughnessTexture")), "metal": pbr.get("metallicFactor", 1)}


def fusionner(listes):
    """Regroupe par matière les parties de plusieurs objets."""
    r = {}
    for p in (p for liste in listes for p in liste):
        r.setdefault(p["mat"]["nom"], []).append(p)
    parties = []
    for v in r.values():
        decalage = np.cumsum([0] + [len(p["P"]) for p in v[:-1]])
        parties.append({"mat": v[0]["mat"], "I": np.concatenate([p["I"] + k for p, k in zip(v, decalage)])}
                       | {c: np.concatenate([p[c] for p in v]) for c in ("P", "N", "uv")})
    return parties


def extraire(p, garde):
    """Sous-maillage des triangles `garde`, sans sommets orphelins."""
    I = p["I"][garde]
    u, i = np.unique(I, return_inverse=True)
    return {"mat": p["mat"], "P": p["P"][u], "N": p["N"][u], "uv": p["uv"][u], "I": i.reshape(-1, 3)}


def morceaux(p):
    """Morceaux connexes d'un maillage (sommets confondus soudés) : sommets soudés, morceau de chaque triangle, de chaque sommet."""
    u, i = np.unique(np.round(p["P"], 4), axis=0, return_inverse=True)
    J = i.ravel()[p["I"]]
    r, c = np.r_[J[:, 0], J[:, 1]], np.r_[J[:, 1], J[:, 2]]
    lab = connected_components(coo_matrix((np.ones(len(r)), (r, c)), shape=(len(u),) * 2), directed=False)[1]
    return u, lab[J[:, 0]], lab


def separer_par_vide(p):
    """Touffes d'un même objet : les morceaux connexes dont les étendues en x ne se touchent pas."""
    u, tri, lab = morceaux(p)
    n = lab.max() + 1
    mini, maxi = np.full(n, np.inf), np.full(n, -np.inf)
    np.minimum.at(mini, lab, u[:, 0])
    np.maximum.at(maxi, lab, u[:, 0])
    groupe, g, bord = np.zeros(n, int), -1, -np.inf
    for k in np.argsort(mini):
        if mini[k] > bord + .01:
            g += 1
        bord = max(bord, maxi[k])
        groupe[k] = g
    t = groupe[tri]
    # les miettes (quelques brindilles isolées) ne font pas une variante
    return [extraire(p, t == k) for k in range(g + 1) if (t == k).sum() > .02 * len(t)]


def sans_sable(ident, parties):
    """Les arbres « island » sont scannés avec leur plage : ce disque de sable clair n'a rien à faire sur un trottoir."""
    for k, p in enumerate(parties):
        if p["mat"]["nom"] != ident:
            continue
        im = np.asarray(Image.open(MODELES / ident / "textures" / p["mat"]["couleur"]).convert("L"), "f4")
        a = gaussian_filter(im, 14)     # lissé : le grain du sable a des creux sombres qui laisseraient des miettes
        c = (p["uv"][p["I"]].mean(1) % 1 * a.shape[::-1]).astype(int)
        sable = (p["P"][p["I"]][:, :, 1].mean(1) < .14) & (a[c[:, 1], c[:, 0]] > 105)
        reste = extraire(p, ~sable)
        lab = morceaux(reste)[1]
        parties[k] = extraire(reste, np.bincount(lab)[lab] > 300)     # et les confettis qui subsistent
    return parties


def variantes_de(ident):
    """[(suffixe, parties)] et le nombre d'objets du fichier."""
    objets = lire_noeuds(ident)
    if ident in PAR_NOEUD:
        v = [(n.removeprefix(ident + "_").removesuffix("_LOD0"), o) for n, o in sorted(objets.items())]
    elif ident in PAR_VIDE:
        v = [(chr(97 + k), [p]) for k, p in enumerate(separer_par_vide(fusionner(objets.values())[0]))]
    elif ident == "pachira_aquatica_01":
        v = [(s, fusionner(o for n, o in objets.items() if n.endswith("_" + s))) for s in "abcd"]
    elif ident == "modular_electricity_poles":
        # trois poteaux déjà équipés ; le reste du fichier est une boîte de pièces détachées
        v = [(s, fusionner(o for n, o in objets.items() if n.startswith(f"preset_{s}_"))) for s in ("01", "02", "03")]
    elif ident == "modular_chainlink_fence":
        v = []
        for suffixe, panneau, long in (("2m", "modular_chainlink_fence_double", 2), ("1m", "modular_chainlink_fence", 1)):
            pan, poteau = fusionner([objets[panneau]]), fusionner([objets["modular_chainlink_post_middle"]])
            for liste, x in ((pan, None), (poteau, 0)):
                bas = min(p["P"][:, 0].min() for p in liste)
                for p in liste:   # poteau à l'origine, panneau vers +X : on répète tous les `long` mètres
                    if x is None:
                        p["P"] = p["P"] + np.float32((-bas + .03, 0, -np.average(p["P"][:, 2])))
                    else:
                        c = (p["P"].max(0) + p["P"].min(0)) / 2
                        p["P"] = p["P"] - np.float32((c[0], 0, c[2]))
            v.append((suffixe, fusionner([pan, poteau])))
    else:
        v = [("", fusionner(objets.values()))]
        if ident.startswith("island_tree"):
            v = [("", sans_sable(ident, v[0][1]))]
    return v, len(objets)


def pied(ident, parties):
    """Point du fichier d'origine qui deviendra (0, 0, 0)."""
    P = np.concatenate([p["P"] for p in parties])
    bas, haut = P.min(0), P.max(0)
    y = bas[1] if abs(bas[1]) > .06 else 0.
    if ident == "modular_chainlink_fence":
        return np.array([0, y, 0])
    if ident == "street_lamp_02":          # lanterne murale : l'origine est sur le mur, au bas de la console
        return np.array([(bas[0] + haut[0]) / 2, bas[1], bas[2]])
    if ident == "covered_car":
        return np.array([(bas[0] + haut[0]) / 2, y, (bas[2] + haut[2]) / 2])
    # le tronc quand il a sa matière, sinon tout ce qui touche le sol
    tronc = [p["P"] for p in parties if p["mat"]["role"] in ("écorce", "métal", "métal et pièces")]
    Q = np.concatenate(tronc) if tronc else P
    Q = Q[Q[:, 1] < Q[:, 1].min() + max(.03 * (haut[1] - bas[1]), .02)]
    c = (Q.min(0) + Q.max(0)) / 2
    return np.array([c[0], y, c[2]])


def inspecter():
    for ident in IDS:
        v, objets = variantes_de(ident)
        liste = {}
        for suffixe, parties in v:
            P = np.concatenate([p["P"] for p in parties])
            liste[suffixe or "a"] = {"triangles": {p["mat"]["nom"]: len(p["I"]) for p in parties},
                                     "dimensions_m": np.round(np.ptp(P, axis=0).astype(float), 3).tolist(),
                                     "pied_dans_le_fichier": np.round(pied(ident, parties).astype(float), 3).tolist()}
        noter(ident, {"objets_dans_le_fichier": objets, "variantes": liste})
        print(ident, ":", objets, "objets,", len(v), "variantes,", sum(sum(x["triangles"].values()) for x in liste.values()), "triangles")


# ---------------------------------------------------------------- palmiers construits
def unite(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


class Maillage:
    """Accumule les morceaux d'une matière."""

    def __init__(self):
        self.P, self.uv, self.I, self.n = [], [], [], 0

    def ajouter(self, P, uv, I, dessus=None):
        """`dessus` : direction vers laquelle les faces doivent regarder (limbes des folioles)."""
        P, I = np.asarray(P, "f8"), np.asarray(I, "i8")
        if dessus is not None:
            n = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
            I = np.where((n @ dessus < 0)[:, None], I[:, ::-1], I)
        self.P.append(P)
        self.uv.append(np.asarray(uv, "f8"))
        self.I.append(I + self.n)
        self.n += len(P)

    def partie(self, nom, role):
        P, I = np.concatenate(self.P), np.concatenate(self.I)
        f = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]])
        N = np.zeros_like(P)
        for k in range(3):
            np.add.at(N, I[:, k], f)
        mat = {"nom": nom, "role": role, "mode": "OPAQUE", "source": "palmier", "couleur": f"palmier_{nom}_couleur.png",
               "alpha": None, "normale": f"palmier_{nom}_normale.png", "orm": f"palmier_{nom}_orm.png", "metal": 0}
        return {"mat": mat, "P": P.astype("f4"), "N": unite(N).astype("f4"), "uv": np.concatenate(self.uv).astype("f4"), "I": I}


def tube(m, C, r, cotes, u_tours=1.0, v_pas=1.0):
    """Surface de révolution le long de la ligne C (n x 3), rayons r ; le dernier méridien est doublé pour l'UV."""
    n = len(C)
    T = unite(np.gradient(C, axis=0))
    ref = np.where(np.abs(T[:, 0:1]) < .9, np.array([[1., 0, 0]]), np.array([[0, 0, 1.]]))
    A = unite(ref - T * (ref * T).sum(1, keepdims=True))
    B = np.cross(T, A)
    a = np.linspace(0, 2 * np.pi, cotes + 1)
    P = C[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * A[:, None] + np.sin(a)[None, :, None] * B[:, None])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
    uv = np.stack(np.broadcast_arrays(a[None, :] / (2 * np.pi) * u_tours, s[:, None] / v_pas), -1)
    k = np.arange((n - 1) * (cotes + 1)).reshape(n - 1, cotes + 1)[:, :-1].ravel()
    w = cotes + 1
    I = np.concatenate([np.stack([k, k + 1, k + w + 1], 1), np.stack([k, k + w + 1, k + w], 1)])
    m.ajouter(P.reshape(-1, 3), uv.reshape(-1, 2), I)


def palme(rachis, folioles, al, base, azimut, lever, chute, longueur, n_fol, l_fol, pendant, relever, roulis):
    """Une palme pennée. Le rachis part à `lever` radians de l'horizontale et retombe de `chute` sur sa longueur ;
    chaque foliole est une lame en trois triangles, pliée en son milieu par son poids."""
    n = 22
    s = np.linspace(0, 1, n)
    el = lever - chute * s ** 1.5
    az = azimut + al.uniform(-.12, .12) * s ** 2
    T = np.stack([np.cos(el) * np.cos(az), np.sin(el), np.cos(el) * np.sin(az)], 1)
    C = base + np.r_[[[0, 0, 0]], np.cumsum(T[:-1] * longueur / (n - 1), axis=0)]
    S = np.stack([-np.sin(az), np.zeros(n), np.cos(az)], 1)
    U = unite(np.cross(S, T))
    k = np.cos(roulis * s ** 2)[:, None], np.sin(roulis * s ** 2)[:, None]    # le bout de la palme se met de chant
    S, U = S * k[0] + U * k[1], U * k[0] - S * k[1]
    tube(rachis, C, (.055 * (1 - s) ** 1.3 + .006) * min(1, longueur / 3), 5)

    def en(x, a):
        return np.array([np.interp(x, s, a[:, j]) for j in range(3)])

    for cote in (-1, 1):
        for i in range(n_fol):
            x = .17 + .82 * (i + al.uniform(.2, .8)) / n_fol
            p, t, lat, haut = en(x, C), unite(en(x, T)), unite(en(x, S)), unite(en(x, U))
            lg = l_fol * (.45 + .55 * np.sin(np.pi * min(1, x * .95)) ** .5) * al.uniform(.85, 1.12) * (1 - .45 * x ** 5)
            avant = np.radians(28 + 45 * x ** 2) + al.uniform(-.08, .08)
            d1 = unite(np.cos(avant) * cote * lat + np.sin(avant) * t + (relever + al.uniform(-.18, .18)) * haut)
            d2 = unite(d1 + np.array([0, -pendant * al.uniform(.7, 1.3), 0]))
            large = unite(np.cross(haut, d1)) * .033 * min(1, l_fol / .8)
            milieu = p + d1 * lg * .52
            bout = milieu + d2 * lg * .48
            m2 = unite(np.cross(haut, d2)) * np.linalg.norm(large) * .8
            if np.dot(m2, large) < 0:
                m2 = -m2
            P = [p - large * .4, p + large * .4, milieu - m2, milieu + m2, bout]
            folioles.ajouter(P, [[.3, 0], [.7, 0], [0, .52], [1, .52], [.5, 1]], [[0, 1, 3], [0, 3, 2], [2, 3, 4]], dessus=haut)


def noix(m, centre, rayons, al):
    t = (1 + 5 ** .5) / 2
    V = unite(np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
                        [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], "f8"))
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    V = list(V)
    milieux = {}

    def mi(a, b):
        cle = (min(a, b), max(a, b))
        if cle not in milieux:
            milieux[cle] = len(V)
            V.append(unite(V[a] + V[b]))
        return milieux[cle]

    I = []
    for a, b, c in F:
        ab, bc, ca = mi(a, b), mi(b, c), mi(c, a)
        I += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
    V = np.array(V)
    uv = np.stack([V[:, 0] * .5 + .5 + al.uniform(0, 1), V[:, 1] * .5 + .5], 1)
    m.ajouter(centre + V * rayons, uv, I)


def palmier(graine, hauteur, rayon_tronc, penche, n_palmes, l_palme, n_fol, l_fol, n_seches, n_noix):
    al = np.random.default_rng(graine)
    tronc, vertes, seches, fruits = Maillage(), Maillage(), Maillage(), Maillage()
    # Stipe : part penché puis se redresse ; bourrelet au pied ; cicatrices annulaires en relief
    anneau = max(.06, hauteur * .011)
    n = int(hauteur / anneau) * 3 + 1
    s = np.linspace(0, 1, n)
    az = al.uniform(0, 2 * np.pi)
    ecart = penche * (1 - (1 - s) ** 2) + .05 * np.sin(s * 5 + al.uniform(0, 6)) * s * (1 - s) * 2
    C = np.stack([ecart * np.cos(az), s * hauteur, ecart * np.sin(az)], 1)
    r = rayon_tronc * (.82 + .25 * (1 - s) + .9 * np.exp(-s * hauteur / (rayon_tronc * 2.6)))
    r *= 1 + .07 * np.tile([1., 0, -.25], n)[:n]
    tube(tronc, C, r, 14, u_tours=2, v_pas=1.)
    sommet = C[-1]
    # Manchon fibreux sous la couronne
    y = np.linspace(-.04, .5, 6) * l_palme / 3.8
    tube(vertes, sommet + np.stack([0 * y, y, 0 * y], 1), rayon_tronc * np.array([.95, 1.45, 1.4, 1.1, .7, .15]), 12, u_tours=2, v_pas=.6)
    e = l_palme / 3.8
    for i in range(n_palmes):
        age = i / (n_palmes - 1)                       # 0 : flèche du coeur, 1 : la plus basse
        a = i * 2.39996 + al.uniform(-.2, .2)          # angle d'or : pas deux palmes l'une sur l'autre
        base = sommet + np.array([np.cos(a) * rayon_tronc, (.75 - .55 * age) * e, np.sin(a) * rayon_tronc])
        lever = np.radians(82 - 92 * age ** .85) + al.uniform(-.1, .1)
        palme(vertes, vertes, al, base, a, lever, np.radians(45 + 55 * np.sin(np.pi * (.15 + .7 * age))),
              l_palme * (.72 + .28 * min(1, age * 2.5)) * al.uniform(.92, 1.06), n_fol, l_fol,
              pendant=.35 + .9 * age, relever=.55 - .7 * age, roulis=al.uniform(-1.1, 1.1))
    for i in range(n_seches):
        a = i * 2 * np.pi / n_seches + al.uniform(-.5, .5)
        base = sommet + np.array([np.cos(a) * rayon_tronc * 1.2, -.05, np.sin(a) * rayon_tronc * 1.2])
        palme(seches, seches, al, base, a, np.radians(al.uniform(-25, 5)), np.radians(al.uniform(60, 75)), l_palme * al.uniform(.65, .85),
              int(n_fol * .5), l_fol * .75, pendant=1.6, relever=-.45, roulis=al.uniform(-2, 2))
    for i in range(n_noix):
        g = i % 3                                       # trois régimes
        a = g * 2.1 + az + al.uniform(-.45, .45)
        d = rayon_tronc + al.uniform(.12, .38)
        c = sommet + np.array([np.cos(a) * d, al.uniform(-.55, -.12), np.sin(a) * d])
        noix(fruits, c, np.array([.12, .15, .12]) * al.uniform(.85, 1.1), al)
        tige = np.linspace(0, 1, 4)[:, None]
        tube(fruits, sommet + [0, .12, 0] + (c + [0, .1, 0] - sommet - [0, .12, 0]) * tige, np.full(4, .012), 3)
    parties = [tronc.partie("Tronc", "écorce"), vertes.partie("Palme", "feuille (géométrie pleine, double face)")]
    if n_seches:
        parties.append(seches.partie("PalmeSeche", "feuille sèche (géométrie pleine, double face)"))
    if n_noix:
        parties.append(fruits.partie("Noix", "fruit"))
    return parties


PALMIERS = {"cocotier_a": dict(graine=3, hauteur=6.0, rayon_tronc=.16, penche=1.1, n_palmes=24, l_palme=3.1, n_fol=84, l_fol=.85,
                               n_seches=3, n_noix=14),
            "cocotier_b": dict(graine=11, hauteur=8.2, rayon_tronc=.17, penche=2.1, n_palmes=26, l_palme=3.25, n_fol=86, l_fol=.9,
                               n_seches=4, n_noix=17),
            "cocotier_c": dict(graine=29, hauteur=10.4, rayon_tronc=.18, penche=.6, n_palmes=27, l_palme=3.3, n_fol=86, l_fol=.92,
                               n_seches=4, n_noix=12),
            "palmier_jardin": dict(graine=7, hauteur=1.7, rayon_tronc=.085, penche=.15, n_palmes=22, l_palme=1.7, n_fol=60, l_fol=.45,
                                   n_seches=2, n_noix=0)}


def bruit(al, forme, echelle):
    """Bruit lisse et raccordable, de -1 à 1."""
    b = gaussian_filter(al.standard_normal(forme), echelle, mode="wrap")
    return b / np.abs(b).max()


def textures_palmiers(dossier):
    """Textures pleines (sans trous) : couleur, relief et rugosité."""
    al = np.random.default_rng(1)
    y, x = np.mgrid[0:1024, 0:512]
    # tronc : une texture couvre 1 m de haut, une cicatrice tous les 11 cm, fibres verticales
    cic = ((y + 9 * bruit(al, y.shape, 14)) / 112.) % 1
    fibres = bruit(al, y.shape, (14, 1.2))
    relief = np.clip(cic * 1.6, 0, 1) * .8 + fibres * .35 + bruit(al, y.shape, 2) * .2
    gris = np.array([138, 122, 102]) + (fibres * 26 + bruit(al, y.shape, 30) * 22)[..., None] * [1, 1, .95]
    gris = gris * (1 - .42 * np.exp(-((cic - .05) / .07) ** 2))[..., None] * (.92 + .12 * cic)[..., None]
    jeux = {"Tronc": (gris, relief, .92)}
    y, x = np.mgrid[0:512, 0:256]
    u = x / 255 - .5
    nervure = np.exp(-(u / .045) ** 2)
    veines = bruit(al, y.shape, (18, .7))
    for nom, fond, clair, rugo in (("Palme", [66, 104, 30], [152, 168, 62], .55), ("PalmeSeche", [146, 108, 62], [190, 156, 100], .85)):
        c = np.array(fond) + (veines * 14 + bruit(al, y.shape, 25) * 16)[..., None] * [1, 1.1, .6]
        c += nervure[..., None] * (np.array(clair) - fond) + np.clip((y / 511 - .75) * 4, 0, 1)[..., None] * [22, 8, -4]
        jeux[nom] = (c, veines * .15 - nervure * .5 + np.abs(u), rugo)
    y, x = np.mgrid[0:256, 0:256]
    t = bruit(al, y.shape, 28)[..., None]
    jeux["Noix"] = (np.array([122, 128, 42]) + np.clip(t * 1.6, -1, 1) * [48, 14, -8] + bruit(al, y.shape, 3)[..., None] * 9,
                    bruit(al, y.shape, 6), .5)
    for nom, (c, h, rugo) in jeux.items():
        dx, dy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 2.5, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 2.5
        n = unite(np.stack([-dx, dy, np.ones_like(h)], -1))          # convention OpenGL, comme glTF
        for carte, a in (("couleur", c), ("normale", n * 127.5 + 127.5),
                         ("orm", np.broadcast_to([255, rugo * 255, 0], (*h.shape, 3)))):
            Image.fromarray(np.clip(a, 0, 255).astype("u1")).save(dossier / f"palmier_{nom}_{carte}.png")


# ---------------------------------------------------------------- sortie
def exporter_textures(mat, dossier, faites):
    """Copie les textures d'une matière à côté des GLB (partagées entre variantes) et rend leurs chemins.
    L'alpha, servi à part par la source, est rangé dans le canal A de la couleur : c'est ce qu'attend glTF."""
    if mat["source"] == "palmier":
        return {"couleur": mat["couleur"], "normale": mat["normale"], "rugosite": mat["orm"], "alpha": None}
    src = MODELES / mat["source"] / "textures"
    r = {}
    for cle, fichier in (("couleur", mat["couleur"]), ("normale", mat["normale"]), ("rugosite", mat["orm"])):
        if not fichier:
            r[cle] = None
            continue
        nom = fichier
        if cle == "couleur" and mat["alpha"]:
            nom = fichier.replace("_diff_2k.jpg", "_couleur_alpha.png")
        if nom not in faites:
            faites.add(nom)
            if nom == fichier:
                shutil.copyfile(src / fichier, dossier / nom)
            else:
                a = np.array(Image.open(src / mat["alpha"]))
                if a.ndim == 3:
                    a = a[..., 0]
                if a.dtype != np.uint8:
                    a = (a / 257).round().astype("u1")
                im = Image.open(src / fichier).convert("RGB")
                im.putalpha(Image.fromarray(a))
                im.save(dossier / nom, compress_level=4)
        r[cle] = nom
    r["alpha"] = f"canal A de {r['couleur']}" if mat["alpha"] else None
    return r


def ecrire_modele(chemin, parties, textures):
    """GLB aux textures externes (../textures/) : une seule copie pour toutes les variantes d'un modèle."""
    blocs, vues, acces, prims, matieres, images, taille = [], [], [], [], [], [], 0

    def ajouter(a, cible, genre, bornes=False):
        nonlocal taille
        vues.append({"buffer": 0, "byteOffset": taille, "byteLength": a.nbytes, "target": cible})
        d = {"bufferView": len(vues) - 1, "componentType": {"float32": 5126, "uint32": 5125, "uint16": 5123}[a.dtype.name],
             "count": len(a) if a.ndim > 1 else a.size, "type": genre}
        if bornes:
            d |= {"min": a.min(0).tolist(), "max": a.max(0).tolist()}
        acces.append(d)
        blocs.append(a.tobytes() + b"\0" * (-a.nbytes % 4))
        taille += len(blocs[-1])
        return len(acces) - 1

    def texture(nom):
        uri = "textures/" + nom
        if uri not in images:
            images.append(uri)
        return {"index": images.index(uri)}

    for p, t in zip(parties, textures):
        mat = p["mat"]
        at = {"POSITION": ajouter(p["P"].astype("<f4"), 34962, "VEC3", True), "NORMAL": ajouter(p["N"].astype("<f4"), 34962, "VEC3"),
              "TEXCOORD_0": ajouter(p["uv"].astype("<f4"), 34962, "VEC2")}
        pbr = {"baseColorTexture": texture(t["couleur"]), "metallicFactor": mat["metal"]}
        m = {"name": mat["nom"], "doubleSided": True, "pbrMetallicRoughness": pbr}
        if t["rugosite"]:
            pbr["metallicRoughnessTexture"] = texture(t["rugosite"])
        if t["normale"]:
            m["normalTexture"] = texture(t["normale"])
        if mat["mode"] != "OPAQUE":
            m["alphaMode"] = mat["mode"]
        matieres.append(m)
        I = p["I"].reshape(-1).astype("<u2" if len(p["P"]) < 65535 else "<u4")
        prims.append({"attributes": at, "indices": ajouter(I, 34963, "SCALAR"), "material": len(matieres) - 1})
    g = {"asset": {"version": "2.0", "generator": "tahiti-3d"}, "scene": 0, "scenes": [{"nodes": [0]}],
         "nodes": [{"mesh": 0, "name": chemin.stem}], "meshes": [{"name": chemin.stem, "primitives": prims}], "materials": matieres,
         "textures": [{"source": i} for i in range(len(images))], "images": [{"uri": u} for u in images],
         "accessors": acces, "bufferViews": vues, "buffers": [{"byteLength": taille}]}
    j = json.dumps(g, separators=(",", ":"), ensure_ascii=False).encode()
    j += b" " * (-len(j) % 4)
    with open(chemin, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + taille))
        f.write(struct.pack("<II", len(j), 0x4E4F534A) + j)
        f.write(struct.pack("<II", taille, 0x004E4942))
        for b in blocs:
            f.write(b)


def rayon_couronne(parties):
    """Rayon qui contient 98 % de la surface du feuillage, autour de son centre : les branches qui dépassent ne comptent pas."""
    feuillage = [p for p in parties if "feuille" in p["mat"]["role"] or "herbe" in p["mat"]["role"]] or parties
    c, a = [], []
    for p in feuillage:
        T = p["P"][p["I"]].astype("f8")
        c.append(T.mean(1)[:, [0, 2]])
        a.append(np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1))
    c, a = np.concatenate(c), np.concatenate(a)
    centre = np.average(c, axis=0, weights=a)
    d = np.linalg.norm(c - centre, axis=1)
    o = np.argsort(d)
    cumul = np.cumsum(a[o])
    return float(d[o][np.searchsorted(cumul, .98 * cumul[-1])]), centre


def usage_de(ident, suffixe):
    fixes = {"jacaranda_tree": 1, "island_tree_01": 2, "island_tree_02": 3, "island_tree_03": 3, "tree_small_02": 4,
             "pachira_aquatica_01": 4, "searsia_burchellii": 5, "searsia_lucida": 5, "shrub_01": 5, "shrub_02": 5, "shrub_03": 5,
             "shrub_04": 5, "fern_02": "fougere", "grass_medium_01": "herbe", "grass_bermuda_01": "herbe", "street_lamp_01": "lampadaire",
             "street_lamp_02": "lampadaire", "modular_electricity_poles": "poteau", "modular_chainlink_fence": "cloture",
             "covered_car": "voiture"}
    # le plus grand des searsia a la taille et le port d'un arbre rond
    return 2 if (ident, suffixe) == ("searsia_burchellii", "large") else fixes[ident]


def produire():
    textures = SORTIE / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    textures_palmiers(textures)
    fiches, faites = [], set()

    def sortir(ident, parties, usage, source, licence, **plus):
        tx = [exporter_textures(p["mat"], textures, faites) for p in parties]
        ecrire_modele(SORTIE / f"{ident}.glb", parties, tx)
        P = np.concatenate([p["P"] for p in parties])
        rayon, centre = rayon_couronne(parties)
        fiches.append({"id": ident, "fichier": f"{ident}.glb", "usage": usage, "hauteur_m": round(float(P[:, 1].max()), 2),
                       "rayon_couronne_m": round(rayon, 2), "centre_couronne_xz_m": np.round(centre, 2).tolist(),
                       "dimensions_m": np.round(np.ptp(P, axis=0).astype(float), 2).tolist(),
                       "triangles": sum(len(p["I"]) for p in parties),
                       "matieres": [{"nom": p["mat"]["nom"], "role": p["mat"]["role"], "alpha_mode": p["mat"]["mode"], "triangles": len(p["I"]),
                                     "textures": {k: ("textures/" + v if v and k != "alpha" else v) for k, v in t.items()}}
                                    for p, t in zip(parties, tx)],
                       "source": source, "licence": licence} | plus)

    for nom, reglages in PALMIERS.items():
        sortir(nom, palmier(**reglages), 4 if nom == "palmier_jardin" else 0, "construit par scripts/74_modeles.py",
               "production du projet")
        print(nom, fiches[-1]["hauteur_m"], "m, rayon", fiches[-1]["rayon_couronne_m"], "m,", fiches[-1]["triangles"], "triangles", flush=True)
    for ident in IDS:
        for suffixe, parties in variantes_de(ident)[0]:
            o = pied(ident, parties).astype("f4")
            for p in parties:
                p["P"] = p["P"] - o
            plus = {"pas_m": int(suffixe[0])} if ident == "modular_chainlink_fence" else {}
            if ident == "street_lamp_02":
                plus = {"pose": "murale : origine sur le mur, au bas de la console, lanterne vers +Z"}
            sortir(f"{ident}_{suffixe}" if suffixe else ident, parties, usage_de(ident, suffixe), "https://polyhaven.com/a/" + ident,
                   LICENCE, **plus)
        print(ident, "écrit", flush=True)
    doc = {"unites": "mètres, Y vers le haut (glTF), pied à l'origine",
           "formes": {"0": "cocotier", "1": "grand parasol", "2": "arbre rond moyen", "3": "arbre dense sombre", "4": "petit arbre",
                      "5": "arbuste"}, "modeles": fiches}
    (SORTIE / "modeles.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    print(len(fiches), "variantes dans", SORTIE)


# ---------------------------------------------------------------- planche de contrôle
@numba.njit(cache=True)
def tracer(S, N, uv, tex, seuil, image, fond):
    """Triangles en projection parallèle. S : n x 3 x 3 (pixel x, pixel y, profondeur), tampon dans `fond`."""
    H, L = fond.shape
    th, tl = tex.shape[0], tex.shape[1]
    soleil = np.array([-.45, .72, .53])
    for t in range(len(S)):
        x0, y0, z0 = S[t, 0]
        x1, y1, z1 = S[t, 1]
        x2, y2, z2 = S[t, 2]
        d = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(d) < 1e-12:
            continue
        for py in range(max(0, int(np.ceil(min(y0, y1, y2) - .5))), min(H, int(max(y0, y1, y2) - .5) + 1)):
            for px in range(max(0, int(np.ceil(min(x0, x1, x2) - .5))), min(L, int(max(x0, x1, x2) - .5) + 1)):
                u = ((px + .5 - x0) * (y2 - y0) - (x2 - x0) * (py + .5 - y0)) / d
                v = ((x1 - x0) * (py + .5 - y0) - (px + .5 - x0) * (y1 - y0)) / d
                w = 1 - u - v
                if u < -1e-6 or v < -1e-6 or w < -1e-6:
                    continue
                z = w * z0 + u * z1 + v * z2
                if z <= fond[py, px]:
                    continue
                a = w * uv[t, 0, 0] + u * uv[t, 1, 0] + v * uv[t, 2, 0]
                b = w * uv[t, 0, 1] + u * uv[t, 1, 1] + v * uv[t, 2, 1]
                c = tex[int((b % 1.) * th) % th, int((a % 1.) * tl) % tl]
                if c[3] < seuil:
                    continue
                n = w * N[t, 0] + u * N[t, 1] + v * N[t, 2]
                n /= np.sqrt((n * n).sum()) + 1e-9
                if n[2] < 0:             # face vue de dos : matière double face
                    n = -n
                ombre = .55 + .65 * max(0., (n * soleil).sum()) + .12 * n[1]
                fond[py, px] = z
                for k in range(3):
                    image[py, px, k] = min(255., c[k] * ombre)


def vue(parties, cache, echelle, largeur, hauteur, azimut=.0, site=.16, cadre=None):
    """Image d'un modèle vu presque de côté. `cadre` : centre visé (sinon pied en bas, au milieu)."""
    ca, sa, cs, ss = np.cos(azimut), np.sin(azimut), np.cos(site), np.sin(site)
    R = np.array([[1, 0, 0], [0, cs, -ss], [0, ss, cs]]) @ np.array([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]])
    image = np.full((hauteur, largeur, 3), 232, "u1")
    fond = np.full((hauteur, largeur), -np.inf)
    for p, tex, seuil in ((p, *cache(p["mat"])) for p in parties):
        V = p["P"].astype("f8") @ R.T
        S = V * [echelle, -echelle, 1]
        if cadre is None:
            S += [largeur / 2, hauteur - 8, 0]
        else:
            c = R @ cadre
            S += [largeur / 2 - c[0] * echelle, hauteur / 2 + c[1] * echelle, 0]
        tracer(S[p["I"]], (p["N"].astype("f8") @ R.T)[p["I"]], p["uv"].astype("f8")[p["I"]], tex, seuil, image, fond)
    return image


def planche():
    fiches = json.loads((SORTIE / "modeles.json").read_text(encoding="utf-8"))["modeles"]
    images = {}

    def cache(mat):
        nom = mat["couleur_sortie"]
        if nom not in images:
            images[nom] = np.array(Image.open(SORTIE / nom).convert("RGBA").resize((1024, 1024)))
        return images[nom], 128 if mat["mode"] == "MASK" else 0

    def charger(f):
        """Relit le GLB écrit : la planche contrôle la sortie, pas les données en mémoire."""
        b = (SORTIE / f["fichier"]).read_bytes()
        n = struct.unpack("<I", b[12:16])[0]
        d, b = json.loads(b[20:20 + n]), b[28 + n:]
        parties = []
        for p in d["meshes"][0]["primitives"]:
            m = d["materials"][p["material"]]
            uri = d["images"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["uri"]
            a = p["attributes"]
            parties.append({"mat": {"couleur_sortie": uri, "mode": m.get("alphaMode", "OPAQUE")},
                            "P": accesseur(d, b, a["POSITION"]), "N": accesseur(d, b, a["NORMAL"]), "uv": accesseur(d, b, a["TEXCOORD_0"]),
                            "I": accesseur(d, b, p["indices"]).astype("i8").reshape(-1, 3)})
        return parties

    police = ImageFont.load_default(17)

    def case(f, echelle, L, H, barre, texte):
        parties = charger(f)
        P = np.concatenate([p["P"] for p in parties])
        milieu = (P.max(0) + P.min(0)) / 2 * [1, 0, 1]
        for p in parties:
            p["P"] = p["P"] - milieu
        azimut = 1.2 if f["usage"] == "voiture" or "pose" in f else 0
        im = Image.fromarray(vue(parties, cache, echelle * 2, L * 2, H * 2, azimut)).resize((L, H), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        h = barre * echelle
        d.line([(10, H - 4), (10, H - 4 - h)], fill=(200, 30, 30), width=4)
        d.text((16, H - 4 - h), f"{barre:g} m" if barre >= 1 else f"{barre * 100:g} cm", fill=(200, 30, 30), font=police)
        for i, ligne in enumerate(texte):
            d.text((5, 3 + 19 * i), ligne, fill=(0, 0, 0), font=police)
        d.rectangle([0, 0, L - 1, H - 1], outline=(150, 150, 150))
        return im

    def rangees(liste, colonnes, L, H, barre, echelle=None):
        im = Image.new("RGB", (colonnes * L, -(-len(liste) // colonnes) * H), (232, 232, 232))
        for i, f in enumerate(liste):
            larg, haut = max(f["dimensions_m"][0], f["dimensions_m"][2]), max(f["hauteur_m"], .01)
            e = echelle or min((L - 50) / larg, (H - 60) / haut)
            b = barre or next(v for v in (2, 1, .5, .2, .1, .05, .02, .01) if v * e < H * .75)
            im.paste(case(f, e, L, H, b, [f["id"].replace("_01_", " ").replace("grass_", ""), f"{f['hauteur_m']} m  {f['triangles']} tri  [{f['usage']}]"]),
                     (i % colonnes * L, i // colonnes * H))
        return im

    grands = [f for f in fiches if f["hauteur_m"] >= 2.2]
    palms = [f for f in grands if f["source"].startswith("construit")]
    arbres = [f for f in grands if f not in palms]
    petits = [f for f in fiches if f["hauteur_m"] < 2.2]
    PLANCHE.parent.mkdir(parents=True, exist_ok=True)
    # arbres et palmiers à la même échelle : on compare les tailles d'un coup d'oeil
    haut = rangees(palms, 4, 480, 640, 2, echelle=42)
    milieu = rangees(arbres, 6, 320, 320, 2)
    bas = rangees(petits, 10, 192, 192, None)
    page = Image.new("RGB", (1920, haut.height + milieu.height + bas.height), (232, 232, 232))
    y = 0
    for im in (haut, milieu, bas):
        page.paste(im, (0, y))
        y += im.height
    page.save(PLANCHE)
    # la couronne et le stipe de près, pour juger les folioles
    b = next(f for f in fiches if f["id"] == "cocotier_b")
    p = charger(b)
    sommet = p[0]["P"][p[0]["P"][:, 1].argmax()].astype("f8")
    gros = vue(p, cache, 260, 1800, 1500, site=-.12, cadre=sommet - [0, .2, 0])
    Image.fromarray(gros).resize((900, 750), Image.LANCZOS).save(PLANCHE.with_name("cocotier_pres.png"))
    print(PLANCHE)


if __name__ == "__main__":
    for nom in sys.argv[1:] or ["telecharger", "inspecter", "produire", "planche"]:
        globals()[nom]()
