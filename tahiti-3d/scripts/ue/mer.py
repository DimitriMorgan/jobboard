"""Étape « mer » : couleur calée sur Sentinel-2 (39_lagon.py), vagues et écume génériques (71_vagues.py)."""
import json

import unreal
from commun import RAPPORTS

from .base import (DOSSIER, F1, F3, F4, LARGE, MP, PILOTE, TEINTE_CIEL, TRAVAIL_UE, cadre, eal, enregistrer, hlsl, importer, lire_texture, noeud, poser, refaire_matiere,
                   relier, sortir, terminer, texture)

F2 = unreal.CustomMaterialOutputType.CMOT_FLOAT2
MANQUE = [1 / ((c / 255 + .055) / 1.055) ** 2.4 - 1 for c in TEINTE_CIEL]          # part du ciel que sa teinte a retirée du reflet
VENT = 0.030            # pente quadratique moyenne d'un vent de 5 m/s (Cox et Munk, 1954) : 0,003 + 0,00512 U

# Une couche de vagues : côté de l'image (cm), vitesse (cm/s), cap (degrés depuis l'est, vers le sud), pente quadratique moyenne
COUCHES = (("Houle", 80000, 1250, 100, .0016), ("Vent", 9700, 610, 118, .22 * VENT), ("Vent", 7100, 520, 78, .14 * VENT), ("Vent", 2300, 300, 131, .20 * VENT),
           ("Vent", 1700, 260, 64, .14 * VENT), ("Vent", 530, 145, 104, .16 * VENT), ("Vent", 390, 125, 150, .10 * VENT), ("Vent", 140, 75, 88, .12 * VENT))

VAGUES = """
float2 S = 0; float Perdu = 0; float H = 0; float HVent = 0;
"""
COUCHE = """
{{
    float2 D = float2({c:.5f}, {s:.5f});
    float2 Q = float2(dot(P.xy, D) - {v:.1f} * Temps, dot(P.xy, float2(-D.y, D.x))) / {t:.1f};
    float4 T = Texture2DSample({nom}, {nom}Sampler, Q);
    float2 L = (T.xy - 0.5) * 8.0;
    float A = {force};
    float M = {m:.6f} * A * A;
    S += (D * L.x + float2(-D.y, D.x) * L.y) * sqrt(M);
    Perdu += max(T.w * 8.0 - dot(L, L), 0.0) * M;
    H += (T.z - 0.5) * {h:.4f} * A;
    HVent += (T.z - 0.5) * {hv:.4f} * A;
}}
"""
SURFACE = """
float2 Uv1 = (P.xy - CoinP.xy) / TailleP.xy, Uv2 = (P.xy - CoinL.xy) / TailleL.xy;
float2 Bord = min(Uv1, 1.0 - Uv1);
float Pres = smoothstep(0.0, 0.03, min(Bord.x, Bord.y));
float3 Carte = lerp(CarteL, CarteP, Pres);
float2 Dehors = max(abs(Uv2 - 0.5) - 0.5, 0.0);
float Loin = saturate((Dehors.x + Dehors.y) * 50.0);
Carte = lerp(Carte, float3(1, 0, 1), Loin);
float HouleIci = Carte.r;
float Risee = 0.75 + 0.5 * Texture2DSample(Vent, VentSampler, P.xy / 190000.0 + Temps * 0.0006).z;     // le vent souffle par plaques
float VentIci = lerp(0.62, 1.0, HouleIci) * Risee;
float Clapot = VentIci * lerp(0.30, 1.0, HouleIci);             // à l'abri, pas de longues vagues : l'eau se ride seulement
"""
FIN = """
// Écume : sur le récif où le satellite la voit, portée par la houle ; rares moutons au large
float E1 = Texture2DSample(Ecume, EcumeSampler, P.xy / 2700.0 + float2(0.010, 0.022) * Temps).r;
float E2 = Texture2DSample(Ecume, EcumeSampler, P.yx / 1100.0 - float2(0.013, 0.008) * Temps).r;
float E3 = Texture2DSample(Ecume, EcumeSampler, P.xy / 310.0 + float2(0.02, -0.03) * Temps).r;
float Motif = E1 * 0.50 + E2 * 0.33 + E3 * 0.17;
// De loin, un motif de 27 m se répète en pointillés : trois plus grands, tournés, prennent sa place
float2 Q1 = float2(P.x * 0.83 + P.y * 0.56, P.y * 0.83 - P.x * 0.56), Q2 = float2(P.x * 0.31 - P.y * 0.95, P.y * 0.31 + P.x * 0.95);
float Vaste = Texture2DSample(Ecume, EcumeSampler, Q1 / 9100.0 + float2(0.004, 0.008) * Temps).r * 0.4
            + Texture2DSample(Ecume, EcumeSampler, Q2 / 23700.0 + float2(0.002, 0.003) * Temps).r * 0.35 + Texture2DSample(Ecume, EcumeSampler, P.yx / 61300.0).r * 0.25;
Motif = lerp(Motif, Vaste, smoothstep(12000.0, 55000.0, Distance));
float Lache = Texture2DSample(Ecume, EcumeSampler, P.xy / 19000.0 + float2(0.0011, 0.0022) * Temps).r;     // la barre n'est jamais blanche d'un bout à l'autre
float Crete = smoothstep(-0.35, 1.1, H);                        // la mousse naît sur la crête et s'étire derrière
float Couvert = saturate(Carte.g * lerp(0.22, 0.95, Crete) * lerp(0.55, 1.15, Lache));
float Flou = 0.32 + saturate(Distance / 100000.0) * 0.45;       // de loin, pas de points blancs isolés
float Moutons = saturate((HVent - 0.62) * 3.0) * saturate(E2 * 3.0 - 2.0) * HouleIci * 0.30;
float C0 = max(Couvert, Moutons);
float Epaisse = smoothstep(1.0 - C0, 1.0 - C0 + Flou, Motif + 0.12) * 0.92;
float Voile = smoothstep(0.55 - C0 * 0.5, 1.0, E2 * 0.6 + E3 * 0.4) * saturate(Carte.g * 1.4) * 0.30 * (1.0 - smoothstep(12000.0, 45000.0, Distance));     // dentelle qui traîne après la vague
Blanc = max(Epaisse, Voile) * (1.0 - Provenance);

// Rugosité : ce que les vagues trop petites pour le pixel font au reflet
Rugosite = lerp(pow(clamp(Perdu + 0.0008, 0.0, 0.2), 0.25), 0.9, Blanc);

// Couleur : eau propre au lieu, affaiblissement mesuré. Le soleil bas pénètre moins, comme dans la mesure du satellite.
float3 Propre = lerp(EauL, EauP, Pres) / 8.0;
Propre = lerp(Propre, float3(LARGE_RVB), Loin);
float3 Ext = float3(EXTINCTION);
Diffusion = Ext * saturate(Propre * 4.0 * clamp(Soleil.z, 0.08, 1.0));
Absorption = Ext - Diffusion;
return normalize(float3(-S * (1.0 - Provenance), 1.0));
"""

