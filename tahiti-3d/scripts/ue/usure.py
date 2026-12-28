"""Matières du sol usé de près : bordures, peinture au sol, et les calques de 98_sols.py (caniveaux, terre, goudron repris, regards, taches). Étape « habillage ».

Un calque est un « Deferred Decal » porté par un maillage : il se mêle à ce qu'il recouvre avant l'éclairage, sans rien coûter à la matière du sol. La lumière des
lampadaires, elle, est calculée dans la matière du sol : ue/sol.py relit la couleur du calque pour qu'une tache reste sombre la nuit.
"""
import json

import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F3, MP, hlsl, instance, lampes, lire_texture, mel, noeud, refaire_matiere, sortir, terminer, texture

F2 = unreal.CustomMaterialOutputType.CMOT_FLOAT2
CALQUES = True                      # faux : repli sans « Deferred Decal », les mêmes maillages en matière découpée, opaque, tramée sur ses bords doux
PORTEE = 24000                      # cm : au-delà, les calques se sont effacés
EFFACER = PORTEE + 37000            # cm : Unreal mesure la distance au milieu de la tuile, à 362 m au plus de ses coins

MARQUAGE = """
// r du sommet : passage des roues ; g : âge (78_rues.py). La peinture part sur les gravillons d'abord, puis par plaques : vues de rue de 2019 et de 2025.
// De près elle est trouée, et l'on voit le vrai goudron ; de loin, les trous passent sous le pixel et leur teinte se mêle à la sienne.
float Px = max(fwidth(P.x), fwidth(P.y));                       // cm
float2 Us = dot(Sommet, float3(1.0, 1.0, 1.0)) > 2.98 ? float2(0.3, 0.3) : Sommet.rg;          // blanc : un trait dont personne n'a dit l'usure
float Partie = saturate(0.20 + 0.62 * Us.x + 0.30 * Us.y + (Grand.g - 0.46) * 1.1);
float Creux = lerp(0.24, 0.80, Partie);                                          // la répartition des gris du goudron, de 5 à 95 %
float Pres = saturate(1.6 - Px / 0.9);
Masque = lerp(1.0, G.g - Creux + 0.5, Pres);
float Use = lerp(1.0 - Partie * 0.92, 1.0, Pres);
Rugosite = 0.72;
float3 C = lerp(float3(0.10, 0.097, 0.093), float3(0.50, 0.50, 0.47), Use) * lerp(0.84, 1.08, G.r) * lerp(1.0, 0.82, Us.y * 0.6 + Partie * 0.4);
Lumiere = C * Lampes;
return C;
"""
BORDURE = """
// Éléments de béton d'un mètre, joints au mortier. Arêtes ébréchées, pied noirci par l'eau et la gomme des pneus. Uv en m : le long, puis depuis le pied (face) ou l'arête (dessus).
float Px = max(max(fwidth(Uv.x), fwidth(Uv.y)), 0.0005), Pres = saturate(1.4 - Px / 0.012), Dessus = step(0.5, N.z);
float El = floor(Uv.x), J = min(frac(Uv.x), 1.0 - frac(Uv.x));
float Ton = frac(sin(El * 12.9898 + floor(P.x / 3100.0) * 7.23 + floor(P.y / 3100.0) * 3.71) * 43758.5453);
float Haute = step(0.10, Uv.y) * (1.0 - Dessus);                // muret de terre-plein, 33 cm : son arête est plus haut
float Arete = lerp(lerp(0.068, 0.33, Haute) - Uv.y, Uv.y, Dessus);
float Jaune = step(1.7, Sommet.r / max(Sommet.b, 0.01));
float3 Beton_ = lerp(Sommet * 0.44, float3(0.240, 0.226, 0.200), Jaune) * lerp(0.74, 1.12, Ton);
// La peinture jaune s'écaille
float Reste = smoothstep(-0.05, 0.05, Grain.g - lerp(0.36, 0.60, Ton) - 0.10 * (1.0 - smoothstep(0.0, 0.03, Arete))) ;
float3 C = lerp(Beton_, Sommet, Jaune * lerp(0.6, Reste, Pres)) * lerp(1.0, Grain.g * 2.0, 0.75);
C *= lerp(0.55, 1.10, smoothstep(0.20, 0.75, Tache.g + 0.12));                               // crasse, par plaques de quelques décimètres
float Eclat = smoothstep(0.60, 0.68, Tache.r) * (1.0 - smoothstep(0.010, 0.030, Arete + (Grain.g - 0.5) * 0.030)) * Pres;
C = lerp(C, float3(0.150, 0.138, 0.120) * lerp(0.5, 1.6, Grain.r), Eclat);
C *= lerp(lerp(0.30, 1.0, smoothstep(-0.005, 0.050, Uv.y + (Tache.g - 0.5) * 0.05)), 1.0, Dessus);
C *= 1.0 - 0.72 * (1.0 - smoothstep(0.003, 0.007 + Px, J)) * saturate(0.012 / Px);
C = lerp(C, float3(0.105, 0.072, 0.045), 0.40 * Dessus * smoothstep(0.06, 0.15, Uv.y + (Tache.g - 0.5) * 0.10));       // terre du trottoir
Lumiere = C * Lampes;
return C;
"""
CANIVEAU = """
// Uv en m : le long de la bordure ou du mur, puis à partir d'elle. r du sommet : béton ; g : saleté ; b : 0 caniveau, 1 pied de mur
float Px = max(max(fwidth(Uv.x), fwidth(Uv.y)), 0.0005), Mur = Sommet.b, V = Uv.y;
float Pres = saturate((PORTEE - Distance) / 7000.0);
float J = min(frac(Uv.x), 1.0 - frac(Uv.x)), Fond = 0.30 - V;
float Ton = frac(sin(floor(Uv.x) * 12.9898 + floor(P.x / 2900.0) * 5.17) * 43758.5453);
float3 Beton_ = float3(0.205, 0.193, 0.170) * lerp(0.80, 1.10, Ton) * lerp(1.0, Beton.g * 2.0, 0.8);
Beton_ *= lerp(0.62, 1.05, smoothstep(0.25, 0.70, Terre2.g + V * 0.6));                                 // l'eau y laisse une traînée sombre contre la bordure
Beton_ *= 1.0 - 0.75 * (1.0 - smoothstep(0.004, 0.008 + Px, J)) * saturate(0.014 / Px);
float Liseret = (1.0 - smoothstep(0.006, 0.012 + Px, abs(Fond - 0.010))) * saturate(0.02 / Px);         // joint avec le goudron, écrasé par les roues
Beton_ *= 1.0 - 0.70 * Liseret;
float Dalle = step(0.5, Sommet.r) * smoothstep(0.0, 0.004 + Px, Fond);
// Terre et sable : épais contre la bordure, ou au pied du mur ; le bord suit les mottes
float Amas = Sommet.g * 1.25 - V / lerp(0.30, 0.42, Mur) * 0.85 + (Terre2.g - 0.5) * 0.75 + (Terre.g - 0.5) * 0.30;
float Depot = smoothstep(0.02, 0.30, Amas);
float3 Sol_ = lerp(float3(0.100, 0.074, 0.052), float3(0.122, 0.107, 0.085), saturate(Ton * 0.6 + Terre2.r * 0.5)) * lerp(0.45, 1.55, Terre.g);
// Humidité et mousse : le pied d'un mur est noir sur quelques centimètres
float Noir = (1.0 - smoothstep(0.01, 0.07, V + (Terre2.g - 0.5) * 0.08)) * lerp(0.45, 0.70, Mur);
float3 C = lerp(lerp(float3(0.040, 0.037, 0.030), Beton_, Dalle), Sol_, Depot);
C *= 1.0 - 0.55 * Noir * Dalle;
Opacite = max(max(Dalle * 0.94, Depot * 0.93), Noir * (1.0 - Dalle));
// Feuilles poussées là par l'eau et les roues
[branch] if (Distance < 3000.0)
{
    float2 q = Uv * 100.0 / 7.5, c = floor(q);
    float4 h = frac(sin(float4(dot(c, float2(127.1, 311.7)), dot(c, float2(269.5, 183.3)), dot(c, float2(419.2, 371.9)), dot(c, float2(73.7, 157.3))) + Ton * 9.0) * 43758.5453);
    float2 v = q - c - 0.5 - 0.22 * (h.xy - 0.5);
    float s0 = sin(h.z * 6.2832), c0 = cos(h.z * 6.2832);
    v = float2(v.x * c0 - v.y * s0, v.x * s0 + v.y * c0) * 7.5;                                          // cm
    float Lf = 2.6 * (0.7 + 0.5 * h.y), Forme = saturate(1.0 - abs(v.x) / Lf), E = Px * 100.0;
    float Feuille = step(h.w, saturate(Sommet.g * 0.75 - 0.18 - V * 0.6)) * smoothstep(0.0, max(E, 0.2), Lf * 0.42 * sqrt(Forme) * saturate(Forme * 1.6) - abs(v.y)) * saturate(1.8 - E);
    float3 Tf = h.x < 0.45 ? float3(0.150, 0.078, 0.030) : h.x < 0.75 ? float3(0.075, 0.042, 0.020) : h.x < 0.92 ? float3(0.270, 0.170, 0.045) : float3(0.080, 0.105, 0.030);
    C = lerp(C, Tf * (0.75 + 0.5 * h.y) * (1.0 - 0.35 * exp(-v.y * v.y * 60.0)), Feuille);
    Opacite = max(Opacite, Feuille);
}
Opacite *= Pres;
Rugosite = lerp(0.88, 0.95, Depot);
return C;
"""
REPRISE = """
// r du sommet : âge de la pièce, noire puis grise ; g : 1 au bord, 0 à 10 cm ; b : 1 pour une simple fissure, alpha son opacité. Uv en m
float Px = max(max(fwidth(Uv.x), fwidth(Uv.y)), 0.0005), Pres = saturate((PORTEE - Distance) / 7000.0);
float3 Neuf = lerp(float3(0.034, 0.034, 0.036), float3(0.112, 0.107, 0.099), Sommet.r) * lerp(1.0, Grain.rgb * 2.0, 0.85) * lerp(0.86, 1.14, Tache.g);
float Bord = Sommet.g * 10.0 + (Tache.g - 0.5) * 1.3;                                       // cm depuis l'intérieur : le trait de scie est droit, le bitume bave
float Bitume = smoothstep(4.2, 5.0, Bord) * (1.0 - smoothstep(9.0, 9.6, Bord)) * step(frac(Sommet.r * 7.0), 0.72);          // trois pièces sur quatre ont leur joint
float3 C = lerp(Neuf, float3(0.013, 0.013, 0.014), Bitume * 0.88);
Rugosite = lerp(0.92, 0.75, Bitume);
Opacite = 0.93 * smoothstep(0.0, 0.25 + Px * 100.0, 9.9 - Sommet.g * 10.0);
// Fissure : elle serpente dans une bande de 20 cm, se dédouble et s'effrite
float Fil = Uv.y + (Tache.g - 0.5) * 0.10 + (Grain.g - 0.5) * 0.012, Large = lerp(0.002, 0.009, Tache.r);
float Fente = 1.0 - smoothstep(Large, Large + 0.004 + Px, abs(Fil)), Miettes = (1.0 - smoothstep(0.01, 0.06, abs(Fil))) * smoothstep(0.55, 0.80, Tache.r + Grain.r * 0.4 - 0.2);
C = lerp(C, float3(0.018, 0.017, 0.016), Sommet.b);
Opacite = lerp(Opacite, max(Fente * saturate(0.012 / Px), Miettes * 0.45) * Alpha, Sommet.b) * Pres;
return C;
"""
TACHE = """
Opacite = D.a * Alpha * saturate((PORTEE - Distance) / 7000.0);
Normale = float3(N.rg * 2.0 - 1.0, 0.0);
Normale.z = sqrt(saturate(1.0 - dot(Normale.xy, Normale.xy)));
Rugosite = max(N.b, 0.65);                                      // plus lisse, une tache d'huile sèche ou une plaque blanchit au soleil
return D.rgb * Sommet;
"""
DEVANT = "float3 V = Cam - P; float L = length(V); return V / max(L, 1.0) * min(L * 0.0022, L * 0.5);"


