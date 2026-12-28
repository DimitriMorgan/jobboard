"""Usure de la chaussée : où passent les roues, où tombent les feuilles, dans quel sens va la rue.

Les vues de rue libres montrent, sur presque toutes les chaussées de Papeete, deux bandes polies par voie, plus claires et plus brillantes que le reste, et des
feuilles le long des bordures. La place des voies vient de Donnees/vie.bin (88_vie.py), donc de la BD carto ; l'usure est déduite de l'importance de la rue.
Avaloirs : un tous les 45 m environ contre les bordures (grille dans le caniveau, bouche noire dans la bordure, dalle de béton derrière), d'après les mêmes vues. Déduits.
Sorties : produits/gltf/habillage/SM_avaloirs_*.glb, produits/gltf/habillage_avaloirs.json, produits/unreal/sol/T_Sol_Voies.png (distance à l'axe de la voie la plus proche, mailles de 50 cm, noir : sur l'axe, blanc : 2,5 m et plus) et
T_Sol_Trafic.png (mailles de 2 m : rouge, trafic ; vert, feuilles tombées ; bleu et transparence, cosinus et sinus du double de l'angle de la rue).
À lancer après 88. Lu par scripts/ue/sol.py. Usage : python scripts/95_chaussee.py
"""
import importlib
import json

import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, RAPPORTS

S, SOL, V = (importlib.import_module(n) for n in ("36_sol", "70_sol_textures", "88_vie"))
PORTEE = 2.5                            # m : au-delà, plus de traces
N, GROS = S.N, S.N // 4


def trajectoires():
    """Points tous les 40 cm des trajectoires où une voiture peut passer : position (est, nord), direction, trafic de 0 à 1."""
    q, t, w = [], [], []
    for x, drapeaux, classe in V.relire():
        if drapeaux & 16:                                               # sous terre
            continue
        a = np.c_[x[:, 0] + ORIGINE[0], ORIGINE[1] - x[:, 1]]
        a = V.reechantillonner(a, .4)[0]
        q.append(a), t.append(V.tangentes(a))
        w.append(np.full(len(a), (.35, .35, .6, .85, 1., 1.)[classe]))
    return np.concatenate(q), np.concatenate(t), np.concatenate(w)


def avaloirs():
    """Un avaloir tous les 35 à 55 m le long des bordures, hors des passages piétons, des ponts et des coins de rue. Rend leur nombre."""
    R, sol = importlib.import_module("78_rues"), importlib.import_module("maillage").Sol()
    rng, tas, n = np.random.default_rng(95), R.Tas("avaloirs"), 0
    trait, rue = shapely.from_wkb((S.SORTIE / "bordures.wkb").read_bytes()), SOL.chaussee()[0]
    shapely.prepare(rue)
    z_ = np.load(S.SORTIE / "passages.npy")
    zebres = shapely.union_all(shapely.linestrings(np.stack([z_[:, :2] + s * np.c_[-z_[:, 3], z_[:, 2]] * z_[:, k, None] for s, k in ((1, 4), (-1, 5))], 1)))
    noms, places, _ = importlib.import_module("91_trottoirs").instances("mobilier")
    pris, dalles = cKDTree(places[~np.isin(noms, list(V.VEHICULES))]), []
    ponts = sol.ponts["maille"] if sol.ponts else np.zeros(0, "i8")
    bas_ = np.load(S.SORTIE / "bateaux.npy")                                            # bordure abaissée par 78_rues.py : la bouche noire en dépasserait
    bateaux = shapely.STRtree(shapely.buffer(shapely.points(bas_[:, :2]), bas_[:, 2] + R.RAMPE + .5))
    FONTE, NOIR, DALLE = (46, 43, 40, 255), (8, 8, 8, 255), (74, 71, 64, 255)
    for l in shapely.get_parts(shapely.line_merge(shapely.multilinestrings([x for x in shapely.get_parts(trait) if x.geom_type == "LineString"]))):
        s = rng.uniform(8, 40)
        while s < l.length - 6:
            p, a, b = (np.array(l.interpolate(s + d).coords[0]) for d in (0, -.5, .5))
            loin = [np.array(l.interpolate(np.clip(s + d, 0, l.length)).coords[0]) for d in (-3, 3)]
            s += rng.uniform(35, 55)
            t = (b - a) / np.hypot(*(b - a))
            if np.hypot(*((loin[0] + loin[1]) / 2 - p)) > .12:                      # pas dans un coin de rue
                continue
            m = np.array([-t[1], t[0]])
            m = -m if rue.contains(shapely.Point(p + m * .4)) else m                # vers le trottoir
            coins = np.array([p - t * .5 - m * .42, p + t * .5 - m * .42, p + t * .55 + m * .78, p - t * .55 + m * .78])
            z = sol(np.r_[coins, p[None] - m * .02])
            maille = int((CARRE_Y0 + CARRE - p[1]) * 2) * N + int((p[0] - CARRE_X0) * 2)
            if np.isnan(z).any() or np.ptp(z) > .16 or np.isin(maille + np.array([0, 1, -1, N, -N]), ponts).any() or zebres.distance(shapely.Point(p)) < 2.7 or len(bateaux.query(shapely.Point(p), "intersects")) or pris.query(p)[0] < 1.2:
                continue
            u, bas = np.array([0, 1.]), (z[0] + z[1]) / 2
            pose = lambda s0, s1, q, zz, c, mat="Monument": R.ruban(tas, mat, [np.array([p + t * s0 + m * q[0], p + t * s1 + m * q[0]]), np.array([p + t * s0 + m * q[1], p + t * s1 + m * q[1]])],
                                                                    [np.full(2, zz[0]), np.full(2, zz[1])], np.r_[-m, 0] if abs(q[0] - q[1]) < .01 else R.HAUT, u * (s1 - s0), (0, abs(q[1] - q[0]) + abs(zz[1] - zz[0])), c)
            pose(-.48, .48, (-.41, -.015), (bas + .008, bas + .010), NOIR)          # le puits, puis la grille : cadre et barreaux
            for q in ((-.42, -.375), (-.055, -.01)):
                pose(-.5, .5, q, (bas + .022, bas + .022), FONTE)
            for x in np.linspace(-.47, .47, 13):
                pose(x - .017, x + .017, (-.40, -.03), (bas + .020, bas + .020), FONTE)
            q = p + t * np.linspace(-.42, .42, 3)[:, None]
            crete = np.maximum(sol(q), sol(q + m * R.BORDURE_L)).min() + R.BORDURE_H - .015
            if crete > bas + .04:
                pose(-.42, .42, (-.006, -.006), (bas + .012, crete), NOIR)          # bouche dans la bordure, sous son arête
            # dalle au ras du trottoir, avec sa tranche sur trois côtés
            tour = np.array([p + t * a + m * b for a, b in ((-.55, .78), (-.55, R.BORDURE_L - .01), (.55, R.BORDURE_L - .01), (.55, .78))])
            fond = sol(tour)
            x, y = (v.ravel() for v in np.meshgrid([0, .25, .5, .75, 1.], [0, .5, 1.]))
            plan = (1 - x) * ((1 - y) * fond[0] + y * fond[1]) + x * ((1 - y) * fond[3] + y * fond[2])
            fond = fond + max(np.nanmax(sol(tour[0] + (tour[3] - tour[0]) * x[:, None] + (tour[1] - tour[0]) * y[:, None]) - plan), 0)          # un trottoir bombé percerait la dalle
            R.ruban(tas, "Monument", [tour[[0, 3]], tour[[1, 2]]], [fond[[0, 3]] + .012, fond[[1, 2]] + .012], R.HAUT, u * 1.1, (0, .6), DALLE)
            for a, b, nor in ((0, 1, -t), (3, 2, t), (0, 3, m)):
                R.ruban(tas, "Monument", [tour[[a, b]], tour[[a, b]]], [fond[[a, b]] - .09, fond[[a, b]] + .012], np.r_[nor, 0], u, (0, .07), DALLE)
            n += 1
            dalles.append(p + m * .4)
    tas.ecrire()
    np.save(S.SORTIE / "avaloirs.npy", np.array(dalles))                     # 92b_poser_rue.py n'y pose rien
    return n


