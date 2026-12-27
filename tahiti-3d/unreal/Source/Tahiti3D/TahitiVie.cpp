#include "TahitiVie.h"

#include "Async/Async.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "ProfilingDebugging/CsvProfiler.h"
#include "TahitiCiel.h"
#include "TahitiControleur.h"
#include "TahitiNuit.h"

namespace TahitiVieInterne
{
	constexpr double Metre = 100;
	constexpr double PresRoues = 7000;						// cm : au-delà, une roue qui tourne ne se voit plus
	constexpr float Bond = 60;								// m : la caméra a sauté, tout le monde est déjà en place
	const FTransform Nulle(FQuat::Identity, FVector::ZeroVector, FVector::ZeroVector);
	const TCHAR* const NOMS[] = {TEXT("citadine"), TEXT("berline"), TEXT("suv"), TEXT("pickup"), TEXT("fourgon"), TEXT("camion"), TEXT("suv_petit"), TEXT("pickup_recent"), TEXT("fourgonnette")};		// VEHICULES de 88_vie.py

	TAutoConsoleVariable<int32> Active(TEXT("Tahiti.Vie"), 1, TEXT("0 : sans voitures qui roulent ni passants"));
	TAutoConsoleVariable<int32> Combien(TEXT("Tahiti.Vie.Voitures"), 320, TEXT("Voitures qui roulent en même temps, au plus"));
	TAutoConsoleVariable<int32> Marcheurs(TEXT("Tahiti.Vie.Passants"), 180, TEXT("Passants en même temps, au plus"));
	constexpr int32 DONS = 12;								// par passant : lignes des poses (maintenant, avant), debout (deux), fondu (deux), objets et corpulence, haut, bas, peau, cheveux, dessin

	/** Part de l'activité de la mi-journée, selon l'heure : déduit. */
	float Activite(double Heure)
	{
		static const FVector2f Heures[] = {{0, .06f}, {4.5f, .06f}, {6.5f, .8f}, {7.5f, 1}, {17.5f, 1}, {19, .5f}, {22, .22f}, {24, .06f}};
		for (int32 K = 1; K < UE_ARRAY_COUNT(Heures); ++K)
		{
			if (Heure <= Heures[K].X)
			{
				return FMath::Lerp(Heures[K - 1].Y, Heures[K].Y, (float(Heure) - Heures[K - 1].X) / (Heures[K].X - Heures[K - 1].X));
			}
		}
		return .06f;
	}

	static_assert(sizeof(Trafic::FElement) == 36 && sizeof(Trafic::FPoint) == 20 && sizeof(Trafic::FConflit) == 24 && sizeof(Trafic::FPlace) == 40 && sizeof(Trafic::FModele) == 24, "Format de scripts/88_vie.py");

	FTransform EnCm(const Trafic::FPose& P)
	{
		return FTransform(FRotator(FMath::RadiansToDegrees(P.Tangage), FMath::RadiansToDegrees(P.Cap), FMath::RadiansToDegrees(P.Roulis)), FVector(P.X, P.Y, P.Z) * Metre);
	}
}
using namespace TahitiVieInterne;

bool ATahitiVie::EnMarche()
{
	FString Controle;
	return !FParse::Param(FCommandLine::Get(), TEXT("SansVie")) && !FParse::Value(FCommandLine::Get(), TEXT("Controle="), Controle);
}

void ATahitiVie::FPaquet::Vider()
{
	Places.Reset(), Avant.Reset(), Donnees.Reset();
}

void ATahitiVie::FPaquet::Ajouter(const FTransform& Place, const FTransform& Avant_, TConstArrayView<float> Valeurs)
{
	Places.Add(Place), Avant.Add(Avant_), Donnees.Append(Valeurs.GetData(), Valeurs.Num());
}

