#include "TahitiPietons.h"

#include <algorithm>
#include <cmath>

using namespace Trafic;

namespace TahitiPietonsInterne
{
	const float TOUR = 6.2831853f, EPAULES = .62f;                                            // m : deux passants qui se croisent

	const float LENT = 1.1f;                                                                  // m/s : le plus lent des passants

	float Ecart(float A)
	{
		return A - TOUR * std::floor(A / TOUR + .5f);
	}
}
using namespace TahitiPietonsInterne;

void FPietons::Preparer()
{
	Gens.assign(Maximum, {});
	Prises.assign(Haltes.size(), 0);
	Nombre = 0;
}

void FPietons::Croiser(const FCirculation& C)
{
	Coupes.assign(Aretes.size() + 1, 0);
	Croisees.clear();
	for (size_t a = 0; a < Aretes.size(); ++a)
	{
		Coupes[a] = uint32_t(Croisees.size());
		const FArete& E = Aretes[a];
		if (!E.Traversee) continue;
		const FLieu &A = Points[E.Point], &B = Points[E.Point + E.NPoints - 1];
		const float Dx = B.X - A.X, Dy = B.Y - A.Y;
		for (size_t e = 0; e < C.Elements.size(); ++e)
		{
			const FElement& V = C.Elements[e];
			const FPoint *Q = &C.Points[V.Point], &M = Q[V.NPoints / 2];
			if (std::fabs(M.X - A.X) > V.Long + E.Long || std::fabs(M.Y - A.Y) > V.Long + E.Long || std::fabs(M.Z - A.Z) > 6) continue;
			for (uint32_t i = 0; i + 1 < V.NPoints; ++i)
			{
				const float Ex = Q[i + 1].X - Q[i].X, Ey = Q[i + 1].Y - Q[i].Y, N = Dx * Ey - Dy * Ex, Fx = Q[i].X - A.X, Fy = Q[i].Y - A.Y;
				if (std::fabs(N) < 1e-5f) continue;
				const float U = (Fx * Ey - Fy * Ex) / N, S = (Fx * Dy - Fy * Dx) / N;
				if (U < 0 || U > 1 || S < 0 || S >= 1 || std::fabs(Q[i].Z - A.Z) > 2) continue;
				Croisees.push_back({ uint32_t(e), (i + S) * V.Long / (V.NPoints - 1), U * E.Long });
				break;
			}
		}
	}
	Coupes[Aretes.size()] = uint32_t(Croisees.size());
}

bool FPietons::Lire(const FArete& E, float S, FLieu& P, float& Tx, float& Ty) const
{
	const float Pas = E.Long / (E.NPoints - 1), U = std::clamp(S / std::max(Pas, 1e-3f), 0.f, E.NPoints - 1.001f);
	const uint32_t i = uint32_t(U);
	const float F = U - i;
	const FLieu &A = Points[E.Point + i], &B = Points[E.Point + i + 1];
	P = { A.X + F * (B.X - A.X), A.Y + F * (B.Y - A.Y), A.Z + F * (B.Z - A.Z), std::min(A.Gauche, B.Gauche), std::min(A.Droite, B.Droite) };
	const float L = std::max(std::hypot(B.X - A.X, B.Y - A.Y), 1e-3f);
	Tx = (B.X - A.X) / L;
	Ty = (B.Y - A.Y) / L;
	return true;
}

bool FPietons::Vu(const FCamera& C, float X, float Y, float Z)
{
	const float Dx = X - C.X, Dy = Y - C.Y, Dz = Z + 1 - C.Z, L = std::sqrt(Dx * Dx + Dy * Dy + Dz * Dz);
	return L < 12 || (Dx * C.Dx + Dy * C.Dy + Dz * C.Dz) > C.Cos * L;
}

// Au bout d'un trottoir : tout droit de préférence, une traversée de temps en temps, jamais deux de suite sans regarder, demi-tour si rien d'autre
void FPietons::Choisir(FPieton& W)
{
	const FArete& E = Aretes[W.Arete];
	const FNoeud& N = Noeuds[W.bVersB ? E.B : E.A];
	float Total = 0;
	W.Suivante = -1;
	for (uint32_t k = 0; k < N.NLiens; ++k)
	{
		const int32_t A = Liens[N.Lien + k];
		if (A == W.Arete) continue;
		const FArete& F = Aretes[A];
		const float Poids = F.Traversee ? (E.Traversee ? 0.f : 2.f) : .3f + std::min(F.Foule, 6.f) * std::min(F.Long / 20, 1.f);
		Total += Poids;
		if (Poids > 0 && Alea() * Total < Poids) W.Suivante = A;
	}
}