def avancer(m):
    """Le calque avance vers l'œil sans bouger à l'image : le terrain, simplifié de loin, passerait sinon par-dessus."""
    v = hlsl(m, DEVANT, {"P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1200, 1600, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS), ""),
                         "Cam": (noeud(m, unreal.MaterialExpressionCameraPositionWS, -1200, 1700), "")}, y=1600, nom="Devant")
    sortir(v, "", MP.MP_WORLD_POSITION_OFFSET)


def lire_a(m, nom, image, entree, code, y):
    """Texture de grain lue à un endroit calculé."""
    u = hlsl(m, code, entree, rend=F2, x=-1700, y=y, nom=f"UV {nom}")
    return lire_texture(m, nom, (u, ""), image, "detail", y=y, parametre=False), "RGBA"


def commun(m):
    s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, -300)
    return {"Uv": (noeud(m, unreal.MaterialExpressionTextureCoordinate, -2200, 0), ""), "P": (noeud(m, unreal.MaterialExpressionWorldPosition, -2200, 100), ""), "Sommet": (s, "")}, (s, "A")


def marquage(g):
    m = refaire_matiere("M_Marquage")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("opacity_mask_clip_value", .5)
    e, _ = commun(m)
    p, gd = {"P": e["P"]}, g["Goudron"][0]
    k = hlsl(m, MARQUAGE, {"P": e["P"], "Sommet": e["Sommet"], "G": lire_a(m, "Goudron", gd, p, "return P.xy / 90.0;", 200), "Grand": lire_a(m, "GoudronGrand", gd, p, "return P.xy / 530.0;", 500), "Lampes": lampes(m)},
             {"Rugosite": F1, "Lumiere": F3, "Masque": F1}, nom="Peinture")
    for s, q in (("Lumiere", MP.MP_EMISSIVE_COLOR), ("return", MP.MP_BASE_COLOR), ("Rugosite", MP.MP_ROUGHNESS), ("Masque", MP.MP_OPACITY_MASK)):
        sortir(k, s, q)
    avancer(m)
    return terminer(m)


