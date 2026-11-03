# Run visibly. -Restart explicitly authorizes interruption of WSL sessions/containers.
param([switch]$Restart)
$ErrorActionPreference = 'Stop'
Write-Host 'COMMAND: wsl --version'
wsl --version
Write-Host 'COMMAND: wsl --update'
wsl --update
if ($LASTEXITCODE -ne 0) { throw 'WSL update failed; no restart was requested by this script.' }
Write-Host 'COMMAND: wsl --version'
wsl --version
if ($Restart) {
    Write-Host 'COMMAND: wsl --shutdown (closes all WSL sessions and stops containers)'
    wsl --shutdown
    if ($LASTEXITCODE -ne 0) { throw 'WSL shutdown failed.' }
    $driveguardRoot = Split-Path -Parent $PSScriptRoot
    $linuxRoot = '/mnt/c/Users/sanke/OneDrive/Documents/UFM_MSAI/CIS-553/Drivegaurd'
    Write-Host "COMMAND: wsl -d Ubuntu-22.04 -u root -- bash $linuxRoot/host/local-session.sh prepare"
    wsl -d Ubuntu-22.04 -u root -- bash "$linuxRoot/host/local-session.sh" prepare
} else {
    Write-Host 'No shutdown performed. A restart may be required before retesting graphics.'
}
