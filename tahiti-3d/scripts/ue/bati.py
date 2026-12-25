"""Étape « bati » : tuiles de bâtiments et matière des façades.

Les volumes et la couleur des toits sont mesurés. Les façades sont de l'habillage : étages, fenêtres, balcons et peintures sont déduits
de la hauteur, de la surface et du zonage (33_batiments.py), puis tirés au sort. Les immeubles vus sur des photos libres ont une fiche
(45_facades.py), comme les cuves et les réservoirs, dont la tôle ou le béton sont déduits. Toutes disparaissent dans la vue Provenance.
"""
import json
from pathlib import Path

import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F3, MP, collection, dire, eal, enregistrer, hlsl, importer, lampes, lire_texture, noeud, refaire_matiere, sortir, terminer
from .sol import PAL_BATI, communs, grains, palette, uv_grain

FACADE = """
#define BANDE(x, a, b, w) (saturate(((x) - (a)) / (w) + 0.5) - saturate(((x) - (b)) / (w) + 0.5))
// En nombres entiers : 87_volumes.py refait exactement le même tirage pour poser appuis et balcons au bon endroit
#define MELANGE(v) (uint(int(floor((v).x * 16.0 + 0.5))) * 374761393u + uint(int(floor((v).y * 16.0 + 0.5))) * 668265263u + uint(Teinte * 255.0 + 0.5) * 2246822519u)
#define HASARD(v) (float(((MELANGE(v) ^ (MELANGE(v) >> 13)) * 1274126177u) >> 16) / 65536.0)

// Repère du mur : le long, vers le haut, vers l'intérieur. Tout est en mètres.
float3 Long = float3(NM.y, -NM.x, 0.0);
float3 Vue = normalize(P - Cam);
float3 D = float3(dot(Vue, Long), Vue.z, max(-dot(Vue, NM), 0.03));
float Metres = Distance / 100.0;
float2 Px = Metres * 0.0010 / float2(max(D.z, 0.12), max(length(D.xz), 0.12));       // taille d'un pixel sur le mur
float L = Uv1.x, Rive = Uv1.y;
float2 W = Uv0;
float Pied = lerp(Uv2.x, Uv2.y, saturate(W.x / max(L, 0.01)));                          // le terrain devant le mur, lu à ses deux bouts
float Etages = max(round(Sommet.b * 255.0), 1.0);
int Marque = int(Type * 255.0 + 0.5);
int Genre = Marque / 60;                                                             // 0 maison, 1 immeuble, 2 atelier, 3 abri
int Reste = Marque - Genre * 60;                                                     // 1 mur à fiche, 2 mur à balcons (87_volumes.py), 3 les deux
int Fiche = (Reste & 1) != 0 ? int(Teinte * 255.0 + 0.5) : 0;                        // mur à fiche : la teinte n'est plus tirée au sort, c'est le numéro
float R1 = frac(Teinte * 157.7), R2 = frac(Teinte * 97.3 + 0.31), R3 = frac(Teinte * 61.1 + 0.67);

// Peinture : surtout des blancs et des crèmes, quelques couleurs
const float3 Murs[8] = {float3(.62, .59, .53), float3(.58, .52, .41), float3(.66, .65, .62), float3(.50, .46, .39), float3(.55, .47, .29),
                        float3(.50, .35, .27), float3(.40, .46, .37), float3(.39, .45, .48)};
const float3 Toles[4] = {float3(.52, .53, .52), float3(.30, .33, .34), float3(.17, .28, .22), float3(.18, .26, .37)};
float3 Peinture = Genre == 2 ? Toles[int(R1 * 3.99)] : Murs[int(pow(R1, 1.5) * 7.99)];
float3 Second = Peinture * 0.85;
int Style = 0;                                                                   // 1 fenêtres, 2 loggias à muret, 3 à barreaux, 4 bandeaux vitrés, 5 mur de verre, 6 aveugle, 7 bardage, 8 cuve
if (Fiche > 0)
{
    // Lue sur une photo, la couleur porte déjà la saturation de l'appareil : une part en est retirée, le rendu la remet
    Peinture = FICHES[Fiche].rgb; Peinture = lerp(dot(Peinture, float3(0.3, 0.6, 0.1)).xxx, Peinture, 0.72) * 0.92;
    Second = SECONDS[Fiche]; Second = lerp(dot(Second, float3(0.3, 0.6, 0.1)).xxx, Second, 0.72) * 0.92; Style = int(FICHES[Fiche].a + 0.5);
    R2 = Style == 1 ? 0.2 : Style == 4 ? 0.95 : 0.55; R3 = Style == 2 ? 0.2 : 0.8;
}
float Grain = lerp(1.0, Enduit.g * 2.0, 0.22 * saturate(1.0 - Metres / 120.0));
float Coulure = lerp(1.0, saturate(Usure.r * 2.0), 0.45);
float Bas = saturate((W.y - Pied) / 0.6);
// Sous les tropiques, l'eau du toit noircit le haut des murs : traînées sombres, plus marquées sur certains bâtiments
float Trainee = saturate(1.0 - (Rive - W.y) / 1.8) * smoothstep(0.62, 0.30, Usure.r) * (Genre == 2 ? 0.25 : lerp(0.25, 0.75, R3));
float3 C = Peinture * Grain * Coulure * lerp(0.62, 1.0, Bas) * lerp(float3(1.0, 1.0, 1.0), float3(0.34, 0.33, 0.30), Trainee);
float3 N = float3(0.0, 0.0, -1.0) + float3(NEnduit.xy * 0.12 * saturate(1.0 - Metres / 60.0), 0.0);
float Rug = 0.88, Ref = 0.35;
float3 Lum = 0.0;

if (Style == 8)
{
    // Cuve : viroles de tôle soudées tous les 2,4 m ; de place en place, un peu de rouille coule sous un cordon
    float V = W.y / 2.4, Net = saturate(1.0 - Px.y / 0.5), S = W.x / 0.4;
    float Tirage = HASARD(float2(floor(S), floor(V)));
    float Rouille = smoothstep(0.78, 1.0, Tirage) * sin(frac(S) * 3.1416) * pow(frac(V), lerp(6.0, 1.2, frac(Tirage * 97.0))) * saturate(1.0 - Px.x / 0.3) * 0.45;
    C = Peinture * lerp(1.0, Grain, 0.5) * lerp(0.80, 1.0, Bas) * (0.95 + 0.05 * HASARD(float2(3.0, floor(V))));
    C = lerp(C, float3(0.27, 0.15, 0.08), Rouille) * (1.0 - 0.20 * Net * BANDE(abs(V - round(V)) * 2.4, -1.0, 0.03, Px.y));
    N = float3(0.0, 0.0, -1.0); Rug = 0.45; Ref = 0.5;
}
else if (Genre == 2)
{
    // Bardage : nervures verticales tous les 25 cm
    float X = frac(W.x / 0.25);
    float Net = saturate(1.0 - Px.x / 0.08);
    float Creux = BANDE(X, 0.30, 0.70, 0.12);
    N.x += (BANDE(X, 0.22, 0.38, 0.05) - BANDE(X, 0.62, 0.78, 0.05)) * 0.55 * Net;
    C *= lerp(0.93, lerp(1.0, 0.80, Creux), Net);
    Rug = 0.5; Ref = 0.5;
}

// Découpage en étages et en travées
float Hf = Rive / Etages;
float Pas = Genre == 2 ? 6.5 : Genre == 1 ? lerp(2.9, 4.2, R2) : lerp(2.8, 3.8, R2);
float Nb = max(1.0, floor(L / Pas + 0.5));
float Wb = L / Nb;
float2 Id = float2(floor(W.x / Wb), floor(W.y / Hf));
float2 Q = W - Id * float2(Wb, Hf);
// Terrain en pente : le rez-de-chaussée est le premier niveau hors de terre, travée par travée ; une porte ne s'ouvre que si le sol est là
float PiedT = lerp(Uv2.x, Uv2.y, saturate((Id.x + 0.5) * Wb / max(L, 0.01)));
float Niveau = ceil((PiedT - 0.6) / Hf), Ecart = PiedT - Niveau * Hf;
bool Rdc = Id.y == Niveau, Seuil = Rdc && Ecart > -0.3;
bool Plein = L > 2.5 && Hf > 2.1 && Id.y >= Niveau && Id.y < Etages && Id.x >= 0.0 && Id.x < Nb;
Ecart = max(Ecart, 0.0);
float H1 = HASARD(Id + 0.5), H2 = HASARD(Id * 1.7 + 3.1), HB = HASARD(float2(floor(W.x / Wb), 7.0));

// Ouverture de la travée : largeur, hauteur, allège, profondeur, nature
float Large = 0.0, Haut = 0.0, Allege = 0.0, Fond = 0.10;
int Nature = 0;                                                                      // 1 fenêtre, 2 porte, 3 loggia, 4 vitrine, 5 rideau de fer
if (Plein)
{
    float Porte = HASARD(float2(L, 19.0)) < 0.55 ? floor(R3 * Nb) : -1.0;             // pas une porte sur chaque mur
    if (Style == 5 || Style == 6 || Style == 8) { Nature = 0; }
    else if (Genre == 0 || (Genre == 1 && R1 * 0.0 + R2 < 0.35))
    {
        Nature = 1; Large = min(Genre == 0 ? lerp(1.1, 1.9, H1) : 1.5, Wb - 0.6); Allege = 0.92; Haut = min(1.25, Hf - Allege - 0.3);
        if (Seuil && Id.x == Porte) { Nature = 2; Large = 0.95; Allege = Ecart + 0.02; Haut = min(2.1, Hf - Allege - 0.2); Fond = 0.14; }
        else if (H2 < 0.18) { Nature = 0; }
    }
    else if (Genre == 1)
    {
        if (R2 < 0.72) { Nature = 3; Large = Wb - 0.36; Allege = 0.0; Haut = Hf - 0.38; Fond = 1.45; }
        else { Nature = 1; Large = Wb - 0.16; Allege = 0.95; Haut = Hf - Allege - 0.55; Fond = 0.16; }
    }
    else if (Genre == 2)
    {
        if (Seuil && HB < 0.42 && Wb > 4.0) { Nature = 5; Large = min(4.2, Wb - 1.0); Allege = Ecart; Haut = min(4.2, Rive - PiedT - 0.7); Fond = 0.12; }
    }
    else if (Seuil && Id.x == Porte && L > 2.5) { Nature = 2; Large = 0.9; Allege = Ecart + 0.02; Haut = min(2.0, Hf - Allege - 0.15); }
    if (Genre == 1 && Seuil && Rive > 5.0 && Style != 6)
    {
        Nature = HB < 0.38 ? 5 : 4; Large = Wb - 0.34; Allege = Ecart + (Nature == 4 ? 0.16 : 0.0); Haut = min(2.75, Hf - 0.35) - Allege; Fond = 0.30;
        if (Hf * 1.0 > 0.0) { C = lerp(C, Peinture * 0.62, BANDE(W.y - Pied, -1.0, 0.45, Px.y)); }
    }
    if (Large < 0.4 || Haut < 0.4) { Nature = 0; }
}
if (Genre == 1 && Rive > 5.0 && Style != 6)
{
    float Joint = BANDE(abs(W.y - round(W.y / Hf) * Hf), -1.0, 0.09, Px.y);          // nez de dalle
    C = lerp(C, float3(0.50, 0.49, 0.46) * Grain * Coulure, Joint * 0.7 * step(0.5, round(W.y / Hf)));
}

if (Style == 4 && Plein && !Rdc && frac(Id.y * 0.5) > 0.25) { C = lerp(C, Second * Grain * Coulure, BANDE(Q.y, 0.0, 0.95, Px.y)); }
if (Style == 5 && Plein && !Seuil)
{
    // Mur de verre : trame de 1,5 m sur un demi-étage, vitrage à peine teinté qui renvoie le ciel
    float Tv = L / max(1.0, round(L / 1.5)), Th = Hf * 0.5;
    float M = max(BANDE(abs(frac(W.x / Tv + 0.5) - 0.5) * Tv, -1.0, 0.035, Px.x), BANDE(abs(frac(W.y / Th + 0.5) - 0.5) * Th, -1.0, 0.035, Px.y));
    float2 Case = floor(W / float2(Tv, Th));
    C = lerp(Second * lerp(0.75, 1.2, HASARD(Case)), Peinture, M);
    N = float3((HASARD(Case) - 0.5) * 0.012, (HASARD(Case + 3.7) - 0.5) * 0.012, -1.0);                                       // aucune vitre n'est posée tout à fait droit
    Rug = lerp(0.04, 0.4, M); Ref = lerp(1.0, 0.5, M);
    Lum = Nuit * step(0.7, HASARD(floor(W / float2(Tv * 3.0, Hf)))) * (1.0 - M) * float3(0.85, 0.92, 1.0) * 0.5;
}

if (Nature > 0)
{
    float X0 = (Wb - Large) * 0.5;
    float2 O = Q - float2(X0, Allege);
    float Trou = BANDE(O.x, 0.0, Large, Px.x) * BANDE(O.y, 0.0, Haut, Px.y);
    // Encadrement et appui
    float Cadre = BANDE(O.x, -0.09, Large + 0.09, Px.x) * BANDE(O.y, -0.09, Haut + 0.09, Px.y) - Trou;
    if (Genre == 0 && Nature == 1) { C = lerp(C, float3(0.62, 0.61, 0.58) * Coulure, saturate(Cadre) * 0.8); }
    // La pluie ruisselle de l'appui et salit le mur dessous, surtout aux deux bouts
    float Sous = saturate(-O.y / 0.05) * saturate(1.0 + O.y / lerp(0.7, 1.6, H2)) * BANDE(O.x, -0.10, Large + 0.10, 0.06 + Px.x);
    if (Nature == 1) { C *= 1.0 - 0.42 * Sous * smoothstep(0.62, 0.35, Usure.r + 0.12 * saturate(min(O.x, Large - O.x) / 0.3)); }

    // Où le regard touche l'intérieur du retrait
    float3 Inv = 1.0 / float3(abs(D.x) < 1e-3 ? (D.x > 0.0 ? 1e-3 : -1e-3) : D.x, abs(D.y) < 1e-3 ? (D.y > 0.0 ? 1e-3 : -1e-3) : D.y, D.z);
    float2 O2 = clamp(O, 0.002, float2(Large, Haut) - 0.002);
    float Tx = ((D.x > 0.0 ? Large : 0.0) - O2.x) * Inv.x, Ty = ((D.y > 0.0 ? Haut : 0.0) - O2.y) * Inv.y, Tz = Fond * Inv.z;
    float Tt = min(Tz, min(Tx, Ty));
    float3 T = float3(O2, 0.0) + D * Tt;
    float3 Ci = Peinture * 0.9; float3 Ni = float3(0.0, 0.0, -1.0); float RugI = 0.85, RefI = 0.35; float3 LumI = 0.0;
    float2 PxI = Px * (1.0 + Fond * 0.1);
    float Allume = step(1.0 - 0.38, H2) * Nuit;
    if (Tt < Tz - 1e-4)
    {
        Ni = Tx < Ty ? float3(D.x > 0.0 ? -1.0 : 1.0, 0.0, 0.0) : float3(0.0, D.y > 0.0 ? -1.0 : 1.0, 0.0);
        Ci *= Tx < Ty ? 0.85 : (D.y > 0.0 ? 1.0 : 0.6);
        LumI = Allume * float3(1.0, 0.72, 0.42) * 0.10 * step(0.5, Fond);
    }
    else
    {
        float2 B = T.xy;
        float3 Verre = lerp(float3(0.018, 0.022, 0.024), float3(0.30, 0.29, 0.26), step(0.62, H1) * 0.55);     // pièce sombre, ou rideau
        if (Nature == 1)
        {
            // Naco : lames de verre basculées, dans un cadre d'aluminium
            float Net = saturate(1.0 - PxI.y / 0.06);
            float Lame = frac(B.y / 0.15);
            float M = max(BANDE(abs(B.x - Large * 0.5), Large * 0.5 - 0.05, 9.0, PxI.x), BANDE(abs(B.y - Haut * 0.5), Haut * 0.5 - 0.05, 9.0, PxI.y));
            M = max(M, BANDE(abs(frac(B.x / (Large / max(1.0, round(Large / 0.75))) + 0.5) - 0.5) * 0.75, -1.0, 0.025, PxI.x));
            Ci = lerp(Verre * lerp(1.0, lerp(0.75, 1.5, Lame), Net), float3(0.55, 0.55, 0.53), M);
            Ni = normalize(float3(0.0, lerp(0.0, 0.32, Net) * (1.0 - M), -1.0));
            RugI = lerp(0.12, 0.45, M); RefI = lerp(0.6, 0.45, M);
            LumI = Allume * (1.0 - M) * lerp(float3(1.0, 0.66, 0.34), float3(0.85, 0.92, 1.0), step(0.7, H1)) * lerp(0.35, 1.0, Lame);
        }
        else if (Nature == 2)
        {
            const float3 Portes[4] = {float3(.22, .13, .07), float3(.55, .54, .51), float3(.12, .22, .18), float3(.14, .20, .32)};
            float Panneau = BANDE(abs(B.x - Large * 0.5), 0.10, Large * 0.5 - 0.12, PxI.x) * BANDE(abs(frac(B.y / (Haut * 0.5)) - 0.5), 0.0, 0.40, PxI.y);
            Ci = Portes[int(R3 * 3.99)] * lerp(0.8, 1.0, Panneau); RugI = 0.6;
        }
        else if (Nature == 3)
        {
            // Loggia : mur du fond et baie coulissante
            float Baie = BANDE(B.x, Large * 0.16, Large * 0.84, PxI.x) * BANDE(B.y, 0.04, min(2.12, Haut - 0.1), PxI.y);
            float Montant = max(BANDE(abs(B.x - Large * 0.5), -1.0, 0.035, PxI.x), BANDE(abs(abs(B.x - Large * 0.5) - Large * 0.34), -1.0, 0.04, PxI.x));
            Ci = lerp(Second, lerp(Verre, float3(0.52, 0.52, 0.50), Montant), Baie);
            RugI = lerp(0.85, 0.10, Baie * (1.0 - Montant)); RefI = lerp(0.35, 0.6, Baie);
            LumI = Allume * lerp(0.12, 1.0, Baie * (1.0 - Montant)) * float3(1.0, 0.70, 0.40);
        }
        else if (Nature == 4)
        {
            float Module = Large / max(1.0, round(Large / 1.5));
            float M = max(BANDE(abs(frac(B.x / Module + 0.5) - 0.5) * Module, -1.0, 0.03, PxI.x), BANDE(abs(B.y - Haut * 0.5), Haut * 0.5 - 0.06, 9.0, PxI.y));
            M = max(M, BANDE(abs(B.y - 2.15), -1.0, 0.03, PxI.y));
            Ci = lerp(float3(0.03, 0.035, 0.037) + 0.10 * H1 * saturate(1.0 - B.y / 1.4), float3(0.28, 0.28, 0.28), M);
            RugI = lerp(0.07, 0.4, M); RefI = 0.6;
            LumI = Nuit * step(0.45, H1) * (1.0 - M) * float3(1.0, 0.86, 0.68) * 1.4;
        }
        else
        {
            float Net = saturate(1.0 - PxI.y / 0.05);
            float S = B.y / 0.085 * 6.2831853;
            Ci = (H2 < 0.6 ? float3(0.42, 0.43, 0.43) : Toles[int(H1 * 3.99)]) * (1.0 + 0.12 * sin(S) * Net) * Coulure;
            Ni = normalize(float3(0.0, 0.40 * cos(S) * Net, -1.0)); RugI = 0.48; RefI = 0.5;
        }
    }
    // Le soleil entre-t-il jusque-là ? Les cartes d'ombre ne connaissent pas ce retrait.
    float Face = dot(Soleil, NM);
    float2 Sortie = T.xy + float2(dot(Soleil, Long), Soleil.z) * T.z / max(Face, 0.05);
    float Clair = BANDE(Sortie.x, 0.0, Large, 0.06 + PxI.x) * BANDE(Sortie.y, 0.0, Haut, 0.06 + PxI.y);
    Ci *= lerp(1.0, lerp(0.30, 1.0, Clair), saturate(Face * 6.0));
    Ci *= lerp(1.0, 0.72, saturate(T.z / 1.4));                                       // moins de ciel visible au fond

    if (Nature == 3 && !((Reste & 2) != 0 && Id.y > ceil((max(Uv2.x, Uv2.y) - 0.6) / Hf)))      // un vrai balcon a déjà le sien
    {
        // Garde-corps, au nu de la façade : muret, ou barreaux
        float Rampe = BANDE(O.y, 1.0, 1.06, Px.y);
        float Barreaux = R3 < 0.45 ? 1.0 : lerp(0.22, BANDE(abs(frac(O.x / 0.12) - 0.5), 0.40, 1.0, max(Px.x / 0.12, 0.01)), saturate(1.0 - Px.x / 0.05));
        float Garde = max(Rampe, Barreaux * BANDE(O.y, -1.0, 1.0, Px.y));
        Trou *= 1.0 - Garde;
        C = lerp(C, R3 < 0.45 || Fiche > 0 ? Peinture * Grain * Coulure : float3(0.40, 0.40, 0.39), Garde * BANDE(O.x, 0.0, Large, Px.x) * step(O.y, 1.06));
    }
    C = lerp(C, Ci, Trou);
    N = lerp(N, Ni, Trou);
    Rug = lerp(Rug, RugI, Trou);
    Ref = lerp(Ref, RefI, Trou);
    Lum = LumI * Trou;
}
Normale = lerp(normalize(Long * N.x + float3(0.0, 0.0, 1.0) * N.y - NM * N.z), NM, Provenance);
Rugosite = lerp(Rug, 0.9, Provenance);
Reflet = lerp(Ref, 0.2, Provenance);
Lumiere = (Lum * lerp(0.9, 4.5, H2) * lerp(0.55, 1.15, frac(Q.y / Hf)) + C * Lampes * 0.6 * saturate(1.0 - W.y / 9.0)) * (1.0 - Provenance);
return lerp(C, Origine, Provenance);
"""


