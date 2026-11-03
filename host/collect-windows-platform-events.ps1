param(
    [Parameter(Mandatory=$true)][string]$StartUtc,
    [Parameter(Mandatory=$true)][string]$EndUtc,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$windowStart = [DateTimeOffset]::Parse($StartUtc).ToLocalTime().LocalDateTime
$windowEnd = [DateTimeOffset]::Parse($EndUtc).ToLocalTime().LocalDateTime
$report = [ordered]@{
    status = 'collected'
    start_utc = $StartUtc
    end_utc = $EndUtc
    scope = 'System/Application warnings and errors plus display, GPU and resource providers; absence does not rule out a stall'
    logs = @{}
}
foreach ($logName in @('System', 'Application')) {
    try {
        $events = @(Get-WinEvent -FilterHashtable @{
            LogName=$logName; StartTime=$windowStart; EndTime=$windowEnd
        } -MaxEvents 5000 -ErrorAction Stop)
        $selected = @($events | Where-Object {
            ($null -ne $_.Level -and $_.Level -le 3) -or
            $_.ProviderName -match 'Display|nvlddmkm|DxgKrnl|WHEA|Resource-Exhaustion|Windows Error Reporting|Application Error'
        } | ForEach-Object {
            $eventMessage = $null
            try { $eventMessage = $_.Message } catch { $eventMessage = 'Event message text unavailable' }
            [ordered]@{
                time_utc=$_.TimeCreated.ToUniversalTime().ToString('o')
                provider=$_.ProviderName; id=$_.Id; level=$_.LevelDisplayName
                record_id=$_.RecordId; process_id=$_.ProcessId; message=$eventMessage
            }
        })
        $report.logs[$logName] = [ordered]@{
            status='queried'; window_records_read=$events.Count
            query_limit_reached=($events.Count -ge 5000); selected_records=$selected.Count
            events=$selected
        }
        if ($events.Count -ge 5000) { $report.status = 'partial' }
        Write-Output "WINDOWS EVENTS: $logName read=$($events.Count) selected=$($selected.Count)"
    } catch {
        if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') {
            $report.logs[$logName] = @{status='empty_window'; events=@(); selected_records=0}
            Write-Output "WINDOWS EVENTS: $logName has no retained entries in the requested window"
        } else {
            $report.status = 'partial'
            $report.logs[$logName] = @{status='unavailable'; error=$_.Exception.Message}
            Write-Output "WINDOWS EVENTS: $logName unavailable: $($_.Exception.Message)"
        }
    }
}
$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $OutputDirectory 'windows-events.json') -Encoding UTF8
if ($report.status -eq 'partial') { exit 1 }
