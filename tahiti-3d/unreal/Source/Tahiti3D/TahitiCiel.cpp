#include "TahitiCiel.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/PostProcessVolume.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"
#include "TahitiHabillage.h"

namespace
{
	constexpr double Longitude = -149.567, Latitude = -17.54, Jour21Juin = 172, Fuseau = -10;
	constexpr double Convergence = 0.774;		// degrés entre le nord du plan et le nord géographique, comme dans ciel.py
	constexpr float LuxLune = .8f;				// la vraie pleine lune en donne 0,25 : éclaircie pour que le relief se lise, sans faire un faux jour bleu
	constexpr float NuitMax = 3.f;				// EV100 d'une rue éclairée à 20 lux : au bout d'une rue sombre, une façade sous un projecteur peut brûler, pas éteindre le premier plan
	constexpr float NuitMin = -1.2f;			// EV100 : de haut, la ville éclairée ressort ; dans la rue, l'œil se règle plus haut tout seul
	constexpr float MargeEnVol = 1.3f;			// crans sous la carte grise : la forêt y prend la clarté médiane des photos libres, 0,06 à 0,08
	constexpr float BlancSoleil = 5450.f, BlancRue = 6350.f, BlancOmbre = 7200.f;		// kelvins. À l'ombre, bleu sur rouge du goudron : 0,87 sur les vues de rue, 1,42 ici sans ce réglage
	constexpr float MargeAuSol = 3.2f;			// sous un auvent ou dans une rue étroite, plus de trois crans sous le soleil : pas plus, sinon le trottoir ensoleillé brûle

	/** EV100 d'une carte grise posée au sol, au soleil et au ciel : 49 000 lux quand le soleil est à 30 degrés. */
	double CarteGrise(double HauteurDuSoleil)
	{
		const double S = FMath::Max(FMath::Sin(FMath::DegreesToRadians(HauteurDuSoleil)), 0.02);
		return FMath::Log2((100000 * FMath::Exp(-0.205 / S) * S + 15700 * (0.5 + S)) / UE_DOUBLE_PI);
	}

	/** Valeur à une heure donnée, le long d'une ligne brisée. */
	float Suivre(TConstArrayView<FVector2f> Ligne, double Heure)
	{
		for (int32 K = 1; K < Ligne.Num(); ++K)
		{
			if (Heure <= Ligne[K].X)
			{
				return FMath::Lerp(Ligne[K - 1].Y, Ligne[K].Y, (float(Heure) - Ligne[K - 1].X) / (Ligne[K].X - Ligne[K - 1].X));
			}
		}
		return Ligne.Last().Y;
	}

	// Part des fenêtres éclairées selon l'heure : déduit, aucun relevé. Une vitrine sur quatre ne s'éteint jamais (96_nuit.py)
	const FVector2f Foyers[] = {{0, .12f}, {1.5f, .05f}, {4.5f, .05f}, {6, .28f}, {7.5f, .10f}, {17, .15f}, {18.5f, .46f}, {20.5f, .55f}, {22, .38f}, {24, .12f}};
	const FVector2f Bureaux[] = {{0, .04f}, {5, .05f}, {7, .55f}, {17, .60f}, {18.5f, .30f}, {20.5f, .18f}, {23, .05f}, {24, .04f}};
	const FVector2f Vitrines[] = {{0, .28f}, {5.5f, .28f}, {7, .62f}, {19, .62f}, {20.5f, .46f}, {22, .28f}, {24, .28f}};

	/** Direction d'où vient l'astre, dans le repère de la scène : X est, Y sud, Z haut. */
	FVector Vers(const FVector2D& Astre)
	{
		const double A = FMath::DegreesToRadians(Astre.Y - Convergence), H = FMath::DegreesToRadians(Astre.X);
		return FVector(FMath::Sin(A) * FMath::Cos(H), -FMath::Cos(A) * FMath::Cos(H), FMath::Sin(H));
	}
}

