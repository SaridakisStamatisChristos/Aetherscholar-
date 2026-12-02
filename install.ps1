param([string]$Python = "python", [string]$Venv = ".venv", [switch]$Pdf)
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    & $Python -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
    if ($LASTEXITCODE -ne 0) { throw "Python 3.11+ required" }
    & $Python -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed" }
    $VenvPython = Join-Path $Venv "Scripts/python.exe"
    $Spec = "."
    if ($Pdf) { $Spec = ".[pdf]" }
    & $VenvPython -m pip install $Spec
    if ($LASTEXITCODE -ne 0) { throw "Installation failed" }
    & $VenvPython -m aetherscholar doctor
    if ($LASTEXITCODE -ne 0) { throw "Diagnostics failed" }
    Write-Host "Start: $VenvPython -m aetherscholar studio"
} finally {
    Pop-Location
}
