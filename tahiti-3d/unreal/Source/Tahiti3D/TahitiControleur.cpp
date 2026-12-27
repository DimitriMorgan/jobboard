#include "TahitiControleur.h"

#include "Engine/GameViewportClient.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/GameUserSettings.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"
#include "STahitiInterface.h"
#include "TahitiCiel.h"
#include "TahitiControle.h"
#include "TahitiHabillage.h"
#include "TahitiModeJeu.h"

namespace
{
	constexpr double Portee = 3e7;				// cm : 300 km
	constexpr double GardeAuSol = 200;			// cm, en vol
	constexpr double GueMax = -90;				// cm : le piéton entre dans l'eau jusqu'à la taille
	constexpr double GlisserMin = 5;			// pixels
	constexpr double DegresParPixel = 0.12;
}

ATahitiControleur::ATahitiControleur()
{
	bShowMouseCursor = true;
}

// Les mêmes que dans apercu/index.html
TConstArrayView<FTahitiVue> ATahitiControleur::Vues()
{
	static const FTahitiVue Liste[] = {
		{TEXT("Front de mer"), {226750, 8059500, 260}, {227450, 8058750, 0}},
		{TEXT("Centre-ville"), {227080, 8059130, 95}, {227480, 8058980, 5}},
		{TEXT("Papeete et les montagnes"), {225650, 8061300, 900}, {229500, 8055500, 500}},
		{TEXT("Le port"), {227300, 8060900, 330}, {227900, 8059700, 0}},
		{TEXT("Vallée de la Fautaua"), {227700, 8059700, 420}, {231500, 8055200, 600}},
		{TEXT("Vers Moorea"), {229300, 8057500, 700}, {214000, 8059500, 150}},
		{TEXT("Toute l’île"), {212000, 8071000, 16000}, {234000, 8051000, 0}},
	};
	return Liste;
}

ATahitiPersonnage* ATahitiControleur::Corps() const
{
	return GetPawn<ATahitiPersonnage>();
}

/** Sans limite, la carte graphique se sature et des images calent jusqu'à 155 ms dans les vues lointaines ; à 90 par seconde, aucune.
    Unreal remet t.MaxFPS à la valeur des réglages personnels à chaque lancement : c'est donc là qu'elle se pose. Une limite déjà choisie reste. */
static void LimiterLesImages()
{
	if (UGameUserSettings* Choix = GEngine->GetGameUserSettings(); Choix && Choix->GetFrameRateLimit() <= 0)
	{
		Choix->SetFrameRateLimit(90);
		GEngine->SetMaxFPS(90);
	}
}

void ATahitiControleur::BeginPlay()
{
	Super::BeginPlay();
	LimiterLesImages();
	FInputModeGameAndUI Mode;
	Mode.SetHideCursorDuringCapture(false);
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	SetInputMode(Mode);

	if (ATahitiPersonnage* C = Corps())
	{
		// On commence en vol. Pas par DefaultLandMovementMode, qui sert à chaque atterrissage et figerait le marcheur.
		C->GetCharacterMovement()->SetMovementMode(MOVE_None);
		C->PlacerOeil(Vues()[0].Depuis());
		SetControlRotation(Vues()[0].Regard());
	}
	MontrerProvenance(false);

	if (!ATahitiControle::Lancer(this))
	{
		GetWorld()->GetGameViewport()->AddViewportWidgetContent(SNew(STahitiInterface, this));
	}
}

