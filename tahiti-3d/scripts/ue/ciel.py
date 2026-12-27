"""Étape « ciel » : soleil, atmosphère, nuages accrochés au relief (72_nuages.py), exposition."""
import math

import unreal

from .base import (DOSSIER, F1, F3, LARGE, MP, TEINTE_CIEL, TRAVAIL_UE, cadre, dire, eal, enregistrer, hlsl, lire_texture, noeud, outils, refaire_matiere, relier, sortir,
                   texture)
from .base import mel

# 21 juin, 15 h à Papeete (UTC-10). Le soleil vient de la mer et éclaire les montagnes.
LON, LAT, JOUR, HEURE_UTC, CONVERGENCE = -149.567, -17.54, 172, 25.0, 0.774
BASE, EPAISSEUR = .65, 1.9          # km : bas et épaisseur de la couche de nuages

NUAGE = """
float3 K = P / 100000.0;                                            // km
K.xy += Temps * float2(-0.0055, 0.0012);                            // alizé d'est, 5,6 m/s
float2 Uv = (P.xy - Coin.xy) / Taille.xy;
float2 Dehors = max(abs(Uv - 0.5) - 0.5, 0.0);
float3 C = Carte.SampleLevel(CarteSampler, saturate(Uv), 0).rgb * saturate(1.0 - (Dehors.x + Dehors.y) * 8.0);
float Groupe = Bruit.SampleLevel(BruitSampler, float3(K.xy / 31.0, 0.37), 0).r;             // champs de nuages et trouées
// Le motif se répète tous les 5,2 km : sans cette torsion, un regard plein nord ou en diagonale enfilait une allée vide jusqu'à l'horizon, une fois sur trois
K.xy += 6.0 * (Bruit.SampleLevel(BruitSampler, float3(K.xy / 94.0, 0.71), 3.0).rg - 0.5);
float Couvert = lerp(0.05 + 0.30 * Groupe * Groupe, 0.38 + 0.28 * Groupe, C.r) * (1.0 - C.b);
// Le cœur d'une bulle monte plus haut que ses bords : base large, sommet en dôme
float Bosses = Bruit.SampleLevel(BruitSampler, K / 1.7 + float3(0.3, 0.0, Temps * 0.0012), 0).r;
float Bas = lerp(0.05, 0.08, C.r) + 0.09 * (Bosses - 0.5);                                  // à 80 m près : une base plane tranchait la montagne comme une règle
float T = max(N - Bas, 0.0) / lerp(0.12 + 0.34 * Groupe, 0.26 + 0.36 * Groupe, C.r);        // 0 à la base, 1 au sommet des plus gros
// Les bosses décalent aussi la forme : sans cela, les flancs tombent droit, comme des rideaux
float Forme = Bruit.SampleLevel(BruitSampler, float3((K.xy + (Bosses - 0.5) * float2(0.55, -0.45)) / 5.2, 0.21 + K.z / 5.0), 0).r;
float Coeur = saturate((Forme + (Bosses - 0.5) * 0.30 - (1.0 - Couvert)) / max(Couvert, 0.08));
float Dome = pow(max(Coeur, 1e-4), 0.85) * 1.25 - pow(max(T, 1e-4), 1.6);
Garde = saturate(Dome) * step(Bas - 0.012, N) * step(0.001, Coeur);
if (Garde <= 0.0) { return 0.0; }
// Bruit lu flou : plus fin que le pas du rayon, il piquetait les bords au lieu de les ciseler
float Rogne = (1.0 - Bruit.SampleLevel(BruitSampler, K / 1.5, 1.3).g) * 0.27 + (1.0 - Bruit.SampleLevel(BruitSampler, K / 0.62, 2.4).g) * 0.05;
float G = Dome - Rogne * saturate(0.25 + T);
return saturate(G / 0.36) * smoothstep(Bas - 0.012, Bas + 0.045, N) * lerp(0.35, 1.0, saturate(G * 2.0)) * 0.026;     // par mètre, ordre de grandeur d'un cumulus
"""


