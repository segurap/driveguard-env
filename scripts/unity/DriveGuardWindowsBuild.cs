// DriveGuard-owned Editor helper, copied only into the ignored AWSIM build checkout.
using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;
using UnityEngine.Rendering;

public static class DriveGuardWindowsBuild
{
    private const string Scene = "Assets/Awsim/Scenes/AutowareSimulationURPDemo.unity";
    private const string MapMaterial = "Assets/Awsim/Externals/Shinjuku/Models/SJK01_P03/MatSJK01_P03/StreetLightF01_Head01_Light01_MT1.mat";

    private static void RequireMapImported()
    {
        if (AssetDatabase.LoadAssetAtPath<Material>(MapMaterial) == null)
            throw new BuildFailedException("Shinjuku map is missing or not imported. Run the ImportMap stage first.");
    }

    // Use a separate Unity invocation for configuration, allowing define changes to recompile.
    public static void Configure()
    {
        RequireMapImported();
        var pipeline = AssetDatabase.LoadAssetAtPath<RenderPipelineAsset>(
            "Assets/Awsim/Graphics/URP/DefaultUrpAsset.asset");
        if (pipeline == null) throw new BuildFailedException("Pinned URP asset missing.");
        GraphicsSettings.defaultRenderPipeline = pipeline;
        var current = QualitySettings.GetQualityLevel();
        for (var index = 0; index < QualitySettings.names.Length; index++)
        {
            QualitySettings.SetQualityLevel(index, false);
            QualitySettings.renderPipeline = pipeline;
        }
        QualitySettings.SetQualityLevel(current, false);
        var defines = PlayerSettings.GetScriptingDefineSymbols(NamedBuildTarget.Standalone)
            .Split(';').Where(value => value != "HDRP" && value != "URP" && value != "DRIVEGUARD_TRUTH_EXPORTER" && value.Length > 0)
            .Concat(new[] { "URP" });
        PlayerSettings.SetScriptingDefineSymbols(NamedBuildTarget.Standalone, string.Join(";", defines));
        PlayerSettings.SetScriptingBackend(NamedBuildTarget.Standalone, ScriptingImplementation.Mono2x);
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(Scene, true) };
        AssetDatabase.SaveAssets();
        Debug.Log("DriveGuard: Shinjuku imported; URP Windows configuration saved. Restart Unity before building.");
    }

    public static void Build()
    {
        RequireMapImported();
        var output = Environment.GetEnvironmentVariable("DRIVEGUARD_WINDOWS_OUTPUT");
        if (string.IsNullOrEmpty(output)) throw new BuildFailedException("Output path missing.");
        if (!PlayerSettings.GetScriptingDefineSymbols(NamedBuildTarget.Standalone).Split(';').Contains("URP"))
            throw new BuildFailedException("Run configuration in a separate Unity invocation first.");
        if (!File.Exists(Scene)) throw new BuildFailedException("URP demo scene missing.");
        Directory.CreateDirectory(Path.GetDirectoryName(output));
        Debug.Log("DriveGuard: building URP Windows player: " + output);
        var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
        {
            scenes = new[] { Scene },
            locationPathName = output,
            target = BuildTarget.StandaloneWindows64,
            options = BuildOptions.None
        });
        if (report.summary.result != BuildResult.Succeeded)
            throw new BuildFailedException("Windows build failed: " + report.summary.result);
        Debug.Log("DriveGuard: Windows player built: " + output);
    }

    public static void ConfigureTruth()
    {
        Configure();
        var defines = PlayerSettings.GetScriptingDefineSymbols(NamedBuildTarget.Standalone);
        PlayerSettings.SetScriptingDefineSymbols(NamedBuildTarget.Standalone, defines + ";DRIVEGUARD_TRUTH_EXPORTER");
        AssetDatabase.SaveAssets();
        Debug.Log("DriveGuard: experimental truth exporter enabled for separate player");
    }

    public static void BuildTruth()
    {
        if (!PlayerSettings.GetScriptingDefineSymbols(NamedBuildTarget.Standalone).Split(';').Contains("DRIVEGUARD_TRUTH_EXPORTER"))
            throw new BuildFailedException("ConfigureTruth must run before building the truth player");
        Build();
    }
}
