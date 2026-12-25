#include "TahitiTrafic.h"

#include <algorithm>
#include <cmath>

using namespace Trafic;

namespace TahitiTraficInterne
{
	const float ACCELERE = 1.7f, FREINE = 2.2f, SUIT = 1.25f, ECART = 1.8f;             // m/s², s, m : conduite calme en ville
	const float VOIT = 85.f;                                                            // m : ce que le conducteur regarde devant lui
	const int32_t CHEMIN = 24, PASSE = 8;
	const float DEGAGE = .8f;                                                            // m : derrière une voiture qui vient de libérer un croisement

	/** Secondes pour parcourir D mètres en partant à V, sans traîner. */
	float Temps(float D, float V)
	{
		const float A = 1.5f, Haut = 9.f;
		if (D <= 0) return 0;
		if (V >= Haut) return D / V;
		const float T = (Haut - V) / A, Da = V * T + A * T * T / 2;
		return D < Da ? (std::sqrt(V * V + 2 * A * D) - V) / A : T + (D - Da) / Haut;
	}
}
using namespace TahitiTraficInterne;

void FCirculation::Preparer()
{
	Sur.assign(Elements.size(), {});
	Etats.assign(Places.size(), CACHEE);
	Voitures.assign(Maximum, {});
	Nombre = 0;
}

bool FCirculation::Lire(int32_t Element, float S, FPoint& P, float& Tx, float& Ty) const
{
	const FElement& E = Elements[Element];
	const float Pas = E.Long / (E.NPoints - 1), U = std::clamp(S / Pas, 0.f, E.NPoints - 1.001f);
	const uint32_t i = uint32_t(U);
	const float F = U - i;
	const FPoint &A = Points[E.Point + i], &B = Points[E.Point + i + 1];
	P = { A.X + F * (B.X - A.X), A.Y + F * (B.Y - A.Y), A.Z + F * (B.Z - A.Z), A.V + F * (B.V - A.V), A.Devers + F * (B.Devers - A.Devers) };
	Tx = (B.X - A.X) / Pas;
	Ty = (B.Y - A.Y) / Pas;
	return true;
}

// S compté depuis le début de la rue où est l'avant de la voiture ; négatif : la rue d'avant
bool FCirculation::SurChemin(const FVoiture& W, float S, FPoint& P, float& Tx, float& Ty) const
{
	int32_t k = W.Ici;
	while (S < 0 && k > 0) S += Elements[W.Chemin[--k]].Long;
	while (k + 1 < W.N && S > Elements[W.Chemin[k]].Long) S -= Elements[W.Chemin[k++]].Long;
	const float Reste = std::min(S, 0.f) + std::max(S - Elements[W.Chemin[k]].Long, 0.f);
	Lire(W.Chemin[k], S, P, Tx, Ty);
	P.X += Tx * Reste;
	P.Y += Ty * Reste;
	return Reste == 0;
}

int32_t FCirculation::Choisir(int32_t Element, bool bGros, int32_t Sauf)
{
	const FElement& E = Elements[Element];
	// Un camion évite les petites rues
	const auto Part_ = [&](const FSuite& X) { return int32_t(X.Element) == Sauf ? 0.f : X.Poids * (bGros && Elements[X.Element].Classe == 1 ? .001f : 1.f); };
	float Total = 0;
	for (uint32_t s = 0; s < E.NSuites; ++s) Total += Part_(Suites[E.Suite + s]);
	float R = Alea() * Total;
	int32_t Dernier = -1;
	for (uint32_t s = 0; s < E.NSuites; ++s)
	{
		const FSuite& X = Suites[E.Suite + s];
		if (int32_t(X.Element) == Sauf) continue;
		Dernier = X.Element;
		if ((R -= Part_(X)) <= 0) break;
	}
	return Dernier;
}

