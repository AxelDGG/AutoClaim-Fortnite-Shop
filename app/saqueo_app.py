# -*- coding: utf-8 -*-
"""
Saqueo de tienda - ventana con dos botones: Iniciar y Parar.

Es solo la cara del programa. Todo lo que mira la pantalla y hace clic sigue estando en
saqueo_tienda.py (carpeta de arriba), que aqui se usa tal cual, sin copiarlo ni tocarlo.

    python saqueo_app.py                        -> abre la ventana
    python saqueo_app.py --autoprueba [archivo] -> se prueba a si mismo SIN abrir ninguna
                                                   ventana ni tocar el juego; escribe el
                                                   resultado en el archivo y sale con 0 o 1
"""
import ctypes
import os
import queue
import re
import sys
import threading
import time
import traceback
from pathlib import Path

NOMBRE = "Saqueo de tienda"
MUTEX = "SaqueoTienda.Unica"          # el instalador lo usa para saber si la app esta abierta
CONGELADO = bool(getattr(sys, "frozen", False))
AQUI = Path(__file__).resolve().parent

MENSAJE_LISTO = ""                     # en reposo la tarjeta no dice nada: titulo y botones
MENSAJE_SIN_FORTNITE = "Abre Fortnite y entra a la tienda."
MENSAJE_TRABAJANDO = "Trabajando… no muevas el ratón."
MENSAJE_PAUSA = "En pausa. Pulsa Parar para detener o vuelve a Fortnite para seguir."
MAX_LINEAS = 400                      # lineas del registro que se conservan en memoria

s = None                              # el modulo saqueo_tienda; lo pone cargar_saqueo()


def cargar_saqueo():
    global s
    if s is None:
        if not CONGELADO:             # en el .exe ya viene dentro; aqui esta en la carpeta de arriba
            sys.path.insert(0, str(AQUI.parent))
        import saqueo_tienda
        s = saqueo_tienda
    return s


def recurso(nombre):
    """Ruta de un archivo que viaja con la app (icono, captura de la autoprueba)."""
    if CONGELADO:
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / nombre
    if nombre.startswith("pruebas_capturas"):
        return AQUI.parent / nombre
    return AQUI / nombre