// Un corps et une tenue tirés au sort : de douze essais, celui qui ressemble le moins à ceux qui sont là. Le même corps revient ; pas deux fois la même personne à la fois
void FPietons::Habiller(FPieton& W, int32_t Geste)
{
	const int32_t N = int32_t(Personnages.size());
	const bool bMarche = Geste == MARCHE, bAssis = Geste >= ASSIS && Geste <= ATTABLE;
	float Loin = -1;
	int32_t Mieux = 0;
	for (int32_t e = 0; e < 12; ++e)
	{
		const int32_t Q = std::min(int32_t(Alea() * N), N - 1);
		const FTenue T = Tirer(Hasard, Personnages[Q].Porte, bSoleil);
		float D = 1e9f;
		for (const FPieton& U : Gens)
		{
			if (&U == &W || U.Qui < 0) continue;
			const float L = std::hypot(U.X - W.X, U.Y - W.Y);
			D = std::min(D, (Difference(T, U.Tenue) + (U.Qui == Q ? 0 : .35f)) * (1 + L / 12));
		}
		if (D > Loin) { Loin = D; Mieux = Q; W.Tenue = T; }
	}
	W.Qui = Mieux;
	const FPersonnage& P = Personnages[Mieux];
	const float Sort = Alea();
	W.Taille = bAssis ? .98f + .04f * Alea() : .94f + .11f * Alea();                          // assis, les pieds et le siège ne laissent pas de jeu
	if (bAssis) W.Tenue.Corpulence = std::min(W.Tenue.Corpulence, .6f);
	W.Rythme = .85f + .3f * Alea();
	W.Geste = Geste;
	W.Demarche = bMarche && Sort < .07f ? MARCHE_ECRAN : bMarche && Sort > (P.bFemme ? .84f : .95f) ? MARCHE_PANIER : MARCHE;
	W.Dernier = !bMarche ? Geste : W.Demarche == MARCHE_ECRAN ? ECRAN : W.Demarche == MARCHE && Sort > .7f ? HANCHE : ATTEND;
	if (W.Demarche == MARCHE_PANIER) W.Tenue.Objets |= PANIER;
	if (W.Dernier == TELEPHONER || W.Dernier == ECRAN || W.Dernier == ASSIS_ECRAN) W.Tenue.Objets |= TELEPHONE;
	// L'allure part de celle du mouvement : femmes 1,2 m/s, hommes 1 m/s à la source ; de 1,1 à 1,5 m/s ici
	W.Allure = std::clamp(P.Bandes[MARCHE].Vitesse * (1.06f + .22f * Alea()), 1.1f, 1.5f);
	W.Pas = Alea() * P.Bandes[MARCHE].Duree;
	W.Debout = Alea() * P.Bandes[W.Dernier].Duree;
}

bool FPietons::Naitre(const FCamera& C, bool bToutDeSuite)
{
	int32_t i = 0;
	while (i < int32_t(Gens.size()) && Gens[i].Qui >= 0) ++i;
	if (i == int32_t(Gens.size()) || Pres.empty()) return false;
	float R = Alea() * Voulus;
	const FArete* E = nullptr;
	int32_t A = 0;
	for (uint32_t a : Pres)
	{
		E = &Aretes[A = a];
		if ((R -= E->Foule * E->Long * .01f) <= 0) break;
	}
	FPieton W;
	W.Arete = A;
	W.S = Alea() * E->Long;
	W.bVersB = Alea() < .5f;
	FLieu P;
	float Tx, Ty;
	Lire(*E, W.S, P, Tx, Ty);
	const float D = std::sqrt((P.X - C.X) * (P.X - C.X) + (P.Y - C.Y) * (P.Y - C.Y) + (P.Z - C.Z) * (P.Z - C.Z));
	if (E->Traversee || D > Rayon || (!bToutDeSuite && D < .85f * Rayon && Vu(C, P.X, P.Y, P.Z))) return false;
	for (const FPieton& U : Gens) if (U.Qui >= 0 && std::hypot(U.X - P.X, U.Y - P.Y) < 1.2f) return false;
	W.X = P.X; W.Y = P.Y; W.Z = P.Z;
	Gens[i] = W;
	FPieton& N = Gens[i];
	Habiller(N, MARCHE);
	N.V = N.Allure;
	N.Decale = .12f + .22f * Alea();
	N.Cote = N.Decale;
	N.Cap = N.Vise = std::atan2(N.bVersB ? Ty : -Ty, N.bVersB ? Tx : -Tx);
	Choisir(N);
	Poser(N, 0);
	N.X0 = N.X; N.Y0 = N.Y; N.Z0 = N.Z; N.Cap0 = N.Cap; N.Pas0 = N.Pas; N.Debout0 = N.Debout; N.Fondu0 = N.Fondu;
	++Nombre;
	return true;
}

