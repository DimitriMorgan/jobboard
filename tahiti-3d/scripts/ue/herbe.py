"""Étape « herbe » : touffes de brins (85_herbe.py) et leur matière. Elles sont posées pendant la visite, autour de la caméra (TahitiHerbe.cpp)."""
import json

import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F3, MP, PILOTE, cadre, collection, dire, enregistrer, hlsl, instance, lampes, lire_texture, mel, noeud, refaire_matiere, relier, sortir, terminer
from .habillage import modele

SOURCE = PRODUITS / "modeles" / "herbe"

# La même règle que pousse() dans 85_herbe.py, appliquée brin par brin : le bord d'une pelouse suit le dessin du sol, pas celui des touffes
POUSSE = """
float3 VersPied = Racine - P;
float4 M = Texture2DSampleLevel(Masques, MasquesSampler, (Racine.xy - Coin.xy) / Taille.xy, 0);
float Bord = (M.r - 0.5) * 16.0;
float Dehors = 1.0 - smoothstep(-0.45, -0.32, Bord);
float Plein = smoothstep(0.08, 0.13, M.a) * (1.0 - smoothstep(0.18, 0.26, M.a)) * max(Dehors, smoothstep(1.2, 2.0, Bord));        // terre-plein : herbe brûlée, 0,22 dans le masque
float Trottoir = smoothstep(-3.0, -2.4, Bord);
float Part = lerp(smoothstep(0.35 + 0.25 * Trottoir, 0.75 + 0.17 * Trottoir, M.g) * Dehors, 0.62 * smoothstep(0.10, 0.17, M.g), Plein);
// Au loin et vu d'en haut, les brins rapetissent les uns après les autres jusqu'à rendre la main à la texture du sol
float3 D = (Racine - Cam) * float3(1.0, 1.0, 3.0);
float Reste = 1.0 - length(D) / Portee;
float Garde = smoothstep(Rang, Rang + 0.12, Part * 1.12) * saturate((Reste / 0.38 - Rang * 0.6) / 0.4);
// Même vent que les arbres (vegetation.py) : une ondulation lente qui court sur la pelouse, et un frisson
float Phase = dot(Racine.xy, float2(0.011, 0.017));
float Rafale = 0.6 + 0.4 * sin(Temps * 0.35 + Phase * 0.04);
float2 Vent = (float2(-1.0, 0.25) * (0.6 + sin(Temps * 1.7 + Phase)) + float2(sin(Temps * 5.1 + Rang * 40.0), sin(Temps * 4.3 + Rang * 70.0)) * 0.35) * Rafale;
return VersPied * (1.0 - Garde) + float3(Vent * Souple * Long * Long * Garde, 0.0);
"""
BRINS = """
// Exactement la teinte du sol au même endroit (ue/sol.py) : photo, grain de l'herbe, vert ramené à ce que voit un appareil photo
float3 C = Couleur * lerp(1.0, Grain * 2.0, 0.6);
C += max(0.0, C.g - C) * float3(0.42, 0.0, 0.0);
// Puis ce qui fait un brin : l'un plus jaune, l'autre plus sombre ; de la paille ; un trèfle plus vert
C *= lerp(0.74, 1.26, Sommet.r) * lerp(0.92, 1.08, Teinte);
C *= lerp(float3(1.0, 1.0, 1.0), float3(1.14, 1.05, 0.88), Sommet.r * Sommet.r * 0.6);
C = lerp(C, dot(C, float3(0.3, 0.6, 0.1)) * float3(1.90, 1.60, 0.95), saturate(1.0 - abs(Sommet.b - 0.33) * 6.0));
C *= lerp(float3(1.0, 1.0, 1.0), float3(0.72, 0.92, 0.70), saturate(1.0 - abs(Sommet.b - 0.66) * 6.0));
// Le pied est dans l'ombre des autres, la pointe au soleil. Une nervure claire, sous un pixel elle s'efface
C *= lerp(Pied, Pointe, Sommet.g);
float Large = abs(Uv.x - 0.5) * 2.0;
C *= 1.0 + 0.22 * (1.0 - smoothstep(0.05, 0.30, Large)) * saturate(1.2 - fwidth(Uv.x) * 3.0) * step(0.01, Uv.y);
Ombre = lerp(0.65, 1.0, Sommet.g);
Travers = C * float3(1.10, 1.20, 0.55) * Transparence;
Lumiere = C * Lampes;
return C;
"""


