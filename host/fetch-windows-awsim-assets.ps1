$ErrorActionPreference = 'Stop'
$driveguardRoot = Split-Path -Parent $PSScriptRoot
$assetDirectory = Join-Path $driveguardRoot 'artifacts\windows-assets'
New-Item -ItemType Directory -Force -Path $assetDirectory | Out-Null
$assetPath = Join-Path $assetDirectory 'Shinjuku.unitypackage'
$partialPath = "$assetPath.download"
$expectedHash = 'fa1be2383899505ccfb4f966e10ce391b0f6ff122fa2cc13ded33874e7d359c9'
if (-not (Test-Path -LiteralPath $assetPath)) {
    Write-Host 'Downloading official Shinjuku v2.0.0 Unity package (1.47 GB), with resumable progress.'
    Write-Host 'COMMAND: curl.exe --fail --location --retry 3 --continue-at - --output <artifact> <official-release-url>'
    curl.exe --fail --location --retry 3 --continue-at - --output $partialPath 'https://github.com/autowarefoundation/AWSIM/releases/download/v2.0.0/Shinjuku.unitypackage'
    if ($LASTEXITCODE -ne 0) { throw 'Download failed; rerun to resume the partial download.' }
    $actualHash = (Get-FileHash -LiteralPath $partialPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -ne $expectedHash) { throw "Checksum mismatch: $actualHash; do not import." }
    Move-Item -LiteralPath $partialPath -Destination $assetPath
}
$actualHash = (Get-FileHash -LiteralPath $assetPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualHash -ne $expectedHash) { throw 'Existing map package checksum does not match the official release.' }
Write-Host "Verified SHA-256: $actualHash"
Write-Host "Map package ready: $assetPath"