# Reflet du ciel sur une eau ridée (Karis, 2014)
REFLET = """
float2 R = Rugosite * float2(-1.0, -0.0275) + float2(1.0, 0.0425), Q = Rugosite * float2(-0.572, 0.022) + float2(1.04, -0.04);
float A = min(R.x * R.x, exp2(-9.28 * saturate(dot(N, V)))) * R.x + R.y;
return Ciel * (0.0204 * (Q.x - 1.04 * A) + 1.04 * A + Q.y) * (1.0 - Blanc) * float3(MANQUE);
"""


def matiere(b, mpc, cartes, vagues):
    import math
    m = refaire_matiere("M_Mer")
    m.set_editor_property("tangent_space_normal", False)
    pos = noeud(m, unreal.MaterialExpressionWorldPosition, -2200, 0)
    e = {"P": (pos, ""), "Temps": (noeud(m, unreal.MaterialExpressionTime, -2200, 200), ""),
         "Distance": (noeud(m, unreal.MaterialExpressionPixelDepth, -2200, 250), ""),
         "Soleil": (noeud(m, unreal.MaterialExpressionSkyAtmosphereLightDirection, -2200, 300), ""),
         "Provenance": (noeud(m, unreal.MaterialExpressionCollectionParameter, -2200, 400, collection=mpc, parameter_name="Provenance"), "")}
    for k, c, y in (("P", PILOTE, 600), ("L", LARGE, 1000)):
        for nom, v in cadre(c).items():
            e[nom + k] = (noeud(m, unreal.MaterialExpressionConstant4Vector, -2200, y, constant=unreal.LinearColor(*v)), "")
            y += 150
        u = hlsl(m, "return (P.xy - Coin.xy) / Taille.xy;", {"P": e["P"], "Coin": e["Coin" + k], "Taille": e["Taille" + k]}, rend=F2, x=-1800, y=y, nom="UV")
        borne = noeud(m, unreal.MaterialExpressionSaturate, -1600, y)
        relier(u, "", borne, "")
        e["Carte" + k] = (lire_texture(m, "Carte" + k, (borne, ""), cartes["Mer" + k], "masques", y=y), "RGB")
        e["Eau" + k] = (lire_texture(m, "Eau" + k, (borne, ""), cartes["Eau" + k], "couleur", y=y + 250), "RGB")
    for i, (nom, t) in enumerate(vagues.items()):
        genre = unreal.MaterialSamplerType.SAMPLERTYPE_MASKS if nom == "Ecume" else unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR
        e[nom] = (noeud(m, unreal.MaterialExpressionTextureObject, -1200, 1600 + 250 * i, texture=t, sampler_type=genre), "")

    def rvb(v):
        return ", ".join(f"{x:.7f}" for x in v)

    code = SURFACE + VAGUES
    for nom, t, v, cap, pente in COUCHES:
        a = math.radians(cap)
        code += COUCHE.format(c=math.cos(a), s=math.sin(a), v=v, t=t, nom=nom, m=pente, force="HouleIci" if nom == "Houle" else "Clapot" if t > 1000 else "VentIci",
                              h=1.6 if nom == "Houle" else .8 if t > 5000 else .2, hv=0 if nom == "Houle" else 1. if t > 5000 else .5)
    code += FIN.replace("LARGE_RVB", rvb(b["r_large"])).replace("EXTINCTION", rvb(g / 2 / 100 for g in b["g_par_metre"]))
    k = hlsl(m, code, e, {"Blanc": F1, "Rugosite": F1, "Diffusion": F3, "Absorption": F3}, nom="Mer")
    s = noeud(m, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, 0, 400)
    relier(k, "Diffusion", s, "ScatteringCoefficients")
    relier(k, "Absorption", s, "AbsorptionCoefficients")
    sortir(k, "return", MP.MP_NORMAL)
    sortir(k, "Rugosite", MP.MP_ROUGHNESS)
    sortir(k, "Blanc", MP.MP_OPACITY)
    sortir(noeud(m, unreal.MaterialExpressionConstant3Vector, 0, 0, constant=unreal.LinearColor(.80, .82, .82, 0)), "", MP.MP_BASE_COLOR)
    # La lumière diffuse du ciel est réchauffée comme sur les photos. Son reflet ne doit pas l'être : un nuage paraîtrait brun sur l'eau.
    vue = (noeud(m, unreal.MaterialExpressionCameraVectorWS, -400, 800), "")
    vers = hlsl(m, "return reflect(-V, N);", {"V": vue, "N": (k, "return")}, x=-200, y=800, nom="Reflet")
    ciel = noeud(m, unreal.MaterialExpressionSkyLightEnvMapSample, 0, 800)
    relier(vers, "", ciel, "Direction")
    relier(k, "Rugosite", ciel, "Roughness")
    sortir(hlsl(m, REFLET.replace("MANQUE", rvb(MANQUE)), {"Ciel": (ciel, ""), "V": vue, "N": (k, "return"), "Rugosite": (k, "Rugosite"), "Blanc": (k, "Blanc")},
                x=200, y=800, nom="Teinte du reflet"), "", MP.MP_EMISSIVE_COLOR)
    sortir(noeud(m, unreal.MaterialExpressionConstant, 0, 150, r=.255), "", MP.MP_SPECULAR)         # indice de l'eau : 1,33
    # En dernier : Unreal refuse la sortie d'eau tant qu'elle n'a pas ses entrées
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    return terminer(m)


