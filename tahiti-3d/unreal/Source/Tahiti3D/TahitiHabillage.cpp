#include "TahitiHabillage.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "HAL/FileManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "TahitiVie.h"

namespace
{
	constexpr double Tuile = 51200;				// cm : un paquet d'instances par tuile et par modèle, écarté d'un bloc hors du champ
	constexpr int32 DistanceVent = 12000;		// cm : au-delà, le vent ne se voit plus et coûterait les ombres

	struct FLigne
	{
		uint32 Modele;
		float X, Y, Z, Lacet, Large, Haut, Teinte;
		float VersEst = 0, VersSud = 0;                  // montée du sol, absente des fichiers de version 1
	};
	static_assert(sizeof(FLigne) == 40, "Format de scripts/76_planter.py");

	// Couronnes au-dessus du carré de 4 km : bas et haut du feuillage par maille de 2 m, en décimètres
	constexpr int32 Mailles = 2048;
	constexpr double Maille = 200, Ouest = -150000, Nord = -209600;
	struct FCouronne { int16 Bas = MAX_int16, Haut = MIN_int16; };
	TArray<FCouronne> Couronnes;

	void Couvrir(const FLigne& L, const UStaticMesh& Modele)
	{
		const FBoxSphereBounds B = Modele.GetBounds();
		const double Haut = B.BoxExtent.Z * 2 * L.Haut, Rayon = FMath::Min(B.BoxExtent.X, B.BoxExtent.Y) * L.Large * .85;
		if (Haut < 350)
		{
			return;
		}
		const double Pied = Modele.GetName().Contains(TEXT("cocotier")) ? .75 : .4;		// des palmes, en haut d'un tronc nu
		const int32 R = FMath::CeilToInt32(Rayon / Maille), I0 = FMath::FloorToInt32((L.X - Ouest) / Maille), J0 = FMath::FloorToInt32((L.Y - Nord) / Maille);
		for (int32 J = FMath::Max(J0 - R, 0); J <= FMath::Min(J0 + R, Mailles - 1); ++J)
		{
			for (int32 I = FMath::Max(I0 - R, 0); I <= FMath::Min(I0 + R, Mailles - 1); ++I)
			{
				if (FMath::Square(Ouest + (I + .5) * Maille - L.X) + FMath::Square(Nord + (J + .5) * Maille - L.Y) <= Rayon * Rayon)
				{
					FCouronne& C = Couronnes[J * Mailles + I];
					C.Bas = FMath::Min(C.Bas, int16((L.Z + Haut * Pied) / 10));
					C.Haut = FMath::Max(C.Haut, int16((L.Z + Haut * .95) / 10));
				}
			}
		}
	}
}

bool ATahitiHabillage::SousFeuillage(const FVector& P, const FVector& VersSoleil)
{
	for (double D = 100; D < 6000 && Couronnes.Num(); D += 150)
	{
		const FVector Q = P + VersSoleil * D;
		const int32 I = FMath::FloorToInt32((Q.X - Ouest) / Maille), J = FMath::FloorToInt32((Q.Y - Nord) / Maille);
		if (I < 0 || J < 0 || I >= Mailles || J >= Mailles)
		{
			return false;
		}
		const FCouronne& C = Couronnes[J * Mailles + I];
		if (Q.Z / 10 > C.Bas && Q.Z / 10 < C.Haut)
		{
			return true;
		}
	}
	return false;
}

ATahitiHabillage::ATahitiHabillage()
{
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Racine"));
	RootComponent->SetMobility(EComponentMobility::Static);
}

bool ATahitiHabillage::EnMarche()
{
	return !FParse::Param(FCommandLine::Get(), TEXT("SansHabillage"));
}

void ATahitiHabillage::BeginPlay()
{
	Super::BeginPlay();
	const double Debut = FPlatformTime::Seconds();
	Couronnes.Reset();
	Couronnes.SetNum(Mailles * Mailles);
	const FString Dossier = FPaths::ProjectContentDir() / TEXT("Donnees");
	TArray<FString> Fichiers;
	IFileManager::Get().FindFiles(Fichiers, *(Dossier / TEXT("instances_*.bin")), true, false);
	for (const FString& Fichier : Fichiers)
	{
		// Les voitures relevées au milieu des rues : TahitiVie les fait rouler. Les feux tricolores : elle les allume
		if ((Fichier != TEXT("instances_circulation.bin") && Fichier != TEXT("instances_feux.bin")) || !ATahitiVie::EnMarche())
		{
			Lire(Dossier / Fichier);
		}
	}
	Chargement = FPlatformTime::Seconds() - Debut;
	UE_LOG(LogTemp, Display, TEXT("Habillage : %d composants, %d instances, chargé en %.1f s"), Composants, Nombre, Chargement);
}