void ATahitiControleur::PlayerTick(float Duree)
{
	Super::PlayerTick(Duree);
	ATahitiPersonnage* C = Corps();
	if (!C)
	{
		return;
	}
	if (Trajet)
	{
		SuivreTrajet(Duree);
		Eclairer(Duree);
		return;
	}
	Souris(Duree);
	Clavier(Duree);
	if (Trajet)
	{
		return;
	}

	double Altitude;
	const FVector Oeil = C->Oeil();
	if (!Eclairer(Duree, &Altitude))
	{
		return;
	}
	if (!bMarche && Oeil.Z < Altitude + GardeAuSol)
	{
		C->PlacerOeil(FVector(Oeil.X, Oeil.Y, Altitude + GardeAuSol));
	}
	else if (bMarche && Oeil.Z < Altitude - 100)
	{
		++Chutes;
		C->GetCharacterMovement()->StopMovementImmediately();
		C->PlacerOeil(FVector(Oeil.X, Oeil.Y, Altitude + ATahitiPersonnage::Yeux + 5));
	}
}

/** Exposition et couleur suivent l'œil, y compris pendant un trajet : sinon l'image saute à l'arrivée. */
bool ATahitiControleur::Eclairer(float Duree, double* Altitude)
{
	double Terre;
	const FVector Oeil = Corps()->Oeil();
	if (!Sol(Oeil, Terre))
	{
		return false;
	}
	if (ATahitiCiel* Astres = Ciel())
	{
		Astres->Elever((Oeil.Z - Terre) / 100, Duree);
		Astres->Regarder(Oeil, GetControlRotation(), Duree);
	}
	if (Altitude)
	{
		*Altitude = Terre;
	}
	return true;
}

// ---------- Traces

bool ATahitiControleur::Sol(const FVector& P, double& Altitude) const
{
	FHitResult Impact;
	FCollisionQueryParams Reglages(SCENE_QUERY_STAT(TahitiSol), true, GetPawn());
	if (GetWorld()->LineTraceSingleByChannel(Impact, FVector(P.X, P.Y, 1e6), FVector(P.X, P.Y, -1e6), TAHITI_SOL, Reglages))
	{
		Altitude = Impact.ImpactPoint.Z;
		return true;
	}
	return false;
}

bool ATahitiControleur::Toucher(const FVector& Depart, const FVector& Direction, FHitResult& Impact) const
{
	FCollisionQueryParams Reglages(SCENE_QUERY_STAT(TahitiToucher), true, GetPawn());
	return GetWorld()->LineTraceSingleByChannel(Impact, Depart, Depart + Direction * Portee, ECC_Visibility, Reglages);
}

bool ATahitiControleur::Trottoir(const FVector& P, FVector& Oeil) const
{
	const FCollisionShape Capsule = FCollisionShape::MakeCapsule(ATahitiPersonnage::Rayon, ATahitiPersonnage::DemiHauteur);
	FCollisionQueryParams Reglages(SCENE_QUERY_STAT(TahitiTrottoir), false, GetPawn());
	for (int32 I = 0; I < 900; ++I)		// spirale, jusqu'à 225 m
	{
		const double Angle = 0.7 * I, Distance = 25.0 * I;
		const FVector Q = P + FVector(FMath::Cos(Angle), FMath::Sin(Angle), 0) * Distance;
		FHitResult Haut;
		double Altitude;
		if (!Sol(Q, Altitude) || Altitude < 30 || !Toucher(FVector(Q.X, Q.Y, 1e6), FVector::DownVector, Haut)
			|| Haut.ImpactPoint.Z > Altitude + 5 || Haut.ImpactNormal.Z < 0.8)
		{
			continue;	// eau, toit ou pente
		}
		const FVector Centre(Q.X, Q.Y, Altitude + ATahitiPersonnage::DemiHauteur + 25);
		if (!GetWorld()->OverlapBlockingTestByChannel(Centre, FQuat::Identity, ECC_Pawn, Capsule, Reglages))
		{
			Oeil = FVector(Q.X, Q.Y, Altitude + ATahitiPersonnage::Yeux + 2);
			return true;
		}
	}
	return false;
}

// ---------- Trajets

