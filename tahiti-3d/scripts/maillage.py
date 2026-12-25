"""Outils de maillage partagés : triangulation adaptative du relief, écriture et relecture glTF (.glb)."""
import json
import struct

import numba
import numpy as np

from commun import CARRE, CARRE_X0, CARRE_Y0, PRODUITS


@numba.njit(parallel=True, cache=True)
def erreurs(z, tol, forcer):
    """Pour chaque noeud d'une grille carrée de 2^k mailles : écart vertical si on le supprime, au moins
    égal à celui des noeuds qui en dépendent. Un seuil unique donne alors un maillage sans fissure.
    `tol` : erreur admise en chaque noeud ; le résultat s'exprime en multiples de cette tolérance.
    `forcer` : noeuds à garder quoi qu'il arrive."""
    n = z.shape[0] - 1
    e = np.where(forcer, np.float32(np.inf), np.float32(0))
    s = 1
    while s <= n // 2:
        d = 2 * s
        # Milieux d'arêtes : dépendent des centres de carrés deux fois plus petits
        for i in numba.prange(0, n // s + 1):
            y = i * s
            for x in range(s if i % 2 == 0 else 0, n + 1, d):
                if i % 2 == 0:
                    v = abs(z[y, x] - (z[y, x - s] + z[y, x + s]) / 2)
                else:
                    v = abs(z[y, x] - (z[y - s, x] + z[y + s, x]) / 2)
                v /= tol[y, x]
                if s > 1:
                    h = s // 2
                    for a, b in ((-h, -h), (-h, h), (h, -h), (h, h)):
                        if 0 <= y + a <= n and 0 <= x + b <= n:
                            v = max(v, e[y + a, x + b])
                e[y, x] = max(e[y, x], v)
        # Centres de carrés : dépendent des milieux d'arêtes de même taille
        for i in numba.prange(0, n // d):
            y = i * d + s
            for j in range(0, n // d):
                x = j * d + s
                if (i + j) % 2 == 0:
                    v = abs(z[y, x] - (z[y - s, x - s] + z[y + s, x + s]) / 2)
                else:
                    v = abs(z[y, x] - (z[y - s, x + s] + z[y + s, x - s]) / 2)
                e[y, x] = max(e[y, x], v / tol[y, x], e[y - s, x], e[y + s, x], e[y, x - s], e[y, x + s])
        s = d
    return e


@numba.njit(cache=True)
def _decouper(e, seuil, y0, x0, n, pair, sortie):
    """Triangles d'un carré de n mailles : (ligne, colonne) des trois sommets. Renvoie leur nombre."""
    pile = np.empty((128, 6), np.int64)
    y1, x1 = y0 + n, x0 + n
    if pair:
        pile[0] = (y0, x0, y1, x1, y0, x1)
        pile[1] = (y1, x1, y0, x0, y1, x0)
    else:
        pile[0] = (y1, x0, y0, x1, y0, x0)
        pile[1] = (y0, x1, y1, x0, y1, x1)
    p, k = 2, 0
    while p:
        p -= 1
        ay, ax, by, bx, cy, cx = pile[p]
        my, mx = (ay + by) // 2, (ax + bx) // 2
        if abs(ay - cy) + abs(ax - cx) > 1 and e[my, mx] > seuil:
            pile[p] = (cy, cx, ay, ax, my, mx)
            pile[p + 1] = (by, bx, cy, cx, my, mx)
            p += 2
        else:
            if k < len(sortie):
                sortie[k] = (ay, ax, by, bx, cy, cx)
            k += 1
    return k


def triangles(e, tuile, seuil=1.0):
    """Découpe la grille en tuiles carrées. Rend {(ligne, colonne): tableau n x 3 x 2 d'indices}."""
    n = (e.shape[0] - 1) // tuile
    r = {}
    for i in range(n):
        for j in range(n):
            a = (e, seuil, i * tuile, j * tuile, tuile, (i + j) % 2 == 0)
            k = _decouper(*a, np.empty((0, 6), np.int32))
            t = np.empty((k, 6), np.int32)
            _decouper(*a, t)
            r[i, j] = t.reshape(-1, 3, 2)
    return r


def forcer_tuiles(e, tuile):
    """Les diagonales plus grandes qu'une tuile sont toujours coupées : aucun triangle n'en chevauche deux."""
    n = e.shape[0] - 1
    s = tuile
    while s <= n // 2:
        e[s::2 * s, ::s] = np.inf
        e[::s, s::2 * s] = np.inf
        s *= 2
    e[::tuile, ::tuile] = np.inf


def indexer(points):
    """Sommets uniques et indices, à partir de coins de triangles (n x 3 x k)."""
    p = points.reshape(-1, points.shape[-1])
    u, i = np.unique(p, axis=0, return_inverse=True)
    return u, i.reshape(-1, 3)


def vers_gltf(xyz):
    """(est, nord, altitude) -> repère glTF (est, haut, sud). Unreal en fait X = est, Y = sud, Z = haut."""
    return np.stack([xyz[:, 0], xyz[:, 2], -xyz[:, 1]], 1).astype("<f4")


def ecrire_glb(chemin, parties, extras=None):
    """parties : liste de dicts nom, sommets (n x 3, repère glTF), triangles (m x 3), et au choix
    normales, couleurs (n x 4, u1), uv, uv1, uv2 (n x 2), couleur (base, 0 à 1), rugosite."""
    blocs, vues, acces, prims, matieres = [], [], [], [], []
    taille = 0

    def ajouter(a, cible, genre, bornes=False, normalise=False):
        nonlocal taille
        b = a.tobytes()
        b += b"\0" * (-len(b) % 4)
        vues.append({"buffer": 0, "byteOffset": taille, "byteLength": a.nbytes, "target": cible})
        codes = {"float32": 5126, "uint32": 5125, "uint16": 5123, "uint8": 5121}
        d = {"bufferView": len(vues) - 1, "componentType": codes[a.dtype.name], "count": len(a) if a.ndim > 1 else a.size,
             "type": genre}
        if bornes:
            d |= {"min": a.min(0).tolist(), "max": a.max(0).tolist()}
        if normalise:
            d["normalized"] = True
        acces.append(d)
        blocs.append(b)
        taille += len(b)
        return len(acces) - 1

    for p in parties:
        if not len(p["triangles"]):
            continue
        s = p["sommets"].astype("<f4")
        at = {"POSITION": ajouter(s, 34962, "VEC3", bornes=True)}
        if "normales" in p:
            at["NORMAL"] = ajouter(p["normales"].astype("<f4"), 34962, "VEC3")
        if "uv" in p:
            at["TEXCOORD_0"] = ajouter(p["uv"].astype("<f4"), 34962, "VEC2")
        for i, cle in enumerate(("uv1", "uv2"), 1):
            if cle in p:
                at[f"TEXCOORD_{i}"] = ajouter(p[cle].astype("<f4"), 34962, "VEC2")
        if "couleurs" in p:
            at["COLOR_0"] = ajouter(p["couleurs"].astype("u1"), 34962, "VEC4", normalise=True)
        t = p["triangles"].reshape(-1).astype("<u2" if len(s) < 65535 else "<u4")
        matieres.append({"name": p["nom"], "pbrMetallicRoughness": {
            "baseColorFactor": [*p.get("couleur", (.7, .7, .7)), 1], "metallicFactor": 0,
            "roughnessFactor": p.get("rugosite", .9)}})
        prims.append({"attributes": at, "indices": ajouter(t, 34963, "SCALAR"), "material": len(matieres) - 1})
    g = {"asset": {"version": "2.0", "generator": "tahiti-3d"}, "scene": 0, "scenes": [{"nodes": [0]}],
         "nodes": [{"mesh": 0, "name": chemin.stem}], "meshes": [{"name": chemin.stem, "primitives": prims}],
         "materials": matieres, "accessors": acces, "bufferViews": vues, "buffers": [{"byteLength": taille}]}
    if extras:
        g["nodes"][0]["extras"] = extras
    j = json.dumps(g, separators=(",", ":"), ensure_ascii=False).encode()
    j += b" " * (-len(j) % 4)
    b = b"".join(blocs)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tout = struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(b)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(b), 0x004E4942) + b
    if not chemin.exists() or chemin.read_bytes() != tout:        # un fichier inchangé garde sa date : Unreal ne le réimporte pas
        chemin.write_bytes(tout)


def lire_glb(chemin):
    """Triangles d'un fichier de `ecrire_glb` : n x 3 x (est, nord, altitude), relatifs au centre de la tuile."""
    b = chemin.read_bytes()
    n = struct.unpack("<I", b[12:16])[0]
    g, b, r = json.loads(b[20:20 + n]), b[28 + n:], []

    def acces(i, k):
        a = g["accessors"][i]
        types = {5126: "<f4", 5125: "<u4", 5123: "<u2"}
        return np.frombuffer(b, types[a["componentType"]], a["count"] * k, g["bufferViews"][a["bufferView"]]["byteOffset"]).reshape(-1, k)
    for p in g["meshes"][0]["primitives"]:
        s = acces(p["attributes"]["POSITION"], 3).astype("f8")
        r.append(np.stack([s[:, 0], -s[:, 2], s[:, 1]], 1)[acces(p["indices"], 1).reshape(-1, 3)])
    return np.concatenate(r)


@numba.njit(parallel=True, cache=True)
def altitudes(points, t):
    """Altitude du plus haut triangle au-dessus ou au-dessous de chaque point (est, nord), NaN s'il n'y en a pas."""
    r = np.full(len(points), np.nan)
    for i in numba.prange(len(points)):
        x, y = points[i]
        for k in range(len(t)):
            a, b, c = t[k]
            if min(a[0], b[0], c[0]) <= x <= max(a[0], b[0], c[0]) and min(a[1], b[1], c[1]) <= y <= max(a[1], b[1], c[1]):
                d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
                if abs(d) < 1e-12:
                    continue
                u = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / d
                v = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / d
                if u >= -1e-7 and v >= -1e-7 and u + v <= 1 + 1e-7:
                    z = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
                    r[i] = z if np.isnan(r[i]) else max(r[i], z)
    return r


@numba.njit(cache=True)                    # un seul coeur : on l'appelle pour des milliers de petites lignes
def _altitudes_rangees(points, t, debut, rang, x0, y0, pas, nx, ny):
    r = np.full(len(points), np.nan)
    for i in range(len(points)):
        x, y = points[i]
        u, v = int((x - x0) // pas), int((y - y0) // pas)
        if u < 0 or v < 0 or u >= nx or v >= ny:
            continue
        q = v * nx + u
        for m in range(debut[q], debut[q + 1]):
            a, b, c = t[rang[m]]
            d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
            if abs(d) < 1e-12:
                continue
            f = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / d
            g = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / d
            if f >= -1e-7 and g >= -1e-7 and f + g <= 1 + 1e-7:
                z = a[2] + f * (b[2] - a[2]) + g * (c[2] - a[2])
                r[i] = z if np.isnan(r[i]) else max(r[i], z)
    return r


@numba.njit(cache=True)
def _ranger(bas, haut, nx, ny):
    compte = np.zeros(nx * ny + 1, np.int64)
    for k in range(len(bas)):
        for v in range(bas[k, 1], haut[k, 1] + 1):
            for u in range(bas[k, 0], haut[k, 0] + 1):
                compte[v * nx + u + 1] += 1
    debut = np.cumsum(compte)
    libre, rang = debut.copy(), np.empty(debut[-1], np.int64)
    for k in range(len(bas)):
        for v in range(bas[k, 1], haut[k, 1] + 1):
            for u in range(bas[k, 0], haut[k, 0] + 1):
                rang[libre[v * nx + u]] = k
                libre[v * nx + u] += 1
    return debut, rang


class Sol:
    """Altitude exacte du terrain affiché, ou du tablier d'un pont, à l'endroit voulu : sol(n x 2, en est et nord) -> n altitudes. NaN hors du pilote."""
    PAS = 8.

    def __init__(self):
        g = PRODUITS / "gltf"
        t = []
        for x in json.loads((g / "terrain.json").read_text(encoding="utf-8"))["tuiles"]:
            if not x["fichier"].startswith("horizon"):
                t.append(lire_glb(g / x["fichier"]) + np.array([x["est"], x["nord"], 0.]))
        self.t = np.concatenate(t)
        self.n = int(CARRE // self.PAS) + 1
        case = lambda a: np.clip((a - (CARRE_X0, CARRE_Y0)) // self.PAS, 0, self.n - 1).astype(np.int64)
        f = PRODUITS / "unreal" / "ponts.npz"                      # 84_ponts.py : sur un pont, le tablier remplace le sol
        self.ponts = dict(np.load(f)) if f.exists() else None
        self.rangees = _ranger(case(self.t[:, :, :2].min(1)), case(self.t[:, :, :2].max(1)), self.n, self.n)

    def __call__(self, p):
        p = np.asarray(p, "f8")
        z = _altitudes_rangees(p, self.t, *self.rangees, CARRE_X0, CARRE_Y0, self.PAS, self.n, self.n)
        if self.ponts is None or not len(p):
            return z
        n, m = CARRE * 2, self.ponts["maille"]
        j, i = np.floor((p[:, 0] - CARRE_X0) * 2).astype("i8"), np.floor((CARRE_Y0 + CARRE - p[:, 1]) * 2).astype("i8")
        k = i * n + j
        w = np.minimum(np.searchsorted(m, k), len(m) - 1)
        sur = (m[w] == k) & (i >= 0) & (i < n) & (j >= 0) & (j < n)
        centre = np.c_[CARRE_X0 + (j[sur] + .5) / 2, CARRE_Y0 + CARRE - (i[sur] + .5) / 2]
        z[sur] = np.fmax(z[sur], self.ponts["z"][w[sur]] + ((p[sur] - centre) * self.ponts["pente"][w[sur]]).sum(1))
        return z
