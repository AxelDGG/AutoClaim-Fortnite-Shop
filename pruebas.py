# -*- coding: utf-8 -*-
"""Pruebas de saqueo_tienda.py. No tocan el juego: usan capturas guardadas y pantallas inventadas.

    python pruebas.py
"""
import ctypes
import sys
from pathlib import Path

import saqueo_tienda as s

CAPTURAS = Path(__file__).resolve().parent / "pruebas_capturas"
fallos = 0


def comprobar(nombre, condicion, detalle=""):
    global fallos
    print(("  OK    " if condicion else "  FALLA ") + nombre + (f"   [{detalle}]" if detalle and not condicion else ""))
    fallos += 0 if condicion else 1


def L(texto, x, y, h=14):
    return s.Linea(texto, s.normalizar(texto), x, y, len(texto) * h * 0.6, h)


# ----------------------------------------------------------------------------
print("\n1. Reglas con pantallas inventadas")
comprobar("la entrada simulada mide 40 bytes (64 bits)", ctypes.sizeof(s.INPUT) == 40)

limite, _, final = s.limite_prohibido([L("PASES CLUB MISIONES", 823, 56, 22), L("0 4400", 1499, 58, 24),
                                       L("Disponible hasta ei 27 dic 2026, 9 p.m. GMT-6", 1324, 934, 20)])
comprobar("la barra de arriba y el banner no cuentan como zona prohibida", limite == float("inf") and not final)
limite, motivo, final = s.limite_prohibido([L("Zapato", 56, 150, 18), L("OFERTAS V LOTES ESPECIALES", 160, 400, 22)])
comprobar("OFERTAS Y LOTES ESPECIALES pone el limite en su altura y termina", limite == 400 and final)
limite, _, final = s.limite_prohibido([L("CLUB DE FORTNITE V PASES", 87, 52, 34), L("SUSCRIPCIÓN ACTIVA", 98, 422)])
comprobar("CLUB DE FORTNITE Y PASES pone el limite en su altura y termina", limite == 52 and final)
limite, _, final = s.limite_prohibido([L("Paquete", 180, 100, 18), L("MXN 346,00", 180, 133)])
comprobar("un precio en MXN sin titulo prohibe toda la pantalla (pero sigue bajando)", limite == 0 and not final)
fps = [L("108 $", 85, 1000, 13), L("120 FPS [1108 1120]", 85, 1000, 13), L("GRATIS", 218, 927, 13)]
limpio = s.sin_contador_fps(fps, 1920, 1080)
comprobar("el contador de FPS mal leido (\"108 $\") no cuenta como dinero real",
          [l.texto for l in limpio] == ["GRATIS"] and s.limite_prohibido(limpio)[0] == float("inf"))
ruido = [L("eestie Éc$is", 1037, 476, 17), L("GRATIS", 1028, 535, 13)]
comprobar('un "$" suelto leido en un dibujo no cuenta como dinero real', s.limite_prohibido(ruido)[0] == float("inf"))
comprobar('"$ 99", "99 $" y "MXN 89,00" si cuentan',
          all(s.es_dinero_real(L(x, 0, 0)) for x in ("$ 99", "99 $", "$199", "MXN 89,00", "89,00")))
comprobar("...ni impide reclamar en la pantalla del articulo",
          s.revisar_detalle([L("GRATIS", 82, 871, 25), L("COMPRAR", 181, 951, 19), L("108 $", 89, 1000, 13)], 1920, 1080)[0] == "comprar")

for texto, esperado in [("COMPRAR", True), ("'e) COMPRAR", True), ("e CANCELAR COM", False),
                        ("CANCELAR COMPRA", False), ("COMPRAR COMO REGALO", False), ("COMPRAR PAVOS", False),
                        ("OBTENER PAVOS", False), ("REGALAR", False), ("EQUIPAR", False)]:
    comprobar(f'boton "{texto}" -> {"se pulsa" if esperado else "nunca se pulsa"}',
              (s.buscar_boton([L(texto, 100, 950, 20)], 1080) is not None) == esperado)