# ----------------------------------------------------------------------------
# Carpeta de registros: en Documentos, nunca junto al ejecutable
# ----------------------------------------------------------------------------
def carpeta_documentos():
    """Documentos del usuario (aunque este movida a OneDrive)."""
    try:
        class GUID(ctypes.Structure):
            _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16),
                        ("d", ctypes.c_ubyte * 8)]

        documentos = GUID(0xFDD39AD0, 0x238F, 0x46AF,
                          (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
        shell32 = ctypes.WinDLL("shell32")
        ole32 = ctypes.WinDLL("ole32")
        shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(GUID), ctypes.c_uint32, ctypes.c_void_p,
                                                 ctypes.POINTER(ctypes.c_void_p)]
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long
        ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        puntero = ctypes.c_void_p()
        if shell32.SHGetKnownFolderPath(ctypes.byref(documentos), 0, None, ctypes.byref(puntero)) == 0:
            ruta = ctypes.wstring_at(puntero.value)
            ole32.CoTaskMemFree(puntero)
            if ruta:
                return Path(ruta)
    except Exception:
        pass
    return Path.home() / "Documents"


def carpeta_registros(crear=True):
    """Primera carpeta donde de verdad se puede escribir. Con crear=False no toca el disco."""
    candidatas = [carpeta_documentos() / NOMBRE / "registros"]
    if os.environ.get("LOCALAPPDATA"):
        candidatas.append(Path(os.environ["LOCALAPPDATA"]) / "SaqueoTienda" / "registros")
    if not crear:
        return candidatas[0]
    for carpeta in candidatas:
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            prueba = carpeta / ".prueba_de_escritura"
            prueba.write_text("ok", encoding="utf-8")
            prueba.unlink()
            return carpeta
        except OSError:
            continue
    return candidatas[0]


# ----------------------------------------------------------------------------
# Lo que el programa imprime va a la ventana
# ----------------------------------------------------------------------------
class Salida:
    """Sustituto de sys.stdout: cada linea completa se manda a la cola de la ventana."""
    encoding = "utf-8"

    def __init__(self, cola, original=None):
        self.cola = cola
        self.original = original
        self._resto = ""
        self._candado = threading.Lock()

    def write(self, texto):
        if not isinstance(texto, str):
            texto = str(texto)
        if self.original is not None:
            try:
                self.original.write(texto)
            except Exception:
                pass
        with self._candado:
            *lineas, self._resto = (self._resto + texto).split("\n")
        for linea in lineas:
            self.cola.put(("linea", linea.rstrip("\r")))
        return len(texto)

    def flush(self):
        if self.original is not None:
            try:
                self.original.flush()
            except Exception:
                pass

    def isatty(self):
        return False


def conectar_salida(cola):
    sys.stdout = Salida(cola, sys.stdout)
    sys.stderr = Salida(cola, sys.stderr)


# ----------------------------------------------------------------------------
# Motor: el hilo que hace el trabajo
# ----------------------------------------------------------------------------
def ventana_propia_al_frente():
    """True si la ventana activa de Windows es de esta app (el usuario volvio a ella)."""
    try:
        u = ctypes.WinDLL("user32")
        u.GetForegroundWindow.restype = ctypes.c_void_p
        u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        pid = ctypes.c_uint32(0)
        u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
        return pid.value == os.getpid()
    except Exception:
        return False


def cuantos(saqueo):
    n = len(getattr(saqueo, "reclamados", []) or [])
    return "1 artículo reclamado" if n == 1 else f"{n} artículos reclamados"


class Motor:
    """Un unico hilo de trabajo para toda la vida de la app.

    El lector de texto de Windows y la captura de pantalla se quedan ligados al hilo que
    los usa por primera vez, asi que todas las corridas se hacen siempre en el mismo.
    La ventana solo recibe mensajes por la cola: ("linea"|"estado"|"minimizar"|"fin", dato).
    """

    def __init__(self, cola):
        self.cola = cola
        self.trabajando = False       # desde que se pulsa Iniciar hasta el mensaje final
        self.en_corrida = False       # desde que Fortnite quedo al frente hasta que termina
        self._pausa_hasta = 0.0
        self._parar = threading.Event()
        self._tareas = queue.Queue()
        # Parar: saqueo_tienda.dormir() pregunta por la tecla de parar a cada instante.
        # Se sustituye esa pregunta por una que tambien dice "si" cuando se pulso el boton.
        # F9 sigue funcionando porque para todo lo demas se consulta la funcion original.
        self._tecla_original = s.tecla_pulsada
        s.tecla_pulsada = self._tecla_pulsada
        # Foco: si otra ventana tapa el juego, saqueo_tienda trae Fortnite al frente por su
        # cuenta. Cuando esa ventana es la de esta app, es el usuario que vino a mirar o a
        # pulsar Parar: no se le quita de delante; la corrida espera (y sin Fortnite al frente
        # saqueo_tienda no envia nada).
        self._enfocar_original = s.enfocar_fortnite
        s.enfocar_fortnite = self._enfocar
        threading.Thread(target=self._bucle, name="saqueo", daemon=True).start()

    def _tecla_pulsada(self, vk):
        if vk == s.TECLA_PARAR and self._parar.is_set():
            return True
        return self._tecla_original(vk)

    def _enfocar(self):
        if self.en_corrida and ventana_propia_al_frente():
            self._pausa_hasta = time.monotonic() + 2.5
            return False
        return self._enfocar_original()

    @property
    def en_pausa(self):
        return self.en_corrida and time.monotonic() < self._pausa_hasta

    def _bucle(self):
        while True:
            tarea = self._tareas.get()
            try:
                tarea()
            except BaseException:
                traceback.print_exc()

    def encargar(self, funcion):
        self._tareas.put(funcion)

    def iniciar(self):
        if self.trabajando:
            return False
        self.trabajando = True
        self._parar.clear()
        self._tareas.put(self._corrida)
        return True

    def parar(self):
        self._parar.set()

    def _corrida(self):
        final = "Error inesperado."
        try:
            final = self._correr()
        except Exception as e:
            print(f"Error inesperado: {e!r}")
            print(traceback.format_exc())
            final = f"Error inesperado: {e}"
        finally:
            self.en_corrida = False
            self.trabajando = False
            self.cola.put(("fin", final))

    def _correr(self):
        self.cola.put(("estado", "Buscando la ventana de Fortnite…"))
        if not s.enfocar_fortnite():
            return MENSAJE_SIN_FORTNITE
        # Fortnite ya esta al frente: la ventana de la app se quita de en medio sin robarle el foco.
        self.cola.put(("minimizar", None))
        self._pausa_hasta = 0.0
        self.en_corrida = True
        try:
            saqueo = s.Saqueo(False)
        except s.Abortar as e:
            print(f"ERROR: {e}")
            return f"No pude empezar: {e}"
        log = getattr(saqueo, "log", print)
        s.pitido("inicio")
        try:
            # Mismo manejo que main() de saqueo_tienda.py.
            try:
                motivo = saqueo.ejecutar()
                saqueo.resumen(motivo)
                s.pitido("fin")
                return f"Terminado: {cuantos(saqueo)}."
            except s.Detenido:
                como = "el botón Parar" if self._parar.is_set() else s.NOMBRE_TECLA_PARAR
                saqueo.resumen(f"lo detuviste con {como}")
                s.pitido("fin")
                return f"Detenido. {cuantos(saqueo).capitalize()}."
            except s.Abortar as e:
                if self._parar.is_set() or ventana_propia_al_frente():
                    # Volver a esta ventana le quita el foco al juego y el candado de seguridad
                    # salta antes que el boton: sigue siendo el usuario quien lo detuvo.
                    saqueo.resumen(f"lo detuviste al volver a la ventana de {NOMBRE} ({e})")
                    s.pitido("fin")
                    return f"Detenido. {cuantos(saqueo).capitalize()}."
                saqueo.resumen(f"ME DETUVE POR SEGURIDAD: {e}")
                s.pitido("error")
                return f"Me detuve por seguridad: {e}"
            except Exception as e:      # cualquier error inesperado: parar sin tocar nada mas
                log(f"Error inesperado: {e!r}")
                log(traceback.format_exc())
                saqueo.resumen("error inesperado")
                s.pitido("error")
                return "Error inesperado. Los detalles están en los registros."
        finally:
            _soltar(saqueo)


def _soltar(saqueo):
    """Cierra lo que una corrida deja abierto, para poder hacer varias seguidas."""
    for sacar in (lambda: saqueo.log.archivo.close(), lambda: saqueo.sct.close(),
                  lambda: saqueo.lector.bucle.close()):
        try:
            sacar()
        except Exception:
            pass


# ----------------------------------------------------------------------------
# La ventana: sin marco de Windows, dibujada entera por la app
# ----------------------------------------------------------------------------
# Es la propuesta "C" del lienzo de diseno. Las medidas son las del lienzo (pixeles al
# 100 %) y se multiplican por la escala de pantalla de Windows. La app pinta una imagen con
# transparencia (esquinas redondas suaves) y se la entrega a Windows tal cual, asi que lo que
# sale de Pintor.pintar() es, pixel a pixel, lo que se ve.
ANCHO, ALTO = 880, 495
RADIO_VENTANA = 18
TARJETA_X, TARJETA_ANCHO, TARJETA_BASE = 260, 360, 422      # izquierda, ancho y borde de abajo
CONTROLES = {"minimizar": 796, "cerrar": 834}               # x de cada boton redondo (30 px, arriba a 14)

# Ajustes elegidos en el lienzo (fondo "2 - Cofre", retoques del recuadro)
FONDO_ENFOQUE = (0.5, 0.79)       # que parte de fondo.png se ve: (horizontal, vertical), de 0 a 1
OPACIDAD_TARJETA = 0.05           # 0 = cristal transparente ... 1 = recuadro oscuro
DESENFOQUE_TARJETA = 4            # cuanto se desenfoca lo que hay detras del recuadro (px)

COLOR_MENSAJE = (230, 237, 245)
COLOR_ESTADOS = [("En pausa", (255, 217, 138)), ("Me detuve", (255, 170, 165)), ("Error", (255, 170, 165)),
                 ("No pude", (255, 170, 165)), ("Terminado", (184, 240, 208))]


class Pintor:
    """Dibuja la ventana completa como una imagen (Pillow)."""

    def __init__(self, f):
        from PIL import Image, ImageFont, ImageOps
        self.f = f
        self.w, self.h = self.px(ANCHO), self.px(ALTO)
        try:
            fondo = ImageOps.fit(Image.open(recurso("fondo.png")).convert("RGB"), (self.w, self.h), Image.LANCZOS,
                                 centering=FONDO_ENFOQUE)
        except Exception:
            fondo = Image.new("RGB", (self.w, self.h), (11, 18, 32))
        self.fondo = fondo.convert("RGBA")
        carpeta = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

        def fuente(archivo, tam):
            try:
                return ImageFont.truetype(str(carpeta / archivo), tam * f)
            except Exception:
                return ImageFont.load_default(tam * f)

        self.f_titulo = fuente("segoeuib.ttf", 20)
        self.f_mensaje = fuente("segoeui.ttf", 12.5)
        self.f_boton = fuente("segoeuib.ttf", 13)
        self.f_enlace = fuente("segoeui.ttf", 10.5)
        self.silueta = self._forma((self.w, self.h), RADIO_VENTANA * f)
        self._bases = {}

    def px(self, v):
        return round(v * self.f)

    # --- piezas -----------------------------------------------------------
    @staticmethod
    def _forma(tam, radio, ss=4):
        """Mascara de un rectangulo de esquinas redondas, con el borde suavizado."""
        from PIL import Image, ImageDraw
        w, h = tam
        m = Image.new("L", (w * ss, h * ss), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], radius=radio * ss, fill=255)
        return m.resize((w, h), Image.LANCZOS)

    def _pildora(self, im, caja, radio, relleno=None, borde=None, grosor=1.0):
        """Relleno y/o borde (colores RGBA) de una pildora, compuestos sobre im."""
        from PIL import Image, ImageChops
        x0, y0, x1, y1 = caja
        tam = (x1 - x0, y1 - y0)
        fuera = self._forma(tam, radio * self.f)

        def poner(mascara, color):
            capa = Image.new("RGBA", tam, color[:3] + (0,))
            capa.putalpha(mascara.point(lambda v: v * color[3] // 255))
            im.alpha_composite(capa, (x0, y0))

        if relleno:
            poner(fuera, relleno)
        if borde:
            g = max(1, round(grosor * self.f))
            dentro = Image.new("L", tam, 0)
            dentro.paste(self._forma((tam[0] - 2 * g, tam[1] - 2 * g), max(0, radio * self.f - g)), (g, g))
            poner(ImageChops.subtract(fuera, dentro), borde)

    def _vidrio(self, im, caja, radio, desenfoque, tinte, degradado=None):
        """Lo que hay detras, desenfocado y tenido: el cristal de la tarjeta y de los botones."""
        from PIL import Image, ImageFilter
        x0, y0, x1, y1 = caja
        tam = (x1 - x0, y1 - y0)
        zona = self.fondo.crop(caja).filter(ImageFilter.GaussianBlur(desenfoque * self.f))
        zona.alpha_composite(Image.new("RGBA", tam, tinte))
        if degradado:        # blanco translucido: (opacidad arriba, opacidad abajo)
            arriba, abajo = degradado
            alfa = Image.linear_gradient("L").resize(tam).point(
                lambda v: round(255 * (arriba + (abajo - arriba) * v / 255)))
            zona.alpha_composite(Image.merge("RGBA", (*[Image.new("L", tam, 255)] * 3, alfa)))
        im.paste(zona, (x0, y0), self._forma(tam, radio * self.f))

    def _texto(self, im, x, arriba, alto_linea, texto, fuente, color, sombra=False):
        """Texto centrado en x y, como en una pagina web, centrado en vertical dentro de su renglon.
        Con sombra=True lleva detras la misma sombra que el lienzo, para leerse sobre fondos claros."""
        from PIL import Image, ImageDraw, ImageFilter
        sube, baja = fuente.getmetrics()
        base = arriba + (alto_linea - (sube + baja)) / 2 + sube
        dibujo = ImageDraw.Draw(im)
        caja = dibujo.textbbox((x, base), texto, font=fuente, anchor="ms")
        if sombra:
            m = self.px(22)
            x0, y0 = int(caja[0]) - m, int(caja[1]) - m
            tam = (int(caja[2]) + m - x0, int(caja[3]) + m - y0)
            silueta = Image.new("L", tam, 0)
            ImageDraw.Draw(silueta).text((x - x0, base - y0), texto, font=fuente, fill=255, anchor="ms")
            for baja_px, sigma, alfa in ((0, 6.0, 0.45), (1, 1.5, 0.60)):      # ancha y suave; corta y marcada
                capa = Image.new("RGBA", tam, (0, 0, 0, 0))
                capa.putalpha(silueta.filter(ImageFilter.GaussianBlur(sigma * self.f)).point(lambda v: round(v * alfa)))
                im.alpha_composite(capa, (x0, y0 + self.px(baja_px)))
        dibujo.text((x, base), texto, font=fuente, fill=color, anchor="ms")
        return caja

    def doblar(self, texto, ancho, maximo=3):
        """Parte el mensaje en renglones que quepan; si sobra, termina en puntos suspensivos."""
        lineas, actual = [], ""
        for palabra in texto.split():
            prueba = (actual + " " + palabra).strip()
            if actual and self.f_mensaje.getlength(prueba) > ancho:
                lineas.append(actual)
                actual = palabra
            else:
                actual = prueba
        if actual:
            lineas.append(actual)
        if len(lineas) > maximo:
            ultima = lineas[maximo - 1]
            while ultima and self.f_mensaje.getlength(ultima + "…") > ancho:
                ultima = ultima[:-1]
            lineas = lineas[:maximo - 1] + [ultima.rstrip() + "…"]
        return lineas

    def _base(self, n_lineas):
        """Fondo + sombra + tarjeta de vidrio + titulo, para una tarjeta con n renglones de mensaje."""
        if n_lineas in self._bases:
            return self._bases[n_lineas]
        from PIL import Image, ImageChops, ImageDraw, ImageFilter
        px, f = self.px, self.f
        alto = 2 + 18 + 26 + ((10 + 18 * n_lineas) if n_lineas else 0) + 10 + 40 + 10 + 14 + 16
        caja = (px(TARJETA_X), px(TARJETA_BASE - alto), px(TARJETA_X + TARJETA_ANCHO), px(TARJETA_BASE))
        tam = (caja[2] - caja[0], caja[3] - caja[1])
        im = self.fondo.copy()
        # sombra de la tarjeta (solo por fuera de ella)
        forma = self._forma(tam, 14 * f)
        sombra = Image.new("L", (self.w, self.h), 0)
        sombra.paste(forma.point(lambda v: v * 89 // 255), (caja[0], caja[1] + px(18)))
        sombra = sombra.filter(ImageFilter.GaussianBlur(24 * f))
        hueco = Image.new("L", (self.w, self.h), 0)
        hueco.paste(forma, caja[:2])
        negro = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        negro.putalpha(ImageChops.subtract(sombra, hueco))
        im.alpha_composite(negro)
        # cristal
        self._vidrio(im, caja, 14, DESENFOQUE_TARJETA, (8, 14, 22, round(255 * OPACIDAD_TARJETA)), degradado=(0.10, 0.02))
        self._pildora(im, caja, 14, borde=(255, 255, 255, 97))
        self._texto(im, (caja[0] + caja[2]) / 2, caja[1] + px(1 + 18), px(26),
                    NOMBRE, self.f_titulo, (255, 255, 255), sombra=True)
        self._bases[n_lineas] = (im, alto)
        return self._bases[n_lineas]

    # --- la ventana entera --------------------------------------------------
    def pintar(self, mensaje, apagados, encima=None, pulsado=None):
        """Devuelve (imagen RGBA, zonas): zonas = {nombre: caja} de lo que se puede pulsar."""
        from PIL import Image, ImageDraw
        px = self.px
        ancho_util = TARJETA_ANCHO - 2 - 44
        lineas = self.doblar(mensaje, ancho_util * self.f) if mensaje else []
        base, alto = self._base(len(lineas))
        im = base.copy()
        zonas = {}
        x0 = TARJETA_X + 1 + 22
        centro = px(TARJETA_X + TARJETA_ANCHO / 2)
        y = TARJETA_BASE - alto + 1 + 18 + 26

        if lineas:
            y += 10
            color = next((c for prefijo, c in COLOR_ESTADOS if mensaje.startswith(prefijo)), COLOR_MENSAJE)
            for linea in lineas:
                self._texto(im, centro, px(y), px(18), linea, self.f_mensaje, color, sombra=True)
                y += 18

        # botones Iniciar (lleno) y Parar (contorno)
        y += 10
        ancho_boton = (ancho_util - 10) / 2
        for i, (nombre, rotulo) in enumerate((("iniciar", "Iniciar"), ("parar", "Parar"))):
            bx = x0 + i * (ancho_boton + 10)
            caja = (px(bx), px(y), px(bx + ancho_boton), px(y + 40))
            zonas[nombre] = caja
            antes = im.crop(caja)
            activo = nombre not in apagados
            if nombre == "iniciar":
                tono = ((201, 226, 247) if activo and pulsado == nombre
                        else (227, 241, 255) if activo and encima == nombre else (255, 255, 255))
                self._pildora(im, caja, 20, relleno=tono + (255,))
                tinta = (11, 18, 32)
            else:
                velo = 66 if activo and pulsado == nombre else 41 if activo and encima == nombre else 15
                self._pildora(im, caja, 20, relleno=(255, 255, 255, velo), borde=(255, 255, 255, 178))
                tinta = (255, 255, 255)
            self._texto(im, (caja[0] + caja[2]) / 2, caja[1], caja[3] - caja[1], rotulo, self.f_boton, tinta)
            if not activo:      # apagado: el boton entero se vuelve translucido
                im.paste(Image.blend(antes, im.crop(caja), 0.30 if nombre == "iniciar" else 0.42), caja[:2])
        y += 40

        # enlace a la carpeta de registros
        y += 10
        tinta = (207, 232, 255) if encima == "registros" else (255, 255, 255)
        b = self._texto(im, centro, px(y), px(14), "Abrir registros", self.f_enlace, tinta, sombra=True)
        zonas["registros"] = (int(b[0]) - px(8), px(y) - px(5), int(b[2]) + px(8), px(y + 14) + px(5))

        # botones redondos de la ventana
        for nombre, cx in CONTROLES.items():
            caja = (px(cx), px(14), px(cx + 30), px(44))
            zonas[nombre] = caja
            velo = (255, 255, 255, 70) if pulsado == nombre else (255, 255, 255, 40) if encima == nombre else None
            self._vidrio(im, caja, 15, 10, (8, 14, 22, 115))
            self._pildora(im, caja, 15, relleno=velo, borde=(255, 255, 255, 77))
            ss = 4
            lado = (caja[2] - caja[0]) * ss
            icono = Image.new("L", (lado, lado), 0)
            u = lado / 30.0                       # una unidad = 1 px de diseno
            trazos = ([((11, 15), (19, 15))] if nombre == "minimizar"
                      else [((11.5, 11.5), (18.5, 18.5)), ((18.5, 11.5), (11.5, 18.5))])
            lapiz = ImageDraw.Draw(icono)
            grosor = max(1, round(1.4 * u))
            for (ax, ay), (bx_, by_) in trazos:
                lapiz.line([(ax * u, ay * u), (bx_ * u, by_ * u)], fill=255, width=grosor)
                for ex, ey in ((ax, ay), (bx_, by_)):      # puntas redondas
                    lapiz.ellipse([ex * u - grosor / 2, ey * u - grosor / 2,
                                   ex * u + grosor / 2, ey * u + grosor / 2], fill=255)
            im.paste((255, 255, 255, 255), caja[:2], icono.resize((caja[2] - caja[0],) * 2, Image.LANCZOS))

        # filo claro en el borde de la ventana y esquinas redondas
        self._pildora(im, (0, 0, self.w, self.h), RADIO_VENTANA, borde=(255, 255, 255, 41))
        im.putalpha(self.silueta)
        return im, zonas


class Texto:
    """Un texto de la ventana: get/set, y avisa cuando cambia."""

    def __init__(self, valor, al_cambiar):
        self._valor, self._al_cambiar = valor, al_cambiar

    def get(self):
        return self._valor

    def set(self, valor):
        if valor != self._valor:
            self._valor = valor
            self._al_cambiar()


class Boton:
    """La parte logica de un boton: apagado o no, y que hace al pulsarlo."""

    def __init__(self, orden, al_cambiar):
        self.orden, self._al_cambiar, self.apagado = orden, al_cambiar, False

    def state(self, cambios):
        for c in cambios:
            if c in ("disabled", "!disabled"):
                self.apagado = c == "disabled"
        self._al_cambiar()

    def instate(self, estados):
        return all((e == "disabled") == self.apagado for e in estados)

    def invoke(self):
        if not self.apagado:
            self.orden()


# --- Windows: lo minimo para tener una ventana propia ----------------------------
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("style", ctypes.c_uint), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", ctypes.c_void_p),
                ("hIcon", ctypes.c_void_p), ("hCursor", ctypes.c_void_p), ("hbrBackground", ctypes.c_void_p),
                ("lpszMenuName", ctypes.c_wchar_p), ("lpszClassName", ctypes.c_wchar_p), ("hIconSm", ctypes.c_void_p)]


class _PUNTO(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint), ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_ssize_t), ("time", ctypes.c_uint32), ("pt", _PUNTO), ("lPrivate", ctypes.c_uint32)]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


class _TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("dwFlags", ctypes.c_uint32), ("hwndTrack", ctypes.c_void_p),
                ("dwHoverTime", ctypes.c_uint32)]