ATahitiCiel::ATahitiCiel()
{
	for (int32 K = 0; K < Visees; ++K) { Vues[K] = Ciels[K] = -1; }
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
		Absorption = Atmosphere->OtherAbsorption;
	}
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		if (It->ActorHasTag(TEXT("Etoiles")))
		{
			Etoiles = *It;
		}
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
	const auto Poser = [](const TCHAR* Nom, bool bOui)
	{
		if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(Nom))
		{
			V->Set(bOui ? 1 : 0, ECVF_SetByCode);
		}
	};
	Poser(TEXT("r.SkyLight.RealTimeReflectionCapture.TimeSlice"), !bEntier);
	// Les sondes de Lumen retiennent les trois quarts de leur ancienne lumière à chaque passage : de midi à la nuit, le fond de la rue restait blanc dix secondes
	Poser(TEXT("r.LumenScene.Lighting.ForceLightingUpdate"), bEntier);
	Poser(TEXT("r.Lumen.RadianceCache.ForceFullUpdate"), bEntier);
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
		Exposition->Settings.AutoExposureMaxBrightness = Hauteur > 8. ? FMath::Min(15.5, CarteGrise(Hauteur) + FMath::Lerp(-.3, .6, EnVol)) : FMath::Lerp(15.5, double(NuitMax), FMath::SmoothStep(4.0, 9.0, -Hauteur));
		// Soleil haut, l'ombre n'est éclairée que par le ciel bleu. Un appareil photo la rend presque neutre : bleu sur rouge du goudron à l'ombre,
		// 0,8 à 1,1 sur les vues de rue, jusqu'à 1,7 ici. Vus de haut, forêt et lagon sont déjà justes.
		const double Part = FMath::SmoothStep(18.0, 40.0, Soleil(Actuelle).X) * (1. - EnVol);
		Exposition->Settings.ColorGainShadows = FMath::Lerp(FVector4(1, 1, 1, 1), FVector4(1.13, 1, .57, 1), Part);
		Exposition->Settings.ColorSaturationShadows = FVector4(1, 1, 1, 1. - .25 * Part);
	}
}

void ATahitiCiel::Elever(double Metres, float Secondes)
{
	EnVol = FMath::FInterpTo(EnVol, FMath::SmoothStep(8.0, 40.0, Metres), double(Secondes), 4.);		// du quai au fond du port, le sol tombe de quinze mètres d'un coup
	Doser();
}

void ATahitiCiel::Regarder(const FVector& Oeil, const FRotator& Regard, float Secondes)
{
	const FVector Astre = Vers(Soleil(Actuelle));
	if (Astre.Z > 0)
	{
		const FRotator Ligne(FMath::Clamp(Regard.Pitch, -40., 25.) - 22 + 12 * (Visee / 5), Regard.Yaw - 28 + 14 * (Visee % 5), 0);
		FHitResult Vu, Masque;
		const FCollisionQueryParams Reglages(SCENE_QUERY_STAT(TahitiOmbre), true, GetWorld()->GetFirstPlayerController()->GetPawn());
		Vues[Visee] = Ciels[Visee] = -1;
		if (GetWorld()->LineTraceSingleByChannel(Vu, Oeil, Oeil + Ligne.Vector() * 30000, ECC_Visibility, Reglages))
		{
			const FVector Pied = Vu.ImpactPoint + Vu.ImpactNormal * 5;
			Vues[Visee] = FVector::DotProduct(Vu.ImpactNormal, Astre) <= 0 || ATahitiHabillage::SousFeuillage(Pied, Astre)
				|| GetWorld()->LineTraceSingleByChannel(Masque, Pied, Pied + Astre * 40000, ECC_Visibility, Reglages);
			if (Vues[Visee] > 0)
			{
				// Entre deux immeubles, l'ombre reçoit la lumière des murs plus que le bleu du ciel : elle n'est pas à réchauffer. Un rayon à 40° par point, tout autour.
				Ciels[Visee] = !GetWorld()->LineTraceSingleByChannel(Masque, Pied, Pied + FRotator(40, Visee * 137.5, 0).Vector() * 6000, ECC_Visibility, Reglages);
			}
		}
		Visee = (Visee + 1) % Visees;
	}
	float Somme = 0, Ouvert = 0;
	int32 Nombre = 0, Couverts = 0;
	for (int32 K = 0; K < Visees; ++K)
	{
		Somme += FMath::Max(Vues[K], 0.f);
		Nombre += Vues[K] >= 0;
		Ouvert += FMath::Max(Ciels[K], 0.f);
		Couverts += Ciels[K] >= 0;
	}
	if (Couverts > 3)
	{
		SousLeCiel = FMath::FInterpTo(SousLeCiel, Ouvert / Couverts, Secondes, 2.f);
	}
	ALOmbre = FMath::FInterpTo(ALOmbre, Nombre ? Somme / Nombre : 0.f, Secondes, 2.f);
	Blanchir();
}

void ATahitiCiel::Blanchir()
{
	if (Exposition)
	{
		// Un appareil photo rend le blanc blanc tant que le soleil est haut, encore à 16 h 30 sur les vues de rue ; au couchant, il garde sa chaleur
		const float Part = FMath::SmoothStep(.6f, 1.f, ALOmbre) * float(1 - EnVol);
		Exposition->Settings.WhiteTemp = FMath::Lerp(6500.f, FMath::Lerp(BlancSoleil, FMath::Lerp(BlancRue, BlancOmbre, FMath::SmoothStep(.3f, .9f, SousLeCiel)), Part), float(FMath::SmoothStep(3.0, 16.0, Soleil(Actuelle).X)));
	}
}

