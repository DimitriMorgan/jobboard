"""Photothèque de référence : inventaire, téléchargement d'une sélection, couverture.

Usage : python scripts/40_photos.py [inventaire] [commons] [telecharger] [couverture]
Sans argument : tout. Sorties : refs/index.csv, docs/couverture-photo.md, docs/rapports/couverture-photo.png.
Les images vont dans refs/auto/ (hors Git), ou G:\\Tahiti3D\\data\\refs_auto sous Windows.
Rien ne vient de Google, Bing ou Facebook.
"""
import concurrent.futures as cf
import html
import json
import re
import sys
import time
from urllib.parse import unquote

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
import shapely
from shapely.geometry import LineString, Point, box

from commun import (BATI, BRUT, CRS_BATI, DONNEES, OVERTURE, PHOTOS, PILOTE, RACINE, RAPPORTS,
                    TAHITI_MOOREA)
from commun import CRS_TRAVAIL as CRS

INDEX = RACINE / "refs" / "index.csv"
PAGE = RACINE / "docs" / "couverture-photo.md"
INV_RUE = DONNEES / "travail" / "panoramax.gpkg"
INV_COMMONS = DONNEES / "travail" / "commons.json"
PANORAMAX = "https://api.panoramax.xyz/api/search"
COMMONS = "https://commons.wikimedia.org/w/api.php"
AGENT = {"User-Agent": "photo-inventory/1.0"}

PAS_RUE = 12         # une photo de rue tous les 12 m suffit comme référence
PORTEE_REPERE = 120  # au-delà, une façade est trop petite dans une photo à 360°
PORTEE_BATI = 40
CHAMP_PHONE = 70     # champ horizontal supposé quand la photo ne le donne pas (degrés)

# Nom affiché -> motif cherché dans les noms OpenStreetMap, ou position en EPSG:3297.
REPERES = {
    "Cathédrale": r"^Cathédrale Notre-Dame",
    "Marché": r"^Marché Municipal",
    "Mairie": (227594, 8059165),
    "Gare maritime": r"^Gare Maritime$",
    "Centre Vaima": r"^Centre Vaima$",
    "Présidence": r"^Présidence de la Polyn",
    # OSM nomme « Tetuna'e » l'hémicycle de l'Assemblée ; voir docs/audit.md, section 3.
    "Assemblée (hémicycle)": r"^Bâtiment Tetuna",
    "Immeuble Tetuna'e (probable)": (227351, 8058613),
    "Haut-commissariat": r"^Haut-Commissariat$",
    "Temple de Paofai (Siloama)": r"^Temple Siloama",
    "Maison de la culture": r"^Te Fare Tauhiti Nui",
    "Grand Théâtre": r"^Grand Théâtre",
    "Poste": r"^Bureau de Poste de Papeete",
    "Temple Kanti": r"^Temple chinois Kanti",
    "Temple mormon": r"^Temple mormon",
    "Polyclinique Paofai": r"^Polyclinique Paofai",
    "Phares et balises (Motu Uta)": r"^Subdivision des phares",
}


# ---------------------------------------------------------------- Panoramax
def chercher(b, niveau=0):
    """L'API plafonne à 1 000 photos par requête : on coupe la zone en quatre si besoin."""
    for essai in range(5):
        try:
            r = requests.get(PANORAMAX, params={"bbox": ",".join(map(str, b)), "limit": 1000},
                             headers=AGENT, timeout=40)
            r.raise_for_status()
            f = r.json()["features"]
            break
        except (requests.RequestException, KeyError, ValueError):
            time.sleep(1.5 * 2 ** essai)
    else:
        raise RuntimeError(f"Panoramax ne répond pas pour {b}")
    if len(f) < 1000:
        return f
    if niveau > 9:
        raise RuntimeError(f"zone encore pleine après découpe : {b}")
    x0, y0, x1, y1 = b
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    return sum((chercher(c, niveau + 1) for c in
                ((x0, y0, xm, ym), (xm, y0, x1, ym), (x0, ym, xm, y1), (xm, ym, x1, y1))), [])


