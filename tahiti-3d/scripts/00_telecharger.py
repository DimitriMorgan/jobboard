"""Télécharge les reliefs et les bâtiments. Reprend un téléchargement interrompu.

Usage : python scripts/00_telecharger.py [cible...] [--pilote]
Cibles : mnt2013 mnt2015 moorea shom autres sentinel bati couronne couches, ou le nom d'une couche de SERVICES.
Sans argument : tout. --pilote limite les bâtiments et le LiDAR du SHOM à Papeete.
Destination : G:\\Tahiti3D\\data sous Windows, sinon data/ (voir DONNEES dans commun.py).
"""
import datetime
import hashlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import rasterio
import requests
from rasterio.windows import from_bounds
from shapely import STRtree, make_valid
from shapely.geometry import (LineString, MultiLineString, MultiPoint, MultiPolygon, Point,
                              Polygon)

from commun import (AUTRES, BATI, BATI_COURONNE, BRUT, CARRE_LONLAT, COUCHES, COURONNE_LONLAT, CRS_BATI, MNT_2013, MNT_2015, MNT_MOOREA,
                    SENTINEL, SENTINEL_BANDES, SENTINEL_EMPRISE, SERVICE_BATI, SERVICES, SHOM,
                    SHOM_GROUPES, SHOM_PILOTE, TAHITI_MOOREA, TRAVAIL, URLS)

MANIFESTE = BRUT / "manifeste.json"
VERROU = threading.Lock()       # le manifeste est relu puis réécrit : un seul fil à la fois
TOUT = ["mnt2013", "mnt2015", "moorea", "shom", "autres", "sentinel", "bati", "couronne", "couches"]


def noter(cle, infos):
    """Trace la provenance : sans elle, l'audit n'est pas rejouable."""
    with VERROU:
        m = json.loads(MANIFESTE.read_text(encoding="utf-8")) if MANIFESTE.exists() else {}
        m[cle] = infos | {"recupere_le": datetime.datetime.now(datetime.UTC).isoformat()}
        MANIFESTE.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")


def telecharger(url, dest, md5=None):
    if dest.exists():
        print("déjà là :", dest.name)
        return
    part = dest.with_suffix(dest.suffix + ".part")
    for essai in range(6):
        debut = part.stat().st_size if part.exists() else 0
        try:
            with requests.get(url, headers={"Range": f"bytes={debut}-"} if debut else {},
                              stream=True, timeout=60) as r:
                if r.status_code != 416:  # 416 : le fichier partiel est déjà complet
                    r.raise_for_status()
                    # Un serveur qui ignore Range renvoie 200 : on repart de zéro.
                    with open(part, "ab" if r.status_code == 206 else "wb") as f:
                        for bloc in r.iter_content(1 << 20):
                            f.write(bloc)
                entetes = dict(r.headers)
            break
        except requests.RequestException as e:
            if essai == 5:
                raise
            print("nouvel essai :", e)
            time.sleep(2 ** essai)
    h, m = hashlib.sha256(), hashlib.md5()
    with open(part, "rb") as f:
        while bloc := f.read(1 << 22):
            h.update(bloc)
            m.update(bloc)
    if md5 and m.hexdigest() != md5:
        part.unlink()
        raise RuntimeError(f"{dest.name} : MD5 différent de celui annoncé, relancer")
    part.rename(dest)
    noter(dest.name, {"url": url, "octets": dest.stat().st_size, "sha256": h.hexdigest(),
                      "last_modified": entetes.get("Last-Modified")})
    print("ok :", dest.name, dest.stat().st_size)


def shom(tout):
    """Prépaquets LiDAR : ceux de Papeete, ou toute la côte nord-ouest et la Taharuu."""
    (BRUT / "shom").mkdir(exist_ok=True)
    for groupe in SHOM_GROUPES if tout else SHOM_GROUPES[:1]:
        r = requests.get(SHOM + groupe, timeout=60)
        r.raise_for_status()
        for nom in sorted(p["prepackageName"] for p in r.json()["prepackageResources"]):
            if tout or nom in SHOM_PILOTE:
                base = f"{SHOM}{groupe}/prepackage/{nom}"
                for f in requests.get(base, timeout=60).json()["downloadFiles"]:
                    telecharger(f"{base}/file/{f['fileName']}", BRUT / "shom" / f["fileName"], f["fileMd5"])


