"""Étape « bati » : tuiles de bâtiments et matière des façades.

Les volumes et la couleur des toits sont mesurés. Les façades sont de l'habillage : étages, fenêtres, balcons et peintures sont déduits
de la hauteur, de la surface et du zonage (33_batiments.py), puis tirés au sort. Les immeubles vus sur des photos libres ont une fiche
(45_facades.py), comme les cuves et les réservoirs, dont la tôle ou le béton sont déduits. Toutes disparaissent dans la vue Provenance.
Derrière les vitres, une pièce calculée sans géométrie ; sur les murs, un âge tiré au sort par bâtiment : images de 93_bati_images.py.
"""
import json
from pathlib import Path

import unreal
from commun import PRODUITS

from .base import DOSSIER, F1, F3, MP, TRAVAIL_UE, collection, dire, eal, enregistrer, hlsl, importer, lampes, lire_texture, noeud, refaire_matiere, sortir, terminer, texture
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
const float3 ECLATS[3] = {float3(1.0, 0.74, 0.46), float3(1.0, 0.90, 0.76), float3(0.84, 0.93, 1.0)};             // lumières de boutique, comme dans 96_nuit.py
const float3 Toles[4] = {float3(.52, .53, .52), float3(.30, .33, .34), float3(.17, .28, .22), float3(.18, .26, .37)};
float3 Peinture = Genre == 2 ? Toles[int(R1 * 3.99)] : Murs[int(pow(R1, 1.5) * 7.99)];
float3 Second = Peinture * 0.85;
int Bas = 0;                                                                     // rez-de-chaussée d'un immeuble : 0 au hasard, 1 vitrines, 2 rideaux, 3 comme les étages, 4 ouvert
int Style = 0;                                                                   // 1 fenêtres, 2 loggias à muret, 3 à barreaux, 4 bandeaux vitrés, 5 mur de verre, 6 aveugle, 7 bardage, 8 cuve
if (Fiche > 0)
{
    // Lue sur une photo, la couleur porte déjà la saturation de l'appareil : une part en est retirée, le rendu la remet
    Peinture = FICHES[Fiche].rgb; Peinture = lerp(dot(Peinture, float3(0.3, 0.6, 0.1)).xxx, Peinture, 0.72) * 0.92;
    Second = SECONDS[Fiche]; Second = lerp(dot(Second, float3(0.3, 0.6, 0.1)).xxx, Second, 0.72) * 0.92; Style = int(FICHES[Fiche].a + 0.01); Bas = int(frac(FICHES[Fiche].a + 0.01) * 8.0);
    R2 = Style == 1 ? 0.2 : Style == 4 ? 0.95 : 0.55; R3 = Style == 2 ? 0.2 : 0.8;
}
float Grain = lerp(1.0, Enduit.g * 2.0, 0.22 * saturate(1.0 - Metres / 120.0));
// Vieillissement : un bâtiment sur trois est propre, un sur dix très abîmé ; le même mur n'est jamais sale partout.
// Sale : coulures, moisissures, fissures, plages de peinture, à 4 m par image. Vaste : la même image à 19 m, pour que rien ne se répète.
float Age = AGES[Fiche] >= 0.0 ? AGES[Fiche] : saturate(0.04 + 1.05 * pow(frac(Teinte * 311.7 + 0.17), 2.2));
float Hf = max(Rive, 0.1) / Etages, Sol = W.y - Pied;
float Coulure = 0.96 + (0.10 + 0.22 * Age) * (0.5 - Sale.r) + 0.10 * (Vaste.g - 0.5);
#define FILETS(part, doux) smoothstep(1.0 - (part) - (doux), 1.0 - (part) + (doux), Sale.r)
const float3 Suie = float3(0.30, 0.295, 0.265), Boue = float3(0.27, 0.215, 0.155);
// Sous les tropiques, l'eau du toit noircit le haut des murs, puis file sous chaque nez de dalle
float Haute = saturate(1.0 - (Rive - W.y) / ((0.35 + 3.6 * Age) * (0.35 + 1.3 * Vaste.g)));
float Dalle = Genre == 1 ? saturate(1.0 - (ceil(W.y / Hf) * Hf - 0.09 - W.y) / ((0.15 + 1.1 * Age) * (0.3 + 1.4 * Vaste.a))) : 0.0;
float Trainee = saturate(FILETS(Haute * (0.10 + 0.72 * Age), 0.24) * (0.30 + 0.70 * Haute) + 0.6 * FILETS(Dalle * (0.05 + 0.60 * Age), 0.22) * Dalle) * (Genre == 2 ? 0.35 : 0.85) * (0.50 + 0.50 * smoothstep(0.15, 0.80, Vaste.g));
// Moisissures : plus au sud, qui ne sèche pas, au pied et sous le toit
float Part = Age * (0.04 + 0.16 * saturate(0.5 + NM.y) + 0.30 * Haute + 0.30 * saturate(1.0 - Sol / 1.1)) * (Genre == 2 ? 0.3 : 1.0);
float Seuil0 = 1.0 - sqrt(Part * 0.45), Moisi = smoothstep(Seuil0 - 0.11, Seuil0 + 0.20, 0.65 * Sale.g + 0.35 * Vaste.g);
// Éclaboussures : la terre rejaillit sur 20 à 80 cm
float Splash = saturate(1.0 - Sol / (0.12 + 0.35 * Vaste.a + (0.10 + 0.35 * Age) * Sale.g)) * (0.30 + 0.55 * Age);
float Passe = smoothstep(0.35, 0.95, Vaste.a) * (0.08 + 0.42 * Age);
float3 C = lerp(Peinture, dot(Peinture, float3(0.3, 0.6, 0.1)) * float3(1.13, 1.12, 1.08), Passe);
// Reprises de peinture : des rectangles au rouleau, à portée de bras, jamais tout à fait du bon ton
float2 Carre = float2(floor(W.x / 3.7), floor(Sol / 1.45)), Dans = float2(frac(W.x / 3.7) * 3.7, frac(Sol / 1.45) * 1.45);
float Ra = HASARD(Carre * 1.3 + 41.0), Rb = HASARD(Carre * 1.7 + 53.0);
float Reprise = Genre < 2 && Carre.y < 2.0 && Ra < 0.05 + 0.22 * Age
              ? BANDE(Dans.x + 0.05 * Sale.a, 0.25, 1.7 + 1.7 * Rb, 0.02 + Px.x) * BANDE(Dans.y + 0.05 * Sale.g, 0.10, 0.75 + 0.6 * frac(Rb * 7.0), 0.02 + Px.y) : 0.0;
