"""Étape « habillage » : lignes et bordures des rues, murs (78_rues.py), clôtures et objets génériques posés en série.

Rien ici ne répond au clic ni n'arrête le marcheur, et tout disparaît dans la vue Provenance.
"""
import json

import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F3, MP, collection, dire, eal, enregistrer, hlsl, importer, instance, lampes, lire_texture, mel, noeud, poser, refaire_matiere, relier, sortir, terminer, texture
from . import rue
from .sol import grains, uv_grain

ETIQUETTE = "Habillage"
MODELES = PRODUITS / "modeles"
F2 = unreal.CustomMaterialOutputType.CMOT_FLOAT2

MARQUAGE = """
// La peinture s'en va d'abord sur les gravillons, et par plaques là où passent les roues : l'usure des vues de rue de 2019 et de 2025
float Plaque = smoothstep(0.38, 0.62, Grand.g);
float Use = saturate((G.g - lerp(0.30, 0.50, Plaque)) * 5.0);
Rugosite = 0.72;
float3 C = lerp(float3(0.13, 0.127, 0.123), float3(0.50, 0.50, 0.47), lerp(lerp(0.62, 0.22, Plaque), 1.0, Use)) * lerp(0.80, 1.1, G.r);
Lumiere = C * Lampes;
return C;
"""
MURET = """
float Net = saturate(1.0 - Distance / 9000.0);
float3 C = Sommet * lerp(1.0, Enduit.g * 2.0, 0.6 * Net);
C *= lerp(1.0, saturate(Usure.r * 2.0), 0.55);
C *= lerp(float3(0.55, 0.50, 0.44), 1.0, saturate((Uv.y - 0.22) / 0.45));                   // terre rejaillie par la pluie
Lumiere = C * Lampes * 0.6;
return C;
"""
PEINTURES = """
// Une palette, une plage par famille : clôture, véhicule (M_Vehicule s'en charge), autre, conteneur, bateau, engin
const float3 Tons[29] = {float3(.55, .55, .53), float3(.50, .49, .45), float3(.045, .10, .065), float3(.03, .03, .03), float3(.10, .055, .035), float3(.25, .27, .28), float3(1, 1, 1),
    float3(.045, .11, .24), float3(.045, .11, .24), float3(.03, .16, .30), float3(.26, .055, .025), float3(.26, .055, .025), float3(.18, .035, .02),
    float3(.30, .31, .31), float3(.055, .15, .085), float3(.38, .17, .03), float3(.62, .62, .60), float3(.62, .62, .60), float3(.10, .05, .035),
    float3(.66, .66, .65), float3(.66, .66, .65), float3(.66, .66, .65), float3(.66, .66, .65), float3(.018, .03, .07), float3(.02, .16, .36), float3(.03, .22, .12), float3(.45, .30, .02),
    float3(.45, .30, .02), float3(.02, .12, .30)};
const float2 Plages[6] = {float2(0.0, 5.99), float2(6.0, 0.0), float2(6.0, 0.0), float2(7.0, 11.99), float2(19.0, 7.99), float2(27.0, 1.99)};
float2 Plage = Plages[int(Famille)];
float3 T = Tons[int(Plage.x + floor(Teinte * Plage.y))] * (Famille == 3.0 ? lerp(0.75, 1.1, frac(Teinte * 37.0)) : 1.0);
float3 C = Sommet * lerp(1.0, T, Teinter) * lerp(0.35, 1.0, Creux);
// De jour, le verre d'une lanterne éteinte est blanc sale ; sa couleur n'est que celle de sa lumière. Les feux arrière restent rouges.
C = lerp(C, float3(0.42, 0.41, 0.37), step(0.5, Emission) * step(0.85, Sommet.r) * step(0.45, Sommet.g));
Lumiere = C * Lampes * 0.45;
#if !LUMEN_CARD_CAPTURE                                       // une ampoule éclaire déjà par la carte des lumières : comptée deux fois, elle tachait la rue
float2 Case = floor(Place.xy / 50.0) * float2(7.0, 13.0);
Lumiere += Sommet * Emission * Nuit * (Eteint < 0.5 || abs(fmod(Case.x + Case.y, 3.0)) < 0.5 ? 1.0 : 0.0);       // un hublot sur trois, le même que dans 96_nuit.py
#endif
return C;
"""
CARROSSERIE = """
// Vingt-cinq teintes, aux parts comptées à l'œil sur 181 véhicules des vues de rue libres de 2019 et 2025 : dix blancs, cinq argents, quatre gris, deux noirs, deux bleus, un rouge, un beige.
// w : part de paillettes.
const float4 Tons[25] = {
    float4(.66, .66, .64, 0), float4(.66, .66, .64, 0), float4(.66, .66, .64, 0), float4(.63, .63, .60, 0), float4(.63, .63, .60, 0), float4(.60, .60, .56, 0), float4(.60, .60, .56, 0),
    float4(.67, .67, .66, 0), float4(.67, .67, .66, 0), float4(.60, .59, .54, .3), float4(.40, .41, .42, 1), float4(.42, .43, .43, 1), float4(.36, .37, .38, 1), float4(.45, .45, .44, 1),
    float4(.33, .36, .39, 1), float4(.14, .15, .16, 1), float4(.090, .095, .105, 1), float4(.19, .195, .20, 1), float4(.075, .085, .105, 1), float4(.014, .014, .016, .2), float4(.022, .022, .025, 1),
    float4(.012, .025, .075, 1), float4(.020, .075, .21, .8), float4(.25, .012, .014, .5), float4(.27, .235, .18, 1)};
float4 T = Tons[int(Teinte * 24.99)], H = frac(Teinte * float4(97.31, 571.7, 1813.3, 311.9));      // saleté, soleil, rouille, divers : à chaque voiture son passé
float Fin = log2(Distance * 0.005 + 1.0);
// Une seule lecture : R poussière et boue, V coulures, B rouille, A gouttes séchées. Projetée de côté, ou de dessus là où la tôle est à plat ; 1,6 m par image.
float4 G = Texture2DSampleLevel(Usure, UsureSampler, float2(P.x + P.y, P.y * N.z - P.z) / 160.0 + H.xy, Fin);
float3 Zone = Teinter * (1.0 - Sommet), C;                                                       // cuit dans 77_objets.py : projections, coulures, rouille possible
float Face = dot(N, V), Sale = 0.22 + 0.95 * H.x * H.x, Bas = saturate(1.0 - P.z / 110.0);
Rugueux = Rugosite;
[branch] if (Teinter > 0.5)
{
    float Vieux = saturate(H.y * 3.4 - 2.0);                                                      // quatre vernis sur dix sont ternis, un sur huit est mort
    C = lerp(T.rgb * (1.0 + T.w * (0.75 * Face * Face - 0.40)), 0.30, Vieux * 0.22);              // paillettes : clair de face, sombre de biais
    C *= 1.0 - G.g * (0.15 + Zone.g) * Sale * 0.55;
    Rugueux = lerp(0.07, 0.42, Vieux);
}
else if (Sommet.b > 0.99)                                                                         // plaque : blanche à l'avant, jaune à l'arrière le plus souvent
    C = lerp(P.x < -260.0 * H.y ? float3(0.55, 0.36, 0.025) : float3(0.60, 0.60, 0.58), 0.022,
             Texture2DSampleLevel(Plaques, PlaquesSampler, float2(Sommet.r, (floor(H.z * 32.0) + Sommet.g) / 32.0), Fin).r);
else C = Sommet * (Emission > 0.5 ? 0.5 : 1.0);                                                   // de jour, une ampoule éteinte est grise
float Oxyde = saturate((G.b + Zone.b * 0.55 - 1.02) * 14.0) * step(0.75, H.z);                                 // un vieux pick-up sur quatre
float Boue = max(Oxyde, saturate((Bas * Bas * 0.85 + Zone.r * 1.2 + 0.06 + 0.08 * N.z) * Sale * (G.r * 2.6 - 0.35)) * 0.85);
C = lerp(C, lerp(float3(0.170, 0.138, 0.100), float3(0.130, 0.045, 0.018), Oxyde), Boue) * lerp(0.35, 1.0, Creux);
Rugueux = lerp(Rugueux, 0.85, Boue);
Lumiere = C * Lampes * 0.45;
#if !LUMEN_CARD_CAPTURE
// Feux : 0 éteints (garée), 1 allumés, 2 elle freine. Blanc devant, ampoule et fond du boîtier ; rouge derrière ; le reste, orange, ne s'allume pas.
Lumiere += Sommet * Emission * Nuit * saturate(Feux) * (Sommet.b > 0.1 ? 0.25 + 1.75 * Face * Face : Sommet.g < 0.05 ? (Feux > 1.5 ? 0.40 : 0.10) : 0.0);
#endif
return C;
"""

