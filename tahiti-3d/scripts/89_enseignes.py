"""Enseignes à la place réelle des commerces et services, d'après OpenStreetMap (© contributeurs OpenStreetMap, ODbL, via l'API Overpass).

Un mot courant dit l'activité, « PHARMACIE », « SNACK », jamais le nom ni la marque. Place : OpenStreetMap, ramenée au mur le plus proche qui donne sur la
rue. Forme, couleur, hauteur et lettres : déduites. Une activité inconnue, ou un point à plus de 14 m d'un mur (28 m pour un contour), ne donne rien.
Ces objets restent dans leur propre fichier, à part de ceux tirés de la BD carto.
Sorties : produits/gltf/habillage/SM_enseignes_*.glb, produits/gltf/habillage_enseignes.json, produits/enseignes_osm.json, docs/rapports/enseignes.json
Usage : python scripts/89_enseignes.py [telecharger]            après 87_volumes.py
"""
import importlib
import json
import subprocess
import sys
from collections import Counter

import geopandas as gpd
import mapbox_earcut
import numpy as np
import shapely
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from pyproj import Transformer

from commun import BRUT, CARRE, CARRE_X0, CARRE_Y0, CRS_TRAVAIL, PRODUITS, RAPPORTS
from maillage import lire_glb

V = importlib.import_module("87_volumes")
R = V.R
FICHIER = BRUT / "osm" / "commerces.json"
CLES = ("shop", "amenity", "tourism", "office", "healthcare", "craft")
MOTS = {
    "clothes": "VÊTEMENTS", "convenience": "ALIMENTATION", "general": "ALIMENTATION", "car": "AUTOMOBILES", "car_repair": "GARAGE", "supermarket": "SUPERMARCHÉ", "jewelry": "BIJOUTERIE",
    "furniture": "MEUBLES", "beauty": "BEAUTÉ", "hardware": "QUINCAILLERIE", "hairdresser": "COIFFURE", "sports": "SPORTS", "mobile_phone": "TÉLÉPHONIE", "gift": "CADEAUX",
    "doityourself": "BRICOLAGE", "computer": "INFORMATIQUE", "travel_agency": "VOYAGES", "optician": "OPTIQUE", "florist": "FLEURS", "confectionery": "CONFISERIE", "copyshop": "PHOTOCOPIES",
    "car_parts": "PIÈCES AUTO", "shoes": "CHAUSSURES", "variety_store": "BAZAR", "bakery": "BOULANGERIE", "electronics": "ÉLECTRONIQUE", "lighting": "LUMINAIRES", "chocolate": "CHOCOLATS",
    "bicycle": "CYCLES", "pastry": "PÂTISSERIE", "pet": "ANIMALERIE", "tattoo": "TATOUAGE", "motorcycle": "MOTOS", "fabric": "TISSUS", "art": "GALERIE D'ART", "alcohol": "VINS",
    "wine": "VINS", "coffee": "CAFÉ", "books": "LIBRAIRIE", "tiles": "CARRELAGE", "stationery": "PAPETERIE", "musical_instrument": "MUSIQUE", "music": "MUSIQUE",
    "medical_supply": "MATÉRIEL MÉDICAL", "laundry": "LAVERIE", "garden_centre": "JARDINERIE", "newsagent": "PRESSE", "greengrocer": "PRIMEUR", "toys": "JOUETS", "perfumery": "PARFUMERIE",
    "cosmetics": "PARFUMERIE", "printing": "IMPRIMERIE", "paint": "PEINTURES", "tyres": "PNEUS", "motorcycle_repair": "MOTOS", "leather": "MAROQUINERIE", "massage": "MASSAGES", "tea": "THÉS",
    "restaurant": "RESTAURANT", "fast_food": "SNACK", "cafe": "CAFÉ", "bar": "BAR", "bank": "BANQUE", "pharmacy": "PHARMACIE", "clinic": "CLINIQUE", "doctors": "MÉDECIN", "dentist": "DENTISTE",
    "cinema": "CINÉMA", "driving_school": "AUTO-ÉCOLE", "post_office": "POSTE", "car_rental": "LOCATION AUTO", "nightclub": "DISCOTHÈQUE", "theatre": "THÉÂTRE",
    "hotel": "HÔTEL", "guest_house": "PENSION", "hostel": "PENSION", "museum": "MUSÉE", "gallery": "GALERIE", "insurance": "ASSURANCES", "estate_agent": "IMMOBILIER", "lawyer": "AVOCAT",
    "laboratory": "LABORATOIRE", "photographer": "PHOTO", "key_cutter": "CLÉS MINUTE", "brewery": "BRASSERIE"}
