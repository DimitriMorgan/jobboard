"""Couleur du sol à 50 cm et couleur de chaque toit, à partir de Sentinel-2 (10 m) et de la brillance laser (50 cm).

Un pixel Sentinel mélange goudron, toits, arbres et herbe. On connaît la part de chacun (36_sol.py, bâtiments), donc on
retrouve la couleur de chaque matière par moindres carrés, puis localement celle du sol nu et de chaque toit. La brillance
laser redonne ensuite le détail. Valeurs : lumière réfléchie par le sol, de 0 à 1 (pas des couleurs d'écran).
Sorties : data/travail/sol/{classes,couleur_sol,couleur_mesuree}.npy, data/produits/toits_couleur.json, docs/rapports/couleurs.json
"""
import importlib
import json

import geopandas as gpd
import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import nnls
from scipy.special import ndtri

from commun import CARRE, CARRE_X0, CARRE_Y0, PRODUITS, RAPPORTS

S = importlib.import_module("36_sol")
N, F = S.N, 8                       # F : mailles de 50 cm par maille de 4 m
M = N // F
FLOU = 1.3                          # étalement d'un pixel Sentinel-2, en mailles de 4 m
EAU, ROUTE, DESSERTE, OUVERT, TOIT, ARBRE = range(1, 7)
PELOUSE, MINERAL = np.array([.045, .077, .036], "f4"), np.array([.140, .115, .088], "f4")     # lus sur la photo, au milieu de sols plats et dégagés
# Clarté du satellite, teinte des photos libres : 10 m par pixel ternissent un toit isolé. Mairie, temple Siloama
TEINTES = {"BD129334": [.100, .022, .018], "BD83144": [.155, .265, .120]}
BETON = np.array([.124, .113, .094], "f4")            # sol minéral du centre et des quais, plus gris
NOMS = {ROUTE: "rue", DESSERTE: "desserte", OUVERT: "sol ouvert", ARBRE: "arbre"}


def reduire(a):
    return a.reshape(M, F, M, F).mean((1, 3), dtype="f4")


def etaler(a):
    return ndi.gaussian_filter(a.astype("f4"), FLOU)


def sentinel():
    """Rouge, vert, bleu réfléchis, au pas de 4 m."""
    return np.clip(importlib.import_module("50_apercu_web").photo(CARRE_X0, CARRE_Y0 + CARRE, M, M, F * S.PAS) / 1e4, 0, 1)


def separer(c, z, bati, arbre):
    """Sur 10 m, pelouse et béton se mélangent en une cendre grise qui n'existe pas. La teinte dit la part d'herbe : on rend à chacun sa
    couleur, lue sur la photo. Déduit : la place de l'herbe. Loin des murs et près des arbres d'abord ; presque pas en plein centre, sauf sous
    les arbres ; pas sur les quais, le port et l'aéroport (carte « mode d'occupation du sol »). Aucun sol plat et dégagé de la photo n'est plus
    sombre que ces deux couleurs : en dessous, c'est l'ombre des arbres et des murs, prise dans la photo. Les pentes boisées ne changent pas."""
    r = c[..., 0] / np.maximum(c[..., 1], 1e-3)
    a, b = np.maximum(MINERAL[0] - r * MINERAL[1], 0), np.maximum(r * PELOUSE[1] - PELOUSE[0], 0)
    f = np.clip(a / np.maximum(a + b, 1e-4), .01, .99)
    usage = S.couche("mode_occupation_sol", ["niveau_3"])
    centre = S.dessiner([S.quartiers()["centre"]]) > 0
    transport = S.dessiner(list(usage[usage.niveau_3 == "Infrastructure de transport"].geometry)) > 0
    couvert = flouter(arbre.astype("f4"), 12)
    f *= np.where(transport, .02, np.where(centre, np.clip(1.5 * couvert, .08, 1), 1))
    rng = np.random.default_rng(37)
    norme = lambda x: ((x - x.mean()) / x.std()).astype("f4")
    u = .9 * norme(np.minimum(ndi.distance_transform_edt(~bati) * S.PAS, 9)) + .6 * norme(couvert)
    for sigma, poids in ((3, .15), (14, .40)):
        u += poids * norme(ndi.gaussian_filter(rng.standard_normal((N, N), "f4"), sigma, truncate=2.5))
    herbe = 1 / (1 + np.exp(np.clip((ndtri(np.clip(1 - f, .001, .999)) - norme(u)) / .22, -30, 30)))
    ville = flouter((transport | centre).astype("f4"), 6)[..., None]
    mineral = MINERAL * (1 - ville) + BETON * ville
    moyenne = f * PELOUSE[1] + (1 - f) * MINERAL[1]
    clarte = np.clip(c[..., 1] / moyenne, .85, 3)
    neuf = (herbe[..., None] * PELOUSE + (1 - herbe[..., None]) * mineral) * clarte[..., None]
    gy, gx = np.gradient(ndi.gaussian_filter(z, 4), S.PAS)
    w = np.clip((.40 - np.hypot(gx, gy)) / .20, 0, 1)[..., None]
    return (c * (1 - w) + neuf * w).astype("f4")


