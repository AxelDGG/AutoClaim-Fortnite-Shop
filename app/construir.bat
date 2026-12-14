@echo off
rem Rehace todo: ejecutable, autoprueba e instalador. Resultado: ..\dist\SaqueoTienda-Setup.exe
rem Uso: doble clic, o "construir.bat /sinpausa" para que no espere una tecla al final.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Saqueo de tienda - CONSTRUIR

rem Los archivos intermedios van a una carpeta temporal de ruta corta: dentro de una carpeta
rem de ruta larga PyInstaller choca con el limite de 260 caracteres de Windows.
set "OBRA=%TEMP%\SaqueoTienda-construccion"
set "SALIDA=%~dp0..\dist"

echo [1/4] Componentes de Python...
python -c "import PyInstaller, numpy, mss, PIL, winrt.windows.media.ocr, winrt.windows.graphics.imaging, winrt.windows.storage.streams, winrt.windows.globalization, winrt.windows.foundation, winrt.windows.foundation.collections" 2>nul
if errorlevel 1 (
    echo       Instalando lo que falta, solo la primera vez...
    python -m pip install --user --quiet --disable-pip-version-check pyinstaller numpy mss pillow winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams winrt-Windows.Globalization winrt-Windows.Foundation winrt-Windows.Foundation.Collections
    if errorlevel 1 goto :fallo
)

echo [2/4] Empaquetando saqueo_app.py + ..\saqueo_tienda.py (tarda alrededor de un minuto)...
if exist "%OBRA%" rmdir /s /q "%OBRA%"
python -m PyInstaller --noconfirm --clean --log-level WARN --distpath "%OBRA%\dist" --workpath "%OBRA%\build" SaqueoTienda.spec
if errorlevel 1 goto :fallo

echo [3/4] Autoprueba del ejecutable (no abre ventanas ni toca el juego)...
if not exist "%SALIDA%" mkdir "%SALIDA%"
if exist "%SALIDA%\autoprueba.txt" del "%SALIDA%\autoprueba.txt"
start "" /wait "%OBRA%\dist\SaqueoTienda\SaqueoTienda.exe" --autoprueba "%SALIDA%\autoprueba.txt"
set "CODIGO=%errorlevel%"
if exist "%SALIDA%\autoprueba.txt" type "%SALIDA%\autoprueba.txt"
if not "%CODIGO%"=="0" (
    echo       La autoprueba fallo con codigo %CODIGO%.
    goto :fallo
)

echo [4/4] Instalador...
call :buscar_inno
if not defined ISCC (
    echo       Falta Inno Setup; lo instalo con winget, solo para este usuario...
    winget install --id JRSoftware.InnoSetup -e --scope user --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    call :buscar_inno
)
if not defined ISCC (
    echo       No encontre Inno Setup. Instalalo desde https://jrsoftware.org/isdl.php y vuelve a ejecutar esto.
    goto :fallo
)
if exist "%SALIDA%\SaqueoTienda-Setup.exe" del "%SALIDA%\SaqueoTienda-Setup.exe"
"%ISCC%" /Qp "/DOrigen=%OBRA%\dist\SaqueoTienda" instalador.iss
if errorlevel 1 (
    rem A veces falla justo despues de empaquetar (archivos recien creados aun ocupados): un reintento.
    echo       Reintento en 5 segundos...
    ping -n 6 127.0.0.1 >nul
    "%ISCC%" /Qp "/DOrigen=%OBRA%\dist\SaqueoTienda" instalador.iss
)
if errorlevel 1 goto :fallo
if not exist "%SALIDA%\SaqueoTienda-Setup.exe" goto :fallo

echo.
echo LISTO. El instalador esta en:
for %%F in ("%SALIDA%\SaqueoTienda-Setup.exe") do echo    %%~fF  (%%~zF bytes)
if /i not "%~1"=="/sinpausa" pause
exit /b 0

:buscar_inno
set "ISCC="
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
exit /b 0

:fallo
echo.
echo NO SE PUDO CONSTRUIR. Mira el mensaje de arriba.
if /i not "%~1"=="/sinpausa" pause
exit /b 1