void FCirculation::Prolonger(FVoiture& W)
{
	if (W.Ici > PASSE)
	{
		const int32_t D = W.Ici - PASSE;
		for (int32_t k = D; k < W.N; ++k) { W.Chemin[k - D] = W.Chemin[k]; W.Ordre[k - D] = W.Ordre[k]; }
		W.N -= D; W.Ici -= D; W.Accord -= D;
	}
	float Devant = -W.S;
	for (int32_t k = W.Ici; k < W.N; ++k) Devant += Elements[W.Chemin[k]].Long;
	// Jusqu'au bout de la vue, et jamais au milieu d'un carrefour ou d'une rue étroite
	while (W.N < CHEMIN && (Devant < VOIT || Elements[W.Chemin[W.N - 1]].Raccord || (Elements[W.Chemin[W.N - 1]].Drapeaux & ETROITE)))
	{
		const int32_t Suivant = Choisir(W.Chemin[W.N - 1], Modeles[W.Modele].Large > 2.2f);
		if (Suivant < 0) break;
		W.Chemin[W.N++] = Suivant;
		Devant += Elements[Suivant].Long;
	}
}

void FCirculation::Inscrire(int32_t i)
{
	const FVoiture& W = Voitures[i];
	auto Ajouter = [&](int32_t k, float Avant)
	{
		std::vector<FPresent>& L = Sur[W.Chemin[k]];
		if (L.empty()) Touches.push_back(W.Chemin[k]);
		L.push_back({ i, Avant, k });
	};
	const float Long = Modeles[W.Modele].Long;
	float Avant = W.S;
	Ajouter(W.Ici, Avant);
	for (int32_t k = W.Ici - 1; k >= 0; --k)
	{
		Avant += Elements[W.Chemin[k]].Long;
		if (Avant - Long > Elements[W.Chemin[k]].Long) break;
		Ajouter(k, Avant);
	}
	Avant = W.S;
	for (int32_t k = W.Ici + 1; k < W.N; ++k)
	{
		Avant -= Elements[W.Chemin[k - 1]].Long;
		if (Avant < -VOIT && k > W.Accord) break;
		Ajouter(k, Avant);
	}
}

void FCirculation::Recenser()
{
	for (int32_t e : Touches) Sur[e].clear();
	Touches.clear();
	for (int32_t i = 0; i < int32_t(Voitures.size()); ++i) if (Voitures[i].Place >= 0) Inscrire(i);
}

// Elle vient de passer par Element : qui s'y trouve la suit, et n'est pas en travers
bool FCirculation::Derriere(const FVoiture& W, int32_t k, uint32_t Element) const
{
	for (int32_t q = std::max(0, k - 6); q < k; ++q) if (W.Chemin[q] == int32_t(Element)) return true;
	return false;
}

// Le passage lui est promis, mais elle est coincée avant, ou encore assez loin sur sa voie pour s'arrêter : une autre peut passer d'abord
bool FCirculation::Cede(const FPresent& P, const FConflit& X) const
{
	const FElement& E = Elements[X.Autre];
	const FVoiture& U = Voitures[P.Voiture];
	if (U.V < .3f && U.Attente > 3 && P.Avant < X.T0 - .3f) return true;
	return !E.Raccord && !(E.Drapeaux & ETROITE) && X.T0 - P.Avant > U.V * U.V / (2 * 1.9f) + 1.5f * U.V + 3;
}