def fiches():
    """Les fiches de façade, en tables de la matière."""
    f = [{"murs": [0, 0, 0], "second": [0, 0, 0], "style": 0}] + json.loads((PRODUITS / "facades.json").read_text(encoding="utf-8"))
    t = lambda k: ", ".join(k)
    return (f"const float4 FICHES[{len(f)}] = {{{t('float4({}, {}, {}, {})'.format(*x['murs'], x['style']) for x in f)}}};\n"
            f"const float3 SECONDS[{len(f)}] = {{{t('float3({}, {}, {})'.format(*x['second']) for x in f)}}};\n")


def matiere_mur(mpc, g):
    m = refaire_matiere("M_Mur")
    m.set_editor_property("tangent_space_normal", False)
    c = communs(m, mpc)
    e = {k: c[k] for k in ("P", "Provenance", "NM", "Teinte")} | {"Code": c["Sommet"]}
    s = noeud(m, unreal.MaterialExpressionVertexColor, -1200, -300)
    e["Sommet"], e["Type"] = (s, ""), (s, "A")       # la première broche ne porte que rouge, vert, bleu
    e["Cam"] = (noeud(m, unreal.MaterialExpressionCameraPositionWS, -1200, -200), "")
    e["Distance"] = (noeud(m, unreal.MaterialExpressionPixelDepth, -1200, -100), "")
    e["Soleil"] = (noeud(m, unreal.MaterialExpressionSkyAtmosphereLightDirection, -1200, 0), "")
    e["Nuit"] = (noeud(m, unreal.MaterialExpressionCollectionParameter, -1200, 100, collection=mpc, parameter_name="Nuit"), "")
    for i in range(3):
        e[f"Uv{i}"] = (noeud(m, unreal.MaterialExpressionTextureCoordinate, -1200, 200 + 100 * i, coordinate_index=i), "")
    f2 = unreal.CustomMaterialOutputType.CMOT_FLOAT2
    u = hlsl(m, "return Uv / 1.7;", {"Uv": e["Uv0"]}, rend=f2, x=-1700, y=700, nom="UV enduit")
    e["Enduit"] = (lire_texture(m, "Enduit", (u, ""), g["Enduit"][0], "detail", y=700, parametre=False), "RGBA")
    e["NEnduit"] = (lire_texture(m, "EnduitN", (u, ""), g["Enduit"][1], "normale", y=950, parametre=False), "RGB")
    u = hlsl(m, "return float2(Uv.x / 3.1 + Teinte * 7.0, Uv.y / 17.0);", {"Uv": e["Uv0"], "Teinte": c["Teinte"]}, rend=f2, x=-1700, y=1200, nom="UV coulures")
    e["Usure"] = (lire_texture(m, "Usure", (u, ""), g["Beton"][0], "detail", y=1200, parametre=False), "RGBA")
    e["Lampes"] = lampes(m)
    k = hlsl(m, palette(PAL_BATI, 60) + fiches() + FACADE, e, {"Rugosite": F1, "Reflet": F1, "Normale": F3, "Lumiere": F3}, nom="Façade")
    for a, p in (("return", MP.MP_BASE_COLOR), ("Rugosite", MP.MP_ROUGHNESS), ("Reflet", MP.MP_SPECULAR), ("Normale", MP.MP_NORMAL),
                 ("Lumiere", MP.MP_EMISSIVE_COLOR)):
        sortir(k, a, p)
    return terminer(m)