def main():
    q, t, w = trajectoires()
    rue = SOL.chaussee()[0]
    i, j = np.nonzero(S.dessiner([rue.buffer(1.5)]))
    c = np.c_[CARRE_X0 + (j + .5) / 2, CARRE_Y0 + CARRE - (i + .5) / 2]
    loin, k = cKDTree(q).query(c, distance_upper_bound=PORTEE + 1.5, workers=2)
    a = np.full((N, N), 255, "u1")
    a[i, j] = (np.minimum(loin / PORTEE, 1) * 255).round().astype("u1")
    SOL.ecrire("T_Sol_Voies", a)
    # Mailles de 2 m : trafic et sens de la rue, étalés un peu au-delà des voies
    gi, gj = np.divmod(np.arange(GROS * GROS), GROS)
    m = np.c_[CARRE_X0 + (gj + .5) * 2, CARRE_Y0 + CARRE - (gi + .5) * 2]
    l, k = cKDTree(q).query(m, distance_upper_bound=12., workers=2)
    vu = np.isfinite(l)
    trafic, sens = np.zeros(GROS * GROS, "f4"), np.zeros((GROS * GROS, 2), "f4")
    trafic[vu] = w[k[vu]] * np.clip(1.5 - l[vu] / 5, 0, 1)
    x, y = t[k[vu]].T
    sens[vu] = np.c_[x * x - y * y, 2 * x * y]                           # double de l'angle, vers l'est et vers le nord
    trafic = ndi.gaussian_filter(trafic.reshape(GROS, GROS), 1.)
    # Feuilles : sous les arbres et juste autour, plus le long des bordures, où l'eau et les roues les poussent
    demi = lambda x: x.reshape(GROS, 4, GROS, 4).mean((1, 3), dtype="f4")
    haut = np.nan_to_num(np.array(S.lire("hauteur"), "f4"))
    arbre = demi(((haut > 3) & (np.asarray(S.lire("bati")) == 0)).astype("f4"))
    feuilles = np.clip(ndi.gaussian_filter(arbre, 1.5) * 1.3, 0, 1)
    SOL.ecrire("T_Sol_Trafic", (np.dstack([trafic, feuilles, *(sens.reshape(GROS, GROS, 2) * .5 + .5).transpose(2, 0, 1)]) * 255).round().astype("u1"))
    bilan = {"avaloirs": avaloirs(), "km_de_trajectoires": round(len(q) * .4 / 1000, 1), "chaussee_a_moins_de_1_m_d_un_axe": round(float((loin[S.dessiner([rue])[i, j] > 0] < 1).mean()), 3), "part_couverte_de_feuillage": round(float(feuilles.mean()), 3)}
    (RAPPORTS / "chaussee.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
