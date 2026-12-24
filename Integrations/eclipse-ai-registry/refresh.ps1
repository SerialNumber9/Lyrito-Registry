param(
    [Parameter(Mandatory)][string]$Client,
    [Parameter(Mandatory)][string]$OutputRoot,
    [switch]$Schedule
)
$ErrorActionPreference = 'Stop'
$clientPath = (Resolve-Path -LiteralPath $Client).Path
$outputPath = [IO.Path]::GetFullPath($OutputRoot)
if ($Schedule) {
    $arguments = '-NoProfile -NonInteractive -File "{0}" -Client "{1}" -OutputRoot "{2}"' -f $PSCommandPath, $clientPath, $outputPath
    $action = New-ScheduledTaskAction -Execute (Get-Process -Id $PID).Path -Argument $arguments
    $trigger = New-ScheduledTaskTrigger -Daily -At '09:00'
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName 'Lyrito-Eclipse-Review' -Action $action -Trigger $trigger -Settings $settings
    return
}
$env:PYTHONPATH = $clientPath
$env:PYTHONUTF8 = '1'
python -B (Join-Path $PSScriptRoot 'sync.py') $outputPath
if ($LASTEXITCODE -ne 0) { throw 'Eclipse sync failed. Check for withdrawals before publishing.' }