def inventaire_rue():
    x0, y0, x1, y1 = TAHITI_MOOREA
    k = 6
    dx, dy = (x1 - x0) / k, (y1 - y0) / k
    cases = [(x0 + i * dx, y0 + j * dy, x0 + (i + 1) * dx, y0 + (j + 1) * dy)
             for i in range(k) for j in range(k)]
    vus = {}
    with cf.ThreadPoolExecutor(6) as ex:
        for lot in ex.map(chercher, cases):
            vus |= {f["id"]: f for f in lot}
    lignes = []
    for f in vus.values():
        p = f["properties"]
        o = p.get("pers:interior_orientation") or {}
        champ = o.get("field_of_view")
        lignes.append({
            "id": f["id"], "auteur": p.get("geovisio:producer") or f["providers"][-1]["name"],
            "licence": p.get("license"), "date": (p.get("datetimetz") or p["datetime"])[:16],
            "azimut": p.get("view:azimuth"), "champ": champ,
            "precision_m": p.get("quality:horizontal_accuracy"), "appareil": o.get("camera_model"),
            "hd": f["assets"]["hd"]["href"], "sd": f["assets"]["sd"]["href"],
            "page": f"https://api.panoramax.xyz/#focus=pic&pic={f['id']}",
            "geometry": Point(f["geometry"]["coordinates"][:2])})
    g = gpd.GeoDataFrame(lignes, crs="EPSG:4326").to_crs(CRS)
    g.to_file(INV_RUE, driver="GPKG")
    print("Panoramax :", len(g), "photos sur Tahiti et Moorea")


# ---------------------------------------------------------------- Wikimedia Commons
def commons(**p):
    """Le site impose un débit : on attend ce qu'il demande, sans insister."""
    for _ in range(25):
        r = requests.get(COMMONS, params=p | {"format": "json", "maxlag": 5}, headers=AGENT, timeout=60)
        if r.status_code == 200 and "error" not in r.json():
            time.sleep(1)
            return r.json()
        time.sleep(int(r.headers.get("retry-after") or 5) + 2)
    raise RuntimeError(f"Commons refuse la requête ({r.status_code})")


def texte(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " ", h or ""))).strip()


def date(t):
    """Date ISO si elle existe, sinon l'année trouvée dans un texte libre (« Taken on 19 February 2010 »)."""
    m = re.search(r"\d{4}-\d{2}(-\d{2})?", t or "") or re.search(r"\b(18|19|20)\d{2}\b", t or "")
    return m[0] if m else ""


def inventaire_commons():
    pages = json.loads(INV_COMMONS.read_text(encoding="utf-8")) if INV_COMMONS.exists() else {}
    infos = {"prop": "imageinfo|coordinates", "iiprop": "url|user|size|timestamp|extmetadata|mime",
             "iiurlwidth": 1920, "colimit": 50, "action": "query",
             "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist|DateTimeOriginal|ImageDescription|Restrictions"}
    requetes = {
        "autour du pilote": {"generator": "geosearch", "ggscoord": "-17.540|-149.567", "ggsradius": 3000,
                             "ggslimit": 50, "ggsnamespace": 6}}
    for c in ("Papeete", "Buildings in Papeete", "Port of Papeete", "Marché de Papeete",
              "Cathédrale Notre-Dame de Papeete", "City hall of Papeete", "Streets in Papeete",
              "Aerial photographs of Tahiti", "Mount Orohena", "Aorai", "Pointe Vénus"):
        requetes[c] = {"generator": "categorymembers", "gcmtitle": f"Category:{c}", "gcmtype": "file", "gcmlimit": 50}
    for nom, q in requetes.items():
        suite, n = {}, 0
        while True:
            d = commons(**infos, **q, **suite)
            for p in d.get("query", {}).get("pages", {}).values():
                n += p["title"] not in pages
                # une page revient en plusieurs morceaux : on complète sans écraser
                pages.setdefault(p["title"], {}).update({k: v for k, v in p.items() if v})
            suite = d.get("continue")
            if not suite:
                break
        INV_COMMONS.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
        print(f"Commons, {nom} : {n} nouvelles, {len(pages)} au total", flush=True)


