"""Matières des limites de parcelle (78b_limites.py) et de leurs abords (94a_abords.py) : murs, clôtures, mailles. Appelé par les étapes « habillage » et « jardin »."""
import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F2, F3, MP, hlsl, lampes, mel, noeud, refaire_matiere, sortir, terminer, texture

IMAGES = PRODUITS / "unreal" / "matieres"
PIXEL = 0.00078                        # cm par cm de distance : un pixel en 2560 de large, 90° de champ

MURS = """
// L'alpha du sommet : construction x 64 + hasard du mur. Uv : le long du mur, hauteur des rangs. Uw : sous le sommet, au-dessus du sol. En mètres.
float Code = floor(Alpha * 255.0 + 0.5);
float Sorte = floor(Code / 64.0), Alea = frac(Code / 64.0);
float4 H = frac(Alea * float4(97.31, 57.17, 31.73, 13.39));
float Age = lerp(0.12, 1.0, smoothstep(0.02, 0.62, H.z));                                                 // un mur sur cinq vient d'être repeint
float Pix = max(Distance, 20.0) * PIXEL / max(abs(dot(N, V)), 0.25);                                     // cm couverts par un pixel
float Lod = log2(max(Pix / 0.112, 1.0));
float4 S1 = Texture2DSampleLevel(Sale, SaleSampler, Uv / 2.3 + H.xy, Lod), S2 = Texture2DSampleLevel(Sale, SaleSampler, Uv / float2(9.1, 6.3) + H.yx, max(Lod - 1.7, 0.0));
float3 C = Sommet;
float2 Nt = 0.0;
Rugueux = 0.9;
float Prise = 1.0;                                                                                         // la saleté marque moins la pierre, déjà sombre
[branch] if (Sorte == 2.0)
{
    float2 U = Uv / 2.4 + H.xy;
    float L = log2(max(Pix / 0.234, 1.0));
    C = Texture2DSampleLevel(PierreT, PierreTSampler, U, L).rgb * 0.5 * lerp(0.80, 1.30, H.w) * (Sommet.r / 0.42);
    Nt = Texture2DSampleLevel(PierreNT, PierreNTSampler, U, L).xy * 2.0 - 1.0;
    Rugueux = 0.78;
    Prise = 0.55;
}
else
{
    float2 U = Uv / 1.4 + H.xy;
    float L = log2(max(Pix / 0.068, 1.0));
    float Grain = Texture2DSampleLevel(EnduitT, EnduitTSampler, U, L).g;
    C *= lerp(1.0, Grain * 2.0, 0.45) * lerp(0.86, 1.10, S2.a);
    Nt = (Texture2DSampleLevel(EnduitNT, EnduitNTSampler, U, L).xy * 2.0 - 1.0) * 0.8;
    [branch] if (Sorte == 1.0)
    {
        // Parpaings de 40 x 20, poteau tous les 3 m, chaînage en haut
        float Lisse = max(step(frac((Uv.x + 0.1) / 3.0), 0.2 / 3.0), step(Uw.x, 0.17));
        float2 Q = Uv / float2(0.4, 0.2);
        Q.x += 0.5 * fmod(floor(Q.y), 2.0);
        float2 F = frac(Q), D = min(F, 1.0 - F) * float2(40.0, 20.0);
        float T = frac(sin(dot(floor(Q), float2(12.99, 78.23))) * 43758.5), J = min(D.x, D.y) + 0.35 * (S1.a - 0.5);
        float Joint = saturate((min(J + Pix * 0.5, 0.55) - (J - Pix * 0.5)) / Pix) * (1.0 - Lisse);
        C *= lerp(lerp(0.84, 1.12, T), 1.10, Lisse);
        C = lerp(C, C * lerp(0.50, 1.15, step(0.62, S2.g)), Joint * 0.85);                                 // creux par endroits, bavures de mortier ailleurs
        Nt += (F.x < 0.5 ? -1.0 : 1.0) * float2(0.45, 0.0) * saturate(1.3 - D.x) * saturate(1.2 / Pix) * (1.0 - Lisse);
        Nt += (F.y < 0.5 ? -1.0 : 1.0) * float2(0.0, 0.45) * saturate(1.3 - D.y) * saturate(1.2 / Pix) * (1.0 - Lisse);
    }
    else if (Sorte == 3.0)
    {
        // Béton banché : reprises de coulée, trous des écarteurs, barbacanes et leur traînée
        float B = abs(frac(Uv.y / 1.2) - 0.5) * 120.0, D = abs(frac(Uv.x / 2.5) - 0.5) * 250.0;
        C *= lerp(0.88, 1.08, frac(sin(dot(floor(float2(Uv.x / 2.5 + 0.5, Uv.y / 1.2 + 0.5)), float2(12.99, 78.23))) * 43758.5));
        C *= 1.0 - 0.30 * max(saturate((0.6 - B) / Pix + 0.5), saturate((0.5 - D) / Pix + 0.5)) * saturate(2.0 / Pix);
        float Rang = Uw.y > 1.15 ? 1.70 : 0.45, Perce = step(Rang + 0.25, Uw.x + Uw.y);                          // pas de trou au-dessus du mur, ni sa traînée
        float2 T = float2((frac(Uv.x / 2.0) - 0.5) * 200.0 + 14.0 * (H.x - 0.5), (Uw.y - Rang) * 100.0);
        float Trou = saturate((3.6 - length(T)) / max(Pix, 0.3) + 0.5) * Perce;
        float Traine = saturate(1.0 - abs(T.x + 3.0 * (S1.a - 0.5)) / (4.0 + 0.05 * abs(T.y))) * saturate(1.0 + T.y / 110.0) * step(T.y, 0.0) * Perce;
        C = lerp(lerp(C, C * 0.35, Traine * 0.75), 0.02, Trou);
    }
    else
    {
        // La peinture s'écaille en haut et au pied, l'enduit fissure
        float Ecaille = smoothstep(0.0, 0.05, S1.a * 0.45 + S2.a * 0.55 + 0.20 * saturate(1.0 - Uw.y / 0.5) + 0.10 * saturate(1.0 - Uw.x / 0.3) - lerp(1.15, 0.86, Age));
        C = lerp(C, float3(0.29, 0.28, 0.255) * lerp(0.7, 1.3, Grain), Ecaille * 0.9);
        C *= 1.0 - 0.75 * S1.b * Age * step(0.35, H.w);
    }
}
[branch] if (Sorte == 3.0 && N.z > 0.6)
{
    // Dalle au sol (94a_abords.py). Uw.x : la distance au bord, que la terre, la mousse et l'herbe rase grignotent
    C *= lerp(0.80, 1.12, S2.g) * lerp(1.0, 0.45, smoothstep(0.80, 1.0, S1.g) * 0.6) * (1.0 - 0.6 * S1.b);
    C = lerp(C, float3(0.090, 0.066, 0.046), smoothstep(0.62, 0.98, S2.r * 0.5 + S1.a * 0.5) * 0.55);          // voile de terre
    float Rive = saturate(1.15 - Uw.x / (0.015 + 0.13 * S1.g * S1.g + 0.05 * S1.a));
    C = lerp(C, lerp(float3(0.075, 0.052, 0.034), float3(0.040, 0.060, 0.020), smoothstep(0.35, 0.65, S2.a)), Rive * 0.92);
    Relief = normalize(float3(Nt * 0.7, 1.0));
    Lumiere = C * Lampes * 0.6;
    return C;
}
// Patine : algues noires sous le sommet, coulures, mousse et terre rejaillie au pied. Trois murs sur quatre sur les vues de rue.
float Bande = Age * (0.10 + 1.15 * S2.g * S2.g);
float Noir = saturate(1.0 - Uw.x / max(Bande, 0.03)) * lerp(0.45, 1.0, S1.g);
float Coulure = smoothstep(0.55, 0.95, S1.r) * exp(-Uw.x / (0.15 + 1.1 * Age * S2.r)) * Age;
Noir = N.z > 0.6 ? saturate(Age * 0.55 + S1.g * 0.45) : saturate(Noir * 1.15 + Coulure * 0.95);
C = lerp(C, C * float3(0.10, 0.104, 0.092) + float3(0.007, 0.008, 0.005), Noir * 0.90 * Prise);
float Pied = max(Uw.y, 0.0);
C = lerp(C, float3(0.045, 0.058, 0.024), saturate((S2.g - 0.45) * 2.2) * saturate(1.0 - Pied / (0.25 + 0.5 * S1.g)) * Age * 0.55 * Prise);
float Terre = saturate(1.0 - Pied / (0.08 + 0.36 * S1.g));
C = lerp(C, C * 0.42 + float3(0.075, 0.046, 0.028), Terre * Terre * 0.8 * Prise);
C *= lerp(0.55, 1.0, saturate(Pied / 0.06 + step(0.6, N.z)));
Relief = normalize(float3(Nt, 1.0));
Lumiere = C * Lampes * 0.6;
return C;
"""