/** Les instances en trop sont réduites à rien plutôt que retirées : leur nombre ne fait que monter. */
void ATahitiVie::FPaquet::Poser()
{
	const int32 N = Places.Num();
	if (!Composant || (!N && !Montrees))
	{
		return;
	}
	const int32 D = Composant->NumCustomDataFloats;
	for (int32 K = N; K < Montrees; ++K)
	{
		Places.Add(Nulle), Avant.Add(Nulle);
	}
	if (Composant->GetInstanceCount() < Places.Num())
	{
		TArray<FTransform> Neuves;
		Neuves.Init(Nulle, Places.Num() - Composant->GetInstanceCount() + 8);
		Composant->AddInstances(Neuves, false);
		Posees.SetNumZeroed(Composant->GetInstanceCount() * D);
	}
	Composant->BatchUpdateInstancesTransforms(0, Places, Avant, false, false, false);
	for (int32 K = 0; K < N; ++K)
	{
		if (FMemory::Memcmp(&Posees[K * D], &Donnees[K * D], D * sizeof(float)) != 0)
		{
			FMemory::Memcpy(&Posees[K * D], &Donnees[K * D], D * sizeof(float));
			Composant->SetCustomData(K, MakeArrayView(&Donnees[K * D], D));
		}
	}
	Montrees = N;
}

ATahitiVie::ATahitiVie()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;		// après la caméra
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Racine"));
}

void ATahitiVie::BeginPlay()
{
	Super::BeginPlay();
	const FString Dossier = FPaths::ProjectContentDir() / TEXT("Donnees");
	Lecture = Async(EAsyncExecution::ThreadPool, [Dossier]()
	{
		TArray<TArray<uint8>> Tout;
		for (const TCHAR* Nom : {TEXT("vie.bin"), TEXT("vie_trottoirs.bin"), TEXT("vie_poses.bin"), TEXT("vie_feux.bin"), TEXT("vie_gens_osm.bin")})
		{
			FFileHelper::LoadFileToArray(Tout.AddDefaulted_GetRef(), *(Dossier / Nom));
		}
		return Tout;
	});
}

void ATahitiVie::EndPlay(const EEndPlayReason::Type Raison)
{
	Calcul.Wait();
	Super::EndPlay(Raison);
}

UInstancedStaticMeshComponent* ATahitiVie::Instances(const FString& Actif, bool bBouge, int32 Donnees)
{
	const FString Chemin = TEXT("/Game/Tahiti/") + Actif;
	UStaticMesh* Maillage = LoadObject<UStaticMesh>(nullptr, *(Chemin + TEXT(".") + FPaths::GetBaseFilename(Chemin)));
	if (!Maillage)
	{
		UE_LOG(LogTemp, Error, TEXT("Modèle absent : %s"), *Chemin);
		return nullptr;
	}
	UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
	C->SetMobility(EComponentMobility::Movable);
	C->SetStaticMesh(Maillage);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetCanEverAffectNavigation(false);
	C->SetGenerateOverlapEvents(false);
	C->NumCustomDataFloats = Donnees;
	C->bAffectDistanceFieldLighting = false;
	C->SetLightingChannels(true, true, false);				// 1 : reflets des lampadaires (TahitiNuit)
	C->SetHasPerInstancePrevTransforms(bBouge);
	C->SetupAttachment(RootComponent);
	C->RegisterComponent();
	Gardes.Add(C);
	return C;
}

namespace TahitiVieInterne
{
	/** Tables d'un fichier de la vie, l'une après l'autre. */
	struct FLecteur
	{
		const uint8 *P, *Fin;
		template <class T> bool Table(std::vector<T>& V, uint32 N)
		{
			const int64 Taille = int64(N) * sizeof(T);
			if (Taille > Fin - P)
			{
				return false;
			}
			V.resize(N);
			FMemory::Memcpy(V.data(), P, Taille);
			P += Taille;
			return true;
		}
	};
}

