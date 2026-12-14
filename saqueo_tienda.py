# -*- coding: utf-8 -*-
"""
Saqueo de tienda - reclama automaticamente lo que diga GRATIS en la tienda de Fortnite.

Uso:
    python saqueo_tienda.py              -> modo real (reclama)
    python saqueo_tienda.py --simular    -> solo recorre y reporta, no hace ni un clic
    python saqueo_tienda.py --desde-aqui -> empieza donde este la tienda (no sube al inicio)
    python saqueo_tienda.py --imagen a.png b.png  -> analiza capturas guardadas (prueba)

Con el programa abierto: entra a la tienda del juego y pulsa F8 para empezar.
F9 lo detiene en cualquier momento.

Como encuentra lo gratis:
  La etiqueta GRATIS de las tarjetas se busca por su FORMA (pixeles blancos con el
  dibujo exacto de la palabra), no con el lector de texto, porque el lector de Windows
  a veces se salta filas enteras. Cada etiqueta encontrada se confirma despues leyendo
  un recorte pequeno alrededor de ella.

Candados de seguridad (todos deben cumplirse para reclamar algo):
  1. La etiqueta de la tarjeta tiene la forma exacta de "GRATIS" y el recorte se lee
     como "GRATIS", sin numeros al lado.
  2. Al abrir el articulo, el precio dice GRATIS, no hay dinero real en pantalla y el
     boton es exactamente "COMPRAR" (nunca REGALAR, CANCELAR COMPRA ni pavos).
  3. Si el saldo de pavos baja despues de un reclamo, se detiene de inmediato.
  4. Al ver "OFERTAS Y LOTES ESPECIALES", "CLUB DE FORTNITE Y PASES" o precios en
     dinero real, termina y no toca nada de ahi hacia abajo.
  5. Solo actua si la ventana activa es Fortnite.
"""
import argparse
import asyncio
import ctypes
import datetime as dt
import re
import sys
import time
import unicodedata
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

# ----------------------------------------------------------------------------
# AJUSTES (puedes cambiarlos)
# ----------------------------------------------------------------------------
TECLA_INICIO = 0x77          # F8
TECLA_PARAR = 0x78           # F9
NOMBRE_TECLA_INICIO = "F8"
NOMBRE_TECLA_PARAR = "F9"

SUBIR_AL_INICIO = True       # antes de empezar, sube hasta arriba de la tienda
MAX_PASOS = 250              # tope de pasos de scroll por pasada
MAX_PASADAS = 3              # pasadas completas como maximo (la ultima es de verificacion)
ESPERA_SCROLL = 0.45         # segundos tras cada scroll
MANTENER_BOTON = 1.8         # segundos manteniendo pulsado COMPRAR
MAX_FALLOS_SEGUIDOS = 3      # si falla tantas veces seguidas, se detiene

# Si otra ventana se pone delante del juego a media corrida, traer Fortnite al frente
# (True) o detenerse (False). Parar con F9 funciona siempre.
REENFOCAR = True

# Lecturas del OCR que se aceptan como la etiqueta "GRATIS".
ETIQUETAS_GRATIS = {"GRATIS", "GRATLS", "GRAT1S", "CRATIS"}
# Unico texto de boton que se mantiene pulsado para reclamar.
PALABRAS_BOTON = ["COMPRAR"]
# Botones para cerrar la pantalla de "OBJETO ADQUIRIDO".
BOTONES_CERRAR = ["OBTENER", "OBTENER TODO", "CONTINUAR", "SIGUIENTE", "CERRAR", "ACEPTAR"]

# Franjas en que se parte la pantalla para leerla (ver Lector.leer).
BANDAS_OCR = (1, 3)
UMBRAL_BLANCO = 190          # un pixel cuenta como "blanco de texto" si R, G y B >= esto
UMBRAL_PLANTILLA = 0.88      # parecido minimo con la forma de GRATIS (lo real da >= 0.92)

CARPETA_REGISTROS = Path(__file__).resolve().parent / "registros"

# Forma de la palabra GRATIS en las tarjetas, a 1080 de alto (tres variantes de dibujado).
PLANTILLAS_GRATIS_1080 = [
    [
        "........................................................................",
        "........................................................................",
        "........................................................................",
        ".......####...................................................####......",
        ".....########....#########.......####.....##########..###...########....",
        "....##########...##########.....######....##########..###...###..####...",
        "....###....####..###....###.....######.......###......###...##.....##...",
        "....###.....###..###....###.....##..##.......###......###...###.........",
        "...###...........###....###....###..###......###......###...#####.......",
        "...###...######..#########.....###..###......###......###....#######....",
        "...###...######..########......###...###.....###......###.......#####...",
        "...###...######..##########...##########.....###......###.........####..",
        "....###.....###..###....###...##########.....###......###..###.....###..",
        "....####...###...###....###...###.....###....###......###..####...###...",
        ".....#########...###....###..###......###....###......###...#########...",
        "......######.....###.....##..###......###....###......###....#######....",
        "........................................................................",
        "........................................................................",
        "........................................................................",
    ],
    [
        "........................................................................",
        "........................................................................",
        "........................................................................",
        ".......###....................................................###.......",
        ".....########....#########......#####....##########...##....########....",
        "....#########....#########......##.##....##########...##...####..###....",
        "...###.....###...##.....###.....##.###.......###......##...###....###...",
        "...###.....###...##.....###....###.###.......###......##...###..........",
        "...###...........##.....##.....###..##.......###......##....####........",
        "...###...........#########.....##...###......###......##.....######.....",
        "...###...#####...#######......###...###......###......##........####....",
        "...###......##...##...####....#########......###......##..........###...",
        "...###.....###...##.....##....##########.....###......##...##.....###...",
        "....###...####...##.....##...###.....###.....###......##...###....###...",
        "....#########....##.....###..###.....###.....###......##....########....",
        "......#####......##.....###..##.......###....###......##.....######.....",
        "........................................................................",
        "........................................................................",
        "........................................................................",
    ],
    [
        "........................................................................",
        "........................................................................",
        "........................................................................",
        "......#####.....########........#####....###########.###.....#####......",
        "....#########...##########......#####....###########.###....########....",
        "....##########..###########.....#####....###########.###...##########...",
        "...####....###..###.....###....###.###.......###.....###...###....###...",
        "...###.....###..###.....###....###.###.......###.....###...###..........",
        "...###..........###.....###....###.###.......###.....###...######.......",
        "...###..######..##########....###...###......###.....###....########....",
        "...###..######..#########.....###...###......###.....###.......######...",
        "...###..######..##########....#########......###.....###..........###...",
        "...###.....###..###....####..###########.....###.....###...###....###...",
        "...####...####..###.....###..###########.....###.....###...###....###...",
        "....#########...###.....###..###.....####....###.....###...##########...",
        ".....#######....###.....###.####......###....###.....###.....######.....",
        "........................................................................",
        "........................................................................",
        "........................................................................",
    ],
]

# ----------------------------------------------------------------------------
# Windows: ventana, teclado y raton
# ----------------------------------------------------------------------------
user32 = ctypes.WinDLL("user32", use_last_error=True)
ULONG_PTR = ctypes.c_size_t

user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT

M_MOVE, M_LDOWN, M_LUP, M_WHEEL, M_ABS, M_VDESK = 0x0001, 0x0002, 0x0004, 0x0800, 0x8000, 0x4000
K_SCAN, K_UP = 0x0008, 0x0002
SCAN_ESC = 0x01


class Detenido(Exception):
    """El usuario pulso la tecla de parar."""


class Abortar(Exception):
    """Algo no cuadra y es mas seguro no seguir."""


def tecla_pulsada(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def dormir(segundos):
    """Espera revisando la tecla de parar."""
    fin = time.perf_counter() + segundos
    while True:
        if tecla_pulsada(TECLA_PARAR):
            raise Detenido()
        resto = fin - time.perf_counter()
        if resto <= 0:
            return
        time.sleep(min(0.02, resto))


def _enviar(entrada):
    if user32.SendInput(1, ctypes.byref(entrada), ctypes.sizeof(INPUT)) != 1:
        raise Abortar("Windows rechazo la entrada simulada (SendInput).")


def _raton(flags, x=0, y=0, datos=0):
    e = INPUT(type=0)
    e.mi = MOUSEINPUT(x, y, datos & 0xFFFFFFFF, flags, 0, 0)
    _enviar(e)


def mover_raton(x, y):
    vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    vw, vh = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
    for dx in (-4, 0):  # dos pasos para que el juego note el movimiento
        nx = int((x + dx - vx) * 65535 / max(1, vw - 1))
        ny = int((y - vy) * 65535 / max(1, vh - 1))
        _raton(M_MOVE | M_ABS | M_VDESK, nx, ny)
        time.sleep(0.03)


def pulsar_raton(mantener=0.06):
    _raton(M_LDOWN)
    try:
        dormir(mantener)
    finally:
        _raton(M_LUP)


def rueda(muescas):
    """Positivo = arriba, negativo = abajo."""
    _raton(M_WHEEL, datos=int(muescas * 120))


def pulsar_esc():
    for flags in (K_SCAN, K_SCAN | K_UP):
        e = INPUT(type=1)
        e.ki = KEYBDINPUT(0, SCAN_ESC, flags, 0, 0)
        _enviar(e)
        time.sleep(0.05)


def _es_fortnite(hwnd):
    if not hwnd:
        return False
    titulo = ctypes.create_unicode_buffer(256)
    clase = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, titulo, 256)
    user32.GetClassNameW(hwnd, clase, 256)
    return titulo.value.strip().lower().startswith("fortnite") and clase.value == "UnrealWindow"


def ventana_fortnite():
    """Devuelve (x, y, ancho, alto) del area del juego si Fortnite es la ventana activa."""
    hwnd = user32.GetForegroundWindow()
    if not _es_fortnite(hwnd):
        return None
    r = wintypes.RECT()
    p = wintypes.POINT(0, 0)
    user32.GetClientRect(hwnd, ctypes.byref(r))
    user32.ClientToScreen(hwnd, ctypes.byref(p))
    if r.right < 640 or r.bottom < 360:
        return None
    return (p.x, p.y, r.right, r.bottom)


def exigir_fortnite():
    """Antes de cada clic o tecla: Fortnite tiene que ser la ventana activa.

    Si otra ventana se puso delante (un aviso, otra app, un Alt+Tab), se espera hasta
    30 segundos intentando traer Fortnite al frente; si no vuelve, se detiene. Nunca se
    envia nada a otra ventana.
    """
    v = ventana_fortnite()
    if v is None and REENFOCAR:
        print("   (Fortnite perdio el foco; espero a que vuelva al frente)", flush=True)
        for _ in range(15):
            dormir(1.2)
            if ventana_fortnite() or enfocar_fortnite():
                dormir(0.8)
                v = ventana_fortnite()
                if v is not None:
                    break
    if v is None:
        raise Abortar("Fortnite dejo de ser la ventana activa; me detengo por seguridad.")
    return v


