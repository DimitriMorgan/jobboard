#include "TahitiNuit.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SpotLightComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "TahitiCiel.h"
#include "TahitiControleur.h"

namespace
{
	constexpr float Portee = 2600;						// cm : au-delà, un phare n'ajoute plus rien au goudron
	constexpr float Candelas = 3500;					// deux feux de croisement réunis, dans l'axe
	constexpr float LoinPhares = 9000, LoinReflets = 4500, LoinOmbres = 7000;		// cm depuis l'œil

	struct FOmbre { float X, Y, Z, Lacet, VersEst, VersSud, Long, Large; };

	template <class T> bool Table(const TCHAR* Nom, const char* Marque, TArray<T>& Lignes)
	{
		TArray<uint8> Octets;
		uint32 Tete[3];
		if (!FFileHelper::LoadFileToArray(Octets, *(FPaths::ProjectContentDir() / TEXT("Donnees") / Nom)) || Octets.Num() < int32(sizeof(Tete)))
		{
			return false;
		}
		FMemory::Memcpy(Tete, Octets.GetData(), sizeof(Tete));
		if (FMemory::Memcmp(Tete, Marque, 4) != 0 || Tete[1] != 1 || Octets.Num() != int64(sizeof(Tete)) + int64(Tete[2]) * sizeof(T))
		{
			return false;
		}
		Lignes.SetNumUninitialized(Tete[2]);
		FMemory::Memcpy(Lignes.GetData(), Octets.GetData() + sizeof(Tete), Octets.Num() - sizeof(Tete));
		return true;
	}

	/** Le rectangle d'ombre d'une voiture : un peu plus grand qu'elle, à trois centimètres du sol. */
	FTransform Dessous(const FTransform& Voiture, float Long, float Large)
	{
		return FTransform(Voiture.GetRotation(), Voiture.GetLocation() + Voiture.GetRotation().GetUpVector() * 3, FVector(Long * 1.10 / 100, Large * 1.30 / 100, 1));
	}

	void Eteindre(ULocalLightComponent* L)
	{
		L->SetMobility(EComponentMobility::Movable);
		L->SetUsingAbsoluteLocation(true);
		L->SetUsingAbsoluteRotation(true);
		L->SetCastShadows(false);
		L->SetVisibility(false);
		L->bAffectGlobalIllumination = false;				// la carte des lumières compte déjà ce que le sol renvoie
		L->bAffectTranslucentLighting = false;
		L->IntensityUnits = ELightUnits::Candelas;
	}
}

ATahitiNuit::ATahitiNuit()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;			// la caméra a bougé
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Racine"));
	for (int32 K = 0; K < Phares; ++K)
	{
		USpotLightComponent* L = CreateDefaultSubobject<USpotLightComponent>(*FString::Printf(TEXT("Phares%d"), K));
		L->SetupAttachment(RootComponent);
		Eteindre(L);
		L->SetAttenuationRadius(Portee);
		L->SetInnerConeAngle(6);
		L->SetOuterConeAngle(34);
		L->SetSourceRadius(9);
		L->SpecularScale = .25f;							// la terre battue prenait un air mouillé
		Faisceaux.Add(L);
	}
	for (int32 K = 0; K < Reflets; ++K)
	{
		UPointLightComponent* L = CreateDefaultSubobject<UPointLightComponent>(*FString::Printf(TEXT("Reflet%d"), K));
		L->SetupAttachment(RootComponent);
		Eteindre(L);
		L->DiffuseScale = 0;								// sa lumière est déjà dans la carte : ne reste que son reflet
		L->LightingChannels.bChannel0 = false;				// sur le sol, les objets et ce qui bouge : un feuillage y blanchissait, et un mur ne l'arrêterait pas
		L->LightingChannels.bChannel1 = true;
		L->SetAttenuationRadius(3200);
		L->SetSourceRadius(14);
		Eclats.Add(L);
	}
	SetActorHiddenInGame(true);
}