C = lerp(C, Peinture * lerp(0.88, 1.13, frac(Rb * 31.0)) + 0.02 * frac(Rb * 57.0), Reprise);
// Peinture qui s'écaille sur les plus vieux : l'enduit gris reparaît
float Ecaille = saturate((Age - 0.50) * 2.2) * 0.20 * (0.25 + Haute + 0.8 * saturate(1.0 - Sol / 1.3)) * (Genre == 2 ? 0.0 : 1.0);
float Nu = smoothstep(Ecaille + 0.012, Ecaille - 0.012, 0.75 * Sale.a + 0.25 * Vaste.a) * step(0.004, Ecaille);
C = lerp(C, float3(0.40, 0.385, 0.345) * (0.8 + 0.4 * Sale.g), Nu * 0.9);
C *= Grain * Coulure * lerp(1.0, Suie, Trainee * (1.0 - 0.6 * Reprise)) * lerp(1.0, float3(0.36, 0.375, 0.32), Moisi * 0.72 * (1.0 - 0.7 * Reprise));
C = lerp(C, Boue * Grain, Splash);
C *= 1.0 - 0.60 * saturate(Sale.b * 1.6) * saturate(1.0 - Metres / 35.0) * step(0.22, Age) * saturate(Vaste.g * 3.0 - 1.2) * (Genre == 2 ? 0.0 : 1.0);
float3 N = float3(0.0, 0.0, -1.0) + float3(NEnduit.xy * 0.12 * saturate(1.0 - Metres / 60.0), 0.0);
float Rug = 0.88, Ref = 0.35;
float3 Lum = 0.0, Plus = 0.0;
float Abri = 1.0;

if (Style == 8)
{
    // Cuve : viroles de tôle soudées tous les 2,4 m ; de place en place, un peu de rouille coule sous un cordon
    float V = W.y / 2.4, Net = saturate(1.0 - Px.y / 0.5), S = W.x / 0.4;
    float Tirage = HASARD(float2(floor(S), floor(V)));
    float Rouille = smoothstep(0.78, 1.0, Tirage) * sin(frac(S) * 3.1416) * pow(frac(V), lerp(6.0, 1.2, frac(Tirage * 97.0))) * saturate(1.0 - Px.x / 0.3) * 0.45;
    C = Peinture * lerp(1.0, Grain, 0.5) * lerp(0.80, 1.0, saturate(Sol / 0.6)) * (0.95 + 0.05 * HASARD(float2(3.0, floor(V))));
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
    // Rouille : elle part des rives et du pied de tôle
    float Rouille = FILETS(0.015 + Age * (0.05 + 0.40 * saturate(Haute * 0.7 + saturate(1.0 - Sol / 0.8))), 0.05);
    C = lerp(C, float3(0.21, 0.105, 0.055) * (0.6 + 0.8 * Sale.g), Rouille * 0.8);
    Rug = 0.5; Ref = 0.5;
}