def matieres():
    return {"Toit": unreal.load_asset(f"{DOSSIER}/MI_Toit"), "Mur": matiere_mur(collection(), grains())}


def version(f):
    return f"{f.stat().st_size} {f.stat().st_mtime_ns}"


def refaire(genre, m, champ, pipe, tuiles, regler, lot=12):
    """Réimporte les tuiles d'un genre qui ont changé. Les acteurs de la carte gardent leur maillage, au même endroit."""
    faits = []
    liste = [t for t, g, _ in tuiles if g == genre]
    for k in range(0, len(liste), lot):
        en_cours = []
        for t in liste[k:k + lot]:
            f = PRODUITS / "gltf" / t["fichier"]
            chemin, marque = f"{DOSSIER}/{genre}/{f.stem}", version(f)
            s = unreal.load_asset(chemin) if eal.does_asset_exist(chemin) else None
            if s and eal.get_metadata_tag(s, "Source") == marque:
                continue
            importer(f, f"{DOSSIER}/{genre}", pipe)
            s = unreal.load_asset(chemin)
            assert isinstance(s, unreal.StaticMesh), f"{f.stem} : maillage absent"
            regler(s, m, champ)
            eal.set_metadata_tag(s, "Source", marque)
            en_cours.append(s)
        for s in en_cours:
            enregistrer(s)
        faits += [s.get_name() for s in en_cours]
        en_cours.clear()
        unreal.SystemLibrary.collect_garbage()
        if faits:
            dire(f"{genre} : {k + lot} / {len(liste)}")
    dire(f"{genre} : {len(faits)} tuiles refaites sur {len(liste)}")