# Vitre de véhicule. Nanite ne sait pas rendre un verre transparent : l'habitacle est calculé derrière la vitre, dans le repère du véhicule (cm, avant vers +X).
VITRAGE = """
float3 D = normalize(P - Oeil), I = 1.0 / (abs(D) + 1e-4);
float T = 1e6, Haut = Ceinture + 20.0;
float3 C = 0.0;
float Dehors = 0.0;
// La sortie : l'autre vitre, au-dessus de la ceinture
float Cote = (Demi - P.y * sign(D.y)) * I.y, Bout = ((D.x > 0.0 ? Devant - P.x : P.x - Derriere)) * I.x;
T = max(min(Cote, Bout), 1.0);
Dehors = 1.0;
// Pavillon, puis planche de bord et assises
if (D.z > 0.0) { float t = (Toit - P.z) * I.z; if (t < T) { T = t; Dehors = 0.0; C = float3(0.050, 0.048, 0.044); } }
else { float t = max(P.z - Ceinture + 5.0, 1.0) * I.z; if (t < T) { T = t; Dehors = 0.0; float X = P.x + D.x * t; C = X > Avant + 42.0 ? float3(0.022, 0.022, 0.024) : float3(0.007, 0.007, 0.008); } }
// Dossiers et appuie-tête, rang par rang. Une cloison ferme la cabine des fourgons et des camions.
float3 Tissu = frac(Teinte * 13.7) > 0.7 ? float3(0.060, 0.050, 0.038) : float3(0.020, 0.020, 0.022);
[loop] for (int i = 0; i < int(Rangs); i++)
{
    float t = (Avant - Pas * i - P.x) / (abs(D.x) < 1e-4 ? 1e-4 : D.x);
    if (t > 1.0 && t < T)
    {
        float3 Q = P + D * t;
        float2 B = float2(abs(abs(Q.y) - Demi * 0.52), Q.z - Ceinture);
        float Dos = max(B.x - 23.0, B.y - 14.0 + B.x * B.x * 0.012), Tete = length(max(abs(float2(B.x, B.y - 25.0)) - float2(8.0, 5.0), 0.0)) - 4.0;
        if (min(Dos, Tete) < 0.0) { T = t; Dehors = 0.0; C = Tissu * (Tete < 0.0 ? 1.3 : 0.55 + 0.03 * clamp(B.y, 0.0, 15.0)); }
    }
}
if (Cloison > 0.5 && D.x < 0.0) { float t = (P.x - Avant + 22.0) * I.x; if (t < T) { T = t; Dehors = 0.0; C = float3(0.030, 0.031, 0.032); } }
// Quelqu'un au volant des voitures qui roulent, et un passager une fois sur trois : des volumes simples, sans visage
[branch] if (Conducteur > 0.5)
{
    float3 Peau = lerp(float3(0.085, 0.050, 0.032), float3(0.034, 0.019, 0.012), frac(Teinte * 29.1));
    float3 Habit = 0.015 + 0.11 * frac(Teinte * float3(173.1, 239.7, 311.3)) * frac(Teinte * 57.3);
    int Corps = frac(Teinte * 41.3) < 0.35 ? 6 : 4;
    [loop] for (int j = 0; j < Corps; j++)
    {
        int k = j % 4;                                                                 // tête, buste, puis les deux bras du conducteur
        float Place = Demi * (j < 4 ? -0.52 : 0.52);
        float3 M = float3(Avant + 13.0, Place, Ceinture + 28.0), R = float3(9.5, 7.8, 12.0);
        if (k == 1) { M = float3(Avant + 13.0, Place, Ceinture - 12.0); R = float3(12.0, 21.0, 30.0); }
        if (k > 1) { M = float3(Avant + 27.0, Place + (k == 2 ? -19.0 : 19.0), Ceinture + 1.0); R = float3(21.0, 4.8, 5.5); }
        float3 A = (P - M) / R, B = D / R;
        float Aa = dot(B, B), Ab = dot(A, B), Delta = Ab * Ab - Aa * (dot(A, A) - 1.0);
        if (Delta > 0.0)
        {
            float t = (-Ab - sqrt(Delta)) / Aa;
            if (t > 1.0 && t < T)
            {
                float3 S = A + B * t, N = normalize(S / R);
                T = t; Dehors = 0.0;
                float3 Q = k == 0 ? (S.z > (S.x > 0.15 ? 0.45 : -0.55) ? Habit * 0.10 + 0.006 : Peau) : k == 1 ? (S.z > 0.93 ? Peau : Habit) : (S.x < -0.1 ? Habit : Peau);
                C = Q * (0.50 + 0.30 * N.z + 0.35 * saturate(N.x) + 0.20 * abs(N.y));
            }
        }
    }
}
// Volant
if (D.x != 0.0) { float t = (Avant + 45.0 - P.x) / D.x; if (t > 1.0 && t < T) { float3 Q = P + D * t; if (abs(length(float2(Q.y + Demi * 0.52, (Q.z - Ceinture + 4.0) * 1.15)) - 17.0) < 1.5) { Dehors = 0.0; C = 0.012; } } }
// À travers deux vitres teintées : le ciel, ou la rue
float Bas = smoothstep(0.02, -0.06, D.z);
C = lerp(C, float3(0.055, 0.053, 0.050) * Bas, Dehors);
// Dessus, la vitre elle-même : gouttes séchées et poussière, sauf là où passent les deux balais ; vitres arrière teintées sur une voiture sur trois
float2 H = frac(Teinte * float2(97.31, 571.7));
float4 G = Texture2DSampleLevel(Usure, UsureSampler, float2(P.x + P.y, -P.z) / 160.0 + H, log2(Distance * 0.005 + 1.0));
float Balai = saturate((50.0 - length(float2(abs(P.y + Demi * 0.26) - Demi * 0.36, P.z - Ceinture + 2.0))) * 0.3) * saturate((Demi - 9.0 - abs(P.y)) * 0.12) * step(Avant + 14.0, P.x);
float Voile = saturate((0.22 + 0.95 * H.x * H.x) * (0.04 + saturate(0.45 - (P.z - Ceinture) * 0.025) + G.a * 0.30) * (0.4 + G.r) * (1.0 - 0.85 * Balai));
Lumiere = Ciel * Dehors * (1.0 - Bas) * (H.y > 0.67 && P.x < Avant - 6.0 ? 0.14 : 0.42) * (1.0 - Voile) + C * Lampes * 0.3;
Rugueux = 0.03 + 0.5 * Voile;
return lerp(C, float3(0.19, 0.17, 0.145), Voile * 0.55);
"""
# Ligne de ceinture, plafond, dossier avant, pas et nombre de rangs, demi-largeur, bout avant et arrière de l'habitacle (cm), cloison : lus sur les profils de 77_objets.py
HABITACLES = {"citadine": (99, 144, -12, 86, 2, 66, 85, -180, 0), "berline": (97, 141, -5, 92, 2, 70, 95, -170, 0), "suv": (113, 163, 0, 96, 2, 72, 100, -205, 0),
              "pickup": (121, 178, 12, 74, 2, 74, 105, -95, 0), "fourgon": (128, 215, 62, 90, 1, 86, 195, -258, 1), "camion": (148, 240, 248, 90, 1, 105, 365, 205, 1),
              "bus": (120, 285, 430, 82, 11, 115, 560, -565, 0), "suv_petit": (110, 154, -5, 88, 2, 70, 92, -178, 0), "pickup_recent": (126, 179, 10, 76, 2, 76, 108, -102, 0),
              "fourgonnette": (110, 174, 18, 88, 1, 77, 142, -214, 1)}