def faire(acteurs, pipe):
    d = f"{DOSSIER}/Mer"
    t = TRAVAIL_UE / "mer"
    cartes = {}
    for k, nom in (("P", "Pilote"), ("L", "Large")):
        cartes["Mer" + k] = texture(t / f"T_Mer_{nom}.png", d, "masques")
        cartes["Eau" + k] = texture(t / f"T_Eau_{nom}.png", d, "couleur")
    vagues = {"Vent": texture(t / "T_Vagues_Vent.png", d, "detail"), "Houle": texture(t / "T_Vagues_Houle.png", d, "detail"),
              "Ecume": texture(t / "T_Ecume.png", d, "masques")}
    b = json.loads((RAPPORTS / "lagon.json").read_text(encoding="utf-8"))
    m = matiere(b, unreal.load_asset(f"{DOSSIER}/MPC_Tahiti"), cartes, vagues)
    f, chemin = TRAVAIL_UE / "SM_Mer.glb", f"{DOSSIER}/SM_Mer"
    marque = f"{f.stat().st_size} {f.stat().st_mtime_ns}"
    if not eal.does_asset_exist(chemin) or eal.get_metadata_tag(unreal.load_asset(chemin), "Source") != marque:
        importer(f, DOSSIER, pipe)
        eal.set_metadata_tag(unreal.load_asset(chemin), "Source", marque)
    s = unreal.load_asset(chemin)
    s.set_material(0, m)
    enregistrer(s)
    a = poser(acteurs, s, "Mer", unreal.Vector(), "etape_mer")
    a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    a.static_mesh_component.set_cast_shadow(False)