comprobar("un COMPRAR en la barra de arriba no es boton", s.buscar_boton([L("COMPRAR", 529, 62, 16)], 1080) is None)
comprobar('"OBTENER TODO" cierra la pantalla de adquirido',
          s.buscar_boton([L("EQUIPAR", 733, 977, 20), L("OBTENER TODO", 1027, 977, 20)], 0, s.BOTONES_CERRAR).norm == "OBTENER TODO")

det = [L("GRATIS", 82, 871, 25), L("COMPRAR", 181, 951, 19), L("REGALAR", 443, 951, 19), L("0 4400", 1666, 46, 22)]
comprobar("articulo GRATIS + COMPRAR -> comprar", s.revisar_detalle(det, 1920, 1080)[0] == "comprar")
comprobar("lee el saldo de pavos", s.leer_saldo(det, 1920, 1080) == 4400)
pavos = [L("1200", 110, 871, 25), L("COMPRAR", 181, 951, 19)]
comprobar("articulo con precio en pavos -> no", s.revisar_detalle(pavos, 1920, 1080)[0] == "no")
real = det + [L("MXN 89,00", 82, 800, 20)]
comprobar("articulo con dinero real en pantalla -> no", s.revisar_detalle(real, 1920, 1080)[0] == "no")
lejos = [L("GRATIS", 1400, 200, 25), L("COMPRAR", 181, 951, 19)]
comprobar("GRATIS lejos del boton COMPRAR -> no", s.revisar_detalle(lejos, 1920, 1080)[0] == "no")
tengo = [L("LO TIENES", 80, 793, 25), L("e CANCELAR COM", 108, 869, 20), L("REGALAR", 443, 869, 19)]
comprobar("articulo que ya tienes -> no se compra", s.revisar_detalle(tengo, 1920, 1080)[0] == "ya_tienes")

comprobar("estado tienda", s.estado_de([L("APOYA A UN CREADOR: NINGUNO", 885, 1016, 16)], []) == "tienda")
comprobar("estado articulo", s.estado_de([L("VOLVER", 1714, 1024, 16)], []) == "detalle")
comprobar("estado adquirido", s.estado_de([L("OBTENER", 1067, 977, 19)], [L("OBJETO ADQUIRIDO", 81, 304, 39)]) == "adquirido")
comprobar("estado desconocido", s.estado_de([L("120 FPS", 85, 1000, 13)], []) == "otro")

# ----------------------------------------------------------------------------
print("\n2. Capturas reales de la tienda (1920x1080)")
from PIL import Image

lector = s.Lector()
analizador = s.Analizador(lector, 1080)


def cuadro(nombre):
    imagen = Image.open(CAPTURAS / nombre).convert("RGB")
    return imagen, analizador.analizar(imagen)


def pantalla(imagen):
    return s.leer_estado(lector, imagen)[0]


esperado_tienda = [
    # archivo, GRATIS reclamables, zona prohibida
    ("tienda_7_gratis.jpg", 7, False),
    ("tienda_lotes_6_gratis.jpg", 6, False),
    ("tienda_8_gratis.jpg", 8, False),
    ("tienda_fila_que_el_ocr_pierde.jpg", 8, False),
    ("tienda_raton_encima.jpg", 7, False),
    ("tienda_mascotas_pavos.jpg", 0, False),
    ("tienda_3_gratis_y_cabecera.jpg", 3, False),   # la cabecera de abajo aun esta apagada
    ("tienda_club_y_pases.jpg", 0, True),
]
for archivo, n, prohibida in esperado_tienda:
    imagen, c = cuadro(archivo)
    comprobar(f"{archivo}: {n} GRATIS" + (", y se detiene ahi" if prohibida else ""),
              len(c.gratis) == n and c.es_el_final == prohibida and not c.dudosas and pantalla(imagen) == "tienda",
              f"gratis={len(c.gratis)} final={c.es_el_final} motivo={c.motivo_alto} dudosas={len(c.dudosas)} pantalla={pantalla(imagen)}")