def repere_vehicule(m, x=-900, y=0):
    """Position dans le repère de l'instance (cm, avant +X, droite +Y, haut +Z)."""
    q = unreal.MaterialPositionTransformSource
    k = noeud(m, unreal.MaterialExpressionTransformPosition, x, y, transform_source_type=q.TRANSFORMPOSSOURCE_WORLD, transform_type=q.TRANSFORMPOSSOURCE_INSTANCE)
    relier(noeud(m, unreal.MaterialExpressionWorldPosition, x - 300, y), "", k, "")
    return k, ""


def image_vehicule(m, nom, y):
    """Image fabriquée par 77_objets.py : salissures ou plaques."""
    return noeud(m, unreal.MaterialExpressionTextureObject, -1200, y, texture=texture(MODELES / "objets" / f"T_{nom}.png", f"{DOSSIER}/Objets", "detail"),
                 sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR), ""


def matiere_vitrage(mpc):
    m = refaire_matiere("M_Vitrage")
    local = {}
    for nom, e, y in (("P", unreal.MaterialExpressionWorldPosition, 0), ("Oeil", unreal.MaterialExpressionCameraPositionWS, 150)):
        local[nom] = noeud(m, unreal.MaterialExpressionTransformPosition, -900, y, transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD,
                           transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_INSTANCE)
        relier(noeud(m, e, -1200, y), "", local[nom], "")
    ciel = noeud(m, unreal.MaterialExpressionSkyLightEnvMapSample, -900, 300)
    relier(hlsl(m, "return -V;", {"V": (noeud(m, unreal.MaterialExpressionCameraVectorWS, -1500, 300), "")}, x=-1200, y=300, nom="Regard"), "", ciel, "Direction")
    relier(noeud(m, unreal.MaterialExpressionConstant, -1200, 420, r=.25), "", ciel, "Roughness")
    noms = ("Ceinture", "Toit", "Avant", "Pas", "Rangs", "Demi", "Devant", "Derriere", "Cloison", "Conducteur")
    e = {n: (noeud(m, unreal.MaterialExpressionScalarParameter, -1200, 500 + 60 * i, parameter_name=n, default_value=v), "") for i, (n, v) in enumerate(zip(noms, (*HABITACLES["citadine"], 0)))}
    k = hlsl(m, VITRAGE, e | {n: (x, "") for n, x in local.items()} | {"Ciel": (ciel, ""), "Lampes": lampes(m), "Usure": image_vehicule(m, "Salissures", 1250),
             "Distance": (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 1400), ""),
             "Teinte": (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1200, 1100, const_default_value=.05), "")}, {"Lumiere": F3, "Rugueux": F1}, nom="Habitacle")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(k, "Rugueux", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, 0, 0, r=1.), "", MP.MP_SPECULAR)          # deux faces de verre : 8 % de reflet de face
    for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
        mel.set_material_usage(m, u)
    terminer(m)
    for v, x in HABITACLES.items():                                                    # les mêmes, avec quelqu'un au volant : vie.py les donne aux voitures qui roulent
        instance(f"Objets/MI_conduite_{v}", m, nombres=dict(zip(noms, map(float, (*x, 1)))))
    return {v: instance(f"Objets/MI_vitre_{v}", m, nombres=dict(zip(noms, map(float, x)))) for v, x in HABITACLES.items()}


