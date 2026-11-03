param(
    [string]$BuildManifest,
    [string]$DdsReport,
    [switch]$Apply,
    [switch]$Undo
)
$ErrorActionPreference = 'Stop'
if ($Apply -and $Undo) { throw 'Use -Apply or -Undo, not both.' }
$driveguardRoot = Split-Path -Parent $PSScriptRoot
$statePath = Join-Path $driveguardRoot 'artifacts\phase1\windows-dds-firewall-state.json'
$hostRuleName = 'DriveGuard-AWSIM-WSL-DDS42'
$vmRuleName = 'DriveGuard-WSL-DDS42'
$wslCreator = '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}'
$ports = '17910-17951' # Domain 42, participant indices 0..20, discovery + data.
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if ($Undo) {
    if (-not $admin) { throw 'Windows administrator approval is required for -Undo.' }
    $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    if ($state.host_rule -ne $hostRuleName -or $state.vm_rule -ne $vmRuleName) { throw 'Unexpected firewall backup.' }
    foreach ($name in $state.disabled_udp_blocks) { Enable-NetFirewallRule -Name $name | Out-Null }
    Get-NetFirewallRule -Name $hostRuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Get-NetFirewallHyperVRule -Name $vmRuleName -ErrorAction SilentlyContinue | Remove-NetFirewallHyperVRule
    $state.applied = $false
    $state | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $statePath -Encoding UTF8
    Write-Host 'Removed only DriveGuard rules and restored the original AWSIM UDP block rules.'
    return
}
if (-not $BuildManifest -or -not $DdsReport) { throw 'Supply -BuildManifest and -DdsReport for preview/-Apply.' }
$manifest = Get-Content -LiteralPath $BuildManifest -Raw | ConvertFrom-Json
$report = Get-Content -LiteralPath $DdsReport -Raw | ConvertFrom-Json
$executable = (Resolve-Path -LiteralPath $manifest.executable).Path
if ((Get-FileHash -LiteralPath $executable -Algorithm SHA256).Hash -ne $manifest.executable_sha256) {
    throw 'Player checksum does not match the build manifest.'
}
if ($report.domain -ne 42) { throw 'Only the inspected DDS domain 42 is supported.' }
$windowsIp = [Net.IPAddress]::Parse($report.windows_ip).ToString()
$wslIp = [Net.IPAddress]::Parse($report.wsl_ip).ToString()
$interface = Get-NetIPAddress -AddressFamily IPv4 -IPAddress $windowsIp
if ($interface.InterfaceAlias -notlike '*WSL*') { throw 'Expected the inspected Windows WSL interface.' }
$blocks = @(Get-NetFirewallApplicationFilter -Program $executable |
    Get-NetFirewallRule | Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Block' -and $_.Enabled -eq 'True' } |
    Where-Object { ($_ | Get-NetFirewallPortFilter).Protocol -in @('UDP', '17') })
Write-Host "Executable: $executable"
Write-Host "Windows inbound: allow UDP $ports only from $wslIp to $windowsIp for this executable."
Write-Host "WSL Hyper-V inbound: allow UDP $ports only from $windowsIp to $wslIp."
Write-Host 'Global firewall defaults and the AWSIM TCP block remain unchanged.'
Write-Host "AWSIM UDP block rules to disable (explicit blocks override allows): $($blocks.Count)"
$blocks | Select-Object Name,DisplayName,Profile | Format-List
if (-not $Apply) { Write-Host 'PREVIEW ONLY. Use -Apply in administrator PowerShell to apply; -Undo restores.'; return }
if (-not $admin) { throw 'Windows administrator approval is required for -Apply. Preview made no changes.' }
if (Test-Path -LiteralPath $statePath) {
    $previous = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    if ($previous.applied) { throw 'A managed firewall change is already applied. Use -Undo before changing it.' }
}
if ((Get-NetFirewallRule -Name $hostRuleName -ErrorAction SilentlyContinue) -or
    (Get-NetFirewallHyperVRule -Name $vmRuleName -ErrorAction SilentlyContinue)) {
    throw 'A named DriveGuard rule exists without an active backup; inspect before applying.'
}
$state = [ordered]@{
    applied = $false; executable = $executable; windows_ip = $windowsIp; wsl_ip = $wslIp
    host_rule = $hostRuleName; vm_rule = $vmRuleName; ports = $ports
    disabled_udp_blocks = @($blocks | ForEach-Object { $_.Name })
}
$state | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $statePath -Encoding UTF8
try {
    New-NetFirewallRule -Name $hostRuleName -DisplayName 'DriveGuard AWSIM WSL DDS domain 42' -Direction Inbound `
        -Action Allow -Enabled True -Profile Any -Program $executable -Protocol UDP -LocalPort $ports `
        -LocalAddress $windowsIp -RemoteAddress $wslIp | Out-Null
    New-NetFirewallHyperVRule -Name $vmRuleName -DisplayName 'DriveGuard WSL DDS domain 42' -Direction Inbound `
        -VMCreatorId $wslCreator -Action Allow -Enabled True -Protocol UDP -LocalPorts $ports `
        -LocalAddresses $wslIp -RemoteAddresses $windowsIp | Out-Null
    foreach ($block in $blocks) { Disable-NetFirewallRule -Name $block.Name | Out-Null }
    $state.applied = $true
    $state | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $statePath -Encoding UTF8
    Write-Host 'Scoped DDS rules applied. Rerun python setup.py --only dds to verify delivery.'
} catch {
    foreach ($block in $blocks) { Enable-NetFirewallRule -Name $block.Name -ErrorAction Continue | Out-Null }
    Get-NetFirewallRule -Name $hostRuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction Continue
    Get-NetFirewallHyperVRule -Name $vmRuleName -ErrorAction SilentlyContinue | Remove-NetFirewallHyperVRule -ErrorAction Continue
    throw
}