def sentinel():
    """Lit seulement la partie utile de l'image, qui est faite pour ça (COG)."""
    d = BRUT / "sentinel2_20250720"
    d.mkdir(exist_ok=True)
    telecharger(SENTINEL + SENTINEL.rstrip("/").rsplit("/", 1)[1] + ".json", d / "fiche.json")        # position du soleil, pour 41_montagnes.py
    for b in SENTINEL_BANDES:
        dest = d / f"{b}.tif"
        if dest.exists():
            print("déjà là :", dest.name)
            continue
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(SENTINEL + b + ".tif") as s:
            w = from_bounds(*SENTINEL_EMPRISE, s.transform).round_lengths().round_offsets()
            a, profil = s.read(window=w), s.profile
            profil.update(width=a.shape[2], height=a.shape[1], transform=s.window_transform(w), driver="GTiff")
        part = dest.with_suffix(".part.tif")
        with rasterio.open(part, "w", **profil) as s:
            s.write(a)
        part.rename(dest)
        noter(f"sentinel2 {b}", {"url": SENTINEL + b + ".tif", "emprise": SENTINEL_EMPRISE})
        print("ok : sentinel2", b, a.shape)


def aire_signee(anneau):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(anneau, anneau[1:])) / 2


def esri_vers_shapely(anneaux):
    """Esri : contours extérieurs horaires (aire < 0), trous antihoraires. Garde le Z."""
    ext, trous = [], []
    for a in anneaux:
        if len(a) >= 4:
            (ext if aire_signee(a) < 0 else trous).append(a)
    if not ext:  # sens non respecté à la source
        ext, trous = trous, []
    contours = [make_valid(Polygon([p[:2] for p in e])) for e in ext]
    dedans = [[] for _ in ext]
    if trous:  # index spatial : une emprise peut avoir des milliers de contours et de trous
        points = [Polygon([p[:2] for p in t]).representative_point() for t in trous]
        it, ie = STRtree(contours).query(points, predicate="within")
        aires, choix = [c.area for c in contours], {}
        for t, e in zip(it, ie):  # contours emboîtés : le plus petit est le bon
            if t not in choix or aires[e] < aires[choix[t]]:
                choix[t] = e
        for t, e in choix.items():
            dedans[e].append(trous[t])
    polys = [Polygon(e, d) for e, d in zip(ext, dedans)]
    return polys[0] if len(polys) == 1 else MultiPolygon(polys) if polys else None


def api(url, params):
    for essai in range(6):
        try:
            r = requests.post(url, data=params | {"f": "json"}, timeout=120)
            r.raise_for_status()
            d = r.json()
            if "error" in d:
                raise RuntimeError(d["error"])
            return d
        except (requests.RequestException, RuntimeError, ValueError):
            if essai == 5:
                raise
            time.sleep(2 ** essai)


def geometrie(genre, g):
    """Géométrie Esri -> shapely, Z compris. None si la source n'en donne pas."""
    if not g:
        return None
    if genre == "esriGeometryPolygon":
        return esri_vers_shapely(g.get("rings", []))
    if genre == "esriGeometryPolyline":
        l = [LineString(p) for p in g.get("paths", []) if len(p) >= 2]
        return l[0] if len(l) == 1 else MultiLineString(l) if l else None
    if genre == "esriGeometryMultipoint":
        return MultiPoint(g["points"]) if g.get("points") else None
    if g.get("x") in (None, "NaN"):
        return None
    return Point(*[g[k] for k in "xyz" if g.get(k) not in (None, "NaN")])


