"""Où l'on marche : lignes de marche au bord des chaussées, traversées sur les passages piétons vus par le laser, et endroits où l'on attend ou parle.

Tout est déduit, rien n'est un relevé de fréquentation. Une ligne suit le bord de la chaussée (78_rues.py), à 0,4 m au moins et 3,4 m au plus,
là où le sol est plat et libre de murs, d'arbres, de mobilier et de voitures garées ; elle s'arrête là où l'on ne passe pas.
Le nombre de passants par rue suit le quartier : beaucoup au marché et au centre, presque personne dans les hauteurs.
Sorties : Donnees/vie_trottoirs.bin (format : ecrire()), docs/rapports/trottoirs.json
À lancer après 88_vie.py, qui retire du mobilier les voitures arrêtées au milieu des rues. Usage : python scripts/91_trottoirs.py [trottoirs] [controler]
"""
import importlib
import json
import struct
import sys
from functools import lru_cache

import numpy as np
import shapely
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from commun import CARRE, CARRE_X0, CARRE_Y0, ORIGINE, RAPPORTS, en_metres
from maillage import Sol

S, V = (importlib.import_module(n) for n in ("36_sol", "88_vie"))
SORTIE = V.DONNEES_UE / "vie_trottoirs.bin"
MARGES = S.SORTIE / "marges_trottoirs.npy"            # à gauche et à droite de chaque point, avant que 92b_poser_rue.py ne les resserre
OFFSETS = np.arange(.4, 3.5, .25)           # m du bord de la chaussée
EPAULE = .25                                # m : demi-largeur d'un passant
ETROIT = 1.                                 # m entre le bord de la chaussée et le premier obstacle : en dessous, on ne passe pas
COURT = 14.                                 # m : une ligne plus courte, sans traversée, ne mène nulle part
PENTE = .16
# Passants pour 100 m de trottoir, en journée
FOULE = {"marche": 16., "centre": 8.5, "equipement": 3., "industrie": .6, "PRIMAIRE": 2.4, "SECONDAIRE": 2., "TERTIAIRE": 1.3, "plat": .6, "hauteurs": .1}
TROTTOIR, TRAVERSEE = 0, 1
ATTEND, PARLE, TELEPHONE, ECRAN, HANCHE = range(1, 6)          # rang du mouvement dans vie_poses.bin (GESTES de gestes.py) ; les suivants, assis ou à un étal : 97_gens.py


def case(p):
    """Ligne et colonne des grilles de 36_sol.py."""
    p = np.asarray(p)
    i = lambda v: np.clip((v / S.PAS).astype("i8"), 0, S.N - 1)
    return i(CARRE_Y0 + CARRE - p[..., 1]), i(p[..., 0] - CARRE_X0)


def instances(nom):
    """Nom du modèle, est, nord et largeur de chaque objet posé, versions 1 et 2."""
    P = importlib.import_module("76_planter")
    d = (V.DONNEES_UE / f"instances_{nom}.bin").read_bytes()
    version, n = struct.unpack_from("<II", d, 4)
    t = np.frombuffer(d, np.dtype(P.T_INSTANCE.descr + ([("vers_est", "<f4"), ("vers_sud", "<f4")] if version == 2 else [])), offset=16 + 68 * n)
    noms = np.array([struct.unpack_from("<64s", d, 12 + 68 * k)[0].rstrip(b"\0").decode("ascii").split("SM_")[-1] for k in range(n)])
    return noms[t["modele"]], en_metres(t), t


@lru_cache(1)
def troncs():
    """Rayon du tronc de chaque arbre planté, au pied (0 pour un buisson), et ces troncs élargis d'une demi-largeur de passant."""
    P = importlib.import_module("76_planter")
    f = {x["nom"]: 0. if x["nom"].startswith(("haie", "fourre", "bananier")) else .4 * x["pied_m"] if not x["nom"].startswith("cocotier") else .17 for x in json.loads(P.MODELES.read_text(encoding="utf-8"))["arbres"]}
    n, p, t = instances("arbres")
    r = np.array([f[x] for x in n]) * t["large"]
    return r, shapely.STRtree(shapely.buffer(shapely.points(p), np.where(r > 0, r + .25, .35)))


