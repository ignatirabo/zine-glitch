"""Recreación del tramado del zine. Uso: python zine_glitch.py foto.jpg"""

import argparse
import io
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


def _dct(n):
    """Base ortonormal de la transformada de coseno discreta de tipo II."""
    k = np.arange(n)
    matriz = np.cos(np.pi / n * np.outer(k, k + 0.5)) * np.sqrt(2 / n)
    matriz[0] /= np.sqrt(2)
    return matriz


# Conservamos las 8 frecuencias más bajas de cada grupo de 16 muestras.
_REDUCIR = (_dct(8).T @ _dct(16)[:8] / np.sqrt(2)).astype(np.float32)


def _jpeg(rgb):
    """Simula la reducción 4:2:0 en el dominio de frecuencias del zine."""
    h, w = rgb.shape[:2]
    datos = np.array(Image.fromarray(rgb).convert("YCbCr"))
    for c in (1, 2):
        canal = np.pad(datos[:, :, c], ((0, -h % 16), (0, -w % 16)), mode="edge")
        alto, ancho = canal.shape
        bloques = canal.reshape(alto // 16, 16, ancho // 16, 16).swapaxes(1, 2)
        bajos = _REDUCIR @ bloques @ _REDUCIR.T
        reducido = bajos.swapaxes(1, 2).reshape(alto // 2, ancho // 2)
        # Repetir las muestras evita que el promedio interno de libjpeg borre
        # el patrón de color que aparece en los bordes de cada bloque.
        canal = reducido.round().clip(0, 255).astype(np.uint8)
        datos[:, :, c] = canal.repeat(2, 0).repeat(2, 1)[:h, :w]

    imagen = Image.frombytes("YCbCr", (w, h), datos.tobytes())
    with io.BytesIO() as buf:
        imagen.save(buf, "JPEG", quality=98, subsampling=2)
        buf.seek(0)
        with Image.open(buf) as jpeg:
            return jpeg.convert("RGB")


def _variacion(h, w, semilla):
    """Pequeñas variaciones suaves para romper las bandas de un degradado perfecto."""
    rng = np.random.default_rng(semilla)
    campo = np.zeros((h, w, 3), np.float32)
    for paso, amplitud in ((36, 1.3), (12, 0.52), (5, 0.22)):
        forma = (max(2, h // paso + 1), max(2, 2 * w // paso + 1))
        for c in range(3):
            ruido = Image.fromarray(rng.standard_normal(forma, dtype=np.float32))
            suave = ruido.resize((w, h), Image.Resampling.BICUBIC)
            campo[:, :, c] += amplitud * np.asarray(suave)
    return campo


def _pares(muestras, periodo, fase, color, semilla):
    """Cada muestra se expande a dos píxeles con brillo y color intercalados."""
    luz = muestras @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    negro, blanco = np.percentile(luz, (1, 96))
    negro = min(negro, 35)
    tono = np.clip((luz - negro) / (max(blanco, 115) - negro), 0, 1).astype(np.float32)
    alto = np.minimum(255, 20 + 300 * tono**0.78)
    # En el cielo de la referencia los pares grises alternan entre
    # (255,28,255)/(28,255,28), (255,159,255)/(159,255,159) y blanco.
    bajo = np.maximum(0, alto * 0.13 - 5)
    medio = 75 + alto * 0.33
    h, w = luz.shape
    campo = _variacion(h, w, semilla)
    campo *= np.clip(np.minimum(luz, 255 - luz) / 15, 0, 1)[..., None]
    ondulacion = campo.mean(axis=-1)
    desfase = 0.2 * (muestras - luz[..., None]) + 0.6 * (campo - ondulacion[..., None])
    # El ciclo se acorta en las sombras para granear las zonas con detalle.
    valor = luz - 0.003 * np.maximum(0, 200 - luz) ** 2 + 1.45 * ondulacion
    onda = (valor[..., None] + color * desfase) / periodo + fase - 0.18
    indice = np.floor(onda * 4).astype(np.int32) % 4
    indice[luz >= 254.99] = 3
    indice[luz <= 0.01] = 0
    bits = np.where(indice == 0, bajo[..., None],
                    np.where(indice == 1, medio[..., None], 255))
    pares = np.empty((h, w, 6), dtype=np.uint8)
    pares[:, :, ::2] = alto[..., None].round()
    pares[:, :, 1::2] = bits.round()
    return pares.reshape(h, 2 * w, 3)


def glitch(imagen, *, pixel=None, periodo=5.0, fase=0.0, color=1.0, semilla=42):
    """Devuelve una nueva imagen RGB con las dimensiones de la foto orientada."""
    if pixel is not None and (not isinstance(pixel, int) or pixel < 1):
        raise ValueError("El tamaño del píxel debe ser un entero positivo.")
    if not 0.01 <= periodo <= 1000 or not 0 <= color <= 10 or not math.isfinite(fase):
        raise ValueError("Revisá los valores de período (0.01–1000), color (0–10) y fase.")
    if semilla < 0:
        raise ValueError("La semilla debe ser un entero no negativo.")
    imagen = ImageOps.exif_transpose(imagen)
    if "A" in imagen.getbands() or "transparency" in imagen.info:
        fondo = Image.new("RGBA", imagen.size, "white")
        imagen = Image.alpha_composite(fondo, imagen.convert("RGBA"))
    imagen = imagen.convert("RGB")
    w, h = imagen.size
    if pixel is None:
        pixel = max(1, round(max(w, h) / 540))
    pixel = min(pixel, max(w, h))
    ancho, alto = math.ceil(w / pixel), math.ceil(h / pixel)
    # Evitar redondear los degradados a 8 bits antes de evaluar la onda.
    tam = ((ancho + 1) // 2, alto)
    muestras = np.stack([
        np.asarray(imagen.getchannel(c).convert("F").resize(tam, Image.Resampling.LANCZOS))
        for c in "RGB"
    ], axis=-1)
    trama = _jpeg(_pares(muestras, periodo, fase % 1, color, semilla)[:, :ancho])
    if pixel == 1:
        return trama
    return trama.resize((w, h), Image.Resampling.NEAREST, box=(0, 0, w / pixel, h / pixel))


def _guardar(imagen, fuente, salida):
    """Reserva un nombre libre sin reemplazar la fuente ni resultados anteriores."""
    if salida is not None and salida.suffix.lower() != ".png":
        raise ValueError("La salida debe tener extensión .png.")
    numero = 1
    while True:
        extra = "" if numero == 1 else f"_{numero}"
        ruta = salida or fuente.with_name(f"{fuente.stem}_glitched{extra}.png")
        try:
            archivo = ruta.open("xb")
        except FileExistsError:
            if salida is not None:
                raise ValueError(f"Ya existe {ruta}. Elegí otra salida.") from None
            numero += 1
            continue
        try:
            with archivo:
                imagen.save(archivo, "PNG")
        except BaseException:
            ruta.unlink(missing_ok=True)
            raise
        return ruta


def _elegir():
    from tkinter import Tk, filedialog

    ventana = Tk()
    ventana.withdraw()
    try:
        rutas = filedialog.askopenfilenames(
            parent=ventana, title="Elegí las fotos para aplicar el glitch",
            filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff"), ("Todos", "*.*")],
        )
        return [Path(ruta) for ruta in rutas]
    finally:
        ventana.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("imagenes", nargs="*", type=Path, help="Una o varias fotos. Sin fotos abre el selector")
    parser.add_argument("-o", "--salida", type=Path, help="Nombre PNG para una sola foto")
    parser.add_argument("--pixel", type=int, help="Tamaño del punto en píxeles (automático por defecto)")
    parser.add_argument("--periodo", type=float, default=5, help="Ancho de las bandas tonales (5)")
    parser.add_argument("--fase", type=float, default=0, help="Corrimiento de las bandas en ciclos (0)")
    parser.add_argument("--color", type=float, default=1, help="Separación de canales entre 0 y 10 (1)")
    parser.add_argument("--semilla", type=int, default=42, help="Variante reproducible de la trama (42)")
    args = parser.parse_args()
    if not args.imagenes:
        args.imagenes = _elegir()
    if args.salida and len(args.imagenes) > 1:
        parser.error("Usá --salida con una sola foto.")
    errores = 0
    for ruta in args.imagenes:
        try:
            with Image.open(ruta) as original:
                resultado = glitch(original, pixel=args.pixel, periodo=args.periodo,
                                   fase=args.fase, color=args.color, semilla=args.semilla)
            print(_guardar(resultado, ruta, args.salida).resolve())
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            print(f"Error en {ruta}: {exc}", file=sys.stderr)
            errores += 1
    return int(errores > 0)


if __name__ == "__main__":
    sys.exit(main())
