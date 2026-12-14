# -*- coding: utf-8 -*-
"""Convierte icono.svg (el token dorado) en icono.ico. Solo hace falta si cambias el SVG:

    python hacer_icono.py

Dibuja el SVG con Microsoft Edge en modo invisible (sin abrir ninguna ventana), con fondo
transparente, y guarda el .ico con los tamanos que usa Windows (16 a 256 px).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

AQUI = Path(__file__).resolve().parent
LADO = 1024          # se dibuja grande y se reduce: los tamanos chicos salen mas limpios
TAMANOS = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def buscar_edge():
    for base in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES"), os.environ.get("LOCALAPPDATA")):
        if base:
            ruta = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if ruta.exists():
                return ruta
    sys.exit("No encontre Microsoft Edge, que se usa para dibujar el SVG.")


def dibujar(svg, destino):
    with tempfile.TemporaryDirectory() as tmp:
        pagina = Path(tmp) / "icono.html"
        pagina.write_text(f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;background:transparent}}'
                          f'svg{{display:block;width:{LADO}px;height:{LADO}px}}</style>'
                          + svg.read_text(encoding="utf-8"), encoding="utf-8")
        subprocess.run([str(buscar_edge()), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                        f"--user-data-dir={Path(tmp) / 'perfil'}", "--default-background-color=00000000",
                        f"--window-size={LADO},{LADO}", f"--screenshot={destino}", pagina.as_uri()],
                       check=True, capture_output=True, timeout=120)


if __name__ == "__main__":
    grande = AQUI / "icono_1024.png"
    dibujar(AQUI / "icono.svg", grande)
    im = Image.open(grande).convert("RGBA")
    grande.unlink()
    if im.getextrema()[3][0] != 0:
        sys.exit("El dibujo salio sin transparencia; no guardo el icono.")
    im.save(AQUI / "icono.ico", sizes=[(t, t) for t in TAMANOS])
    print("Icono guardado en", AQUI / "icono.ico")
