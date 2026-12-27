#include "TahitiTenues.h"

#include <algorithm>
#include <cmath>
#include <iterator>

using namespace Trafic;

namespace TahitiTenuesInterne
{
	// Couleurs vues de jour sur du tissu : ni blanc pur, ni noir pur
	const FTon HAUTS[] = {
		{.66f,.64f,.59f}, {.70f,.69f,.66f}, {.58f,.50f,.36f}, {.40f,.40f,.40f}, {.11f,.12f,.13f}, {.022f,.024f,.028f},     // blancs, sable, gris, noir
		{.025f,.045f,.13f}, {.07f,.17f,.40f}, {.25f,.42f,.58f}, {.02f,.24f,.28f}, {.14f,.44f,.40f},                            // marine, bleus, lagon
		{.43f,.035f,.030f}, {.20f,.020f,.035f}, {.60f,.20f,.15f}, {.60f,.17f,.030f}, {.66f,.40f,.055f},                       // rouges, corail, orangé, jaune
		{.05f,.17f,.055f}, {.18f,.26f,.09f}, {.58f,.26f,.32f}, {.32f,.05f,.19f}, {.22f,.15f,.36f}, {.17f,.095f,.050f} };       // verts, roses, violet, brun
	const FTon BAS[] = { {.030f,.052f,.11f}, {.052f,.090f,.17f}, {.13f,.20f,.30f}, {.022f,.024f,.030f}, {.10f,.10f,.105f}, {.40f,.32f,.21f}, {.24f,.19f,.12f}, {.12f,.13f,.075f}, {.58f,.56f,.50f}, {.10f,.062f,.038f} };
	const FTon ETOFFES[] = { {.42f,.030f,.030f}, {.020f,.070f,.24f}, {.015f,.23f,.27f}, {.045f,.17f,.050f}, {.55f,.17f,.030f}, {.40f,.040f,.16f}, {.16f,.045f,.21f}, {.018f,.020f,.026f}, {.62f,.36f,.045f} };
	const FTon DESSINS[] = { {.68f,.66f,.60f}, {.68f,.66f,.60f}, {.66f,.50f,.16f}, {.60f,.28f,.30f}, {.40f,.56f,.52f} };
	const FTon PEAUX[] = { {.52f,.33f,.23f}, {.44f,.26f,.165f}, {.35f,.19f,.112f}, {.26f,.133f,.075f}, {.18f,.088f,.050f}, {.115f,.055f,.033f} };
	const FTon CHEVEUX[] = { {.013f,.011f,.010f}, {.013f,.011f,.010f}, {.013f,.011f,.010f}, {.024f,.015f,.010f}, {.024f,.015f,.010f}, {.055f,.030f,.016f}, {.12f,.065f,.028f}, {.24f,.23f,.22f}, {.42f,.41f,.40f}, {.25f,.16f,.075f} };

	struct FSort
	{
		std::mt19937& H;
		float De1() { return (H() >> 8) * (1.f / 16777216.f); }
		bool Chance(float P) { return De1() < P; }
		template <size_t N> FTon Un(const FTon (&T)[N]) { return Nuance(T[std::min(size_t(De1() * N), N - 1)], .16f); }
		FTon Nuance(const FTon& C, float K)                 // deux chemises bleues ne sont pas du même bleu
		{
			const float L = 1 + K * (2 * De1() - 1);
			return { C.R * L * (1 + .4f * K * (2 * De1() - 1)), C.V * L * (1 + .4f * K * (2 * De1() - 1)), C.B * L * (1 + .4f * K * (2 * De1() - 1)) };
		}
	};
	float Loin(const FTon& A, const FTon& B)
	{
		const float R = std::sqrt(A.R) - std::sqrt(B.R), V = std::sqrt(A.V) - std::sqrt(B.V), S = std::sqrt(A.B) - std::sqrt(B.B);
		return std::sqrt(R * R + V * V + S * S);
	}
	float Clarte(const FTon& C) { return .3f * C.R + .6f * C.V + .1f * C.B; }
}
using namespace TahitiTenuesInterne;

