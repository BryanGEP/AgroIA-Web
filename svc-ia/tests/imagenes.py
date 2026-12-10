"""Fotos reales y chicas, hechas con Pillow, para las pruebas que llegan a abrir la imagen."""

import io

from PIL import Image, ImageDraw


def foto(
    formato: str = "JPEG", tamanio=(96, 64), color=(60, 120, 40), fondo=(200, 210, 190)
) -> bytes:
    """Un «aguacate» (elipse de `color`) sobre un fondo de otro color."""
    imagen = Image.new("RGB", tamanio, fondo)
    ancho, alto = tamanio
    ImageDraw.Draw(imagen).ellipse(
        (ancho // 4, alto // 6, 3 * ancho // 4, 5 * alto // 6), fill=color
    )
    salida = io.BytesIO()
    imagen.save(salida, format=formato)
    return salida.getvalue()


def blanca(formato: str = "PNG", tamanio=(64, 64)) -> bytes:
    """Toda blanca: no hay un aguacate que recortar."""
    salida = io.BytesIO()
    Image.new("RGB", tamanio, (255, 255, 255)).save(salida, format=formato)
    return salida.getvalue()