_dll = {}


def _windows():
    """user32, gdi32 y kernel32 con los tipos de las funciones que usa la ventana."""
    if _dll:
        return _dll["u"], _dll["g"], _dll["k"]
    P, U, I, L, Z, D = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ssize_t, ctypes.c_size_t,
                        ctypes.c_uint32)
    u = ctypes.WinDLL("user32", use_last_error=True)
    g = ctypes.WinDLL("gdi32", use_last_error=True)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    firmas = {
        u: {"DefWindowProcW": (LRESULT, [P, U, Z, L]), "RegisterClassExW": (ctypes.c_uint16, [P]),
            "CreateWindowExW": (P, [D, ctypes.c_wchar_p, ctypes.c_wchar_p, D, I, I, I, I, P, P, P, P]),
            "ShowWindow": (I, [P, I]), "DestroyWindow": (I, [P]), "IsIconic": (I, [P]),
            "SetForegroundWindow": (I, [P]), "UpdateLayeredWindow": (I, [P, P, P, P, P, P, D, P, D]),
            "GetDC": (P, [P]), "ReleaseDC": (I, [P, P]), "SetTimer": (Z, [P, Z, U, P]), "KillTimer": (I, [P, Z]),
            "PeekMessageW": (I, [P, P, U, U, U]), "GetMessageW": (I, [P, P, U, U]), "TranslateMessage": (I, [P]),
            "DispatchMessageW": (LRESULT, [P]), "PostQuitMessage": (None, [I]), "GetWindowRect": (I, [P, P]),
            "LoadCursorW": (P, [P, P]), "SetCursor": (P, [P]), "SetCapture": (P, [P]), "ReleaseCapture": (I, []),
            "TrackMouseEvent": (I, [P]), "PostMessageW": (I, [P, U, Z, L]), "SendMessageW": (LRESULT, [P, U, Z, L]),
            "LoadImageW": (P, [P, ctypes.c_wchar_p, U, I, I, U]), "GetSystemMetrics": (I, [I])},
        g: {"CreateCompatibleDC": (P, [P]), "CreateDIBSection": (P, [P, P, U, P, P, D]),
            "SelectObject": (P, [P, P]), "DeleteObject": (I, [P]), "DeleteDC": (I, [P])},
        k: {"GetModuleHandleW": (P, [ctypes.c_wchar_p])},
    }
    for dll, funciones in firmas.items():
        for nombre, (vuelve, toma) in funciones.items():
            getattr(dll, nombre).restype = vuelve
            getattr(dll, nombre).argtypes = toma
    _dll.update(u=u, g=g, k=k)
    return u, g, k