def obstacles(z):
    """Deux grilles de 50 cm : tout ce qui arrête un piéton, et les seuls murs et clôtures."""
    g = S.couche("constructions_lineaires")
    murs = (np.asarray(S.lire("bati")) > 0) | (S.dessiner(list(g.geometry[g.sous_categorie.isin(["MUR", "CLOTURE", "HAIE", "MUR_SOUTENEMENT"])].buffer(.25)), partout=True) > 0)
    r, formes = murs.copy(), []
    n, p, t = instances("mobilier")
    auto = np.isin(n, list(V.VEHICULES))
    formes += list(shapely.buffer(shapely.transform(V.boites(t[auto], n[auto])[2], lambda c: c + V.COIN), .15))
    gros = np.char.startswith(n, "conteneur") | np.isin(n, ["grue_quai", "abribus", "ferry"])
    formes += list(shapely.buffer(shapely.points(p[gros]), np.where(n[gros] == "abribus", 1.5, 4.)))
    formes += list(shapely.buffer(shapely.points(np.concatenate([p[~auto & ~gros], instances("osm")[1]])), .3))
    for f, rayon in (("arbres", np.where(troncs()[0] > 0, troncs()[0] + .40, .40)), ("limites", .3)):
        q = instances(f)[1]
        k = ((q > (CARRE_X0, CARRE_Y0)) & (q < (CARRE_X0 + CARRE, CARRE_Y0 + CARRE))).all(1)
        formes += list(shapely.buffer(shapely.points(q[k]), np.broadcast_to(rayon, len(q))[k]))
    r |= S.dessiner(formes, partout=False) > 0
    marche = np.maximum(np.abs(np.diff(z, axis=0, append=z[-1:])), np.abs(np.diff(z, axis=1, append=z[:, -1:])))
    return r | (z < .45) | (marche > .22), murs


def longer(contour, libre, large, ouvert, murs):
    """Lignes de marche autour de chaque morceau de chaussée : au plus près de 1,4 m du bord, sans à-coup, coupées là où rien ne passe."""
    r = []
    anneaux = [a for p in shapely.get_parts(contour) for a in (p.exterior, *p.interiors)]
    for a in anneaux:
        if a.length < COURT:
            continue
        p = V.reechantillonner(shapely.get_coordinates(a), 1.)[0][:-1]
        t = np.roll(p, -2, 0) - np.roll(p, 2, 0)
        t /= np.maximum(np.hypot(*t.T), 1e-6)[:, None]
        n_ = np.c_[-t[:, 1], t[:, 0]]
        n_ = ndi.gaussian_filter1d(n_, 1.2, axis=0, mode="wrap")
        n_ /= np.maximum(np.hypot(*n_.T), .3)[:, None]
        milieu = len(p) // 2
        dedans_ = shapely.Polygon(a)
        etroit = not shapely.contains_xy(contour, *shapely.get_coordinates(dedans_.representative_point())[0]) and dedans_.buffer(-4.5).is_empty          # un terre-plein : on y traverse, on ne s'y promène pas
        if shapely.contains_xy(contour, *(p[milieu] + n_[milieu] * .3)):
            n_ = -n_
        q = p[:, None] + n_[:, None] * OFFSETS[None, :, None]
        dedans = ((q > (CARRE_X0 + 2, CARRE_Y0 + 2)) & (q < (CARRE_X0 + CARRE - 2, CARRE_Y0 + CARRE - 2))).all(2)
        devant = murs[case(p[:, None] + n_[:, None] * np.arange(.2, OFFSETS[-1], .2)[None, :, None])]
        mur = np.where(devant.any(1), devant.argmax(1) * .2 + .2, 99.)                            # derrière une clôture, ce n'est plus la rue
        ok = libre[case(q)] & dedans & (OFFSETS[None] < mur[:, None])
        prix = np.where(ok, .12 * np.abs(OFFSETS - 1.4) + .4 * np.maximum(.8 - large[case(q)], 0), np.inf)
        # Une boucle commence à l'endroit le plus gêné
        depart = int(np.isfinite(prix).sum(1).argmin())
        prix = np.roll(prix, -depart, 0)
        i, N = 0, len(prix)
        while i < N:
            if not np.isfinite(prix[i]).any():
                i += 1
                continue
            debut, c, vient = i, prix[i], []
            while i + 1 < N:
                m = np.stack([np.r_[np.inf, c[:-1]] + .3, c, np.r_[c[1:], np.inf] + .3])
                k = m.argmin(0)
                s = m[k, np.arange(len(c))] + prix[i + 1]
                if not np.isfinite(s).any():
                    break
                vient.append(np.arange(len(c)) + k - 1)
                c, i = s, i + 1
            i += 1
            j = [int(c.argmin())]
            for v in vient[::-1]:
                j.append(int(v[j[-1]]))
            o = OFFSETS[j[::-1]]
            if len(o) < 4:
                continue
            boucle = len(o) == N and abs(o[0] - o[-1]) < .7
            o = ndi.gaussian_filter1d(o, 1.5, mode="wrap" if boucle else "nearest")
            k = (np.arange(debut, debut + len(o)) + depart) % N
            l = p[k] + n_[k] * o[:, None]
            l = np.concatenate([l, l[:1]]) if boucle else l
            l = V.reechantillonner(l, 1.)[0]
            # Le lissage a pu mordre sur un mur ou un tronc : la ligne s'y coupe
            bon = ouvert[case(l)] & ouvert[case((l + np.roll(l, -1, 0)) / 2)]
            bon[-1] = ouvert[case(l[-1])]
            bon[troncs()[1].query(shapely.linestrings(np.stack([l[:-1], l[1:]], 1)), "intersects")[0]] = False
            if bon.all():
                r.append({"p": l, "boucle": boucle, "ilot": etroit})
                continue
            for m in np.split(np.arange(len(l)), np.nonzero(np.diff(bon))[0] + 1):
                if bon[m[0]] and len(m) > 4:
                    r.append({"p": l[m], "boucle": False, "ilot": etroit})
    return r


