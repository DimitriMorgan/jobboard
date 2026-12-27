"""La nuit en ville : la lumière que reçoit chaque mètre de sol, les lanternes des poteaux et la place des lampes.

Tout est déduit : aucun relevé d'éclairage public n'existe. Lampadaires, poteaux, vitrines, enseignes et hublots sont ceux que d'autres scripts ont
déjà posés ; ici, on calcule ce qu'ils éclairent. Une tache s'allonge le long de la rue, s'arrête aux bâtiments et faiblit sous un arbre ; la vitrine et
l'enseigne éclairent le trottoir devant elles.
1. modeles : lanterne sur console pour les poteaux en béton des quartiers, et l'ombre posée sous les voitures -> produits/modeles/nuit/*.glb et nuit.json
2. lumieres : produits/unreal/sol/T_Nuit_Lumieres.png (4096 x 4096, un mètre : RVB ce qui reste allumé, alpha les vitrines du soir),
   Donnees/instances_nuit.bin (les consoles), Donnees/nuit.bin et nuit_osm.bin (les lampes, pour leurs reflets), docs/rapports/nuit.json
3. ombres : Donnees/nuit_ombres.bin, la place des véhicules garés
Usage : python scripts/96_nuit.py [modeles] [lumieres] [ombres]        après 77, 79, 83, 87, 89 et 93 ; deux minutes
"""
import importlib
import json
import struct
import sys

import numba
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, PROJET_UE, RAPPORTS
from maillage import ecrire_glb, lire_glb

SORTIE = PRODUITS / "modeles" / "nuit"
DONNEES_UE = PROJET_UE / "Content" / "Donnees"
PLEIN = 48.                                    # lux : le blanc de l'image ; elle garde la racine, pour les faibles lumières. Comme dans ue/base.py
# Couleurs des lampes, en linéaire : diodes blanches et diodes chaudes d'aujourd'hui, sodium d'hier, lanternes du boulevard
DIODE, CHAUDE, SODIUM, LANTERNE = (1., .84, .63), (1., .72, .43), (1., .55, .18), (1., .66, .34)
VITRINES = ((1., .74, .46), (1., .90, .76), (.84, .93, 1.))                         # comme dans ue/bati.py
TOUTE_LA_NUIT, LE_SOIR = .72, .38              # tirage d'une vitrine : au-dessus, jamais éteinte ; entre les deux, éteinte dans la soirée. Comme dans TahitiCiel.cpp
CONSOLES = .62                                 # part des poteaux des quartiers qui portent une lanterne
T_INSTANCE = np.dtype([(n, "<u4" if n == "modele" else "<f4") for n in ("modele", "x", "y", "z", "lacet", "large", "haut", "teinte")])
T_OMBRE = np.dtype([(n, "<f4") for n in ("x", "y", "z", "lacet", "vers_est", "vers_sud", "long", "large")])
T_LAMPE = np.dtype([(n, "<f4") for n in ("x", "y", "z", "r", "v", "b", "lux", "portee")])


