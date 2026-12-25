#include "TahitiHabillage.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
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
}

ATahitiHabillage::ATahitiHabillage()
{
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Racine"));
	RootComponent->SetMobility(EComponentMobility::Static);
}

void ATahitiHabillage::BeginPlay()
{
	Super::BeginPlay();
	const FString Dossier = FPaths::ProjectContentDir() / TEXT("Donnees");
	TArray<FString> Fichiers;
	IFileManager::Get().FindFiles(Fichiers, *(Dossier / TEXT("instances_*.bin")), true, false);
	for (const FString& Fichier : Fichiers)
	{
		// Les voitures relevées au milieu des rues : TahitiVie les fait rouler
		if (Fichier != TEXT("instances_circulation.bin") || !ATahitiVie::EnMarche())
		{
			Lire(Dossier / Fichier);
		}
	}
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
	for (uint32 I = 0, N = Entier(); I < N; ++I)
	{
		const FString Chemin = FString::ConstructFromPtrSize(reinterpret_cast<const ANSICHAR*>(P), FCStringAnsi::Strnlen(reinterpret_cast<const ANSICHAR*>(P), 64));
		float Distance;
		FMemory::Memcpy(&Distance, P + 64, 4);
		P += 68;
		const FString Actif = TEXT("/Game/Tahiti/") + Chemin;
		Modeles.Add(LoadObject<UStaticMesh>(nullptr, *(Actif + TEXT(".") + FPaths::GetBaseFilename(Actif))));
		Distances.Add(Distance * 100);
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
		for (int32 I = 0; I < Teintes.Num(); ++I)
		{
			C->SetCustomDataValue(I, 0, Teintes[I]);
		}
		C->SetupAttachment(RootComponent);
		C->RegisterComponent();
		Nombre += Places.Num();
	}
	UE_LOG(LogTemp, Display, TEXT("%s : %u posés en %d paquets"), *FPaths::GetBaseFilename(Fichier), Total, Paquets.Num());
}

void ATahitiHabillage::Montrer(bool bMontrer)
{
	SetActorHiddenInGame(!bMontrer);
}