WM_DESTROY, WM_CLOSE, WM_SETCURSOR, WM_NCHITTEST, WM_NCMOUSEMOVE = 0x0002, 0x0010, 0x0020, 0x0084, 0x00A0
WM_KEYDOWN, WM_TIMER, WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSELEAVE = (
    0x0100, 0x0113, 0x0200, 0x0201, 0x0202, 0x02A3)
HTCLIENT, HTCAPTION = 1, 2


class Ventana:
    CLASE = "SaqueoTiendaVentana"

    def __init__(self, motor, cola, registros=None, abrir=None):
        import collections
        u, g, k = _windows()
        self.motor, self.cola = motor, cola
        self.registros = registros
        self.abrir = abrir or os.startfile
        self.mensaje_trabajando = MENSAJE_TRABAJANDO
        self.lineas = collections.deque(maxlen=MAX_LINEAS)
        self.cerrada = False
        self._cerrando = self._deteniendo = False
        self._limite = 0.0
        self._sucio = True
        self._encima = self._pulsado = None
        self._rastreando = False
        self.zonas = {}
        self.imagen = None
        self.pintada = False

        try:
            escala = u.GetDpiForSystem() / 96.0
        except Exception:
            escala = 1.0
        self.pintor = Pintor(max(1.0, escala))
        self.w, self.h = self.pintor.w, self.pintor.h
        self.estado = Texto(MENSAJE_LISTO, self._ensuciar)
        self.boton_iniciar = Boton(self.iniciar, self._ensuciar)
        self.boton_parar = Boton(self.parar, self._ensuciar)
        self.boton_parar.apagado = True

        # la ventana: sin marco (WS_POPUP), con transparencia por pixel y boton en la barra de tareas
        instancia = k.GetModuleHandleW(None)
        self._proc = WNDPROC(self._mensaje)                 # hay que guardarlo: Windows lo llama
        self._flecha, self._mano = u.LoadCursorW(None, 32512), u.LoadCursorW(None, 32649)
        lado = self.pintor.px(32)
        icono = u.LoadImageW(None, str(recurso("icono.ico")), 1, lado, lado, 0x10)
        clase = _WNDCLASSEXW(cbSize=ctypes.sizeof(_WNDCLASSEXW), lpfnWndProc=self._proc, hInstance=instancia,
                             hIcon=icono, hCursor=self._flecha, lpszClassName=self.CLASE, hIconSm=icono)
        u.RegisterClassExW(ctypes.byref(clase))
        x = max(0, (u.GetSystemMetrics(0) - self.w) // 2)
        y = max(0, (u.GetSystemMetrics(1) - self.h) // 3)
        self.hwnd = u.CreateWindowExW(0x00080000 | 0x00040000, self.CLASE, NOMBRE,
                                      0x80000000 | 0x00020000 | 0x00080000,
                                      x, y, self.w, self.h, None, None, instancia, None)
        if not self.hwnd:
            raise OSError(f"Windows no creo la ventana (error {ctypes.get_last_error()})")

        # lienzo en memoria que Windows copia a la pantalla
        cabecera = _BITMAPINFOHEADER(biSize=ctypes.sizeof(_BITMAPINFOHEADER), biWidth=self.w, biHeight=-self.h,
                                     biPlanes=1, biBitCount=32)
        self._bits = ctypes.c_void_p()
        self._dc = g.CreateCompatibleDC(None)
        self._mapa = g.CreateDIBSection(self._dc, ctypes.byref(cabecera), 0, ctypes.byref(self._bits), None, 0)
        g.SelectObject(self._dc, self._mapa)
        self.pintar()
        u.SetTimer(self.hwnd, 1, 60, None)

    # --- pintar -------------------------------------------------------------
    def _ensuciar(self):
        self._sucio = True

    def pintar(self):
        from PIL import Image, ImageChops
        u, _, _ = _windows()
        self._sucio = False
        apagados = {n for n, b in (("iniciar", self.boton_iniciar), ("parar", self.boton_parar)) if b.apagado}
        self.imagen, self.zonas = self.pintor.pintar(self.estado.get(), apagados, self._encima, self._pulsado)
        # Windows quiere los colores ya multiplicados por la transparencia, en orden azul-verde-rojo
        rojo, verde, azul, alfa = self.imagen.split()
        datos = Image.merge("RGBA", (ImageChops.multiply(azul, alfa), ImageChops.multiply(verde, alfa),
                                     ImageChops.multiply(rojo, alfa), alfa)).tobytes()
        ctypes.memmove(self._bits, datos, len(datos))
        tam, origen = _PUNTO(self.w, self.h), _PUNTO(0, 0)
        mezcla = (ctypes.c_ubyte * 4)(0, 0, 255, 1)         # AC_SRC_OVER, opacidad total, AC_SRC_ALPHA
        pantalla = u.GetDC(None)
        self.pintada = bool(u.UpdateLayeredWindow(self.hwnd, pantalla, None, ctypes.byref(tam), self._dc,
                                                  ctypes.byref(origen), 0, ctypes.byref(mezcla), 2))
        u.ReleaseDC(None, pantalla)

    # --- mensajes de Windows --------------------------------------------------
    def _zona_en(self, x, y):
        for nombre, (x0, y0, x1, y1) in self.zonas.items():
            if x0 <= x < x1 and y0 <= y < y1:
                if nombre in ("iniciar", "parar") and getattr(self, "boton_" + nombre).apagado:
                    return None
                return nombre
        return None

    def _mensaje(self, hwnd, msg, wparam, lparam):
        u, _, _ = _windows()
        try:
            if msg == WM_NCHITTEST:      # el fondo sirve para arrastrar la ventana; lo demas son botones
                r = _RECT()
                u.GetWindowRect(hwnd, ctypes.byref(r))
                x = ctypes.c_short(lparam & 0xFFFF).value - r.left
                y = ctypes.c_short((lparam >> 16) & 0xFFFF).value - r.top
                return HTCLIENT if self._zona_en(x, y) else HTCAPTION
            if msg in (WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP):
                x, y = ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short((lparam >> 16) & 0xFFFF).value
                zona = self._zona_en(x, y)
                antes = (self._encima, self._pulsado)
                if msg == WM_MOUSEMOVE:
                    self._encima = zona
                    if not self._rastreando:
                        pista = _TRACKMOUSEEVENT(ctypes.sizeof(_TRACKMOUSEEVENT), 2, hwnd, 0)
                        self._rastreando = bool(u.TrackMouseEvent(ctypes.byref(pista)))
                elif msg == WM_LBUTTONDOWN:
                    self._pulsado = zona
                    u.SetCapture(hwnd)
                else:
                    u.ReleaseCapture()
                    pulsado, self._pulsado = self._pulsado, None
                    if pulsado and pulsado == zona:
                        self._accion(pulsado)
                if not self.cerrada and ((self._encima, self._pulsado) != antes or self._sucio):
                    self.pintar()
                return 0
            if msg in (WM_MOUSELEAVE, WM_NCMOUSEMOVE):
                if msg == WM_MOUSELEAVE:
                    self._rastreando = False
                if self._encima or self._pulsado:
                    self._encima = self._pulsado = None
                    self.pintar()
                if msg == WM_MOUSELEAVE:
                    return 0
            elif msg == WM_SETCURSOR and (lparam & 0xFFFF) == HTCLIENT:
                u.SetCursor(self._mano)
                return 1
            elif msg == WM_KEYDOWN:
                if wparam in (0x0D, 0x20):
                    self.boton_iniciar.invoke()
                elif wparam == 0x1B:
                    self.boton_parar.invoke()
                return 0
            elif msg == WM_TIMER:
                self._sondear()
                return 0
            elif msg == WM_CLOSE:
                self.cerrar()
                return 0
            elif msg == WM_DESTROY:
                self.cerrada = True
                u.PostQuitMessage(0)
                return 0
        except Exception:
            traceback.print_exc()
        return u.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _accion(self, nombre):
        u, _, _ = _windows()
        if nombre == "iniciar":
            self.boton_iniciar.invoke()
        elif nombre == "parar":
            self.boton_parar.invoke()
        elif nombre == "registros":
            try:
                self.abrir(str(self.registros))
            except Exception as e:
                self.estado.set(f"No pude abrir la carpeta de registros: {e}")
        elif nombre == "minimizar":
            u.ShowWindow(self.hwnd, 6)
        elif nombre == "cerrar":
            u.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)

    # --- ventana ---------------------------------------------------------------
    def mostrar(self):
        _windows()[0].ShowWindow(self.hwnd, 5)

    def minimizada(self):
        return bool(_windows()[0].IsIconic(self.hwnd))

    def bombear(self):
        """Atiende los mensajes pendientes y vuelve (para las pruebas)."""
        u, _, _ = _windows()
        m = _MSG()
        while u.PeekMessageW(ctypes.byref(m), None, 0, 0, 1):
            if m.message == 0x0012:        # WM_QUIT
                self.cerrada = True
                return
            u.TranslateMessage(ctypes.byref(m))
            u.DispatchMessageW(ctypes.byref(m))

    def bucle(self):
        u, _, _ = _windows()
        m = _MSG()
        while u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(m))
            u.DispatchMessageW(ctypes.byref(m))
        self.cerrada = True

    # --- botones ----------------------------------------------------------
    def iniciar(self):
        if not self.motor.iniciar():
            return
        self._deteniendo = False
        self.boton_iniciar.state(["disabled"])
        self.boton_parar.state(["!disabled"])
        self.estado.set("Buscando la ventana de Fortnite…")

    def parar(self):
        if self.motor.trabajando:
            self._deteniendo = True
            self.motor.parar()
            self.estado.set("Deteniendo…")

    def cerrar(self):
        if self.motor.trabajando and not self._cerrando:   # primero se detiene (suelta el raton, guarda el registro)
            self._cerrando = self._deteniendo = True
            self._limite = time.monotonic() + 8
            self.motor.parar()
            self.estado.set("Deteniendo para cerrar…")
        else:
            self._destruir()

    def _destruir(self):
        if not self.cerrada:
            u, _, _ = _windows()
            u.KillTimer(self.hwnd, 1)
            u.DestroyWindow(self.hwnd)

    # --- mensajes del motor ------------------------------------------------
    def _sondear(self):
        u, _, _ = _windows()
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                if tipo == "linea":
                    self.lineas.append(dato)
                elif tipo == "estado":
                    self.estado.set(dato)
                elif tipo == "minimizar":
                    u.ShowWindow(self.hwnd, 7)          # minimiza sin activar otra ventana
                elif tipo == "fin":
                    self._fin(dato)
        except queue.Empty:
            pass
        if self.cerrada:
            return
        if self._cerrando and time.monotonic() > self._limite:
            self._destruir()
            return
        if self.motor.en_corrida and not self._deteniendo:
            self.estado.set(MENSAJE_PAUSA if self.motor.en_pausa else self.mensaje_trabajando)
        if self._sucio and not self.minimizada():
            self.pintar()

    def _fin(self, mensaje):
        u, _, _ = _windows()
        self.estado.set(mensaje)
        self.boton_iniciar.state(["!disabled"])
        self.boton_parar.state(["disabled"])
        if self._cerrando:
            self._destruir()
            return
        if self.minimizada():
            u.ShowWindow(self.hwnd, 9)
        self.pintar()
        u.SetForegroundWindow(self.hwnd)

    def contenido(self):
        return "\n".join(self.lineas)


