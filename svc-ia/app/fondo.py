"""Quitar el fondo de la foto antes de clasificarla (preprocesamiento `fondo-<modelo>-v1`).

El modelo de visión se entrenó con fotos del dataset que ya tenían el fondo blanco; una foto de
campo con hojas, manos o tierra detrás lo confunde. Este módulo repite el preprocesamiento del
proyecto original (`deteccion-aguacate/v2/main.py`) antes de clasificar:

1. Quitar el fondo con una red U²-Net y dejarlo blanco.
2. Recortar al aguacate (píxeles que no son blancos) con un margen del 5 %.
3. Centrarlo en un lienzo cuadrado blanco.

El redimensionado a 224x224 y la escala /255 no se hacen aquí: los hace `ClasificadorOnnx` con
la interpolación del entrenamiento (`modelos/vision-v1.json`).

**Paso 1, tomado de rembg.** rembg (https://github.com/danielgatis/rembg, licencia MIT,
Copyright (c) 2020 Daniel Gatis) trae scipy, scikit-image, pymatting y numba, que no usamos.
Aquí se reproduce solo lo que hace `rembg.remove()` con sus valores por omisión (sin *alpha
matting* ni posprocesado de la máscara), con las versiones de las sesiones `u2net`, `u2netp` e
`isnet-general-use` de rembg 2.0.87: corregir la orientación EXIF, redimensionar con LANCZOS al
tamaño de la red, normalizar, correr el `.onnx`, normalizar la salida entre su mínimo y su
máximo, reescalar la máscara con LANCZOS y recortar con `Image.composite`. La equivalencia con
rembg==2.0.87 se comprueba con `svc-ia/entrenamiento/comparar_rembg.py`. Los modelos U²-Net
(https://github.com/xuebinqin/U-2-Net) y IS-Net (https://github.com/xuebinqin/DIS) son Apache-2.0.

**Pasos 2 y 3**, iguales a `remove_background` y `crop_to_subject` de v2.

`QuitadorDeFondo` recibe la función que predice la máscara (inyectable): las pruebas no
necesitan el modelo. Si el modelo no está, la predicción falla o no queda un objeto, el
resultado lo dice (`ResultadoFondo.motivo`) y el diagnóstico queda «no concluyente», nunca un
error.
"""

import io
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

from app.eventos import registrar_evento

MARGEN = 0.05  # 5 % de margen alrededor del aguacate, como en v2
BLANCO = 250  # un píxel con algún canal menor que esto no es fondo (v2: np.any(arr < 250))
# Menos de esta fracción de la imagen con objeto: no se encontró un aguacate.
MIN_FRACCION_OBJETO = 0.005
MAX_PIXELES = 50_000_000

# Sesiones de rembg 2.0.87: tamaño de entrada, media y desviación de la normalización, y si
# recorta la salida a [0, 1] antes de pasarla a 0-255 (solo u2net lo hace).
IMAGENET = {"media": (0.485, 0.456, 0.406), "desviacion": (0.229, 0.224, 0.225)}
MODELOS = {
    "u2net": {"tamanio": (320, 320), **IMAGENET, "recorta": True},
    "u2netp": {"tamanio": (320, 320), **IMAGENET, "recorta": False},
    "isnet-general-use": {
        "tamanio": (1024, 1024),
        "media": (0.5, 0.5, 0.5),
        "desviacion": (1.0, 1.0, 1.0),
        "recorta": False,
    },
}

SIN_OBJETO = "sin_objeto"
FONDO_FALLO = "fondo_fallo"
SIN_MODELO_FONDO = "sin_modelo_fondo"

PredecirMascara = Callable[[Image.Image], Image.Image]


@dataclass(frozen=True)
class ResultadoFondo:
    """La imagen recortada sobre un lienzo cuadrado blanco, lista para el clasificador, o el
    motivo por el que no se pudo (`sin_objeto`, `fondo_fallo` o `sin_modelo_fondo`)."""

    imagen: Image.Image | None
    motivo: str | None = None
    fraccion_objeto: float = 0.0

    @property
    def concluyente(self) -> bool:
        return self.imagen is not None


def abrir(imagen: bytes) -> Image.Image:
    """Bytes → imagen con la orientación EXIF corregida (como `fix_image_orientation` de rembg)."""
    with Image.open(io.BytesIO(imagen)) as original:
        if original.width * original.height > MAX_PIXELES:
            raise ValueError("La imagen tiene demasiados píxeles.")
        original.load()
        return ImageOps.exif_transpose(original)


class SesionU2Net:
    """Predicción de la máscara con un `.onnx` de rembg. Una sola InferenceSession por proceso,
    compartida por los hilos del worker (InferenceSession.run es seguro entre hilos)."""

    def __init__(self, ruta_onnx: Path, nombre: str):
        if nombre not in MODELOS:
            raise ValueError(f"modelo de fondo desconocido: {nombre}")
        self.nombre = nombre
        self._config = MODELOS[nombre]
        opciones = ort.SessionOptions()
        self._sesion = ort.InferenceSession(
            str(ruta_onnx), sess_options=opciones, providers=["CPUExecutionProvider"]
        )
        self._entrada = self._sesion.get_inputs()[0].name

    def _normalizar(self, imagen: Image.Image) -> np.ndarray:
        """`BaseSession.normalize` de rembg."""
        cfg = self._config
        im = imagen.convert("RGB").resize(cfg["tamanio"], Image.Resampling.LANCZOS)
        arreglo = np.array(im)
        arreglo = arreglo / max(np.max(arreglo), 1e-6)
        normalizada = np.zeros((arreglo.shape[0], arreglo.shape[1], 3))
        for canal in range(3):
            normalizada[:, :, canal] = (arreglo[:, :, canal] - cfg["media"][canal]) / cfg[
                "desviacion"
            ][canal]
        return np.expand_dims(normalizada.transpose((2, 0, 1)), 0).astype(np.float32)

    def __call__(self, imagen: Image.Image) -> Image.Image:
        """`predict` de la sesión de rembg: la máscara (modo L) del tamaño de la imagen."""
        salida = self._sesion.run(None, {self._entrada: self._normalizar(imagen)})
        pred = salida[0][:, 0, :, :]
        maximo, minimo = np.max(pred), np.min(pred)
        pred = np.squeeze((pred - minimo) / (maximo - minimo))
        if self._config["recorta"]:
            pred = pred.clip(0, 1)
        mascara = Image.fromarray((pred * 255).astype("uint8"), mode="L")
        return mascara.resize(imagen.size, Image.Resampling.LANCZOS)


