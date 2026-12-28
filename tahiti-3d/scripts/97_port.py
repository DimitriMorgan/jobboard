"""Équipement déduit du port : cuves et réservoirs d'eau, et tours qui portent les passerelles de la gare maritime. Rien de ceci n'est mesuré.

Le contour, la robe et le toit des cuves viennent du laser et de la BD carto (33_batiments.py) ; ils ne bougent pas. S'y ajoute ce qu'une cuve de port porte
toujours : une cornière au bord du toit et des raidisseurs, un garde-corps de toit, un escalier tournant (ou une échelle à crinoline si la cuve est étroite),
une colonne d'arrosage, un piquage à vanne, un trou d'homme, un évent. Le côté choisi est le plus dégagé. Un réservoir d'eau n'a qu'une échelle, une trappe et un tuyau.
Tout s'efface dans la vue « Provenance ».
Entrées : 33_batiments.py (tuiles et batiments.gpkg), 32_terrain_gltf.py, 86b_passerelles.py
Sorties : produits/gltf/habillage/SM_port_*.glb, produits/gltf/habillage_port.json, docs/rapports/port.json
Usage : python scripts/97_port.py
"""
import importlib
import json

import geopandas as gpd
import numpy as np
import shapely

from commun import BATI, PRODUITS, RAPPORTS, TRAVAIL
from maillage import Sol

B = importlib.import_module("33_batiments")
P = importlib.import_module("86b_passerelles")
V = importlib.import_module("87_volumes")
M, N = P.M, P.N
barre, rond, carre, surface, oriente = N.barre, N.rond, N.carre, N.surface, N.oriente
ZINC, TOLE, TUYAU, ROUGE, SOMBRE, BETON = ((118, 121, 120, 255), (158, 160, 154, 255), (128, 131, 130, 255), (84, 16, 11, 255), (46, 47, 46, 255), (104, 101, 92, 255))
LARGE = 5.                      # m : rayon à partir duquel une cuve a un escalier tournant
MARCHE, PAS_M, EMMARCH = .20, .235, .75     # hauteur, pas et largeur des marches de l'escalier


def ouvrages():
    """Les cuves et réservoirs que 33_batiments.py reconnaît, avec leur rôle."""
    g = gpd.read_file(TRAVAIL / "emprises.gpkg", layer="bdcarto")
    g = g[g.categorie == 1].reset_index(drop=True)
    g["zone"] = B.zoner(g)
    s = gpd.read_file(BATI, layer="bati", columns=["id_source", "sous_categorie"], ignore_geometry=True)
    eau = set(s.id_source[s.sous_categorie == "STOCK_EAU_POTABLE"])
    return {b["id_bati"]: r for b in g.to_dict("records") if b["id_bati"] not in B.MODELES and (r := B.ouvrage(b, eau))}