// La voiture i peut-elle prendre l'élément k de son chemin, à Distance mètres devant elle ?
bool FCirculation::Libre(int32_t i, int32_t k, float Distance, bool bPose) const
{
	const FVoiture& W = Voitures[i];
	const FElement& E = Elements[W.Chemin[k]];
	const float Long = Modeles[W.Modele].Long;
	const bool bPresse = W.Attente > 8;
	if (E.Drapeaux & ETROITE)
		for (const FPresent& P : Sur[E.Oppose]) if (P.Voiture != i && Tient(P)) return false;
	for (uint32_t c = 0; c < E.NConflits; ++c)
	{
		const FConflit& X = Conflits[E.Conflit + c];
		if (X.Soeurs || Sur[X.Autre].empty() || Derriere(W, k, X.Autre)) continue;
		if (bPose && Distance < -X.S1 - Long) continue;
		const float Passe = (Distance + X.S1 + Long) / std::max(W.V, 5.f);                 // le temps de dégager
		const uint8_t Rang = Elements[X.Autre].Rang;
		for (const FPresent& P : Sur[X.Autre])
		{
			if (P.Voiture == i) continue;
			const FVoiture& U = Voitures[P.Voiture];
			if (P.Avant - Modeles[U.Modele].Long > X.T1 + DEGAGE) continue;                   // déjà passée
			if (Tient(P) && (bPose || !Cede(P, X)))
			{
				// Promis à une autre : on s'engage quand même si elle aura dégagé à temps ; sinon, l'arrêt se fait avant le croisement (Avancer)
				if (bPose || U.Attente > 1 || TahitiTraficInterne::Temps(X.T1 + DEGAGE + Modeles[U.Modele].Long - P.Avant, U.V) + .6f > TahitiTraficInterne::Temps(Distance + X.S0, W.V)) return false;
				continue;
			}
			if (bPose) continue;
			if (U.Attente > 12 && W.Attente < 1) return false;                    // elle attend depuis trop longtemps : on la laisse passer
			if (bPresse || U.Attente > 2) continue;
			const float Arrive = (X.T0 - P.Avant) / std::max(U.V, 2.f);
			if (Rang > E.Rang && Arrive < Passe + 1.f) return false;
		}
	}
	return true;
}

// Prend d'un coup tout ce qui se tient : le carrefour, et ce qui suit tant qu'on ne peut pas s'y arrêter sans gêner
bool FCirculation::Engager(int32_t i, int32_t k, float Distance, bool bPose)
{
	FVoiture& W = Voitures[i];
	const float Long = Modeles[W.Modele].Long;
	int32_t m = k;
	float D = Distance;
	const bool bForce = W.Attente > 20;
	for (;; ++m)
	{
		if (m >= W.N) { --m; break; }
		const FElement& E = Elements[W.Chemin[m]];
		if (!Libre(i, m, D, bPose)) return false;
		D += E.Long;

		if (E.Raccord || (E.Drapeaux & ETROITE)) continue;
		if (E.Long > Long + 2 || bForce) break;
		// Une voie trop courte pour y attendre : on prend aussi le carrefour suivant, sauf dans un rond-point, où l'on est prioritaire
		if (E.Drapeaux & ROND) break;
		if (!bPose)                                                                       // quelqu'un y attend déjà : c'est à lui de passer d'abord
			for (const FPresent& P : Sur[W.Chemin[m]]) if (P.Voiture != i && P.Rang == Voitures[P.Voiture].Ici) return false;
	}
	const FElement& Sortie = Elements[W.Chemin[m]];
	if (!bPose && !bForce && (Sortie.Drapeaux & ROND))
	{
		for (const FPresent& P : Sur[W.Chemin[m]]) if (P.Voiture != i && Dessus(P) && Voitures[P.Voiture].V < 1.5f) return false;
	}
	else if (!bPose && !bForce && !Sortie.Raccord)
	{
		float Place = Sortie.Long;
		float Pris = 0;
		for (const FPresent& P : Sur[W.Chemin[m]])
		{
			if (P.Voiture == i) continue;
			const FVoiture& U = Voitures[P.Voiture];
			if (!Dessus(P)) { if (Tient(P)) Pris += Modeles[U.Modele].Long + ECART; }
			else if (U.V < 2.f) Place = std::min(Place, P.Avant - Modeles[U.Modele].Long);
		}
		if (Place - Pris < Long + 1.f) return false;
	}
	++Promis;
	for (int32_t q = k; q <= m; ++q) W.Ordre[q] = Promis;
	W.Accord = m;
	if (!bPose)
		for (int32_t q = k; q <= m; ++q)
		{
			const FElement& E = Elements[W.Chemin[q]];
			for (uint32_t c = 0; c < E.NConflits; ++c)
				for (const FPresent& P : Sur[Conflits[E.Conflit + c].Autre])
					if (P.Voiture != i && Tient(P) && Cede(P, Conflits[E.Conflit + c])) Voitures[P.Voiture].Ordre[P.Rang] = ++Promis;     // elle passera après
		}
	return true;
}