def matiere():
    m = refaire_matiere("M_Herbe")
    m.set_editor_property("two_sided", True)
    m.set_editor_property("tangent_space_normal", False)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    sommet = noeud(m, unreal.MaterialExpressionVertexColor, -1200, 0)
    uv = [noeud(m, unreal.MaterialExpressionTextureCoordinate, -1900, 200 + 100 * i, coordinate_index=i) for i in range(2)]
    fixe = noeud(m, unreal.MaterialExpressionWorldPosition, -1900, 600, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS)
    coin = {n: (noeud(m, unreal.MaterialExpressionConstant4Vector, -1900, 700 + 150 * i, constant=unreal.LinearColor(*v)), "") for i, (n, v) in enumerate(cadre(PILOTE).items())}
    nombre = lambda nom, v, y: (noeud(m, unreal.MaterialExpressionScalarParameter, -1200, y, parameter_name=nom, default_value=v), "")

    pied = hlsl(m, "return float3(A.xy, 0.0);", {"A": (uv[1], "")}, x=-1600, y=300, nom="Pied")
    monde = noeud(m, unreal.MaterialExpressionTransformPosition, -1300, 300, transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_INSTANCE,
                  transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD)
    relier(pied, "", monde, "")
    masques = noeud(m, unreal.MaterialExpressionTextureObject, -1900, 1000, texture=unreal.load_asset(f"{DOSSIER}/Sol/T_Sol_Masques"),
                    sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    long = hlsl(m, "return Uv.y;", {"Uv": (uv[0], "")}, rend=F1, x=-1600, y=150, nom="Long")
    v = hlsl(m, POUSSE, {"P": (fixe, ""), "Racine": (monde, ""), "Masques": (masques, ""), **coin, "Rang": (sommet, "A"), "Long": (long, ""),
                         "Cam": (noeud(m, unreal.MaterialExpressionCameraPositionWS, -1900, 1200), ""), "Temps": (noeud(m, unreal.MaterialExpressionTime, -1900, 1300), ""),
                         "Portee": nombre("Portee", 1500., 1400), "Souple": nombre("Souple", .7, 1500)}, x=-700, y=1000, nom="Pousse et vent")
    sortir(v, "", MP.MP_WORLD_POSITION_OFFSET)
    m.set_editor_property("max_world_position_offset_displacement", 220.0)

    plan = hlsl(m, "return (P.xy - Coin.xy) / Taille.xy;", {"P": (fixe, ""), **coin}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2, x=-1600, y=700, nom="UV carte")
    grain = hlsl(m, "return P.xy / 200.0;", {"P": (fixe, "")}, rend=unreal.CustomMaterialOutputType.CMOT_FLOAT2, x=-1600, y=850, nom="UV herbe")
    k = hlsl(m, BRINS, {"Couleur": (lire_texture(m, "Photo", (plan, ""), unreal.load_asset(f"{DOSSIER}/Sol/T_Sol_Couleur"), y=2000, parametre=False), "RGB"),
                        "Grain": (lire_texture(m, "Herbe", (grain, ""), unreal.load_asset(f"{DOSSIER}/Matieres/T_Herbe_D"), "detail", y=2300, parametre=False), "RGB"),
                        "Sommet": (sommet, ""), "Uv": (uv[0], ""), "Teinte": (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1200, 150, const_default_value=.5), ""),
                        "Pied": nombre("Pied", .50, 1600), "Pointe": nombre("Pointe", 1.30, 1700), "Transparence": nombre("Transparence", .45, 1800), "Lampes": lampes(m)},
             {"Ombre": F1, "Travers": F3, "Lumiere": F3}, nom="Brins")
    for s, p in (("return", MP.MP_BASE_COLOR), ("Ombre", MP.MP_AMBIENT_OCCLUSION), ("Lumiere", MP.MP_EMISSIVE_COLOR), ("Travers", MP.MP_SUBSURFACE_COLOR)):
        sortir(k, s, p)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 300, r=.82), "", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, -300, 380, r=.05), "", MP.MP_SPECULAR)          # comme l'herbe du sol (sol.py) : plus, le contre-jour la blanchit
    # Presque la normale du sol. Donnée dans le repère de la scène, Unreal ne la retourne pas pour l'envers d'un brin
    sortir(noeud(m, unreal.MaterialExpressionVertexNormalWS, -300, 500), "", MP.MP_NORMAL)
    for u in (unreal.MaterialUsage.MATUSAGE_NANITE, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES):
        mel.set_material_usage(m, u)
    return terminer(m)


def faire(acteurs, pipe):
    collection()
    m, faits = matiere(), []
    for n in json.loads((SOURCE / "herbe.json").read_text(encoding="utf-8")):
        habit = instance(f"Herbe/MI_{n['nom']}", m, nombres={"Portee": n["portee"] * 100, "Souple": n["haut"] * .10})
        # Sans « grossir » : la matière replie les brins de trop au pied, et Nanite ferait des survivants des lames de 10 cm
        s = modele(SOURCE / f"{n['nom']}.glb", "Herbe", n["nom"], {"Brins": habit}, pipe, grossir=False)
        faits += [s] if s else []
    for s in faits:
        enregistrer(s)
    dire(f"herbe : {len(faits)} touffes refaites")
