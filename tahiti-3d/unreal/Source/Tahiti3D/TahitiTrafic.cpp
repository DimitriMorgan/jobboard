#include "TahitiTrafic.h"

#include <algorithm>
#include <cmath>

using namespace Trafic;

namespace TahitiTraficInterne
{
	const float ACCELERE = 1.7f, FREINE = 2.2f, SUIT = 1.25f, ECART = 1.8f;             // m/s², s, m : conduite calme en ville
	const float VOIT = 85.f;                                                            // m : ce que le conducteur regarde devant lui
	const int32_t CHEMIN = 24, PASSE = 8;
	const float PLACE_ANNEAU = 11.f;                                                     // m d'anneau par voiture : au-delà, un rond-point se fige
	const uint8_t ANNEAU = 12;                                                           // rang d'un anneau et de ses sorties : le double de celui de 88_vie.py
	const float DEGAGE = .8f;                                                            // m : derrière une voiture qui vient de libérer un croisement

	const float JAUNE = 3.f;                                                            // s d'orange, comme 96_feux.py
	const float DEVANT = .2f;                                                            // m entre le nez de la voiture et sa ligne
	const float ELAN = 9.f;                                                              // m : au vert, la file demande le passage d'autant plus loin

	/** Secondes pour parcourir D mètres en partant à V, sans traîner ni dépasser Haut. */
	float Temps(float D, float V, float Haut)
	{
		const float A = 1.5f;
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

	// Ronds-points : les éléments d'un même anneau, et ce qu'il contient sans se figer
	Anneau.assign(Elements.size(), -1);
	Tenir.clear();
	for (int32_t e = 0; e < int32_t(Elements.size()); ++e)
	{
		if (Anneau[e] >= 0 || !(Elements[e].Drapeaux & ROND)) continue;
		std::vector<int32_t> Pile{ e };
		Anneau[e] = int32_t(Tenir.size());
		float Longueur = 0;
		while (!Pile.empty())
		{
			const FElement& E = Elements[Pile.back()];
			Pile.pop_back();
			Longueur += E.Long;
			for (uint32_t s = 0; s < E.NSuites; ++s)
			{
				const int32_t f = Suites[E.Suite + s].Element;
				if (Anneau[f] < 0 && (Elements[f].Drapeaux & ROND)) { Anneau[f] = Anneau[e]; Pile.push_back(f); }
			}
		}
		Tenir.push_back(std::max(2, int32_t(Longueur / PLACE_ANNEAU)));
	}
	Dedans.assign(Tenir.size(), 0);
	Patience.assign(Tenir.size(), 0.f);

	LigneDe.assign(Elements.size(), -1);
	for (int32_t l = 0; l < int32_t(Lignes.size()); ++l) LigneDe[Lignes[l].Element] = l;
	std::sort(Reglees.begin(), Reglees.end(), [](const FReglee& A, const FReglee& B) { return A.Arete < B.Arete; });
	Couleurs.assign(Groupes.size(), ROUGE);
	Restes.assign(Groupes.size(), 0.f);
	Allumer();
}

// Couleur de chaque groupe à cet instant
void FCirculation::Allumer()
{
	for (size_t g = 0; g < Groupes.size(); ++g)
	{
		const FGroupe& X = Groupes[g];
		const FCarrefour& C = Carrefours[X.Carrefour];
		const float U = std::fmod(Temps + C.Decalage + C.Cycle - X.Debut, C.Cycle), Fin = X.Vert + (X.Genre == 0 ? JAUNE : 0.f);
		Couleurs[g] = U < X.Vert ? VERT : U < Fin ? ORANGE : ROUGE;
		Restes[g] = (U < X.Vert ? X.Vert : U < Fin ? Fin : C.Cycle) - U;
	}
}

int32_t FCirculation::ReglePar(int32_t Arete) const
{
	const auto R = std::lower_bound(Reglees.begin(), Reglees.end(), uint32_t(Arete), [](const FReglee& A, uint32_t B) { return A.Arete < B; });
	return R != Reglees.end() && R->Arete == uint32_t(Arete) ? int32_t(R->Groupe) : -1;
}

// Le premier feu devant elle qui l'arrête. À l'orange, elle passe seulement si elle franchit la ligne avant le rouge.
void FCirculation::Regarder(FVoiture& W)
{
	W.Feu = -1;
	float Debut = -W.S;
	for (int32_t k = W.Ici; k < W.N && Debut < VOIT; Debut += Elements[W.Chemin[k++]].Long)
	{
		const int32_t l = LigneDe[W.Chemin[k]];
		if (l < 0 || Debut + Lignes[l].S < 0) continue;                                     // sans feu, ou ligne déjà franchie
		const uint32_t g = Lignes[l].Groupe;
		if (Couleurs[g] == VERT || (Couleurs[g] == ORANGE && Debut + Lignes[l].S < W.V * (Restes[g] - .3f))) continue;
		W.Feu = k;
		W.Accord = std::min(W.Accord, k);                                                   // le carrefour ne lui est plus promis
		return;
	}
}

// Un feu l'arrête avant l'abscisse S de cet élément
bool FCirculation::Retenue(const FPresent& P, uint32_t Element, float S) const
{
	const int32_t Feu = Voitures[P.Voiture].Feu;
	return Feu >= 0 && (P.Rang > Feu || (P.Rang == Feu && Lignes[LigneDe[Element]].S < S + .3f));
}

float FCirculation::Arrivee(const FPresent& P, float S) const
{
	const FVoiture& U = Voitures[P.Voiture];
	return Retenue(P, U.Chemin[P.Rang], S) ? 1e6f : TahitiTraficInterne::Temps(S - P.Avant, U.V, 11);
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
	int32_t Compte = -1;
	if (W.Motif == COMPLET)
		if (const int32_t R = std::max(Rond(W, W.Accord + 1), Rond(W, W.Accord + 2)); R >= 0) Patience[R] = std::max(Patience[R], W.Attente);
	auto Ajouter = [&](int32_t k, float Avant)
	{
		if (const int32_t R = Anneau[W.Chemin[k]]; R >= 0 && R != Compte && k <= W.Accord) ++Dedans[Compte = R];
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
	std::fill(Dedans.begin(), Dedans.end(), 0);
	std::fill(Patience.begin(), Patience.end(), 0.f);
	for (int32_t i = 0; i < int32_t(Voitures.size()); ++i) if (Voitures[i].Place >= 0) Inscrire(i);
}

// Element est sur sa route, juste avant ou juste après : qui s'y trouve la suit ou la précède, et n'est pas en travers
bool FCirculation::SaRoute(const FVoiture& W, int32_t k, uint32_t Element) const
{
	for (int32_t q = std::max(0, k - 6); q < std::min(W.N, k + 7); ++q) if (q != k && W.Chemin[q] == int32_t(Element)) return true;
	return false;
}

// j est arrêtée et attend i, directement ou par d'autres : si i l'attendait aussi, plus personne ne bougerait
bool FCirculation::Boucle(int32_t i, int32_t j) const
{
	for (int32_t n = 0; n < 16 && j >= 0; ++n)
	{
		if (j == i) return true;
		const FVoiture& U = Voitures[j];
		if (U.Place < 0 || U.V > .3f) return false;
		j = U.Par;
	}
	return false;
}

// La voiture i peut-elle prendre l'élément k de son chemin, à Distance mètres devant elle ? Oui si chaque croisement est vide, ou s'il le sera quand elle y arrivera.
bool FCirculation::Libre(int32_t i, int32_t k, float Distance, bool bPose)
{
	FVoiture& W = Voitures[i];
	const FElement& E = Elements[W.Chemin[k]];
	const float Long = Modeles[W.Modele].Long, Allant_ = Allant(W.Chemin[k]);
	const auto Non = [&](int32_t j, EMotif Motif) { W.ParRefus = j; W.Refus = Motif; return false; };
	if (E.Drapeaux & ETROITE)
		for (const FPresent& P : Sur[E.Oppose]) if (P.Voiture != i && Tient(P)) return Non(P.Voiture, PROMIS);
	for (uint32_t c = 0; c < E.NConflits; ++c)
	{
		const FConflit& X = Conflits[E.Conflit + c];
		if (X.Soeurs || Sur[X.Autre].empty() || SaRoute(W, k, X.Autre)) continue;
		if (bPose && Distance < -X.S1 - Long) continue;
		const float Arrive = TahitiTraficInterne::Temps(Distance + X.S0, W.V, 11), Sort = TahitiTraficInterne::Temps(Distance + X.S1 + DEGAGE + Long, W.V, Allant_);
		for (const FPresent& P : Sur[X.Autre])
		{
			if (P.Voiture == i) continue;
			const FVoiture& U = Voitures[P.Voiture];
			const float Reste = X.T1 + DEGAGE + Modeles[U.Modele].Long - P.Avant;
			if (Reste < 0 || Retenue(P, X.Autre, X.T0)) continue;                                // déjà passée, ou au feu
			if (bPose) { if (Tient(P)) return Non(P.Voiture, PROMIS); continue; }
			const float Vient = TahitiTraficInterne::Temps(X.T0 - P.Avant, U.V, 11);
			if (Tient(P))
			{
				// Arrêtée à sa ligne, le nez à peine dans le croisement : on passe devant elle si la place y est (Avancer le vérifie)
				if (U.V < .3f && P.Rang == U.Ici && U.Ici == U.Accord && !Elements[X.Autre].Raccord && (W.Attente > 2 || Boucle(i, P.Voiture))) continue;
				if (U.V < .3f && P.Avant < X.T0 + .5f && Boucle(i, P.Voiture)) continue;             // elle attend que l'on parte
				if (U.V > 1 && TahitiTraficInterne::Temps(Reste, U.V, Allant(X.Autre)) + .5f < Arrive) continue;       // elle aura dégagé
				if (P.Avant < X.T0 && Sort + 1.f < Vient) continue;                              // on aura dégagé avant qu'elle n'arrive
				return Non(P.Voiture, PROMIS);
			}
			// Elle n'a pas encore le passage. Qui attend à sa ligne depuis longtemps finit par passer, sauf devant un anneau ; sinon la rue la plus importante passe
			const bool bPrete = U.Ici == U.Accord && P.Rang == U.Accord + 1 && (U.Motif == PROMIS || U.Motif == PRIORITE);
			if (bPrete && E.Rang < ANNEAU && U.Attente > 10 && U.Attente > W.Attente + 6) return Non(P.Voiture, PRIORITE);
			if (W.Attente < 8 && U.Attente < 2 && Elements[X.Autre].Rang > E.Rang && Vient < Sort + 1) return Non(P.Voiture, PRIORITE);
		}
	}
	return true;
}

// Prend d'un coup tout ce qui se tient, le carrefour et la place pour en sortir : personne ne s'arrête au milieu
bool FCirculation::Engager(int32_t i, int32_t k, float Distance, bool bPose)
{
	FVoiture& W = Voitures[i];
	const float Long = Modeles[W.Modele].Long;
	const auto Non = [&](int32_t j, EMotif Motif) { W.ParRefus = j; W.Refus = Motif; return false; };
	// Chacun son tour dans la file : qui réserve derrière une voiture arrêtée bloque les autres pour rien
	float Moi = W.S;
	for (int32_t q = W.Ici; q < k && !bPose; Moi -= Elements[W.Chemin[q++]].Long)
		for (const FPresent& P : Sur[W.Chemin[q]])
			if (P.Voiture != i && P.Rang == Voitures[P.Voiture].Accord && (P.Avant > Moi || (P.Avant == Moi && P.Voiture < i))) return Non(P.Voiture, SUIT_);
	const int32_t Entre = Rond(W, k) >= 0 ? Rond(W, k) : Rond(W, k + 1);
	const bool bEntre = !bPose && Entre >= 0 && Rond(W, k) != Entre && Rond(W, k - 1) != Entre;
	if (bEntre && (Dedans[Entre] >= Tenir[Entre] || Patience[Entre] > W.Attente + 5)) return Non(-1, COMPLET);           // plein, ou une autre attend d'y entrer depuis plus longtemps
	int32_t m = k;
	float D = Distance;
	for (;; ++m)
	{
		if (m >= W.N) { --m; break; }
		const FElement& E = Elements[W.Chemin[m]];
		if (!Libre(i, m, D, bPose)) return false;
		D += E.Long;
		if (E.Raccord || (E.Drapeaux & ETROITE)) continue;
		// Une voie trop courte pour y attendre : on prend aussi le carrefour suivant, sauf dans un rond-point, où l'on est prioritaire, ou quand il ne se libère jamais en même temps
		if (E.Long > Long + 2 || (E.Drapeaux & ROND) || W.Attente > 15) break;
		if (!bPose)                                                                       // quelqu'un y attend déjà : c'est à lui de passer d'abord
			for (const FPresent& P : Sur[W.Chemin[m]]) if (P.Voiture != i && P.Rang == Voitures[P.Voiture].Accord) return Non(P.Voiture, PLEIN);
	}
	const FElement& Sortie = Elements[W.Chemin[m]];
	if (!bPose && !Sortie.Raccord)
	{
		float Place = Sortie.Long, Pris = 0, Viennent = 0;
		int32_t Derniere = -1;
		for (const FPresent& P : Sur[W.Chemin[m]])
		{
			const FVoiture& U = Voitures[P.Voiture];
			if (P.Voiture == i || !Tient(P)) continue;
			const float LongU = Modeles[U.Modele].Long;
			if (Sortie.Drapeaux & ROND) { if (Dessus(P) && U.V < 1.5f) return Non(P.Voiture, PLEIN); continue; }
			if (P.Rang > U.Ici) Viennent += LongU + ECART;
			else if (U.V < 2 && P.Avant - LongU < Place) { Place = P.Avant - LongU; Derniere = P.Voiture; }
			Pris += LongU + ECART;
			if (Sortie.Long <= Long + 2) return Non(P.Voiture, PLEIN);
			if (Derniere < 0) Derniere = P.Voiture;
		}
		if (Pris > 0 && (Place - Viennent < Long + 1 || Sortie.Long - Pris < Long + 1)) return Non(Derniere, PLEIN);
	}
	++Promis;
	for (int32_t q = k; q <= m; ++q) W.Ordre[q] = Promis;
	W.Accord = m;
	if (bEntre) ++Dedans[Entre];
	if (!bPose)
		for (int32_t q = k; q <= m; ++q)
		{
			const FElement& E = Elements[W.Chemin[q]];
			for (uint32_t c = 0; c < E.NConflits; ++c)
			{
				const FConflit& X = Conflits[E.Conflit + c];
				// Celles qui avaient déjà le passage et arriveront après : elles passeront après
				for (const FPresent& P : Sur[X.Autre])
				{
					FVoiture& U = Voitures[P.Voiture];
					if (P.Voiture != i && Tient(P) && P.Avant < X.T0 && !(U.V > 1 && TahitiTraficInterne::Temps(X.T1 + DEGAGE + Modeles[U.Modele].Long - P.Avant, U.V, Allant(X.Autre)) + .5f < TahitiTraficInterne::Temps(Distance + X.S0, W.V, 11))) U.Ordre[P.Rang] = ++Promis;
				}
			}
			Distance += E.Long;
		}
	W.ParRefus = -1;
	W.Refus = RIEN;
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
	// Au-delà de la ligne, elle partirait au rouge
	const int32_t l = LigneDe[Q.Element];
	if (l >= 0 && Q.S > Lignes[l].S - .3f) return false;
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
	if (l >= 0 && Couleurs[Lignes[l].Groupe] != VERT) N.V = std::min(N.V, std::sqrt(2 * FREINE * std::max(Lignes[l].S - Q.S - 1, 0.f)));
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
	const int32_t N = int32_t(Places.size()), Combien = bToutDeSuite ? N : std::min(int32_t(Tournee), N);
	Tournee -= bToutDeSuite ? Tournee : float(Combien);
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
		if (D > Rayon + 120 || (!Voulue(W.Place) && !Vu(C, W.Pose.X, W.Pose.Y, W.Pose.Z)) || (W.Garee && !Vu(C, W.Pose.X, W.Pose.Y, W.Pose.Z)) || (W.Attente > 40 && (D > 250 || !Vu(C, W.Pose.X, W.Pose.Y, W.Pose.Z)))) Retirer(i, C);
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
	Allumer();
	for (FVoiture& W : Voitures) if (W.Place >= 0) { Prolonger(W); Regarder(W); }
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
			if (W.Feu >= 0 && k > W.Feu) { W.ParRefus = -1; W.Refus = FEU; break; }
			if (!Demande(k, W)) { W.Accord = k; continue; }
			// Au vert, la file demande le passage de plus loin : elle se vide sans freiner devant la ligne
			const int32_t Ligne = k > W.Ici ? LigneDe[W.Chemin[k - 1]] : -1;
			const float Tot = Ligne >= 0 && Couleurs[Lignes[Ligne].Groupe] == VERT ? Elements[W.Chemin[k - 1]].Long - Lignes[Ligne].S + ELAN : 0.f;
			if (Debut - Tot > W.V * W.V / (2 * 1.9f) + W.V + 3) break;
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
		W.Par = -1;
		W.Motif = RIEN;
		const auto Retient = [&](float D, float V, bool bLigne, int32_t j, EMotif Motif) { if (D < Libre_) { Libre_ = D; Vitesse = V; bArret = bLigne; W.Par = j; W.Motif = Motif; } };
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
				Retient(Debut + Arriere, Voitures[j].V, false, j, SUIT_);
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
					if (X.Soeurs || Sur[X.Autre].empty() || Debut + X.S0 < -.3f || SaRoute(W, k, X.Autre)) continue;
					const bool bRejoint = X.S1 > E.Long - .8f && X.T1 > Elements[X.Autre].Long - .8f;
					for (const FPresent& P : Sur[X.Autre])
					{
						const FVoiture& U = Voitures[P.Voiture];
						const float LongU = Modeles[U.Modele].Long;
						if (P.Voiture == i || !Tient(P) || P.Avant - LongU > X.T1 + DEGAGE || Retenue(P, X.Autre, X.T0)) continue;
						if (P.Avant < X.T0 && U.Ordre[P.Rang] >= W.Ordre[k]) continue;            // pas encore dedans, et passe après
						if (Boucle(i, P.Voiture) || (U.V < .3f && P.Rang == U.Ici && U.Ici == U.Accord && !Elements[X.Autre].Raccord)) continue;      // elle nous attend
						float D = Debut + X.S0 - .4f + ECART - .5f, V = 0;
						if (bRejoint)
						{
							const float File = Debut + E.Long - (Elements[X.Autre].Long - P.Avant) - LongU;
							if (File > D) { D = File; V = U.V; }
						}
						Retient(D, V, V == 0, P.Voiture, CROISE);
					}
				}
			if (k == W.Accord || k + 1 == W.N)
			{
				// Devant un feu, on attend à la ligne, même au vert si le carrefour est plein : le passage reste libre
				const int32_t l = LigneDe[W.Chemin[k]];
				const bool bLigne = l >= 0 && Debut + Lignes[l].S >= 0;
				const float D = Debut + (bLigne ? Lignes[l].S - DEVANT : E.Long - (k + 1 == W.N ? .5f : .2f)) + ECART - .6f;
				Retient(D, 0, true, k == W.Accord ? W.ParRefus : -1, W.Refus);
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
					if (std::hypot(O.X - P.X, O.Y - P.Y) < O.Rayon + M.Large / 2) { Retient(std::max(D + ECART - 3.6f, .05f), 0, true, -1, PASSANT); break; }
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
								if (D > 0) Retient(D + .5f, 0, false, Q.Voiture, EN_TRAVERS);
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
		W.bAuFeu = W.Motif == FEU || (W.Motif == SUIT_ && W.Par >= 0 && Voitures[W.Par].bAuFeu && Voitures[W.Par].V < 1);
		W.Attente = W.V >= .4f ? std::max(0.f, W.Attente - 4 * Dt) : W.bAuFeu ? W.Attente : W.Attente + Dt;
		W.Garee = W.Ici + 1 == W.N && W.V < .1f && Elements[W.Chemin[W.Ici]].NSuites == 0;
		while (W.Ici + 1 < W.N && W.S > Elements[W.Chemin[W.Ici]].Long) W.S -= Elements[W.Chemin[W.Ici++]].Long;
		Poser(W, false);

	}
	Tournee += Dt * Places.size();                                                       // le tour des places prend une seconde, quel que soit le nombre d'images
	Peupler(C, false);
}
