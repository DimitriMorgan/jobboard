"""Étape « sol » : matières du terrain et des toits. Aucune géométrie n'est touchée."""
import unreal
from commun import COURONNE

from .base import (DOSSIER, F1, F3, LARGE, MP, PILOTE, TRAVAIL_UE, cadre, hlsl, instance, lampes, lire_texture, noeud, refaire_matiere, sortir, terminer,
                   texture)

PAL_SOL = ["#000000", "#d8d3c6", "#c4ad78", "#9db58d", "#86a9bd", "#6685a0", "#b7a7cb"]     # comme TahitiDonnees.cpp
PAL_BATI = ["#000000", "#12907f", "#efa31b", "#d3246c", "#5b57c9"]
GRAIN = {"Goudron": 404, "Beton": 180, "Herbe": 200, "Terre": 130, "Sable": 400, "Tole": 270, "Enduit": 100, "Roche": 5000}     # côté réel, cm


def couleur(h):
    """#rrvvbb -> couleur linéaire"""
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c]


def palette(p, multiple):
    v = ", ".join("float3({:.4f}, {:.4f}, {:.4f})".format(*couleur(c)) for c in p)
    return (f"const float3 Palette[{len(p)}] = {{{v}}};\nfloat3 Origine = Palette[clamp(int(round(Code * 255.0 / {multiple}.0)), 0, {len(p) - 1})];\n")


def communs(m, mpc):
    """Position, provenance et normale, utiles à toutes les matières exactes."""
    pos = noeud(m, unreal.MaterialExpressionWorldPosition, -2200, 0)
    return {"P": (pos, ""), "Coin": (noeud(m, unreal.MaterialExpressionVectorParameter, -2200, 150, parameter_name="Coin"), ""),
            "Taille": (noeud(m, unreal.MaterialExpressionVectorParameter, -2200, 350, parameter_name="Taille",
                             default_value=unreal.LinearColor(1, 1, 1, 1)), ""),
            "Sommet": (noeud(m, unreal.MaterialExpressionVertexColor, -2200, 600), "R"),
            "Teinte": (noeud(m, unreal.MaterialExpressionVertexColor, -2200, 750), "G"),
            "Provenance": (noeud(m, unreal.MaterialExpressionCollectionParameter, -2200, 900, collection=mpc, parameter_name="Provenance"), ""),
            "NM": (noeud(m, unreal.MaterialExpressionVertexNormalWS, -2200, 1050), "")}


def uv_carte(m, c):
    return hlsl(m, "return (P.xy - Coin.xy) / Taille.xy;", {k: c[k] for k in ("P", "Coin", "Taille")}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2,
                x=-1700, nom="UV carte")


def uv_grain(m, c, cm, y):
    return hlsl(m, f"return P.xy / {cm:.1f};", {"P": c["P"]}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2, x=-1700, y=y, nom=f"UV {cm}")


def grains():
    d = f"{DOSSIER}/Matieres"
    r = {}
    for nom in GRAIN:
        r[nom] = (texture(TRAVAIL_UE / "matieres" / f"T_{nom}_D.png", d, "detail"), texture(TRAVAIL_UE / "matieres" / f"T_{nom}_N.png", d, "normale"))
    return r


