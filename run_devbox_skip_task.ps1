param(
    [string]$PythonArgs = ""
)

$ErrorActionPreference = "Stop"

$workspace = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir = Join-Path $workspace "logs"
$stdoutLog = Join-Path $logDir "devbox_skip_hibernation.log"
$stderrLog = Join-Path $logDir "devbox_skip_hibernation.err.log"

New-Item -ItemType Directory -Path $logDir -Force | Out-Null
Set-Location $workspace

$scriptArgs = @("run", "azure_devbox_skip_hibernation.py")
if (-not [string]::IsNullOrWhiteSpace($PythonArgs)) {
    $scriptArgs += $PythonArgs -split "\s+"
}

$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
"[$timestamp] Starting scheduled run" | Out-File -FilePath $stdoutLog -Append -Encoding utf8

& uv @scriptArgs 1>> $stdoutLog 2>> $stderrLog
$exitCode = $LASTEXITCODE

$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
"[$timestamp] Completed scheduled run with exit code $exitCode" | Out-File -FilePath $stdoutLog -Append -Encoding utf8

exit $exitCode