UInstancedStaticMeshComponent* ATahitiNuit::Ombres(UStaticMesh* Maillage, EComponentMobility::Type Mobilite)
{
	UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
	C->SetMobility(Mobilite);
	C->SetStaticMesh(Maillage);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetCanEverAffectNavigation(false);
	C->SetCastShadow(false);
	C->bAffectDistanceFieldLighting = false;
	C->SetCullDistances(int32(LoinOmbres * .8f), int32(LoinOmbres));
	C->SetupAttachment(RootComponent);
	C->RegisterComponent();
	return C;
}

void ATahitiNuit::BeginPlay()
{
	Super::BeginPlay();
	for (const TCHAR* Nom : {TEXT("nuit.bin"), TEXT("nuit_osm.bin")})
	{
		TArray<FLampe> Lues;
		if (!Table(Nom, "TNUI", Lues))
		{
			UE_LOG(LogTemp, Error, TEXT("Illisible : Donnees/%s"), Nom);
		}
		Lampes.Append(Lues);
	}
	TArray<FOmbre> Garees;
	UStaticMesh* Maillage = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Tahiti/Nuit/SM_ombre.SM_ombre"));
	if (!Maillage || !Table(TEXT("nuit_ombres.bin"), "TOMB", Garees))
	{
		UE_LOG(LogTemp, Error, TEXT("Absent : Nuit/SM_ombre ou Donnees/nuit_ombres.bin"));
		return;
	}
	TArray<FTransform> Rectangles;
	Rectangles.Reserve(Garees.Num());
	for (const FOmbre& O : Garees)
	{
		const FQuat Pente = FQuat::FindBetweenNormals(FVector::UpVector, FVector(-O.VersEst, -O.VersSud, 1).GetUnsafeNormal());
		Rectangles.Add(Dessous(FTransform(Pente * FQuat(FRotator(0, O.Lacet, 0)), FVector(O.X, O.Y, O.Z)), O.Long, O.Large));
	}
	Ombres(Maillage, EComponentMobility::Movable)->AddInstances(Rectangles, false);
	SousRoulantes = Ombres(Maillage, EComponentMobility::Movable);
	UE_LOG(LogTemp, Display, TEXT("nuit : %d lampes, %d voitures garées ; au plus %d phares et %d reflets"), Lampes.Num(), Garees.Num(), Phares, Reflets);
}

void ATahitiNuit::Tick(float Duree)
{
	Super::Tick(Duree);
	const ATahitiControleur* Controleur = Cast<ATahitiControleur>(GetWorld()->GetFirstPlayerController());
	if (!Controleur || !Controleur->PlayerCameraManager || !Controleur->Ciel())
	{
		return;
	}
	const bool bCache = Controleur->Ciel()->Allumage() <= 0 || Controleur->ProvenanceVisible();
	if (IsHidden() != bCache)
	{
		SetActorHiddenInGame(bCache);
	}
	if (!bCache)
	{
		Refleter(Controleur->PlayerCameraManager->GetCameraCacheView().Location, Duree);
	}
}