SOL = """
// Villes voisines : image à 4 m au lieu de 16, fondue sur ses bords
float2 Marge = saturate(min(UvC, 1.0 - UvC) * 14.0);
Couleur = lerp(Couleur, Voisines, Marge.x * Marge.y * (1.0 - Ville));
// Masques : distance au bord de chaussée, herbe, marquage
float Bord = (Masques.r - 0.5) * 16.0 * Ville;
float Rue = smoothstep(-0.10, 0.10, Bord) * Ville;
float Loin = saturate((Distance - 4000.0) / 26000.0);           // le grain s'efface, la répétition ne se voit pas
float Clarte = dot(Couleur, float3(0.3, 0.6, 0.1));
float Herbe = Masques.g * (1.0 - Rue) * Ville + (1.0 - Ville) * 0.0;
float Mineral = saturate((Clarte - 0.075) / 0.05) * (1.0 - Herbe) * (1.0 - Rue);
float Terre = saturate(1.0 - Rue - Herbe - Mineral);
float Raide = saturate((0.80 - NM.z) / 0.15);

float4 G = Goudron * Rue + Beton * Mineral + HerbeD * Herbe + TerreD * Terre;
float3 N = NGoudron * Rue * 0.7 + NBeton * Mineral * 0.7 + NHerbe * Herbe * 1.1 + NTerre * Terre;
G = lerp(G, Roche, Raide * (1.0 - Rue));
N = lerp(N, NRoche, Raide * (1.0 - Rue));

float3 C = Couleur * lerp(G.rgb * 2.0, 1.0, Loin);
// L'usure sombre du caniveau, puis la bordure de béton, larges de 20 cm
C *= lerp(1.0, 0.72, smoothstep(-0.05, 0.10, Bord) * (1.0 - smoothstep(0.15, 0.55, Bord)) * Ville * (1.0 - Loin * 0.7));
float Bordure = smoothstep(-0.30, -0.24, Bord) * (1.0 - smoothstep(-0.10, -0.04, Bord)) * Ville * (1.0 - Herbe * 0.6);
C = lerp(C, float3(0.21, 0.20, 0.18) * G.r * 2.0, Bordure * 0.75 * (1.0 - Loin));
float Trait = smoothstep(0.35, 0.60, Masques.b) * Rue;
// Le laser voit la peinture par taches de 50 cm : bien de haut, floue à pied. De près, les traits de 78_rues.py la remplacent.
C = lerp(C, float3(0.55, 0.55, 0.52) * lerp(1.0, G.g * 2.0, 0.6), Trait * lerp(0.14, 0.8, smoothstep(6000.0, 25000.0, Distance)));

// Versants lointains : grain et relief de la canopée relevée au laser
float Foret = Versant * saturate((Couleur.g / max(Couleur.r, 0.001) - 1.15) / 0.35) * step(300.0, P.z);
C *= lerp(1.0, CanopeeD * 2.0, Foret);
// Les bandes étroites du satellite exagèrent le vert : ramené à ce que voit un appareil photo. Gris, terres et fond marin ne bougent pas.
C += max(0.0, C.g - C) * float3(0.42, 0.0, 0.0) * step(0.0, P.z);
float2 Pli = lerp(N.xy * (1.0 - Loin), NCanopee.xy * 0.9, Foret);

// Quais et tombants sous l'eau : béton et roche couverts d'algues, jamais du sable
C *= lerp(1.0, float3(0.10, 0.13, 0.12), saturate((0.75 - NM.z) / 0.3) * saturate(-P.z / 60.0));

Lumiere = C * Lampes * Ville * (1.0 - Provenance);
Rugosite = lerp(lerp(G.a, 0.92, Loin), 0.95, Foret);
Reflet = lerp(0.35, 0.22, max(Herbe, Foret));
Normale = normalize(NM + float3(Pli, 0.0) * (1.0 - Provenance));
return lerp(C, Origine, Provenance);
"""


def matiere_sol(mpc, g, sol, pilote, canopee, couronne):
    m = refaire_matiere("M_Sol")
    m.set_editor_property("tangent_space_normal", False)        # normales données dans le repère de la scène
    c = communs(m, mpc)
    uv = uv_carte(m, c)
    e = {k: c[k] for k in ("P", "Provenance", "NM")} | {"Code": c["Sommet"]}
    e["Couleur"] = (lire_texture(m, "Photo", (uv, ""), sol, y=-300), "RGB")
    e["Masques"] = (lire_texture(m, "Masques", (uv, ""), pilote, "masques", y=0), "RGB")
    o, n, l, h, pas = COURONNE
    x = cadre((o, n, l * pas, h * pas))
    u = hlsl(m, "return (P.xy - Coin.xy) / Taille.xy;", {"P": c["P"]} | {n: (noeud(m, unreal.MaterialExpressionConstant4Vector, -2200, 1200 + 150 * i, constant=unreal.LinearColor(*v)), "")
                                                                         for i, (n, v) in enumerate(x.items())}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2, x=-1700, y=1200, nom="UV couronne")
    e["UvC"] = (u, "")
    e["Voisines"] = (lire_texture(m, "Couronne", (u, ""), couronne, y=-600, parametre=False), "RGB")
    for i, (nom, ed, en) in enumerate((("Goudron", "Goudron", "NGoudron"), ("Beton", "Beton", "NBeton"), ("Herbe", "HerbeD", "NHerbe"),
                                       ("Terre", "TerreD", "NTerre"), ("Roche", "Roche", "NRoche"))):
        u = uv_grain(m, c, GRAIN[nom], 300 + 500 * i)
        e[ed] = (lire_texture(m, nom, (u, ""), g[nom][0], "detail", y=300 + 500 * i, parametre=False), "RGBA")
        e[en] = (lire_texture(m, nom + "N", (u, ""), g[nom][1], "normale", y=550 + 500 * i, parametre=False), "RGB")
    u = uv_grain(m, c, 25600, 2900)
    e["CanopeeD"] = (lire_texture(m, "Canopee", (u, ""), canopee[0], "detail", y=2900, parametre=False), "RGB")
    e["NCanopee"] = (lire_texture(m, "CanopeeN", (u, ""), canopee[1], "normale", y=3150, parametre=False), "RGB")
    e["Distance"] = (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 3400), "")
    e["Ville"] = (noeud(m, unreal.MaterialExpressionScalarParameter, -1200, 3500, parameter_name="Ville", default_value=1.0), "")
    e["Versant"] = (noeud(m, unreal.MaterialExpressionScalarParameter, -1200, 3600, parameter_name="Versant", default_value=0.0), "")
    e["Lampes"] = lampes(m)
    k = hlsl(m, palette(PAL_SOL, 40) + SOL, e, {"Rugosite": F1, "Reflet": F1, "Normale": F3, "Lumiere": F3}, nom="Sol")
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(k, "return", MP.MP_BASE_COLOR)
    for s, p in (("Rugosite", MP.MP_ROUGHNESS), ("Reflet", MP.MP_SPECULAR), ("Normale", MP.MP_NORMAL)):
        sortir(k, s, p)
    return terminer(m)