def matiere_marquage(g):
    m = refaire_matiere("M_Marquage")
    pos = noeud(m, unreal.MaterialExpressionWorldPosition, -2200, 0)
    u = uv_grain(m, {"P": (pos, "")}, 90, 200)
    grand = uv_grain(m, {"P": (pos, "")}, 530, 500)
    k = hlsl(m, MARQUAGE, {"Grand": (lire_texture(m, "GoudronGrand", (grand, ""), g["Goudron"][0], "detail", y=500, parametre=False), "RGBA"), "G": (lire_texture(m, "Goudron", (u, ""), g["Goudron"][0], "detail", y=200, parametre=False), "RGBA"), "Lampes": lampes(m)}, {"Rugosite": F1, "Lumiere": F3}, nom="Peinture")
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Rugosite", MP.MP_ROUGHNESS)
    # Le trait avance vers l'œil sans bouger à l'image : le terrain, simplifié de loin, passerait sinon par-dessus
    v = hlsl(m, "float3 V = Cam - P; float L = length(V); return V / max(L, 1.0) * min(L * 0.0022, L * 0.5);",
             {"P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1200, 600,
                          world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS), ""),
              "Cam": (noeud(m, unreal.MaterialExpressionCameraPositionWS, -1200, 700), "")}, y=600, nom="Devant")
    sortir(v, "", MP.MP_WORLD_POSITION_OFFSET)
    return terminer(m)


