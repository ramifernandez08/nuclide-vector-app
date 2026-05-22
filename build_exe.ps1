# Build standalone .exe portable Windows (PyInstaller + Streamlit)
# Uso: .\build_exe.ps1
# Output: dist\NuclideVectorApp\NuclideVectorApp.exe (~200 MB carpeta total)

$ErrorActionPreference = "Stop"

Write-Host "==> Sincronizando dependencias..." -ForegroundColor Cyan
uv sync --frozen
if ($LASTEXITCODE -ne 0) { uv sync }  # fallback si no hay lock

Write-Host "==> Limpiando builds previos..." -ForegroundColor Cyan
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "dist")  { Remove-Item -Recurse -Force "dist" }

Write-Host "==> Empaquetando con PyInstaller (modo onedir)..." -ForegroundColor Cyan
uv run pyinstaller nuclide_vector_app.spec --clean --noconfirm
if ($LASTEXITCODE -ne 0) {
    Write-Host "FALLO: PyInstaller termino con codigo $LASTEXITCODE" -ForegroundColor Red
    exit 1
}

$exePath = Join-Path (Resolve-Path "dist\NuclideVectorApp") "NuclideVectorApp.exe"
if (Test-Path $exePath) {
    $size = (Get-ChildItem "dist\NuclideVectorApp" -Recurse | Measure-Object Length -Sum).Sum / 1MB
    Write-Host ""
    Write-Host "==> Build OK" -ForegroundColor Green
    Write-Host "    EXE: $exePath"
    Write-Host "    Carpeta total: $([math]::Round($size, 1)) MB"
    Write-Host ""
    Write-Host "Para distribuir:" -ForegroundColor Yellow
    Write-Host "  Comprimir 'dist\NuclideVectorApp\' a ZIP y enviarlo. El usuario destino:"
    Write-Host "    1. Descomprime el ZIP"
    Write-Host "    2. Doble-click NuclideVectorApp.exe"
    Write-Host "    3. Browser abre automatico en localhost:8501"
} else {
    Write-Host "ERROR: no se genero el .exe esperado en $exePath" -ForegroundColor Red
    exit 1
}
