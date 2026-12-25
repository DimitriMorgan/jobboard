"""Port : ce que le laser de 2015 a vu entre les bâtiments et sur l'eau.

Mesuré : la place, le sens et le nombre d'étages des conteneurs, la place et le sens des grues mobiles, la place et la hauteur des mâts
d'éclairage, les ouvrages en pleine eau (ducs-d'albe, coffres). Déduit : la coupe d'un bloc en boîtes de 20 ou 40 pieds, leurs couleurs.
Sortie : travail/sol/port.npz
Usage : python scripts/43_port.py
"""
import importlib

import numpy as np
import shapely
from scipy import ndimage as ndi

from commun import CARRE, CARRE_X0, CARRE_Y0

S = importlib.import_module("36_sol")
PARC = (226270, 226650, 8059356, 8058926)               # terre-plein de Motu Uta : ouest, est, nord, sud
TERRE_PLEINS = (226130, 226700, 8059420, 8058880)       # les quais autour, pour les mâts


def conteneurs(h, bati):
    """Parc à conteneurs du port. Un dessus plat à la hauteur d'une pile entière est découpé en boîtes de 12,2 ou 6,1 m sur 2,44 m."""
    j0, j1 = (int((e - CARRE_X0) / S.PAS) for e in PARC[:2])
    i0, i1 = (int((CARRE_Y0 + CARRE - n) / S.PAS) for n in PARC[2:])
    H = np.where(bati[i0:i1, j0:j1], 0, ndi.grey_closing(h[i0:i1, j0:j1], 3))             # bouche les mailles sans point laser
    plat = (ndi.maximum_filter(H, 3) - ndi.minimum_filter(H, 3) < .35) & (H > 2.3)
    lab, _ = ndi.label(plat)
    pris, r = np.zeros(H.shape, bool), []
    for k, f in enumerate(ndi.find_objects(lab), 1):
        i, j = np.nonzero(lab[f] == k)
        if len(i) < 12:
            continue
        i, j = i + f[0].start, j + f[1].start
        niveau = float(np.median(H[i, j]))
        etages = round(niveau / 2.72)
        if not (1 <= etages <= 6 and 2.42 < niveau / etages < 3.02):      # une boîte fait 2,59 ou 2,90 m de haut
            continue
        a, b, c, d = max(i.min() - 3, 0), i.max() + 4, max(j.min() - 3, 0), j.max() + 4
        plein = (np.abs(H[a:b, c:d] - niveau) < .3) & ~pris[a:b, c:d]
        vrai = ndi.binary_closing(plein) & ~pris[a:b, c:d]
        q = shapely.get_coordinates(shapely.minimum_rotated_rectangle(shapely.multipoints(np.c_[j, -i])))
        if len(q) < 5:
            continue
        t0 = np.arctan2(*(q[1] - q[0])[::-1])
        meilleur = (0, None)
        yy, xx = np.nonzero(vrai)
        if len(xx) < 12:
            continue
        for t in (t0, t0 + np.pi / 2):
            u, v = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
            p = np.c_[xx + .5, -(yy + .5)] * S.PAS
            s, w = p @ u, p @ v
            for long_ in (12.3, 6.2):
                for ds in np.arange(0, long_, .5):
                    for dw in np.arange(0, 2.55, .425):
                        ks, kw = np.floor((s - s.min() + ds) / long_).astype(int), np.floor((w - w.min() + dw) / 2.55).astype(int)
                        cle, n = np.unique(ks * 10000 + kw, return_counts=True)
                        bon = n * S.PAS ** 2 > .72 * long_ * 2.55
                        note = n[bon].sum() * S.PAS ** 2 * (1.03 if long_ > 10 else 1)
                        if note > meilleur[0]:
                            c_s, c_w = (cle[bon] // 10000 + .5) * long_ + s.min() - ds, (cle[bon] % 10000 + .5) * 2.55 + w.min() - dw
                            meilleur = (note, (np.outer(c_s, u) + np.outer(c_w, v), t, long_))
        if meilleur[1] is None:
            continue
        centres, t, long_ = meilleur[1]
        for x, y in centres:
            r.append((CARRE_X0 + (j0 + c) * S.PAS + x, CARRE_Y0 + CARRE - (i0 + a) * S.PAS + y, t, long_, etages, niveau))
        pris[a:b, c:d] |= vrai
    pris = ndi.binary_dilation(pris, iterations=2)
    masque = np.zeros(h.shape, bool)
    masque[i0:i1, j0:j1] = pris
    return np.array(r), masque


def engins(h, zone):
    """Grues mobiles et mâts d'éclairage : tout ce qui dépasse 13 m, long ou rond, dans cette zone."""
    j0, j1 = (int((e - CARRE_X0) / S.PAS) for e in zone[:2])
    i0, i1 = (int((CARRE_Y0 + CARRE - n) / S.PAS) for n in zone[2:])
    H = h[i0:i1, j0:j1]
    lab, _ = ndi.label(H > 13, np.ones((3, 3)))
    grues, mats = [], []
    for k, f in enumerate(ndi.find_objects(lab), 1):
        i, j = np.nonzero(lab[f] == k)
        if len(i) < 25:
            continue
        z = H[f][i, j]
        p = np.c_[CARRE_X0 + (j0 + f[1].start + j + .5) * S.PAS, CARRE_Y0 + CARRE - (i0 + f[0].start + i + .5) * S.PAS]
        c = p.mean(0)
        u = np.linalg.svd(p - c, full_matrices=False)[2][0]
        s = (p - c) @ u
        if np.ptp(s) > 20:
            bas = np.argwhere(H > 3)
            q = np.c_[CARRE_X0 + (j0 + bas[:, 1] + .5) * S.PAS, CARRE_Y0 + CARRE - (i0 + bas[:, 0] + .5) * S.PAS] - c
            large = [(np.hypot(*(q - u * e).T) < 7).sum() for e in (s.min(), s.max())]         # le châssis est du côté le plus encombré
            if large[1] > large[0]:
                u, s = -u, -s
            tour = c + u * (s.min() + 3.5)
            grues.append((*tour, np.arctan2(u[1], u[0]), float(np.ptp(s)), float(z.max())))
        elif np.ptp(s) < 6.5 and np.ptp((p - c) @ [-u[1], u[0]]) > 3 and np.percentile(z, 90) - np.percentile(z, 30) < 1.6:
            mats.append((*c, 0., 0., float(np.percentile(z, 90))))
    return np.array(grues).reshape(-1, 5), np.array(mats).reshape(-1, 5)


def taches(h, z0, bati, ouvrir=0):
    """ouvrir : mailles rognées puis rendues, pour détacher un bloc de la passerelle qui y mène.
    Ce qui dépasse de l'eau, loin des quais et des bâtiments : centre, sens, longueur, largeur, hauteur max et médiane, remplissage, altitude du fond."""
    z = z0 + h
    eau = (z0 < -.4) & (S.dessiner([importlib.import_module("60_preparer_unreal").fosses().buffer(3)]) == 0)          # la trémie est sous le niveau de la mer, au sec
    m = eau & (z > .45) & (z < 45) & ~ndi.binary_dilation(bati, iterations=3)
    m = ndi.binary_closing(m, iterations=2) & ndi.binary_erosion(eau, iterations=2)
    m = ndi.binary_opening(m, np.ones((3, 3)), iterations=ouvrir) if ouvrir else m
    lab, _ = ndi.label(m, np.ones((3, 3)))
    r = []
    for k, f in enumerate(ndi.find_objects(lab), 1):
        i, j = np.nonzero(lab[f] == k)
        if len(i) < 14:
            continue
        i, j = i + f[0].start, j + f[1].start
        p = np.c_[CARRE_X0 + (j + .5) * S.PAS, CARRE_Y0 + CARRE - (i + .5) * S.PAS]
        c = shapely.get_coordinates(shapely.minimum_rotated_rectangle(shapely.multipoints(p)))
        if len(c) < 5:
            continue
        a, b = c[1] - c[0], c[2] - c[1]
        if np.hypot(*a) < np.hypot(*b):
            a, b = b, a
        L, l = np.hypot(*a) + .5, np.hypot(*b) + .5
        r.append((*c[:4].mean(0), np.arctan2(a[1], a[0]), L, l, float(z[i, j].max()), float(np.median(z[i, j])), len(i) * S.PAS ** 2 / (L * l), float(np.median(z0[i, j]))))
    return np.array(r)


def navire(t):
    """Une tache allongée et pleine. Longue et basse, c'est un ponton ou un chaland. Haute partout, c'est la cime d'un arbre du rivage ou une flèche de grue ;
    un mât dans moins d'un mètre d'eau, un arbre aussi. Plate, en eau profonde : un ouvrage d'amarrage."""
    L, l, haut, dessus, plein, fond = t[:, 3], t[:, 4], t[:, 5], t[:, 6], t[:, 7], t[:, 8]
    return ~((haut > 7) & (fond > -1)) & ~((haut - dessus < .5) & (fond < -10) & (L < 12)) & (dessus < np.where(L < 12, 5, np.where(L < 40, 6, .3 * L))) & (L > 3) & (L < 130) & (L / l > 1.8) & (L / l < 7) & (plein > .5) & ((L < 12) | (haut > 2.5))


def main():
    h, bati = np.nan_to_num(np.array(S.lire("hauteur"))), np.array(S.lire("bati")) > 0
    boites, masque = conteneurs(h, bati)
    grues, _ = engins(h, PARC)
    _, mats = engins(np.where(ndi.binary_dilation(bati, iterations=2), 0, h), TERRE_PLEINS)
    t = taches(h, S.relief(), bati)
    n = navire(t)
    pontons = S.couche("constructions_surfaciques", ["sous_categorie"])
    pontons = shapely.union_all(pontons[pontons.sous_categorie.fillna("").str.contains("PONTON|QUAI|JETEE|APPONTEMENT")].geometry.values)
    b = taches(h, S.relief(), bati, 3)
    libre = ~shapely.dwithin(shapely.points(b[:, :2]), pontons, 3.) if not pontons.is_empty else np.ones(len(b), bool)
    ouvrages = b[~navire(b) & libre & (b[:, 8] < -3) & (b[:, 7] > .5) & (b[:, 3] < 25) & (b[:, 6] > .7) & (b[:, 6] < 9)]
    np.savez(S.SORTIE / "port.npz", boites=boites, masque=np.packbits(masque), grues=grues, mats=mats, navires=t[n][:, :7], ouvrages=ouvrages[:, :8])
    print(f"{len(boites)} piles, {int(boites[:, 4].sum())} conteneurs, {len(grues)} grues, {len(mats)} mâts, {n.sum()} bateaux, {len(ouvrages)} ouvrages en mer")
    print("ouvrages :", ouvrages.round(1).tolist())
    print("bateaux :", t[n][:, [0, 1, 3, 4, 5, 6, 8]].round(1).tolist())
    print("autres taches sur l'eau :", [[round(float(v), 1) for v in x] for x in t[~n] if x[3] * x[4] > 120])


def lire():
    d = dict(np.load(S.SORTIE / "port.npz"))
    d["masque"] = np.unpackbits(d["masque"])[:S.N ** 2].reshape(S.N, S.N) > 0
    return d


if __name__ == "__main__":
    main()