def passage_des_voitures():
    """Ce que balaient les voitures qui roulent (vie.bin) : une ligne de marche n'y mord pas."""
    return shapely.buffer([shapely.LineString(p[:, :2] * (1, -1) + ORIGINE) for p, *_ in V.relire()], 1.15)


def decouper(l, coupes):
    """Morceaux d'une ligne entre les abscisses données."""
    s = V.cumul(l)
    c = np.unique(np.r_[0, np.clip(coupes, 0, s[-1]), s[-1]])
    c = c[np.r_[True, np.diff(c) > .3]]
    c[-1] = s[-1]
    for a, b in zip(c[:-1], c[1:]):
        m = np.r_[a, s[(s > a + .1) & (s < b - .1)], b]
        yield a, b, np.stack([np.interp(m, s, l[:, k]) for k in (0, 1)], 1)


def reseau(lignes, contour, ouvert, zebres):
    """Coupe les lignes aux passages piétons et aux bouts voisins, et les relie. Rend les arêtes (points, genre, bouts) et le nombre de noeuds."""
    traits = np.array([shapely.LineString(x["p"]) for x in lignes])
    arbre = shapely.STRtree(traits)
    coupes, liens, traversees = [[] for _ in lignes], [], 0

    def accrocher(q, loin, sauf=-1):
        k = [j for j in arbre.query(shapely.Point(q), predicate="dwithin", distance=loin) if j != sauf]
        if not k:
            return None
        j = min(k, key=lambda j: shapely.distance(traits[j], shapely.Point(q)))
        return j, float(shapely.line_locate_point(traits[j], shapely.Point(q)))
    for x, y, tx, ty, g, d, *_ in zebres:
        n = np.array([-ty, tx])
        bords = [np.array([x, y]) + n * g, np.array([x, y]) - n * d]
        a, b = (accrocher(q + n * e, 3.6) for q, e in zip(bords, (1.2, -1.2)))
        if a is None or b is None or (a[0] == b[0] and abs(a[1] - b[1]) < 6):
            continue
        A, B = (shapely.get_coordinates(shapely.line_interpolate_point(traits[j], s))[0] for j, s in (a, b))
        if np.hypot(*(A - B)) > g + d + 7 or len(troncs()[1].query(shapely.LineString([A, *bords, B]), "intersects")):
            continue
        coupes[a[0]].append(a[1])
        coupes[b[0]].append(b[1])
        liens.append((np.array([A, *bords, B]), TRAVERSEE))
        traversees += 1
    # Deux lignes qui se suivent à moins de 3 m l'une de l'autre, sans rien entre elles
    for i, x in enumerate(lignes):
        if x["boucle"]:
            continue
        for q in (x["p"][0], x["p"][-1]):
            j = accrocher(q, 3., i)
            if j:
                B = shapely.get_coordinates(shapely.line_interpolate_point(traits[j[0]], j[1]))[0]
                m = q + (B - q) * np.linspace(0, 1, 9)[:, None]
                if np.hypot(*(B - q)) < .05 or ouvert[case(m)].all() and not len(troncs()[1].query(shapely.LineString([q, B]), "intersects")):
                    coupes[j[0]].append(j[1])
                    liens.append((np.array([q, B]), TROTTOIR))
    aretes = [(q, TROTTOIR, x["ilot"]) for x, c in zip(lignes, coupes) for _, _, q in decouper(x["p"], np.array(c))] + [(V.reechantillonner(q, 1.)[0], g, False) for q, g in liens if V.cumul(q)[-1] > .2]
    bouts = np.array([[q[0], q[-1]] for q, *_ in aretes]).reshape(-1, 2)
    m = V.connected_components(V.coo_matrix((np.ones(len(k := cKDTree(bouts).query_pairs(.45, output_type="ndarray"))), k.T), (len(bouts),) * 2), directed=False)[1]
    aretes = [{"p": q, "genre": g, "a": m[2 * i], "b": m[2 * i + 1], "long": V.cumul(q)[-1], "ilot": ilot} for i, (q, g, ilot) in enumerate(aretes)]
    # Un bout de trottoir isolé ne sert pas
    ile = V.connected_components(V.coo_matrix((np.ones(len(aretes)), ([x["a"] for x in aretes], [x["b"] for x in aretes])), (m.max() + 1,) * 2), directed=False)[1]
    total = np.bincount(ile[[x["a"] for x in aretes]], [x["long"] for x in aretes])
    aretes = [x for x in aretes if total[ile[x["a"]]] > COURT * 2]
    nums = {n: i for i, n in enumerate(sorted({x[c] for x in aretes for c in "ab"}))}
    for x in aretes:
        x["a"], x["b"] = nums[x["a"]], nums[x["b"]]
    return aretes, len(nums), traversees


