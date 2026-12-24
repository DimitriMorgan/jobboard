"""Choisit un modèle et une taille pour chaque arbre recensé (73_arbres.py), et écrit la table que l'application lit au lancement.

La position, la hauteur et la largeur viennent du laser. L'espèce est une déduction : la forme, la taille et la pente, puis un tirage.
Sortie : unreal/Content/Donnees/instances_arbres.bin, lue par TahitiHabillage.cpp. Format : ecrire_instances().
"""
import json
import struct

import numpy as np
import shapely
from scipy import ndimage as ndi

import importlib

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, PRODUITS, PROJET_UE, RAPPORTS
from maillage import Sol

DONNEES_UE = PROJET_UE / "Content" / "Donnees"
MODELES = PRODUITS / "modeles" / "tahiti" / "modeles.json"
T_ARBRE = np.dtype([("x", "f4"), ("y", "f4"), ("z", "f4"), ("h", "f4"), ("r", "f4"), ("lacet", "f4"), ("teinte", "f4"), ("forme", "u1"),
                    ("source", "u1"), ("zero", "<u2")])
T_INSTANCE = np.dtype([("modele", "<u4"), ("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("lacet", "<f4"), ("large", "<f4"), ("haut", "<f4"), ("teinte", "<f4")])
PAS_FOURRE = 3.0                # m entre deux fourrés du sous-bois
PENTE = .25                     # au-delà, on est sur un versant : forêt, pas des arbres de parc
# Forme -> [(espèce, poids)], sur le plat puis sur les versants
PLAT = {0: [("cocotier", 1)], 1: [("marumaru", .95), ("flamboyant_fleuri", .05)], 2: [("uru", .3), ("badamier", .25), ("manguier", .3), ("flamboyant", .15)],
        3: [("manguier", .75), ("foret", .25)], 4: [("flamboyant_vert", .25), ("uru_a", .25), ("manguier_a", .3), ("bananier", .2)],
        5: [("haie", .7), ("bananier", .3)]}
VERSANT = {0: [("cocotier", 1)], 1: [("foret", .8), ("manguier", .2)], 2: [("foret", .75), ("manguier", .15), ("uru", .1)], 3: [("foret", .8), ("manguier", .2)],
           4: [("foret", .75), ("bananier", .25)], 5: [("haie", .3), ("bananier", .7)]}


def ecrire_instances(nom, modeles, t):
    """« THAB », version, nombre de modèles ; par modèle : chemin sous /Game/Tahiti sur 64 octets, distance d'effacement en m (0 : jamais) ;
    puis le nombre d'instances et une ligne de 32 octets chacune, positions en cm dans le repère d'Unreal."""
    DONNEES_UE.mkdir(parents=True, exist_ok=True)
    with open(DONNEES_UE / f"instances_{nom}.bin", "wb") as f:
        f.write(struct.pack("<4sII", b"THAB", 1, len(modeles)))
        for chemin, distance in modeles:
            f.write(struct.pack("<64sf", chemin.encode("ascii"), distance))
        f.write(struct.pack("<I", len(t)))
        t.astype(T_INSTANCE).tofile(f)


def sous_bois(a, rng):
    """Entre les couronnes : là où le laser mesure de la végétation, un fourré à la hauteur mesurée. Versants hors laser : même proportion, mêmes hauteurs."""
    S = importlib.import_module("36_sol")
    n, pas = CARRE // 2, 2.
    bloc = lambda x, f: f(np.asarray(x).reshape(n, 4, n, 4), axis=(1, 3))
    h = np.array(S.lire("hauteur"))
    vu, h = bloc(np.isfinite(h), np.mean) > .8, bloc(np.nan_to_num(h), np.mean)
    z = bloc(S.relief(), np.mean)
    occupe = ndi.binary_dilation(bloc((np.array(S.lire("bati")) > 0) | (np.array(S.lire("routes")) >= .5), np.max) > 0)
    c = np.asarray(S.lire("couleur_sol")[::4, ::4], "f4")
    vert = c[..., 1] > 1.04 * c[..., 0]
    gy, gx = np.gradient(ndi.gaussian_filter(z, 2), pas)
    raide = np.hypot(gx, gy) >= PENTE
    couronne = np.zeros((n, n), bool)
    for y, x, r in zip((CARRE_Y0 + CARRE - (ORIGINE[1] - a["y"] / 100)) / pas, (a["x"] / 100 + ORIGINE[0] - CARRE_X0) / pas, .85 * a["r"] / pas):
        k = int(np.ceil(r))
        y0, y1, x0, x1 = max(int(y) - k, 0), min(int(y) + k + 1, n), max(int(x) - k, 0), min(int(x) + k + 1, n)
        if y1 > y0 and x1 > x0:
            gi, gj = np.ogrid[y0:y1, x0:x1]
            couronne[y0:y1, x0:x1] |= (gi - y) ** 2 + (gj - x) ** 2 <= r * r
    libre = ~couronne & ~occupe & (z > .5)
    # Un bord de quai ressemble à une pente : on ne sème que là où la carte dit « végétation », et rien au ras de l'eau
    sauvage = bloc(importlib.import_module("73_arbres").strates() > 0, np.mean) > .5
    rive = ndi.distance_transform_edt(z > .2) * pas < 8
    libre &= ~rive | sauvage
    mesure = libre & vu & (h > .7) & (h < 9) & (raide | vert)
    trous = libre & vu & raide
    part, reserve = float((h[trous] > .7).mean()), h[trous & (h > .7) & (h < 9)]
    g = np.arange(PAS_FOURRE / 2, CARRE, PAS_FOURRE)
    y, x = (q.ravel() + rng.uniform(-.45, .45, q.size) * PAS_FOURRE for q in np.meshgrid(g, g, indexing="ij"))
    i, j = np.clip((y / pas).astype(int), 0, n - 1), np.clip((x / pas).astype(int), 0, n - 1)
    tire = libre[i, j] & ~vu[i, j] & raide[i, j] & sauvage[i, j] & (rng.uniform(size=len(i)) < part)
    m = mesure[i, j] | tire
    haut = np.where(tire, rng.choice(reserve, len(i)), h[i, j])[m]
    return np.c_[CARRE_X0 + x[m], CARRE_Y0 + CARRE - y[m]], np.clip(haut * rng.uniform(.95, 1.25, m.sum()), .8, 6.5), {
        "mesures_au_laser": int((m & ~tire).sum()), "semes_hors_laser": int(tire.sum()), "part_des_trous_couverte_au_laser": round(part, 2)}


def main():
    a = np.fromfile(PRODUITS / "unreal" / "arbres.bin", T_ARBRE, offset=8)
    m = json.loads(MODELES.read_text(encoding="utf-8"))["arbres"]
    noms = [x["nom"] for x in m]
    haut, rayon = np.array([x["hauteur_m"] for x in m]), np.array([x["rayon_m"] for x in m])
    rng = np.random.default_rng(76)

    z = importlib.import_module("36_sol").relief()[::4, ::4]
    gy, gx = np.gradient(ndi.gaussian_filter(z, 2), 2.0)
    i = np.clip(((CARRE_Y0 + CARRE - (ORIGINE[1] - a["y"] / 100)) / 2).astype(int), 0, len(z) - 1)
    j = np.clip(((a["x"] / 100 + ORIGINE[0] - CARRE_X0) / 2).astype(int), 0, len(z) - 1)
    raide = np.hypot(gx, gy)[i, j] >= PENTE
    # Le laser a pu prendre pour un arbre une pile de conteneurs, une grue, ou une borne en pleine eau
    port = importlib.import_module("43_port").lire()
    ici = shapely.points(a["x"] / 100 + ORIGINE[0], ORIGINE[1] - a["y"] / 100)
    fleches = shapely.multilinestrings([[(x, y), (x + l * np.cos(t), y + l * np.sin(t))] for x, y, t, l, _ in port["grues"]])
    garde = ~port["masque"][::4, ::4][i, j] & (ndi.maximum_filter(z, 5)[i, j] > .3) & ~shapely.dwithin(ici, fleches, 9.)
    ecartes = int((~garde).sum())
    a, raide = a[garde], raide[garde]

    choix = np.zeros(len(a), int)
    for versant, table in ((False, PLAT), (True, VERSANT)):
        for forme, especes in table.items():
            k = np.flatnonzero((a["forme"] == forme) & (raide == versant))
            p = np.array([x[1] for x in especes])
            tire = rng.choice(len(especes), len(k), p=p / p.sum())
            for e, (espece, _) in enumerate(especes):
                q = k[tire == e]
                var = [n for n, nom in enumerate(noms) if nom.startswith(espece)]
                # La variante dont les proportions s'éloignent le moins des mesures, avec un peu de hasard pour ne pas se répéter
                ecart = np.abs(np.log(np.maximum(a["h"][q], 1)[:, None] / haut[var])) + .5 * np.abs(np.log(np.maximum(a["r"][q], .5)[:, None] / rayon[var]))
                choix[q] = np.array(var)[(ecart + rng.uniform(0, .35, ecart.shape)).argmin(1)]
    t = np.zeros(len(a), T_INSTANCE)
    t["modele"] = choix
    sz = a["h"] / haut[choix]
    # Largeur mesurée, sans dépasser ce qui déformerait l'arbre : un cocotier garde des palmes à sa taille
    sx = a["r"] / rayon[choix]
    palme = a["forme"] == 0
    sx = np.where(palme, np.clip(sx, .85, 1.35), np.clip(sx, .62 * sz, 1.6 * sz))
    t["x"], t["y"], t["z"], t["lacet"], t["teinte"] = a["x"], a["y"], a["z"] - 15, a["lacet"], a["teinte"]
    t["large"], t["haut"] = sx, sz
    sol, haut_bois, bois = sous_bois(a, rng)
    alt = Sol()(sol)
    garde = np.isfinite(alt)
    sol, haut_bois, alt = sol[garde], haut_bois[garde], alt[garde]
    k = np.array([noms.index(x) for x in ("fourre_b", "fourre_a", "fourre_c")])[np.digitize(haut_bois, (1.7, 2.8))]
    f = np.zeros(len(sol), T_INSTANCE)
    f["modele"], f["x"], f["y"], f["z"] = k, 100 * (sol[:, 0] - ORIGINE[0]), 100 * (ORIGINE[1] - sol[:, 1]), 100 * alt - 12
    f["lacet"], f["teinte"] = rng.uniform(0, 360, len(f)), rng.uniform(0, .999, len(f))
    f["haut"] = haut_bois / haut[k]
    f["large"] = np.clip(f["haut"], .9, 1.35) * rng.uniform(.9, 1.15, len(f))
    ecrire_instances("arbres", [(f"Arbres/SM_{n}", 0.) for n in noms], np.concatenate([t, f]))
    bilan = {"sous_bois": bois, "ecartes_port_et_mer": ecartes, "arbres": len(t), "par_modele": {n: int((choix == k).sum()) for k, n in enumerate(noms)}, "sur_un_versant": int(raide.sum()),
             "triangles_milliards": round(float((np.array([x["triangles"] for x in m])[choix]).sum() / 1e9), 2)}
    (RAPPORTS / "plantation.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