CLOTURE = """
// Poteaux, barreaux, tôles, portails. Sommet : R ton, G part de rouille, B terre au pied ; alpha : 1 peint, 0 acier galvanisé
const float3 Tons[14] = {float3(.64, .64, .62), float3(.60, .60, .57), float3(.56, .55, .51), float3(.62, .62, .60), float3(.035, .10, .055), float3(.030, .085, .050), float3(.022, .022, .024), float3(.022, .022, .024),
    float3(.10, .045, .028), float3(.30, .32, .33), float3(.52, .46, .33), float3(.060, .115, .165), float3(.62, .62, .60), float3(.17, .045, .028)};
float3 T = Tons[int(Teinte * 13.99)];
float Vieux = frac(Teinte * 57.3), Fin = log2(max(Distance * PIXEL / 0.06, 1.0));
float2 Q = float2(P.x + P.y, P.z);
float4 S1 = Texture2DSampleLevel(Sale, SaleSampler, Q / 125.0 + Vieux, Fin), S2 = Texture2DSampleLevel(Sale, SaleSampler, Q / 710.0 + Vieux, max(Fin - 2.5, 0.0));
float3 C = lerp(float3(0.30, 0.315, 0.32) * lerp(0.75, 1.10, S2.a), T * lerp(0.88, 1.04, S2.a), Peint) * Sommet.r;
C *= 1.0 - (0.25 + 0.35 * Vieux) * smoothstep(0.45, 1.0, S1.r);
float Rouille = saturate((S1.g * 0.55 + S2.g * 0.45 + Sommet.g * (0.30 + 0.60 * Vieux) - 0.95) * 7.0);
C = lerp(C, lerp(float3(0.150, 0.052, 0.018), float3(0.055, 0.026, 0.016), S1.a), Rouille);
float Terre = Sommet.b * Sommet.b * (0.35 + 0.65 * S1.g);
C = lerp(C, float3(0.105, 0.068, 0.043), Terre * 0.75);
Metal = 0.65 * (1.0 - Peint) * (1.0 - Rouille) * (1.0 - Terre);
Rugueux = lerp(0.46, 0.88, max(Rouille, Terre));
Lumiere = C * Lampes * 0.45;
return C;
"""