imagen, c = cuadro("tienda_fila_que_el_ocr_pierde.jpg")
solo_ocr = [l for l in lector.leer(imagen, bandas=(1,)) if s.es_etiqueta_gratis(l)]
comprobar("en esa captura el lector de Windows solo ve %d de 8 (por eso se busca por forma)" % len(solo_ocr),
          len(solo_ocr) < 8)
imagen, c = cuadro("tienda_mascotas_pavos.jpg")
comprobar("las mascotas de 1200/1500 pavos no dan ninguna etiqueta, ni dudosa",
          not c.gratis and not c.dudosas and not c.descartadas)
imagen, c = cuadro("tienda_3_gratis_y_cabecera.jpg")
comprobar("los 3 GRATIS son los de la fila de arriba; nada de la seccion apagada de abajo",
          len(c.gratis) == 3 and all(e.y < 700 for e in c.gratis))
imagen, c = cuadro("tienda_club_y_pases.jpg")
comprobar("al bajar una fila mas ve CLUB DE FORTNITE Y PASES y termina", "CLUB DE FORTNITE" in c.motivo_alto)
imagen, c = cuadro("tienda_7_gratis.jpg")
nombres = " | ".join(e.nombre for e in c.gratis)
comprobar("lee los nombres de las tarjetas", "Air Jordan" in nombres and "Converse" in nombres, nombres)

# ----------------------------------------------------------------------------
print("\n3. Capturas reales del articulo y de objeto adquirido")


def articulo(nombre):
    imagen = Image.open(CAPTURAS / nombre).convert("RGB")
    lineas = lector.leer(imagen, bandas=(1, 2, 3))
    return imagen, lineas, s.revisar_detalle(lineas, *imagen.size)


imagen, lineas, (veredicto, boton, motivo) = articulo("articulo_gratis.jpg")
comprobar("articulo_gratis.jpg: pantalla de articulo, GRATIS, boton COMPRAR",
          pantalla(imagen) == "detalle" and veredicto == "comprar" and 80 < boton.cx < 385 and 930 < boton.cy < 990,
          f"{pantalla(imagen)} {veredicto} {motivo}")
comprobar("articulo_gratis.jpg: saldo 4400", s.leer_saldo(lineas, *imagen.size) == 4400)
imagen, lineas, (veredicto, boton, motivo) = articulo("articulo_lote_gratis.jpg")
comprobar("articulo_lote_gratis.jpg: COMPRAR aunque el OCR lea el icono pegado",
          veredicto == "comprar" and 80 < boton.cx < 385, f"{veredicto} {motivo}")
imagen, lineas, (veredicto, boton, motivo) = articulo("articulo_lo_tienes.jpg")
comprobar("articulo_lo_tienes.jpg: ya lo tienes, no hay nada que pulsar (ni CANCELAR COMPRA)",
          pantalla(imagen) == "detalle" and veredicto == "ya_tienes" and boton is None
          and s.buscar_boton(lineas, 1080) is None)
for archivo, cierre in [("adquirido.jpg", "OBTENER"), ("adquirido_lote.jpg", "OBTENER TODO")]:
    imagen = Image.open(CAPTURAS / archivo).convert("RGB")
    w, h = imagen.size
    abajo = s.leer_estado(lector, imagen)[1]
    b = s.buscar_boton(abajo, 0, s.BOTONES_CERRAR)
    comprobar(f'{archivo}: pantalla de adquirido y se cierra con "{cierre}" (no EQUIPAR)',
              pantalla(imagen) == "adquirido" and b is not None and b.norm == cierre and b.cx > 960,
              f"{pantalla(imagen)} {b.texto if b else None}")
    lineas = lector.leer(imagen, bandas=(1, 2, 3))
    comprobar(f"{archivo}: aqui nunca se pulsa COMPRAR", s.revisar_detalle(lineas, w, h)[0] == "no")

print("\n" + ("TODAS LAS PRUEBAS PASARON" if not fallos else f"FALLARON {fallos} PRUEBAS"))
sys.exit(1 if fallos else 0)
