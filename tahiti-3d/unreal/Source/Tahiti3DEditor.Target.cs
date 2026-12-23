using UnrealBuildTool;

public class Tahiti3DEditorTarget : TargetRules
{
	public Tahiti3DEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("Tahiti3D");
	}
}