def dpi():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def abrir_ventana():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    mutex = kernel32.CreateMutexW(None, 0, MUTEX)
    if mutex and ctypes.get_last_error() == 183:      # ya hay una abierta
        ctypes.windll.user32.MessageBoxW(None, f"{NOMBRE} ya está abierto.", NOMBRE, 0x40)
        return 0
    try:
        dpi()
        cargar_saqueo()
        registros = carpeta_registros()
        s.CARPETA_REGISTROS = registros
        cola = queue.Queue()
        conectar_salida(cola)
        ventana = Ventana(Motor(cola), cola, registros)
        ventana.mostrar()
        ventana.bucle()
        return 0
    except Exception:
        ctypes.windll.user32.MessageBoxW(
            None, "No se pudo abrir la ventana:\n\n" + traceback.format_exc()[-1500:], NOMBRE, 0x10)
        return 1


# ----------------------------------------------------------------------------
# Autoprueba: comprueba el programa empaquetado sin abrir nada en pantalla
# ----------------------------------------------------------------------------
class SaqueoDePrueba:
    """Hace de Saqueo en la autoprueba: no captura, no hace clic, no escribe registros."""
    guion = "esperar"       # "esperar" | "terminar" | "abortar"

    def __init__(self, simular, desde_aqui=False, maximo=0):
        self.reclamados = []

    def ejecutar(self):
        print("[prueba] corrida en marcha", flush=True)
        if self.guion == "abortar":
            raise s.Abortar("candado de prueba")
        fin = time.perf_counter() + (0.3 if self.guion == "terminar" else 40)
        while time.perf_counter() < fin:
            s.exigir_fortnite()          # el de verdad, con una "ventana activa" de mentira
            s.dormir(0.05)
        return "fin de la corrida de prueba"

    def resumen(self, motivo):
        print(f"[prueba] Termine: {motivo}.", flush=True)


