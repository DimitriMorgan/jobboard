#include "TahitiModeJeu.h"

#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMeshActor.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "TahitiCiel.h"
#include "TahitiControleur.h"
#include "TahitiHabillage.h"
#include "TahitiHerbe.h"
#include "TahitiNuit.h"
#include "TahitiVie.h"

ATahitiModeJeu::ATahitiModeJeu()
{
	DefaultPawnClass = ATahitiPersonnage::StaticClass();
	PlayerControllerClass = ATahitiControleur::StaticClass();
	HUDClass = nullptr;
}

void ATahitiModeJeu::StartPlay()
{
	for (TActorIterator<AStaticMeshActor> It(GetWorld()); It; ++It)
	{
		if (It->ActorHasTag(TEXT("Sol")))
		{
			It->GetStaticMeshComponent()->SetCollisionResponseToChannel(TAHITI_SOL, ECR_Block);
			It->GetStaticMeshComponent()->SetLightingChannels(true, true, false);		// 1 : reflets des lampadaires (TahitiNuit)
		}
	}
	if (ATahitiHabillage::EnMarche())
	{
		GetWorld()->SpawnActor<ATahitiHabillage>();
	}
	GetWorld()->SpawnActor<ATahitiHerbe>();
	GetWorld()->SpawnActor<ATahitiCiel>();
	GetWorld()->SpawnActor<ATahitiNuit>();
	if (ATahitiVie::EnMarche())
	{
		GetWorld()->SpawnActor<ATahitiVie>();
	}
	Super::StartPlay();
}

ATahitiPersonnage::ATahitiPersonnage()
{
	GetCapsuleComponent()->InitCapsuleSize(Rayon, DemiHauteur);
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(GetCapsuleComponent());
	Camera->SetRelativeLocation(FVector(0, 0, Yeux - DemiHauteur));
	Camera->bUsePawnControlRotation = true;
	Camera->SetFieldOfView(70);

	UCharacterMovementComponent* M = GetCharacterMovement();
	M->MaxStepHeight = 45;
	M->SetWalkableFloorAngle(50);
	M->JumpZVelocity = 420;
	M->BrakingDecelerationWalking = 1500;
}

FVector ATahitiPersonnage::Oeil() const
{
	return GetActorLocation() + FVector(0, 0, Yeux - DemiHauteur);
}

void ATahitiPersonnage::PlacerOeil(const FVector& Position)
{
	SetActorLocation(Position - FVector(0, 0, Yeux - DemiHauteur), false, nullptr, ETeleportType::TeleportPhysics);
}