void ATahitiHabillage::Lire(const FString& Fichier)
{
	TArray<uint8> Octets;
	if (!FFileHelper::LoadFileToArray(Octets, *Fichier) || Octets.Num() < 16 || FMemory::Memcmp(Octets.GetData(), "THAB", 4) != 0)
	{
		UE_LOG(LogTemp, Error, TEXT("Illisible : %s"), *Fichier);
		return;
	}
	const int32 Pas = Octets[4] >= 2 ? 40 : 32;
	const uint8* P = Octets.GetData() + 8;
	const auto Entier = [&P]() { uint32 V; FMemory::Memcpy(&V, P, 4); P += 4; return V; };
	TArray<UStaticMesh*> Modeles;
	TArray<float> Distances;
	TArray<bool> Arbres;
	const uint32 N = Entier();
	if (Octets.Num() < 16 + int64(N) * 68)
	{
		UE_LOG(LogTemp, Error, TEXT("Tronqué : %s"), *Fichier);
		return;
	}
	for (uint32 I = 0; I < N; ++I)
	{
		const FString Chemin = FString::ConstructFromPtrSize(reinterpret_cast<const ANSICHAR*>(P), FCStringAnsi::Strnlen(reinterpret_cast<const ANSICHAR*>(P), 64));
		float Distance;
		FMemory::Memcpy(&Distance, P + 64, 4);
		P += 68;
		const FString Actif = TEXT("/Game/Tahiti/") + Chemin;
		Modeles.Add(LoadObject<UStaticMesh>(nullptr, *(Actif + TEXT(".") + FPaths::GetBaseFilename(Actif))));
		Distances.Add(Distance * 100);
		Arbres.Add(Chemin.StartsWith(TEXT("Arbres/")));
		if (!Modeles.Last())
		{
			UE_LOG(LogTemp, Error, TEXT("Modèle absent : %s"), *Actif);
		}
	}
	const uint32 Total = Entier();
	if (P + uint64(Total) * Pas > Octets.GetData() + Octets.Num())
	{
		UE_LOG(LogTemp, Error, TEXT("Tronqué : %s"), *Fichier);
		return;
	}

	TMap<FIntVector, TArray<FLigne>> Paquets;
	for (uint32 I = 0; I < Total; ++I, P += Pas)
	{
		FLigne L;
		FMemory::Memcpy(&L, P, Pas);
		if (Modeles.IsValidIndex(L.Modele) && Modeles[L.Modele])
		{
			Paquets.FindOrAdd(FIntVector(FMath::FloorToInt32(L.X / Tuile), FMath::FloorToInt32(L.Y / Tuile), int32(L.Modele))).Add(L);
			if (Arbres[L.Modele])
			{
				Couvrir(L, *Modeles[L.Modele]);
			}
		}
	}
	for (const TPair<FIntVector, TArray<FLigne>>& Paquet : Paquets)
	{
		const FVector Centre((Paquet.Key.X + .5) * Tuile, (Paquet.Key.Y + .5) * Tuile, 0);
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
		C->SetMobility(EComponentMobility::Static);
		C->SetStaticMesh(Modeles[Paquet.Key.Z]);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCanEverAffectNavigation(false);
		C->SetWorldLocation(Centre);
		C->NumCustomDataFloats = 1;
		C->WorldPositionOffsetDisableDistance = DistanceVent;
		C->bAffectDistanceFieldLighting = false;
		C->SetLightingChannels(true, Modeles[Paquet.Key.Z]->GetPathName().Contains(TEXT("/Objets/")), false);		// 1 : reflets des lampadaires (TahitiNuit), jamais sur un feuillage
		if (Distances[Paquet.Key.Z] > 0)
		{
			C->SetCullDistances(0, Distances[Paquet.Key.Z]);
		}
		TArray<FTransform> Places;
		TArray<float> Teintes;
		Places.Reserve(Paquet.Value.Num());
		Teintes.Reserve(Paquet.Value.Num());
		for (const FLigne& L : Paquet.Value)
		{
			const FQuat Pente = FQuat::FindBetweenNormals(FVector::UpVector, FVector(-L.VersEst, -L.VersSud, 1).GetUnsafeNormal());
			Places.Emplace(Pente * FQuat(FRotator(0, L.Lacet, 0)), FVector(L.X, L.Y, L.Z) - Centre, FVector(L.Large, L.Large, L.Haut));
			Teintes.Add(L.Teinte);
		}
		C->AddInstances(Places, false);
		C->SetCustomData(0, Teintes.Num() - 1, Teintes);		// d'un bloc : 760 000 appels sinon, au lancement
		C->SetupAttachment(RootComponent);
		C->RegisterComponent();
		Nombre += Places.Num();
		++Composants;
	}
	UE_LOG(LogTemp, Display, TEXT("%s : %u posés en %d paquets"), *FPaths::GetBaseFilename(Fichier), Total, Paquets.Num());
}

void ATahitiHabillage::Montrer(bool bMontrer)
{
	SetActorHiddenInGame(!bMontrer);
}