void ATahitiControleur::Aller(const FVector& Oeil, const FRotator& Regard, double Secondes)
{
	ATahitiPersonnage* C = Corps();
	if (!C)
	{
		return;
	}
	C->GetCharacterMovement()->StopMovementImmediately();
	C->GetCharacterMovement()->SetMovementMode(MOVE_None);
	bMarche = false;
	Vitesse = Elan = FVector::ZeroVector;
	Bouton = FKey();
	FTrajet T;
	T.De = C->Oeil();
	T.Vers = Oeil;
	T.RegardDe = GetControlRotation().Quaternion();
	T.RegardVers = Regard.Quaternion();
	T.Duree = FMath::Max(Secondes, 0.001);
	Trajet = T;
}

void ATahitiControleur::Aller(const FTahitiVue& Vue, double Secondes)
{
	Aller(Vue.Depuis(), Vue.Regard(), Secondes);
}

void ATahitiControleur::SuivreTrajet(float Duree)
{
	Trajet->Temps = FMath::Min(1.0, Trajet->Temps + Duree / Trajet->Duree);
	const double K = FMath::SmoothStep(0.0, 1.0, Trajet->Temps);
	Corps()->PlacerOeil(FMath::Lerp(Trajet->De, Trajet->Vers, K));
	FRotator R = FQuat::Slerp(Trajet->RegardDe, Trajet->RegardVers, K).Rotator();
	R.Roll = 0;
	SetControlRotation(R);
	if (Trajet->Temps >= 1)
	{
		bMarche = Trajet->bPuisMarcher;
		Trajet.Reset();
		if (bMarche)
		{
			Corps()->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
		}
	}
}

void ATahitiControleur::Basculer()
{
	ATahitiPersonnage* C = Corps();
	if (!C || Trajet)
	{
		return;
	}
	FermerFiche();
	const FVector Oeil = C->Oeil();
	const FRotator Regard = GetControlRotation();
	if (bMarche)
	{
		Aller(Oeil - FRotator(0, Regard.Yaw, 0).Vector() * 11000 + FVector(0, 0, 8000), FRotator(-35, Regard.Yaw, 0));
		return;
	}
	// On se pose là où l'on regarde, sinon sous soi.
	FHitResult Impact;
	FVector Depart;
	const bool bPres = Toucher(Oeil, Regard.Vector(), Impact) && Impact.Distance < 300000;
	if (Trottoir(bPres ? Impact.ImpactPoint : Oeil, Depart))
	{
		Aller(Depart, FRotator(0, Regard.Yaw, 0));
		Trajet->bPuisMarcher = true;
	}
}

// ---------- Commandes

void ATahitiControleur::Tourner(double Lacet, double Tangage)
{
	FRotator R = GetControlRotation().GetNormalized();
	SetControlRotation(FRotator(FMath::Clamp(R.Pitch + Tangage, -89.0, 85.0), R.Yaw + Lacet, 0));
}

