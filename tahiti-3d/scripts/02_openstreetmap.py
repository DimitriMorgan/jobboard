"""Récupère OpenStreetMap pour Tahiti et Moorea via Overture Maps (fichiers publics chez Amazon).

Sortie : data/travail/overture.gpkg, une couche par thème. Licence ODbL (« © OpenStreetMap
contributors ») : ne jamais fusionner ces objets dans les tables de la BD carto.
Usage : python scripts/02_openstreetmap.py
"""
import concurrent.futures as cf
import io
import json
import re
import threading
import time

import geopandas as gpd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests
import shapely

from commun import OVERTURE, TAHITI_MOOREA, TRAVAIL

BASE = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/"
THEMES = {"batiments": "buildings/type=building", "parties_batiments": "buildings/type=building_part",
          "rues": "transportation/type=segment", "equipements": "base/type=infrastructure",
          "usages_du_sol": "base/type=land_use", "eau": "base/type=water", "lieux": "places/type=place"}
_local = threading.local()


def session():
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
    return _local.s


class Distant(io.RawIOBase):
    """Fichier distant lu par morceaux : on ne rapatrie que les lignes de Tahiti."""

    def __init__(self, cle, taille):
        self.cle, self.taille, self.pos = cle, taille, 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, o, d=0):
        self.pos = (0, self.pos, self.taille)[d] + o
        return self.pos

    def read(self, n=-1):
        n = self.taille - self.pos if n < 0 else n
        if n == 0:
            return b""
        for essai in range(5):
            try:
                r = session().get(BASE + self.cle, timeout=60, headers={
                    "Range": f"bytes={self.pos}-{min(self.pos + n, self.taille) - 1}"})
                r.raise_for_status()
                self.pos += len(r.content)
                return r.content
            except requests.RequestException:
                time.sleep(1 + essai)
        raise OSError(f"lecture impossible : {self.cle}")


def lister(prefixe):
    objets, suite = [], None
    while True:
        x = session().get(BASE, timeout=60, params={"list-type": 2, "prefix": prefixe} |
                          ({"continuation-token": suite} if suite else {})).text
        objets += [(k, int(n)) for k, n in re.findall(r"<Key>(.*?)</Key>.*?<Size>(\d+)</Size>", x)]
        m = re.search("<NextContinuationToken>(.*?)<", x)
        if not m:
            return objets
        suite = m[1]


def extraire(f):
    x0, y0, x1, y1 = TAHITI_MOOREA
    pf = pq.ParquetFile(Distant(*f))
    md = pf.metadata
    ix = {md.schema.column(i).path: i for i in range(md.num_columns)}
    cols = [ix[f"bbox.{c}"] for c in ("xmin", "xmax", "ymin", "ymax")]
    groupes = []
    for i in range(md.num_row_groups):
        s = [md.row_group(i).column(j).statistics for j in cols]
        if any(v is None for v in s) or (s[0].min <= x1 and s[1].max >= x0 and s[2].min <= y1 and s[3].max >= y0):
            groupes.append(i)
    if not groupes:
        return None
    t = pf.read_row_groups(groupes)
    b = t["bbox"].combine_chunks()
    return t.filter(pc.and_(
        pc.and_(pc.less_equal(b.field("xmin"), x1), pc.greater_equal(b.field("xmax"), x0)),
        pc.and_(pc.less_equal(b.field("ymin"), y1), pc.greater_equal(b.field("ymax"), y0))))


def main():
    TRAVAIL.mkdir(parents=True, exist_ok=True)
    x = session().get(BASE, params={"list-type": 2, "prefix": "release/", "delimiter": "/"}, timeout=60).text
    version = sorted(re.findall(r"<Prefix>(release/\d[^<]*)</Prefix>", x))[-1]
    print(version)
    for nom, chemin in THEMES.items():
        with cf.ThreadPoolExecutor(16) as ex:
            t = [r for r in ex.map(extraire, lister(f"{version}theme={chemin}/")) if r is not None and len(r)]
        if not t:
            print(nom, ": rien")
            continue
        d = pa.concat_tables(t, promote_options="default").to_pandas().drop(columns="bbox")
        geom = shapely.from_wkb(d.pop("geometry"))
        for c in d.columns:  # les champs composés (noms, sources...) deviennent du JSON lisible
            if d[c].map(lambda v: isinstance(v, (dict, list)) or hasattr(v, "tolist")).any():
                d[c] = d[c].map(lambda v: None if v is None else json.dumps(
                    v, ensure_ascii=False, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))
        gpd.GeoDataFrame(d, geometry=geom, crs="EPSG:4326").to_file(OVERTURE, layer=nom, driver="GPKG")
        print(nom, ":", len(d))


if __name__ == "__main__":
    main()