PISCINE = """
float2 A = Texture2DSample(Vent, VentSampler, P.xy / 420.0 + float2(0.05, 0.03) * Temps).xy + Texture2DSample(Vent, VentSampler, P.yx / 270.0 - float2(0.04, 0.05) * Temps).xy - 1.0;
Normale = normalize(float3(A * 0.10, 1.0));
return float3(0.045, 0.30, 0.36);
"""


def matiere_piscine():
    """Bassin clair vu à travers 1,5 m d'eau, réduit à sa couleur : trop petit pour simuler l'eau."""
    m = refaire_matiere("M_Piscine")
    m.set_editor_property("tangent_space_normal", False)
    vent = noeud(m, unreal.MaterialExpressionTextureObject, -1200, 0, texture=unreal.load_asset(f"{DOSSIER}/Mer/T_Vagues_Vent"),
                 sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    k = hlsl(m, PISCINE, {"Vent": (vent, ""), "P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1200, 200), ""),
                          "Temps": (noeud(m, unreal.MaterialExpressionTime, -1200, 300), "")}, {"Normale": F3}, nom="Piscine")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Normale", MP.MP_NORMAL)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.06), "", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 380, r=.255), "", MP.MP_SPECULAR)
    mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_NANITE)
    return terminer(m)


ENSEIGNE = """
// La nuit, une enseigne sur deux environ est éclairée de l'intérieur : alpha du sommet
float3 C = Sommet * lerp(0.86, 1.0, Usure.r);
Lumiere = C * Lampes * 0.6 + Sommet * Allume * Nuit * 2.2;
return C;
"""


def matiere_enseigne(mpc, g):
    m = refaire_matiere("M_Enseigne")
    s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, 600)
    w = hlsl(m, "return float2(Uv.x / 2.1, Uv.y / 3.0);", {"Uv": (noeud(m, unreal.MaterialExpressionTextureCoordinate, -2200, 0), "")}, rend=F2, x=-1700, y=300, nom="UV usure")
    k = hlsl(m, ENSEIGNE, {"Sommet": (s, ""), "Allume": (s, "A"), "Lampes": lampes(m), "Usure": (lire_texture(m, "Usure", (w, ""), g["Beton"][0], "detail", y=300, parametre=False), "RGBA"),
                           "Nuit": (noeud(m, unreal.MaterialExpressionCollectionParameter, -1200, 1000, collection=mpc, parameter_name="Nuit"), "")}, {"Lumiere": F3}, nom="Enseigne")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.45), "", MP.MP_ROUGHNESS)
    mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_NANITE)
    return terminer(m)


def matiere_mur(nom, g):
    m = refaire_matiere(nom)
    uv = (noeud(m, unreal.MaterialExpressionTextureCoordinate, -2200, 0), "")
    u = hlsl(m, "return Uv / 1.4;", {"Uv": uv}, rend=F2, x=-1700, y=0, nom="UV enduit")
    w = hlsl(m, "return float2(Uv.x / 4.3, Uv.y / 9.0);", {"Uv": uv}, rend=F2, x=-1700, y=300, nom="UV coulures")
    k = hlsl(m, MURET, {"Uv": uv, "Sommet": (noeud(m, unreal.MaterialExpressionVertexColor, -1200, 600), ""),
                        "Distance": (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 750), ""),
                        "Enduit": (lire_texture(m, "Enduit", (u, ""), g["Enduit"][0], "detail", y=0, parametre=False), "RGBA"),
                        "Lampes": lampes(m),
                        "Usure": (lire_texture(m, "Usure", (w, ""), g["Beton"][0], "detail", y=300, parametre=False), "RGBA")}, {"Lumiere": F3}, nom="Mur")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.9), "", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 380, r=.3), "", MP.MP_SPECULAR)
    for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):         # répétée : la terre au pied des arbres (76c_pieds.py)
        mel.set_material_usage(m, u)
    return terminer(m)


BATI = """
// Seize teintes : linge (0 à 11), plastique vert (12), réserve. L'alpha du sommet dit quelle part de la couleur vient de l'instance.
const float3 Tons[16] = {float3(1, 1, 1), float3(.92, .86, .72), float3(.42, .60, .82), float3(.10, .16, .34), float3(.55, .05, .04), float3(.90, .62, .10), float3(.10, .34, .16), float3(.86, .40, .48),
    float3(.08, .42, .46), float3(.88, .34, .08), float3(.36, .36, .38), float3(.05, .05, .055), float3(.05, .22, .12), float3(1, 1, 1), float3(1, 1, 1), float3(1, 1, 1)};
float3 C = Sommet * lerp(1.0, Tons[int(Teinte * 15.999)], Part);
// Pluie et poussière : la même image que les murs, projetée de côté
float4 G = Texture2DSampleLevel(Sale, SaleSampler, float2(P.x + P.y, -P.z) / 230.0, log2(Distance * 0.004 + 1.0));
C *= 1.0 - 0.30 * smoothstep(0.55, 1.0, G.r) - 0.22 * smoothstep(0.60, 1.0, G.g);
Lumiere = C * Lampes * 0.45;
return C;
"""
TAG = """
// r du sommet : 0 tags et affichettes, 1 fresques ; g : usure. La peinture part par plaques.
float4 T = Sommet.r > 0.5 ? Fresque : Lettres;
float3 C = T.rgb * lerp(0.92, 0.78, Sommet.g) + 0.035 * Sommet.g;
Masque = T.a - 0.9 * smoothstep(0.985 - 0.55 * Sommet.g, 1.0, 0.6 * Sale.a + 0.4 * Sale.g);
Lumiere = C * Lampes * 0.6;
return C;
"""