def table_commons():
    lignes = []
    if not INV_COMMONS.exists():
        return pd.DataFrame(lignes)
    for titre, p in json.loads(INV_COMMONS.read_text(encoding="utf-8")).items():
        i = (p.get("imageinfo") or [None])[0]
        if not i or i["mime"] not in ("image/jpeg", "image/png"):
            continue
        m = {k: texte(v.get("value")) for k, v in i.get("extmetadata", {}).items()}
        c = (p.get("coordinates") or [{}])[0]
        lignes.append({"source": "Wikimedia Commons", "titre": titre[5:], "url": i["descriptionurl"],
                       "image": i.get("thumburl") or i["url"], "auteur": m.get("Artist") or i.get("user"),
                       "licence": m.get("LicenseShortName"), "date": date(m.get("DateTimeOriginal")),
                       "lon": c.get("lon"), "lat": c.get("lat"),
                       "sujet": (m.get("ImageDescription") or titre[5:])[:160]})
    return pd.DataFrame(lignes)


# ---------------------------------------------------------------- géométrie
def batiments():
    b = gpd.read_file(BATI, bbox=PILOTE).to_crs(CRS)
    b["geometry"] = b.geometry.buffer(0)
    return b[~b.is_empty].reset_index(drop=True)


def reperes():
    o = gpd.read_file(OVERTURE, layer="batiments", mask=box(*PILOTE)).to_crs(CRS)
    o["nom"] = o.names.map(lambda s: json.loads(s)["primary"] if isinstance(s, str) else "")
    sortie = {}
    for nom, cle in REPERES.items():
        g = o[o.contains(Point(cle))] if isinstance(cle, tuple) else o[o.nom.str.contains(cle)]
        if len(g):
            sortie[nom] = shapely.union_all(g.geometry.values).buffer(0)
        else:
            print("repère introuvable :", nom)
    return sortie


def vues_directes(photos, cibles, obstacles, portee):
    """Couples (photo, cible) à portée, dans le champ, sans autre bâtiment entre les deux.

    Calcul en plan : une façade masquée par un arbre ou un mur compte quand même comme vue.
    """
    arbre = shapely.STRtree(obstacles)
    paires = []
    for ic, c in enumerate(cibles):
        for ip in np.flatnonzero(shapely.dwithin(photos.geometry.values, c, portee)):
            p = photos.geometry.values[ip]
            if c.contains(p):
                continue
            q = shapely.shortest_line(p, c).coords[-1]
            champ = photos.champ.values[ip]
            if champ != 360:
                az = np.degrees(np.arctan2(q[0] - p.x, q[1] - p.y))
                ecart = abs((az - photos.azimut.values[ip] + 180) % 360 - 180)
                if not ecart <= (champ if champ == champ else CHAMP_PHONE) / 2:
                    continue
            rayon = LineString([(p.x, p.y), q])
            gene = [o for o in arbre.query(rayon, predicate="intersects")
                    if obstacles[o].intersection(c).area < 0.2 * obstacles[o].area
                    and obstacles[o].intersection(rayon).length > 0.5]
            if not gene:
                paires.append((ip, ic))
    return np.array(paires, dtype=int).reshape(-1, 2)


def rue_pilote():
    g = gpd.read_file(INV_RUE)
    return g[g.within(gpd.GeoSeries([box(*PILOTE)], crs=CRS_BATI).to_crs(CRS).iloc[0])].reset_index(drop=True)