void ATahitiCiel::Regler(double Nouvelle)
{
	Actuelle = FMath::Clamp(Nouvelle, 0.0, 24.0);
	const FVector2D S = Soleil(Actuelle);
	const FVector Direction = Vers(S);
	const float Nuit = FMath::SmoothStep(-3.0, 4.0, -S.X);		// les lampes s'allument autour du coucher
	const float Sombre = FMath::SmoothStep(-6.0, 7.0, -S.X);	// l'œil s'habitue plus lentement
	const float Crepuscule = FMath::SmoothStep(0.5, 3.5, -S.X) * (1.f - FMath::SmoothStep(9.0, 15.0, -S.X));
	const float Entre = FMath::SmoothStep(0.5, 2.5, -S.X) * (1.f - FMath::SmoothStep(4.0, 9.0, -S.X));		// au plus fort juste après le coucher
	if (Jour)
	{
		Jour->SetWorldRotation((-Direction).Rotation());
		// Couché, il colore encore le ciel mais n'éclaire plus les murs par en dessous
		Jour->SetLightingChannels(S.X > -.6, false, false);
		Jour->SetCastShadows(S.X > -.6);
	}
	Lune->SetWorldRotation(Direction.Rotation());
	Lune->SetIntensity(LuxLune * FMath::SmoothStep(5.0, 11.0, -S.X));
	Lune->SetVisibility(S.X < -5);
	if (Etoiles)
	{
		Etoiles->SetActorHiddenInGame(S.X > -7);
	}
	if (Atmosphere)
	{
		// Soleil couché, l'atmosphère simulée vire au violet : son ozone est réglé pour trois raies, où il retient le vert et laisse passer le rouge. Sur toute la
		// largeur du rouge (bande de Chappuis), le vrai en retient autant : c'est lui qui fait l'heure bleue.
		const float Couche = FMath::SmoothStep(-1.0, 4.0, -S.X);
		Atmosphere->SetOtherAbsorption(FMath::Lerp(Absorption, FLinearColor(Absorption.G * 1.05f, Absorption.G, Absorption.B), Couche));
		Atmosphere->SetOtherAbsorptionScale(Ozone * FMath::Lerp(1.f, .80f, Couche));
	}
	Doser();
	CielEntier(true);
	GetWorldTimerManager().SetTimer(Repos, this, &ATahitiCiel::Reposer, 1.5f, false);
	if (Exposition)
	{
		Exposition->Settings.AutoExposureBias = FMath::Lerp(ExpositionBiais, -.7f, Sombre) - .2f * Crepuscule - .6f * Entre;		// une rue de nuit reste une rue de nuit
		// La nuit, le noir reste noir entre deux lampadaires
		Exposition->Settings.LocalExposureShadowContrastScale = FMath::Lerp(Ombres, 1.f, Sombre);
		// L'œil s'habitue d'un cran par seconde : de midi à la nuit, dix secondes de noir. Quand l'heure change, l'image suit aussitôt.
		Adapter(60, 60);
		Blanchir();
		// À l'œil, les ombres du soir perdent leur couleur
		Exposition->Settings.ColorGain = FMath::Lerp(FVector4(1, 1, 1, 1), FVector4(.94, 1.01, 1.02, 1), double(Crepuscule));
		Exposition->Settings.ColorSaturation = FVector4(1, 1, 1, FMath::Lerp(Saturation, .95, double(Crepuscule)));
	}
	if (UMaterialParameterCollection* Reglages = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Tahiti/MPC_Tahiti.MPC_Tahiti")))
	{
		// Entre chien et loup, le ciel éclaire encore : les lampes, plus fortes que nature, ressortent comme à l'œil
		Lampes = Nuit * (1.f + 7.f * Entre);
		UKismetMaterialLibrary::SetScalarParameterValue(this, Reglages, TEXT("Nuit"), Lampes);
		UKismetMaterialLibrary::SetScalarParameterValue(this, Reglages, TEXT("Foyers"), Suivre(Foyers, Actuelle));
		UKismetMaterialLibrary::SetScalarParameterValue(this, Reglages, TEXT("Bureaux"), Suivre(Bureaux, Actuelle));
		UKismetMaterialLibrary::SetScalarParameterValue(this, Reglages, TEXT("Vitrines"), Suivre(Vitrines, Actuelle));
	}
}
