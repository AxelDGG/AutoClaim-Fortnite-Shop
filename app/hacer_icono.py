# -*- coding: utf-8 -*-
"""Dibuja icono.ico (una bolsa de tienda con una etiqueta). Solo hace falta si quieres cambiarlo:

    python hacer_icono.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

N = 1024   # se dibuja grande y se reduce, para que los bordes salgan suaves


def dibujar():
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # fondo: cuadro redondeado con degradado de azul a morado
    fondo = Image.new("RGBA", (N, N))
    df = ImageDraw.Draw(fondo)
    for y in range(N):
        t = y / (N - 1)
        df.line([(0, y), (N, y)], fill=(int(38 + 70 * t), int(110 - 60 * t), int(235 - 25 * t), 255))
    mascara = Image.new("L", (N, N), 0)
    ImageDraw.Draw(mascara).rounded_rectangle([40, 40, N - 40, N - 40], radius=210, fill=255)
    im.paste(fondo, (0, 0), mascara)
    # asa de la bolsa
    d.arc([372, 190, 652, 520], start=180, end=360, fill=(255, 255, 255, 255), width=46)
    # bolsa
    d.rounded_rectangle([250, 360, 774, 830], radius=60, fill=(255, 255, 255, 255))
    # etiqueta amarilla con una palomita: "gratis, reclamado"
    d.ellipse([560, 560, 880, 880], fill=(255, 205, 40, 255), outline=(40, 40, 90, 255), width=22)
    d.line([(640, 722), (700, 786), (806, 660)], fill=(40, 40, 90, 255), width=46, joint="curve")
    return im


if __name__ == "__main__":
    destino = Path(__file__).resolve().parent / "icono.ico"
    dibujar().save(destino, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("Icono guardado en", destino)