def selection(g, vues_reperes):
    """Une photo tous les PAS_RUE mètres par série, plus tout ce qui voit un repère de près."""
    garder = np.zeros(len(g), bool)
    for _, lot in g.sort_values("date").groupby(["auteur", g.date.str[:7]]):
        pris = []
        for i, p in lot.geometry.items():
            if all(p.distance(q) >= PAS_RUE for q in pris[-400:]):
                pris.append(p)
                garder[i] = True
    return garder, np.isin(np.arange(len(g)), vues_reperes[:, 0])


# ---------------------------------------------------------------- étapes
def titre_commons(url):
    return unquote(str(url)).split("/File:")[-1].replace("_", " ")


def usage(licence):
    l = (licence or "").upper()
    if re.search(r"PUBLIC|CC0|\bPD\b", l) or re.fullmatch(r"CC BY \d\.\d.*", l):
        return "utilisable en texture"
    # Partage à l'identique : une texture tirée de la photo devrait garder la même licence.
    return "référence visuelle"


def construire_index():
    g = rue_pilote()
    rep = reperes()
    b = batiments().geometry.values
    v = vues_directes(g, list(rep.values()), b, PORTEE_REPERE)
    noms = list(rep)
    garder, repere = selection(g, v)
    ll = g.to_crs("EPSG:4326").geometry
    lignes = []
    for i, p in g.iterrows():
        vus = [noms[c] for c in v[v[:, 0] == i, 1]]
        fichier = f"rue/{p.date[:7]}_{p.id}.jpg" if garder[i] or repere[i] else ""
        lignes.append({"fichier": fichier, "source": "Panoramax", "url": p.page, "auteur": p.auteur,
                       "licence": p.licence, "date": p.date, "lon": round(ll[i].x, 6), "lat": round(ll[i].y, 6),
                       "direction": p.azimut, "champ": p.champ,
                       "sujet": "rue ; " + ", ".join(vus) if vus else "rue",
                       "usage": usage(p.licence), "image": p.hd if repere[i] else p.sd})
    t = pd.DataFrame(lignes)
    c = table_commons()
    if len(c):
        c["fichier"] = [("commons/" + re.sub(r"[^\w.-]+", "_", x))[:120] for x in c.titre]
        c.loc[c.licence.isna() | (c.licence == ""), "fichier"] = ""  # sans licence lue, le lien seul
        c["usage"] = c.licence.map(usage)
        t = pd.concat([t, c.drop(columns="titre")], ignore_index=True)
    f = BRUT / "monuments" / "manifeste.json"                             # photos regardées pour 80 et 86, choisies à la main
    if f.exists():
        m = pd.DataFrame([{"fichier": "monuments/" + n, "source": "Wikimedia Commons", "url": x["page"], "auteur": x["auteur"], "licence": x["licence"],
                           "date": x["date"], "sujet": x["desc"][:300], "usage": "référence visuelle", "image": x["image"]}
                          for n, x in json.loads(f.read_text(encoding="utf-8")).items() if x["licence"]])
        t = pd.concat([t, m[~m.url.map(titre_commons).isin(set(t.url.map(titre_commons)))]], ignore_index=True)
    INDEX.parent.mkdir(exist_ok=True)
    t.to_csv(INDEX, index=False, encoding="utf-8")
    print("index :", len(t), "photos, dont", (t.fichier != "").sum(), "à télécharger")
    return t


