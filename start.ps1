<#
.SYNOPSIS
    FlowPilot Unified Launcher for Windows PowerShell
.DESCRIPTION
    Launches the FlowPilot backend server and frontend dashboard.
#>

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

$VenvPython = Join-Path $ScriptDir ".venv\Scripts\python.exe"
$Runner = Join-Path $ScriptDir "run.py"

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "  FlowPilot Unified Launcher (PowerShell)" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

if (Test-Path $VenvPython) {
    Write-Host "[*] Executing with virtual environment: $VenvPython" -ForegroundColor Green
    & $VenvPython $Runner @args
} else {
    Write-Host "[!] Warning: Local .venv not found, attempting system python" -ForegroundColor Yellow
    python $Runner @args
}