class Prohibido:
    """Sustituye a user32 dentro de saqueo_tienda durante la prueba de la ventana: pase lo que
    pase, la autoprueba no puede enviar teclas ni clics, ni cambiar la ventana activa."""

    def __getattr__(self, nombre):
        raise AssertionError(f"la autoprueba intento usar user32.{nombre}")


def escritorio_oculto():
    """Pone el hilo actual en un escritorio de Windows aparte e invisible.

    Las ventanas que el hilo cree despues existen de verdad, pero en ese escritorio: no se
    ven, no aparecen en la barra de tareas y no pueden quitarle el foco a nada. Devuelve el
    identificador del escritorio, o None si Windows no lo permitio (entonces no se crea
    ninguna ventana).
    """
    u = ctypes.WinDLL("user32", use_last_error=True)
    k = ctypes.WinDLL("kernel32")
    u.CreateDesktopW.restype = ctypes.c_void_p
    u.CreateDesktopW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_void_p,
                                 ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    u.SetThreadDesktop.argtypes = [ctypes.c_void_p]
    u.GetThreadDesktop.restype = ctypes.c_void_p
    u.GetThreadDesktop.argtypes = [ctypes.c_uint32]
    u.CloseDesktop.argtypes = [ctypes.c_void_p]
    escritorio = u.CreateDesktopW(f"SaqueoTiendaAutoprueba{os.getpid()}", None, None, 0, 0x10000000, None)
    if not escritorio:
        return None
    if not u.SetThreadDesktop(escritorio) or u.GetThreadDesktop(k.GetCurrentThreadId()) != escritorio:
        u.CloseDesktop(escritorio)
        return None
    return escritorio


