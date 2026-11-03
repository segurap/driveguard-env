param(
    [Parameter(Mandatory = $true)][string]$BuildManifest,
    [ValidateRange(30, 300)][int]$DurationSeconds = 60
)
$ErrorActionPreference = 'Stop'
$driveguardRoot = Split-Path -Parent $PSScriptRoot
$manifestPath = (Resolve-Path -LiteralPath $BuildManifest).Path
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if (-not $manifest.executable -or -not (Test-Path -LiteralPath $manifest.executable)) {
    throw 'Build manifest must identify an existing Windows player.'
}
if ((Get-FileHash -LiteralPath $manifest.executable -Algorithm SHA256).Hash -ne $manifest.executable_sha256) {
    throw 'Executable checksum does not match the build manifest.'
}
$activePlayers = Get-Process -Name AWSIM -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $manifest.executable }
if ($activePlayers) { throw 'This player is already running; close it before the startup check.' }
$stamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
$logDirectory = Join-Path $driveguardRoot "artifacts\phase1\windows-runtime-$stamp"
New-Item -ItemType Directory -Path $logDirectory | Out-Null
Copy-Item -LiteralPath $manifestPath -Destination (Join-Path $logDirectory 'build-manifest.json')
$logPath = Join-Path $logDirectory 'Player.log'
$previousDomain = $env:ROS_DOMAIN_ID
$previousLocal = $env:ROS_LOCALHOST_ONLY
$previousRmw = $env:RMW_IMPLEMENTATION
$process = $null
$reader = $null
$report = [ordered]@{
    status = 'starting'; started_utc = [DateTime]::UtcNow.ToString('o')
    executable = $manifest.executable; executable_sha256 = $manifest.executable_sha256
    duration_seconds = $DurationSeconds; ros_domain_id = 42; ros_localhost_only = $true
    requested_rmw = 'rmw_cyclonedds_cpp'; log = $logPath
    scope = 'Bounded startup only; cross-host DDS, sensor delivery, driving and A/B remain unvalidated'
}
try {
    $env:ROS_DOMAIN_ID = '42'
    $env:ROS_LOCALHOST_ONLY = '1'
    $env:RMW_IMPLEMENTATION = 'rmw_cyclonedds_cpp'
    $arguments = @('-batchmode', '-screen-width', '1280', '-screen-height', '720', '-logFile', $logPath)
    Write-Host 'STARTUP CHECK: ROS_DOMAIN_ID=42 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp'
    Write-Host "COMMAND: & '$($manifest.executable)' $($arguments -join ' ')"
    $quotedArguments = $arguments | ForEach-Object { '"' + $_ + '"' }
    $process = Start-Process -FilePath $manifest.executable -ArgumentList $quotedArguments -WindowStyle Hidden -PassThru
    $null = $process.Handle
    $report.process_id = $process.Id
    $report.status = 'running'
    $report | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logDirectory 'runtime.json') -Encoding UTF8
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt $DurationSeconds -and -not $process.HasExited) {
        if (-not $reader -and (Test-Path -LiteralPath $logPath)) {
            $stream = [System.IO.File]::Open($logPath, 'Open', 'Read', 'ReadWrite')
            $reader = New-Object System.IO.StreamReader($stream)
        }
        if ($reader) { while (-not $reader.EndOfStream) { Write-Host $reader.ReadLine() } }
        Start-Sleep -Milliseconds 500
        $process.Refresh()
    }
    if ($reader) { $reader.Dispose(); $reader = $null }
    $logText = if (Test-Path -LiteralPath $logPath) { Get-Content -LiteralPath $logPath -Raw } else { '' }
    $report.observed_gpu = $logText -match 'Renderer:\s+NVIDIA'
    $report.observed_rgl = $logText -match 'RGL Version:'
    $report.observed_ros_cyclone = $logText -match 'ROS2 version: humble\. Build type: standalone\. RMW: rmw_cyclonedds_cpp'
    $report.fatal_log_match = $logText -match '(?im)Exception:|DllNotFoundException|EntryPointNotFoundException|OutOfMemoryException|Crash!!!|CUDA.*error|RGL.*error'
    $report.exited_early = $process.HasExited
    $report.status = if (-not $report.exited_early -and $report.observed_gpu -and $report.observed_rgl -and $report.observed_ros_cyclone -and -not $report.fatal_log_match) { 'startup_passed' } else { 'startup_failed_or_incomplete' }
} catch {
    $report.status = 'failed'
    $report.error = $_.Exception.Message
    throw
} finally {
    if ($reader) { $reader.Dispose() }
    if ($process -and -not $process.HasExited) { $process.Kill(); $process.WaitForExit(); $report.stopped_after_check = $true }
    $report.finished_utc = [DateTime]::UtcNow.ToString('o')
    $report | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logDirectory 'runtime.json') -Encoding UTF8
    $env:ROS_DOMAIN_ID = $previousDomain
    $env:ROS_LOCALHOST_ONLY = $previousLocal
    $env:RMW_IMPLEMENTATION = $previousRmw
    Write-Host "Startup evidence: $logDirectory"
}
if ($report.status -ne 'startup_passed') { throw "Startup check: $($report.status). Read $logPath" }
Write-Host 'Startup check passed; player stopped. Cross-host DDS and driving are separate gates.'