def matiere_bati(g):
    """Linge, plantes, stores, coffrets (93_bati.py) : une seule matière, dans les séries comme dans les tuiles."""
    m = refaire_matiere("M_Bati_Objet")
    s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, 0)
    sale = texture(PRODUITS / "unreal" / "matieres" / "T_Bati_Salete.png", f"{DOSSIER}/Matieres", "detail")
    k = hlsl(m, BATI, {"Sommet": (s, ""), "Part": (s, "A"), "Teinte": (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1200, 150, const_default_value=.01), ""), "Lampes": lampes(m),
                       "P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1200, 300), ""), "Distance": (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 450), ""),
                       "Sale": (noeud(m, unreal.MaterialExpressionTextureObject, -1200, 600, texture=sale, sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR), "")}, {"Lumiere": F3}, nom="Bâti")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.72), "", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 380, r=.35), "", MP.MP_SPECULAR)
    for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
        mel.set_material_usage(m, u)
    return terminer(m)


def matiere_tag():
    """Tags, fresques et affichettes : une image découpée, plaquée à 8 mm du mur."""
    m = refaire_matiere("M_Tag")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    d, uv = PRODUITS / "unreal" / "matieres", (noeud(m, unreal.MaterialExpressionTextureCoordinate, -2200, 0), "")
    lit = lambda nom, genre, q, y: (lire_texture(m, nom, q, texture(d / f"T_Bati_{nom}.png", f"{DOSSIER}/Matieres", genre), genre, y=y, parametre=False), "RGBA")
    w = hlsl(m, "return float2(P.x + P.y, -P.z) / 310.0;", {"P": (noeud(m, unreal.MaterialExpressionWorldPosition, -2200, 700), "")}, rend=F2, x=-1700, y=700, nom="UV usure")
    k = hlsl(m, TAG, {"Sommet": (noeud(m, unreal.MaterialExpressionVertexColor, -1200, 1000), ""), "Lampes": lampes(m), "Lettres": lit("Tags", "couleur", uv, 0), "Fresque": lit("Fresques", "couleur", uv, 300),
                      "Sale": lit("Salete", "detail", (w, ""), 700)}, {"Lumiere": F3, "Masque": F1}, nom="Tag")
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(k, "Masque", MP.MP_OPACITY_MASK)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.7), "", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 380, r=.3), "", MP.MP_SPECULAR)
    return terminer(m)


def matiere_ombre(mpc):
    """L'ombre sous une voiture, la nuit : la lumière de la rue vient d'une carte, qui ne sait pas qu'une voiture est là. Un voile noir ; rien de jour."""
    m = refaire_matiere("M_Ombre")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    k = hlsl(m, "float2 Q = abs(Uv * 2.0 - 1.0); return 0.80 * saturate(Nuit) * (1.0 - smoothstep(0.62, 1.0, Q.x)) * (1.0 - smoothstep(0.50, 1.0, Q.y));",
             {"Uv": (noeud(m, unreal.MaterialExpressionTextureCoordinate, -1200, 0), ""), "Nuit": (noeud(m, unreal.MaterialExpressionCollectionParameter, -1200, 150, collection=mpc, parameter_name="Nuit"), "")},
             rend=F1, nom="Ombre")
    sortir(k, "", MP.MP_OPACITY)
    v = hlsl(m, "float3 V = Cam - P; float L = length(V); return V / max(L, 1.0) * min(L * 0.0030, L * 0.5);",
             {"P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1200, 600, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS), ""),
              "Cam": (noeud(m, unreal.MaterialExpressionCameraPositionWS, -1200, 700), "")}, y=600, nom="Devant")
    sortir(v, "", MP.MP_WORLD_POSITION_OFFSET)
    mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
    return terminer(m)


