@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Saqueo de tienda - RECLAMAR DESDE AQUI
python -c "import numpy, mss, PIL, winrt.windows.media.ocr, winrt.windows.graphics.imaging, winrt.windows.storage.streams, winrt.windows.globalization" 2>nul
if errorlevel 1 (
    echo Instalando componentes, solo la primera vez...
    python -m pip install --user --quiet --disable-pip-version-check numpy mss pillow winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams winrt-Windows.Globalization winrt-Windows.Foundation winrt-Windows.Foundation.Collections
)
python saqueo_tienda.py --desde-aqui
echo.
pause
