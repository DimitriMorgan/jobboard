#include "TahitiHerbe.h"

#include "Async/Async.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "Misc/Compression.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ProfilingDebugging/CsvProfiler.h"
#include "TahitiControleur.h"

// Une case du fichier : scripts/85_herbe.py, ecrire()
constexpr int32 MaillesHerbe = 16;
struct FCaseHerbe
{
	float Base;											// cm
	uint8 Densite[MaillesHerbe * MaillesHerbe];
	uint8 Hauteur[MaillesHerbe * MaillesHerbe];			// demi-cm
	uint16 Altitude[(MaillesHerbe + 1) * (MaillesHerbe + 1)];	// cm au-dessus de la base, aux noeuds
	uint16 Zero;
};
static_assert(sizeof(FCaseHerbe) == 1096, "Format de scripts/85_herbe.py");

namespace
{
	constexpr double Metre = 100, Pas = 100;	// cm : maille du champ ; avancée de la caméra entre deux révisions
	constexpr double Vertical = 3;				// un mètre de haut éloigne comme trois au sol : vue d'en haut, l'herbe rend la main à la texture. Pareil dans ue/herbe.py
	constexpr double Budget = 0.00012;			// s par image
	const FIntPoint Vide(MAX_int32, MAX_int32);

	TAutoConsoleVariable<int32> Active(TEXT("Tahiti.Herbe"), 1, TEXT("0 : sans brins d'herbe"));

	struct FEntete
	{
		ANSICHAR Chemin[64];
		float Portee, Case, Pas, HauteurModele, De, A;
	};

	/** Le hasard d'une case, le même à chaque passage. */
	uint32 Graine(const FIntPoint& Case, int32 Nappe)
	{
		return HashCombineFast(HashCombineFast(MurmurFinalize32(uint32(Case.X)), MurmurFinalize32(uint32(Case.Y) ^ 0x9E3779B9u)), uint32(Nappe));
	}
}

ATahitiHerbe::ATahitiHerbe()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;		// après la caméra
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Racine"));
	RootComponent->SetMobility(EComponentMobility::Static);
}

void ATahitiHerbe::BeginPlay()
{
	Super::BeginPlay();
	const FString Fichier = FPaths::ProjectContentDir() / TEXT("Donnees") / TEXT("herbe.bin");
	Lecture = Async(EAsyncExecution::ThreadPool, [Fichier]()
	{
		TArray64<uint8> Octets, Champ;
		uint32 Taille = 0;
		if (FFileHelper::LoadFileToArray(Octets, *Fichier) && Octets.Num() > 12 && FMemory::Memcmp(Octets.GetData(), "THRB", 4) == 0)
		{
			FMemory::Memcpy(&Taille, Octets.GetData() + 8, 4);
			Champ.SetNumUninitialized(Taille);
			if (!FCompression::UncompressMemory(NAME_Zlib, Champ.GetData(), Taille, Octets.GetData() + 12, Octets.Num() - 12))
			{
				Champ.Empty();
			}
		}
		UE_CLOG(Champ.IsEmpty(), LogTemp, Error, TEXT("Illisible : %s"), *Fichier);
		return Champ;
	});
}

/** Lit l'en-tête et prépare, une fois pour toutes, les paquets de chaque nappe. */
void ATahitiHerbe::Ouvrir()
{
	Champ = Lecture.Consume();
	if (Champ.IsEmpty())
	{
		SetActorTickEnabled(false);
		return;
	}
	const uint8* P = Champ.GetData();
	const auto Prendre = [&P](auto& V) { FMemory::Memcpy(&V, P, sizeof(V)); P += sizeof(V); };
	uint32 Nombre, Mailles;
	Prendre(Nombre);
	for (uint32 I = 0; I < Nombre; ++I)
	{
		FEntete E;
		Prendre(E);
		const FString Actif = TEXT("/Game/Tahiti/") + FString::ConstructFromPtrSize(E.Chemin, FCStringAnsi::Strnlen(E.Chemin, 64));
		UStaticMesh* Modele = LoadObject<UStaticMesh>(nullptr, *(Actif + TEXT(".") + FPaths::GetBaseFilename(Actif)));
		if (!Modele)
		{
			UE_LOG(LogTemp, Error, TEXT("Modèle absent : %s"), *Actif);
			continue;
		}
		FNappe& N = Nappes.AddDefaulted_GetRef();
		N.Portee = E.Portee, N.Case = E.Case, N.Pas = E.Pas, N.HauteurModele = E.HauteurModele, N.De = E.De, N.A = E.A;
		N.Cote = FMath::CeilToInt32(2 * N.Portee / N.Case) + 1;
		for (int32 K = 0; K < N.Cote * N.Cote; ++K)
		{
			UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
			C->SetMobility(EComponentMobility::Static);
			C->SetStaticMesh(Modele);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetCanEverAffectNavigation(false);
			C->SetCastShadow(false);
			C->NumCustomDataFloats = 1;
			C->bAffectDistanceFieldLighting = false;
			C->bAffectDynamicIndirectLighting = false;
			C->SetVisibleInRayTracing(false);
			C->SetCullDistances(0, int32(N.Portee));
			C->SetupAttachment(RootComponent);
			C->RegisterComponent();
			N.Paquets.Add(C);
			N.Cases.Add(Vide);
		}
	}
	FVector2f CoinLu;
	uint32 RangeesLues;
	Prendre(CoinLu), Prendre(RangeesLues), Prendre(Mailles);
	check(Mailles == MaillesHerbe);
	Coin = FVector2D(CoinLu);
	Rangees = RangeesLues;
	Index = reinterpret_cast<const uint32*>(P);
	Donnees = reinterpret_cast<const FCaseHerbe*>(P + Rangees * Rangees * sizeof(uint32));
}