# ---------------------------------------------------------------- modèles
def modeles():
    O = importlib.import_module("77_objets")
    SORTIE.mkdir(parents=True, exist_ok=True)
    liste = []

    def ecrire(nom, parts):
        ecrire_glb(SORTIE / f"{nom}.tmp", parts)
        O.deposer(SORTIE / f"{nom}.tmp", SORTIE / f"{nom}.glb")
        liste.append({"nom": nom, "fichier": f"{nom}.glb", "matieres": [p["nom"] for p in parts], "triangles": int(sum(len(p["triangles"]) for p in parts))})

    # Tube cintré serré au poteau par deux colliers, lanterne plate au bout ; l'origine est au pied du poteau, le bras part vers +X
    for nom, verre in (("console_diode", O.PHARE), ("console_sodium", (1., .50, .13))):
        m = {}

        def plus(mat, rvb, forme, lisse=40):
            P, N, I = O.lisser(np.asarray(forme[0], "f8"), np.asarray(forme[1], "i8"), lisse)
            m.setdefault(mat, []).append((P, N, I, np.broadcast_to(np.r_[rvb, 1.], (len(P), 4))))
        gris = (.30, .31, .31)
        plus("Metal", gris, O.barre(O.courbe([(.10, 5.62, 0), (.16, 5.95, 0), (.42, 6.28, 0), (.90, 6.44, 0), (1.42, 6.50, 0)], 16), .024, 10))
        for y in (5.66, 5.92):
            plus("Metal", O.ACIER, O.boite((.0, y, 0), (.30, .045, .36), .006))
        P, I = O.prisme([(1.32, 6.47, .02), (1.90, 6.49, .02), (1.88, 6.54, .03), (1.42, 6.60, .04)], -.12, .12, biseau=.02)
        plus("Metal", gris, (P, I), 50)
        if nom == "console_diode":
            plus("Lampe", verre, O.boite((1.68, 6.476, 0), (.30, .016, .17), .004))
        else:                                                                          # vasque bombée des vieilles lanternes
            plus("Lampe", verre, O.galet((1.66, 6.462, 0), (.20, .075, .10), 2.3, 14))
        ecrire(nom, [{"nom": mat, "sommets": np.concatenate([p for p, *_ in l]), "normales": np.concatenate([n for _, n, _, _ in l]),
                      "triangles": np.concatenate([i + d for (_, _, i, _), d in zip(l, np.cumsum([0] + [len(p) for p, *_ in l[:-1]]))]), "rugosite": .5, "couleur": (1, 1, 1),
                      "couleurs": np.round(np.concatenate([c for *_, c in l]) * 255).astype("u1")} for mat, l in m.items()])

    # Sous une voiture, un rectangle d'un mètre sur un : sa matière assombrit ce qu'il couvre
    P = np.array([(-.5, 0, -.5), (.5, 0, -.5), (.5, 0, .5), (-.5, 0, .5)])
    ecrire("ombre", [{"nom": "Ombre", "sommets": P, "normales": np.tile([0., 1, 0], (4, 1)), "uv": P[:, [0, 2]] + .5, "triangles": np.array([(0, 2, 1), (0, 3, 2)]), "rugosite": 1., "couleur": (1, 1, 1)}])
    (SORTIE / "nuit.json").write_text(json.dumps({"objets": liste}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(liste, ensure_ascii=False))


# ---------------------------------------------------------------- lumière
@numba.njit(cache=True)
def _passe(haut, bati, arbre, x, y, z, X, Y, Z, pas):
    """Part de lumière qui va de (X, Y, Z) à (x, y, z) : rien derrière un bâtiment, moins à travers un feuillage. Mètres depuis le coin nord-ouest, hauteurs au-dessus du sol."""
    d = np.sqrt((X - x) ** 2 + (Y - y) ** 2)
    n = int(d / pas)
    r = 1.
    for k in range(1, n):
        t = k / n
        i, j, h = int((y + (Y - y) * t) * 2), int((x + (X - x) * t) * 2), z + (Z - z) * t
        s = haut[i, j] * .25
        if s <= h:
            continue
        if bati[i, j]:
            return 0.
        if arbre[i, j] and h > .38 * s:
            r *= np.exp(-.20 * pas)
            if r < .12:
                return .12
    return r


@numba.njit(cache=True)
def _lampes(lum, haut, bati, arbre, L):
    """Une ligne par lampe : x, y, hauteur, lux dessous, portée, vers la rue (x, y), allongement, chute, r, v, b."""
    for a in range(len(L)):
        X, Y, H, lux, R, vx, vy, long, chute = L[a, :9]
        ci, cj, r = int(Y), int(X), int(R)
        for i in range(max(ci - r, 1), min(ci + r + 1, lum.shape[0] - 1)):
            for j in range(max(cj - r, 1), min(cj + r + 1, lum.shape[1] - 1)):
                x, y = j + .5, i + .5
                dx, dy = x - X, y - Y
                d2 = dx * dx + dy * dy
                if d2 > R * R or bati[2 * i + 1, 2 * j + 1]:
                    continue
                devant, cote = dx * vx + dy * vy, (-dx * vy + dy * vx) / long
                q = cote * cote + (devant * devant if devant > 0 or long == 1. else 1.9 * devant * devant)         # une lanterne de rue éclaire peu derrière elle
                e = lux * (H * H / (q + H * H)) ** chute * min(1., (R * R - d2) / (.5 * R * R))
                if e < .03:
                    continue
                e *= _passe(haut, bati, arbre, x, y, .3, X, Y, H, .6)
                for c in range(3):
                    lum[i, j, c] += e * L[a, 9 + c]


@numba.njit(cache=True)
def _surfaces(lum, haut, bati, arbre, S):
    """Une ligne par vitrine ou enseigne : x, y du milieu, bas et haut au-dessus du sol, largeur, normale (x, y), éclat, portée, r, v, b, a. Le verre rayonne vers le sol."""
    for a in range(len(S)):
        X, Y, z0, z1, large, nx, ny, eclat, R = S[a, :9]
        nu, ci, cj, r = max(1, int(large / 1.1 + .5)), int(Y), int(X), int(R) + 1
        dA = large / nu * (z1 - z0) / 2
        for i in range(max(ci - r, 1), min(ci + r + 1, lum.shape[0] - 1)):
            for j in range(max(cj - r, 1), min(cj + r + 1, lum.shape[1] - 1)):
                x, y = j + .5, i + .5
                d = (x - X) * nx + (y - Y) * ny
                if d < -.4 or (x - X) ** 2 + (y - Y) ** 2 > R * R or bati[2 * i + 1, 2 * j + 1]:
                    continue
                d, e = max(d, .45), 0.
                for u in range(nu):
                    px, py = X - ny * large * ((u + .5) / nu - .5), Y + nx * large * ((u + .5) / nu - .5)
                    cote = (x - px) * -ny + (y - py) * nx
                    for v in range(2):
                        z = z0 + (z1 - z0) * (v + .5) / 2
                        r2 = d * d + cote * cote + z * z
                        e += dA * d * z / (r2 * r2 + .15)
                e *= eclat * min(1., 2. - 2. * np.sqrt((x - X) ** 2 + (y - Y) ** 2) / R)
                if e < .02:
                    continue
                e *= _passe(haut, bati, arbre, x, y, .3, X + nx * .6, Y + ny * .6, .5 * (z0 + z1), .6)
                for c in range(4):
                    lum[i, j, c] += e * S[a, 9 + c]


def instances(nom):
    """Table de 76_planter.py : noms des modèles et lignes."""
    b = (DONNEES_UE / f"instances_{nom}.bin").read_bytes()
    n = struct.unpack_from("<I", b, 8)[0]
    noms = [b[12 + 68 * i:76 + 68 * i].split(b"\0")[0].decode().split("SM_")[-1] for i in range(n)]
    d = 12 + 68 * n
    t = T_INSTANCE if b[4] < 2 else np.dtype(T_INSTANCE.descr + [("vers_est", "<f4"), ("vers_sud", "<f4")])
    return np.array(noms), np.frombuffer(b, t, struct.unpack_from("<I", b, d)[0], d + 4)


def tirage(x, y, graine):
    """Entre 0 et 1, d'après la place : ne dépend pas de l'ordre des objets."""
    h = (np.floor(np.asarray(x) * 4).astype("i8") * 374761393 + np.floor(np.asarray(y) * 4).astype("i8") * 668265263 + graine * 2246822519) & 0xFFFFFFFF
    return ((((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF) >> 16) / 65536


def local(e, n):
    return e - CARRE_X0, CARRE_Y0 + CARRE - n


def vitrines():
    """Vitrines de ue/bati.py : milieu, bas et haut au-dessus du sol, largeur, normale, tirage."""
    V, r = importlib.import_module("87_volumes"), []
    for t in json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        x = V.lire(PRODUITS / "gltf" / t["fichier"])
        if "Mur" not in x:
            continue
        for m in V.murs(x["Mur"], np.array([t["est"], t["nord"], 0.])):
            if m["genre"] != 1 or m["L"] < 2.5:
                continue
            for i, e, nature, u, large, v, h in V.travees(m):
                if nature == 4:
                    c = m["a"] + m["t"] * (u + large / 2)
                    sol = m["pied"][0] + (m["pied"][1] - m["pied"][0]) * (u + large / 2) / m["L"]
                    r.append((*c, v - sol, v - sol + h, large, *m["n"], V.hasard(i + .5, e + .5, m["teinte"])))
    return np.array(r)


def enseignes():
    """Enseignes éclairées de 89_enseignes.py : milieu, hauteur au-dessus du sol, largeur, normale, couleur."""
    V, S = importlib.import_module("87_volumes"), []
    for t in json.loads((PRODUITS / "gltf" / "habillage_enseignes.json").read_text(encoding="utf-8"))["tuiles"]:
        x = V.lire(PRODUITS / "gltf" / t["fichier"]).get("Enseigne")
        if x is None:
            continue
        P, I, C = x["POSITION"] + [t["est"], t["nord"], 0.], x["I"], x["COLOR_0"].astype("f8")
        T = P[I]
        aire = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2
        S.append(np.c_[T.mean(1), aire, C[I[:, 0]]])
    S = np.concatenate(S)
    arbre, r = cKDTree(S[:, :2]), []
    for p in json.loads((PRODUITS / "enseignes_osm.json").read_text(encoding="utf-8")):
        k = np.array(arbre.query_ball_point((p["est"], p["nord"]), p["largeur"] / 2 + .3))
        k = k[np.abs(S[k, 2] - p["z"] - .3) < .5] if len(k) else k
        if not len(k) or np.median(S[k, 7]) < 128:
            continue
        c = (S[k, 4:7] * S[k, 3:4]).sum(0) / S[k, 3].sum() / 255
        a = np.radians(p["cap"])
        r.append((p["est"], p["nord"], p["z"], p["largeur"], np.sin(a), np.cos(a), *c))
    return np.array(r)


def lumieres():
    S36, Rues, Sol = importlib.import_module("36_sol"), importlib.import_module("78_rues"), importlib.import_module("maillage").Sol
    bati, arbres = np.array(S36.lire("bati")) > 0, np.array(S36.lire("arbres")) > 0
    haut = np.clip(np.nan_to_num(np.array(S36.lire("hauteur"))) * 4, 0, 255).astype("u1")
    haut[bati & (haut < 10)] = 10                                                              # un contour sans écho laser : au moins 2,5 m
    bilan, L, reflets = {}, [], {"mobilier": [], "osm": []}                                   # OpenStreetMap (ODbL) garde son fichier à lui

    def lampe(est, nord, z, H, lux, portee, vers, long, chute, rvb, reflet=True):
        x, y = local(est, nord)
        L.append((x, y, H, lux, portee, vers[0], -vers[1], long, chute, *rvb))
        if reflet:
            reflets[fichier].append((100 * (est - ORIGINE[0]), 100 * (ORIGINE[1] - nord), 100 * (z + H), *rvb, lux, portee))

    # ---- lampadaires et mâts déjà posés
    consoles, axe = [], np.concatenate([p for _, p, *_ in Rues.troncons()])
    route = cKDTree(axe)
    for fichier in ("mobilier", "osm"):
        noms, t = instances(fichier)
        for q in t:
            nom = noms[q["modele"]]
            if nom not in ("lampadaire", "lampadaire_double", "lanterne_double", "poteau_beton", "abribus"):
                continue
            est, nord, z, cap = ORIGINE[0] + q["x"] / 100, ORIGINE[1] - q["y"] / 100, q["z"] / 100, -np.radians(q["lacet"])
            v, g, h = np.array([np.cos(cap), np.sin(cap)]), float(q["large"]), float(q["haut"])
            quartier = tirage(est // 250, nord // 250, 3)
            if nom == "poteau_beton":
                if tirage(est, nord, 5) > CONSOLES:
                    continue
                d, k = route.query((est, nord))
                if d > 9 or d < .5:
                    continue
                v = (axe[k] - (est, nord)) / d
                vieux = quartier < .45
                consoles.append((int(vieux), q["x"], q["y"], q["z"], -np.degrees(np.arctan2(v[1], v[0])), 1., 1., .5))
                lampe(est + v[0] * 1.66, nord + v[1] * 1.66, z, 6.45, 13. if vieux else 15., 26, v, 1.7, 1.9, SODIUM if vieux else CHAUDE if quartier < .75 else DIODE)
            elif nom == "lampadaire":
                lampe(est + v[0] * 1.42, nord + v[1] * 1.42, z, 7.86, 22., 34, v, 1.5, 2., DIODE if quartier > .35 else CHAUDE)
            elif nom == "lampadaire_double":
                port = g > 1.4                                                                 # les mâts du port sont ce modèle, agrandi
                for s in (1, -1):
                    lampe(est + s * v[0] * 1.42 * g, nord + s * v[1] * 1.42 * g, z, 7.86 * h, 17. if port else 20., 80 if port else 34, s * v, 1. if port else 1.5, 1.5 if port else 2.,
                          CHAUDE if port else DIODE)
            elif nom == "lanterne_double":
                for s, y in ((1, 7.6), (-1, 7.3)):
                    lampe(est + s * v[0] * .61, nord + s * v[1] * .61, z, y, 7., 30, s * v, 1., 1.5, LANTERNE)
            else:
                f = np.array([np.sin(cap), -np.cos(cap)])                                      # l'abri s'ouvre vers +Z du modèle
                lampe(est, nord, z, 2.35, 13., 8, f, 1., 1.6, (.86, .95, 1.), False)
            bilan[nom] = bilan.get(nom, 0) + 1
    bilan["consoles_posees"] = len(consoles)

    # ---- hublots de porte : un sur trois reste allumé, le même que dans ue/habillage.py
    noms, t = instances("bati")
    t = t[noms[t["modele"]] == "hublot"]
    allume = ((np.floor(t["x"] / 50) * 7 + np.floor(t["y"] / 50) * 13) % 3) == 0
    for q in t[allume]:
        cap = -np.radians(q["lacet"])
        lampe(ORIGINE[0] + q["x"] / 100 + .25 * np.cos(cap), ORIGINE[1] - q["y"] / 100 + .25 * np.sin(cap), 0., 1.95, 6., 7, (np.cos(cap), np.sin(cap)), 1., 1.5, (1., .74, .44), False)
    bilan["hublots_allumes"] = int(allume.sum())

    lum = np.zeros((CARRE, CARRE, 4), "f4")
    direct = np.zeros((CARRE, CARRE, 3), "f4")
    _lampes(direct, haut, bati, arbres, np.array(L, "f8"))
    lum[..., :3] = direct
    del direct

    # ---- vitrines et enseignes
    v, tables = vitrines(), []
    for est, nord, z0, z1, large, nx, ny, h in v[v[:, 7] > LE_SOIR]:
        x, y = local(est, nord)
        c = VITRINES[int((h * 37) % 1 * 2.99)]
        nuit = h > TOUTE_LA_NUIT
        tables.append((x, y, max(z0, .1), max(z1, .8), large, nx, -ny, 9., 11., *(c if nuit else (0, 0, 0)), 0. if nuit else 1.))
    bilan |= {"vitrines": len(v), "vitrines_toute_la_nuit": int((v[:, 7] > TOUTE_LA_NUIT).sum()), "vitrines_le_soir": int(((v[:, 7] > LE_SOIR) & (v[:, 7] <= TOUTE_LA_NUIT)).sum())}
    e = enseignes()
    sols = Sol()(e[:, :2])
    for (est, nord, z, large, nx, ny, *c), s in zip(e, sols):
        if not np.isfinite(z - s):                                                             # hors du terrain connu : pas de hauteur, pas de tache
            continue
        x, y = local(est, nord)
        tables.append((x, y, z - s, z - s + .55, large, nx, -ny, 34., 9., *(np.array(c) / max(max(c), .15)), 0.))
    bilan["enseignes_allumees"] = len(e)
    _surfaces(lum, haut, bati, arbres, np.array(tables, "f8"))
    assert np.isfinite(lum).all(), "lumière sans valeur"

    # ---- ce que les murs et le sol renvoient, puis la lueur de la ville ; les vitrines du soir n'y comptent pas
    petit = bati[::2, ::2]
    ville = ndi.gaussian_filter(petit.astype("f4"), 70)
    for c in range(3):
        d = lum[..., c]
        doux = ndi.gaussian_filter(np.minimum(d, 30), 5) * .10 + ndi.gaussian_filter(np.minimum(d, 30), 28) * .10
        d += doux + (.04 + .55 * np.minimum(ville, .4)) * (1., .84, .62)[c]
    # Sous un bâtiment : la valeur du dehors le plus proche, pour qu'aucune façade ne lise la lumière de la rue d'à côté
    dehors = ndi.distance_transform_edt(petit, return_distances=False, return_indices=True)
    lum = lum[dehors[0], dehors[1]]
    bilan |= {"lux_sous_les_lampes_centiles_50_99": [round(float(np.percentile(lum[..., 0][lum[..., 0] > 3], p)), 1) for p in (50, 99)],
              "part_du_sol_au_dessus_de_3_lux": round(float((lum[..., 0] > 3).mean()), 3), "part_au_plafond": round(float((lum.max(2) > PLEIN).mean()), 6)}
    Image.fromarray((np.sqrt(np.clip(lum / PLEIN, 0, 1)) * 255).round().astype("u1"), "RGBA").save(PRODUITS / "unreal" / "sol" / "T_Nuit_Lumieres.png")

    # ---- tables de l'application
    q = np.zeros(len(consoles), T_INSTANCE)
    for i, n in enumerate(T_INSTANCE.names):
        q[n] = [c[i] for c in consoles]
    importlib.import_module("76_planter").ecrire_instances("nuit", [("Nuit/SM_console_diode", 2500.), ("Nuit/SM_console_sodium", 2500.)], q)
    for nom, liste in (("nuit", reflets["mobilier"]), ("nuit_osm", reflets["osm"])):
        r = np.zeros(len(liste), T_LAMPE)
        for i, n in enumerate(T_LAMPE.names):
            r[n] = [c[i] for c in liste]
        (DONNEES_UE / f"{nom}.bin").write_bytes(struct.pack("<4sII", b"TNUI", 1, len(r)) + r.tobytes())
    bilan["lampes"] = sum(map(len, reflets.values()))
    (RAPPORTS / "nuit.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


def ombres():
    """Le rectangle d'ombre sous chaque véhicule garé : la carte des lumières ne sait pas qu'il est là."""
    objets = {o["nom"]: o for o in json.loads((PRODUITS / "modeles" / "objets" / "objets.json").read_text(encoding="utf-8"))["objets"] if o["famille"] == "vehicule"}
    noms, t = instances("mobilier")
    t = t[np.isin(noms[t["modele"]], list(objets))]
    o = np.zeros(len(t), T_OMBRE)
    for n in ("x", "y", "z", "lacet", "vers_est", "vers_sud"):
        o[n] = t[n]
    cotes = np.array([objets[noms[k]]["dimensions_m"] for k in t["modele"]]) * 100
    o["long"], o["large"] = cotes[:, 0] * t["large"], (cotes[:, 2] - 20) * t["large"]                      # sans les rétroviseurs
    (DONNEES_UE / "nuit_ombres.bin").write_bytes(struct.pack("<4sII", b"TOMB", 1, len(o)) + o.tobytes())
    print(json.dumps({"ombres": len(o)}))


if __name__ == "__main__":
    for f in sys.argv[1:] or ("modeles", "lumieres", "ombres"):
        globals()[f]()