def bordure(g):
    m = refaire_matiere("M_Bordure")
    e, _ = commun(m)
    n = noeud(m, unreal.MaterialExpressionVertexNormalWS, -1200, 900)
    k = hlsl(m, BORDURE, e | {"N": (n, ""), "Grain": lire_a(m, "Grain", g["Beton"][0], {"Uv": e["Uv"]}, "return Uv / 0.45;", 200), "Tache": lire_a(m, "Tache", g["Terre"][0], {"Uv": e["Uv"]}, "return float2(Uv.x / 1.37, Uv.y / 0.60 + floor(Uv.x) * 0.37);", 500),
                              "Lampes": lampes(m)}, {"Lumiere": F3}, nom="Bordure")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.9), "", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 380, r=.3), "", MP.MP_SPECULAR)
    return terminer(m)


def calque(nom):
    m = refaire_matiere(nom)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT if CALQUES else unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("material_domain", unreal.MaterialDomain.MD_DEFERRED_DECAL if CALQUES else unreal.MaterialDomain.MD_SURFACE)
    return m


def finir(m, k, normale=False):
    for s, q in (("return", MP.MP_BASE_COLOR), ("Rugosite", MP.MP_ROUGHNESS)) + ((("Normale", MP.MP_NORMAL),) if normale else ()):
        sortir(k, s, q)
    if CALQUES:
        sortir(k, "Opacite", MP.MP_OPACITY)
    else:
        ecran = noeud(m, unreal.MaterialExpressionScreenPosition, -400, 900)
        trame = hlsl(m, "return A - frac(52.9829189 * frac(dot(floor(E), float2(0.06711056, 0.00583715)))) * 0.98 + 0.3333;", {"A": (k, "Opacite"), "E": (ecran, "PixelPosition")}, rend=F1, x=-100, y=900, nom="Trame")
        sortir(trame, "", MP.MP_OPACITY_MASK)
        sortir(hlsl(m, "return C * Lampes;", {"C": (k, "return"), "Lampes": lampes(m)}, x=-100, y=1100, nom="Nuit"), "", MP.MP_EMISSIVE_COLOR)
    avancer(m)
    return terminer(m)