def telecharger():
    t = pd.read_csv(INDEX)
    t = t[t.fichier.notna()]
    bloques = set()

    def un(l):
        dest = PHOTOS / l.fichier
        if dest.exists() or l.source in bloques:
            return 0
        dest.parent.mkdir(parents=True, exist_ok=True)
        for essai in range(8):
            try:
                r = requests.get(l.image, headers=AGENT, timeout=90)
                if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                    dest.write_bytes(r.content)
                    return len(r.content)
                attente = int(r.headers.get("retry-after") or 2 * (essai + 1))
                if attente > 120:  # le site nous demande de revenir plus tard : on obéit
                    bloques.add(l.source)
                    return 0
                time.sleep(attente)
            except requests.RequestException:
                time.sleep(2 * (essai + 1))
        print("échec :", l.fichier)
        return 0

    total = 0
    for source, lot in t.groupby("source"):
        with cf.ThreadPoolExecutor(4 if source == "Panoramax" else 1) as ex:
            total += sum(ex.map(un, lot.itertuples()))
    print("téléchargé :", round(total / 1e6), "Mo")
    if bloques:
        print("trop de demandes depuis cette adresse, relancer plus tard :", ", ".join(bloques))


def ecrire_page(resume, lignes, cases, t):
    """Remplace la partie chiffrée de docs/couverture-photo.md, entre les deux balises."""
    def tableau(entetes, rangs):
        return "\n".join(["| " + " | ".join(entetes) + " |", "|" + "---|" * len(entetes)]
                         + ["| " + " | ".join(map(str, x)) + " |" for x in rangs])

    c = t[t.source != "Panoramax"]
    es, ns = sorted(cases.E.unique()), sorted(cases.N.unique(), reverse=True)
    k = cases.set_index(["N", "E"])
    grille = [[f"**{n}**"] + [f"{k.rue[n, e] + k.commons[n, e]} ph., {k.vus[n, e]}/{k.bati[n, e]}" if k.bati[n, e] else "–"
                              for e in es] for n in ns]
    blocs = [
        f"- **{resume['vus']} bâtiments sur {resume['batiments']}** ({100 * resume['vus'] / resume['batiments']:.1f} %) "
        "sont visibles depuis au moins une photo de rue libre, à moins de 40 m et sans autre bâtiment devant.",
        f"- **{resume['cases_baties_sans_photo']} carrés de 500 m sur {resume['cases_baties']}** contenant des bâtiments n'ont aucune photo.",
        f"- {resume['photos_rue']} photos de rue Panoramax dans le pilote, {len(c)} photos Wikimedia Commons, "
        f"dont {int(c.lon.notna().sum())} localisées.",
        f"- Utilisables en texture (domaine public, CC0, CC BY) : {int((t.usage == 'utilisable en texture').sum())}. "
        "Toutes les photos de rue sont en CC BY-SA 4.0 : référence visuelle.",
        "", "### Par carré de 500 m", "",
        "Coin sud-ouest du carré en EPSG:3297. Lecture : photos trouvées, puis bâtiments vus / bâtiments présents.", "",
        tableau(["N \\ E"] + [str(e) for e in es], grille), "", "### Par bâtiment repère", "",
        tableau(list(lignes[0]), [l.values() for l in lignes])]
    texte = PAGE.read_text(encoding="utf-8")
    debut, fin = "<!-- chiffres -->", "<!-- /chiffres -->"
    a, b = texte.index(debut) + len(debut), texte.index(fin)
    PAGE.write_text(texte[:a] + "\n" + "\n".join(blocs) + "\n" + texte[b:], encoding="utf-8")