B = V.BLANC
TONS = [(B, (74, 7, 6)), (B, (8, 26, 78)), ((92, 9, 8), B), ((8, 28, 84), B), ((10, 44, 24), B), ((7, 7, 8), B), ((150, 140, 116), (24, 13, 7)), ((24, 13, 7), (150, 138, 104)),
        (B, (6, 6, 7)), ((12, 46, 56), B), ((140, 96, 20), (6, 6, 7)), ((22, 23, 24), B)]
VERT = (8, 92, 34)
POLICE = FontProperties(family="DejaVu Sans", weight="bold")                 # livrée avec matplotlib, licence libre (Bitstream Vera)


def telecharger():
    x, y = Transformer.from_crs(CRS_TRAVAIL, 4326, always_xy=True).transform([CARRE_X0, CARRE_X0 + CARRE] * 2, [CARRE_Y0] * 2 + [CARRE_Y0 + CARRE] * 2)
    boite = f"({min(y):.5f},{min(x):.5f},{max(y):.5f},{max(x):.5f})"
    q = "[out:json][timeout:60];(" + "".join(f'nwr["{k}"]{boite};' for k in CLES) + ");out center tags meta;"
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["curl", "-sS", "--fail", "--retry", "3", "--max-time", "90", "-A", "asset-list/1.0", "--data-urlencode", f"data={q}", "-o", str(FICHIER),
                    "https://overpass-api.de/api/interpreter"], check=True)


def activites():
    """(position, mot, vient d'un point ou du milieu d'un contour, année de saisie), sans doublons."""
    t, r = Transformer.from_crs(4326, CRS_TRAVAIL, always_xy=True), []
    for e in json.loads(FICHIER.read_text(encoding="utf-8"))["elements"]:
        mot = next((MOTS[e["tags"][k]] for k in CLES if e["tags"].get(k) in MOTS), None)
        c = e if "lon" in e else e.get("center")
        if not mot or not c or any(k.startswith(("disused", "abandoned")) for k in e["tags"]):
            continue
        p = np.array(t.transform(c["lon"], c["lat"]))
        if not any(m == mot and np.hypot(*(p - q)) < 12 for q, m, *_ in r):
            r.append((p, mot, e["type"] == "node", int(e["timestamp"][:4])))
    return r


def lettres(mot, memoire={}):
    """Triangles du mot à plat, en unités de hauteur de capitale, et sa largeur."""
    if mot not in memoire:
        c = TextPath((0, 0), mot, size=1, prop=POLICE)
        haut = TextPath((0, 0), "H", size=1, prop=POLICE).get_extents().height
        forme = shapely.Polygon()
        for p in sorted((shapely.make_valid(shapely.Polygon(a)) for a in c.to_polygons(closed_only=True) if len(a) > 3), key=lambda p: -p.area):
            forme = forme.symmetric_difference(p)
        forme = shapely.simplify(shapely.affinity.scale(forme, 1 / haut, 1 / haut, origin=(0, 0)), .008)
        tri = []
        for p in shapely.get_parts(forme):
            if p.geom_type != "Polygon" or p.area < 1e-4:
                continue
            anneaux = [np.array(a.coords)[:-1] for a in (p.exterior, *p.interiors)]
            q = np.concatenate(anneaux)
            tri.append(q[mapbox_earcut.triangulate_float64(q, np.cumsum([len(a) for a in anneaux]).astype("u4")).reshape(-1, 3)])
        t = np.concatenate(tri)
        a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        envers = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0] < 0
        t[envers] = t[envers][:, ::-1]
        x0 = t[..., 0].min()
        t[..., 0] -= x0
        memoire[mot] = t, float(t[..., 0].max())
    return memoire[mot]