const FCaseHerbe* ATahitiHerbe::Lire(double X, double Y) const
{
	const int32 J = FMath::FloorToInt32((X - Coin.X) / (Metre * MaillesHerbe)), I = FMath::FloorToInt32((Y - Coin.Y) / (Metre * MaillesHerbe));
	if (I < 0 || J < 0 || I >= Rangees || J >= Rangees)
	{
		return nullptr;
	}
	const uint32 Rang = Index[I * Rangees + J];
	return Rang ? Donnees + Rang - 1 : nullptr;
}

/** Le sol au noeud le plus proche, ou Sinon là où rien n'est planté. */
double ATahitiHerbe::Altitude(double X, double Y, double Sinon) const
{
	const FCaseHerbe* C = Lire(X, Y);
	if (!C)
	{
		return Sinon;
	}
	const int32 J = FMath::RoundToInt32(FMath::Fmod((X - Coin.X) / Metre, double(MaillesHerbe))), I = FMath::RoundToInt32(FMath::Fmod((Y - Coin.Y) / Metre, double(MaillesHerbe)));
	return C->Base + C->Altitude[I * (MaillesHerbe + 1) + J];
}

bool ATahitiHerbe::Maille(double X, double Y, FMaille& M) const
{
	const FCaseHerbe* C = Lire(X, Y);
	if (!C)
	{
		return false;
	}
	const double U = FMath::Fmod((X - Coin.X) / Metre, double(MaillesHerbe)), V = FMath::Fmod((Y - Coin.Y) / Metre, double(MaillesHerbe));
	const int32 J = FMath::Min(int32(U), MaillesHerbe - 1), I = FMath::Min(int32(V), MaillesHerbe - 1);
	M.Densite = C->Densite[I * MaillesHerbe + J] / 255.f;
	if (M.Densite <= 0)
	{
		return false;
	}
	M.Hauteur = C->Hauteur[I * MaillesHerbe + J] * .5f;
	const uint16* A = C->Altitude + I * (MaillesHerbe + 1) + J;
	const float Z00 = A[0], Z10 = A[1], Z01 = A[MaillesHerbe + 1], Z11 = A[MaillesHerbe + 2], Fu = U - J, Fv = V - I;
	M.Sol = FVector(X, Y, C->Base + FMath::Lerp(FMath::Lerp(Z00, Z10, Fu), FMath::Lerp(Z01, Z11, Fu), Fv));
	M.Normale = FVector(-FMath::Lerp(Z10 - Z00, Z11 - Z01, Fv), -FMath::Lerp(Z01 - Z00, Z11 - Z10, Fu), Metre).GetSafeNormal();
	return true;
}

void ATahitiHerbe::Tick(float Duree)
{
	Super::Tick(Duree);
	CSV_SCOPED_TIMING_STAT_EXCLUSIVE(Herbe);
	const ATahitiControleur* Controleur = Cast<ATahitiControleur>(GetWorld()->GetFirstPlayerController());
	if (!Controleur || !Controleur->PlayerCameraManager)
	{
		return;
	}
	if (!Index)
	{
		if (Lecture.IsReady())
		{
			Ouvrir();
		}
		return;
	}
	const bool bMontrer = Active.GetValueOnGameThread() && !Controleur->ProvenanceVisible();
	if (IsHidden() == bMontrer)
	{
		SetActorHiddenInGame(!bMontrer);
	}
	if (!bMontrer)
	{
		return;
	}
	const FVector Oeil = Controleur->PlayerCameraManager->GetCameraLocation();
	if (FVector::DistSquared(Oeil, Vu) > FMath::Square(Pas))
	{
		Prevoir(Oeil);
		Vu = Oeil;
	}
	for (const double Fin = FPlatformTime::Seconds() + Budget; !Attente.IsEmpty() && FPlatformTime::Seconds() < Fin;)
	{
		Remplir(Attente.Pop(EAllowShrinking::No));
	}
}