void ATahitiControleur::Souris(float Duree)
{
	double X, Y;
	if (!GetMousePosition(X, Y))
	{
		BatimentSurvole = nullptr;		// curseur hors de la vue ou sur un panneau
		return;
	}
	const FVector2D P(X, Y);
	FVector Depart, Rayon;
	if (!DeprojectScreenPositionToWorld(P.X, P.Y, Depart, Rayon))
	{
		return;
	}
	ATahitiPersonnage* C = Corps();
	FHitResult Impact;

	for (const FKey& K : {EKeys::LeftMouseButton, EKeys::RightMouseButton})
	{
		if (!Bouton.IsValid() && WasInputKeyJustPressed(K))
		{
			Bouton = K;
			Appui = Precedent = P;
			bGlisse = false;
			Ancre.Reset();
			if (K == EKeys::LeftMouseButton && !bMarche && Toucher(Depart, Rayon, Impact))
			{
				Ancre = Impact.ImpactPoint;
			}
		}
	}
	if (Bouton.IsValid())
	{
		bGlisse |= FVector2D::Distance(P, Appui) > GlisserMin;
		if (bGlisse && (bMarche || Bouton == EKeys::RightMouseButton))
		{
			Tourner((Precedent.X - P.X) * DegresParPixel, (P.Y - Precedent.Y) * DegresParPixel);
		}
		else if (bGlisse && Ancre && Rayon.Z * (Ancre->Z - Depart.Z) > 0)
		{
			// Le point saisi reste sous le curseur. Près de l'horizon, le pas est limité.
			const double T = (Ancre->Z - Depart.Z) / Rayon.Z;
			FVector Pas = *Ancre - (Depart + Rayon * T);
			Pas.Z = 0;
			C->PlacerOeil(C->Oeil() + Pas.GetClampedToMaxSize(0.3 * FVector::Distance(Depart, *Ancre)));
		}
		Precedent = P;
		if (!IsInputKeyDown(Bouton))
		{
			const bool bClic = !bGlisse && Bouton == EKeys::LeftMouseButton;
			Bouton = FKey();
			if (bClic)
			{
				Survoler(Depart, Rayon);
				BatimentChoisi = BatimentSurvole;
			}
		}
	}
	Survoler(Depart, Rayon);
	if (bMarche)
	{
		return;
	}
	const int32 Crans = int32(WasInputKeyJustPressed(EKeys::MouseScrollUp)) - int32(WasInputKeyJustPressed(EKeys::MouseScrollDown));
	if (Crans)
	{
		const double Distance = Toucher(Depart, Rayon, Impact) ? Impact.Distance : 500000;
		Elan += Rayon * Distance * 0.2 * Crans;
	}
	const FVector Pas = Elan * FMath::Min(1.0, 10.0 * Duree);
	if (!Pas.IsNearlyZero(0.1))
	{
		C->PlacerOeil(C->Oeil() + Pas);
		Elan -= Pas;
	}
}

void ATahitiControleur::Clavier(float Duree)
{
	const auto Touche = [this](std::initializer_list<FKey> Touches)
	{
		for (const FKey& K : Touches)
		{
			if (IsInputKeyDown(K))
			{
				return 1.0;
			}
		}
		return 0.0;
	};
	if (WasInputKeyJustPressed(EKeys::Escape))
	{
		FermerFiche();
	}
	if (WasInputKeyJustPressed(EKeys::F))
	{
		Basculer();
		return;
	}

	// ZQSD et WASD à la fois : les touches ne se gênent pas.
	const double Avant = Touche({EKeys::Z, EKeys::W, EKeys::Up}) - Touche({EKeys::S, EKeys::Down});
	const double Cote = Touche({EKeys::D}) - Touche({EKeys::Q, EKeys::A});
	const double Haut = Touche({EKeys::E, EKeys::SpaceBar}) - Touche({EKeys::C, EKeys::LeftControl});
	const bool bVite = Touche({EKeys::LeftShift, EKeys::RightShift}) > 0;
	Tourner((Touche({EKeys::Right}) - Touche({EKeys::Left})) * 80 * Duree, 0);

	ATahitiPersonnage* C = Corps();
	if (bMarche)
	{
		Marcher(Avant, Cote, bVite);
		if (WasInputKeyJustPressed(EKeys::SpaceBar))
		{
			C->Jump();
		}
		return;
	}

	// En vol, la vitesse suit la hauteur : lente dans une rue, rapide au-dessus de l'île.
	double Altitude = 0;
	Sol(C->Oeil(), Altitude);
	const double Allure = FMath::Clamp((C->Oeil().Z - Altitude) * 0.9, 800.0, 400000.0) * (bVite ? 4 : 1);
	const FRotationMatrix R(GetControlRotation());
	const FVector Cible = (R.GetUnitAxis(EAxis::X) * Avant + R.GetUnitAxis(EAxis::Y) * Cote + FVector::UpVector * Haut).GetClampedToMaxSize(1) * Allure;
	Vitesse = FMath::VInterpTo(Vitesse, Cible, Duree, 7);
	if (!Vitesse.IsNearlyZero(1))
	{
		// Contre un mur, on glisse le long. Si l'on est déjà dedans, on passe.
		const FVector Pas = Vitesse * Duree;
		FHitResult Choc;
		C->AddActorWorldOffset(Pas, true, &Choc);
		if (Choc.bStartPenetrating)
		{
			C->AddActorWorldOffset(Pas);
		}
		else if (Choc.bBlockingHit)
		{
			C->AddActorWorldOffset(FVector::VectorPlaneProject(Pas * (1 - Choc.Time), Choc.Normal), true);
		}
	}
}