bool FCirculation::Vu(const FCamera& C, float X, float Y, float Z) const
{
	const float Dx = X - C.X, Dy = Y - C.Y, Dz = Z - C.Z, L = std::sqrt(Dx * Dx + Dy * Dy + Dz * Dz);
	return L < 25 || (Dx * C.Dx + Dy * C.Dy + Dz * C.Dz) > C.Cos * L;
}

bool FCirculation::Naitre(int32_t Place)
{
	const FPlace& Q = Places[Place];
	int32_t i = 0;
	while (i < int32_t(Voitures.size()) && Voitures[i].Place >= 0) ++i;
	if (i == int32_t(Voitures.size())) return false;
	FVoiture W;
	W.Modele = Q.Modele;
	W.S = Q.S;
	W.Chemin[0] = Q.Element;
	W.N = 1;
	const float Long = Modeles[W.Modele].Long;
	for (const FPresent& P : Sur[Q.Element])
		if (P.Avant - Modeles[Voitures[P.Voiture].Modele].Long - 3 < W.S && P.Avant > W.S - Long - 3 - 1.2f * std::max(Voitures[P.Voiture].V - 4.f, 0.f)) return false;
	// Sa place peut mordre sur un carrefour ou une rue étroite : elle n'y naît que si le passage est libre
	const FElement& E = Elements[Q.Element];
	W.Cote = (Alea() - .5f) * .3f;
	W.Allure = .88f + .24f * Alea();
	Voitures[i] = W;
	FVoiture& N = Voitures[i];
	Prolonger(N);
	N.Accord = 0;
	if (Demande(0, N) && !Engager(i, 0, -W.S, true)) return false;
	N.Place = Place;
	FPoint P;
	float Tx, Ty;
	Lire(Q.Element, W.S, P, Tx, Ty);
	N.V = E.Drapeaux & SANS_ISSUE ? 0.f : .7f * P.V;
	Poser(N, true);
	Inscrire(i);
	Etats[Place] = ROULE;
	Changees.push_back(Place);
	++Nombre;
	return true;
}

void FCirculation::Retirer(int32_t i, const FCamera& C)
{
	FVoiture& W = Voitures[i];
	const FPlace& Q = Places[W.Place];
	Etats[W.Place] = Voulue(W.Place) && std::hypot(Q.X - C.X, Q.Y - C.Y) > Rayon ? ARRETEE : CACHEE;
	Changees.push_back(W.Place);
	W.Place = -1;
	--Nombre;
}

// Fait naître les voitures dont la place entre dans le rayon ; rend leur place à celles qui en sont sorties
void FCirculation::Peupler(const FCamera& C, bool bToutDeSuite)
{
	const int32_t N = int32_t(Places.size()), Combien = bToutDeSuite ? N : N / 30 + 1;
	if (bToutDeSuite)
	{
		for (FVoiture& W : Voitures) W.Place = -1;
		Nombre = 0;
		Recenser();
		for (int32_t p = 0; p < N; ++p) { Etats[p] = CACHEE; Changees.push_back(p); }
	}
	for (int32_t n = 0; n < Combien; ++n)
	{
		Tour = (Tour + 1) % N;
		uint8_t& Etat = Etats[Tour];
		if (Etat == ROULE) continue;
		const FPlace& Q = Places[Tour];
		const bool bVoulue = Voulue(Tour);
		const float D = std::sqrt((Q.X - C.X) * (Q.X - C.X) + (Q.Y - C.Y) * (Q.Y - C.Y) + (Q.Z - C.Z) * (Q.Z - C.Z));
		const uint8_t Avant = Etat;
		if (!bVoulue) Etat = CACHEE;
		else if (D > Rayon) Etat = ARRETEE;
		else if (bToutDeSuite || Avant == ARRETEE || D > .8f * Rayon || !Vu(C, Q.X, Q.Y, Q.Z)) { if (!Naitre(Tour)) Etat = CACHEE; else continue; }
		if (Etat != Avant) Changees.push_back(Tour);
	}
	for (int32_t i = 0; i < int32_t(Voitures.size()); ++i)
	{
		const FVoiture& W = Voitures[i];
		if (W.Place < 0) continue;
		const float D = std::sqrt((W.Pose.X - C.X) * (W.Pose.X - C.X) + (W.Pose.Y - C.Y) * (W.Pose.Y - C.Y) + (W.Pose.Z - C.Z) * (W.Pose.Z - C.Z));
		if (D > Rayon + 120 || (!Voulue(W.Place) && !Vu(C, W.Pose.X, W.Pose.Y, W.Pose.Z)) || (W.Garee && !Vu(C, W.Pose.X, W.Pose.Y, W.Pose.Z)) || (W.Attente > 60 && (D > 250 || !Vu(C, W.Pose.X, W.Pose.Y, W.Pose.Z)))) Retirer(i, C);
	}
}

