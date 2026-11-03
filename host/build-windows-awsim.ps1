param(
    [string]$EditorPath = 'C:\Program Files\Unity\Hub\Editor\6000.6.7f1\Editor\Unity.exe'
)
$ErrorActionPreference = 'Stop'
$driveguardRoot = Split-Path -Parent $PSScriptRoot
$projectPath = Join-Path $driveguardRoot 'artifacts\AWSIM'
$mapPath = Join-Path $driveguardRoot 'artifacts\windows-assets\Shinjuku.unitypackage'
$expectedCommit = '9e55528131a1df8de703d997518251491cb4adf6'
if (-not (Test-Path -LiteralPath $EditorPath)) { throw 'Install/activate Unity 6000.6.7f1 in Hub first, or pass -EditorPath.' }
$editorVersion = (Get-Item -LiteralPath $EditorPath).VersionInfo.ProductVersion
if ($editorVersion -notmatch '^6000\.6\.7f1(?:\b|_)') { throw "Expected selected Editor 6000.6.7f1; found: $editorVersion" }
$commit = git -C $projectPath rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $commit -ne $expectedCommit) { throw 'AWSIM source must match the verified v2.0.1 commit.' }
if (-not (Test-Path -LiteralPath $mapPath)) { throw 'Run host/fetch-windows-awsim-assets.ps1 first.' }
if ((Get-FileHash -LiteralPath $mapPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne 'fa1be2383899505ccfb4f966e10ce391b0f6ff122fa2cc13ded33874e7d359c9') {
    throw 'Map package checksum failed.'
}
$lockPath = Join-Path $projectPath 'Temp\UnityLockfile'
if (Test-Path -LiteralPath $lockPath) {
    $activeEditors = Get-Process -Name Unity -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*\Editor\Unity.exe' }
    if ($activeEditors) { throw 'An Editor is running; close this project before retrying.' }
    try { $lockProbe = [System.IO.File]::Open($lockPath, 'Open', 'ReadWrite', 'None') }
    catch { throw 'Unity project lock is in use; do not start a second Editor.' }
    $lockProbe.Dispose()
    Write-Host "Removing unlocked stale lock after failed Editor exit: $lockPath"
    Remove-Item -LiteralPath $lockPath
}
$patchPath = Join-Path $driveguardRoot 'host\unity-patches\0001-unity66-entity-id.patch'
git -C $projectPath apply --reverse --check $patchPath 2>$null
if ($LASTEXITCODE -ne 0) {
    git -C $projectPath apply --check $patchPath
    if ($LASTEXITCODE -ne 0) { throw 'Unity compatibility patch does not match this checkout.' }
    git -C $projectPath apply $patchPath
    if ($LASTEXITCODE -ne 0) { throw 'Unity compatibility patch failed.' }
}
$helperDirectory = Join-Path $projectPath 'Assets\DriveGuardEditor\Editor'
New-Item -ItemType Directory -Force -Path $helperDirectory | Out-Null
Copy-Item -LiteralPath (Join-Path $driveguardRoot 'scripts\unity\DriveGuardWindowsBuild.cs') -Destination $helperDirectory
$stamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
$logDirectory = Join-Path $driveguardRoot "artifacts\phase1\windows-build-$stamp"
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
$attempt = [ordered]@{ source_commit = $commit; editor_version = $editorVersion; upstream_editor_version = '6000.0.34f1'; status = 'starting'; project_path = $projectPath }
$attempt | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logDirectory 'attempt.json') -Encoding UTF8
$outputPath = Join-Path $driveguardRoot "artifacts\windows-player\$stamp\AWSIM.exe"
$previousMap = $env:DRIVEGUARD_MAP_PACKAGE
$previousOutput = $env:DRIVEGUARD_WINDOWS_OUTPUT
try {
    $env:DRIVEGUARD_MAP_PACKAGE = $mapPath
    $env:DRIVEGUARD_WINDOWS_OUTPUT = $outputPath
    foreach ($step in @('ImportMap', 'Configure', 'Build')) {
        $attempt.status = $step.ToLowerInvariant()
        $attempt | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logDirectory 'attempt.json') -Encoding UTF8
        $logPath = Join-Path $logDirectory "$step.log"
        $editorArguments = @('-batchmode', '-quit', '-buildTarget', 'Win64', '-projectPath', $projectPath)
        if ($step -eq 'ImportMap') {
            $editorArguments += @('-importPackage', $mapPath)
        } else {
            $editorArguments += @('-executeMethod', "DriveGuardWindowsBuild.$step")
        }
        $editorArguments += @('-logFile', $logPath)
        Write-Host "COMMAND: & '$EditorPath' $($editorArguments -join ' ')"
        Write-Host "Live log (another terminal): Get-Content '$logPath' -Tail 30 -Wait"
        # Stream Unity's file log into this terminal while the GUI-subsystem process runs.
        $quotedArguments = $editorArguments | ForEach-Object { '"' + $_ + '"' }
        $process = Start-Process -FilePath $EditorPath -ArgumentList $quotedArguments -WindowStyle Hidden -PassThru
        $null = $process.Handle
        $reader = $null
        try {
            while (-not $process.HasExited) {
                if (-not $reader -and (Test-Path -LiteralPath $logPath)) {
                    $stream = [System.IO.File]::Open($logPath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
                    $reader = New-Object System.IO.StreamReader($stream)
                }
                if ($reader) { while (-not $reader.EndOfStream) { Write-Host $reader.ReadLine() } }
                Start-Sleep -Milliseconds 500
                $process.Refresh()
            }
            if ($reader) { while (-not $reader.EndOfStream) { Write-Host $reader.ReadLine() } }
            $process.WaitForExit()
        } finally {
            if ($reader) { $reader.Dispose() }
        }
        if ($process.ExitCode -ne 0) { throw "Unity $step failed, exit $($process.ExitCode). Read $logPath" }
        if ($step -eq 'ImportMap') {
            $mapMaterial = Join-Path $projectPath 'Assets\Awsim\Externals\Shinjuku\Models\SJK01_P03\MatSJK01_P03\StreetLightF01_Head01_Light01_MT1.mat'
            if (-not (Test-Path -LiteralPath $mapMaterial)) { throw "Map import exited without producing required assets. Read $logPath" }
        }
    }
    if (-not (Test-Path -LiteralPath $outputPath)) { throw 'No Windows executable produced.' }
    $manifest = [ordered]@{
        source_commit = $commit; editor_version = $editorVersion; render_pipeline = 'URP'
        upstream_editor_version = '6000.0.34f1'
        editor_upgrade_reason = 'User selected installed Unity 6.6; source-project upgrade experiment; compatibility requires validation'
        scene = 'Assets/Awsim/Scenes/AutowareSimulationURPDemo.unity'; scripting_backend = 'Mono'
        executable = $outputPath; executable_sha256 = (Get-FileHash -LiteralPath $outputPath -Algorithm SHA256).Hash
        map_sha256 = (Get-FileHash -LiteralPath $mapPath -Algorithm SHA256).Hash
        helper_sha256 = (Get-FileHash -LiteralPath (Join-Path $helperDirectory 'DriveGuardWindowsBuild.cs') -Algorithm SHA256).Hash
        runtime_status = 'not validated'
    }
    $manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logDirectory 'build-manifest.json') -Encoding UTF8
    git -C $projectPath -c core.safecrlf=false diff -- ProjectSettings | Set-Content -LiteralPath (Join-Path $logDirectory 'project-settings.diff') -Encoding UTF8
    Write-Host "Build complete: $outputPath. ROS/DDS and runtime validation remain separate."
    $attempt.status = 'built'
} catch {
    $attempt.status = 'failed'
    $attempt.error = $_.Exception.Message
    throw
} finally {
    $attempt | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logDirectory 'attempt.json') -Encoding UTF8
    git -C $projectPath -c core.safecrlf=false diff --binary -- ProjectSettings Packages Assets | Set-Content -LiteralPath (Join-Path $logDirectory 'migration.diff') -Encoding UTF8
    foreach ($packageFile in @('manifest.json', 'packages-lock.json')) {
        $packageSource = Join-Path $projectPath "Packages\$packageFile"
        if (Test-Path -LiteralPath $packageSource) { Copy-Item -LiteralPath $packageSource -Destination $logDirectory }
    }
    Copy-Item -LiteralPath (Join-Path $helperDirectory 'DriveGuardWindowsBuild.cs') -Destination $logDirectory
    $env:DRIVEGUARD_MAP_PACKAGE = $previousMap
    $env:DRIVEGUARD_WINDOWS_OUTPUT = $previousOutput
}