# Étoiles tirées au hasard, une par case de quatre degrés au plus : la lune et la ville éteignent les autres. Pas une carte du ciel.
ETOILES = """
float3 D = normalize(-V), A = abs(D);
float3 Q = A.x > A.y && A.x > A.z ? float3(D.yz / D.x, D.x > 0.0 ? 1.0 : 2.0) : A.y > A.z ? float3(D.xz / D.y, D.y > 0.0 ? 3.0 : 4.0) : float3(D.xy / D.z, D.z > 0.0 ? 5.0 : 6.0);
float2 Case = floor(Q.xy * 14.0);
float3 H = frac(sin(float3(dot(float3(Case, Q.z), float3(127.1, 311.7, 74.7)), dot(float3(Case, Q.z), float3(269.5, 183.3, 246.1)), dot(float3(Case, Q.z), float3(113.5, 271.9, 124.6)))) * 43758.5453);
float2 Au = (Case + 0.15 + 0.7 * H.xy) / 14.0 - Q.xy;
float R = length(Au) / max(length(fwidth(D)), 0.0006);                                  // un point large d'un pixel et demi, quelle que soit l'image
float Eclat = 0.010 + 0.16 * pow(H.z, 14.0);
float3 Teinte = lerp(float3(1.0, 0.82, 0.66), float3(0.80, 0.90, 1.0), frac(H.z * 57.0));
return Ciel + Disque + Teinte * Eclat * exp(-R * R * 0.9) * step(0.35, H.z) * smoothstep(0.04, 0.45, D.z);
"""


def dome():
    """Le ciel de l'atmosphère, étoiles en plus. L'application ne le montre qu'à la nuit : de jour, rien ne passe par lui."""
    m = refaire_matiere("M_Etoiles")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("is_sky", True)
    m.set_editor_property("two_sided", True)
    k = hlsl(m, ETOILES, {"V": (noeud(m, unreal.MaterialExpressionCameraVectorWS, -1200, 0), ""), "Ciel": (noeud(m, unreal.MaterialExpressionSkyAtmosphereViewLuminance, -1200, 150), ""),
                          "Disque": (noeud(m, unreal.MaterialExpressionSkyAtmosphereLightDiskLuminance, -1200, 300, light_index=1), "")}, nom="Etoiles")
    sortir(k, "", MP.MP_EMISSIVE_COLOR)
    fautes = list(mel.recompile_material(m) or [])
    if fautes:
        raise RuntimeError("M_Etoiles ne compile pas : " + " | ".join(dict.fromkeys(fautes)))
    enregistrer(m)
    return m


def soleil():
    """Hauteur et azimut (degrés, depuis le nord géographique). Précision de l'ordre du degré, suffisante ici."""
    d = math.radians(-23.44) * math.cos(2 * math.pi * (JOUR + 10) / 365)
    b = 2 * math.pi * (JOUR - 81) / 364
    equation = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)      # minutes
    h = math.radians(15 * (HEURE_UTC + LON / 15 + equation / 60 - 12))
    f = math.radians(LAT)
    haut = math.asin(math.sin(f) * math.sin(d) + math.cos(f) * math.cos(d) * math.cos(h))
    az = math.atan2(-math.sin(h) * math.cos(d), math.cos(f) * math.sin(d) - math.sin(f) * math.cos(d) * math.cos(h))
    return math.degrees(haut), math.degrees(az) % 360


def volume(image, d):
    """Texture en trois dimensions, à partir de ses tranches rangées dans une image."""
    chemin = f"{d}/VT_Nuages"
    v = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else outils.create_asset("VT_Nuages", d, unreal.VolumeTexture, unreal.VolumeTextureFactory())
    for k, x in {"source2d_texture": image, "source2d_tile_size_x": 128, "source2d_tile_size_y": 128, "srgb": False, "never_stream": True,
                 "mip_gen_settings": unreal.TextureMipGenSettings.TMGS_SIMPLE_AVERAGE,
                 "compression_settings": unreal.TextureCompressionSettings.TC_MASKS}.items():
        v.set_editor_property(k, x)
    enregistrer(v)
    return v