def lieux():
    """Marché de Papeete (nom de la BD carto) et sortes de quartiers."""
    u = json.loads((V.DONNEES_UE / "usages.json").read_text(encoding="utf-8"))
    halle = next(np.array(x["p"], "f8").reshape(-1, 2) for x in u if "Marché de Papeete" in x["noms"])
    q = S.quartiers()
    return q | {"marche": shapely.Polygon(np.c_[halle[:, 0] / 100 + ORIGINE[0], ORIGINE[1] - halle[:, 1] / 100]).buffer(70)}


def peupler(aretes, z):
    """Passants pour 100 m de chaque arête."""
    q = lieux()
    for f in q.values():
        shapely.prepare(f)
    axes = V.axes()
    grandes = {c: shapely.union_all([shapely.LineString(x["p"] + V.COIN) for x in axes if x["classe"] == c]).buffer(14) for c in ("PRIMAIRE", "SECONDAIRE", "TERTIAIRE")}
    for f in grandes.values():
        shapely.prepare(f)
    for x in aretes:
        m = shapely.Point(x["p"][len(x["p"]) // 2])
        alt = z[case(x["p"][len(x["p"]) // 2])]
        lieu = next((k for k in ("marche", "centre", "equipement", "industrie") if q[k].contains(m)), None) or next((k for k in grandes if grandes[k].contains(m)), "plat" if alt < 25 else "hauteurs")
        x["foule"] = 0. if x.get("ilot") else FOULE[lieu] * (.35 if alt > 40 and lieu != "hauteurs" else 1.)


def haltes(aretes, libre, large, ouvert, rng):
    """Gens arrêtés : aux abribus, et par deux ou trois là où le trottoir est large. (x, y, cap, geste, seuil) : au-delà de sa part de foule, l'endroit reste vide."""
    r = []
    n, p, t = instances("mobilier")
    for q, l in zip(p[n == "abribus"], t["lacet"][n == "abribus"]):
        a = np.radians(-l)
        for _ in range(int(rng.integers(1, 4))):
            for _ in range(12):
                e = q + rng.uniform(1.4, 2.6) * np.array([np.cos(b := rng.uniform(0, 2 * np.pi)), np.sin(b)])
                if libre[case(e)] and all(np.hypot(*(e - h[:2])) > .8 for h in r[-6:]):
                    r.append((*e, a + rng.normal(0, .8), int(rng.choice([ATTEND, TELEPHONE, ECRAN, HANCHE], p=[.4, .12, .33, .15])), rng.uniform(.1, .9)))
                    break
    for x in aretes:
        if x["genre"] or x["foule"] < 1.:
            continue
        for _ in range(rng.poisson(x["long"] / 100 * x["foule"] * .22)):
            s = int(rng.integers(0, len(x["p"])))
            e = x["p"][s]
            cote = V.a_gauche(V.tangentes(x["p"]))[s] if len(x["p"]) > 2 else np.array([1., 0])
            for u in (1.3, -1.3):                            # du côté des façades : la chaussée, elle, n'est pas libre
                c = e + cote * u
                if 1.1 < large[case(c)] < 40 and ouvert[case(e + cote * u * np.arange(.1, 1.05, .1)[:, None])].all():
                    k = int(rng.choice([1, 2, 3], p=[.35, .45, .2]))
                    base, seuil = rng.uniform(0, 2 * np.pi), rng.uniform(.05, .95)
                    if k == 1:
                        r.append((*c, np.arctan2(*(-cote * u)[::-1]) + rng.normal(0, .5), int(rng.choice([ATTEND, TELEPHONE, ECRAN, HANCHE], p=[.2, .35, .3, .15])), seuil))
                    for i in range(k if k > 1 else 0):
                        b = base + 2 * np.pi * i / k + rng.normal(0, .12)
                        r.append((*(c + .48 * np.array([np.cos(b), np.sin(b)])), b + np.pi + rng.normal(0, .15), PARLE if i == 0 or rng.random() < .35 else HANCHE if rng.random() < .45 else ATTEND, seuil))
                    break
    return r


def marges(aretes, ouvert):
    """De combien on peut s'écarter à gauche et à droite de la ligne sans toucher un mur ni descendre sur la chaussée : 1 m au plus."""
    pas = np.arange(.1, 1.01 + EPAULE, .1)
    for x in aretes:
        g = V.a_gauche(V.tangentes(x["p"]))
        x["marges"] = []
        for sens in (1, -1):
            ok = ouvert[case(x["p"][:, None] + sens * g[:, None] * pas[None, :, None])]
            m = np.where(ok.all(1), len(pas), ok.argmin(1)) * .1 - EPAULE
            m = ndi.minimum_filter1d(np.clip(m, 0, 1.), 5, mode="nearest")
            fin, e = V.reechantillonner(x["p"], .3, m)                                            # au coin d'un mur, entre deux points écrits
            faux = ~ouvert[case(fin + sens * V.a_gauche(V.tangentes(fin)) * e[:, None])]
            i = np.interp(V.cumul(fin)[faux], V.cumul(x["p"]), np.arange(len(m)))
            m[np.r_[np.floor(i), np.ceil(i)].astype(int)] = 0
            x["marges"].append(m if x["genre"] == TROTTOIR else np.full(len(g), .8))


def ecrire(aretes, noeuds, gens):
    """« TPIE », version, puis cinq tables précédées de leurs longueurs. Mètres depuis ORIGINE, x vers l'est, y vers le sud ; cap en radians, compté vers le sud."""
    pts = np.concatenate([np.c_[x["p"][:, 0] - ORIGINE[0], ORIGINE[1] - x["p"][:, 1], x["z"], x["marges"][0], x["marges"][1]] for x in aretes]).astype("<f4")
    debut = np.cumsum([0] + [len(x["p"]) for x in aretes])
    a = np.array([(debut[i], len(x["p"]), x["a"], x["b"], x["genre"], x["long"], x["foule"]) for i, x in enumerate(aretes)], [(c, "<u4") for c in "pnabg"] + [("l", "<f4"), ("f", "<f4")])
    autour = [[] for _ in range(noeuds)]
    for i, x in enumerate(aretes):
        autour[x["a"]].append(i)
        if x["b"] != x["a"]:
            autour[x["b"]].append(i)
    n = np.array([(d, len(l)) for d, l in zip(np.cumsum([0] + [len(l) for l in autour]), autour)], "<u4")
    h = np.array([(x - ORIGINE[0], ORIGINE[1] - y, z, -c, g, s) for x, y, c, g, s, z in gens], [(c, "<f4") for c in "xyzc"] + [("g", "<u4"), ("s", "<f4")])
    tables = [a, pts, n, np.array([i for l in autour for i in l], "<u4"), h]
    np.save(MARGES, pts[:, 3:])
    SORTIE.write_bytes(struct.pack("<4s6I", b"TPIE", 1, *map(len, tables)) + b"".join(x.tobytes() for x in tables))
    return SORTIE.stat().st_size


def controler(aretes, gens, contour):
    """Relit ce qui est écrit : personne sur la chaussée hors passage, dans un mur ou dans l'eau, même en s'écartant de la ligne, et l'altitude contre celle du sol affiché, entre les points écrits."""
    sol = Sol()
    fin = [(V.reechantillonner(np.c_[x["p"], x["z"], *x["marges"]], .3)[0], x["genre"]) for x in aretes]
    p = np.concatenate([q[:, :2] + s * V.a_gauche(V.tangentes(q[:, :2])) * q[:, k, None] for q, g in fin if g == TROTTOIR for s, k in ((0, 3), (1, 3), (-1, 4))])
    tout = np.concatenate([q for q, _ in fin])
    shapely.prepare(contour)
    bati = np.asarray(S.lire("bati")) > 0
    e = np.abs(tout[:, 2] - sol(tout[:, :2]))
    g = np.array([(x, y, h) for x, y, *_, h in gens])
    return {"points_controles": len(p), "sur_la_chaussee": int(shapely.contains_xy(contour, p[:, 0], p[:, 1]).sum()), "dans_un_batiment": int(bati[case(p[:, :2])].sum()), "dans_l_eau": int((tout[:, 2] < .2).sum()),
            "altitude_ecart_p99_cm": round(100 * float(np.nanpercentile(e, 99)), 1), "altitude_plus_de_10_cm": int((e > .1).sum()), "altitude_max_cm": round(100 * float(np.nanmax(e)), 1),
            "arretes_sur_la_chaussee": int(shapely.contains_xy(contour, g[:, 0], g[:, 1]).sum())}


def trottoirs():
    rng = np.random.default_rng(91)
    contour = shapely.from_wkb((S.SORTIE / "chaussee.wkb").read_bytes())
    shapely.prepare(contour)
    z = S.relief()
    route = S.dessiner([contour, *passage_des_voitures()], partout=True) > 0
    bloque, murs = obstacles(z)
    ouvert = ~(bloque | route)
    mur, bord = ((ndi.distance_transform_edt(~x) * S.PAS - S.PAS / 2).astype("f4") for x in (bloque, route))
    large = np.minimum(mur, bord)                                                                # m jusqu'au premier obstacle, chaussée comprise
    gy, gx = np.gradient(ndi.uniform_filter(z, 3), S.PAS)
    libre = ouvert & (mur + bord >= ETROIT) & (np.hypot(gx, gy) < PENTE)
    lignes = longer(contour, libre, large, ouvert, murs)
    zebres = np.load(S.SORTIE / "passages.npy")
    aretes, noeuds, traversees = reseau(lignes, contour, ouvert, zebres)
    marges(aretes, ouvert)
    peupler(aretes, z)
    sol = Sol()
    for x in aretes:
        x["z"] = sol(x["p"])
        vide = np.isnan(x["z"])
        x["z"][vide] = z[case(x["p"][vide])]
    gens = haltes(aretes, libre, large, ouvert, rng)
    h = sol(np.array([g[:2] for g in gens]))
    gens = [(*g, float(a)) for g, a in zip(gens, h) if np.isfinite(a)]
    octets = ecrire(aretes, noeuds, gens)
    km = lambda k: round(sum(x["long"] for x in aretes if k(x)) / 1000, 1)
    r = {"trottoirs_km": km(lambda x: not x["genre"]), "au_centre_km": km(lambda x: x["foule"] >= FOULE["centre"]), "traversees": traversees, "passages_vus": len(zebres), "gens_arretes": len(gens),
         "passants_si_tous_a_la_fois": round(sum(x["long"] * x["foule"] / 100 for x in aretes)), "octets": octets, "controle": controler(aretes, gens, contour)}
    (RAPPORTS / "trottoirs.json").write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False))
    return aretes, gens, contour


if __name__ == "__main__":
    trottoirs()