bool ATahitiVie::OuvrirGens(const TArray<uint8>& Lignes, const TArray<uint8>& Poses, const TArray<uint8>& Assis)
{
	static_assert(sizeof(Trafic::FArete) == 28 && sizeof(Trafic::FLieu) == 20 && sizeof(Trafic::FNoeud) == 8 && sizeof(Trafic::FHalte) == 24 && sizeof(Trafic::FBande) == 12, "Format de 90_personnages.py et 91_trottoirs.py");
	uint32 Tete[7], Tete2[5];
	if (Lignes.Num() < int32(sizeof(Tete)) || Poses.Num() < int32(sizeof(Tete2)))
	{
		return false;
	}
	FMemory::Memcpy(Tete, Lignes.GetData(), sizeof(Tete));
	FMemory::Memcpy(Tete2, Poses.GetData(), sizeof(Tete2));
	if (FMemory::Memcmp(Tete, "TPIE", 4) != 0 || Tete[1] != 1 || FMemory::Memcmp(Tete2, "TPOS", 4) != 0 || Tete2[1] != 2 || Tete2[4] != Trafic::GESTES)
	{
		return false;
	}
	TUniquePtr<Trafic::FPietons> G = MakeUnique<Trafic::FPietons>();
	FLecteur L{Lignes.GetData() + sizeof(Tete), Lignes.GetData() + Lignes.Num()};
	if (!L.Table(G->Aretes, Tete[2]) || !L.Table(G->Points, Tete[3]) || !L.Table(G->Noeuds, Tete[4]) || !L.Table(G->Liens, Tete[5]) || !L.Table(G->Haltes, Tete[6]) || G->Aretes.empty())
	{
		return false;
	}
	// Ceux que porte un meuble d'OpenStreetMap ont leur fichier : sans lui, leurs places restent vides
	uint32 Tete3[3];
	std::vector<Trafic::FHalte> Plus;
	if (Assis.Num() >= int32(sizeof(Tete3)))
	{
		FMemory::Memcpy(Tete3, Assis.GetData(), sizeof(Tete3));
		FLecteur A{Assis.GetData() + sizeof(Tete3), Assis.GetData() + Assis.Num()};
		if (FMemory::Memcmp(Tete3, "TGEN", 4) == 0 && Tete3[1] == 1 && A.Table(Plus, Tete3[2]))
		{
			G->Haltes.insert(G->Haltes.end(), Plus.begin(), Plus.end());
		}
	}
	struct FTete { ANSICHAR Nom[8]; uint32 bFemme, Lignes; float Hauteur; uint32 Porte; Trafic::FBande Bandes[Trafic::GESTES]; };
	const int32 Nombre = Tete2[2], Large = Tete2[3] * 3;				// trois points par os
	FLecteur M{Poses.GetData() + sizeof(Tete2), Poses.GetData() + Poses.Num()};
	std::vector<FTete> Tetes;
	if (!M.Table(Tetes, Nombre))
	{
		return false;
	}
	for (const FTete& T : Tetes)
	{
		const int64 Taille = int64(Large) * T.Lignes * sizeof(FFloat16Color);
		if (Taille > M.Fin - M.P)
		{
			return false;
		}
		UTexture2D* Image = UTexture2D::CreateTransient(Large, T.Lignes, PF_FloatRGBA, NAME_None, MakeArrayView(M.P, Taille));
		M.P += Taille;
		Image->SRGB = false;
		Image->Filter = TF_Nearest;
		Image->NeverStream = true;
		Image->UpdateResource();
		Gardes.Add(Image);
		FPaquet& Q = Foule.AddDefaulted_GetRef();
		Q.Composant = Instances(FString(TEXT("Vie/SM_")) + ANSI_TO_TCHAR(T.Nom), true, DONS);
		if (!Q.Composant)
		{
			return false;
		}
		for (int32 K = 0; K < Q.Composant->GetNumMaterials(); ++K)
		{
			UMaterialInstanceDynamic* Matiere = Q.Composant->CreateDynamicMaterialInstance(K);
			Matiere->SetTextureParameterValue(TEXT("Poses"), Image);
			Gardes.Add(Matiere);
		}
		Trafic::FPersonnage& P = G->Personnages.emplace_back();
		P.bFemme = T.bFemme != 0;
		P.Porte = T.Porte;
		FMemory::Memcpy(P.Bandes, T.Bandes, sizeof(P.Bandes));
	}
	G->Maximum = Marcheurs.GetValueOnGameThread();
	G->Preparer();
	UE_LOG(LogTemp, Display, TEXT("vie : %d trottoirs, %d personnages"), int32(G->Aretes.size()), Nombre);
	Pietons = MoveTemp(G);
	return true;
}