/** Les lampadaires les plus proches et que l'œil voit : leur éclat sur ce qui brille. Le neuvième règle la force des huit autres, pour qu'aucun ne s'allume d'un coup. */
void ATahitiNuit::Refleter(const FVector& Oeil, float Duree)
{
	TArray<TPair<float, int32>, TInlineAllocator<64>> Proches;
	for (int32 K = 0; K < Lampes.Num(); ++K)
	{
		const float D = FVector::DistSquared(Oeil, FVector(Lampes[K].X, Lampes[K].Y, Lampes[K].Z));
		if (D < LoinReflets * LoinReflets)
		{
			Proches.Emplace(FMath::Sqrt(D), K);
		}
	}
	Proches.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
	const float Limite = Proches.Num() > Reflets ? Proches[Reflets].Key : LoinReflets;
	Proches.SetNum(FMath::Min(Proches.Num(), Reflets));
	for (FReflet& P : Places)
	{
		if (!Proches.ContainsByPredicate([&P](const TPair<float, int32>& L) { return L.Value == P.Lampe; }))
		{
			P = FReflet();
		}
	}
	for (const TPair<float, int32>& L : Proches)
	{
		int32 K = 0, Libre = INDEX_NONE;
		for (; K < Reflets && Places[K].Lampe != L.Value; ++K)
		{
			Libre = Libre == INDEX_NONE && Places[K].Lampe == INDEX_NONE ? K : Libre;
		}
		const bool bNeuve = K == Reflets;
		K = bNeuve ? Libre : K;
		FReflet& P = Places[K];
		P.Lampe = L.Value;
		const FLampe& Q = Lampes[L.Value];
		const FVector Tete(Q.X, Q.Y, Q.Z);
		if (bNeuve || Tour % Reflets == K)					// derrière un bâtiment, elle n'éclaire rien de ce que l'œil voit ; un regard par image
		{
			FHitResult Masque;
			const FCollisionQueryParams Reglages(SCENE_QUERY_STAT(TahitiNuit), false, GetWorld()->GetFirstPlayerController()->GetPawn());
			P.bVue = !GetWorld()->LineTraceSingleByChannel(Masque, Oeil, Tete, ECC_Visibility, Reglages);
			Eclats[K]->SetWorldLocation(Tete - FVector(0, 0, 12));
			Eclats[K]->SetLightColor(FLinearColor(Q.R, Q.V, Q.B));
		}
		P.Vue = FMath::FInterpTo(P.Vue, P.bVue ? 1.f : 0.f, Duree, 5.f);
		const float Force = P.Vue * FMath::Clamp((Limite - L.Key) / 600, 0.f, 1.f);
		Eclats[K]->SetIntensity(Q.Lux * 60 * Force);
	}
	for (int32 K = 0; K < Reflets; ++K)
	{
		Eclats[K]->SetVisibility(Places[K].Lampe != INDEX_NONE && Eclats[K]->Intensity > 1);
	}
	++Tour;
}

void ATahitiNuit::Suivre(const FVector& Oeil, TArray<FRoulante>& Voitures)
{
	const auto Loin = [&Oeil](const FRoulante& W) { return FVector::Dist(Oeil, W.Place.GetLocation() + W.Place.GetUnitAxis(EAxis::X) * 800); };
	Voitures.Sort([&Loin](const FRoulante& A, const FRoulante& B) { return Loin(A) < Loin(B); });
	const float Limite = FMath::Min(Voitures.Num() > Phares ? Loin(Voitures[Phares]) : LoinPhares, LoinPhares);
	for (int32 K = 0; K < Phares; ++K)
	{
		USpotLightComponent* L = Faisceaux[K];
		const float Force = Voitures.IsValidIndex(K) ? FMath::Clamp((Limite - Loin(Voitures[K])) / 1000, 0.f, 1.f) : 0.f;
		L->SetVisibility(Force > 0);
		if (Force > 0)
		{
			const FRoulante& W = Voitures[K];
			const FQuat Q = W.Place.GetRotation();
			L->SetWorldLocationAndRotation(W.Place.GetLocation() + Q.RotateVector(FVector(W.Long / 2 + 5, 0, 66)), Q * FQuat(FRotator(-9, 0, 0)));
			L->SetIntensity(Candelas * Force);
			L->SetLightColor(FMath::Frac(W.Teinte * 53.f) < .55f ? FLinearColor(1, .80f, .55f) : FLinearColor(.90f, .95f, 1));		// halogène, ou diodes d'une voiture récente
		}
	}
	if (SousRoulantes)
	{
		TArray<FTransform> Rectangles;
		for (const FRoulante& W : Voitures)
		{
			if (FVector::DistSquared(Oeil, W.Place.GetLocation()) < LoinOmbres * LoinOmbres)
			{
				Rectangles.Add(Dessous(W.Place, W.Long, W.Large));
			}
		}
		if (SousRoulantes->GetInstanceCount() != Rectangles.Num())
		{
			SousRoulantes->ClearInstances();
			SousRoulantes->AddInstances(Rectangles, false);
		}
		else if (Rectangles.Num())
		{
			SousRoulantes->BatchUpdateInstancesTransforms(0, Rectangles, false, true, true);
		}
	}
}
