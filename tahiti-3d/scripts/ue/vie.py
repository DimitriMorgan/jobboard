"""Étape « vie » : véhicules sans leurs roues et roues seules (88_vie.py), passants (90_personnages.py). TahitiVie les pose et les fait bouger pendant la visite.

Un passant est un maillage simple : sa matière M_Passant déplace chaque sommet d'après la place de ses os, lue dans une image (vie_poses.bin).
Sa tenue (couleurs, étoffe, corpulence, objets portés) vient de douze nombres par personne, que TahitiVie remplit.
"""
import unreal
from commun import PRODUITS

from .base import DOSSIER, F2, F3, MP, dire, eal, enregistrer, hlsl, importer, instance, lampes, lire_texture, mel, noeud, refaire_matiere, relier, sortir, terminer, texture
from .habillage import modele, nanite

SOURCE, GENS = (PRODUITS / "modeles" / n for n in ("vie", "passants"))

# Jusqu'à quatre os par sommet, « numéro + poids ». L'image a trois points par os (une matrice 3 x 4) et une ligne par pose ; entre deux lignes, on mélange.
# Le premier numéro porte aussi l'état du sommet (tenues.py) : ce que la personne n'a pas sur elle est replié en un point.
SQUELETTE = """
#define POSE(X, Y) float3x4(Poses.Load(int3(X, Y, 0)), Poses.Load(int3((X) + 1, Y, 0)), Poses.Load(int3((X) + 2, Y, 0)))
// Combien chaque os prend de la corpulence : bassin, dos, cou, tête, puis à gauche et à droite épaule, bras, avant-bras, main, cuisse, mollet, pied, orteils, doigts
static const float AMPLEUR[44] = {1, 1.2, 1.1, .75, .35, .10, .4, .5, .25, 0, .75, .35, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, .4, .5, .25, 0, .75, .35, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
float4 E = float4(Os, Os2);
int Etat = int(E.x / 64.0), Objets = int(Tenue);
E.x -= 64.0 * Etat;
// L'étoffe du paréo tourne autour des jambes ; ailleurs, elle suit l'image du vêtement
Etoffe = Etat == 7 ? float2(atan2(P.y, P.x) * 0.4774648, -P.z / 34.0) : Place * 5.4;
Normale = N;
Tangente = T;
[branch] if (Etat == 8 ? (Objets & 64) != 0 : Etat > 0 && ((Objets >> (Etat - 1)) & 1) == 0) return -P;
float3x4 M = 0;
float Somme = 0, Gros = 0;
int A = int(Marche), B = int(Debout);
for (int i = 0; i < 4; i++)
{
    float K = floor(E[i]), W = E[i] - K;
    [branch] if (W > 0.004)
    {
        int X = int(K) * 3;
        [branch] if (Fondu < 0.999) M += W * (1.0 - Fondu) * lerp(POSE(X, A), POSE(X, A + 1), Marche - A);
        [branch] if (Fondu > 0.001) M += W * Fondu * lerp(POSE(X, B), POSE(X, B + 1), Debout - B);
        Somme += W;
        Gros += W * AMPLEUR[int(K)];
    }
}
M /= max(Somme, 0.001);
#undef POSE
float Ventre = exp(-Square((P.z - 104.0) / 11.0)) * saturate(N.x);
float3 Q = P + (Etat == 0 || Etat >= 7 ? N * (frac(Tenue) - 0.3) * Gros / max(Somme, 0.001) * (4.5 + 4.5 * Ventre) : 0.0);
Normale = mul((float3x3)M, N);
Tangente = mul((float3x3)M, T);
return mul(M, float4(Q, 1.0)) - P;
"""
PIXEL = """
float3 Nw = normalize(N), Tw = normalize(T - Nw * dot(T, Nw));
float Signe = dot(cross(Parameters.TangentToWorld[2], Parameters.TangentToWorld[0]), Parameters.TangentToWorld[1]) < 0.0 ? -1.0 : 1.0;
Nw *= Parameters.TwoSidedSign;
Normale = normalize(Tw * Relief.x + cross(Nw, Tw) * Signe * Relief.y + Nw * Relief.z);
// L'image est grise (un quart) dans chaque zone : on y met la couleur de la personne. Zones : haut, bas, peau, cheveux
#define TON(X) Square(fmod(floor((X) / float3(1.0, 128.0, 16384.0)), 128.0) / 127.0)
#define DESSIN(M) (M < 0.5 ? 0.0 : M < 1.5 ? saturate(Motifs.r + 0.5 * Motifs.g) : M < 2.5 ? Motifs.b : Motifs.a)
float3 Second = TON(Dessin), C = Couleur * saturate(1.0 - dot(Zones, 1.0));
float MotifHaut = floor(Haut / 2097152.0), MotifBas = floor(Bas / 2097152.0);
C += Zones.r * saturate(Couleur * 4.0 * lerp(TON(Haut), Second, DESSIN(MotifHaut)));
C += Zones.g * saturate(Couleur * 4.0 * lerp(TON(Bas), Second, DESSIN(MotifBas)));
C += Zones.b * saturate(Couleur * 4.0 * TON(Peau));
C += Zones.a * saturate(Couleur * 4.0 * TON(Cheveux));
#undef TON
#undef DESSIN
Lumiere = C * Lampes * 0.6;
return C;
"""