MAILLE = """
// Nappe ajourée. Le motif est dans l'alpha : 0 losanges de 5 cm en fil de 2,7 mm, 0,5 treillis soudé 5 x 20 cm, 1 toile d'ombrage. Uv en mètres.
// La part de fil dans le pixel est calculée, puis tramée : de loin, un voile à la bonne densité, sans fil qui grossit ni moiré.
float2 U = Uv * 100.0;
float Pix = max(Distance * PIXEL / max(abs(dot(N, V)), 0.2), 0.02);
float Motif = floor(Alpha * 2.0 + 0.5), Vieux = frac(Teinte * 57.3), Part;
struct Fil { float Part(float X, float Pas, float R, float Pix) { float D = abs(frac(X / Pas + 0.5) - 0.5) * Pas;
    return lerp(saturate((min(D + Pix * 0.5, R) - max(D - Pix * 0.5, -R)) / Pix), 2.0 * R / Pas, saturate(Pix * 3.0 / Pas - 1.0)); } } F;
float4 S1 = Texture2DSampleLevel(Sale, SaleSampler, Uv / 1.7 + Vieux, log2(max(Pix / 0.083, 1.0)));
float3 C;
Rugueux = 0.55;
if (Motif < 0.5)
{
    Part = 1.0 - (1.0 - F.Part((U.x + U.y) * 0.7071, 5.0, 0.135, Pix)) * (1.0 - F.Part((U.x - U.y) * 0.7071, 5.0, 0.135, Pix)) * (1.0 - F.Part(U.y + 4.0, 74.0, 0.17, Pix));
    C = Teinte < 0.30 ? float3(0.030, 0.095, 0.052) : float3(0.27, 0.28, 0.28);
}
else if (Motif < 1.5)
{
    Part = 1.0 - (1.0 - F.Part(U.x + 2.5, 5.0, 0.24, Pix)) * (1.0 - F.Part(U.y, 20.0, 0.27, Pix));
    C = Teinte < 0.42 ? float3(0.61, 0.61, 0.59) : Teinte < 0.80 ? float3(0.030, 0.088, 0.050) : float3(0.055, 0.058, 0.062);
}
else
{
    Part = 0.90 - 0.45 * smoothstep(0.93, 0.99, S1.a) + 0.08 * sin(U.x * 9.0) * sin(U.y * 9.0) * saturate(0.25 / Pix);
    C = (Teinte < 0.40 ? float3(0.018, 0.070, 0.036) : Teinte < 0.88 ? float3(0.012, 0.012, 0.013) : float3(0.03, 0.10, 0.16)) * lerp(1.0, 2.2, Vieux * S1.a);
    Rugueux = 0.85;
}
float Rouille = saturate((S1.g + Sommet.g * (0.35 + 0.75 * Vieux) - 0.98) * 5.0) * step(Motif, 1.5);
C = lerp(C, float3(0.115, 0.045, 0.020), Rouille);
C = lerp(C, float3(0.105, 0.068, 0.043), Sommet.b * Sommet.b * (0.3 + 0.5 * S1.g));
float Trame = frac(52.9829189 * frac(dot(Parameters.SvPosition.xy + 5.588238 * float(View.StateFrameIndexMod8), float2(0.06711056, 0.00583715))));
Masque = step(Trame * 0.98 + 0.01, Part);
Lumiere = C * Lampes * 0.45;
return C;
"""