def couverture():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    g, b, rep = rue_pilote(), batiments(), reperes()
    t = pd.read_csv(INDEX)
    c = t[(t.source != "Panoramax") & t.lon.notna()]
    c = gpd.GeoDataFrame(c, geometry=gpd.points_from_xy(c.lon, c.lat), crs="EPSG:4326").to_crs(CRS)
    vb = vues_directes(g, list(b.geometry.values), b.geometry.values, PORTEE_BATI)
    b["vues"] = np.bincount(vb[:, 1], minlength=len(b))
    x0, y0, x1, y1 = gpd.GeoSeries([box(*PILOTE)], crs=CRS_BATI).to_crs(CRS).total_bounds
    xs, ys = np.arange(x0 // 500 * 500, x1, 500), np.arange(y0 // 500 * 500, y1, 500)
    cen = b.geometry.centroid
    cases = []
    for y in ys[::-1]:
        for x in xs:
            k = box(x, y, x + 500, y + 500)
            nb = cen.within(k)
            cases.append({"E": int(x), "N": int(y), "rue": int(g.within(k).sum()), "commons": int(c.within(k).sum()),
                          "bati": int(nb.sum()), "vus": int((b.vues[nb] > 0).sum())})
    cases = pd.DataFrame(cases)
    v = vues_directes(g, list(rep.values()), b.geometry.values, PORTEE_REPERE)
    lignes = []
    for i, (nom, geom) in enumerate(rep.items()):
        ph = g.iloc[v[v[:, 1] == i, 0]]
        d = ph.distance(geom)
        # Quels côtés sont vus : secteur (N, E, S, O) d'où la photo regarde le bâtiment.
        ctr = geom.centroid
        cote = {"NESO"[int(((np.degrees(np.arctan2(p.x - ctr.x, p.y - ctr.y)) + 45) % 360) // 90)] for p in ph.geometry}
        lignes.append({"Repère": nom, "Photos de rue": len(ph), "La plus proche (m)": round(d.min()) if len(d) else "–",
                       "Vu depuis": " ".join(x for x in "NESO" if x in cote) or "–",
                       "Commons à moins de 60 m": int((c.distance(geom) < 60).sum()),
                       "Années": ", ".join(sorted({x[:4] for x in ph.date})) or "–"})
    r = pd.DataFrame(lignes)
    cases.to_csv(RAPPORTS / "couverture_500m.csv", index=False)

    fig, ax = plt.subplots(figsize=(13, 11))
    b[b.vues == 0].plot(ax=ax, color="0.8")
    b[b.vues > 0].plot(ax=ax, color="#2a9d8f")
    g.plot(ax=ax, color="#e76f51", markersize=3)
    if len(c):
        c.plot(ax=ax, color="#264653", markersize=22, marker="^")
    for k in cases.itertuples():
        ax.plot([k.E, k.E + 500, k.E + 500, k.E, k.E], [k.N, k.N, k.N + 500, k.N + 500, k.N], color="0.6", lw=.4)
        if k.bati:
            ax.text(k.E + 12, k.N + 470, f"{k.rue + k.commons} ph.  {k.vus}/{k.bati} bât.", fontsize=6.5, va="top", clip_on=True)
    ax.set(xlim=(x0, x1), ylim=(y0, y1), title="Photos libres trouvées. Vert : bâtiment visible depuis une photo de rue. "
           "Orange : photo de rue. Triangle : Commons")
    ax.axis("off")
    fig.savefig(RAPPORTS / "couverture-photo.png", dpi=90, bbox_inches="tight")
    resume = {"batiments": len(b), "vus": int((b.vues > 0).sum()), "photos_rue": len(g),
              "cases_baties": int((cases.bati > 0).sum()),
              "cases_baties_sans_photo": int(((cases.bati > 0) & (cases.rue + cases.commons == 0)).sum())}
    (RAPPORTS / "couverture-photo.json").write_text(json.dumps(
        resume | {"reperes": lignes, "cases": cases.to_dict("records")}, indent=1, ensure_ascii=False), encoding="utf-8")
    ecrire_page(resume, lignes, cases, t)
    print(resume)
    print(r.to_string(index=False))


if __name__ == "__main__":
    quoi = sys.argv[1:] or ["inventaire", "commons", "telecharger", "couverture"]
    if "inventaire" in quoi:
        inventaire_rue()
    if "commons" in quoi:
        inventaire_commons()
    if "inventaire" in quoi or "commons" in quoi or "index" in quoi:
        construire_index()
    if "telecharger" in quoi:
        telecharger()
    if "couverture" in quoi:
        couverture()