def matieres_objets(mpc):
    """M_Objet et M_Vehicule, un réglage par emplacement : peinture, verre, sombre, métal, clair, lampe.
    Les véhicules ont leur matière à part : salissures et plaques ne coûtent rien aux autres objets."""
    F, V = ("cloture", "autre", "conteneur", "bateau", "engin"), ("vehicule",)
    r = {}
    for matiere, code, familles in (("M_Objet", PEINTURES, F), ("M_Vehicule", CARROSSERIE, V)):
        auto = familles is V
        m = refaire_matiere(matiere)
        s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, 0)
        p = {n: (noeud(m, unreal.MaterialExpressionScalarParameter, -1200, 300 + 100 * i, parameter_name=n, default_value=v), "")
             for i, (n, v) in enumerate({"Famille": 0., "Teinter": 0., "Emission": 0., "Metal": 0., "Rugosite": .5, "Reflet": .5, "Eteint": 0.}.items()) if n not in ("Famille", "Eteint") or not auto}
        e = {"Sommet": (s, ""), "Creux": (s, "A"), "Teinte": (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1200, 150, const_default_value=.05), ""),
             "Nuit": (noeud(m, unreal.MaterialExpressionCollectionParameter, -1200, 1000, collection=mpc, parameter_name="Nuit"), ""), "Lampes": lampes(m),
             **{n: p[n] for n in (("Rugosite",) if auto else ("Famille", "Eteint")) + ("Teinter", "Emission")}}
        e |= {"Feux": (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1200, 230, const_default_value=0., data_index=1), "")} if auto else \
             {"Place": (noeud(m, unreal.MaterialExpressionObjectPositionWS, -1200, 230), "")}
        if auto:
            e |= {"P": repere_vehicule(m, -1200, 1200), "N": (noeud(m, unreal.MaterialExpressionVertexNormalWS, -1200, 1350), ""),
                  "V": (noeud(m, unreal.MaterialExpressionCameraVectorWS, -1200, 1450), ""), "Distance": (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 1550), ""),
                  "Usure": image_vehicule(m, "Salissures", 1650), "Plaques": image_vehicule(m, "Plaques", 1900)}
        k = hlsl(m, code, e, {"Lumiere": F3} | ({"Rugueux": F1} if auto else {}), nom="Objet")
        sortir(k, "return", MP.MP_BASE_COLOR)
        sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
        for n, q in (("Metal", MP.MP_METALLIC), ("Rugosite", MP.MP_ROUGHNESS), ("Reflet", MP.MP_SPECULAR)):
            sortir(*((k, "Rugueux") if auto and n == "Rugosite" else p[n]), q)
        for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
            mel.set_material_usage(m, u)
        terminer(m)
        for famille in familles:
            for nom, v in {"Peinture": {"Teinter": 1.}, "Verre": {"Rugosite": .06, "Reflet": .6}, "Sombre": {"Rugosite": .8, "Reflet": .3},
                           "Metal": {"Metal": .75, "Rugosite": .30 if auto else .42}, "Clair": {"Rugosite": .30 if auto else .5}, "Lampe": {"Rugosite": .10 if auto else .2, "Emission": 90. if auto else 60.}}.items():
                rang = {} if auto else {"Famille": {"cloture": 0., "autre": 2., "conteneur": 3., "bateau": 4., "engin": 5.}[famille]}
                r[famille, nom] = instance(f"Objets/MI_{famille}_{nom}", m, nombres=rang | v)
        if not auto:
            r["bati", "Lampe"] = instance("Objets/MI_bati_Lampe", m, nombres={"Famille": 2., "Rugosite": .2, "Emission": 14., "Eteint": 1.})
    return r


def modele(source, dossier, nom, habits, pipe, grossir=True):
    """Un modèle à poser en série. L'import nomme le maillage d'après le fichier ; on le range sous le nom attendu par l'application."""
    chemin = f"{DOSSIER}/{dossier}/SM_{nom}"
    q = source.stat()
    marque = f"{q.st_size} {q.st_mtime_ns} v1" + ("" if grossir else " sans grossir")
    if not (eal.does_asset_exist(chemin) and eal.get_metadata_tag(unreal.load_asset(chemin), "Source") == marque):
        importer(source, f"{DOSSIER}/{dossier}", pipe)
        s = unreal.load_asset(f"{DOSSIER}/{dossier}/{nom}")
        assert isinstance(s, unreal.StaticMesh), f"maillage absent : {nom}"
        if eal.does_asset_exist(chemin):
            eal.delete_asset(chemin)
        assert eal.rename_asset(s.get_path_name(), chemin), f"renommage refusé : {nom}"
        s = unreal.load_asset(chemin)
        for i, x in enumerate(s.static_materials):
            s.set_material(i, habits[str(x.material_slot_name)])
        nanite(s, .05, grossir=grossir)
        eal.set_metadata_tag(s, "Source", marque)
        return s
    s = unreal.load_asset(chemin)
    if [x.material_interface for x in s.static_materials] != [habits[str(x.material_slot_name)] for x in s.static_materials]:
        for i, x in enumerate(s.static_materials):
            s.set_material(i, habits[str(x.material_slot_name)])
        return s
    return None


def nanite(s, secours, actif=True, grossir=True):
    """secours : part des triangles gardée dans le maillage de repli, qui sert aux reflets. grossir : de loin, ce qui reste s'élargit pour garder la même surface."""
    unreal.load_module("StaticMeshEditor")
    e = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    n = e.get_nanite_settings(s)
    n.enabled = actif
    if actif:
        n.shape_preservation = unreal.NaniteShapePreservation.PRESERVE_AREA if grossir else unreal.NaniteShapePreservation.NONE
        n.fallback_target = unreal.NaniteFallbackTarget.PERCENT_TRIANGLES
        n.fallback_percent_triangles = secours
    e.set_nanite_settings(s, n, apply_changes=False)
    c = e.get_lod_build_settings(s, 0)
    c.distance_field_resolution_scale = 0
    e.set_lod_build_settings(s, 0, c)


