"""Télécharge les reliefs et les bâtiments. Reprend un téléchargement interrompu.

Usage : python scripts/00_telecharger.py [mnt2013] [mnt2015] [bati] [--pilote]
Sans argument : tout. --pilote limite les bâtiments à l'emprise de Papeete.
"""
import datetime
import hashlib
import json
import sys
import time

import geopandas as gpd
import requests
from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon

from commun import (BATI, BRUT, CRS_BATI, MNT_2013, MNT_2015, PILOTE, SERVICE_BATI,
                    TRAVAIL, URLS)

MANIFESTE = BRUT / "manifeste.json"


def noter(cle, infos):
    """Trace la provenance : sans elle, l'audit n'est pas rejouable."""
    m = json.loads(MANIFESTE.read_text()) if MANIFESTE.exists() else {}
    m[cle] = infos | {"recupere_le": datetime.datetime.now(datetime.UTC).isoformat()}
    MANIFESTE.write_text(json.dumps(m, indent=2, ensure_ascii=False))


def telecharger(url, dest):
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
    h = hashlib.sha256()
    with open(part, "rb") as f:
        while bloc := f.read(1 << 22):
            h.update(bloc)
    part.rename(dest)
    noter(dest.name, {"url": url, "octets": dest.stat().st_size, "sha256": h.hexdigest(),
                      "last_modified": entetes.get("Last-Modified")})
    print("ok :", dest.name, dest.stat().st_size)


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
    polys = []
    for e in ext:
        contour = make_valid(Polygon([p[:2] for p in e]))
        dedans = [t for t in trous if contour.contains(Polygon([p[:2] for p in t]).representative_point())]
        polys.append(Polygon(e, dedans))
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


def batiments(pilote):
    BATI.parent.mkdir(parents=True, exist_ok=True)
    meta = api(SERVICE_BATI, {})
    (BRUT / "bati_metadonnees.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    filtre = {"where": "1=1"}
    if pilote:
        filtre |= {"geometry": ",".join(map(str, PILOTE)), "geometryType": "esriGeometryEnvelope",
                   "inSR": 4326, "spatialRel": "esriSpatialRelIntersects"}
    oid = meta.get("objectIdField") or "OBJECTID"
    ids = sorted(api(SERVICE_BATI + "/query", filtre | {"returnIdsOnly": "true"})["objectIds"])
    print(len(ids), "bâtiments annoncés")
    lignes, sans_geom = [], []
    for i in range(0, len(ids), 1000):
        d = api(SERVICE_BATI + "/query", {
            "objectIds": ",".join(map(str, ids[i:i + 1000])), "outFields": "*",
            "returnZ": "true", "outSR": 4687})
        if d.get("exceededTransferLimit"):
            raise RuntimeError("page tronquée par le serveur")
        for f in d["features"]:
            g = esri_vers_shapely((f.get("geometry") or {}).get("rings", []))
            if g is None:
                sans_geom.append(f["attributes"][oid])
            else:
                lignes.append(f["attributes"] | {"id_source": f["attributes"][oid], "geometry": g})
        print(f"  {min(i + 1000, len(ids))}/{len(ids)}", end="\r")
    recus = {l["id_source"] for l in lignes} | set(sans_geom)
    if recus != set(ids):
        raise RuntimeError(f"{len(set(ids) - recus)} bâtiments annoncés mais non reçus")
    gdf = gpd.GeoDataFrame(lignes, crs=CRS_BATI).drop(columns=[oid])
    gdf.to_file(BATI, layer="bati", driver="GPKG")
    noter("bati", {"url": SERVICE_BATI, "annonces": len(ids), "recus": len(gdf),
                   "sans_geometrie": sans_geom, "pilote": pilote})
    print("\nok :", len(gdf), "bâtiments,", len(sans_geom), "sans géométrie")


if __name__ == "__main__":
    BRUT.mkdir(parents=True, exist_ok=True)
    TRAVAIL.mkdir(parents=True, exist_ok=True)
    quoi = [a for a in sys.argv[1:] if not a.startswith("--")] or ["mnt2013", "mnt2015", "bati"]
    if "mnt2013" in quoi:
        telecharger(URLS[MNT_2013], MNT_2013)
    if "mnt2015" in quoi:
        telecharger(URLS[MNT_2015], MNT_2015)
    if "bati" in quoi:
        batiments("--pilote" in sys.argv)