bool ATahitiControleur::AuSec(const FVector& Sens) const
{
	double Altitude;
	return Sol(GetPawn()->GetActorLocation() + Sens.GetSafeNormal() * 60, Altitude) && Altitude > GueMax;
}

void ATahitiControleur::Marcher(double Avant, double Cote, bool bCourir)
{
	ATahitiPersonnage* C = Corps();
	C->GetCharacterMovement()->MaxWalkSpeed = bCourir ? 700 : 250;
	const FRotationMatrix R(FRotator(0, GetControlRotation().Yaw, 0));
	const FVector Sens = (R.GetUnitAxis(EAxis::X) * Avant + R.GetUnitAxis(EAxis::Y) * Cote).GetClampedToMaxSize(1);
	if (Sens.IsNearlyZero())
	{
		return;
	}
	// Arrêt au bord des quais et avant l'eau profonde, en longeant si possible.
	for (const FVector& S : {Sens, FVector(Sens.X, 0, 0), FVector(0, Sens.Y, 0)})
	{
		if (!S.IsNearlyZero() && AuSec(S))
		{
			C->AddMovementInput(S);
			return;
		}
	}
	C->GetCharacterMovement()->StopMovementImmediately();
}

// ---------- Bâtiments connus et provenance

const FTahitiBatiment* ATahitiControleur::Batiment(const FHitResult& Impact, const FVector& Rayon) const
{
	// Sur une pente, le terrain dépasse parfois d'un toit bas : dans le contour, c'est encore le bâtiment.
	const bool bMur = Impact.GetActor() && Impact.GetActor()->ActorHasTag(TEXT("Bati"));
	return GetGameInstance()->GetSubsystem<UTahitiDonnees>()->Trouver(Impact.ImpactPoint, Rayon, bMur);
}

void ATahitiControleur::Survoler(const FVector& Depart, const FVector& Rayon)
{
	FHitResult Impact;
	const FTahitiBatiment* B = !Bouton.IsValid() && Toucher(Depart, Rayon, Impact) ? Batiment(Impact, Rayon) : nullptr;
	BatimentSurvole = B && B->Connu() ? B : nullptr;
	CurrentMouseCursor = BatimentSurvole ? EMouseCursor::Hand : EMouseCursor::Default;
}

void ATahitiControleur::MontrerProvenance(bool bMontrer)
{
	bProvenance = bMontrer;
	if (UMaterialParameterCollection* Reglages = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Tahiti/MPC_Tahiti.MPC_Tahiti")))
	{
		UKismetMaterialLibrary::SetScalarParameterValue(this, Reglages, TEXT("Provenance"), bMontrer ? 1 : 0);
	}
	for (TActorIterator<ATahitiHabillage> It(GetWorld()); It; ++It)
	{
		It->Montrer(!bMontrer);
	}
	for (TActorIterator<AStaticMeshActor> It(GetWorld()); It; ++It)
	{
		if (It->ActorHasTag(TEXT("Habillage")))
		{
			It->SetActorHiddenInGame(bMontrer);
		}
	}
}

ATahitiCiel* ATahitiControleur::Ciel() const
{
	TActorIterator<ATahitiCiel> It(GetWorld());
	return It ? *It : nullptr;
}