def main():
    if "telecharger" in sys.argv[1:] or not FICHIER.exists():
        telecharger()
    g = gpd.read_file(PRODUITS / "batiments.gpkg")
    formes, hauts = g.geometry.values, g.z_toit.values
    arbre = shapely.STRtree(formes)
    rue = shapely.from_wkb((R.S.SORTIE / "chaussee.wkb").read_bytes())
    shapely.prepare(rue)
    monument = g.id_bati.isin(importlib.import_module("80_monuments").SANS_AJOUT).values
    auvents = np.concatenate([lire_glb(PRODUITS / "gltf" / t["fichier"]) + (t["est"], t["nord"], 0)
                              for t in json.loads((PRODUITS / "gltf" / "habillage_auvents.json").read_text(encoding="utf-8"))["tuiles"]])
    milieu, dessus = auvents.mean(1), auvents[..., 2].max(1)
    lieux = activites()
    liste = []
    zones = shapely.STRtree(shapely.points([p for p, *_ in lieux]))
    for t in json.loads((PRODUITS / "gltf" / "batiments.json").read_text(encoding="utf-8"))["tuiles"]:
        if not len(zones.query(shapely.box(t["est"] - 140, t["nord"] - 140, t["est"] + 140, t["nord"] + 140))):
            continue
        x = V.lire(PRODUITS / "gltf" / t["fichier"])
        if "Mur" in x:
            liste += [m for m in V.murs(x["Mur"], np.array([t["est"], t["nord"], 0.])) if m["L"] > 1.6 and m["rive"] - m["pied"].max() > 2.5 and m["bas"] < .6 + m["pied"].min()]
    traits = shapely.linestrings(np.array([[m["a"], m["a"] + m["t"] * m["L"]] for m in liste]))
    murs = shapely.STRtree(traits)
    tuyaux = shapely.STRtree(shapely.points(json.loads((PRODUITS / "descentes.json").read_text(encoding="utf-8"))))          # 87_volumes.py
    pris, vol, tas, bilan, ecarts = {}, V.Volumes(), R.Tas("enseignes"), Counter(), []
    poses = []
    for n, (p, mot, point, _) in enumerate(lieux):
        portee = 14. if point else 28.
        choix = []
        for k in murs.query(shapely.Point(p), predicate="dwithin", distance=portee):
            m = liste[k]
            u = float(np.clip((p - m["a"]) @ m["t"], .8, max(m["L"] - .8, .8)))
            q = m["a"] + m["t"] * u
            devant = q + m["n"] * 1.6
            obstacle = arbre.query(shapely.Point(devant), predicate="intersects")
            if len(obstacle) and hauts[obstacle].max() > m["z0"] + 2:
                continue
            route = float(shapely.distance(rue, shapely.Point(devant)))
            if route > 25 or route > shapely.distance(rue, shapely.Point(q)):
                continue
            choix.append((np.hypot(*(p - q)) + .5 * route, k, u))
        for _, k, u in sorted(choix)[:4]:
            m = liste[k]
            dedans = arbre.query(shapely.Point(m["a"] + m["t"] * m["L"] / 2 - m["n"] * .12), predicate="intersects")
            if len(dedans) and monument[dedans[0]]:
                continue
            h = lambda c: V.hasard(n, c, 97)
            dessin, large = lettres(mot)
            taille = .24 + .10 * h(1.)
            taille = min(taille, (m["L"] - .5) / large)
            if taille < .15:
                continue
            long, haut = large * taille + .36, taille * 1.9
            sol = m["pied"][0] + (m["pied"][1] - m["pied"][0]) * u / m["L"]
            hf, w = m["rive"] / m["etages"], 0.
            niveau = max(int(np.ceil((sol - .6) / hf)), 0)
            if m["genre"] == 1 and m["rive"] > 5:
                z = niveau * hf + min(2.75, hf - .35) + .06
            else:
                z = min(sol + 2.5, m["rive"] - haut - .16)
            if m["balcon"] and niveau + 1 < m["etages"]:
                z, w = (niveau + 1) * hf - .12, V.BALCON + .02
            c = m["a"] + m["t"] * u + m["n"] * .5
            pres = np.hypot(*(milieu[:, :2] - c).T) < 1.6
            if pres.any() and 2 < dessus[pres].max() - m["z0"] - sol < 4.6:
                z = max(z, dessus[pres].max() - m["z0"] + .06)
            if z - sol < 2.05 or z + haut > m["rive"] - .05:
                continue
            # Glisser le long du mur jusqu'à une place libre
            libre = None
            for d in sorted(np.arange(-6, 6.1, .5), key=abs):
                a = u + d - long / 2
                if a > .1 and a + long < m["L"] - .1 and V.sommet(m, a, a + long) > z + haut + .05 and all(a > e + .3 or a + long < b - .3 for b, e in pris.get(k, ())) \
                        and not len(tuyaux.query(shapely.LineString([m["a"] + m["t"] * a, m["a"] + m["t"] * (a + long)]), predicate="dwithin", distance=.22)):
                    libre = a
                    break
            if libre is None:
                continue
            pris.setdefault(k, []).append((libre, libre + long))
            fond, encre = (B, VERT) if mot == "PHARMACIE" else TONS[int(h(2.) * len(TONS))]
            allume = 255 if h(3.) < .6 else 0
            coin = lambda x, y, s: np.r_[m["a"] + m["t"] * (libre + x) + m["n"] * s, m["z0"] + z + y]
            f, s = w + .17, w + .01
            for q in ([(0, 0, f), (long, 0, f), (long, haut, f), (0, haut, f)], [(0, haut, f), (long, haut, f), (long, haut, s), (0, haut, s)], [(0, 0, s), (long, 0, s), (long, 0, f), (0, 0, f)],
                      [(0, 0, s), (0, 0, f), (0, haut, f), (0, haut, s)], [(long, 0, f), (long, 0, s), (long, haut, s), (long, haut, f)]):
                vol.face([coin(*c) for c in q], fond, "Enseigne", allume)
            for tri in dessin:
                vol.face([coin(.18 + x * taille, (haut - taille) / 2 + y * taille, f + .012) for x, y in tri], encre, "Enseigne", allume)
            if mot == "PHARMACIE":                                            # la croix verte, en drapeau
                for v0, v1, w0, w1 in ((.0, .78, .52, .78), (.26, .52, .26, .52), (.26, .52, .78, 1.04)):
                    for x in (-.06, .06):
                        q = [coin(-.3 + x, y, w + e) for e, y in ((w0, v0), (w1, v0), (w1, v1), (w0, v1))]
                        vol.face(q if (np.cross(q[1] - q[0], q[2] - q[0])[:2] @ m["t"]) * x > 0 else q[::-1], VERT, "Enseigne", 255)
                vol.boite(m, libre - .32, libre - .28, z + .37, z + .41, w, w + .26, V.ZINC)
            bilan[mot] += 1
            poses.append({"mot": mot, "est": round(float(coin(long / 2, 0, f)[0]), 2), "nord": round(float(coin(long / 2, 0, f)[1]), 2), "z": round(float(m["z0"] + z), 2),
                          "cap": round(float(np.degrees(np.arctan2(*m["n"]))) % 360, 1), "largeur": round(long, 2)})
            ecarts.append(float(np.hypot(*(p - (m["a"] + m["t"] * (libre + long / 2))))))
            break
    if not vol.boites:
        vol.boites.append((0,) * 15)
    vol.ecrire(tas)
    r = {"activites_lues": len(lieux), "enseignes_posees": sum(bilan.values()), "distance_au_point_osm_mediane_m": round(float(np.median(ecarts)), 1), "distance_max_m": round(max(ecarts), 1),
         "annees_de_saisie": dict(sorted(Counter(a for *_, a in lieux).items())), "par_mot": dict(bilan.most_common()), "triangles": int(tas.ecrire())}
    (PRODUITS / "enseignes_osm.json").write_text(json.dumps(poses, ensure_ascii=False), encoding="utf-8")
    (RAPPORTS / "enseignes.json").write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
