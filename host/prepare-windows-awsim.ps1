# Clone the pinned source without silently upgrading or overwriting an existing checkout.
$ErrorActionPreference = 'Stop'
$driveguardRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $driveguardRoot
$sourcePath = Join-Path $driveguardRoot 'artifacts\AWSIM'
New-Item -ItemType Directory -Force -Path (Join-Path $driveguardRoot 'artifacts') | Out-Null
Write-Host 'Preparing AWSIM v2.0.1 for the selected Unity 6000.6.7f1 Windows build experiment.'
if (-not (Test-Path -LiteralPath $sourcePath)) {
    $previousSmudge = $env:GIT_LFS_SKIP_SMUDGE
    try {
        $env:GIT_LFS_SKIP_SMUDGE = '1'
        Write-Host 'COMMAND: git clone --depth 1 --branch v2.0.1 https://github.com/autowarefoundation/AWSIM.git artifacts\AWSIM'
        git clone --depth 1 --branch v2.0.1 https://github.com/autowarefoundation/AWSIM.git $sourcePath
        if ($LASTEXITCODE -ne 0) { throw 'AWSIM clone failed; inspect output before retrying.' }
    } finally {
        $env:GIT_LFS_SKIP_SMUDGE = $previousSmudge
    }
}
$headCommit = git -C $sourcePath rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw 'Source path is not a Git checkout.' }
$tagCommit = git -C $sourcePath rev-parse 'v2.0.1^{commit}'
if ($LASTEXITCODE -ne 0 -or $headCommit -ne $tagCommit) { throw 'Checkout does not match v2.0.1; refusing to change it automatically.' }
$projectVersion = Get-Content -LiteralPath (Join-Path $sourcePath 'ProjectSettings\ProjectVersion.txt') -Raw
if ($projectVersion -notmatch 'm_EditorVersion: (6000\.0\.34f1|6000\.6\.7f1)\s') { throw 'Unexpected Unity version in build checkout.' }
$manifest = [ordered]@{
    captured_at_utc = [DateTime]::UtcNow.ToString('o')
    repository = 'https://github.com/autowarefoundation/AWSIM.git'
    tag = 'v2.0.1'
    commit = $headCommit
    upstream_unity_editor = '6000.0.34f1'
    upstream_unity_revision = '5ab2d9ed9190'
    build_unity_editor = '6000.6.7f1'
    build_unity_revision = 'b22767f04f04'
    editor_upgrade_reason = 'User-selected installed Unity 6.6; compatibility not yet validated'
    target = 'Windows Standalone x86_64'
    assets = 'External Shinjuku Unity package required; source LFS inspection follows'
    build_status = 'not built'
}
$manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $driveguardRoot 'artifacts\windows-awsim-source.json') -Encoding UTF8
Write-Host "Pinned commit: $headCommit"
Write-Host $projectVersion
Write-Host 'COMMAND: git -C artifacts\AWSIM lfs ls-files'
git -C $sourcePath lfs ls-files
if ($LASTEXITCODE -ne 0) { throw 'Git LFS inspection failed.' }
Write-Host 'Source inspection ready. Large LFS assets may still need downloading before opening Unity.'
