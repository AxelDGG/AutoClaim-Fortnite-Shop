# -*- mode: python ; coding: utf-8 -*-
# Receta de PyInstaller. La usa construir.bat; a mano seria:
#   python -m PyInstaller --noconfirm --clean --distpath ..\dist --workpath build SaqueoTienda.spec
import os

AQUI = os.path.abspath(SPECPATH)
RAIZ = os.path.dirname(AQUI)          # donde vive saqueo_tienda.py: se toma de ahi en cada construccion

a = Analysis(
    [os.path.join(AQUI, "saqueo_app.py")],
    pathex=[RAIZ],
    datas=[
        (os.path.join(AQUI, "icono.ico"), "."),
        (os.path.join(AQUI, "fondo.png"), "."),      # imagen de fondo de la ventana
        # captura que usa --autoprueba para comprobar que el ejecutable ve los GRATIS
        (os.path.join(RAIZ, "pruebas_capturas", "tienda_7_gratis.jpg"), "pruebas_capturas"),
    ],
    # Los paquetes winrt traen su propio hook de PyInstaller (winrt/__pyinstaller), que mete
    # todos los instalados con sus tablas; se nombran aqui igualmente por si ese hook cambia.
    hiddenimports=[
        "saqueo_tienda",
        "winrt.windows.foundation",
        "winrt.windows.foundation.collections",
        "winrt.windows.globalization",
        "winrt.windows.graphics.imaging",
        "winrt.windows.media.ocr",
        "winrt.windows.storage.streams",
    ],
    excludes=["matplotlib", "scipy", "pandas", "IPython", "pytest", "PyQt5", "PyQt6", "PySide2", "PySide6",
              "numpy.f2py", "setuptools", "pip", "wheel", "pkg_resources", "psutil", "yaml",
              "tkinter", "_tkinter"],     # la ventana la dibuja la app; no usa tkinter
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,            # modo carpeta
    name="SaqueoTienda",
    console=False,                    # sin consola
    icon=os.path.join(AQUI, "icono.ico"),
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="SaqueoTienda", upx=False)