void FCirculation::Poser(FVoiture& W, bool bNeuve)
{
	const FModele& M = Modeles[W.Modele];
	FPoint A, R;
	float Ax, Ay, Rx, Ry;
	SurChemin(W, W.S - (M.Long / 2 - M.Avant), A, Ax, Ay);
	SurChemin(W, W.S - (M.Long / 2 - M.Arriere), R, Rx, Ry);
	A.X -= Ay * W.Cote; A.Y += Ax * W.Cote;
	R.X -= Ry * W.Cote; R.Y += Rx * W.Cote;
	const float Dx = A.X - R.X, Dy = A.Y - R.Y, Dz = A.Z - R.Z, L = std::max(std::hypot(Dx, Dy), .1f), Part_ = -M.Arriere / (M.Avant - M.Arriere);
	W.Pose = { R.X + Dx * Part_, R.Y + Dy * Part_, R.Z + Dz * Part_, std::atan2(Dy, Dx), std::atan2(Dz, L), std::atan((A.Devers + R.Devers) * .5f) };
	W.Braquage = std::asin(std::clamp((Dx * Ay - Dy * Ax) / L, -.6f, .6f));
	if (bNeuve) { W.Avant = W.Pose; W.RoueAvant = W.Roue; }
}

void FCirculation::Image()
{
	for (FVoiture& W : Voitures) { W.Avant = W.Pose; W.RoueAvant = W.Roue; }
}