void FPietons::Peupler(const FCamera& C, bool bToutDeSuite)
{
	if (bToutDeSuite)
	{
		for (FPieton& W : Gens) W.Qui = -1;
		std::fill(Prises.begin(), Prises.end(), uint8_t(0));
		Nombre = 0;
	}
	if (bToutDeSuite || Rappel <= 0)
	{
		Rappel = .7f;
		Pres.clear();
		Voulus = 0;
		for (uint32_t a = 0; a < Aretes.size(); ++a)
		{
			const FArete& E = Aretes[a];
			const FLieu& P = Points[E.Point + E.NPoints / 2];
			const float D = std::sqrt((P.X - C.X) * (P.X - C.X) + (P.Y - C.Y) * (P.Y - C.Y) + (P.Z - C.Z) * (P.Z - C.Z));
			if (E.Traversee || D > Rayon + .5f * std::min(E.Long, 60.f)) continue;
			Pres.push_back(a);
			Voulus += E.Foule * E.Long * .01f;
		}
	}
	// Ceux qui attendent ou parlent : toujours aux mêmes endroits
	const int32_t H = int32_t(Haltes.size()), Combien = bToutDeSuite ? H : std::min(H, int32_t(Tournee));
	Tournee -= bToutDeSuite ? Tournee : float(Combien);
	int32_t Arretes = 0;
	for (const FPieton& W : Gens) Arretes += W.Qui >= 0 && W.Halte >= 0;
	for (int32_t n = 0; n < Combien; ++n)
	{
		Tour = (Tour + 1) % H;
		const FHalte& Q = Haltes[Tour];
		const float D = std::sqrt((Q.X - C.X) * (Q.X - C.X) + (Q.Y - C.Y) * (Q.Y - C.Y) + (Q.Z - C.Z) * (Q.Z - C.Z));
		if (Prises[Tour] || Q.Seuil > Part || D > Rayon || Arretes >= Maximum / 2 || (!bToutDeSuite && D < .85f * Rayon && Vu(C, Q.X, Q.Y, Q.Z))) continue;
		int32_t i = 0;
		while (i < int32_t(Gens.size()) && Gens[i].Qui >= 0) ++i;
		if (i == int32_t(Gens.size())) break;
		FPieton W;
		W.X = Q.X; W.Y = Q.Y; W.Z = Q.Z;
		Gens[i] = W;
		FPieton& N = Gens[i];
		Habiller(N, Q.Geste);
		N.Halte = Tour;
		N.Fondu = N.Fondu0 = 1;
		N.Cap = N.Vise = N.Cap0 = Q.Cap;
		N.X0 = N.X; N.Y0 = N.Y; N.Z0 = N.Z; N.Debout0 = N.Debout;
		Prises[Tour] = 1;
		++Nombre;
		++Arretes;
	}
	for (FPieton& W : Gens)
	{
		if (W.Qui < 0) continue;
		const float D = std::sqrt((W.X - C.X) * (W.X - C.X) + (W.Y - C.Y) * (W.Y - C.Y) + (W.Z - C.Z) * (W.Z - C.Z));
		if (D < Rayon + 15 || (D < Rayon + 60 && Vu(C, W.X, W.Y, W.Z))) continue;
		if (W.Halte >= 0) Prises[W.Halte] = 0;
		W.Qui = -1;
		--Nombre;
	}
	const int32_t But = std::min(Maximum - Arretes, int32_t(Voulus * Part + .5f));
	int32_t Essais = bToutDeSuite ? But * 6 : int32_t(Venues);
	Venues -= bToutDeSuite ? Venues : float(Essais);
	for (; Essais > 0 && Nombre - Arretes < But; --Essais) Naitre(C, bToutDeSuite);
}

