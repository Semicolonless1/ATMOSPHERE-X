$ErrorActionPreference = "Stop"
# Offline build: this script never installs packages or downloads files.
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Get-Command python -ErrorAction SilentlyContinue
if (-not $Python) { throw "Python not found. Install a reviewed Python distribution and Tk support first." }
python -c "import tkinter; print('Tk:', tkinter.TkVersion)"
if ($LASTEXITCODE -ne 0) { throw "Tkinter is unavailable in this Python installation." }
$Version = python -m PyInstaller --version
if ($LASTEXITCODE -ne 0) { throw "PyInstaller is not installed. See packaging/BUILDING.md; no automatic installation is performed." }
if ($Version.Trim() -ne "6.22.3") { throw "Expected PyInstaller 6.22.3, found $Version. Review the build-tool version and update the pin deliberately." }
if (Test-Path "build") { Remove-Item "build" -Recurse -Force }
if (Test-Path "dist") { Remove-Item "dist" -Recurse -Force }
python -m PyInstaller --noconfirm --clean --onefile --windowed --name ATMOSPHERE-X app/atmosphere_x.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }
Write-Host "Build complete: dist/ATMOSPHERE-X.exe"
Write-Host "This is a portable executable, not a signed installer. Review third-party notices before redistribution."
