@echo off
REM ==============================================================
REM Build script — Nuclide Vector App (Windows)
REM Doble-click para generar NuclideVectorApp.exe (un solo archivo).
REM ==============================================================

setlocal

echo.
echo === Nuclide Vector App — Compilador a .exe ===
echo.

REM Verificar uv
where uv >nul 2>nul
if errorlevel 1 (
    echo [ERROR] No se encontro "uv" en el PATH.
    echo Instalalo desde https://docs.astral.sh/uv/getting-started/installation/
    echo o con:  winget install --id=astral-sh.uv
    pause
    exit /b 1
)

cd /d "%~dp0"

echo --- Paso 1/3: sincronizando dependencias (puede tardar la primera vez)
call uv sync --dev
if errorlevel 1 (
    echo [ERROR] Fallo "uv sync".
    pause
    exit /b 1
)

echo.
echo --- Paso 2/3: limpiando builds previos
if exist build rmdir /s /q build 2>nul
if exist dist  rmdir /s /q dist 2>nul

echo.
echo --- Paso 3/3: empaquetando con PyInstaller (5-10 minutos la primera vez)
call uv run pyinstaller nuclide_vector_app.spec --clean --noconfirm
if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller fallo.
    pause
    exit /b 1
)

echo.
echo ===========================================================
echo  BUILD COMPLETO
echo ===========================================================
echo.
echo  Archivo generado:  dist\NuclideVectorApp.exe
for %%I in ("dist\NuclideVectorApp.exe") do echo  Tamano: %%~zI bytes
echo.
echo  Para distribuir:
echo    1. Copia dist\NuclideVectorApp.exe a una USB / OneDrive / email.
echo    2. El destinatario hace doble-click. Se abre el browser solo.
echo    3. No requiere Python ni nada mas instalado.
echo.
pause
endlocal
