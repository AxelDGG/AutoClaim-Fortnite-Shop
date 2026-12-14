# AutoClaim Fortnite Shop — Saqueo de tienda

Reclama por ti todo lo que diga **GRATIS** en la tienda de Fortnite. Mira la pantalla, encuentra las
etiquetas GRATIS, abre cada artículo, mantiene pulsado COMPRAR y vuelve a la tienda, hasta llegar a las
secciones de dinero real.

![La ventana de la app](app/vista_previa.png)

Solo para Windows 10/11, con el juego en español y a 1920×1080 (en otras resoluciones usa una versión
escalada, menos probada).

> Proyecto personal, sin relación con Epic Games. Automatiza clics en tu propio juego: úsalo bajo tu
> responsabilidad y revisa las condiciones de uso de Fortnite.

## Usar

1. Abre Fortnite (en "Pantalla completa en ventana" o en ventana) y entra a la pestaña **TIENDA**.
2. Abre *Saqueo de tienda* y pulsa **Iniciar**. La app trae el juego al frente, se minimiza y empieza.
3. No muevas el ratón mientras trabaja.
4. Para detenerla: **F9**, o abre la ventana de la app y pulsa **Parar**. Mientras la ventana de la app
   esté delante, la corrida queda en pausa y no toca nada.

Cada corrida guarda su registro y capturas en `Documentos\Saqueo de tienda\registros`.

## Candados de seguridad

Para reclamar algo tienen que cumplirse todos:

1. La etiqueta de la tarjeta tiene la forma exacta de "GRATIS" y el lector de texto de Windows la confirma,
   sin números al lado.
2. Al abrir el artículo, el precio dice GRATIS, no hay dinero real en pantalla y el botón es exactamente
   "COMPRAR" (nunca REGALAR, CANCELAR COMPRA ni pavos).
3. Si el saldo de pavos baja después de un reclamo, se detiene de inmediato.
4. Al ver "OFERTAS Y LOTES ESPECIALES", "CLUB DE FORTNITE Y PASES" o precios en dinero real, termina.
5. Solo actúa si Fortnite es la ventana activa.

## Instalar

El instalador no viene en el repositorio: se construye con un comando (abajo) y queda en
`dist\SaqueoTienda-Setup.exe`. Se instala solo para tu usuario, sin permisos de administrador. Como no está
firmado, Windows mostrará "Windows protegió su PC": *Más información* → *Ejecutar de todas formas*.

También se puede usar sin instalar, con Python 3.11:

```
pip install numpy mss pillow winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams winrt-Windows.Globalization winrt-Windows.Foundation winrt-Windows.Foundation.Collections
python app\saqueo_app.py
```

o en consola, con F8 para empezar y F9 para parar: `python saqueo_tienda.py` (`--simular` recorre la tienda
sin hacer ni un clic).

## Construir el instalador

```
app\construir.bat
```

Instala lo que falte (PyInstaller; Inno Setup con winget), empaqueta, ejecuta la autoprueba del ejecutable
(no abre ventanas ni toca el juego) y crea `dist\SaqueoTienda-Setup.exe`. Más detalles en
[app/LEEME.txt](app/LEEME.txt).

## Qué hay aquí

| Archivo | Qué es |
| --- | --- |
| `saqueo_tienda.py` | El programa: captura, detección de GRATIS, candados y clics. |
| `app/saqueo_app.py` | La ventana (Iniciar / Parar) y la autoprueba. |
| `app/construir.bat`, `app/SaqueoTienda.spec`, `app/instalador.iss` | Empaquetado e instalador. |
| `pruebas.py`, `pruebas_capturas/` | Pruebas que no tocan el juego: `python pruebas.py`. |
| `1_SIMULAR.bat` … `4_PRUEBAS.bat` | Accesos rápidos a la versión de consola. |

La imagen de fondo de la ventana (`app/fondo.png`) es una ilustración de su autor original; no forma parte
del código ni tiene licencia de este proyecto. Para usar otra, reemplázala y reconstruye.
