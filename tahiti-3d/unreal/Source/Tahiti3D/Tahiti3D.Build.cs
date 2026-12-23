using UnrealBuildTool;

public class Tahiti3D : ModuleRules
{
	public Tahiti3D(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "InputCore" });
		PrivateDependencyModuleNames.AddRange(new[] { "Json", "RenderCore", "RHI", "Slate", "SlateCore" });
	}
}