void FPietons::Image()
{
	for (FPieton& W : Gens)
	{
		W.X0 = W.X; W.Y0 = W.Y; W.Z0 = W.Z; W.Cap0 = W.Cap; W.Pas0 = W.Pas; W.Debout0 = W.Debout; W.Fondu0 = W.Fondu;
	}
}

// Peut-on s'engager sur le passage ? Voie par voie : personne n'y arrive avant qu'on l'ait quittée, ou la voiture s'est arrêtée avant
bool FPietons::Passe(const FPieton& W, const FCirculation& C) const
{
	const FArete& E = Aretes[W.Suivante];
	const bool bDebut = E.A == (W.bVersB ? Aretes[W.Arete].B : Aretes[W.Arete].A);
	for (uint32_t c = Coupes[W.Suivante]; c < Coupes[W.Suivante + 1]; ++c)
	{
		const FCoupe& X = Croisees[c];
		const float Quitte = ((bDebut ? X.U : E.Long - X.U) + 1.6f) / LENT + 1;                 // s : une demi-largeur de voiture, l'épaule, et le premier pas
		for (const FCirculation::FPresent& P : C.Sur_(X.Element))
		{
			const FVoiture& U = C.Voitures[P.Voiture];
			if (U.Place < 0 || P.Avant - C.Modeles[U.Modele].Long > X.S + 1.2f) continue;        // déjà passée
			if (P.Avant > X.S - (U.V > .6f ? 1.2f : .4f)) return false;                          // dessus ; arrêtée juste devant, elle le laisse passer
			if (U.V > .6f && C.Arrivee(P, X.S - .8f) < Quitte) return false;
		}
	}
	return true;
}

// Sur le passage : une voiture arrêtée en travers du chemin
bool FPietons::Barre(const FPieton& W, const FCirculation& C) const
{
	const float X = W.X + .9f * std::cos(W.Vise), Y = W.Y + .9f * std::sin(W.Vise), Cote = W.V < .15f ? .7f : .3f;       // arrêté, il attend que la voiture se soit écartée : sinon tous deux repartent et s'arrêtent sans fin
	for (const FVoiture& U : C.Voitures)
	{
		if (U.Place < 0 || std::fabs(X - U.Pose.X) > 6 || std::fabs(Y - U.Pose.Y) > 6 || std::fabs(W.Z - U.Pose.Z) > 2) continue;
		const float Cx = std::cos(U.Pose.Cap), Cy = std::sin(U.Pose.Cap), Dx = X - U.Pose.X, Dy = Y - U.Pose.Y;
		if (std::fabs(Dx * Cx + Dy * Cy) < C.Modeles[U.Modele].Long / 2 + .3f && std::fabs(Dy * Cx - Dx * Cy) < C.Modeles[U.Modele].Large / 2 + Cote) return true;
	}
	return false;
}

void FPietons::Gener(std::vector<FObstacle>& O, const FCirculation& C) const
{
	for (const FPieton& W : Gens)
	{
		if (W.Qui < 0 || W.Halte >= 0) continue;
		if (Aretes[W.Arete].Traversee)
		{
			const float Cx = std::cos(W.Cap), Cy = std::sin(W.Cap);
			O.push_back({ W.X, W.Y, .5f, true });
			if (W.V < .15f) continue;                                                             // il laisse passer une voiture : elle peut avancer
			O.push_back({ W.X + 1.6f * Cx, W.Y + 1.6f * Cy, .7f, true });
			for (float D = 3.f; D < 9 && D < (W.bVersB ? Aretes[W.Arete].Long - W.S : W.S) - .8f; D += 1.5f) O.push_back({ W.X + D * Cx, W.Y + D * Cy, .5f, false });   // les voies qu'il va traverser
		}
		else if (W.Suivante >= 0 && Aretes[W.Suivante].Traversee && (W.bEngage || (W.Attente > .8f && W.Attente < 12 && C.ReglePar(W.Suivante) < 0)))          // il part, ou il attend au bord : les voitures qui le peuvent s'arrêtent
		{
			const FArete& E = Aretes[W.Suivante];
			FLieu P;
			float Tx, Ty;
			const bool bDebut = E.A == (W.bVersB ? Aretes[W.Arete].B : Aretes[W.Arete].A);
			for (const float D : { .35f, .65f }) { Lire(E, bDebut ? E.Long * D : E.Long * (1 - D), P, Tx, Ty); O.push_back({ P.X, P.Y, .6f, false }); }
		}
	}
}

