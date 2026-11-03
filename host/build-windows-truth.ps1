param([string]$EditorPath = 'C:\Program Files\Unity\Hub\Editor\6000.6.7f1\Editor\Unity.exe', [switch]$ResumeConfigured)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$project = Join-Path $root 'artifacts\AWSIM'
if (-not (Test-Path -LiteralPath $EditorPath)) { throw 'Selected Unity Editor missing' }
if ((Get-Item -LiteralPath $EditorPath).VersionInfo.ProductVersion -notmatch '^6000\.6\.7f1(?:\b|_)') { throw 'Wrong Editor version' }
if ((git -C $project rev-parse HEAD) -ne '9e55528131a1df8de703d997518251491cb4adf6') { throw 'Unexpected source pin' }
$activeEditors = Get-Process -Name Unity -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*\Editor\Unity.exe' }
if ($activeEditors) { throw 'Close the Unity Editor before this build' }
$stamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
$directory = Join-Path $root "artifacts\phase1\windows-truth-build-$stamp"
$output = Join-Path $root "artifacts\windows-truth-player\$stamp\AWSIM.exe"
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$editorTarget = Join-Path $project 'Assets\DriveGuardEditor\Editor'
$runtimeTarget = Join-Path $project 'Assets\DriveGuardRuntime'
New-Item -ItemType Directory -Force -Path $editorTarget,$runtimeTarget | Out-Null
Copy-Item -LiteralPath (Join-Path $root 'scripts\unity\DriveGuardWindowsBuild.cs') -Destination $editorTarget
Copy-Item -LiteralPath (Join-Path $root 'scripts\unity\DriveGuardTruthExporter.cs') -Destination $runtimeTarget
$previous = $env:DRIVEGUARD_WINDOWS_OUTPUT
try {
    $env:DRIVEGUARD_WINDOWS_OUTPUT = $output
    $steps = if ($ResumeConfigured) { @('BuildTruth') } else { @('ConfigureTruth','BuildTruth') }
    foreach ($step in $steps) {
        $log = Join-Path $directory "$step.log"
        $arguments = @('-batchmode','-quit','-buildTarget','Win64','-projectPath',$project,
            '-executeMethod',"DriveGuardWindowsBuild.$step",'-logFile',$log)
        $quoted = $arguments | ForEach-Object { '"' + $_ + '"' }
        Write-Host "TRUTH BUILD: $step; live log $log"
        $process = Start-Process -FilePath $EditorPath -ArgumentList $quoted -WindowStyle Hidden -PassThru
        $null = $process.Handle
        $reader = $null
        try {
            while (-not $process.HasExited) {
                if (-not $reader -and (Test-Path -LiteralPath $log)) {
                    $stream = [IO.File]::Open($log,'Open','Read','ReadWrite')
                    $reader = [IO.StreamReader]::new($stream)
                }
                if ($reader) { while (-not $reader.EndOfStream) { Write-Host $reader.ReadLine() } }
                Start-Sleep -Milliseconds 500
                $process.Refresh()
            }
            $process.WaitForExit()
            if ($reader) { while (-not $reader.EndOfStream) { Write-Host $reader.ReadLine() } }
            if ($process.ExitCode -ne 0) { throw "Unity $step failed: $($process.ExitCode)" }
        } finally { if ($reader) { $reader.Dispose() } }
    }
    if (-not (Test-Path -LiteralPath $output)) { throw 'No truth player produced' }
    $managedPath = Join-Path (Split-Path -Parent $output) 'AWSIM_Data\Managed'
    $assemblies = @(Get-ChildItem -LiteralPath $managedPath -Filter '*.dll' | ForEach-Object {
        [ordered]@{path=('AWSIM_Data/Managed/' + $_.Name);sha256=(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash}
    })
    if (-not ($assemblies | Where-Object { $_.path -eq 'AWSIM_Data/Managed/Assembly-CSharp.dll' })) { throw 'Runtime assembly missing' }
    $manifest = [ordered]@{source_commit='9e55528131a1df8de703d997518251491cb4adf6';
        editor_version=(Get-Item -LiteralPath $EditorPath).VersionInfo.ProductVersion;
        executable=$output;executable_sha256=(Get-FileHash -LiteralPath $output -Algorithm SHA256).Hash;
        experimental_truth_exporter=$true;truth_schema_version=1;runtime_status='not validated';managed_assemblies=$assemblies;
        exporter_sha256=(Get-FileHash -LiteralPath (Join-Path $runtimeTarget 'DriveGuardTruthExporter.cs') -Algorithm SHA256).Hash}
    $manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $directory 'build-manifest.json') -Encoding UTF8
    Write-Host "TRUTH BUILD COMPLETE: $directory"
} finally {
    $env:DRIVEGUARD_WINDOWS_OUTPUT = $previous
    Copy-Item -LiteralPath (Join-Path $root 'scripts\unity\DriveGuardTruthExporter.cs') -Destination $directory
    Copy-Item -LiteralPath (Join-Path $root 'scripts\unity\DriveGuardWindowsBuild.cs') -Destination $directory
}
