#include "TahitiCiel.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/PostProcessVolume.h"
#include "EngineUtils.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"

namespace
{
	constexpr double Longitude = -149.567, Latitude = -17.54, Jour21Juin = 172, Fuseau = -10;
	constexpr double Convergence = 0.774;		// degrés entre le nord du plan et le nord géographique, comme dans ciel.py
	constexpr float LuxLune = 1.5f;				// la vraie pleine lune en donne 0,25 : éclaircie pour que le relief se lise
	constexpr float NuitMin = -0.4f;			// EV100 : de haut, la ville éclairée ressort ; dans la rue, l'œil se règle plus haut tout seul

	/** Direction d'où vient l'astre, dans le repère de la scène : X est, Y sud, Z haut. */
	FVector Vers(const FVector2D& Astre)
	{
		const double A = FMath::DegreesToRadians(Astre.Y - Convergence), H = FMath::DegreesToRadians(Astre.X);
		return FVector(FMath::Sin(A) * FMath::Cos(H), -FMath::Cos(A) * FMath::Cos(H), FMath::Sin(H));
	}
}

ATahitiCiel::ATahitiCiel()
{
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Racine"));
	Lune = CreateDefaultSubobject<UDirectionalLightComponent>(TEXT("Lune"));
	Lune->SetupAttachment(RootComponent);
	Lune->SetMobility(EComponentMobility::Movable);
	Lune->SetUsingAbsoluteRotation(true);
	Lune->bAtmosphereSunLight = true;
	Lune->AtmosphereSunLightIndex = 1;
	Lune->LightSourceAngle = 0.52f;
	Lune->ForwardShadingPriority = -1;
	Lune->SetIntensity(LuxLune);
	Lune->SetLightColor(FLinearColor(0.78f, 0.87f, 1.f));
	Lune->SetVisibility(false);
}

void ATahitiCiel::BeginPlay()
{
	Super::BeginPlay();
	for (TActorIterator<ADirectionalLight> It(GetWorld()); It; ++It)
	{
		Jour = Cast<UDirectionalLightComponent>(It->GetLightComponent());
	}
	for (TActorIterator<ASkyAtmosphere> It(GetWorld()); It; ++It)
	{
		Atmosphere = It->GetComponent();
		Ozone = Atmosphere->OtherAbsorptionScale;
	}
	for (TActorIterator<APostProcessVolume> It(GetWorld()); It; ++It)
	{
		Exposition = *It;
		ExpositionMin = It->Settings.AutoExposureMinBrightness;
		ExpositionBiais = It->Settings.AutoExposureBias;
		Saturation = It->Settings.ColorSaturation.W;
	}
	Regler(HeureInitiale);
}

FVector2D ATahitiCiel::Soleil(double Heure)
{
	const double D = FMath::DegreesToRadians(-23.44) * FMath::Cos(2 * PI * (Jour21Juin + 10) / 365);
	const double B = 2 * PI * (Jour21Juin - 81) / 364;
	const double Equation = 9.87 * FMath::Sin(2 * B) - 7.53 * FMath::Cos(B) - 1.5 * FMath::Sin(B);		// minutes
	const double H = FMath::DegreesToRadians(15 * (Heure - Fuseau + Longitude / 15 + Equation / 60 - 12));
	const double F = FMath::DegreesToRadians(Latitude);
	const double Haut = FMath::Asin(FMath::Sin(F) * FMath::Sin(D) + FMath::Cos(F) * FMath::Cos(D) * FMath::Cos(H));
	const double Azimut = FMath::Atan2(-FMath::Sin(H) * FMath::Cos(D), FMath::Cos(F) * FMath::Sin(D) - FMath::Sin(F) * FMath::Cos(D) * FMath::Cos(H));
	return FVector2D(FMath::RadiansToDegrees(Haut), FMath::Fmod(FMath::RadiansToDegrees(Azimut) + 360, 360));
}

void ATahitiCiel::Regler(double Nouvelle)
{
	Actuelle = FMath::Clamp(Nouvelle, 0.0, 24.0);
	const FVector2D S = Soleil(Actuelle);
	const FVector Direction = Vers(S);
	const float Nuit = FMath::SmoothStep(-3.0, 4.0, -S.X);		// les lampes s'allument autour du coucher
	const float Sombre = FMath::SmoothStep(-6.0, 7.0, -S.X);	// l'œil s'habitue plus lentement
	const float Crepuscule = FMath::SmoothStep(0.5, 3.5, -S.X) * (1.f - FMath::SmoothStep(9.0, 15.0, -S.X));
	if (Jour)
	{
		Jour->SetWorldRotation((-Direction).Rotation());
		// Couché, il colore encore le ciel mais n'éclaire plus les murs par en dessous
		Jour->SetLightingChannels(S.X > -.6, false, false);
		Jour->SetCastShadows(S.X > -.6);
	}
	Lune->SetWorldRotation(Direction.Rotation());
	Lune->SetVisibility(S.X < -4);
	if (Atmosphere)
	{
		// Soleil couché, l'atmosphère simulée vire au violet : son ozone retient trop de vert. L'heure bleue est bleue.
		Atmosphere->SetOtherAbsorptionScale(Ozone * FMath::Lerp(1.f, .60f, FMath::SmoothStep(-1.0, 4.0, -S.X)));
		Atmosphere->SetSkyLuminanceFactor(FMath::Lerp(FLinearColor::White, FLinearColor(.72f, .96f, 1.30f), Crepuscule));
	}
	if (Exposition)
	{
		Exposition->Settings.AutoExposureMinBrightness = FMath::Lerp(ExpositionMin, NuitMin, Sombre);
		Exposition->Settings.AutoExposureBias = FMath::Lerp(ExpositionBiais, -.4f, Sombre) - .35f * Crepuscule;
		// En plein jour, un appareil photo rend le blanc blanc ; le soir, il garde la chaleur du soleil
		Exposition->Settings.WhiteTemp = FMath::Lerp(6500.f, 5750.f, FMath::SmoothStep(8.0, 28.0, S.X));
		// À l'œil, les ombres du soir perdent leur couleur
		Exposition->Settings.ColorGain = FMath::Lerp(FVector4(1, 1, 1, 1), FVector4(.94, 1.01, 1.02, 1), double(Crepuscule));
		Exposition->Settings.ColorSaturation = FVector4(1, 1, 1, FMath::Lerp(Saturation, .85, double(Crepuscule)));
	}
	if (UMaterialParameterCollection* Reglages = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Tahiti/MPC_Tahiti.MPC_Tahiti")))
	{
		// Entre chien et loup, le ciel éclaire encore : les lampes, plus fortes que nature, ressortent comme à l'œil
		UKismetMaterialLibrary::SetScalarParameterValue(this, Reglages, TEXT("Nuit"), Nuit * (1.f + 11.f * Crepuscule));
	}
}