void FPietons::Poser(FPieton& W, float Dt)
{
	const FArete& E = Aretes[W.Arete];
	FLieu P;
	float Tx, Ty;
	Lire(E, W.S, P, Tx, Ty);
	const float Sens = W.bVersB ? 1.f : -1.f;
	Tx *= Sens; Ty *= Sens;
	const float Cote = std::clamp(W.Cote, -(W.bVersB ? P.Gauche : P.Droite), W.bVersB ? P.Droite : P.Gauche);
	const float X = P.X - Ty * Cote, Y = P.Y + Tx * Cote;                                     // à droite de la ligne
	W.Cote = Cote;
	if (Dt <= 0) { W.X = X; W.Y = Y; W.Z = P.Z; return; }
	// Il rejoint sa ligne en douceur : pas de saut au coin d'une rue
	const float Ax = W.X, Ay = W.Y, K = std::min(std::min(1.f, Dt * 7), 1.35f * std::max(W.V, .5f) * Dt / std::max(std::hypot(X - W.X, Y - W.Y), 1e-4f));
	W.X += (X - W.X) * K; W.Y += (Y - W.Y) * K; W.Z += (P.Z - W.Z) * std::min(1.f, Dt * 9);
	const float Parcouru = std::hypot(W.X - Ax, W.Y - Ay);
	if (Parcouru > .15f * Dt) W.Vise = std::atan2(W.Y - Ay, W.X - Ax);
	const FPersonnage& Q = Personnages[W.Qui];
	const FBande& M = Q.Bandes[MARCHE];
	W.Pas = std::fmod(W.Pas + Parcouru / W.Taille / M.Vitesse * Q.Cadence[MARCHE], float(M.Duree));   // les jambes suivent le chemin fait, jamais l'inverse
}