def quitar_fondo(imagen: Image.Image, mascara: Image.Image) -> Image.Image:
    """El recorte de rembg (`naive_cutout`: composite sobre un RGBA transparente) puesto sobre
    blanco, como `remove_background` de v2 (que abre el PNG de rembg y lo pega con su alfa)."""
    vacia = Image.new("RGBA", imagen.size, 0)
    recorte = Image.composite(imagen, vacia, mascara)
    fondo = Image.new("RGBA", recorte.size, (255, 255, 255, 255))
    fondo.paste(recorte, mask=recorte.split()[3])
    return fondo.convert("RGB")


def recortar_al_objeto(
    imagen: Image.Image, margen: float = MARGEN
) -> tuple[Image.Image | None, float]:
    """`crop_to_subject` de v2: caja de los píxeles que no son blancos, más el margen, centrada
    en un lienzo cuadrado blanco. Devuelve también la fracción de la imagen que es objeto; si es
    menor que MIN_FRACCION_OBJETO, no hay aguacate que clasificar (None)."""
    arreglo = np.array(imagen)
    mascara = np.any(arreglo < BLANCO, axis=2)
    fraccion = float(mascara.mean())
    if fraccion < MIN_FRACCION_OBJETO:
        return None, fraccion
    filas = np.any(mascara, axis=1)
    columnas = np.any(mascara, axis=0)
    rmin, rmax = np.where(filas)[0][[0, -1]]
    cmin, cmax = np.where(columnas)[0][[0, -1]]
    alto, ancho = arreglo.shape[:2]
    pad_r = int((rmax - rmin) * margen)
    pad_c = int((cmax - cmin) * margen)
    rmin, rmax = max(0, rmin - pad_r), min(alto, rmax + pad_r)
    cmin, cmax = max(0, cmin - pad_c), min(ancho, cmax + pad_c)
    recortada = imagen.crop((cmin, rmin, cmax, rmax))
    lado = max(recortada.width, recortada.height)
    lienzo = Image.new("RGB", (lado, lado), (255, 255, 255))
    lienzo.paste(recortada, ((lado - recortada.width) // 2, (lado - recortada.height) // 2))
    return lienzo, fraccion


class QuitadorDeFondo:
    """Pasos 1 a 3. `predecir` es la función de la máscara (SesionU2Net o una falsa en las
    pruebas); None si el modelo de fondo no está disponible."""

    def __init__(self, predecir: PredecirMascara | None, nombre: str):
        self._predecir = predecir
        self.version = f"fondo-{nombre}-v1"

    def procesar(self, imagen: Image.Image) -> ResultadoFondo:
        if self._predecir is None:
            return ResultadoFondo(None, SIN_MODELO_FONDO)
        try:
            mascara = self._predecir(imagen)
            sin_fondo = quitar_fondo(imagen, mascara)
        except Exception as error:  # onnxruntime, Pillow o la imagen: no es un error del usuario
            registrar_evento("fondo_fallo", nivel=logging.WARNING, motivo=type(error).__name__)
            return ResultadoFondo(None, FONDO_FALLO)
        recortada, fraccion = recortar_al_objeto(sin_fondo)
        if recortada is None:
            return ResultadoFondo(None, SIN_OBJETO, fraccion)
        return ResultadoFondo(recortada, None, fraccion)


_cargados: dict[tuple[Path, str], QuitadorDeFondo] = {}
_candado = threading.Lock()


def _cargar(ruta: Path, nombre: str) -> QuitadorDeFondo:
    try:
        return QuitadorDeFondo(SesionU2Net(ruta, nombre), nombre)
    except Exception as error:  # sin archivo o sesión que no se pudo crear
        registrar_evento(
            "modelo_fondo_no_disponible", nivel=logging.WARNING, archivo=ruta.name,
            motivo=type(error).__name__,
        )  # fmt: skip
        return QuitadorDeFondo(None, nombre)


def obtener_quitador() -> QuitadorDeFondo:
    """El de la configuración (IA_FONDO_MODELO en U2NET_HOME), cargado una vez por proceso."""
    from app.config import settings

    nombre = settings.fondo_modelo
    ruta = Path(settings.u2net_home) / f"{nombre}.onnx"
    with _candado:
        if (ruta, nombre) not in _cargados:
            _cargados[(ruta, nombre)] = _cargar(ruta, nombre)
        return _cargados[(ruta, nombre)]


def olvidar_quitador() -> None:
    """Para las pruebas: la próxima llamada vuelve a cargar el modelo."""
    with _candado:
        _cargados.clear()