bool ATahitiVie::Ouvrir(const TArray<uint8>& Octets)
{
	uint32 Tete[8];
	if (Octets.Num() < int32(sizeof(Tete)))
	{
		return false;
	}
	FMemory::Memcpy(Tete, Octets.GetData(), sizeof(Tete));
	if (FMemory::Memcmp(Tete, "TVIE", 4) != 0 || Tete[1] != 1)
	{
		return false;
	}
	Circulation = MakeUnique<Trafic::FCirculation>();
	FLecteur L{Octets.GetData() + sizeof(Tete), Octets.GetData() + Octets.Num()};
	Trafic::FCirculation& C = *Circulation;
	if (!L.Table(C.Elements, Tete[2]) || !L.Table(C.Points, Tete[3]) || !L.Table(C.Suites, Tete[4]) || !L.Table(C.Conflits, Tete[5]) || !L.Table(C.Places, Tete[6]) || !L.Table(C.Modeles, Tete[7]) || Tete[7] != UE_ARRAY_COUNT(NOMS))
	{
		return false;
	}
	for (int32 K = 0; K < UE_ARRAY_COUNT(NOMS); ++K)
	{
		FModele& M = Modeles.AddDefaulted_GetRef();
		const FString Nom = NOMS[K];
		M.Loin.Composant = Instances(TEXT("Objets/SM_") + Nom, true, 2);				// teinte, feux : 0 éteints, 1 allumés, 2 elle freine
		M.Corps.Composant = Instances(FString::Printf(TEXT("Vie/SM_%s_corps"), *Nom), true, 2);
		M.Roues.Composant = Instances(FString::Printf(TEXT("Vie/SM_%s_roue"), *Nom), true);
		M.Arretees = Instances(TEXT("Objets/SM_") + Nom, false, 2);
		if (!M.Arretees || !M.Loin.Composant || !M.Corps.Composant || !M.Roues.Composant)
		{
			return false;
		}
		M.Arretees->SetCullDistances(0, 250000);
	}
	for (const Trafic::FPlace& Q : C.Places)
	{
		Rangs.Add(Modeles[Q.Modele].Arretees->AddInstance(Nulle));
		Modeles[Q.Modele].Arretees->SetCustomDataValue(Rangs.Last(), 0, Q.Teinte);
		Modeles[Q.Modele].Arretees->SetCustomDataValue(Rangs.Last(), 1, 1);
	}
	C.Maximum = Combien.GetValueOnGameThread();
	UE_LOG(LogTemp, Display, TEXT("vie : %d trajectoires, %d voitures relevées"), int32(C.Elements.size()), int32(C.Places.size()));
	return true;
}

namespace TahitiVieInterne
{
	const TCHAR* const MATS[] = {TEXT("feu_droit"), TEXT("feu_potence"), TEXT("feu_poteau_pieton"), TEXT("feu_boitier_pieton")};		// MODELES de 96_feux.py
}