void FCirculation::Avancer(float Dt, const FCamera& C)
{
	Temps += Dt;
	for (FVoiture& W : Voitures) if (W.Place >= 0) Prolonger(W);
	Recenser();
	for (int32_t i = 0; i < int32_t(Voitures.size()); ++i)
	{
		FVoiture& W = Voitures[i];
		if (W.Place < 0) continue;
		const FModele& M = Modeles[W.Modele];

		// Priorités : demande le passage assez tôt pour ne pas freiner s'il est libre
		float Debut = -W.S;
		for (int32_t k = W.Ici; k < W.N; Debut += Elements[W.Chemin[k++]].Long)
		{
			if (k <= W.Accord) continue;
			if (!Demande(k, W)) { W.Accord = k; continue; }
			if (Debut > W.V * W.V / (2 * 1.9f) + W.V + 3) break;
			if (!Engager(i, k, Debut, false))
			{
				// Rue étroite prise en face, ou carrefour bouché : une autre rue fera l'affaire
				if (W.Attente > 5 && Debut < 8 && Elements[W.Chemin[k]].Raccord && k > 0 && Alea() < Dt * .4f && Elements[W.Chemin[k - 1]].NSuites > 1)
				{
					W.Chemin[k] = Choisir(W.Chemin[k - 1], M.Large > 2.2f, W.Chemin[k]);
					W.N = k + 1;
				}
				break;
			}
		}

		// Ce qui la précède : la voiture de devant, l'arrêt au carrefour, un passant
		float Libre_ = 1e6f, Vitesse = 0;
		bool bArret = false;
		Debut = -W.S;
		const float Loin = std::max(20.f, W.V * W.V / FREINE + 2.5f * W.V + 10);
		for (int32_t k = W.Ici; k < W.N && Debut < Loin && Libre_ > 1e5f; Debut += Elements[W.Chemin[k++]].Long)
		{
			const FElement& E = Elements[W.Chemin[k]];
			auto Suivre = [&](int32_t j, float Avant, float Fin)
			{
				if (j == i || Avant <= -Debut || (Avant == -Debut && j > i)) return;
				const float Arriere = Avant - Modeles[Voitures[j].Modele].Long;
				if (Arriere > Fin) return;
				const float D = Debut + Arriere;
				if (D < Libre_) { Libre_ = D; Vitesse = Voitures[j].V; bArret = false; }
			};
			for (const FPresent& P : Sur[W.Chemin[k]]) if (Dessus(P)) Suivre(P.Voiture, P.Avant, 1e6f);
			if (E.Raccord)
				for (uint32_t c = 0; c < E.NConflits; ++c)
				{
					const FConflit& X = Conflits[E.Conflit + c];
					if (X.Soeurs) for (const FPresent& P : Sur[X.Autre]) if (Dessus(P)) Suivre(P.Voiture, P.Avant, X.T1);
				}
			// Un croisement promis plus tôt à une autre, et qu'elle n'a pas fini de passer : on attend juste avant, ou l'on se glisse derrière elle si les voies se rejoignent
			if (E.NConflits && k <= W.Accord)
				for (uint32_t c = 0; c < E.NConflits; ++c)
				{
					const FConflit& X = Conflits[E.Conflit + c];
					if (X.Soeurs || Sur[X.Autre].empty() || Debut + X.S0 < -.3f || Derriere(W, k, X.Autre)) continue;
					const bool bRejoint = X.S1 > E.Long - .8f && X.T1 > Elements[X.Autre].Long - .8f;
					for (const FPresent& P : Sur[X.Autre])
					{
						FVoiture& U = Voitures[P.Voiture];
						const float LongU = Modeles[U.Modele].Long;
						if (P.Voiture == i || !Tient(P) || P.Avant - LongU > X.T1 + DEGAGE) continue;
						if (P.Avant < X.T0)                                               // pas encore dedans
						{
							if (U.Ordre[P.Rang] >= W.Ordre[k]) continue;
							if (W.Attente > 3 && U.V < .3f && Cede(P, X)) { U.Ordre[P.Rang] = ++Promis; continue; }
						}
						float D = Debut + X.S0 - .4f + ECART - .5f, V = 0;
						if (bRejoint)
						{
							const float File = Debut + E.Long - (Elements[X.Autre].Long - P.Avant) - LongU;
							if (File > D) { D = File; V = U.V; }
						}
						if (D < Libre_) { Libre_ = D; Vitesse = V; bArret = V == 0; }
					}
				}
			if (k == W.Accord || k + 1 == W.N)
			{
				const float D = Debut + E.Long - (k + 1 == W.N ? .5f : .2f) + ECART - .6f;
				if (D < Libre_) { Libre_ = D; Vitesse = 0; bArret = true; }
				break;
			}
		}
		FPoint P;
		float Tx, Ty;
		if (!Obstacles.empty())
			for (const FObstacle& O : Obstacles)
			{
				const float Ox = O.X - W.Pose.X, Oy = O.Y - W.Pose.Y;
				if (Ox * Ox + Oy * Oy > 900) continue;
				for (float D = O.bDessus ? .5f : std::max(1.5f, W.V * W.V / 7 + 1.5f); D < std::min(Libre_, 28.f); D += 1.f)
				{
					SurChemin(W, W.S + D, P, Tx, Ty);
					if (std::hypot(O.X - P.X, O.Y - P.Y) < O.Rayon + M.Large / 2) { Libre_ = std::max(D + ECART - 3.6f, .05f); Vitesse = 0; bArret = true; break; }
				}
			}

		// Une voiture arrêtée de travers dans un carrefour : on ne lui rentre pas dedans, même si les axes passent
		if (W.Attente < 8)
		{
			Debut = -W.S;
			for (int32_t k = W.Ici; k < W.N && Debut < 10; Debut += Elements[W.Chemin[k++]].Long)
			{
				const FElement& E = Elements[W.Chemin[k]];
				for (uint32_t c = 0; c < E.NConflits; ++c)
					for (const FPresent& Q : Sur[Conflits[E.Conflit + c].Autre])
					{
						const FVoiture& U = Voitures[Q.Voiture];
						if (Q.Voiture == i || U.V > 1 || !Dessus(Q)) continue;
						const float Demi = (Modeles[U.Modele].Long - Modeles[U.Modele].Large) / 2, Cx = std::cos(U.Pose.Cap), Cy = std::sin(U.Pose.Cap), Jeu = (M.Large + Modeles[U.Modele].Large) / 2 - .05f;
						for (float D = 0; D < std::min(Libre_, 10.f); D += 1.f)
						{
							SurChemin(W, W.S + D, P, Tx, Ty);
							const float T = std::clamp((P.X - U.Pose.X) * Cx + (P.Y - U.Pose.Y) * Cy, -Demi, Demi);
							if (std::hypot(P.X - U.Pose.X - T * Cx, P.Y - U.Pose.Y - T * Cy) < Jeu)
							{
								if (D > 0) { Libre_ = D + .5f; Vitesse = 0; bArret = false; }
								break;
							}
						}
					}
			}
		}

		// Vitesse de la rue, et celle des virages qui viennent
		SurChemin(W, W.S, P, Tx, Ty);
		float V0 = P.V * W.Allure;
		Debut = -W.S;
		for (int32_t k = W.Ici; k < W.N && Debut < Loin; Debut += Elements[W.Chemin[k++]].Long)
			if (k > W.Ici) V0 = std::min(V0, std::sqrt(std::pow(Points[Elements[W.Chemin[k]].Point].V * W.Allure, 2.f) + 2 * 1.5f * std::max(Debut, 0.f)));
		const float Ecart = ECART + std::max(0.f, W.V * SUIT + W.V * (W.V - Vitesse) / (2 * std::sqrt(ACCELERE * FREINE)));
		const float Reste = std::max(Libre_, .05f);
		float A = W.V < V0 ? ACCELERE * (1 - std::pow(W.V / V0, 4.f)) : std::max((V0 - W.V) * 2.f, -2.6f);
		if (Libre_ < 1e5f) A = std::min(A, ACCELERE * (1 - (Ecart / Reste) * (Ecart / Reste)));
		W.A += (std::clamp(A, -7.f, ACCELERE) - W.A) * std::min(1.f, Dt * 9);                 // sans à-coup
		if (A < -4) W.A = std::max(A, -7.f);
		const float Avant = W.V;
		W.V = std::max(0.f, W.V + W.A * Dt);
		float Pas = std::min((Avant + W.V) / 2 * Dt, std::max(0.f, Libre_ - (bArret ? ECART - .5f : .4f)));
		if (Pas <= 0) W.V = 0;
		W.S += Pas;
		W.Roue = std::fmod(W.Roue + Pas / M.Rayon, 6.2831853f);
		W.Attente = W.V < .4f ? W.Attente + Dt : std::max(0.f, W.Attente - 4 * Dt);
		W.Garee = W.Ici + 1 == W.N && W.V < .1f && Elements[W.Chemin[W.Ici]].NSuites == 0;
		while (W.Ici + 1 < W.N && W.S > Elements[W.Chemin[W.Ici]].Long) W.S -= Elements[W.Chemin[W.Ici++]].Long;
		Poser(W, false);

	}
	Peupler(C, false);
}