def couche(nom, service, sortie, emprise=None):
    """Copie une couche ArcGIS entière et vérifie que tout ce qui est annoncé est reçu."""
    meta = api(service, {})
    (BRUT / f"{nom}_metadonnees.json").write_text(
        json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    filtre = {"where": "1=1"}
    if emprise:
        filtre |= {"geometry": ",".join(map(str, emprise)), "geometryType": "esriGeometryEnvelope",
                   "inSR": 4326, "spatialRel": "esriSpatialRelIntersects"}
    oid = meta.get("objectIdField") or next(
        f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID")
    ids = sorted(api(service + "/query", filtre | {"returnIdsOnly": "true"}).get("objectIds") or [])
    print(f"{nom} : {len(ids)} annoncés")
    lignes, sans_geom = [], []
    pas = min(1000, meta.get("maxRecordCount") or 1000)
    for i in range(0, len(ids), pas):
        d = api(service + "/query", {
            "objectIds": ",".join(map(str, ids[i:i + pas])), "outFields": "*",
            "returnZ": "true", "outSR": 4687})
        if d.get("exceededTransferLimit"):
            raise RuntimeError(f"{nom} : page tronquée par le serveur")
        for f in d["features"]:
            a = f["attributes"]
            g = geometrie(meta["geometryType"], f.get("geometry"))
            if g is None:
                sans_geom.append(a[oid])
            else:
                lignes.append({k: v for k, v in a.items() if k != oid}
                              | {"id_source": a[oid], "geometry": g})
        print(f"  {min(i + pas, len(ids))}/{len(ids)}", end="\r")
    manquants = set(ids) - {l["id_source"] for l in lignes} - set(sans_geom)
    if manquants:
        raise RuntimeError(f"{nom} : {len(manquants)} objets annoncés mais non reçus")
    if lignes:
        gpd.GeoDataFrame(lignes, crs=CRS_BATI).to_file(sortie, layer=nom, driver="GPKG")
    noter(nom, {"url": service, "annonces": len(ids), "recus": len(lignes),
                "sans_geometrie": sans_geom, "emprise": emprise})
    print(f"\nok : {nom}, {len(lignes)} reçus, {len(sans_geom)} sans géométrie")


if __name__ == "__main__":
    BRUT.mkdir(parents=True, exist_ok=True)
    TRAVAIL.mkdir(parents=True, exist_ok=True)
    quoi = [a for a in sys.argv[1:] if not a.startswith("--")] or list(TOUT)
    inconnus = set(quoi) - set(TOUT) - set(SERVICES)
    if inconnus:
        sys.exit(f"inconnu : {', '.join(inconnus)}. Couches possibles : {', '.join(SERVICES)}")
    taches = [(telecharger, URLS[f], f) for cle, f in
              (("mnt2015", MNT_2015), ("moorea", MNT_MOOREA), ("mnt2013", MNT_2013)) if cle in quoi]
    if "shom" in quoi:
        taches.append((shom, "--pilote" not in sys.argv))
    if "autres" in quoi:
        (BRUT / "autres").mkdir(exist_ok=True)
        taches += [(telecharger, url, BRUT / "autres" / nom) for nom, url in AUTRES.items()]
    if "sentinel" in quoi:
        taches.append((sentinel,))
    if "bati" in quoi:
        taches.append((couche, "bati", SERVICE_BATI, BATI, CARRE_LONLAT if "--pilote" in sys.argv else None))
    if "couronne" in quoi:
        taches.append((couche, "bati_couronne", SERVICE_BATI, BATI_COURONNE, COURONNE_LONLAT))
    noms = [n for n in SERVICES if n in quoi or "couches" in quoi]
    if noms:                    # un seul fil : elles s'écrivent dans le même fichier
        taches.append((lambda: [couche(n, SERVICES[n], COUCHES, TAHITI_MOOREA) for n in noms],))
    with ThreadPoolExecutor(6) as ex:
        faits = [ex.submit(*t) for t in taches]
    for f in faits:
        f.result()              # une erreur ne coupe pas les autres téléchargements, mais arrête la chaîne