/** Sans ce fichier, ou s'il vient d'une autre vie.bin, les voitures roulent sans feux. */
void ATahitiVie::OuvrirFeux(const TArray<uint8>& Octets)
{
	static_assert(sizeof(Trafic::FCarrefour) == 8 && sizeof(Trafic::FGroupe) == 16 && sizeof(Trafic::FLigne) == 12 && sizeof(Trafic::FReglee) == 8 && sizeof(FMat) == 24, "Format de 96_feux.py");
	Trafic::FCirculation& C = *Circulation;
	uint32 Tete[9] = {};
	FMemory::Memcpy(Tete, Octets.GetData(), FMath::Min(Octets.Num(), int32(sizeof(Tete))));
	FLecteur L{Octets.GetData() + sizeof(Tete), Octets.GetData() + Octets.Num()};
	std::vector<FMat> Lus;
	if (Octets.Num() < int32(sizeof(Tete)) || FMemory::Memcmp(Tete, "TFEU", 4) != 0 || Tete[1] != 1 || Tete[2] != C.Elements.size() || !Pietons || Tete[3] != Pietons->Aretes.size()
		|| !L.Table(C.Carrefours, Tete[4]) || !L.Table(C.Groupes, Tete[5]) || !L.Table(C.Lignes, Tete[6]) || !L.Table(C.Reglees, Tete[7]) || !L.Table(Lus, Tete[8]))
	{
		UE_LOG(LogTemp, Error, TEXT("Donnees/vie_feux.bin : illisible, ou fait pour une autre vie.bin. Relancer 96_feux.py. Les voitures roulent sans feux."));
		C.Carrefours.clear(), C.Groupes.clear(), C.Lignes.clear(), C.Reglees.clear();
		return;
	}
	for (const TCHAR* Nom : MATS)
	{
		Feux.Add(Instances(FString(TEXT("Feux/SM_")) + Nom, false));
		if (!Feux.Last())
		{
			return;
		}
		Feux.Last()->SetCullDistances(0, 90000);
	}
	for (const FMat& M : Lus)
	{
		Mats.Add(M);
		RangsFeux.Add(Feux[M.Modele]->AddInstance(FTransform(FRotator(0, M.Lacet, 0), FVector(M.X, M.Y, M.Z) * Metre)));
	}
	Allumes.Init(255, Mats.Num());
	UE_LOG(LogTemp, Display, TEXT("vie : %d carrefours à feux, %d mâts"), int32(C.Carrefours.size()), Mats.Num());
}

void ATahitiVie::PoserFeux()
{
	const Trafic::FCirculation& C = *Circulation;
	for (int32 K = 0; K < Allumes.Num(); ++K)
	{
		const uint8 Couleur = Mats[K].Groupe < 0 ? uint8(Trafic::CLIGNOTANT) : C.Couleurs[Mats[K].Groupe];
		if (Allumes[K] != Couleur)
		{
			Allumes[K] = Couleur;
			Feux[Mats[K].Modele]->SetCustomDataValue(RangsFeux[K], 0, Couleur);
		}
	}
}

