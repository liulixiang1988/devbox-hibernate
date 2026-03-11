param(
    [string]$TaskName = "AzureDevBoxSkipHibernation",
    [int]$IntervalMinutes = 60,
    [string]$PythonArgs = ""
)

$ErrorActionPreference = "Stop"

if ($IntervalMinutes -lt 1) {
    throw "IntervalMinutes must be at least 1."
}

$workspace = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir = Join-Path $workspace "logs"
$stdoutLog = Join-Path $logDir "devbox_skip_hibernation.log"
$stderrLog = Join-Path $logDir "devbox_skip_hibernation.err.log"
$runnerScript = Join-Path $workspace "run_devbox_skip_task.ps1"

New-Item -ItemType Directory -Path $logDir -Force | Out-Null

$commandParts = @(
    'pwsh.exe'
    '-NoProfile'
    '-WindowStyle Hidden'
    "-File `"$runnerScript`""
)

if (-not [string]::IsNullOrWhiteSpace($PythonArgs)) {
    $escapedPythonArgs = $PythonArgs -replace "'", "''"
    $commandParts += "-PythonArgs '$escapedPythonArgs'"
}

$command = $commandParts -join ' '
$startTime = (Get-Date).AddMinutes(1).ToString("HH:mm")

schtasks.exe /Create /TN $TaskName /SC MINUTE /MO $IntervalMinutes /ST $startTime /TR $command /F | Out-Null

Write-Host "Scheduled task '$TaskName' created."
Write-Host "Logs: $stdoutLog"
Write-Host "Errors: $stderrLog"