def matieres(g):
    """Une matière par nom de partie, pour habillage.faire."""
    r = {"Marquage": marquage(g), "Bordure": bordure(g)}
    seuil = f"const float PORTEE = {PORTEE}.0;\n"
    distance = lambda m: (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, -150), "")
    m = calque("M_Caniveau")
    e, _ = commun(m)
    p, uv = {"P": e["P"]}, {"Uv": e["Uv"]}
    k = hlsl(m, seuil + CANIVEAU, e | {"Distance": distance(m), "Beton": lire_a(m, "Beton", g["Beton"][0], uv, "return Uv / 0.9;", 200), "Terre": lire_a(m, "Terre", g["Terre"][0], p, "return P.xy / 47.0;", 500),
                                       "Terre2": lire_a(m, "TerreGrande", g["Terre"][0], p, "return P.yx / 190.0;", 800)}, {"Opacite": F1, "Rugosite": F1}, nom="Caniveau")
    r["Caniveau"] = finir(m, k)
    m = calque("M_Reprise")
    e, alpha = commun(m)
    p = {"P": e["P"]}
    k = hlsl(m, seuil + REPRISE, e | {"Alpha": alpha, "Distance": distance(m), "Grain": lire_a(m, "Grain", g["Goudron"][0], p, "return P.yx / 170.0;", 200),
                                      "Tache": lire_a(m, "Tache", g["Terre"][0], p, "return P.xy / 110.0;", 500)}, {"Opacite": F1, "Rugosite": F1}, nom="Reprise")
    r["Reprise"] = finir(m, k)
    m = calque("M_Tache")
    e, alpha = commun(m)
    s, d = PRODUITS / "unreal" / "sol", f"{DOSSIER}/Sol"
    k = hlsl(m, seuil + TACHE, {"Sommet": e["Sommet"], "Alpha": alpha, "Distance": distance(m), "D": (lire_texture(m, "Motifs", e["Uv"], texture(s / "T_Sols_D.png", d), y=200, parametre=False), "RGBA"),
                                "N": (lire_texture(m, "MotifsN", e["Uv"], texture(s / "T_Sols_N.png", d, "detail"), "detail", y=500, parametre=False), "RGBA")}, {"Opacite": F1, "Rugosite": F1, "Normale": F3}, nom="Tache")
    r["Tache"] = finir(m, k, True)
    return r


def modeles(modele, pipe):
    """Touffes d'herbe des pieds de mur : matières de l'étape « vegetation »."""
    f, r = PRODUITS / "modeles" / "sols" / "sols.json", []
    for o in json.loads(f.read_text(encoding="utf-8"))["objets"] if f.exists() else []:
        k = {n.capitalize(): (*v, 1) for n, v in o["couleurs"].items()}
        habits = {"Feuillage": instance("Arbres/MI_sols_F", unreal.load_asset(f"{DOSSIER}/M_Feuillage"), vecteurs={n: k[n] for n in ("Feuille", "Seche")}),
                  "Ecorce": instance("Arbres/MI_sols_E", unreal.load_asset(f"{DOSSIER}/M_Ecorce"), vecteurs={"Ecorce": k["Ecorce"]})}
        s = modele(f.parent / o["fichier"], "Arbres", o["nom"], habits, pipe)
        r += [s] if s else []
    return r