def batiments():
    g = [gpd.read_file(PRODUITS / f"{f}.gpkg")[["id_bati", "geometry"]] for f in ("batiments", "batiments_osm")]
    ids = [i for t in g for i in t.id_bati]
    formes = [f for t in g for f in t.geometry]
    return ids, S.dessiner([(f, k + 1) for k, f in enumerate(formes)], type_="int32")


def flouter(a, s):
    """Flou gaussien. Les grands flous se calculent sur une image réduite : même résultat, bien plus vite."""
    k = 1
    while s / (2 * k) >= 1.5 and k < 16:
        k *= 2
    if k == 1:
        return ndi.gaussian_filter(a, s, truncate=2.5)
    q = ndi.gaussian_filter(a.reshape(N // k, k, N // k, k).mean((1, 3), dtype="f4"), s / k, truncate=2.5)
    return ndi.zoom(q, k, order=1, grid_mode=True, mode="nearest")


def boucher(v, bon, sigmas=(1, 3, 9, 30)):
    """Remplit les mailles sans mesure par la moyenne des voisines de même nature, de proche en proche."""
    r = np.where(bon, v, 0).astype("f4")
    fait = bon.copy()
    p0, v0 = bon.astype("f4"), r.copy()
    for s in sigmas:
        p, q = flouter(p0, s), flouter(v0, s)
        k = ~fait & (p > .02)
        r[k] = q[k] / p[k]
        fait |= k
    r[~fait] = np.median(v[bon]) if bon.any() else 0
    return r


def naturel(c):
    """Terre, herbe, sable, béton : jamais plus bleu que vert ni franchement rouge. Le reste est un toit voisin qui déborde."""
    v = c[..., 1]
    return np.stack([np.clip(c[..., 0], .62 * v, 1.45 * v), v, np.clip(c[..., 2], .35 * v, .9 * v)], -1)


def main():
    z = S.relief()
    b, d, h, r = (np.array(S.lire(k)) for k in ("brillance_sol", "brillance_dessus", "hauteur", "routes"))
    ids, bati = batiments()
    sur = np.nan_to_num(h, nan=0)
    arbre = (sur > 2) & (bati == 0)
    arbre = ndi.binary_closing(ndi.binary_opening(arbre, iterations=1), iterations=2) & (bati == 0)
    dessus = np.full((N, N), OUVERT, "u1")              # ce que voit le satellite
    dessus[r == 3], dessus[(r == 1) | (r == 2)] = ROUTE, DESSERTE
    sol = dessus.copy()                                 # ce qu'il y a par terre, sous les arbres
    dessus[bati > 0] = TOIT
    dessus[arbre] = ARBRE
    eau = z < .1
    dessus[eau & (dessus == OUVERT)] = EAU
    sol[eau & (sol == OUVERT)] = EAU
    S.garder("classes", sol)
    S.garder("arbres", arbre)

    # Couleur moyenne de chaque matière
    rouge = sentinel()
    part = {c: etaler(reduire(dessus == c)) for c in (EAU, ROUTE, DESSERTE, OUVERT, TOIT, ARBRE)}
    clarte = np.clip(np.nan_to_num(d, nan=1400) / 2400, 0, 1.3).astype("f4")
    toit_clair = etaler(reduire(np.where(dessus == TOIT, clarte, 0)))
    terre = part[EAU] < .02
    A = np.stack([part[ROUTE] + part[DESSERTE], part[TOIT], toit_clair, part[OUVERT], part[ARBRE]], -1)
    k = np.nonzero(terre.ravel())[0][::7]
    pur = np.array([nnls(A.reshape(-1, 5)[k], rouge.reshape(-1, 3)[k, c])[0] for c in range(3)])    # bande x matière
    modele = A @ pur.T
    reste = (rouge - modele)[terre]
    bilan = {"lumiere_reflechie_rvb": {n: pur[:, i].round(3).tolist() for n, i in (("rue", 0), ("toit_sombre", 1), ("toit_ajout_si_brillant", 2),
             ("sol_ouvert", 3), ("arbre", 4))}, "ecart_du_modele_rmse_rvb": np.sqrt((reste ** 2).mean(0)).round(4).tolist()}

    # Couleur locale : ce qui reste une fois les autres matières retirées, là où celle cherchée domine
    def locale(i, p, bas, haut, foi):
        autres = modele - A[..., [i]] * pur[:, i]
        c = np.clip((rouge - autres) / np.maximum(p, .05)[..., None], bas, haut)
        w = np.where(terre & (p > .15), p ** 2, 0).astype("f4")
        base = pur[:, i]
        q = ndi.gaussian_filter(w, 1.2) + 1e-6
        l = np.stack([ndi.gaussian_filter(c[..., x] * w, 1.2) for x in range(3)], -1)
        return (l + foi * base) / (q + foi)[..., None]
    ouvert = naturel(locale(3, part[OUVERT], .012, .30, .25))
    rue = locale(0, part[ROUTE] + part[DESSERTE], .04, .16, .6)
    gris = rue.mean(-1, keepdims=True)                  # le goudron est gris : on garde sa clarté, presque pas sa teinte
    rue = gris * (.8 + .2 * rue / gris)

    # Détail laser, par nature de sol : la brillance divisée par sa moyenne alentour
    couleur, mesuree = np.zeros((N, N, 3), "f4"), np.zeros((N, N, 3), "f4")
    haut = lambda c: np.stack([ndi.zoom(c[..., x], F, order=1, grid_mode=True, mode="nearest") for x in range(3)], -1)
    for groupe, teinte, force in (((ROUTE, DESSERTE), rue, .9), ((OUVERT,), ouvert, .75)):
        g = np.isin(sol, groupe)
        plein = boucher(b, g & np.isfinite(b) & ~(sur > .4))
        moyen = flouter(np.where(g, plein, 0).astype("f4"), 24) / np.maximum(flouter(g.astype("f4"), 24), 1e-3)
        m = np.clip(plein / np.maximum(moyen, 100), .45, 2.2) ** force
        c = haut(teinte)
        mesuree[g] = (c * m[..., None])[g]
        if OUVERT in groupe:
            c = separer(c, z, bati > 0, arbre)
        couleur[g] = (c * m[..., None])[g]
    S.garder("couleur_sol", np.clip(couleur, 0, .8).astype("f2"))
    S.garder("couleur_mesuree", np.clip(mesuree, 0, .8).astype("f2"))      # sans tirage : seule à servir aux relevés (76, 79)

    # Toits : couleur mesurée s'il est assez grand pour dominer un pixel, sinon clarté laser et teinte moyenne
    nb = np.maximum(ndi.sum_labels(np.ones((N, N), "u1"), bati, np.arange(1, len(ids) + 1)), 1)
    vu = np.isfinite(d) & (bati > 0) & (sur > 1.5)
    laser = ndi.median(np.where(vu, d, np.nan)[vu], bati[vu], np.arange(1, len(ids) + 1))
    laser = np.where(np.isfinite(laser), laser, np.nanmedian(laser))
    t = np.clip(laser / 2400, 0, 1.3)
    prevu = pur[:, 1] + t[:, None] * pur[:, 2]
    autres = modele - A[..., [1]] * pur[:, 1] - A[..., [2]] * pur[:, 2]
    vue = np.clip((rouge - autres) / np.maximum(part[TOIT], .05)[..., None], .02, .75)
    poids = np.where(terre, part[TOIT], 0) ** 3
    petit = bati[F // 2::F, F // 2::F]
    I = np.arange(1, len(ids) + 1)
    W = ndi.sum_labels(poids, petit, I)
    mes = np.stack([ndi.sum_labels(vue[..., x] * poids, petit, I) for x in range(3)], -1) / np.maximum(W, 1e-6)[:, None]
    foi = np.clip(W / 4, 0, 1)[:, None]                 # 1 : au moins 4 mailles pleines, soit 64 m²
    rvb = np.clip(foi * mes + (1 - foi) * prevu, .02, .75)
    table = {i: {"rvb": rvb[k].round(3).tolist(), "laser": int(laser[k]), "mesure": round(float(foi[k, 0]), 2)} for k, i in enumerate(ids)}
    table = {i: v | ({"rvb": TEINTES[i], "teinte": "photo"} if i in TEINTES else {}) for i, v in table.items()}
    (PRODUITS / "toits_couleur.json").write_text(json.dumps(table), encoding="utf-8")
    bilan |= {"toits": len(ids), "toits_couleur_surtout_mesuree": int((foi > .5).sum()), "part_de_surface": round(float(nb[foi[:, 0] > .5].sum() / nb.sum()), 2)}
    (RAPPORTS / "couleurs.json").write_text(json.dumps(bilan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(bilan, indent=1, ensure_ascii=False))
    np.save(S.SORTIE / "bati.npy", bati)


if __name__ == "__main__":
    main()