def faire(acteurs, pipe):
    g = grains()
    mpc = collection()
    habits = {"Marquage": matiere_marquage(g), "Bordure": matiere_mur("M_Muret", g)}
    habits |= {"Muret": habits["Bordure"], "Monument": habits["Bordure"], "Piscine": matiere_piscine(), "Mur": unreal.load_asset(f"{DOSSIER}/M_Mur"), "Toit": unreal.load_asset(f"{DOSSIER}/MI_Toit")}
    habits["Enseigne"] = matiere_enseigne(mpc, g)
    objets, vitrages = matieres_objets(mpc), matiere_vitrage(mpc)
    habits["Vitre"] = objets["autre", "Verre"]
    habits["Sol"] = unreal.load_asset(f"{DOSSIER}/MI_Sol_Pilote")
    habits |= {"Bati": matiere_bati(g), "Tag": matiere_tag(), "Lampe": objets["bati", "Lampe"]}
    d = f"{DOSSIER}/Habillage"
    faits = []
    for genre in ("rues", "murs", "monuments", "voisins", "auvents", "volumes", "enseignes", "cables", "toitures", "avaloirs", "ponts", "bati", "tags"):
        for t in json.loads((PRODUITS / "gltf" / f"habillage_{genre}.json").read_text(encoding="utf-8"))["tuiles"]:
            f = PRODUITS / "gltf" / t["fichier"]
            chemin, marque = f"{d}/{f.stem}", f"{f.stat().st_size} {f.stat().st_mtime_ns} v{2 if genre == 'cables' else 1}"
            s = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else None
            if not s or eal.get_metadata_tag(s, "Source") != marque:
                importer(f, d, pipe)
                s = unreal.load_asset(chemin)
                assert isinstance(s, unreal.StaticMesh), f"{f.stem} : maillage absent"
                for i, x in enumerate(s.static_materials):
                    s.set_material(i, habits[str(x.material_slot_name)])
                if genre == "ponts":                    # on marche dessus
                    s.get_editor_property("body_setup").set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
                # Les traits se décalent vers l'œil, et Nanite réduit de loin un câble à de grandes toiles noires : tous deux restent hors de Nanite
                nanite(s, .2, genre not in ("rues", "cables", "tags"))
                eal.set_metadata_tag(s, "Source", marque)
                faits.append(s)
            a = poser(acteurs, s, f.stem, unreal.Vector(*t["position_unreal_cm"]), ETIQUETTE)
            # Un monument, un bloc de toiture, un pont sont mesurés : ils restent visibles dans la vue de provenance. TahitiModeJeu lit l'étiquette Sol
            a.set_editor_property("tags", {"monuments": [], "toitures": [], "ponts": ["Sol"]}.get(genre, [ETIQUETTE]) + ["etape_habillage"])
            c = a.static_mesh_component
            if genre != "ponts":
                c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            if genre == "rues":
                c.set_editor_property("cast_shadow", False)
                c.set_cull_distance(110000)
            if genre in ("cables", "tags"):
                c.set_cull_distance(80000)
            if genre == "tags":
                c.set_editor_property("cast_shadow", False)
    for nom in ("grillage", "barreaux", "tole", "rocher_a", "rocher_b", "rocher_c"):
        s = modele(MODELES / "clotures" / f"{nom}.glb", "clotures", nom, {k: v for (fam, k), v in objets.items() if fam == "cloture"}, pipe)
        faits += [s] if s else []
    f = MODELES / "bati" / "bati.json"                       # 93_bati.py
    for o in json.loads(f.read_text(encoding="utf-8"))["objets"] if f.exists() else []:
        s = modele(MODELES / "bati" / o["fichier"], "Bati", o["nom"], habits, pipe)
        faits += [s] if s else []
    f, ombre = MODELES / "nuit" / "nuit.json", matiere_ombre(mpc)                    # 96_nuit.py
    for o in json.loads(f.read_text(encoding="utf-8"))["objets"] if f.exists() else []:
        s = modele(MODELES / "nuit" / o["fichier"], "Nuit", o["nom"], {"Metal": objets["autre", "Metal"], "Lampe": objets["autre", "Lampe"], "Ombre": ombre}, pipe)
        if s and o["nom"] == "ombre":                        # Nanite ne dessine rien de transparent
            nanite(s, 1., False)
        faits += [s] if s else []
    f = MODELES / "objets" / "objets.json"
    for o in json.loads(f.read_text(encoding="utf-8"))["objets"] if f.exists() else []:
        fam = "conteneur" if o["nom"].startswith("conteneur") else {"vehicule": "vehicule", "bateau": "bateau", "port": "engin"}.get(o["famille"], "autre")
        vitre = {"Verre": vitrages[o["nom"]]} if o["nom"] in vitrages else {}
        s = modele(MODELES / "objets" / o["fichier"], "Objets", o["nom"], {k: v for (q, k), v in objets.items() if q == fam} | vitre, pipe)
        faits += [s] if s else []
    faits += rue.modeles(modele, g, pipe)                # petit mobilier des rues : 92_rue.py
    for s in faits:
        enregistrer(s)
    dire(f"habillage : {len(faits)} maillages refaits")