def enfocar_fortnite():
    """Trae la ventana de Fortnite al frente (como Alt+Tab). True si quedo activa."""
    if ventana_fortnite():
        return True
    hwnd = user32.FindWindowW("UnrealWindow", None)
    if not _es_fortnite(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    user32.keybd_event(0x12, 0, 0, 0)   # Alt: Windows solo deja cambiar de ventana tras una tecla
    user32.SetForegroundWindow(hwnd)
    user32.keybd_event(0x12, 0, 2, 0)
    time.sleep(1.0)
    return ventana_fortnite() is not None


# ----------------------------------------------------------------------------
# OCR (lector de texto de Windows)
# ----------------------------------------------------------------------------
@dataclass
class Linea:
    texto: str
    norm: str
    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    @property
    def palabras(self):
        return self.norm.split()


def normalizar(texto):
    t = unicodedata.normalize("NFD", texto.upper())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^A-Z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


class Lector:
    def __init__(self):
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine

        disponibles = [l.language_tag for l in OcrEngine.available_recognizer_languages]
        elegido = next((t for t in disponibles if t.lower().startswith("es")), None)
        self.motor = (OcrEngine.try_create_from_language(Language(elegido)) if elegido
                      else OcrEngine.try_create_from_user_profile_languages())
        if self.motor is None:
            raise Abortar("Windows no tiene ningun idioma de OCR instalado. Instala el "
                          "paquete de idioma Espanol en Configuracion > Hora e idioma.")
        self.idioma = self.motor.recognizer_language.language_tag
        self.max_lado = int(OcrEngine.max_image_dimension)
        self.bucle = asyncio.new_event_loop()

    def leer(self, imagen, bandas=None):
        """Lee toda la imagen. Devuelve lista de Linea en pixeles de la imagen.

        El OCR de Windows a veces se salta textos cuando lee la pantalla completa, asi
        que se lee varias veces (completa y en franjas que se solapan) y se junta todo.
        """
        ancho, alto = imagen.size
        lineas = []
        for n in (bandas or BANDAS_OCR):
            if n <= 1:
                lineas += self._leer_trozo(imagen, 0, 0)
                continue
            alto_banda = int(alto / n * 1.3)
            for i in range(n):
                y0 = int(i * (alto - alto_banda) / (n - 1))
                trozo = self._leer_trozo(imagen.crop((0, y0, ancho, y0 + alto_banda)), 0, y0)
                # Un texto cortado por el borde de la franja se lee mal; la otra lo tiene entero.
                lineas += [l for l in trozo
                           if not (y0 > 0 and l.y - y0 < 4)
                           and not (y0 + alto_banda < alto and y0 + alto_banda - (l.y + l.h) < 4)]
        return fusionar(lineas)

    def leer_recorte(self, imagen, caja, escala=None):
        """Lee solo un rectangulo (x0, y0, x1, y1); coordenadas de la imagen completa."""
        x0, y0, x1, y1 = (int(v) for v in caja)
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(imagen.width, x1), min(imagen.height, y1)
        if x1 - x0 < 8 or y1 - y0 < 8:
            return []
        return self._leer_trozo(imagen.crop((x0, y0, x1, y1)), x0, y0, escala)

    def _leer_trozo(self, trozo, x0, y0, escala=None):
        from PIL import Image
        from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter

        if escala is None:
            escala = 2.0 if trozo.width <= 2000 else (1.5 if trozo.width <= 2800 else 1.0)
        escala = min(escala, self.max_lado / max(trozo.size))
        grande = trozo if escala == 1.0 else trozo.resize(
            (int(trozo.width * escala), int(trozo.height * escala)), Image.BICUBIC)
        grande = grande.convert("RGBA")
        w = DataWriter()
        w.write_bytes(grande.tobytes())
        mapa = SoftwareBitmap.create_copy_from_buffer(
            w.detach_buffer(), BitmapPixelFormat.RGBA8, grande.width, grande.height,
            BitmapAlphaMode.PREMULTIPLIED)

        async def _ocr():
            return await self.motor.recognize_async(mapa)

        resultado = self.bucle.run_until_complete(_ocr())
        lineas = []
        for linea in resultado.lines:
            grupo = []
            for palabra in linea.words:
                r = palabra.bounding_rect
                caja = (palabra.text, x0 + r.x / escala, y0 + r.y / escala, r.width / escala, r.height / escala)
                # Parte la linea si hay un hueco grande: son textos de tarjetas distintas.
                if grupo and caja[1] - (grupo[-1][1] + grupo[-1][3]) > 2.5 * max(caja[4], grupo[-1][4]):
                    lineas.append(self._unir(grupo))
                    grupo = []
                grupo.append(caja)
            if grupo:
                lineas.append(self._unir(grupo))
        return [l for l in lineas if l.norm]

    @staticmethod
    def _unir(grupo):
        texto = " ".join(g[0] for g in grupo)
        x0 = min(g[1] for g in grupo)
        y0 = min(g[2] for g in grupo)
        x1 = max(g[1] + g[3] for g in grupo)
        y1 = max(g[2] + g[4] for g in grupo)
        return Linea(texto, normalizar(texto), x0, y0, x1 - x0, y1 - y0)


def fusionar(lineas):
    """Junta varias lecturas quitando los textos repetidos (se queda con el mas largo)."""
    resultado = []
    for l in sorted(lineas, key=lambda l: len(l.norm), reverse=True):
        repetida = False
        for k in resultado:
            ix = min(l.x + l.w, k.x + k.w) - max(l.x, k.x)
            iy = min(l.y + l.h, k.y + k.h) - max(l.y, k.y)
            if ix > 0 and iy > 0 and ix * iy > 0.5 * min(l.w * l.h, k.w * k.h):
                repetida = True
                break
        if not repetida:
            resultado.append(l)
    return resultado


# ----------------------------------------------------------------------------
# Detector de la etiqueta GRATIS por su forma
# ----------------------------------------------------------------------------
MARGEN_PLANTILLA = 3   # pixeles negros alrededor del texto dentro de la plantilla


@dataclass
class Etiqueta:
    """Una etiqueta GRATIS encontrada: caja del texto en pixeles de la ventana."""
    x: int
    y: int
    w: int
    h: int
    parecido: float
    nombre: str = ""

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2


def mascara_blanca(imagen):
    import numpy as np
    return np.asarray(imagen.convert("RGB")).min(axis=2) >= UMBRAL_BLANCO


class DetectorGratis:
    def __init__(self, alto_ventana):
        import numpy as np
        from PIL import Image
        self.np = np
        self.plantillas = []
        factor = alto_ventana / 1080.0
        for filas in PLANTILLAS_GRATIS_1080:
            a = np.array([[c == "#" for c in fila] for fila in filas], dtype=np.float32)
            if abs(factor - 1.0) > 0.02:   # otra resolucion: se escala (aproximado)
                im = Image.fromarray((a * 255).astype(np.uint8)).resize(
                    (max(8, round(a.shape[1] * factor)), max(4, round(a.shape[0] * factor))), Image.LANCZOS)
                a = (np.asarray(im) > 127).astype(np.float32)
            self.plantillas.append(a)
        self.exacta = abs(factor - 1.0) <= 0.02
        self._nucleos = {}

    def aprender(self, mascara, x0, y0, x1, y1):
        """Anade como plantilla nueva el texto blanco dentro de la caja dada."""
        np = self.np
        sub = mascara[max(0, y0):y1, max(0, x0):x1]
        ys, xs = np.where(sub)
        if len(ys) < 20:
            return False
        ty0, ty1 = max(0, y0) + ys.min(), max(0, y0) + ys.max() + 1
        tx0, tx1 = max(0, x0) + xs.min(), max(0, x0) + xs.max() + 1
        alto, ancho = ty1 - ty0, tx1 - tx0
        if not (6 <= alto <= 60 and 3.5 * alto <= ancho <= 7.5 * alto):
            return False
        m = MARGEN_PLANTILLA
        if ty0 - m < 0 or tx0 - m < 0 or ty1 + m > mascara.shape[0] or tx1 + m > mascara.shape[1]:
            return False
        nueva = mascara[ty0 - m:ty1 + m, tx0 - m:tx1 + m].astype(np.float32)
        for p in self.plantillas:
            if p.shape == nueva.shape and float((p == nueva).mean()) >= 0.97:
                return False
        self.plantillas.append(nueva)
        self._nucleos = {}
        return True

    def buscar(self, mascara, umbral=UMBRAL_PLANTILLA):
        """Devuelve [(parecido, x, y, w, h)] de cada sitio con la forma de GRATIS."""
        np = self.np
        H, W = mascara.shape
        F = np.fft.rfft2(mascara.astype(np.float32), s=(H, W))
        candidatos = []
        for i, p in enumerate(self.plantillas):
            h, w = p.shape
            if h > H or w > W:
                continue
            clave = (i, H, W)
            if clave not in self._nucleos:
                self._nucleos[clave] = np.fft.rfft2((2.0 * p - 1.0)[::-1, ::-1], s=(H, W))
            c = np.fft.irfft2(F * self._nucleos[clave], s=(H, W))[h - 1:, w - 1:]
            punt = (c + (p.size - p.sum())) / p.size
            ys, xs = np.where(punt >= umbral)
            m = MARGEN_PLANTILLA
            candidatos += [(float(punt[y, x]), int(x) + m, int(y) + m, w - 2 * m, h - 2 * m)
                           for y, x in zip(ys, xs)]
        candidatos.sort(reverse=True)
        elegidos = []
        for c in candidatos:
            if all(abs(c[1] - e[1]) > c[3] // 2 or abs(c[2] - e[2]) > c[4] // 2 for e in elegidos):
                elegidos.append(c)
        return elegidos


# ----------------------------------------------------------------------------
# Reglas: que se puede tocar y que no
# ----------------------------------------------------------------------------
RE_DECIMALES = re.compile(r"\d[.,]\d{2}(?!\d)")
RE_MONEDA = re.compile(r"\b(MXN|USD|EUR|ARS|COP|CLP|PEN|BRL)\b")
RE_SIMBOLO = re.compile(r"[$€]\s?\d|\d\s?[$€]")   # el simbolo solo cuenta pegado a un numero


def es_cabecera_prohibida(linea):
    n = linea.norm
    return (("OFERTAS" in n and "LOTES" in n)
            or ("PASES" in linea.palabras and "FORTNITE" in n)
            or "SUSCRIPCION" in n)


def es_dinero_real(linea):
    return bool(RE_MONEDA.search(linea.norm) or RE_SIMBOLO.search(linea.texto)
                or RE_DECIMALES.search(linea.texto))


def es_etiqueta_gratis(linea):
    return linea.norm in ETIQUETAS_GRATIS


def sin_contador_fps(lineas, ancho, alto):
    """Quita el contador de FPS de la esquina inferior izquierda: el OCR lo lee como
    "108 $" o parecido y no es un precio."""
    return [l for l in lineas
            if not (l.x < 0.13 * ancho and 0.905 * alto < l.cy < 0.95 * alto) and "FPS" not in l.palabras]


def limite_prohibido(lineas):
    """Devuelve (y_limite, motivo, es_el_final).

    De y_limite hacia abajo no se toca nada. es_el_final es True solo si se ve el titulo
    de una seccion prohibida (Ofertas y lotes / Club de Fortnite y pases): ahi termina el
    recorrido. Un precio en dinero real sin titulo a la vista prohibe toda esa pantalla,
    pero no termina el recorrido (el OCR a veces lee simbolos que no estan).
    """
    cabeceras = [l for l in lineas if es_cabecera_prohibida(l)]
    dinero = [l for l in lineas if es_dinero_real(l)]
    limite, motivo = float("inf"), ""
    if cabeceras:
        primera = min(cabeceras, key=lambda l: l.y)
        limite, motivo = primera.y, f'vi la seccion "{primera.texto}"'
    if dinero:
        primero = min(dinero, key=lambda l: l.y)
        if primero.y < limite:
            limite, motivo = 0, f'hay un precio en dinero real en pantalla ("{primero.texto}")'
    return limite, motivo, bool(cabeceras)


def texto_de_boton(linea):
    """Texto del boton sin el icono que a veces el OCR lee delante ("e COMPRAR" -> "COMPRAR")."""
    palabras = linea.palabras
    while len(palabras) > 1 and len(palabras[0]) <= 2:
        palabras = palabras[1:]
    return " ".join(palabras)


def buscar_boton(lineas, alto=0, palabras=None):
    """Linea cuyo texto es EXACTAMENTE uno de los dados (por defecto solo COMPRAR).

    "CANCELAR COMPRA", "COMPRAR COMO REGALO" u "OBTENER PAVOS" nunca coinciden.
    """
    palabras = palabras or PALABRAS_BOTON
    candidatos = [(palabras.index(texto_de_boton(l)), -l.h, i) for i, l in enumerate(lineas)
                  if texto_de_boton(l) in palabras and l.cy >= 0.13 * alto]
    return lineas[min(candidatos)[2]] if candidatos else None


def revisar_detalle(lineas, ancho, alto):
    """Decide que hacer en la pantalla de un articulo.

    Devuelve (veredicto, boton, motivo) con veredicto en:
      "comprar"   -> precio GRATIS + boton COMPRAR, nada de dinero real
      "ya_tienes" -> dice LO TIENES
      "no"        -> no cumple; no se toca
    """
    lineas = sin_contador_fps(lineas, ancho, alto)
    dinero = [l for l in lineas if es_dinero_real(l)]
    if dinero:
        return "no", None, f'la pantalla muestra dinero real ("{dinero[0].texto}")'
    if any(l.norm == "LO TIENES" for l in lineas):
        return "ya_tienes", None, ""
    precios = [l for l in lineas if es_etiqueta_gratis(l)]
    if not precios:
        return "no", None, "el precio del articulo no dice GRATIS"
    boton = buscar_boton(lineas, alto)
    if boton is None:
        return "no", None, "no encontre el boton COMPRAR"
    # El precio GRATIS tiene que estar justo encima del boton COMPRAR.
    if not any(0 < boton.cy - p.cy < 0.22 * alto and abs(p.x - boton.x) < 0.25 * ancho for p in precios):
        return "no", None, "el precio GRATIS no esta junto al boton COMPRAR"
    return "comprar", boton, ""


def leer_saldo(lineas, ancho, alto):
    """Pavos que muestra la esquina superior derecha, o None si no se pudo leer."""
    for l in sorted(lineas, key=lambda l: -l.x):
        if l.cy < 0.1 * alto and l.x > 0.6 * ancho:
            m = re.search(r"(\d[\d.,]*)\s*$", l.texto)
            if m:
                digitos = re.sub(r"\D", "", m.group(1))
                if digitos:
                    return int(digitos)
    return None


def estado_de(abajo, medio):
    """Que pantalla es, segun los textos de la franja de abajo y de la franja media."""
    if any("ADQUIRIDO" in l.norm for l in medio):
        return "adquirido"
    normas = [l.norm for l in abajo]
    if any("APOYA A UN CREADOR" in n or "SOBRE LA TIENDA" in n for n in normas):
        return "tienda"
    if any("VOLVER" in l.palabras for l in abajo):
        return "detalle"
    if "OBTENER" in normas and "EQUIPAR" in normas:
        return "adquirido"
    return "otro"


def leer_estado(lector, imagen):
    """Devuelve (estado, textos_de_abajo). Lee la franja de abajo de varias formas porque
    el lector de Windows a veces no ve un texto que si esta."""
    w, h = imagen.size
    abajo = lector.leer_recorte(imagen, (0, 0.86 * h, w, h))
    medio = lector.leer_recorte(imagen, (0, 0.22 * h, 0.62 * w, 0.44 * h))
    e = estado_de(abajo, medio)
    if e == "otro":
        abajo = fusionar(abajo + lector.leer_recorte(imagen, (0, 0.92 * h, w, h))
                         + lector.leer_recorte(imagen, (0.4 * w, 0.92 * h, w, h), escala=3.0))
        e = estado_de(abajo, medio)
    if e == "otro":
        todo = lector.leer(imagen, bandas=(1, 2, 3))
        abajo = fusionar(abajo + [l for l in todo if l.cy > 0.86 * h])
        e = estado_de(abajo, medio + [l for l in todo if 0.2 * h < l.cy < 0.45 * h])
    return e, abajo


# ----------------------------------------------------------------------------
# Lectura de un cuadro de la tienda
# ----------------------------------------------------------------------------
@dataclass
class Cuadro:
    gratis: list          # Etiqueta confirmadas y reclamables
    descartadas: list     # (Etiqueta, motivo)
    dudosas: list         # (Etiqueta, lo que leyo el OCR): tienen forma de GRATIS pero no se confirmo
    zona_prohibida: bool  # hay algo prohibido en pantalla (titulo de seccion o dinero real)
    es_el_final: bool     # se ve el titulo de una seccion prohibida: aqui termina el recorrido
    motivo_alto: str
    lineas: list


class Analizador:
    def __init__(self, lector, alto_ventana):
        self.lector = lector
        self.detector = DetectorGratis(alto_ventana)
        self.f = alto_ventana / 1080.0

    def confirmar(self, imagen, e):
        """Lee un recorte ajustado a la etiqueta. Devuelve ("gratis"|"precio"|"ilegible", texto)."""
        f = self.f
        lineas = self.lector.leer_recorte(
            imagen, (e.x - 11 * f, e.y - 9 * f, e.x + e.w + 150 * f, e.y + e.h + 9 * f), escala=3.0)
        texto = " / ".join(l.texto for l in lineas)
        if len(lineas) == 1 and es_etiqueta_gratis(lineas[0]):
            return "gratis", texto
        if any(re.search(r"\d", l.texto) or es_dinero_real(l) for l in lineas):
            return "precio", texto
        return "ilegible", texto

    def nombre(self, imagen, e):
        f = self.f
        lineas = self.lector.leer_recorte(
            imagen, (e.x - 11 * f, e.y - 41 * f, e.x + 246 * f, e.y - 1 * f), escala=3.0)
        buenas = [l for l in lineas if not l.norm.startswith("DESAPARECER") and len(l.norm) >= 2]
        if not buenas:
            return "(sin nombre)"
        return min(buenas, key=lambda l: l.x).texto   # el texto pegado al borde izquierdo de la tarjeta

    def etiquetas(self, imagen, mascara=None, lineas=None):
        """Todas las etiquetas con forma de GRATIS, cada una con su confirmacion por OCR."""
        mascara = mascara_blanca(imagen) if mascara is None else mascara
        alto = imagen.height
        salida = []
        for parecido, x, y, w, h in self.detector.buscar(mascara):
            if not (0.14 * alto <= y <= 0.96 * alto):
                continue  # barra de arriba o borde de abajo: ahi no hay tarjetas
            e = Etiqueta(x, y, w, h, parecido)
            salida.append((e,) + self.confirmar(imagen, e))
        # Red de seguridad: un GRATIS que el OCR lea y la plantilla no haya visto
        # (otra resolucion u otro dibujado). Si el recorte lo confirma, se aprende su forma.
        for l in lineas or []:
            if not es_etiqueta_gratis(l) or not (0.14 * alto <= l.y <= 0.96 * alto):
                continue
            if any(abs(l.cx - e.cx) < 25 * self.f and abs(l.cy - e.cy) < 15 * self.f for e, _, _ in salida):
                continue
            e = Etiqueta(int(l.x), int(l.y), int(l.w), int(l.h), 0.0)
            veredicto, texto = self.confirmar(imagen, e)
            if veredicto == "gratis" and l.h <= 22 * self.f:
                self.detector.aprender(mascara, int(l.x) - 4, int(l.y) - 4, int(l.x + l.w) + 4, int(l.y + l.h) + 4)
                salida.append((e, veredicto, texto))
        return salida

    def analizar(self, imagen, con_nombres=True):
        mascara = mascara_blanca(imagen)
        lineas = sin_contador_fps(self.lector.leer(imagen), imagen.width, imagen.height)
        limite, motivo, final = limite_prohibido(lineas)
        gratis, descartadas, dudosas = [], [], []
        for e, veredicto, texto in self.etiquetas(imagen, mascara, lineas):
            if e.y + e.h >= limite:
                descartadas.append((e, "esta en la zona de dinero real"))
            elif veredicto == "gratis":
                gratis.append(e)
            elif veredicto == "precio":
                descartadas.append((e, f'el recorte tiene numeros: "{texto}"'))
            else:
                dudosas.append((e, texto))
        gratis.sort(key=lambda e: (round(e.y / max(8, e.h * 2)), e.x))
        if con_nombres:
            for e in gratis:
                e.nombre = self.nombre(imagen, e)
        return Cuadro(gratis, descartadas, dudosas, limite != float("inf"), final, motivo, lineas)


# ----------------------------------------------------------------------------
# Registro
# ----------------------------------------------------------------------------
class Registro:
    def __init__(self, guardar=True):
        self.carpeta = None
        self.archivo = None
        self.n = 0
        if guardar:
            self.carpeta = CARPETA_REGISTROS / dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
            self.carpeta.mkdir(parents=True, exist_ok=True)
            self.archivo = open(self.carpeta / "registro.txt", "w", encoding="utf-8")

    def __call__(self, mensaje):
        linea = f"[{dt.datetime.now():%H:%M:%S}] {mensaje}"
        print(linea, flush=True)
        if self.archivo:
            self.archivo.write(linea + "\n")
            self.archivo.flush()

    def captura(self, imagen, lineas, etiqueta):
        """Guarda la imagen y lo que leyo el OCR, para poder ajustar despues."""
        if not self.carpeta:
            return
        self.n += 1
        base = f"{self.n:03d}_{etiqueta}"
        try:
            imagen.convert("RGB").save(self.carpeta / f"{base}.jpg", quality=80)
            with open(self.carpeta / f"{base}.txt", "w", encoding="utf-8") as f:
                for l in sorted(lineas or [], key=lambda l: (l.y, l.x)):
                    f.write(f"{int(l.x):5d} {int(l.y):5d} h={int(l.h):3d}  {l.texto}\n")
        except OSError:
            pass
        if self.archivo:
            self.archivo.write(f"           (captura {base})\n")
            self.archivo.flush()


def pitido(tipo):
    try:
        import winsound
        for f, d in {"inicio": [(880, 120)], "fin": [(660, 120), (990, 200)],
                     "error": [(330, 350)]}[tipo]:
            winsound.Beep(f, d)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# El recorrido
# ----------------------------------------------------------------------------
class Saqueo:
    def __init__(self, simular, desde_aqui=False, maximo=0):
        import mss
        self.simular = simular
        self.desde_aqui = desde_aqui
        self.maximo = maximo       # 0 = sin limite de reclamos
        self.lector = Lector()
        self.sct = (getattr(mss, "MSS", None) or mss.mss)()
        self.log = Registro()
        self.analizador = None
        self.origen = (0, 0)
        self.tam = (1920, 1080)
        self.reclamados = []       # nombres confirmados
        self.ya_tenias = []        # al abrirlos ya decian LO TIENES
        self.fallidos = {}         # nombre -> veces que fallo
        self.dudosas_vistas = 0
        self.bloqueadas = 0
        self.sin_resolver = 0
        self.llego_al_final = False
        self.vistos = []           # simulacion: nombres en orden
        self.fallos_seguidos = 0
        self.sin_abrir_seguidos = 0
        self.saldo = None
        self.detalles_guardados = 0

    # --- captura y estado -------------------------------------------------
    def capturar(self):
        from PIL import Image
        x, y, w, h = exigir_fortnite()
        toma = self.sct.grab({"left": x, "top": y, "width": w, "height": h})
        self.origen, self.tam = (x, y), (w, h)
        return Image.frombytes("RGB", toma.size, toma.bgra, "raw", "BGRX")

    def _zona(self, mascara, completa=False):
        w, h = self.tam
        x1 = 0.68 if completa else 0.40
        return mascara[int(0.14 * h):int(0.95 * h), int(0.10 * w):int(x1 * w)]

    def _cambio(self, m1, m2, completa=False):
        a, b = self._zona(m1, completa), self._zona(m2, completa)
        if a.shape != b.shape:
            return 1.0
        return float((a ^ b).sum()) / float(a.sum() + b.sum() + 1)

    def capturar_quieta(self, intentos=14):
        """Captura cuando la tienda dejo de moverse (dos capturas seguidas iguales)."""
        imagen = self.capturar()
        m = mascara_blanca(imagen)
        for _ in range(intentos):
            dormir(0.2)
            imagen2 = self.capturar()
            m2 = mascara_blanca(imagen2)
            if self._cambio(m, m2) < 0.03:
                return imagen2, m2
            imagen, m = imagen2, m2
        return imagen, m

    def estado(self, imagen):
        return leer_estado(self.lector, imagen)

    def esperar_estado(self, deseados, segundos, cada=0.3):
        """Espera hasta que la pantalla sea una de 'deseados'. Devuelve (estado, imagen, abajo)."""
        fin = time.perf_counter() + segundos
        while True:
            imagen = self.capturar()
            e, abajo = self.estado(imagen)
            if e in deseados or time.perf_counter() >= fin:
                return e, imagen, abajo
            dormir(cada)

    def a_pantalla(self, x, y):
        return int(self.origen[0] + x), int(self.origen[1] + y)

    SITIOS = [(0.78, 0.48), (0.0927, 0.50)]   # derecha y hueco izquierdo: nunca encima de una tarjeta

    def aparcar(self, sitio=0):
        """Deja el raton fuera de las tarjetas, donde la rueda si mueve la tienda."""
        exigir_fortnite()
        fx, fy = self.SITIOS[sitio % len(self.SITIOS)]
        mover_raton(*self.a_pantalla(self.tam[0] * fx, self.tam[1] * fy))

    # --- reclamar una tarjeta ---------------------------------------------
    def _gratis_bajo_raton(self, imagen, mx, my):
        """Etiqueta GRATIS confirmada de la tarjeta que esta bajo el raton, o None."""
        f = self.analizador.f
        for e, veredicto, _ in self.analizador.etiquetas(imagen):
            if veredicto == "gratis" and abs(e.cx - mx) <= 45 * f and -50 * f <= e.cy - my <= 14 * f:
                return e
        return None

    def reclamar(self, etiqueta):
        """Intenta reclamar la tarjeta. Devuelve "ok", "ya", "sin_abrir" o "fallo"."""
        log = self.log
        nombre = etiqueta.nombre
        mx, my = etiqueta.cx, etiqueta.cy
        exigir_fortnite()
        mover_raton(*self.a_pantalla(mx, my))
        dormir(0.45)
        imagen, _ = self.capturar_quieta()
        # Con el raton ya encima y la tienda quieta: bajo el raton tiene que haber un GRATIS.
        if self._gratis_bajo_raton(imagen, mx, my) is None:
            return "sin_abrir"   # la tienda se movio al pasar el raton; se vuelve a mirar
        if limite_prohibido(sin_contador_fps(self.lector.leer(imagen), *imagen.size))[0] <= my:
            return "sin_abrir"
        exigir_fortnite()
        pulsar_raton()
        dormir(0.5)
        estado, imagen, _ = self.esperar_estado({"detalle"}, 2.2)
        if estado == "otro":
            estado, imagen, _ = self.esperar_estado({"detalle", "tienda"}, 8.0)
        if estado != "detalle":
            if estado != "tienda":
                self.log.captura(imagen, None, "pantalla_rara_tras_clic")
                raise Abortar(f'tras el clic en "{nombre}" aparecio una pantalla que no conozco.')
            return "sin_abrir"   # el primer clic solo acomodo la fila; se repite

        log(f'Abri "{nombre}".')
        dormir(0.5)
        imagen = self.capturar()
        w, h = imagen.size
        lineas = self.lector.leer(imagen, bandas=(1, 2, 3))
        veredicto, boton, motivo = revisar_detalle(lineas, w, h)
        if self.detalles_guardados < 3 or veredicto == "no":
            self.detalles_guardados += 1
            self.log.captura(imagen, lineas, "articulo")
        saldo_antes = leer_saldo(lineas, w, h)
        if veredicto == "ya_tienes":
            log("   Ya lo tenias.")
            self.volver_a_tienda()
            return "ya"
        if veredicto == "no":
            log(f"   NO reclamo: {motivo}.")
            self.volver_a_tienda()
            return "fallo"

        adquirido = False
        for intento, mantener in enumerate((MANTENER_BOTON, MANTENER_BOTON + 1.0)):
            exigir_fortnite()
            mover_raton(*self.a_pantalla(boton.cx, boton.cy))
            dormir(0.25)
            pulsar_raton(mantener)
            estado, imagen, abajo = self.esperar_estado({"adquirido"}, 7.0)
            if estado == "otro":
                estado, imagen, abajo = self.esperar_estado({"adquirido", "detalle"}, 8.0)
            if estado == "adquirido":
                adquirido = True
                break
            if estado != "detalle":
                self.log.captura(imagen, None, "pantalla_rara_tras_comprar")
                raise Abortar(f'tras mantener COMPRAR en "{nombre}" aparecio una pantalla que no conozco.')
            # sigue en el articulo: se revisa de nuevo antes de un segundo intento
            lineas = self.lector.leer(imagen, bandas=(1, 2, 3))
            veredicto, boton, motivo = revisar_detalle(lineas, w, h)
            if veredicto != "comprar":
                break
        if adquirido:
            self.cerrar_adquirido(nombre)
            estado, imagen, _ = self.esperar_estado({"detalle", "tienda"}, 8.0)
        dormir(0.4)
        imagen = self.capturar()
        estado, _ = self.estado(imagen)
        confirmado = False
        if estado == "detalle":
            lineas = self.lector.leer(imagen, bandas=(1, 2, 3))
            confirmado = any(l.norm == "LO TIENES" for l in lineas)
            saldo_despues = leer_saldo(lineas, w, h)
            if saldo_antes is not None and saldo_despues is not None:
                if saldo_despues < saldo_antes:
                    self.log.captura(imagen, lineas, "SALDO_BAJO")
                    raise Abortar(f'el saldo de pavos bajo de {saldo_antes} a {saldo_despues} al reclamar '
                                  f'"{nombre}". Puedes deshacerlo con CANCELAR COMPRA en ese articulo.')
                self.saldo = saldo_despues
        if not (adquirido and confirmado):
            self.log.captura(imagen, None, "no_confirmado")
        self.volver_a_tienda()
        if adquirido and confirmado:
            log(f'   Listo: "{nombre}" ya dice LO TIENES.')
            return "ok"
        if adquirido:
            log(f'   "{nombre}" salio como adquirido, pero no pude leer LO TIENES despues.')
            return "ok"
        log(f'   "{nombre}": mantuve COMPRAR pero no aparecio OBJETO ADQUIRIDO.')
        return "fallo"

    def cerrar_adquirido(self, nombre):
        """Cierra la pantalla OBJETO ADQUIRIDO con su boton OBTENER (nunca EQUIPAR)."""
        fin = time.perf_counter() + 25
        while time.perf_counter() < fin:
            imagen = self.capturar()
            estado, abajo = self.estado(imagen)
            if estado != "adquirido":
                return
            boton = buscar_boton(abajo, 0, BOTONES_CERRAR)
            if boton is not None:
                exigir_fortnite()
                mover_raton(*self.a_pantalla(boton.cx, boton.cy))
                dormir(0.2)
                pulsar_raton()
                dormir(1.2)
            else:
                dormir(0.5)
        self.log.captura(self.capturar(), None, "adquirido_sin_cerrar")
        raise Abortar(f'no pude cerrar la pantalla de objeto adquirido de "{nombre}".')

    def volver_a_tienda(self):
        """Sale del articulo con Esc. Solo pulsa Esc si la pantalla muestra VOLVER."""
        for _ in range(4):
            estado, imagen, _ = self.esperar_estado({"tienda", "detalle"}, 6.0)
            if estado == "tienda":
                return
            if estado != "detalle":
                break
            exigir_fortnite()
            pulsar_esc()
            dormir(0.9)
            estado, imagen, _ = self.esperar_estado({"tienda"}, 3.0)
            if estado == "tienda":
                return
        self.log.captura(imagen, None, "no_pude_volver")
        raise Abortar("no pude volver a la tienda despues de abrir un articulo.")

    def subir_al_inicio(self):
        """Sube fila por fila hasta que la tienda ya no se mueve (el juego ignora los giros rapidos)."""
        self.log("Subiendo al inicio de la tienda...")
        previa = mascara_blanca(self.capturar())
        quietos = 0
        for _ in range(300):
            self.aparcar(quietos)
            rueda(1)
            dormir(0.3)
            actual = mascara_blanca(self.capturar())
            if self._cambio(previa, actual, completa=True) < 0.02:
                quietos += 1
                if quietos >= 4:
                    break
            else:
                quietos = 0
            previa = actual
        self.aparcar()
        dormir(0.5)

    # --- una pasada completa ----------------------------------------------
    def pasada(self, numero, subir):
        """Recorre la tienda de arriba abajo. Devuelve (motivo_fin, gratis_vistos)."""
        log = self.log
        self.aparcar()
        estado, imagen, _ = self.esperar_estado({"tienda"}, 6.0)
        if estado == "tienda" and subir:
            self.subir_al_inicio()
            estado, imagen, _ = self.esperar_estado({"tienda"}, 6.0)
        if estado != "tienda":
            claro = max(imagen.convert("L").resize((64, 36)).getdata())
            self.log.captura(imagen, None, "no_es_la_tienda")
            raise Abortar("no veo la tienda en pantalla" + (
                " (la captura sale negra: pon el juego en 'Pantalla completa en ventana')."
                if claro < 12 else ". Entra a la pestana TIENDA antes de empezar."))

        gratis_vistos = 0
        sin_cambio = 0
        self.llego_al_final = False
        self.bloqueadas = 0
        dudosas_antes = self.dudosas_vistas
        omitir = []      # posiciones que ya fallaron en esta pantalla
        motivo_fin = f"llegue al tope de {MAX_PASOS} pasos"
        for paso in range(MAX_PASOS):
            while True:
                imagen, mascara = self.capturar_quieta()
                cuadro = self.analizador.analizar(imagen)
                for e, por_que in cuadro.descartadas:
                    log(f"   Ignoro una etiqueta GRATIS en ({e.x},{e.y}): {por_que}.")
                if cuadro.descartadas and not cuadro.es_el_final:
                    self.bloqueadas += len(cuadro.descartadas)
                    self.log.captura(imagen, cuadro.lineas, "gratis_bloqueado")
                if cuadro.dudosas:
                    self.dudosas_vistas += len(cuadro.dudosas)
                    for e, texto in cuadro.dudosas:
                        log(f'   OJO: en ({e.x},{e.y}) hay algo con forma de GRATIS que no pude confirmar '
                            f'(lei "{texto}"). No lo toco.')
                    self.log.captura(imagen, cuadro.lineas, "dudosa")
                pendientes = [e for e in cuadro.gratis
                              if not any(abs(e.x - ox) < 14 and abs(e.y - oy) < 14 for ox, oy in omitir)
                              and (e.nombre == "(sin nombre)" or self.fallidos.get(e.nombre, 0) < 2)]
                if self.simular:
                    for e in cuadro.gratis:
                        if e.nombre not in self.vistos:
                            self.vistos.append(e.nombre)
                if self.simular or not pendientes:
                    break
                etiqueta = pendientes[0]
                gratis_vistos += 1
                resultado = self.reclamar(etiqueta)
                if resultado == "sin_abrir":
                    gratis_vistos -= 1
                    self.sin_abrir_seguidos += 1
                    if self.sin_abrir_seguidos >= 6:
                        self.log.captura(imagen, cuadro.lineas, "no_abre")
                        raise Abortar(f'hice clic 6 veces en "{etiqueta.nombre}" y no se abre.')
                    continue
                self.sin_abrir_seguidos = 0
                if resultado == "ok":
                    self.reclamados.append(etiqueta.nombre)
                    self.fallos_seguidos = 0
                elif resultado == "ya":
                    self.ya_tenias.append(etiqueta.nombre)
                    omitir.append((etiqueta.x, etiqueta.y))
                else:
                    self.fallidos[etiqueta.nombre] = self.fallidos.get(etiqueta.nombre, 0) + 1
                    omitir.append((etiqueta.x, etiqueta.y))
                    self.fallos_seguidos += 1
                    if self.fallos_seguidos >= MAX_FALLOS_SEGUIDOS:
                        raise Abortar(f"{MAX_FALLOS_SEGUIDOS} fallos seguidos al reclamar. "
                                      "Revisa las capturas de la carpeta registros para ver que paso.")
                self.aparcar()
                dormir(0.3)
                if self.maximo and len(self.reclamados) >= self.maximo:
                    return f"llegue al limite de {self.maximo} reclamos que pediste", -1

            if self.simular:
                gratis_vistos += len(cuadro.gratis)
                log(f"Paso {paso + 1}: {len(cuadro.gratis)} GRATIS"
                    + (f" | {'FIN' if cuadro.es_el_final else 'no toco nada aqui'}: {cuadro.motivo_alto}"
                       if cuadro.zona_prohibida else "")
                    + "".join(f"\n      - {e.nombre}" for e in cuadro.gratis))
            if cuadro.es_el_final:
                motivo_fin = cuadro.motivo_alto
                self.llego_al_final = True
                break

            self.aparcar(sin_cambio)   # si no se movio, se prueba girando la rueda desde otro sitio
            dormir(0.15)
            rueda(-1)
            dormir(ESPERA_SCROLL)
            imagen2, mascara2 = self.capturar_quieta()
            if self._cambio(mascara, mascara2, completa=True) < 0.02:
                sin_cambio += 1
                if sin_cambio >= 4:
                    motivo_fin = "la tienda ya no baja mas (fondo)"
                    break
            else:
                sin_cambio = 0
                omitir = []
        self.sin_resolver = self.bloqueadas + (self.dudosas_vistas - dudosas_antes)
        return motivo_fin, gratis_vistos

    def ejecutar(self):
        log = self.log
        x, y, w, h = exigir_fortnite()
        self.origen, self.tam = (x, y), (w, h)
        self.analizador = Analizador(self.lector, h)
        log(f"Ventana de Fortnite: {w}x{h}. OCR en {self.lector.idioma}. "
            f"Modo: {'SIMULACION (sin clics)' if self.simular else 'REAL'}.")
        if not self.analizador.detector.exacta:
            log("AVISO: la forma de GRATIS esta calibrada para 1920x1080; en esta resolucion "
                "se usa una version escalada y lo que lea el OCR.")
        motivo = ""
        for numero in range(1, MAX_PASADAS + 1):
            antes = len(self.reclamados)
            if numero > 1:
                log(f"--- Pasada {numero}: vuelvo al inicio para comprobar que no quede nada GRATIS ---")
            subir = (SUBIR_AL_INICIO and not self.desde_aqui) or numero > 1
            motivo, vistos = self.pasada(numero, subir)
            nuevos = len(self.reclamados) - antes
            log(f"Pasada {numero} terminada ({motivo}): "
                + (f"{vistos} GRATIS encontrados, " if vistos >= 0 else "") + f"{nuevos} reclamados.")
            if self.simular or vistos <= 0:
                break
        self.quedan = None if (self.simular or vistos < 0) else vistos
        return motivo

    def resumen(self, motivo):
        log = self.log
        log("=" * 60)
        log(f"Termine: {motivo}.")
        if self.simular:
            log(f"SIMULACION: habria reclamado {len(self.vistos)} articulo(s):")
            for n in self.vistos:
                log(f"   - {n}")
        else:
            log(f"Reclamados: {len(self.reclamados)}")
            for n in self.reclamados:
                log(f"   - {n}")
            if self.ya_tenias:
                log(f"Ya los tenias (la tienda aun los mostraba GRATIS): {len(self.ya_tenias)}")
            if self.fallidos:
                log(f"No se pudieron reclamar: {len(self.fallidos)}")
                for n in self.fallidos:
                    log(f"   - {n}")
            quedan = getattr(self, "quedan", None)
            if quedan == 0 and getattr(self, "llego_al_final", False) and not getattr(self, "sin_resolver", 0):
                log("Verificado: la ultima pasada completa, de arriba hasta las secciones de dinero "
                    "real, no encontro ningun GRATIS pendiente.")
            elif quedan == 0 and getattr(self, "sin_resolver", 0):
                log(f"OJO: la ultima pasada dejo {self.sin_resolver} etiqueta(s) GRATIS sin tocar "
                    "(bloqueadas o sin confirmar); hay captura de cada una en el registro.")
            elif quedan == 0:
                log("OJO: la ultima pasada no encontro GRATIS pendientes, pero no llegue a ver las "
                    "secciones finales (Club de Fortnite / Ofertas); revisa el final de la tienda.")
            elif quedan is not None:
                log(f"OJO: en la ultima pasada todavia habia {quedan} GRATIS; vuelve a ejecutarlo.")
            if self.saldo is not None:
                log(f"Saldo de pavos al final: {self.saldo}")
        if self.dudosas_vistas:
            log(f"OJO: {self.dudosas_vistas} etiqueta(s) con forma de GRATIS no se pudieron confirmar "
                "(hay captura en el registro).")
        if self.log.carpeta:
            log(f"Registro guardado en: {self.log.carpeta}")


def analizar_imagenes(rutas):
    """Modo de prueba: dice que haria con capturas guardadas, sin tocar nada."""
    from PIL import Image
    lector = Lector()
    analizadores = {}
    for ruta in rutas:
        imagen = Image.open(ruta).convert("RGB")
        an = analizadores.setdefault(imagen.height, Analizador(lector, imagen.height))
        c = an.analizar(imagen)
        w, h = imagen.size
        print(f"\n=== {Path(ruta).name} ({w}x{h}) pantalla: {leer_estado(lector, imagen)[0]} ===")
        print(f"  GRATIS reclamables: {len(c.gratis)}")
        for e in c.gratis:
            print(f"     clic en ({int(e.cx)},{int(e.cy)}) parecido {e.parecido:.2f}  ->  {e.nombre}")
        for e, por_que in c.descartadas:
            print(f"  GRATIS ignorado en ({e.x},{e.y}): {por_que}")
        for e, texto in c.dudosas:
            print(f'  DUDOSA en ({e.x},{e.y}) parecido {e.parecido:.2f}: lei "{texto}"')
        print(f"  Zona prohibida: {'SI -> ' + c.motivo_alto + (' (aqui termina)' if c.es_el_final else ' (no toca nada y sigue bajando)') if c.zona_prohibida else 'no'}")
        todo = lector.leer(imagen, bandas=(1, 2, 3))
        veredicto, boton, motivo = revisar_detalle(todo, w, h)
        print(f"  (como pantalla de articulo) {veredicto}{': ' + motivo if motivo else ''}"
              f"{' | boton en (%d,%d)' % (boton.cx, boton.cy) if boton else ''} | saldo: {leer_saldo(todo, w, h)}")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Reclama lo GRATIS de la tienda de Fortnite.")
    ap.add_argument("--simular", action="store_true", help="recorre y reporta sin hacer clics")
    ap.add_argument("--desde-aqui", action="store_true",
                    help="empieza donde este la tienda, sin subir al inicio")
    ap.add_argument("--auto", action="store_true",
                    help="trae Fortnite al frente y empieza solo, sin esperar F8")
    ap.add_argument("--max", type=int, default=0, metavar="N",
                    help="se detiene despues de reclamar N articulos (para probar)")
    ap.add_argument("--imagen", nargs="+", help="analiza capturas guardadas en vez de la pantalla")
    args = ap.parse_args()

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

    if args.imagen:
        analizar_imagenes(args.imagen)
        return 0

    try:
        saqueo = Saqueo(args.simular, args.desde_aqui, args.max)
    except Abortar as e:
        print(f"ERROR: {e}")
        return 1
    log = saqueo.log
    print("=" * 60)
    print(" SAQUEO DE TIENDA" + ("  [SIMULACION: no hace clics]" if args.simular else ""))
    print("=" * 60)
    if args.auto:
        if not enfocar_fortnite():
            print("ERROR: no encontre la ventana de Fortnite abierta.")
            return 1
    else:
        print(" 1. Abre Fortnite y entra a la TIENDA.")
        print(f" 2. Pulsa {NOMBRE_TECLA_INICIO} para empezar.")
        print(f" 3. No muevas el raton mientras trabaja. {NOMBRE_TECLA_PARAR} lo detiene.")
        print("=" * 60)
        try:
            while True:
                while not tecla_pulsada(TECLA_INICIO):
                    time.sleep(0.03)
                if ventana_fortnite() is not None:
                    break
                print(f"Pulsaste {NOMBRE_TECLA_INICIO} pero Fortnite no es la ventana activa. "
                      "Haz clic en el juego y vuelve a pulsarla.")
                pitido("error")
                while tecla_pulsada(TECLA_INICIO):
                    time.sleep(0.03)
        except KeyboardInterrupt:
            return 0

    pitido("inicio")
    codigo = 0
    try:
        motivo = saqueo.ejecutar()
        saqueo.resumen(motivo)
        pitido("fin")
    except Detenido:
        saqueo.resumen(f"lo detuviste con {NOMBRE_TECLA_PARAR}")
        pitido("fin")
    except Abortar as e:
        saqueo.resumen(f"ME DETUVE POR SEGURIDAD: {e}")
        pitido("error")
        codigo = 2
    except KeyboardInterrupt:
        saqueo.resumen("lo cerraste con Ctrl+C")
    except Exception as e:  # cualquier error inesperado: parar sin tocar nada mas
        import traceback
        log(f"Error inesperado: {e!r}")
        log(traceback.format_exc())
        saqueo.resumen("error inesperado")
        pitido("error")
        codigo = 3
    return codigo


if __name__ == "__main__":
    sys.exit(main())