void ATahitiVie::Tick(float Duree)
{
	Super::Tick(Duree);
	CSV_SCOPED_TIMING_STAT_EXCLUSIVE(Vie);
	TRACE_CPUPROFILER_EVENT_SCOPE(TahitiVie);
	const ATahitiControleur* Controleur = Cast<ATahitiControleur>(GetWorld()->GetFirstPlayerController());
	if (!Controleur || !Controleur->PlayerCameraManager)
	{
		return;
	}
	if (!Circulation)
	{
		if (Lecture.IsReady())
		{
			const TArray<TArray<uint8>> Tout = Lecture.Consume();
			if (!Ouvrir(Tout[0]))
			{
				UE_LOG(LogTemp, Error, TEXT("Illisible : Donnees/vie.bin"));
				Circulation.Reset();
				SetActorTickEnabled(false);
			}
			else if (!OuvrirGens(Tout[1], Tout[2], Tout[4]))
			{
				UE_LOG(LogTemp, Error, TEXT("Illisible : Donnees/vie_trottoirs.bin ou vie_poses.bin. Les voitures roulent sans passants."));
			}
			if (Circulation)
			{
				OuvrirFeux(Tout[3]);
				Circulation->Preparer();
				if (Pietons)
				{
					Pietons->Croiser(*Circulation);
				}
			}
		}
		return;
	}
	Calcul.Wait();
	const bool bMontrer = Active.GetValueOnGameThread() && !Controleur->ProvenanceVisible();
	if (IsHidden() == bMontrer)
	{
		SetActorHiddenInGame(!bMontrer);
	}
	if (!bMontrer)
	{
		return;
	}
	const FMinimalViewInfo& Vue = Controleur->PlayerCameraManager->GetCameraCacheView();
	const FVector Oeil = Vue.Location;
	if (bPeuplee)
	{
		PoserVoitures(Oeil);
		PoserGens();
		PoserFeux();
	}
	const float Avant = Part;
	Part = Controleur->Ciel() ? Activite(Controleur->Ciel()->Heure()) : 1.f;
	const bool bSaut = !bPeuplee || FVector::Dist(Oeil, Vu) > Bond * Metre || FMath::Abs(Part - Avant) > .12f, bJoueur = Controleur->EnMarche();
	Circulation->Part = Part;
	if (Pietons)
	{
		Pietons->Part = Part;
		Pietons->bSoleil = Controleur->Ciel() && Controleur->Ciel()->Heure() > 6.5 && Controleur->Ciel()->Heure() < 17.8;
	}
	Vu = Oeil;
	bPeuplee = true;
	Trafic::FCamera Camera;
	const FVector Regard = Vue.Rotation.Vector();
	Camera.X = Oeil.X / Metre, Camera.Y = Oeil.Y / Metre, Camera.Z = Oeil.Z / Metre;
	Camera.Dx = Regard.X, Camera.Dy = Regard.Y, Camera.Dz = Regard.Z;
	Camera.Cos = FMath::Cos(FMath::DegreesToRadians(FMath::Min(Vue.FOV * .62f + 4, 89.f)));		// le coin de l'image, un peu au large
	Calcul = UE::Tasks::Launch(TEXT("Vie"), [this, Camera, bSaut, bJoueur, Duree]()
	{
		TRACE_CPUPROFILER_EVENT_SCOPE(TahitiVieCalcul);
		Trafic::FCirculation& C = *Circulation;
		C.Image();
		if (Pietons)
		{
			Pietons->Image();
		}
		if (bSaut)
		{
			C.Peupler(Camera, true);
			if (Pietons)
			{
				Pietons->Peupler(Camera, true);
			}
		}
		const float Total = FMath::Min(Duree, .1f);
		const int32 Pas = FMath::CeilToInt32(Total / .034f);
		for (int32 K = 0; K < Pas; ++K)
		{
			C.Obstacles.clear();
			if (Pietons)
			{
				Pietons->Avancer(Total / Pas, Camera, C, bJoueur);
				Pietons->Gener(C.Obstacles, C);
			}
			if (bJoueur)
			{
				C.Obstacles.push_back({Camera.X, Camera.Y, .6f, true});
			}
			C.Avancer(Total / Pas, Camera);
		}
	});
}