// Découpage en étages et en travées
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
    if ((Genre == 1 || Genre == 2) && Seuil && Style != 6 && Bas == 4)
    {
        Nature = 3; Large = Wb - 0.5; Allege = Ecart; Haut = min(3.2, Hf - 0.45) - Allege; Fond = 1.45;
    }
    else if (Genre == 1 && Seuil && (Rive > 5.0 || Bas > 0) && Style != 6 && Bas < 3)
    {
        Nature = Bas == 2 || (Bas == 0 && HB < 0.38) ? 5 : 4; Large = Wb - 0.34; Allege = Ecart + (Nature == 4 ? 0.16 : 0.0); Haut = min(2.75, Hf - 0.35) - Allege; Fond = 0.30;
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
    float Store = step(HASARD(Case * float2(1.0, 0.5) + 17.0), 0.28) * BANDE(frac(W.y / Hf), HASARD(Case * float2(1.0, 0.5) + 29.0), 9.0, Px.y / Hf);
    C = lerp(lerp(Second * lerp(0.75, 1.2, HASARD(Case)), float3(0.30, 0.31, 0.31), Store * 0.45), Peinture, M);
    N = float3((HASARD(Case) - 0.5) * 0.012, (HASARD(Case + 3.7) - 0.5) * 0.012, -1.0);                                       // aucune vitre n'est posée tout à fait droit
    Rug = lerp(0.04, 0.4, M); Ref = lerp(1.0, 0.5, M);
    // La nuit, un plateau allumé se lit à son plafond et à ses rampes de tubes, vus à travers la vitre ; un store les cache
    float Hp = HASARD(floor(W / float2(Tv * 4.0, Hf)) + 13.0), Yh = Hf - frac(W.y / Hf) * Hf;
    float Zp = D.y > 0.02 ? Yh * D.z / D.y : 99.0, Fuit = saturate(1.0 - Zp / 9.0);
    float Tubes = BANDE(frac(Zp / 2.3), 0.44, 0.56, 0.02 + Px.y * 2.0) * step(0.18, frac(Zp * D.x / max(D.z, 0.1) / 1.6 + W.x / 1.6)) * saturate(1.0 - Px.y * 4.0);
    float Vu5 = lerp(D.y > 0.02 && Zp < 9.0 ? 0.30 + 0.45 * Fuit + 3.0 * Tubes * Fuit : 0.22 + 0.10 * saturate(1.0 - Yh / Hf), 0.34, Store);
    Lum = Nuit * step(1.0 - Bureaux, Hp) * (1.0 - M) * float3(0.88, 0.95, 1.0) * Vu5 * lerp(0.7, 1.5, frac(Hp * 41.0));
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
    if (Nature == 1)
    {
        float Bout = saturate(1.0 - min(O.x, Large - O.x) / 0.35);
        C *= lerp(1.0, Suie, 0.85 * Sous * FILETS(Sous * (0.10 + 0.60 * Age) * (0.6 + 0.6 * Bout), 0.16));
        // Le climatiseur goutte : même tirage que 87_volumes.py, qui le pose 78 cm sous l'appui
        if (Large > 0.9 && HASARD(float2(Id.x + 0.5, Id.y + 60.5)) < (Genre == 0 ? 0.10 : 0.22))
        {
            float Chute = saturate(1.0 - (-0.78 - O.y) / (0.5 + 1.8 * H1)) * step(O.y, -0.78);
            float Ecart2 = abs(O.x - Large * 0.5 - 0.22 + 0.03 * (Sale.a - 0.5));
            C *= lerp(1.0, float3(0.42, 0.36, 0.26), (0.55 + 0.35 * Age) * Chute * saturate(1.0 - Ecart2 / (0.035 + 0.05 * Sale.r + Px.x)));
        }
    }

    // Où le regard touche l'intérieur du retrait
    float3 Inv = 1.0 / float3(abs(D.x) < 1e-3 ? (D.x > 0.0 ? 1e-3 : -1e-3) : D.x, abs(D.y) < 1e-3 ? (D.y > 0.0 ? 1e-3 : -1e-3) : D.y, D.z);
    float2 O2 = clamp(O, 0.002, float2(Large, Haut) - 0.002);
    float Tx = ((D.x > 0.0 ? Large : 0.0) - O2.x) * Inv.x, Ty = ((D.y > 0.0 ? Haut : 0.0) - O2.y) * Inv.y, Tz = Fond * Inv.z;
    float Tt = min(Tz, min(Tx, Ty));
    float3 T = float3(O2, 0.0) + D * Tt;
    // La pièce derrière la vitre : rang dans l'atlas (-1 : pas de vitre), ce qui pend devant, profondeur, part de vitre, jour qui entre, lumière du soir et du jour
    int Salle = -1, Voile = -1;
    float Prof = 3.8, Glace = 0.0, Entree = 1.0, Allure = 0.0;
    float3 Soir = 0.0, Lueur = 0.0;
    float2 V0 = 0.0, V1 = float2(Large, Haut);                                                                                       // rectangle vitré
    float H3 = HASARD(Id * 1.3 + 11.5), H4 = HASARD(Id * 1.9 + 23.7), H5 = HASARD(Id * 2.3 + 37.3);
    float3 Ci = Peinture * 0.9; float3 Ni = float3(0.0, 0.0, -1.0); float RugI = 0.85, RefI = 0.35; float3 LumI = 0.0;
    float2 PxI = Px * (1.0 + Fond * 0.1);
    // Un logement s'allume seul ; dans un bureau, par plateaux de quatre travées. L'éclat et la couleur des lampes changent d'une pièce à l'autre.
    bool Plateau = Genre == 1 && (R2 >= 0.72 || Style == 4);
    float Allume = step(1.0 - (Plateau ? Bureaux : Foyers), Plateau ? HASARD(float2(floor(Id.x / 4.0) + 0.5, Id.y + 40.5)) : H2) * Nuit * lerp(0.8, 2.6, frac(H2 * 97.0)), Hc = frac(H1 * 53.0);
    float3 Chaud = Plateau ? float3(0.90, 0.97, 1.0) : Hc < 0.45 ? float3(1.0, 0.64, 0.33) : Hc < 0.68 ? float3(1.0, 0.82, 0.58) : Hc < 0.92 ? float3(0.88, 0.97, 1.0) : float3(0.16, 0.24, 0.50);
    // Le plafonnier d'une loggia, une fois sur deux ; sinon la seule lueur de la pièce
    float3 Lampe = T - float3(Large * 0.5, Haut - 0.08, 0.75), Porche = Allume * (frac(H2 * 53.0) < 0.5 ? 1.0 : 0.15) * Chaud * step(0.5, Fond) / (0.40 + dot(Lampe, Lampe));
    float Creuse = T.z;                                                                 // plus on s'enfonce, moins la rue éclaire
    if (Tt < Tz - 1e-4)
    {
        Ni = Tx < Ty ? float3(D.x > 0.0 ? -1.0 : 1.0, 0.0, 0.0) : float3(0.0, D.y > 0.0 ? -1.0 : 1.0, 0.0);
        Ci *= Tx < Ty ? 0.85 : (D.y > 0.0 ? 1.0 : 0.6);
        LumI = Porche * Ci;
    }
    else
    {
        float2 B = T.xy;
        if (Nature == 1)
        {
            float M = max(BANDE(abs(B.x - Large * 0.5), Large * 0.5 - 0.05, 9.0, PxI.x), BANDE(abs(B.y - Haut * 0.5), Haut * 0.5 - 0.05, 9.0, PxI.y));
            bool Bureau = Genre == 1 && (R2 >= 0.72 || Style == 4);
            Salle = Bureau ? 8 + int(H3 * 3.99) : int(H3 * 7.99);
            Voile = H4 < 0.56 ? (Bureau ? 8 : 0) + int(H4 / 0.56 * (Bureau ? 3.99 : 7.99)) : -1;
            Prof = Bureau ? 4.6 : 3.8;
            RefI = 0.6; Glace = 1.0;
            if (frac(Teinte * 211.3) < (Genre == 0 ? 0.55 : 0.30))
            {
                // Naco : lames de verre basculées, dans un cadre d'aluminium. Claires, dépolies, ou de tôle peinte selon la maison ; souvent entrouvertes.
                float Net = saturate(1.0 - PxI.y / 0.06), Sorte = frac(Teinte * 419.7);
                float Lame = frac(B.y / 0.15), Fente = H5 < 0.4 ? BANDE(Lame, -1.0, 0.26, PxI.y / 0.15) : BANDE(Lame, -1.0, 0.07, PxI.y / 0.15);
                M = max(M, BANDE(abs(frac(B.x / (Large / max(1.0, round(Large / 0.75))) + 0.5) - 0.5) * 0.75, -1.0, 0.025, PxI.x));
                float3 Lisse = Sorte < 0.45 ? float3(0.02, 0.024, 0.024) : Sorte < 0.80 ? float3(0.27, 0.29, 0.285) : float3(0.50, 0.49, 0.46);
                Allure = (Sorte < 0.45 ? 0.30 : Sorte < 0.80 ? 0.80 : 1.0) * (1.0 - lerp(H5 < 0.4 ? 0.26 : 0.07, Fente, Net));               // ce que la lame cache
                Ci = lerp(Lisse * lerp(1.0, lerp(0.70, 1.15, Lame), Net) * Coulure, float3(0.55, 0.55, 0.53), M);
                Ni = normalize(float3(0.0, lerp(0.0, 0.32, Net) * (1.0 - M) * (1.0 - Fente), -1.0));
                RugI = lerp(Sorte < 0.45 ? 0.12 : 0.30, 0.45, M); RefI = lerp(0.6, 0.08, Fente * Net * step(H5, 0.4) * (1.0 - M));
                Soir = Chaud * lerp(0.35, 1.0, Lame) * (Sorte < 0.80 ? 1.0 : 0.6);
            }
            else
            {
                // Coulissant : vantaux de 90 cm, l'un devant l'autre ; un sur huit est resté ouvert
                float Nv = max(2.0, round(Large / 0.95)), Vt = B.x / Large * Nv, Rang = floor(Vt);
                float Mv = BANDE(abs(Vt - round(Vt)) * Large / Nv, -1.0, 0.030, PxI.x);
                float Ouvert = H5 < 0.125 && Rang == 0.0 ? 1.0 : 0.0;
                M = max(M, Mv);
                M = max(M, BANDE(abs(B.y - Haut * 0.5), Haut * 0.5 - 0.085, 9.0, PxI.y) * (1.0 - Ouvert));
                Allure = 0.06 + 0.10 * Sale.a * Age;                                                                       // la poussière sur le verre
                float3 Alu = frac(Teinte * 83.1) < 0.7 ? float3(0.55, 0.55, 0.53) : frac(Teinte * 83.1) < 0.88 ? float3(0.09, 0.075, 0.06) : float3(0.30, 0.19, 0.10);
                Ci = lerp(float3(0.10, 0.10, 0.09), Alu, M) * lerp(1.0, 0.82, (1.0 - M) * fmod(Rang, 2.0));
                Ni = normalize(float3((H5 - 0.5) * 0.02 + (fmod(Rang, 2.0) - 0.5) * 0.012, (H4 - 0.5) * 0.012, -1.0));
                RugI = lerp(0.05 + 0.10 * Sale.a * Age, 0.42, M); RefI = lerp(0.65 * (1.0 - Ouvert), 0.45, M);
                Allure *= 1.0 - Ouvert; Soir = Chaud;
            }
            Glace = 1.0 - M;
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
            Ci = lerp(Second * Coulure, lerp(float3(0.10, 0.10, 0.09), float3(0.52, 0.52, 0.50), Montant), Baie);
            Salle = Style == 0 || Style == 2 || Style == 3 ? int(H3 * 7.99) : 8 + int(H3 * 3.99);
            Voile = H4 < 0.58 ? int(H4 / 0.58 * 7.99) : -1;
            Glace = Baie * (1.0 - Montant); Allure = 0.07; Entree = 0.6; Soir = Chaud;
            V0 = float2(Large * 0.16, 0.04); V1 = float2(Large * 0.84, min(2.12, Haut - 0.1));
            RugI = lerp(0.85, 0.10, Baie * (1.0 - Montant)); RefI = lerp(0.35, 0.6, Baie);
            LumI = Porche * Ci * (1.0 - Glace);
        }
        else if (Nature == 4)
        {
            float Module = Large / max(1.0, round(Large / 1.5));
            float M = max(BANDE(abs(frac(B.x / Module + 0.5) - 0.5) * Module, -1.0, 0.03, PxI.x), BANDE(abs(B.y - Haut * 0.5), Haut * 0.5 - 0.06, 9.0, PxI.y));
            M = max(M, BANDE(abs(B.y - 2.15), -1.0, 0.03, PxI.y));
            // Une porte par vitrine : montants plus larges, plinthe et barre de tirage
            float Vm = B.x / Module, Xm = abs(frac(Vm) - 0.5) * Module, Acces = floor(Vm) == floor(H5 * round(Large / Module)) ? step(B.y, 2.15) : 0.0;
            M = max(M, Acces * max(max(BANDE(Xm, Module * 0.5 - 0.11, 9.0, PxI.x), BANDE(B.y, -1.0, 0.24, PxI.y)), BANDE(B.y, 2.04, 9.0, PxI.y)));
            float Barre = Acces * BANDE(abs(frac(Vm) * Module - 0.20), -1.0, 0.016, PxI.x) * BANDE(B.y, 0.75, 1.45, PxI.y);
            float3 Alu = R3 < 0.55 ? float3(0.28, 0.28, 0.28) : R3 < 0.8 ? float3(0.045, 0.045, 0.045) : float3(0.55, 0.55, 0.53);
            Ci = lerp(lerp(float3(0.09, 0.09, 0.085), Alu, M), float3(0.52, 0.52, 0.50), Barre);
            M = max(M, Barre);
            RugI = lerp(0.05 + 0.06 * Sale.a, 0.4, M); RefI = lerp(0.65, 0.5, M);
            // Le commerce : profond de 7 m, éclairé même de jour quand il est ouvert
            float Carreau = floor(B.x / max(Large / max(1.0, round(Large / Haut)), 0.1)), Hv = HASARD(Id * 1.1 + float2(5.0, 71.0));
            Salle = 12 + int(H3 * 3.99); Prof = 7.0; Glace = 1.0 - M; Allure = 0.05;
            // Des affichettes sur un carreau d'une vitrine sur trois, un étalage sur une sur huit
            Voile = H1 < 0.10 ? 15 : Hv < 0.33 && Carreau == floor(Hv / 0.3301 * max(1.0, round(Large / Haut))) ? 12 + int(frac(Hv * 97.0) * 1.99) : Hv > 0.875 ? 14 : -1;
            Soir = step(1.0 - Vitrines, H1) * ECLATS[int(frac(H1 * 37.0) * 2.99)] * lerp(1.1, 2.3, frac(H1 * 11.0));
            Lueur = step(0.18, H1) * float3(1.0, 0.93, 0.82) * lerp(50.0, 150.0, H4);
        }
        else
        {
            float Net = saturate(1.0 - PxI.y / 0.05);
            float S = B.y / 0.085 * 6.2831853;
            Ci = (H2 < 0.6 ? float3(0.42, 0.43, 0.43) : Toles[int(H1 * 3.99)]) * (1.0 + 0.12 * sin(S) * Net) * Coulure;
            // Coulisses, barre de seuil, et la crasse qui remonte du trottoir
            float Rail = max(BANDE(abs(B.x - Large * 0.5), Large * 0.5 - 0.06, 9.0, PxI.x), BANDE(B.y, -1.0, 0.07, PxI.y));
            Ci = lerp(Ci, float3(0.20, 0.20, 0.195), Rail * 0.8);
            Ci = lerp(Ci, Boue, saturate(1.0 - B.y / (0.15 + 0.5 * Sale.g)) * (0.25 + 0.45 * Age));
            Ci = lerp(Ci, float3(0.21, 0.11, 0.06), FILETS(0.004 + 0.07 * Age * saturate(1.3 - B.y / Haut), 0.05) * 0.65);
            Ni = normalize(float3(0.0, 0.40 * cos(S) * Net, -1.0)); RugI = 0.48; RefI = 0.5;
        }
    }
    // Le soleil entre-t-il jusque-là ? Les cartes d'ombre ne connaissent pas ce retrait.
    float Face = dot(Soleil, NM), Plein_soleil = saturate(Face * 6.0);
    float2 Fuite = float2(dot(Soleil, Long), Soleil.z) / max(Face, 0.05);
#define ENTRE(p, z) (BANDE((p).x + Fuite.x * (z), 0.0, Large, 0.06 + PxI.x) * BANDE((p).y + Fuite.y * (z), 0.0, Haut, 0.06 + PxI.y))
    float3 Dehors = Ci * lerp(1.0, lerp(0.30, 1.0, ENTRE(T.xy, T.z)), Plein_soleil) * lerp(1.0, 0.72, saturate(T.z / 1.4));       // moins de ciel visible au fond
    float3 Jour = 0.0;
    [branch] if (Salle >= 0 && Glace > 0.001 && Trou > 0.001)
    {
        // Une pièce peinte sur un cube, vue de RECUL profondeurs devant la vitre (93_bati_images.py) : RVB la couleur, alpha la profondeur. Le regard y avance jusqu'à la toucher.
        float3 Dim = float3(Wb, max(Hf - 0.20 - Ecart, 2.0), Prof), R = D / Dim;
        float3 A = float3(clamp((T.xy + float2(X0, Allege - Ecart)) / Dim.xy, 0.003, 0.997), 0.0);
        float2 Coin = float2(Salle & 3, Salle >> 2);
        bool Miroir = frac(H3 * 61.0) > 0.5;
        float3 Butee = float3(R.x > 0.0 ? 1.0 - A.x : A.x, R.y > 0.0 ? 1.0 - A.y : A.y, 1.0) / (abs(R) + 1e-4);
        float Fin = min(Butee.x, min(Butee.y, Butee.z)), Lod = clamp(log2(max(PxI.x / Dim.x, PxI.y / Dim.y) * 380.0), 0.0, 5.0), Mg = exp2(Lod) / 1024.0;
#define CASE(q) ((Coin + float2(Miroir ? 1.0 - (q).x : (q).x, 1.0 - (q).y)) * 0.25)
#define VERS(h) clamp(((h).xy - 0.5) / (1.0 + (h).z / RECUL) + 0.5, Mg, 1.0 - Mg)
        // Le regard bute sur un meuble s'il entre dedans sans en être ressorti par derrière : 13 % de la profondeur de la pièce. Au-delà, on voit la pièce vide.
        // Trop de biais, plus de relief : la vitre renvoie alors surtout la rue.
#define DANS(h) ((h).z - Texture2DSampleLevel(Interieurs, InterieursSampler, CASE(VERS(h)), Lod).a)
        float3 Hit = A + R * Fin;
        bool Relief = Metres < 70.0 && D.z > 0.30, Touche = false;
        [branch] if (Relief)
        {
            int Nt = Metres < 25.0 ? 16 : 8;
            float Avant = 0.0, Apres = Fin, Decale = InterleavedGradientNoise(Parameters.SvPosition.xy, View.StateFrameIndexMod8);
            [loop] for (int i = 0; i < Nt; i++)
            {
                float t = Fin * (i + Decale) / Nt, e = DANS(A + R * t);
                if (e > 0.012 && e < 0.13) { Apres = t; Touche = true; break; }
                Avant = t;
            }
            [branch] if (Touche)
            {
                [loop] for (int j = 0; j < 4; j++)
                {
                    float Mi = (Avant + Apres) * 0.5;
                    if (DANS(A + R * Mi) > 0.012) { Apres = Mi; } else { Avant = Mi; }
                }
                Hit = A + R * Apres;
            }
        }
        float4 Vu = Texture2DSampleLevel(Interieurs, InterieursSampler, CASE(VERS(Hit)), Lod);
        float Derriere = Hit.z - Vu.a;
        float3 Mobilier = Vu.rgb * lerp(1.0, 0.62, saturate(Derriere * 14.0 - 0.3));                                       // le flanc d'un meuble, qu'aucune image ne montre
        [branch] if (!Touche && Derriere > 0.03 && Metres < 70.0) { Mobilier = Texture2DSampleLevel(Fonds, FondsSampler, CASE(VERS(Hit)), max(Lod - 1.0, 0.0)).rgb; }
        float Zm = Hit.z * Prof, Aire = (V1.x - V0.x) * (V1.y - V0.y);
        float Ciel = Entree * (0.015 + 0.42 * Aire / (Aire + 2.4 * Zm * Zm));                                               // le jour faiblit avec la profondeur
        float Tache = ENTRE(Hit.xy * Dim.xy - float2(X0, Allege - Ecart), Fond + Zm) * Plein_soleil;                       // le soleil entre et se pose
        float3 Dedans = Mobilier * lerp(Ciel * lerp(1.0, 0.30, Plein_soleil), 0.45, Tache);
        [branch] if (Nuit > 0.0)
        {
            // La lampe est au plafond : elle creuse la pièce, claire dessous, sombre dans les coins. Un globe chez soi, des rampes de tubes au bureau et à la boutique.
            float3 Au = Hit * Dim - float3(Dim.x * 0.5, Dim.y - 0.25, Prof * 0.42);
            float Zt = abs(frac(Zm / 2.3) - 0.5) * 2.3, Chute = Dim.y * (1.0 - Hit.y), Plafond = step(0.99, Hit.y), Pl = 0.02 + PxI.y * 2.0;
            float Halo = Plateau || Nature == 4 ? 0.55 + 0.5 / (0.25 + Zt * Zt + Chute * Chute) : 0.12 + 1.5 / (0.45 + 0.55 * dot(Au, Au));
            float Source = Plafond * (Plateau || Nature == 4 ? BANDE(Zt, -1.0, 0.07, Pl) * BANDE(abs(frac(Hit.x * Dim.x / 1.5) - 0.5) * 1.5, -1.0, 0.58, Pl) : 1.0 - smoothstep(0.13, 0.17 + Pl, length(Au.xz)));
            LumI = (Nature == 4 ? Nuit : Allume) * Soir * (Mobilier * Halo * (Nature == 4 ? 3.0 : 2.2) + Source * 5.0);
        }
        if (Nature == 4) { Jour = Lueur * Mobilier * saturate(1.0 - Nuit); }
        // Rideau, store ou étalage, à 8 cm derrière la vitre
        [branch] if (Voile >= 0)
        {
            float2 Ouv = V1 - V0, Vp = (T.xy + D.xy * (0.08 / D.z) - V0) / Ouv;
            float Nu = max(1.0, round(Ouv.x / Ouv.y));
            Vp.x = Nature == 3 ? Vp.x : frac(saturate(Vp.x) * 0.9999 * Nu);
            if (H5 > 0.5 && Nature != 4) { Vp.x = 1.0 - Vp.x; }
            float LodV = clamp(log2(max(PxI.x / Ouv.x * (Nature == 3 ? 1.0 : Nu), PxI.y / Ouv.y) * 512.0), 0.0, 5.0), Mv = exp2(LodV) / 1024.0;
            float4 Tissu = Texture2DSampleLevel(Voiles, VoilesSampler, (float2(Voile & 3, Voile >> 2) + float2(clamp(Vp.x, Mv, 1.0 - Mv), clamp(1.0 - Vp.y, Mv, 1.0 - Mv))) * 0.25, LodV);
            Tissu.rgb *= Voile < 8 ? lerp(float3(1.0, 1.0, 1.0), float3(0.92, 0.86, 0.74), frac(H3 * 17.0)) : 1.0;
            // Affichettes : une moitié du jeu seulement, soit une ou deux feuilles, pâlies par le soleil
            [flatten] if (Voile == 12 || Voile == 13) { Tissu.a *= step(abs(Vp.x - (H5 > 0.5 ? 0.80 : 0.25)), 0.27); Tissu.rgb = lerp(dot(Tissu.rgb, float3(0.3, 0.6, 0.1)), Tissu.rgb, 0.62) * 0.9 + 0.02; }
            Dedans = lerp(Dedans, Tissu.rgb * 0.62 * lerp(Entree, lerp(0.28, 0.95, ENTRE(T.xy, T.z + 0.08)), Plein_soleil), Tissu.a);
            LumI = lerp(LumI, (Nature == 4 ? Nuit : Allume) * Soir * Tissu.rgb * (0.45 + 0.75 * exp(-3.0 * dot(Vp - float2(0.5, 0.7), Vp - float2(0.5, 0.7)))), Tissu.a);
            Jour = lerp(Jour, Lueur * Tissu.rgb * 0.35 * saturate(1.0 - Nuit), Tissu.a);
        }
        Ci = lerp(Dehors, lerp(Dedans, Dehors, Allure), Glace);
        LumI *= Glace * (1.0 - 0.5 * Allure);
        LumI += Porche * Dehors * (1.0 - Glace);
        Creuse += 1.3 * Glace;
        Jour *= Glace * (1.0 - Allure);
    }
    else { Ci = Dehors; }

    if (Nature == 3 && !(Bas == 4 && Seuil) && !((Reste & 2) != 0 && Id.y > ceil((max(Uv2.x, Uv2.y) - 0.6) / Hf)))      // un vrai balcon a déjà le sien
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
    Abri = lerp(1.0, 0.20, saturate(Creuse / 1.3) * Trou);
    Plus = Jour * Trou;
}
Normale = lerp(normalize(Long * N.x + float3(0.0, 0.0, 1.0) * N.y - NM * N.z), NM, Provenance);
Rugosite = lerp(Rug, 0.9, Provenance);
Reflet = lerp(Ref, 0.2, Provenance);
Lumiere = (Plus + Lum + C * Lampes * 0.55 * Abri * (1.0 - smoothstep(4.5, 10.5, Sol))) * (1.0 - Provenance);          // une lanterne n'éclaire pas au-dessus d'elle
return lerp(C, Origine, Provenance);
"""




def image(m, nom, genre, y):
    """Image de 93_bati_images.py, lue dans le code de la matière."""
    t = texture(TRAVAIL_UE / "matieres" / f"T_Bati_{nom}.png", f"{DOSSIER}/Matieres", genre)
    q = unreal.MaterialSamplerType
    return noeud(m, unreal.MaterialExpressionTextureObject, -1200, y, texture=t, sampler_type=q.SAMPLERTYPE_COLOR if genre == "couleur" else q.SAMPLERTYPE_LINEAR_COLOR), ""


def fiches():
    """Les fiches de façade, en tables de la matière."""
    lues, murs = PRODUITS / "facades.json", PRODUITS / "gltf" / "batiments.json"
    assert murs.stat().st_mtime >= lues.stat().st_mtime, "murs plus vieux que facades.json, les numéros de fiche ne suivent plus : relancer 33_batiments.py, puis 87 et 93"
    f = [{"murs": [0, 0, 0], "second": [0, 0, 0], "style": 0}] + json.loads(lues.read_text(encoding="utf-8"))
    t = lambda k: ", ".join(k)
    return (f"const float4 FICHES[{len(f)}] = {{{t('float4({}, {}, {}, {})'.format(*x['murs'], x['style'] + .125 * x.get('rdc', 0)) for x in f)}}};\n"
            f"const float3 SECONDS[{len(f)}] = {{{t('float3({}, {}, {})'.format(*x['second']) for x in f)}}};\n"
            f"const float AGES[{len(f)}] = {{{t(str(-1. if x.get('age') is None else x['age']) for x in f)}}};\n")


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
    for i, nom in enumerate(("Nuit", "Foyers", "Bureaux", "Vitrines")):
        e[nom] = (noeud(m, unreal.MaterialExpressionCollectionParameter, -1500, 100 + 100 * i, collection=mpc, parameter_name=nom), "")
    for i in range(3):
        e[f"Uv{i}"] = (noeud(m, unreal.MaterialExpressionTextureCoordinate, -1200, 200 + 100 * i, coordinate_index=i), "")
    f2 = unreal.CustomMaterialOutputType.CMOT_FLOAT2
    u = hlsl(m, "return Uv / 1.7;", {"Uv": e["Uv0"]}, rend=f2, x=-1700, y=700, nom="UV enduit")
    e["Enduit"] = (lire_texture(m, "Enduit", (u, ""), g["Enduit"][0], "detail", y=700, parametre=False), "RGBA")
    e["NEnduit"] = (lire_texture(m, "EnduitN", (u, ""), g["Enduit"][1], "normale", y=950, parametre=False), "RGB")
    salete = texture(TRAVAIL_UE / "matieres" / "T_Bati_Salete.png", f"{DOSSIER}/Matieres", "detail")
    for i, (nom, pas, y) in enumerate((("Sale", 4.1, 1200), ("Vaste", 19., 1450))):
        u = hlsl(m, f"return Uv / {pas} + frac(Teinte * float2({7.31 + i}, {3.77 + i}));", {"Uv": e["Uv0"], "Teinte": c["Teinte"]}, rend=f2, x=-1700, y=y, nom=f"UV {nom}")
        e[nom] = (lire_texture(m, nom, (u, ""), salete, "detail", y=y, parametre=False), "RGBA")
    for i, nom in enumerate(("Interieurs", "Fonds", "Voiles")):
        e[nom] = image(m, nom, "couleur", 1700 + 250 * i)
    e["Lampes"] = lampes(m)
    k = hlsl(m, palette(PAL_BATI, 60) + fiches() + "#define RECUL 1.25\n" + FACADE, e, {"Rugosite": F1, "Reflet": F1, "Normale": F3, "Lumiere": F3}, nom="Façade")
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
            chemin, marque = f"{DOSSIER}/{genre}/{f.stem}", version(f) + ("" if genre == "terrain" else "-r")          # r : gardé en mémoire (regler)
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
