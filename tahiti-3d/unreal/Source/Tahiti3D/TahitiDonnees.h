#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "TahitiDonnees.generated.h"

/** Repère : 1 unité = 1 cm, X = est, Y = sud, Z = altitude NGPF. Origine : ORIGINE dans scripts/commun.py. */
namespace Tahiti
{
	constexpr double OrigineEst = 227000, OrigineNord = 8059000;
	/** Carré du pilote, en cm : CARRE_X0, CARRE_Y0 et CARRE dans scripts/commun.py. */
	const FBox2D Carre(FVector2D(-150000, -209600), FVector2D(259600, 200000));

	inline FVector Position(double Est, double Nord, double Altitude)
	{
		return FVector(Est - OrigineEst, OrigineNord - Nord, Altitude) * 100;
	}
}

/** Une ligne de la légende de provenance. */
struct FTahitiSource
{
	const TCHAR* Texte;
	FColor Couleur;
};

struct FTahitiBatiment
{
	FString Id, Usage;
	TArray<FString> Noms;		// plusieurs occupants possibles
	double Sol = 0, Toit = 0;	// altitudes, m
	TArray<FVector2D> Contour;	// cm
	FBox2D Boite;

	bool Connu() const { return !Usage.IsEmpty() || !Noms.IsEmpty(); }
};

/** Nom, usage et contour des bâtiments (scripts/35_usages.py). */
UCLASS()
class UTahitiDonnees : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;

	/** Bâtiment touché en Point par un rayon de direction Rayon. bMur : le point peut être sur un mur, donc au bord du contour. */
	const FTahitiBatiment* Trouver(const FVector& Point, const FVector& Rayon, bool bMur) const;

	static TConstArrayView<FTahitiSource> SourcesBati();
	static TConstArrayView<FTahitiSource> SourcesSol();

private:
	void Lire(const FString& Fichier);

	TArray<FTahitiBatiment> Batiments;
	TMultiMap<FIntPoint, int32> Cases;
};