def matiere_passant(meches):
    """meches : cheveux et cils, découpés dans une image à fond transparent."""
    m = refaire_matiere("M_Passant_Meches" if meches else "M_Passant")
    m.set_editor_property("tangent_space_normal", False)
    m.set_editor_property("two_sided", meches)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED if meches else unreal.BlendMode.BLEND_OPAQUE)
    s, t = unreal.MaterialVectorCoordTransformSource, unreal.MaterialVectorCoordTransform

    def donnee(k):
        """Une ligne de l'image des poses, maintenant et à l'image d'avant : les mouvements sont nets."""
        e = noeud(m, unreal.MaterialExpressionPreviousFrameSwitch, -1500, 120 * k)
        for i, nom in enumerate(mel.get_material_expression_input_names(e)):
            relier(noeud(m, unreal.MaterialExpressionPerInstanceCustomData, -1800, 120 * k + 50 * i, data_index=2 * k + i, const_default_value=0.), "", e, nom)
        return e, ""

    def vecteur(e, de, vers, y):
        x = noeud(m, unreal.MaterialExpressionTransform, -200, y, transform_source_type=de, transform_type=vers)
        relier(*e, x, "")
        return x, ""
    personne = lambda k, x=-600: (noeud(m, unreal.MaterialExpressionPerInstanceCustomData, x, 1900 + 60 * k, data_index=k, const_default_value=0.), "")
    poses = noeud(m, unreal.MaterialExpressionTextureObjectParameter, -1500, 700, parameter_name="Poses", texture=unreal.load_asset(f"{DOSSIER}/Mer/T_Vagues_Vent"),
                  sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    uv = {n: (noeud(m, unreal.MaterialExpressionTextureCoordinate, -1500, 400 + 100 * i, coordinate_index=i), "") for i, n in ((0, "Place"), (1, "Os"), (2, "Os2"))}
    tangente = vecteur((noeud(m, unreal.MaterialExpressionVertexTangentWS, -1500, 1000), ""), s.TRANSFORMSOURCE_WORLD, t.TRANSFORM_INSTANCE, 1000)
    k = hlsl(m, SQUELETTE, uv | {"Marche": donnee(0), "Debout": donnee(1), "Fondu": donnee(2), "Poses": (poses, ""), "P": (noeud(m, unreal.MaterialExpressionPreSkinnedPosition, -1500, 800), ""),
             "N": (noeud(m, unreal.MaterialExpressionPreSkinnedNormal, -1500, 900), ""), "T": tangente, "Tenue": personne(6, -1800)}, {"Normale": F3, "Tangente": F3, "Etoffe": F2}, x=-900, y=400, nom="Squelette")
    sortir(vecteur((k, "return"), s.TRANSFORMSOURCE_INSTANCE, t.TRANSFORM_WORLD, 400)[0], "", MP.MP_WORLD_POSITION_OFFSET)

    def au_pixel(e, y):
        i = noeud(m, unreal.MaterialExpressionVertexInterpolator, 0, y)
        relier(*e, i, "VS")
        return i, "PS"
    c = lire_texture(m, "Couleur", None, unreal.load_asset(f"{DOSSIER}/Vie/T_f01_{'opacity' if meches else 'body'}_color"), "couleur", y=1500)
    if meches:                                               # tout est cheveux
        relief = noeud(m, unreal.MaterialExpressionConstant3Vector, -600, 1700, constant=unreal.LinearColor(0, 0, 1)), ""
        zones = noeud(m, unreal.MaterialExpressionConstant4Vector, -600, 1800, constant=unreal.LinearColor(0, 0, 0, 1)), ""
        motifs = noeud(m, unreal.MaterialExpressionConstant4Vector, -600, 1850, constant=unreal.LinearColor(0, 0, 0, 0)), ""
    else:
        relief = lire_texture(m, "Relief", None, unreal.load_asset(f"{DOSSIER}/Vie/T_f01_body_normal"), "normale", y=1700), "RGB"
        zones = lire_texture(m, "Zones", None, unreal.load_asset(f"{DOSSIER}/Vie/T_f01_body_zones"), "detail", y=2700), "RGBA"
        motifs = lire_texture(m, "Motifs", au_pixel((k, "Etoffe"), 1200), unreal.load_asset(f"{DOSSIER}/Vie/T_etoffes"), "detail", y=2900), "RGBA"
    q = hlsl(m, PIXEL, {"N": au_pixel(vecteur((k, "Normale"), s.TRANSFORMSOURCE_INSTANCE, t.TRANSFORM_WORLD, 600), 600), "T": au_pixel(vecteur((k, "Tangente"), s.TRANSFORMSOURCE_INSTANCE, t.TRANSFORM_WORLD, 800), 800),
             "Couleur": (c, "RGB"), "Relief": relief, "Zones": zones, "Motifs": motifs, "Lampes": lampes(m)} | {n: personne(i) for i, n in enumerate(("Haut", "Bas", "Peau", "Cheveux", "Dessin"), 7)}, {"Normale": F3, "Lumiere": F3}, x=400, y=900, nom="Passant")
    sortir(q, "return", MP.MP_BASE_COLOR)
    sortir(q, "Normale", MP.MP_NORMAL)
    sortir(q, "Lumiere", MP.MP_EMISSIVE_COLOR)
    if meches:
        sortir(c, "A", MP.MP_OPACITY_MASK)
    sortir(noeud(m, unreal.MaterialExpressionScalarParameter, 400, 1300, parameter_name="Rugosite", default_value=.8), "", MP.MP_ROUGHNESS)
    sortir(noeud(m, unreal.MaterialExpressionConstant, 400, 1400, r=.35), "", MP.MP_SPECULAR)
    mel.set_material_usage(m, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
    return terminer(m)


def passant(f, habits, pipe):
    """Maillage d'un personnage : ni Nanite, ni compression de ses numéros d'os."""
    chemin, q = f"{DOSSIER}/Vie/SM_{f.stem}", f.stat()
    marque = f"{q.st_size} {q.st_mtime_ns} v2"
    if eal.does_asset_exist(chemin) and eal.get_metadata_tag(unreal.load_asset(chemin), "Source") == marque:
        s, neuf = unreal.load_asset(chemin), False
    else:
        importer(f, f"{DOSSIER}/Vie", pipe)
        if eal.does_asset_exist(chemin):
            eal.delete_asset(chemin)
        assert eal.rename_asset(f"{DOSSIER}/Vie/{f.stem}", chemin), f"renommage refusé : {f.stem}"
        s, neuf = unreal.load_asset(chemin), True
        nanite(s, 1., actif=False)
        e = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
        c = e.get_lod_build_settings(s, 0)
        c.use_full_precision_u_vs, c.generate_lightmap_u_vs, c.recompute_normals = True, False, False
        e.set_lod_build_settings(s, 0, c)
        eal.set_metadata_tag(s, "Source", marque)
    for i, x in enumerate(s.static_materials):
        if x.material_interface != habits[str(x.material_slot_name)]:
            s.set_material(i, habits[str(x.material_slot_name)])
            neuf = True
    return s if neuf else None


def faire(acteurs, pipe):
    faits = []
    for f in sorted(SOURCE.glob("*_corps.glb")) + sorted(SOURCE.glob("*_roue.glb")):
        nom = f.stem.rsplit("_", 1)[0]
        habits = {n: unreal.load_asset(f"{DOSSIER}/Objets/MI_vehicule_{n}") for n in ("Peinture", "Sombre", "Metal", "Clair", "Lampe")}
        habits["Verre"] = unreal.load_asset(f"{DOSSIER}/Objets/MI_conduite_{nom}")
        assert all(habits.values()), "matières des véhicules absentes : importer d'abord l'étape « habillage »"
        faits.append(modele(f, "Vie", f.stem, habits, pipe))
    images = {f.stem: texture(f, f"{DOSSIER}/Vie", "normale" if f.stem.endswith("normal") else "detail" if f.stem.endswith(("zones", "etoffes")) else "couleur", entiere=False) for f in sorted(GENS.glob("T_*.png"))}
    corps, meches = matiere_passant(False), matiere_passant(True)
    for f in sorted(GENS.glob("*.glb")):
        n, habits = f.stem, {}
        for partie, rugosite in (("body", .82), ("head", .62)):
            habits[partie] = instance(f"Vie/MI_{n}_{partie}", corps, {"Couleur": images[f"T_{n}_{partie}_color"], "Relief": images[f"T_{n}_{partie}_normal"], "Zones": images[f"T_{n}_{partie}_zones"]}, nombres={"Rugosite": rugosite})
        if f"T_{n}_opacity_color" in images:
            habits["opacity"] = instance(f"Vie/MI_{n}_opacity", meches, {"Couleur": images[f"T_{n}_opacity_color"]}, nombres={"Rugosite": .6})
        faits.append(passant(f, habits, pipe))
    faits = [s for s in faits if s]
    for s in faits:
        enregistrer(s)
    dire(f"vie : {len(faits)} maillages refaits, {len(images)} images")