TOIT = """
// Tôle ondulée dans le sens de la pente, seulement sur les toits inclinés ; dalle ou étanchéité sur les plats
float Pente = saturate((0.995 - NM.z) / 0.02);
float Loin = saturate((Distance - 3000.0) / 17000.0);
float2 Axe = normalize(NM.xy + float2(1e-5, 0.0));              // la plus grande pente, vue de dessus
float Travers = dot(P.xy, float2(-Axe.y, Axe.x)) / 7.6;         // une onde tous les 7,6 cm
float Onde = sin(Travers * 6.2831853);
float3 Cote = float3(-Axe.y, Axe.x, 0.0);
float Fin = saturate(1.0 - fwidth(Travers) * 1.6);              // sous un pixel, l'onde disparaît au lieu de scintiller
float3 G = lerp(BetonD.rgb, TerreD.ggg * 0.4 + 0.3, Pente) * 2.0;
float3 C = Couleur * lerp(1.0, lerp(1.0, G, 0.55), 1.0 - Loin) * (1.0 + 0.10 * Onde * Pente * Fin);
Rugosite = lerp(0.88, lerp(0.42, 0.62, TerreD.r), Pente);
Reflet = lerp(0.3, 0.55, Pente);
Normale = normalize(NM + Cote * cos(Travers * 6.2831853) * 0.45 * Pente * Fin * (1.0 - Provenance));
return lerp(C, Origine, Provenance);
"""


def matiere_toit(mpc, g, toits):
    m = refaire_matiere("M_Toit")
    m.set_editor_property("tangent_space_normal", False)
    c = communs(m, mpc)
    uv = uv_carte(m, c)
    e = {k: c[k] for k in ("P", "Provenance", "NM")} | {"Code": c["Sommet"]}
    e["Couleur"] = (lire_texture(m, "Photo", (uv, ""), toits, y=0), "RGB")
    e["BetonD"] = (lire_texture(m, "Beton", (uv_grain(m, c, 330, 300), ""), g["Beton"][0], "detail", y=300, parametre=False), "RGBA")
    e["TerreD"] = (lire_texture(m, "Usure", (uv_grain(m, c, 410, 600), ""), g["Enduit"][0], "detail", y=600, parametre=False), "RGBA")
    e["Distance"] = (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 900), "")
    k = hlsl(m, palette(PAL_BATI, 60) + TOIT, e, {"Rugosite": F1, "Reflet": F1, "Normale": F3}, nom="Toit")
    sortir(k, "return", MP.MP_BASE_COLOR)
    for s, p in (("Rugosite", MP.MP_ROUGHNESS), ("Reflet", MP.MP_SPECULAR), ("Normale", MP.MP_NORMAL)):
        sortir(k, s, p)
    return terminer(m)


def faire():
    mpc = unreal.load_asset(f"{DOSSIER}/MPC_Tahiti")
    d = f"{DOSSIER}/Sol"
    s = TRAVAIL_UE / "sol"
    couleur_sol, masques, toits = (texture(s / f"{n}.png", d, k) for n, k in (("T_Sol_Couleur", "couleur"), ("T_Sol_Masques", "masques"), ("T_Toits", "couleur")))
    canopee = texture(s / "T_Canopee_D.png", d, "detail"), texture(s / "T_Canopee_N.png", d, "normale")
    horizon = texture(s / "T_Horizon_Couleur.png", d)
    couronne = texture(s / "T_Couronne.png", d)
    g = grains()
    sol = matiere_sol(mpc, g, couleur_sol, masques, canopee, couronne)
    toit = matiere_toit(mpc, g, toits)
    instance("MI_Sol_Pilote", sol, {"Photo": couleur_sol, "Masques": masques}, cadre(PILOTE), {"Ville": 1.0, "Versant": 0.0})
    instance("MI_Sol_Horizon", sol, {"Photo": horizon, "Masques": masques}, cadre(LARGE), {"Ville": 0.0, "Versant": 1.0})
    instance("MI_Toit", toit, {"Photo": toits}, cadre(PILOTE))