float FTenue::Serrer(const FTon& C, int32_t Motif)
{
	const auto Sept = [](float X) { return std::floor(std::sqrt(std::clamp(X, 0.f, 1.f)) * 127 + .5f); };
	return Sept(C.R) + 128 * Sept(C.V) + 16384 * Sept(C.B) + 2097152.f * Motif;
}

FTenue Trafic::Tirer(std::mt19937& Hasard, uint32_t Porte, bool bSoleil)
{
	FSort S{ Hasard };
	FTenue T;
	const bool bFemme = (Porte & FLEUR) != 0;
	// La peau : du clair au très brun, surtout entre les deux
	const float P = std::clamp((S.De1() + S.De1()) * .5f * 5.6f - .3f, 0.f, 4.999f);
	const FTon &A = PEAUX[int(P)], &B = PEAUX[int(P) + 1];
	const float F = P - int(P);
	T.Peau = S.Nuance({ A.R + F * (B.R - A.R), A.V + F * (B.V - A.V), A.B + F * (B.B - A.B) }, .06f);
	T.Cheveux = P > 2.5f ? S.Nuance(CHEVEUX[S.Chance(.12f) ? 7 : S.Chance(.3f) ? 3 : 0], .2f) : S.Un(CHEVEUX);
	T.Haut = S.Un(HAUTS);
	T.Bas = S.Un(BAS);
	T.Dessin = S.Un(DESSINS);
	T.Corpulence = std::clamp(.12f + .85f * S.De1() * S.De1() + .15f * S.De1(), 0.f, .98f);
	if ((Porte & FLEURI) && S.Chance(.42f))               // chemise ou haut à fleurs
	{
		T.MotifHaut = S.Chance(.65f) ? 1 : 3;
		T.Haut = S.Un(ETOFFES);
	}
	else if (!bFemme && (Porte & FLEURI) && S.Chance(.2f)) T.MotifHaut = 2;
	if ((Porte & PAREO) && S.Chance(.16f))
	{
		T.Objets |= PAREO;
		T.MotifBas = S.Chance(.7f) ? 1 : 3;
		T.Bas = S.Un(ETOFFES);
		if (T.MotifHaut)                                     // une seule étoffe à fleurs à la fois
		{
			T.MotifHaut = 0;
			T.Haut = S.Un(HAUTS);
		}
	}
	const float C = S.De1();
	if ((Porte & CHAPEAU) && C < (bSoleil ? .15f : .03f)) T.Objets |= CHAPEAU;
	else if ((Porte & CASQUETTE) && !(T.Objets & PAREO) && C < (bFemme ? .22f : .38f) * (bSoleil ? 1.f : .7f) && C > .15f) T.Objets |= CASQUETTE;
	else if ((Porte & FLEUR) && S.Chance(.30f)) T.Objets |= FLEUR;
	if ((Porte & LUNETTES) && bSoleil && S.Chance(.24f)) T.Objets |= LUNETTES;
	if (Clarte(T.Dessin) < 2.5f * Clarte(T.MotifHaut ? T.Haut : T.Bas)) T.Dessin = { .70f, .68f, .62f };
	return T;
}

float Trafic::Difference(const FTenue& A, const FTenue& B)
{
	const uint32_t D = (A.Objets ^ B.Objets) & (CHAPEAU | CASQUETTE | LUNETTES | PAREO);
	return .85f * std::min(Loin(A.Haut, B.Haut), .7f) + .55f * std::min(Loin(A.Bas, B.Bas), .6f) + .45f * std::min(Loin(A.Peau, B.Peau), .5f) + .35f * std::min(Loin(A.Cheveux, B.Cheveux), .5f)
		+ .12f * (A.MotifHaut != B.MotifHaut) + .15f * std::fabs(A.Corpulence - B.Corpulence) + (D & (CHAPEAU | CASQUETTE) ? .10f : 0) + (D & LUNETTES ? .04f : 0) + (D & PAREO ? .12f : 0);
}