def objet(m, t, genre, y):
    q = unreal.MaterialSamplerType
    return noeud(m, unreal.MaterialExpressionTextureObject, -1200, y, texture=t, sampler_type=q.SAMPLERTYPE_NORMAL if genre == "normale" else q.SAMPLERTYPE_LINEAR_COLOR), ""


def image(nom, genre):
    return texture(IMAGES / f"T_{nom}.png", f"{DOSSIER}/Matieres", genre)


def communs(m):
    s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, 0)
    return s, {"Sommet": (s, ""), "Distance": (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, 150), ""), "Sale": objet(m, image("Bati_Salete", "detail"), "detail", 250), "Lampes": lampes(m)}


def regard(m, y=450):
    return {"N": (noeud(m, unreal.MaterialExpressionVertexNormalWS, -1200, y), ""), "V": (noeud(m, unreal.MaterialExpressionCameraVectorWS, -1200, y + 100), "")}


def finir(m, k, *autres):
    sortir(k, "return", MP.MP_BASE_COLOR)
    sortir(k, "Lumiere", MP.MP_EMISSIVE_COLOR)
    sortir(k, "Rugueux", MP.MP_ROUGHNESS)
    for nom, q in autres:
        sortir(k, nom, q)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 380, r=.35), "", MP.MP_SPECULAR)
    for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
        mel.set_material_usage(m, u)
    return terminer(m)


def matiere_murs():
    m = refaire_matiere("M_MurCloture")
    s, e = communs(m)
    uv = [(noeud(m, unreal.MaterialExpressionTextureCoordinate, -1200, 700 + 100 * i, coordinate_index=i), "") for i in (0, 1)]
    e |= regard(m) | {"Alpha": (s, "A"), "Uv": uv[0], "Uw": uv[1], "EnduitT": objet(m, image("Enduit_D", "detail"), "detail", 950), "EnduitNT": objet(m, image("Enduit_N", "normale"), "normale", 1100),
                      "PierreT": objet(m, image("Moellon_D", "detail"), "detail", 1250), "PierreNT": objet(m, image("Moellon_N", "normale"), "normale", 1400)}
    k = hlsl(m, MURS.replace("PIXEL", str(PIXEL)), e, {"Lumiere": F3, "Rugueux": F1, "Relief": F3}, nom="Mur")
    return finir(m, k, ("Relief", MP.MP_NORMAL))


def matiere_cloture():
    m = refaire_matiere("M_Cloture")
    s, e = communs(m)
    e |= {"Peint": (s, "A"), "Teinte": (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1200, 450, const_default_value=.05), ""), "P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1200, 550), "")}
    k = hlsl(m, CLOTURE.replace("PIXEL", str(PIXEL)), e, {"Lumiere": F3, "Rugueux": F1, "Metal": F1}, nom="Clôture")
    return finir(m, k, ("Metal", MP.MP_METALLIC))


def matiere_maille():
    m = refaire_matiere("M_Maille")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("two_sided", True)
    s, e = communs(m)
    e |= regard(m) | {"Alpha": (s, "A"), "Teinte": (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1200, 700, const_default_value=.05), ""), "Uv": (noeud(m, unreal.MaterialExpressionTextureCoordinate, -1200, 800), "")}
    k = hlsl(m, MAILLE.replace("PIXEL", str(PIXEL)), e, {"Lumiere": F3, "Rugueux": F1, "Masque": F1}, nom="Maille")
    return finir(m, k, ("Masque", MP.MP_OPACITY_MASK))


def matieres():
    """Par emplacement des modèles et des tuiles."""
    return {"MurCloture": matiere_murs(), "Cloture": matiere_cloture(), "Maille": matiere_maille()}