void ATahitiVie::PoserVoitures(const FVector& Oeil)
{
	Trafic::FCirculation& C = *Circulation;
	for (const int32 Place : C.Changees)
	{
		const Trafic::FPlace& Q = C.Places[Place];
		FTransform T = Nulle;
		if (C.Etats[Place] == Trafic::FCirculation::ARRETEE)
		{
			T = FTransform(FQuat::FindBetweenNormals(FVector::UpVector, FVector(-Q.VersEst, -Q.VersSud, 1).GetUnsafeNormal()) * FQuat(FRotator(0, Q.Lacet, 0)), FVector(Q.X, Q.Y, Q.Z) * Metre);
		}
		Modeles[Q.Modele].Arretees->UpdateInstanceTransform(Rangs[Place], T, false, false, true);
	}
	C.Changees.clear();
	for (FModele& M : Modeles)
	{
		M.Loin.Vider(), M.Corps.Vider(), M.Roues.Vider();
	}
	if (!Nuit.IsValid())
	{
		Nuit = *TActorIterator<ATahitiNuit>(GetWorld());
	}
	const bool bNuit = Nuit.IsValid() && Nuit->Allumee();
	TArray<ATahitiNuit::FRoulante> Allumees;
	for (Trafic::FVoiture& W : C.Voitures)
	{
		if (W.Place < 0)
		{
			continue;
		}
		FModele& M = Modeles[W.Modele];
		const float Dons[] = {C.Places[W.Place].Teinte, W.Garee ? 0.f : W.A < -.5f || W.V < .1f ? 2.f : 1.f};
		const FTransform Ici = EnCm(W.Pose), Avant = EnCm(W.Avant);
		if (bNuit && !W.Garee)
		{
			Allumees.Add({Ici, float(C.Modeles[W.Modele].Long * Metre), float(C.Modeles[W.Modele].Large * Metre), Dons[0]});
		}
		if (FVector::DistSquared(Oeil, Ici.GetLocation()) > FMath::Square(PresRoues))
		{
			M.Loin.Ajouter(Ici, Avant, Dons);
			continue;
		}
		M.Corps.Ajouter(Ici, Avant, Dons);
		const Trafic::FModele& G = C.Modeles[W.Modele];
		for (int32 K = 0; K < 4; ++K)
		{
			const bool bAvant = K < 2, bGauche = K % 2 == 0;
			const FVector Moyeu(bAvant ? G.Avant * Metre : G.Arriere * Metre, (bGauche ? -G.Voie : G.Voie) * Metre, G.Rayon * Metre);
			// Le modèle est la roue gauche ; la droite est la même, retournée : elle tourne à l'envers
			const auto Roue = [&](float Angle, float Braquage)
			{
				return FTransform(FQuat(FVector::UpVector, (bAvant ? Braquage : 0) + (bGauche ? 0 : UE_PI)) * FQuat(FVector::RightVector, bGauche ? Angle : -Angle), Moyeu);
			};
			M.Roues.Ajouter(Roue(W.Roue, W.Braquage) * Ici, Roue(W.RoueAvant, W.Braquage) * Avant, MakeArrayView(Dons, 1));
		}
	}
	for (FModele& M : Modeles)
	{
		M.Loin.Poser(), M.Corps.Poser(), M.Roues.Poser();
	}
	if (bNuit)
	{
		Nuit->Suivre(Oeil, Allumees);
	}
}

void ATahitiVie::PoserGens()
{
	if (!Pietons)
	{
		return;
	}
	for (FPaquet& Q : Foule)
	{
		Q.Vider();
	}
	for (const Trafic::FPieton& W : Pietons->Gens)
	{
		if (W.Qui < 0)
		{
			continue;
		}
		const Trafic::FPersonnage& P = Pietons->Personnages[W.Qui];
		const Trafic::FTenue& T = W.Tenue;
		const float Marche = P.Bandes[W.Demarche].Ligne, Debout = P.Bandes[W.Dernier].Ligne;
		const float Valeurs[DONS] = {Marche + W.Pas, Marche + W.Pas0, Debout + W.Debout, Debout + W.Debout0, W.Fondu, W.Fondu0, (T.Objets & 127) + T.Corpulence,
			T.Serrer(T.Haut, T.MotifHaut), T.Serrer(T.Bas, T.MotifBas), T.Serrer(T.Peau), T.Serrer(T.Cheveux), T.Serrer(T.Dessin)};
		const auto Place = [&W](float X, float Y, float Z, float Cap)
		{
			return FTransform(FQuat(FVector::UpVector, Cap), FVector(X, Y, Z) * Metre, FVector(W.Taille));
		};
		Foule[W.Qui].Ajouter(Place(W.X, W.Y, W.Z, W.Cap), Place(W.X0, W.Y0, W.Z0, W.Cap0), Valeurs);
	}
	for (FPaquet& Q : Foule)
	{
		Q.Poser();
	}
}