def matiere(carte, bruit):
    m = refaire_matiere("M_Nuages")
    for k, v in {"blend_mode": unreal.BlendMode.BLEND_ADDITIVE, "material_domain": unreal.MaterialDomain.MD_VOLUME, "used_with_volumetric_cloud": True}.items():
        m.set_editor_property(k, v)
    c = cadre(LARGE)
    t = unreal.MaterialSamplerType
    e = {"P": (noeud(m, unreal.MaterialExpressionWorldPosition, -1200, 0), ""), "Temps": (noeud(m, unreal.MaterialExpressionTime, -1200, 150), ""),
         "N": (noeud(m, unreal.MaterialExpressionCloudSampleAttribute, -1200, 250), "NormAltitudeInLayer"),
         "Coin": (noeud(m, unreal.MaterialExpressionConstant4Vector, -1200, 400, constant=unreal.LinearColor(*c["Coin"])), ""),
         "Taille": (noeud(m, unreal.MaterialExpressionConstant4Vector, -1200, 550, constant=unreal.LinearColor(*c["Taille"])), ""),
         "Carte": (noeud(m, unreal.MaterialExpressionTextureObject, -1200, 700, texture=carte, sampler_type=t.SAMPLERTYPE_MASKS), ""),
         "Bruit": (noeud(m, unreal.MaterialExpressionTextureObject, -1200, 900, texture=bruit, sampler_type=t.SAMPLERTYPE_MASKS), "")}
    k = hlsl(m, NUAGE, e, {"Garde": F1}, rend=F1, nom="Nuages")
    s = noeud(m, unreal.MaterialExpressionVolumetricAdvancedMaterialOutput, 0, 400, const_phase_g=.8, const_phase_g2=-.25, const_phase_blend=.35,
              multi_scattering_approximation_octave_count=1, const_multi_scattering_contribution=.65, const_multi_scattering_occlusion=.12,
              const_multi_scattering_eccentricity=.4, ground_contribution=True, gray_scale_material=True, ray_march_volume_shadow=True)
    relier(k, "Garde", s, "ConservativeDensity")
    sortir(noeud(m, unreal.MaterialExpressionConstant3Vector, 0, 0, constant=unreal.LinearColor(.98, .98, .98, 0)), "", MP.MP_BASE_COLOR)
    sortir(k, "return", MP.MP_SUBSURFACE_COLOR)             # dans une matière de volume : l'extinction
    fautes = list(mel.recompile_material(m) or [])
    if fautes:
        raise RuntimeError("M_Nuages ne compile pas : " + " | ".join(dict.fromkeys(fautes)))
    enregistrer(m)
    return m


