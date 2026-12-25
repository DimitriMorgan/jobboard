#include "TahitiDonnees.h"

#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

DEFINE_LOG_CATEGORY_STATIC(LogTahiti, Log, All);

namespace
{
	constexpr double CoteCase = 5000;	// cm

	FIntPoint Case(const FVector2D& P)
	{
		return FIntPoint(FMath::FloorToInt32(P.X / CoteCase), FMath::FloorToInt32(P.Y / CoteCase));
	}

	bool Dedans(const TArray<FVector2D>& Contour, const FVector2D& P)
	{
		bool bDedans = false;
		for (int32 I = 0, J = Contour.Num() - 1; I < Contour.Num(); J = I++)
		{
			const FVector2D &A = Contour[I], &B = Contour[J];
			if ((A.Y > P.Y) != (B.Y > P.Y) && P.X < (B.X - A.X) * (P.Y - A.Y) / (B.Y - A.Y) + A.X)
			{
				bDedans = !bDedans;
			}
		}
		return bDedans;
	}
}

// L'ordre suit SOURCES dans scripts/33_batiments.py (codes 1 à 4).
TConstArrayView<FTahitiSource> UTahitiDonnees::SourcesBati()
{
	static const FTahitiSource Liste[] = {
		{TEXT("Toit mesuré au laser (2015)"), FColor(0x12, 0x90, 0x7f)},
		{TEXT("Gouttière mesurée sur photo aérienne, toit plat supposé"), FColor(0xef, 0xa3, 0x1b)},
		{TEXT("Hauteur supposée, rien de mesuré"), FColor(0xd3, 0x24, 0x6c)},
		{TEXT("Hauteur saisie dans OpenStreetMap"), FColor(0x5b, 0x57, 0xc9)},
	};
	return Liste;
}

// L'ordre suit SOURCES_RELIEF dans scripts/commun.py (codes 1 à 7).
TConstArrayView<FTahitiSource> UTahitiDonnees::SourcesSol()
{
	static const FTahitiSource Liste[] = {
		{TEXT("Sol mesuré au laser (2015)"), FColor(0xd8, 0xd3, 0xc6)},
		{TEXT("Sol déduit entre points laser"), FColor(0xc4, 0xad, 0x78)},
		{TEXT("Relief de 2013, corrigé"), FColor(0x9d, 0xb5, 0x8d)},
		{TEXT("Fond marin, carte côtière"), FColor(0x86, 0xa9, 0xbd)},
		{TEXT("Fond marin, carte du large"), FColor(0x66, 0x85, 0xa0)},
		{TEXT("Moorea, relief satellite"), FColor(0xb7, 0xa7, 0xcb)},
		{TEXT("Rue des hauteurs, altitude relevée sur photo aérienne"), FColor(0xd9, 0xa0, 0xa0)},
	};
	return Liste;
}

void UTahitiDonnees::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	Lire(TEXT("usages.json"));
	Lire(TEXT("usages_osm.json"));
}

void UTahitiDonnees::Lire(const FString& Fichier)
{
	const FString Chemin = FPaths::ProjectContentDir() / TEXT("Donnees") / Fichier;
	FString Texte;
	TArray<TSharedPtr<FJsonValue>> Lignes;
	if (!FFileHelper::LoadFileToString(Texte, *Chemin) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Texte), Lignes))
	{
		UE_LOG(LogTahiti, Error, TEXT("Illisible : %s"), *Chemin);
		return;
	}
	for (const TSharedPtr<FJsonValue>& Ligne : Lignes)
	{
		const FJsonObject& O = *Ligne->AsObject();
		FTahitiBatiment B;
		B.Id = O.GetStringField(TEXT("id"));
		B.Usage = O.GetStringField(TEXT("usage"));
		O.TryGetStringArrayField(TEXT("noms"), B.Noms);
		B.Sol = O.GetNumberField(TEXT("sol"));
		B.Toit = O.GetNumberField(TEXT("toit"));
		const TArray<TSharedPtr<FJsonValue>>& P = O.GetArrayField(TEXT("p"));
		B.Contour.Reserve(P.Num() / 2);
		for (int32 I = 0; I + 1 < P.Num(); I += 2)
		{
			B.Contour.Emplace(P[I]->AsNumber(), P[I + 1]->AsNumber());
		}
		B.Boite = FBox2D(B.Contour);

		const int32 Numero = Batiments.Num();
		const FIntPoint Min = Case(B.Boite.Min), Max = Case(B.Boite.Max);
		for (int32 X = Min.X; X <= Max.X; ++X)
		{
			for (int32 Y = Min.Y; Y <= Max.Y; ++Y)
			{
				Cases.Add(FIntPoint(X, Y), Numero);
			}
		}
		Batiments.Add(MoveTemp(B));
	}
}

const FTahitiBatiment* UTahitiDonnees::Trouver(const FVector& Point, const FVector& Rayon, bool bMur) const
{
	// Un mur touché est sur le contour, pas dedans : on avance un peu dans le sens du regard.
	const FVector2D Sens = FVector2D(Rayon).GetSafeNormal();
	const TArray<double> Avances = bMur ? TArray<double>{15, 0, 60, -30, 150} : TArray<double>{0};
	for (const double Avance : Avances)
	{
		const FVector2D P = FVector2D(Point) + Sens * Avance;
		const FTahitiBatiment* Choix = nullptr;
		double Meilleur = TNumericLimits<double>::Max();
		for (auto It = Cases.CreateConstKeyIterator(Case(P)); It; ++It)
		{
			const FTahitiBatiment& B = Batiments[It.Value()];
			// Contours superposés : celui dont le toit est le plus proche du point touché
			const double Ecart = FMath::Abs(B.Toit * 100 - Point.Z);
			if (Ecart < Meilleur && B.Boite.IsInsideOrOn(P) && Dedans(B.Contour, P))
			{
				Choix = &B;
				Meilleur = Ecart;
			}
		}
		if (Choix)
		{
			return Choix;
		}
	}
	return nullptr;
}