class Cuve:
    """Repère d'une cuve : tout se place par un angle a et une distance d au mur."""
    def __init__(self, tas, forme, toit, sol):
        self.c = np.array(forme.centroid.coords[0])
        self.r = M.Repere(tas, *self.c, (1., 0.))
        v = np.asarray(shapely.geometry.polygon.orient(forme).exterior.coords)[:-1, :2] - self.c
        self.v, self.toit, self.sol = v, toit, sol
        self.R = np.sqrt(forme.area / np.pi)
        self.angles = np.unwrap(np.arctan2(v[:, 1], v[:, 0]))

    def rayon(self, a):
        """Distance de l'axe au mur dans la direction a, sur le contour à facettes."""
        u, p, q = np.array([np.cos(a), np.sin(a)]), self.v, np.roll(self.v, -1, 0)
        e = q - p
        d = u[0] * e[:, 1] - u[1] * e[:, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            t, k = (p[:, 0] * e[:, 1] - p[:, 1] * e[:, 0]) / d, (p[:, 0] * u[1] - p[:, 1] * u[0]) / d
        return float(t[(k >= -1e-9) & (k <= 1 + 1e-9) & (t > 0)].max())

    def point(self, a, d):
        return np.array([np.cos(a), np.sin(a)]) * (self.rayon(a) + d)

    def bas(self, p):
        return float(self.sol(np.atleast_2d(p)[:, :2] + self.c)[0])

    def haut(self, a, d=-.15):
        """Altitude du toit près du bord ; à défaut, NaN."""
        return altitude(self.toit, self.point(a, d) + self.c)

    def anneau(self, d, z, l, e, couleur):
        """Bande horizontale posée sur la robe, qui en suit les facettes."""
        n = len(self.v)
        g = np.array([self.v[i] * (1 + d / np.hypot(*self.v[i])) for i in range(n)])
        x = g * ((np.hypot(*g.T) + l) / np.hypot(*g.T))[:, None]
        for i in range(n):
            j = (i + 1) % n
            self.r.face([(*x[i], z - e / 2), (*x[j], z - e / 2), (*x[j], z + e / 2), (*x[i], z + e / 2)], couleur)
            self.r.face([(*g[i], z + e / 2), (*x[i], z + e / 2), (*x[j], z + e / 2), (*g[j], z + e / 2)], couleur)
            self.r.face([(*g[j], z - e / 2), (*x[j], z - e / 2), (*x[i], z - e / 2), (*g[i], z - e / 2)], couleur)


def altitude(toit, p):
    """Altitude du toit modelé à l'aplomb de p."""
    a, b, c = toit[:, 0], toit[:, 1], toit[:, 2]
    d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        u = ((p[0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (p[1] - a[:, 1])) / d
        v = ((b[:, 0] - a[:, 0]) * (p[1] - a[:, 1]) - (p[0] - a[:, 0]) * (b[:, 1] - a[:, 1])) / d
    k = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
    return float((a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2]))[k].max()) if k.any() else np.nan


def lisse(c, a0, a1, d, pas, porte=None):
    """Garde-corps de toit entre deux angles : poteaux, main courante, lisse, plinthe. Il suit le bord du toit modelé."""
    n = max(int(np.ceil(abs(a1 - a0) * c.R / pas)), 1)
    p = []
    for a in np.linspace(a0, a1, n + 1):
        z = c.haut(a, d)
        p.append((*c.point(a, d), z) if np.isfinite(z) else None)
    for q in p:
        if q:
            k = carre(q[0], q[1], .025, .025)
            c.r.fut(k, k, q[2] - .04, q[2] + 1.08, ZINC, False)
    for q, s in zip(p, p[1:]):
        if q and s:
            for h, l, e in ((1.08, .05, .05), (.56, .03, .03), (.08, .012, .12)):
                barre(c.r, np.array(q) + (0, 0, h), np.array(s) + (0, 0, h), l, e, ZINC)


def echelle(c, a, haut):
    """Échelle à crinoline fixée à la robe, du sol au toit."""
    u = np.array([np.cos(a), np.sin(a)])
    l = np.array([-u[1], u[0]])
    o = c.point(a, .22)
    z0 = c.bas(o) + .2
    q = lambda x, y, z: (*(o + l * x + u * y), z)
    for x in (-.22, .22):
        barre(c.r, q(x, 0, z0), q(x, 0, haut + 1.1), .03, .06, ZINC)
        barre(c.r, q(x, 0, haut + 1.08), q(x, -.42, haut + 1.08), .03, .05, ZINC)
        for z in np.arange(z0 + .5, haut, 2.4):                              # pattes, jusque dans la robe
            barre(c.r, q(x, 0, z), q(x, -.36, z), .03, .05, ZINC)
    for z in np.arange(z0 + .1, haut + .02, .3):
        barre(c.r, q(-.22, 0, z), q(.22, 0, z), .025, .025, ZINC)
    if haut - z0 > 3.2:
        w = np.linspace(0, np.pi, 6)
        arc = [(-.22, 0), *((-.36 * np.cos(x), .08 + .62 * np.sin(x)) for x in w), (.22, 0)]       # les arceaux partent des montants
        z = np.linspace(z0 + 2.2, haut + 1.05, max(int(round((haut + 1.05 - z0 - 2.2) / .95)), 1) + 1)
        for h in z:
            for i, j in zip(arc, arc[1:]):
                barre(c.r, q(*i, h), q(*j, h), .012, .05, ZINC)
        for i in arc[2:-2]:
            barre(c.r, q(*i, z[0]), q(*i, z[-1]), .035, .012, ZINC)


def escalier(c, a0, sens, n, z0, dz, da):
    """Escalier tournant posé sur la robe : marches de tôle, limon et garde-corps du côté du vide, consoles sous le limon."""
    bord = []
    for k in range(n):
        a, b, z = a0 + sens * da * k, a0 + sens * da * (k + 1), z0 + dz * (k + 1)
        q = np.array([(*c.point(x, y), z) for x, y in ((a, .10), (a, .10 + EMMARCH), (b, .10 + EMMARCH), (b, .10))])
        for d, vers in ((0., 1), (.04, -1)):
            surface(c.r, oriente(q - (0, 0, d), (0, 0, vers)), TOLE)
        c.r.face(oriente([q[0], q[1], q[1] - (0, 0, .04), q[0] - (0, 0, .04)], (*(q[0] - q[3])[:2], 0)), TOLE)
        bord.append(((a + b) / 2, z))
    bord = [bord[i] for i in sorted({*range(0, n, 4), n - 1})]
    p = [np.array((*c.point(a, .12 + EMMARCH), z)) for a, z in bord]
    for (a, z), q in zip(bord, p):
        k = carre(q[0], q[1], .022, .022)
        c.r.fut(k, k, q[2] - .2, q[2] + 1.02, ZINC, False)
        barre(c.r, (*c.point(a, -.02), z - .14), (*c.point(a, .12 + EMMARCH), z - .14), .05, .08, ZINC)
    for q, s in zip(p, p[1:]):
        barre(c.r, q - (0, 0, .1), s - (0, 0, .1), .03, .24, ZINC)
        for h, e in ((1.02, .05), (.52, .03)):
            barre(c.r, q + (0, 0, h), s + (0, 0, h), e, e, ZINC)


def tuyau(c, a, haut):
    """Piquage du bas : bride contre la robe, vanne à volant, coude jusqu'au sol. Et la colonne d'arrosage, qui rejoint l'anneau du haut."""
    r, u = c.r, np.array([np.cos(a), np.sin(a)])
    l = np.array([-u[1], u[0]])
    o = c.point(a, 0.)
    sol = c.bas(o + u * 1.7)
    z, g = max(c.bas(o + u * .2), sol) + .75, .14 if c.R > LARGE else .09

    def disque(d0, d1, rayon, couleur, n=10):
        w = np.arange(n) * 2 * np.pi / n
        x = [[(*(o + u * d + l * rayon * np.cos(k)), z + rayon * np.sin(k)) for k in w] for d in (d0, d1)]
        for i in range(n):
            j, m = (i + 1) % n, w[i] + np.pi / n
            r.face(oriente([x[0][i], x[0][j], x[1][j], x[1][i]], (*(l * np.cos(m)), np.sin(m))), couleur)
        for q, s in ((x[0], -1), (x[1], 1)):
            r.face(oriente(q, (*(u * s), 0)), couleur)
    disque(-.03, 1.7, g, TUYAU)
    for d in (.05, .62, 1.0):
        disque(d, d + .05, g * 1.75, SOMBRE)
    disque(.7, .96, g * 1.45, ROUGE)
    p = o + u * .83
    r.fut(rond(*p, .03, 6), rond(*p, .03, 6), z + g, z + g + .42, SOMBRE)
    r.fut(rond(*p, .2, 10), rond(*p, .2, 10), z + g + .38, z + g + .42, ROUGE)
    p = o + u * 1.6
    r.fut(rond(*p, g, 10), rond(*p, g, 10), min(sol, c.bas(p)) - .3, z + g * .6, TUYAU)
    # Colonne d'arrosage
    b = a + .9 / c.R
    p = c.point(b, .12)
    r.fut(rond(*p, .05, 8), rond(*p, .05, 8), c.bas(p) - .2, haut - .32, ROUGE)
    # Trou d'homme : tampon boulonné
    b = a - 1.3 / c.R
    u = np.array([np.cos(b), np.sin(b)])
    l, o, g = np.array([-u[1], u[0]]), c.point(b, 0.), .36
    z = c.bas(c.point(b, .3)) + .95
    disque(-.03, .22, .31, TOLE, 14)
    disque(.2, .26, g, ZINC, 14)


def habiller(tas, forme, role, toit, sol, autres, compte):
    """Rend la fiche de la cuve, ou None si son toit est trop irrégulier pour en connaître le bord."""
    c = Cuve(tas, forme, toit, sol)
    tour = np.arange(72) * np.pi / 36
    rive = np.array([c.haut(a) for a in tour])
    if np.isnan(rive).mean() > .1:
        return None
    haut, jeu = float(np.nanmedian(rive)), float(np.nanpercentile(rive, 95) - np.nanpercentile(rive, 5))
    pied = np.array([c.bas(c.point(a, .5)) for a in tour])
    if haut - np.nanmedian(pied) < 2. or np.isnan(pied).any():
        return None
    libre = np.array([shapely.distance(shapely.Point(c.point(a, 1.2) + c.c), autres) for a in tour]) if autres else np.full(72, 99.)
    gene = libre < 1.3
    fiche = {"role": role, "rayon_m": round(c.R, 1), "hauteur_m": round(haut - float(np.median(pied)), 1), "bord_irregulier_m": round(jeu, 2)}
    plat = jeu < .5
    if role == "cuve" and plat:
        c.anneau(0., haut - .05, .07, .10, TOLE)
        if haut - np.median(pied) > 8:
            c.anneau(0., haut - 1.25, .10, .08, TOLE)
        c.anneau(.05, haut - .34, .05, .05, ROUGE)                           # rampe d'arrosage, sous la cornière
    # Escalier tournant si la cuve est large et si l'arc est libre ; sinon échelle
    ouvert = None
    if role == "cuve" and c.R >= LARGE and plat:
        for a0 in tour[np.argsort(-libre, kind="stable")]:
            z0 = c.bas(c.point(a0, .5))
            n = int(np.ceil((haut - z0) / MARCHE))
            da = PAS_M / (c.R + .5)
            for sens in (1, -1):
                arc = a0 + sens * np.linspace(-.6 / c.R, da * n + 1. / c.R, 40)
                k = np.round(arc / (np.pi / 36)).astype(int) % 72
                if da * n < 5.6 and not gene[k].any() and np.nanmax(np.abs(pied[k[:12]] - z0)) < .5:
                    ouvert = (a0, sens, n, z0, (haut - z0) / n, da)
                    break
            if ouvert:
                break
    if ouvert:
        a0, sens, n, z0, dz, da = ouvert
        escalier(c, *ouvert)
        fin = a0 + sens * da * n
        q = [(*c.point(x, y), haut + .03) for x, y in ((fin, -.12), (fin, .10 + EMMARCH), (fin + sens * .9 / c.R, .10 + EMMARCH), (fin + sens * .9 / c.R, -.12))]
        for d, vers in ((0., 1), (.05, -1)):                                 # palier au bord du toit
            surface(c.r, oriente(np.array(q) - (0, 0, d), (0, 0, vers)), TOLE)
        for u, v in ((q[1], q[2]), (q[2], q[3])):
            for h, e in ((1.02, .05), (.52, .03)):
                barre(c.r, np.array(u) + (0, 0, h), np.array(v) + (0, 0, h), e, e, ZINC)
            for x in (u, v):
                k = carre(x[0], x[1], .022, .022)
                c.r.fut(k, k, haut, haut + 1.05, ZINC, False)
        barre(c.r, (*c.point(fin + sens * .45 / c.R, -.02), haut - .12), (*c.point(fin + sens * .45 / c.R, .1 + EMMARCH), haut - .06), .06, .1, ZINC)
        acces, trou = fin + sens * .45 / c.R, .5 / c.R
        fiche["escalier"] = n
        compte["escaliers"] += 1
        a_tuyau = a0 - sens * 3.2 / c.R
    else:
        acces, trou = float(tour[np.argmax(np.where(np.isfinite(rive), libre, -1))]), .36 / c.R
        echelle(c, acces, float(c.haut(acces)) if np.isfinite(c.haut(acces)) else haut)
        fiche["echelle"] = True
        compte["echelles"] += 1
        a_tuyau = acces + 2.6 / c.R
    if role == "cuve":
        if plat:
            lisse(c, acces + trou, acces - trou + 2 * np.pi, -.14, 2.2 if c.R >= LARGE else 1.4)
            compte["garde_corps_de_toit"] += 1
        choix = sorted(np.linspace(0, 2 * np.pi, 24, endpoint=False), key=lambda d: d if d < np.pi else 2 * np.pi - d)
        for d in choix:                                                      # le piquage, près de l'accès, là où il y a la place
            k = np.round((a_tuyau + d + np.array([-1.5, 0, 1.2]) / c.R) / (np.pi / 36)).astype(int) % 72
            if libre[k].min() > 1.6 and np.ptp(pied[k]) < .5:
                tuyau(c, a_tuyau + d, haut)
                compte["piquages"] += 1
                break
    else:
        lisse(c, acces + trou, acces + trou + 1.6 / c.R, -.2, .9)
        lisse(c, acces - trou, acces - trou - 1.6 / c.R, -.2, .9)
        u = np.array([np.cos(acces), np.sin(acces)])
        p = c.point(acces, -1.3)
        z = altitude(toit, p + c.c)
        if np.isfinite(z) and c.R > 2.5:                                     # trappe de visite
            q = np.array([p + u * x + np.array([-u[1], u[0]]) * y for x, y in ((-.45, -.45), (.45, -.45), (.45, .45), (-.45, .45))])
            c.r.fut(q, q, z - .1, z + .28, ZINC)
        p = c.point(acces + 1.4 / c.R, .14)
        c.r.fut(rond(*p, .09, 8), rond(*p, .09, 8), c.bas(p) - .2, haut - .5, TUYAU)
    z = altitude(toit, c.c)
    if np.isfinite(z):                                                       # évent
        c.r.fut(rond(0, 0, .13, 8), rond(0, 0, .13, 8), z - .1, z + .4, TOLE, False)
        c.r.fut(rond(0, 0, .3, 10), rond(0, 0, .08, 10), z + .38, z + .52, TOLE)
    return fiche


def main():
    g = gpd.read_file(PRODUITS / "batiments.gpkg").set_index("id_bati")
    osm = gpd.read_file(PRODUITS / "batiments_osm.gpkg")
    roles = ouvrages()
    formes = np.concatenate([g.geometry.values, osm.geometry.values])
    noms = np.concatenate([g.index.values, osm.id_bati.values])
    arbre, sol = shapely.STRtree(formes), Sol()
    tuiles = {t["fichier"].split("SM_Bati_")[1][:-4]: t for t in json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"] if "SM_Bati_" in t["fichier"]}
    toits, tas = {}, M.R.Tas("port")
    compte = {"cuves": 0, "reservoirs": 0, "escaliers": 0, "echelles": 0, "garde_corps_de_toit": 0, "piquages": 0}
    fiches, sans = {}, []
    for ident, role in sorted(roles.items()):
        if ident not in g.index:
            continue
        b = g.loc[ident]
        if b.tuile not in toits:
            t = tuiles[b.tuile]
            x = V.lire(PRODUITS / "gltf" / t["fichier"])["Toit"]
            toits[b.tuile] = (x["POSITION"] + (t["est"], t["nord"], 0.))[x["I"]]
        k = shapely.contains_xy(b.geometry.buffer(.3), *toits[b.tuile].mean(1)[:, :2].T)
        q = arbre.query(b.geometry.buffer(8))
        q = [formes[i] for i in q if noms[i] != ident]
        f = habiller(tas, b.geometry, role, toits[b.tuile][k], sol, shapely.union_all(q) if q else None, compte)
        if f is None:
            sans.append(ident)
            continue
        compte["cuves" if role == "cuve" else "reservoirs"] += 1
        fiches[ident] = f
    compte["tours_de_passerelle"] = P.tours(tas)
    r = {**compte, "sans_habillage": sans, "triangles": int(tas.ecrire()), "detail": fiches}
    (RAPPORTS / "port.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in r.items() if k != "detail"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