def faire(acteurs, pipe):
    def ajouter(classe, z=0):
        a = acteurs.spawn_actor_from_class(classe, unreal.Vector(0, 0, z))
        a.set_editor_property("tags", ["etape_ciel"])
        return a

    haut, az = soleil()
    a, h = math.radians(az - CONVERGENCE), math.radians(haut)
    vers = unreal.Vector(math.sin(a) * math.cos(h), -math.cos(a) * math.cos(h), math.sin(h))        # X est, Y sud
    dire(f"soleil : hauteur {haut:.1f}°, azimut {az:.1f}°")
    s = ajouter(unreal.DirectionalLight, 50000)
    s.set_actor_rotation((vers * -1).rotator(), False)
    c = s.light_component
    c.set_mobility(unreal.ComponentMobility.MOVABLE)
    for k, v in {"intensity": 100000.0, "atmosphere_sun_light": True, "light_source_angle": .53, "dynamic_shadow_distance_movable_light": 400000.0,
                 "cast_cloud_shadows": True, "cloud_shadow_strength": .85, "cloud_shadow_extent": 40.0, "cloud_shadow_map_resolution_scale": 2.0}.items():
        c.set_editor_property(k, v)
    ajouter(unreal.SkyAtmosphere)
    l = ajouter(unreal.SkyLight, 50000).light_component
    l.set_mobility(unreal.ComponentMobility.MOVABLE)
    l.set_editor_property("real_time_capture", True)
    l.set_editor_property("intensity", 1.25)              # un appareil photo débouche un peu les ombres
    # Chaussée à l'ombre, bleu sur rouge : 0,96 sur 23 vues de rue (0,79 à 1,09), 1,25 à 1,38 dans la maquette. Le ciel du moteur éclaire trop bleu.
    l.set_editor_property("light_color", unreal.Color(r=TEINTE_CIEL[0], g=TEINTE_CIEL[1], b=TEINTE_CIEL[2], a=255))

    d = f"{DOSSIER}/Ciel"
    carte = texture(TRAVAIL_UE / "ciel" / "T_Nuages_Carte.png", d, "masques")
    bruit = volume(texture(TRAVAIL_UE / "ciel" / "T_Nuages_Bruit.png", d, "masques"), d)
    n = ajouter(unreal.VolumetricCloud).get_component_by_class(unreal.VolumetricCloudComponent)
    m = matiere(carte, bruit)
    for k, v in {"material": m, "layer_bottom_altitude": BASE, "layer_height": EPAISSEUR, "tracing_start_max_distance": 120.0, "tracing_max_distance": 45.0,
                 "view_sample_count_scale": 2.6}.items():
        n.set_editor_property(k, v)
    dire(f"nuages : {n.get_editor_property('material')}, mobilité {n.get_editor_property('mobility')}")

    e = ajouter(unreal.StaticMeshActor)
    e.set_editor_property("tags", ["etape_ciel", "Etoiles"])
    e.set_actor_label("Etoiles")
    q = e.static_mesh_component
    q.set_mobility(unreal.ComponentMobility.MOVABLE)
    boule = unreal.load_asset("/Engine/EngineSky/SM_SkySphere")
    q.set_static_mesh(boule)
    q.set_material(0, dome())
    r = boule.get_bounds().sphere_radius
    e.set_actor_scale3d(unreal.Vector(*[2.5e7 / r] * 3))      # 250 km : derrière les derniers nuages
    q.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    q.set_cast_shadow(False)
    e.set_actor_hidden_in_game(True)

    # Pas de brume en plus : SkyAtmosphere voile déjà les lointains, et Moorea disparaissait.
    p = ajouter(unreal.PostProcessVolume)
    p.set_editor_property("unbound", True)
    r = p.get_editor_property("settings")
    # Réglé sur les vues de rue de 2019 (45_facades.py comparer) : un appareil d'aujourd'hui débouche les ombres et retient les blancs, zone par zone.
    for k, v in {"auto_exposure_bias": .15, "local_exposure_shadow_contrast_scale": .62, "local_exposure_highlight_contrast_scale": .80,
                 "local_exposure_detail_strength": 1.0, "auto_exposure_min_brightness": 10.5, "auto_exposure_max_brightness": 15.5,
                 # Le rendu d'un appareil photo : contraste et couleurs un peu poussés. TahitiCiel.cpp règle la balance des blancs selon l'heure.
                 "color_saturation": unreal.Vector4(1, 1, 1, 1.13), "color_contrast": unreal.Vector4(1, 1, 1, 1.0), "white_temp": 6500.0,
                 "color_gain": unreal.Vector4(1, 1, 1, 1),
                 "color_gain_shadows": unreal.Vector4(1, 1, 1, 1), "color_saturation_shadows": unreal.Vector4(1, 1, 1, 1), "color_correction_shadows_max": .22}.items():       # réglé par TahitiCiel.cpp
        r.set_editor_property("override_" + k, True)
        r.set_editor_property(k, v)
    p.set_editor_property("settings", r)