void FPietons::Avancer(float Dt, const FCamera& C, const FCirculation& Voitures, bool bJoueur)
{
	Rappel -= Dt;
	for (FPieton& W : Gens)
	{
		if (W.Qui < 0) continue;
		const FPersonnage& Q = Personnages[W.Qui];
		const FBande& B = Q.Bandes[W.Dernier];
		if (W.Fondu > 0) W.Debout = std::fmod(W.Debout + Dt * W.Rythme * Q.Cadence[W.Dernier], float(B.Duree));
		if (W.Halte >= 0) continue;
		const FArete& E = Aretes[W.Arete];
		const float Reste = W.bVersB ? E.Long - W.S : W.S;
		float Vise = W.Allure, Droite = W.Decale;

		// Devant lui : on suit celui qui va dans le même sens ou on le double par la gauche ; on croise les autres par la droite, sans s'arrêter ; on contourne ou on attend le joueur
		const float Cx = std::cos(W.Vise), Cy = std::sin(W.Vise);
		const auto Regarder = [&](float X, float Y, float& Devant, float& Travers)
		{
			const float Dx = X - W.X, Dy = Y - W.Y;
			Devant = Dx * Cx + Dy * Cy;
			Travers = -Dx * Cy + Dy * Cx;
			return Devant > .02f && Devant < 5 && std::fabs(Travers) < EPAULES;
		};
		float Devant, Travers;
		for (const FPieton& U : Gens)
		{
			if (U.Qui < 0 || &U == &W || std::fabs(U.X - W.X) > 5 || std::fabs(U.Y - W.Y) > 5 || std::fabs(U.Z - W.Z) > 2 || !Regarder(U.X, U.Y, Devant, Travers)) continue;
			if (U.Halte < 0 && std::cos(U.Vise - W.Vise) > .4f)
			{
				if (U.V < W.Allure - .12f && U.V > .3f) Droite = -.45f;
				if (Devant < 1.5f) Vise = std::min(Vise, std::max(0.f, U.V + .8f * (Devant - .85f)));
			}
			else
			{
				Droite = U.Halte >= 0 && Travers > 0 ? -.5f : .5f;
				if (Devant < 1 && std::fabs(Travers) < .4f) Vise = std::min(Vise, .8f);
			}
		}
		if (bJoueur && Regarder(C.X, C.Y, Devant, Travers))
		{
			Droite = Travers > 0 ? -.6f : .6f;
			if (Devant < 1.3f) Vise = std::min(Vise, std::max(0.f, Devant - .7f));
		}
		if (W.Attente > 3 && Vise < .3f && !(W.Suivante >= 0 && Aretes[W.Suivante].Traversee)) { W.bVersB = !W.bVersB; W.Attente = 0; Choisir(W); W.Vise += 3.14f; continue; }      // coincé : il repart
		W.Cote += std::clamp(Droite - W.Cote, -.45f * Dt, .45f * Dt);

		const bool bTraverse = W.Suivante >= 0 && Aretes[W.Suivante].Traversee && !E.Traversee;
		const int32_t Feu = bTraverse ? Voitures.ReglePar(W.Suivante) : -1;
		if (W.Demi > 0)                                                                          // au bout d'une impasse : une pause, puis il revient
		{
			Vise = 0;
			if ((W.Demi -= Dt) <= 0) { W.bVersB = !W.bVersB; Choisir(W); FLieu P; float Tx, Ty; Lire(E, W.S, P, Tx, Ty); W.Vise = std::atan2(W.bVersB ? Ty : -Ty, W.bVersB ? Tx : -Tx); W.Cote = -W.Cote; }
		}
		else if (bTraverse && (!W.bEngage || Feu >= 0) && Reste < 1.6f + W.V * W.V / 3)
		{
			const float Bord = Reste - (.2f + .5f * ((&W - Gens.data()) % 3));                       // chacun sa place au bord
			// Avec un feu : au vert seulement. Sans feu : il s'arrête, regarde, et passe s'il a le temps
			W.bEngage = (Feu >= 0 ? Voitures.Couleurs[Feu] == VERT && (W.bEngage || Passe(W, Voitures)) : W.Attente > .5f && Passe(W, Voitures));
			if (!W.bEngage) Vise = Bord < .1f ? 0 : std::min(Vise, std::sqrt(3 * std::max(Bord, .02f)));
			if (!W.bEngage && Bord < .2f)                                                           // il regarde de l'autre côté
			{
				const FArete& F = Aretes[W.Suivante];
				const FLieu &A = Points[F.Point], &Z = Points[F.Point + F.NPoints - 1];
				const bool bDebut = F.A == (W.bVersB ? E.B : E.A);
				W.Vise = bDebut ? std::atan2(Z.Y - A.Y, Z.X - A.X) : std::atan2(A.Y - Z.Y, A.X - Z.X);
				Vise = 0;
				if (W.Attente > (Feu >= 0 ? 150 : 25)) { W.Suivante = -1; W.Demi = .01f; }
			}
		}
		if (E.Traversee) Vise = Barre(W, Voitures) ? 0 : std::max(Vise, 1.1f);
		W.V += std::clamp(Vise - W.V, -2.6f * Dt, 1.6f * Dt);
		if (W.V < .02f && Vise < .02f) W.V = 0;                                                    // sans la seconde condition, au-delà de 80 images par seconde, personne ne repart
		W.Attente = W.V < .15f ? W.Attente + Dt : 0;
		W.S += (W.bVersB ? 1 : -1) * W.V * Dt;
		if (Feu >= 0 && !W.bEngage && (W.bVersB ? W.S >= E.Long : W.S <= 0)) { W.S = W.bVersB ? E.Long - .01f : .01f; W.V = 0; }      // passé au rouge à un pas du bord : il reste sur le trottoir
		if (W.Demi <= 0 && (W.bVersB ? W.S >= E.Long : W.S <= 0))
		{
			W.bEngage = false;
			if (W.Suivante < 0)
			{
				W.S = W.bVersB ? E.Long : 0;
				W.Demi = 1.5f + 2 * Alea();
				if (!Vu(C, W.X, W.Y, W.Z)) { W.Qui = -1; --Nombre; continue; }                       // personne ne le voit : il entre quelque part
			}
			else
			{
				const uint32_t N = W.bVersB ? E.B : E.A;
				const float Trop = std::max(0.f, W.bVersB ? W.S - E.Long : -W.S);
				W.Arete = W.Suivante;
				const FArete& F = Aretes[W.Arete];
				W.bVersB = F.A == N;
				W.S = W.bVersB ? std::min(Trop, F.Long) : std::max(F.Long - Trop, 0.f);
				Choisir(W);
			}
		}
		Poser(W, Dt);
		W.Fondu += std::clamp((W.V < .25f ? 1.f : 0.f) - W.Fondu, -Dt * 3.5f, Dt * 3.5f);
		W.Cap += std::clamp(Ecart(W.Vise - W.Cap), -4.2f * Dt, 4.2f * Dt);
	}
	Tournee += Dt * 1200;                                                                     // au même rythme quel que soit le nombre d'images
	Venues += Dt * 90;
	Peupler(C, false);
}
