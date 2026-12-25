#include "TahitiCiel.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/PostProcessVolume.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"

namespace
{
	constexpr double Longitude = -149.567, Latitude = -17.54, Jour21Juin = 172, Fuseau = -10;
	constexpr double Convergence = 0.774;		// degrés entre le nord du plan et le nord géographique, comme dans ciel.py
	constexpr float LuxLune = 1.5f;				// la vraie pleine lune en donne 0,25 : éclaircie pour que le relief se lise
	constexpr float NuitMin = -0.4f;			// EV100 : de haut, la ville éclairée ressort ; dans la rue, l'œil se règle plus haut tout seul
	constexpr float MargeEnVol = 1.3f;			// crans sous la carte grise : la forêt y prend la clarté médiane des photos libres, 0,06 à 0,08
	constexpr float MargeAuSol = 2.5f;			// l'ombre d'une rue est deux crans et demi sous le soleil : pas plus, sinon le trottoir ensoleillé brûle

	/** EV100 d'une carte grise posée au sol, au soleil et au ciel : 49 000 lux quand le soleil est à 30 degrés. */
	double CarteGrise(double HauteurDuSoleil)
	{
		const double S = FMath::Max(FMath::Sin(FMath::DegreesToRadians(HauteurDuSoleil)), 0.02);
		return FMath::Log2((100000 * FMath::Exp(-0.205 / S) * S + 15700 * (0.5 + S)) / UE_DOUBLE_PI);
	}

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
		Ombres = It->Settings.LocalExposureShadowContrastScale;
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

void ATahitiCiel::Adapter(float Montee, float Descente)
{
	Exposition->Settings.bOverride_AutoExposureSpeedUp = Exposition->Settings.bOverride_AutoExposureSpeedDown = true;
	Exposition->Settings.AutoExposureSpeedUp = Montee;
	Exposition->Settings.AutoExposureSpeedDown = Descente;
}

void ATahitiCiel::CielEntier(bool bEntier)
{
	if (IConsoleVariable* Morceaux = IConsoleManager::Get().FindConsoleVariable(TEXT("r.SkyLight.RealTimeReflectionCapture.TimeSlice")))
	{
		Morceaux->Set(bEntier ? 0 : 1, ECVF_SetByCode);
	}
}

void ATahitiCiel::Reposer()
{
	CielEntier(false);
	if (Exposition)
	{
		Adapter(3, 1);
	}
}

/** Vu d'en haut, rien d'étendu n'est à l'ombre : une image sombre est sombre par nature, une forêt surtout. Sans ce plancher, l'exposition automatique
 *  la remonte de deux crans et demi et la fait pâlir. Dans la rue, l'ombre est vraie : l'œil s'y habitue, mais pas au point de brûler le trottoir d'en face. */
float ATahitiCiel::Plancher() const
{
	const double Hauteur = Soleil(Actuelle).X;
	const double EnPleinJour = FMath::Max(double(ExpositionMin), CarteGrise(Hauteur) - FMath::Lerp(MargeAuSol, MargeEnVol, EnVol));
	return float(FMath::Lerp(EnPleinJour, double(NuitMin), FMath::SmoothStep(-6.0, 7.0, -Hauteur)));
}

void ATahitiCiel::Doser()
{
	if (Exposition)
	{
		Exposition->Settings.AutoExposureMinBrightness = Plancher();
		// Un fourgon blanc au premier plan ne doit pas plonger la rue dans le noir : de jour, jamais plus fermé que pour une rue au soleil
		const double Hauteur = Soleil(Actuelle).X;
		Exposition->Settings.AutoExposureMaxBrightness = Hauteur > 8. ? FMath::Min(15.5, CarteGrise(Hauteur) + FMath::Lerp(-.3, .6, EnVol)) : 15.5;
		// Soleil haut, l'ombre n'est éclairée que par le ciel bleu. Un appareil photo la rend presque neutre : bleu sur rouge du goudron à l'ombre,
		// 0,8 à 1,1 sur les vues de rue, jusqu'à 1,7 ici. Vus de haut, forêt et lagon sont déjà justes.
		const double Part = FMath::SmoothStep(18.0, 40.0, Soleil(Actuelle).X) * (1. - EnVol);
		Exposition->Settings.ColorGainShadows = FMath::Lerp(FVector4(1, 1, 1, 1), FVector4(1.13, 1, .57, 1), Part);
		Exposition->Settings.ColorSaturationShadows = FVector4(1, 1, 1, 1. - .25 * Part);
	}
}

void ATahitiCiel::Elever(double Metres)
{
	EnVol = FMath::SmoothStep(8.0, 40.0, Metres);
	Doser();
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
	Doser();
	CielEntier(true);
	GetWorldTimerManager().SetTimer(Repos, this, &ATahitiCiel::Reposer, 1.5f, false);
	if (Exposition)
	{
		Exposition->Settings.AutoExposureBias = FMath::Lerp(ExpositionBiais, -.4f, Sombre) - .35f * Crepuscule;
		// La nuit, le noir reste noir entre deux lampadaires
		Exposition->Settings.LocalExposureShadowContrastScale = FMath::Lerp(Ombres, 1.f, Sombre);
		// L'œil s'habitue d'un cran par seconde : de midi à la nuit, dix secondes de noir. Quand l'heure change, l'image suit aussitôt.
		Adapter(60, 60);
		// Un appareil photo rend le blanc blanc tant que le soleil est haut, encore à 16 h 30 sur les vues de rue ; au couchant, il garde sa chaleur
		Exposition->Settings.WhiteTemp = FMath::Lerp(6500.f, 5450.f, FMath::SmoothStep(3.0, 16.0, S.X));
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