void ATahitiHerbe::Prevoir(const FVector& Oeil)
{
	Attente.Reset();
	for (int32 K = 0; K < Nappes.Num(); ++K)
	{
		const FNappe& N = Nappes[K];
		const FIntPoint Bas(FMath::RoundToInt32(Oeil.X / N.Case - N.Cote * .5), FMath::RoundToInt32(Oeil.Y / N.Case - N.Cote * .5));
		for (int32 J = 0; J < N.Cote; ++J)
		{
			for (int32 I = 0; I < N.Cote; ++I)
			{
				const FIntPoint Case = Bas + FIntPoint(I, J);
				const int32 Place = (((Case.Y % N.Cote) + N.Cote) % N.Cote) * N.Cote + ((Case.X % N.Cote) + N.Cote) % N.Cote;
				const double DX = FMath::Max3(Case.X * N.Case - Oeil.X, Oeil.X - (Case.X + 1.) * N.Case, 0.), DY = FMath::Max3(Case.Y * N.Case - Oeil.Y, Oeil.Y - (Case.Y + 1.) * N.Case, 0.);
				double Distance = FMath::Sqrt(DX * DX + DY * DY);
				if (Distance < N.Portee)
				{
					const double DZ = FMath::Max(FMath::Abs(Oeil.Z - Altitude((Case.X + .5) * N.Case, (Case.Y + .5) * N.Case, Oeil.Z)) - N.Case * .6, 0.) * Vertical;		// 0,6 : ce que le sol d'un paquet en pente s'écarte de son milieu
					Distance = FMath::Sqrt(Distance * Distance + DZ * DZ);
				}
				const FIntPoint Voulue = Distance < N.Portee ? Case : Vide;
				if (N.Cases[Place] != Voulue)
				{
					Attente.Add({K, Place, Voulue, Voulue == Vide ? 2.f : float(Distance / N.Portee)});
				}
			}
		}
	}
	Attente.Sort([](const FTravail& A, const FTravail& B) { return A.Rang > B.Rang; });
}

void ATahitiHerbe::Remplir(const FTravail& Travail)
{
	FNappe& N = Nappes[Travail.Nappe];
	N.Cases[Travail.Place] = Travail.Case;
	UInstancedStaticMeshComponent* C = N.Paquets[Travail.Place];
	if (C->GetInstanceCount())
	{
		C->ClearInstances();
	}
	if (Travail.Case == Vide)
	{
		return;
	}
	const int32 Rang = FMath::RoundToInt32(N.Case / N.Pas);
	TArray<FTransform> Places;
	TArray<float> Teintes;
	Places.Reserve(Rang * Rang);
	Teintes.Reserve(Rang * Rang);
	FRandomStream Hasard(int32(Graine(Travail.Case, Travail.Nappe)));
	for (int32 K = 0; K < Rang * Rang; ++K)
	{
		// Tout est tiré avant de décider : une touffe refusée ne change pas ses voisines
		const double X = (Travail.Case.X + (K % Rang + Hasard.FRand()) / Rang) * N.Case, Y = (Travail.Case.Y + (K / Rang + Hasard.FRand()) / Rang) * N.Case;
		const float Garde = Hasard.FRand(), Lacet = Hasard.FRand() * UE_TWO_PI, Taille = .85f + .3f * Hasard.FRand(), Teinte = Hasard.FRand();
		FMaille M;
		if (!Maille(X, Y, M) || Garde >= M.Densite || M.Hauteur < N.De || M.Hauteur >= N.A)
		{
			continue;
		}
		Places.Emplace(FQuat::FindBetweenNormals(FVector::UpVector, M.Normale) * FQuat(FVector::UpVector, Lacet), M.Sol, FVector(Taille, Taille, M.Hauteur / N.HauteurModele));
		Teintes.Add(Teinte);
	}
	if (!Places.IsEmpty())
	{
		C->AddInstances(Places, false);
		C->SetCustomData(0, Places.Num() - 1, Teintes);
	}
}