def probar_ocr(anotar):
    """En el hilo de trabajo, como en una corrida real."""
    import mss            # noqa: F401  (solo se comprueba que vienen dentro)
    import numpy
    import PIL
    from PIL import Image
    import winrt.windows.foundation            # noqa: F401
    import winrt.windows.foundation.collections  # noqa: F401
    import winrt.windows.globalization         # noqa: F401
    import winrt.windows.graphics.imaging      # noqa: F401
    import winrt.windows.media.ocr             # noqa: F401
    import winrt.windows.storage.streams       # noqa: F401
    anotar("componentes (numpy, mss, pillow, winrt)", True, f"numpy {numpy.__version__}, pillow {PIL.__version__}")

    lector = s.Lector()
    anotar("lector de texto de Windows", True, f"idioma {lector.idioma}")
    captura = recurso("pruebas_capturas/tienda_7_gratis.jpg")
    cuadro = s.Analizador(lector, 1080).analizar(Image.open(captura).convert("RGB"))
    anotar("tienda_7_gratis.jpg da 7 etiquetas GRATIS", len(cuadro.gratis) == 7 and not cuadro.dudosas,
           f"{len(cuadro.gratis)} encontradas: " + " | ".join(e.nombre for e in cuadro.gratis))


def probar_ventana(motor, cola, anotar):
    """Crea la ventana de verdad en un escritorio oculto y pulsa sus botones.

    El juego no se toca: Saqueo, el foco de las ventanas, el teclado y el pitido son dobles."""
    global ventana_propia_al_frente
    if escritorio_oculto() is None:
        anotar("ventana (omitida: Windows no dejo crear el escritorio oculto)", None)
        return

    foco = {"quien": "otra", "traidas": 0}     # que ventana esta "activa": fortnite | app | otra
    hay = {"fortnite": False}
    f9 = {"pulsada": False}

    def traer_fortnite():
        if not hay["fortnite"]:
            return False
        foco["quien"] = "fortnite"
        foco["traidas"] += 1
        return True

    s.user32 = Prohibido()
    s.ventana_fortnite = lambda: (0, 0, 1920, 1080) if foco["quien"] == "fortnite" else None
    s.Saqueo = SaqueoDePrueba
    s.pitido = lambda tipo: None
    motor._enfocar_original = traer_fortnite
    motor._tecla_original = lambda vk: vk == s.TECLA_PARAR and f9["pulsada"]
    ventana_propia_al_frente = lambda: foco["quien"] == "app"
    reenfoca = bool(getattr(s, "REENFOCAR", False))

    abiertas = []
    registros = carpeta_registros(crear=False)
    v = Ventana(motor, cola, registros, abrir=abiertas.append)
    u = _windows()[0]
    try:
        v.mostrar()

        def esperar(condicion, segundos=10.0):
            fin = time.perf_counter() + segundos
            while time.perf_counter() < fin:
                v.bombear()
                if condicion():
                    return True
                time.sleep(0.02)
            return False

        def centro(nombre):
            x0, y0, x1, y1 = v.zonas[nombre]
            return (x0 + x1) // 2, (y0 + y1) // 2

        def clic(nombre):
            """Un clic de verdad: los mismos mensajes que manda Windows al pulsar con el raton."""
            x, y = centro(nombre)
            u.SendMessageW(v.hwnd, WM_LBUTTONDOWN, 1, (y << 16) | x)
            u.SendMessageW(v.hwnd, WM_LBUTTONUP, 0, (y << 16) | x)

        def que_hay_en(x, y):
            r = _RECT()
            u.GetWindowRect(v.hwnd, ctypes.byref(r))
            return u.SendMessageW(v.hwnd, WM_NCHITTEST, 0, (((r.top + y) & 0xFFFF) << 16) | ((r.left + x) & 0xFFFF))

        libre = lambda: not v.boton_iniciar.instate(["disabled"]) and not motor.trabajando
        marca = {"n": 0}
        tramo = lambda: v.contenido().rpartition(f"===== corrida {marca['n']} =====")[2]

        v.bombear()
        esquina = v.imagen.getpixel((0, 0))[3], v.imagen.getpixel((v.w // 2, v.h // 2))[3]
        anotar("la ventana se crea sin marco, con esquinas redondas, Iniciar activo y Parar apagado",
               v.pintada and v.imagen.size == (v.w, v.h) and esquina == (0, 255) and libre()
               and v.boton_parar.instate(["disabled"]) and v.estado.get() == MENSAJE_LISTO,
               f"{v.w}x{v.h}, escala {v.pintor.f:g}")

        clic("registros")
        clic("parar")                                   # apagado: no debe hacer nada
        anotar("el fondo arrastra la ventana, los botones reciben el clic y «Abrir registros» abre la carpeta",
               que_hay_en(v.pintor.px(40), v.pintor.px(40)) == HTCAPTION and que_hay_en(*centro("iniciar")) == HTCLIENT
               and que_hay_en(*centro("cerrar")) == HTCLIENT and abiertas == [str(registros)] and libre(),
               str(abiertas))

        clic("iniciar")
        ok = esperar(libre)
        anotar("Iniciar sin Fortnite abierto: avisa y no hace nada",
               ok and v.estado.get() == MENSAJE_SIN_FORTNITE and not v.minimizada(), v.estado.get())

        hay["fortnite"] = True

        def corrida(guion, accion, esperado, texto):
            """Pulsa Iniciar, hace 'accion' con la corrida en marcha y comprueba como acaba."""
            SaqueoDePrueba.guion = guion
            marca["n"] += 1
            cola.put(("linea", f"===== corrida {marca['n']} ====="))
            clic("iniciar")
            bien = esperar(lambda: "[prueba] corrida en marcha" in tramo())
            if guion == "esperar":      # mientras trabaja: minimizada, Parar activo, estado "Trabajando"
                bien = bien and esperar(lambda: v.minimizada() and v.estado.get() == v.mensaje_trabajando)
                bien = bien and not v.boton_parar.instate(["disabled"])
            bien = (accion() is not False) and bien
            bien = esperar(libre) and bien
            f9["pulsada"] = False
            return (bien and v.estado.get().startswith(esperado) and texto in tramo()
                    and not v.minimizada()), v.estado.get()

        bien, estado = corrida("esperar", lambda: clic("parar"), "Detenido", "lo detuviste con el botón Parar")
        anotar("Iniciar minimiza la ventana; Parar detiene la corrida y la ventana vuelve", bien, estado)
        bien, estado = corrida("esperar", lambda: f9.update(pulsada=True), "Detenido",
                               f"lo detuviste con {s.NOMBRE_TECLA_PARAR}")
        anotar(f"{s.NOMBRE_TECLA_PARAR} sigue deteniendo la corrida", bien, estado)
        bien, estado = corrida("terminar", lambda: None, "Terminado", "fin de la corrida de prueba")
        anotar("una corrida que termina sola muestra el resultado", bien, estado)
        bien, estado = corrida("abortar", lambda: None, "Me detuve por seguridad", "ME DETUVE POR SEGURIDAD")
        anotar("un candado de seguridad se muestra como tal", bien, estado)

        def volver_a_la_app():
            traidas = foco["traidas"]
            foco["quien"] = "app"                       # el usuario abre la ventana de la app
            en_pausa = esperar(lambda: v.estado.get() == MENSAJE_PAUSA or libre(), 8) and not libre()
            esperar(lambda: False, 3.0)                 # varios intentos de reenfoque de saqueo_tienda
            intacta = foco["quien"] == "app" and foco["traidas"] == traidas
            v.boton_parar.invoke()
            return intacta and (en_pausa or not reenfoca)

        bien, estado = corrida("esperar", volver_a_la_app, "Detenido", "lo detuviste")
        anotar("con la ventana de la app delante no se le quita el foco, y Parar detiene", bien, estado)

        if reenfoca:
            def otra_ventana():
                traidas = foco["traidas"]
                foco["quien"] = "otra"                  # un aviso u otra app tapa el juego
                volvio = esperar(lambda: foco["quien"] == "fortnite" and foco["traidas"] == traidas + 1, 8)
                sigue = esperar(lambda: v.estado.get() == v.mensaje_trabajando, 4) and not libre()
                v.boton_parar.invoke()
                return volvio and sigue

            bien, estado = corrida("esperar", otra_ventana, "Detenido", "lo detuviste con el botón Parar")
            anotar("si otra ventana tapa el juego, Fortnite vuelve al frente y la corrida sigue", bien, estado)

        clic("cerrar")
        anotar("el boton de cerrar cierra la ventana", esperar(lambda: v.cerrada, 3))
    finally:
        v._destruir()
        v.bombear()


def autoprueba(archivo=None):
    archivo = Path(archivo) if archivo else Path(os.environ.get("TEMP", ".")) / "SaqueoTienda-autoprueba.txt"
    lineas = [f"Autoprueba de {NOMBRE} ({'ejecutable' if CONGELADO else 'python'}: {sys.executable})"]
    fallos = []

    def anotar(nombre, bien, detalle=""):
        marca = "OMITIDA" if bien is None else ("OK     " if bien else "FALLA  ")
        lineas.append(f"  {marca} {nombre}" + (f"   [{detalle}]" if detalle else ""))
        if bien is False:
            fallos.append(nombre)

    def terminar(codigo):
        lineas.append("AUTOPRUEBA CORRECTA" if codigo == 0 else "AUTOPRUEBA FALLIDA")
        try:
            archivo.parent.mkdir(parents=True, exist_ok=True)
            archivo.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        except OSError:
            codigo = 1
        return codigo

    def vigilante():                       # nunca se queda colgada
        lineas.append("  FALLA   tiempo agotado (180 s)")
        os._exit(terminar(1))

    reloj = threading.Timer(180, vigilante)
    reloj.daemon = True
    reloj.start()
    try:
        dpi()
        cargar_saqueo()
        anotar("saqueo_tienda.py viene dentro", True, f"{len(s.PLANTILLAS_GRATIS_1080)} plantillas de GRATIS")
        cola = queue.Queue()
        sys.stdout = Salida(cola)          # nada sale a una consola
        sys.stderr = Salida(cola)
        motor = Motor(cola)
        anotar("carpeta de registros prevista", True, str(carpeta_registros(crear=False)))

        def en_hilo(funcion, nombre, hilo_propio):
            hecho = threading.Event()

            def tarea():
                try:
                    funcion()
                except Exception:
                    anotar(nombre, False, traceback.format_exc().strip().replace("\n", " | "))
                finally:
                    hecho.set()

            if hilo_propio:
                threading.Thread(target=tarea, daemon=True).start()
            else:
                motor.encargar(tarea)
            if not hecho.wait(120):
                anotar(nombre, False, "no termino en 120 s")

        en_hilo(lambda: probar_ocr(anotar), "lectura de la captura", False)
        en_hilo(lambda: probar_ventana(motor, cola, anotar), "ventana", True)
    except Exception:
        anotar("autoprueba", False, traceback.format_exc().strip().replace("\n", " | "))
    return terminar(1 if fallos else 0)


def main():
    argumentos = sys.argv[1:]
    if argumentos and argumentos[0] == "--autoprueba":
        # Salida directa: el resultado ya esta en el archivo y no queda nada que ordenar.
        os._exit(autoprueba(argumentos[1] if len(argumentos) > 1 else None))
    return abrir_ventana()


if __name__ == "__main__":
    sys.exit(main())
