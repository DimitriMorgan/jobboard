using UnrealBuildTool;

public class Tahiti3DTarget : TargetRules
{
	public Tahiti3DTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("Tahiti3D");
	}
}
