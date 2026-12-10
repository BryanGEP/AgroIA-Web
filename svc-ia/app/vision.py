"""Clasificación de imágenes de aguacate: sano, rona o antracnosis.

El modelo es `modelos/vision-v1.onnx` (VGG16 convertido a ONNX, ver
`svc-ia/entrenamiento/README.md`) y se sirve con onnxruntime en CPU. Su `.json` de al lado
dice cómo usarlo: el orden de las clases en la salida, el tamaño y layout de la entrada, el
preprocesamiento, si la salida ya es softmax, el sha256 del `.onnx` y `modelo_version`.

`obtener_clasificador()` devuelve el ClasificadorOnnx (cargado una sola vez por proceso). Si
el archivo no está o su sha256 no coincide con el `.json`, devuelve None: POST /diagnostico/
responde 503 `modelo_no_disponible` y el worker publica `diagnostico_fallido` con ese código.
Nunca se presenta un resultado inventado como real: el clasificador de prueba solo existe en
desarrollo, a pedido, y todo lo que da va marcado como prueba.
"""

import hashlib
import io
import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

from app.eventos import registrar_evento

CLASES = ("sano", "rona", "antracnosis")
RAIZ = Path(__file__).resolve().parent.parent  # svc-ia/ (o /app en el contenedor)
# Fotos de más píxeles no se abren: cuestan mucha memoria y una foto de celular tiene menos.
MAX_PIXELES = 50_000_000
METODOS = {
    "nearest": Image.Resampling.NEAREST,
    "bilinear": Image.Resampling.BILINEAR,
    "bicubic": Image.Resampling.BICUBIC,
    "lanczos": Image.Resampling.LANCZOS,
    "box": Image.Resampling.BOX,
}


@dataclass(frozen=True)
class ResultadoClasificacion:
    clase: str
    confianza: float
    probabilidades: dict[str, float]


class Clasificador(Protocol):
    modelo_version: str

    def clasificar(self, imagen: bytes) -> ResultadoClasificacion:
        """Clasifica una imagen JPG o PNG ya validada."""
        ...


class ImagenIlegible(ValueError):
    """Pillow no pudo abrir o decodificar la imagen. No vale la pena reintentar."""


class ModeloNoDisponible(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


def sha256_de(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def redondear(probabilidades: dict[str, float]) -> dict[str, float]:
    """A 4 decimales y que sumen 1 (svc-contenido lo valida). La diferencia del redondeo va
    a la clase mayor: así ninguna queda negativa y la clase elegida no cambia."""
    redondeadas = {c: round(float(p), 4) for c, p in probabilidades.items()}
    mayor = max(probabilidades, key=probabilidades.get)  # sin redondear: decide los empates
    redondeadas[mayor] = round(1 - sum(p for c, p in redondeadas.items() if c != mayor), 4)
    return redondeadas


def elegir(redondeadas: dict[str, float], originales: dict[str, float]) -> str:
    """La de mayor probabilidad mostrada; si empatan al redondear, la mayor sin redondear."""
    return max(redondeadas, key=lambda c: (redondeadas[c], originales[c]))


def softmax(valores: np.ndarray) -> np.ndarray:
    exp = np.exp(valores - valores.max())
    return exp / exp.sum()


def abrir_foto(imagen: bytes) -> Image.Image:
    """Bytes JPG/PNG → imagen RGB con la orientación EXIF corregida. ImagenIlegible si Pillow no
    puede abrirla o tiene demasiados píxeles."""
    try:
        with Image.open(io.BytesIO(imagen)) as original:
            if original.width * original.height > MAX_PIXELES:
                raise ImagenIlegible("La imagen tiene demasiados píxeles.")
            return ImageOps.exif_transpose(original).convert("RGB")
    except ImagenIlegible:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        # UnidentifiedImageError y los archivos truncados son OSError; un PNG roto, SyntaxError.
        raise ImagenIlegible("No se pudo leer la imagen.") from error


class ClasificadorOnnx:
    """El modelo de visión. Una sola InferenceSession, compartida por los hilos del worker
    (InferenceSession.run es seguro entre hilos)."""

    def __init__(
        self, ruta_onnx: Path, ruta_json: Path | None = None, interpolacion: str | None = None
    ):
        """`interpolacion` cambia la del `.json` solo para medir (evaluar.py); svc-ia usa la
        del entrenamiento."""
        ruta_json = ruta_json or ruta_onnx.with_suffix(".json")
        if not ruta_onnx.is_file():
            raise ModeloNoDisponible("sin_archivo_onnx")
        if not ruta_json.is_file():
            raise ModeloNoDisponible("sin_archivo_json")
        try:
            meta = json.loads(ruta_json.read_text(encoding="utf-8"))
            self._leer_metadatos(meta)
        except (ValueError, KeyError, TypeError) as error:
            raise ModeloNoDisponible("metadatos_invalidos") from error
        if interpolacion is not None:
            self._metodo = METODOS[interpolacion]
        if sha256_de(ruta_onnx) != meta["sha256"]:
            raise ModeloNoDisponible("sha256_distinto")
        self._sesion = ort.InferenceSession(str(ruta_onnx), providers=["CPUExecutionProvider"])

    def _leer_metadatos(self, meta: dict) -> None:
        self.modelo_version: str = meta["modelo_version"]
        self.clases: tuple[str, ...] = tuple(meta["clases"])
        if sorted(self.clases) != sorted(CLASES):
            raise ValueError(f"clases {self.clases} distintas de {CLASES}")
        entrada, pre = meta["entrada"], meta["preprocesamiento"]
        self._entrada: str = entrada["nombre"]
        self._salida: str = meta["salida"]["nombre"]
        self._ya_es_softmax = bool(meta["salida"]["softmax"])
        self._layout: str = entrada["layout"]
        if self._layout not in ("NHWC", "NCHW"):
            raise ValueError(f"layout {self._layout}")
        forma = entrada["forma"]
        alto, ancho = (forma[1], forma[2]) if self._layout == "NHWC" else (forma[2], forma[3])
        self._tamanio = (int(ancho), int(alto))
        self._metodo = METODOS[pre["interpolacion"]]
        self._escala = np.float32(pre["escala"])
        media, desviacion = pre.get("media"), pre.get("desviacion")
        self._media = None if media is None else np.asarray(media, dtype=np.float32)
        self._desviacion = None if desviacion is None else np.asarray(desviacion, np.float32)

    def preprocesar(self, imagen: bytes) -> np.ndarray:
        """Bytes JPG/PNG → lote de 1 con la forma, escala y layout del `.json`."""
        return self.preparar(abrir_foto(imagen))

    def preparar(self, foto: Image.Image) -> np.ndarray:
        """Imagen ya abierta (por ejemplo, la recortada sin fondo de `app.fondo`) → lote de 1."""
        foto = foto.convert("RGB")
        if foto.size != self._tamanio:
            foto = foto.resize(self._tamanio, self._metodo)
        arreglo = np.asarray(foto, dtype=np.float32) * self._escala
        if self._media is not None:
            arreglo = arreglo - self._media
        if self._desviacion is not None:
            arreglo = arreglo / self._desviacion
        if self._layout == "NCHW":
            arreglo = arreglo.transpose(2, 0, 1)
        return np.ascontiguousarray(arreglo[np.newaxis], dtype=np.float32)

    def clasificar(self, imagen: bytes) -> ResultadoClasificacion:
        return self.clasificar_imagen(abrir_foto(imagen))

    def clasificar_imagen(self, foto: Image.Image) -> ResultadoClasificacion:
        lote = self.preparar(foto)
        salida = np.asarray(self._sesion.run([self._salida], {self._entrada: lote})[0][0])
        salida = salida.astype(np.float64)
        if salida.shape != (len(self.clases),) or not np.isfinite(salida).all():
            raise RuntimeError(f"Salida inesperada del modelo: forma {salida.shape}.")
        if not self._ya_es_softmax:
            salida = softmax(salida)
        originales = dict(zip(self.clases, salida.tolist(), strict=True))
        probabilidades = redondear(originales)
        clase = elegir(probabilidades, originales)
        return ResultadoClasificacion(clase, probabilidades[clase], probabilidades)


class ClasificadorDePrueba:
    """SOLO PARA PROBAR EL FLUJO. No mira la imagen como un modelo: reparte las
    probabilidades a partir del hash de los bytes, así la misma foto da siempre lo mismo.
    Se activa con IA_CLASIFICADOR_PRUEBA=1 y solo con DEBUG=True (config.validar). Su
    `modelo_version` empieza con "prueba-": svc-contenido lo marca `es_prueba` y la pantalla
    avisa que no es un diagnóstico real."""

    modelo_version = "prueba-no-es-un-modelo"

    def clasificar(self, imagen: bytes) -> ResultadoClasificacion:
        huella = hashlib.sha256(imagen).digest()
        pesos = [huella[i] + 1 for i in range(len(CLASES))]
        total = sum(pesos)
        probabilidades = {c: round(p / total, 4) for c, p in zip(CLASES, pesos, strict=True)}
        # Que sumen 1 exactamente (svc-contenido lo valida con tolerancia).
        ajuste = round(1 - sum(probabilidades.values()), 4)
        probabilidades[CLASES[0]] = round(probabilidades[CLASES[0]] + ajuste, 4)
        clase = max(probabilidades, key=probabilidades.get)
        return ResultadoClasificacion(clase, probabilidades[clase], probabilidades)


_cargados: dict[Path, ClasificadorOnnx | None] = {}
_candado = threading.Lock()


def ruta_del_modelo(valor: str) -> Path:
    """IA_MODELO_VISION: una ruta relativa se toma desde svc-ia/, no desde el directorio actual."""
    ruta = Path(valor)
    return ruta if ruta.is_absolute() else RAIZ / ruta


def _cargar(ruta: Path) -> ClasificadorOnnx | None:
    try:
        return ClasificadorOnnx(ruta)
    except ModeloNoDisponible as error:
        motivo = error.motivo
    except Exception as error:  # onnxruntime no pudo crear la sesión
        motivo = f"sesion_onnx: {type(error).__name__}"
    registrar_evento(
        "modelo_vision_no_disponible", nivel=logging.WARNING, archivo=ruta.name, motivo=motivo
    )
    return None


def olvidar_clasificador() -> None:
    """Para las pruebas: la próxima llamada vuelve a cargar el modelo."""
    with _candado:
        _cargados.clear()


def obtener_clasificador() -> Clasificador | None:
    """El de prueba si se pidió (solo con DEBUG); si no, el modelo ONNX, que se carga una sola
    vez por proceso (también si falta: hay que reiniciar después de poner el archivo); None si
    no está o su sha256 no coincide."""
    from app.config import settings

    if settings.clasificador_prueba and settings.debug:
        return ClasificadorDePrueba()
    ruta = ruta_del_modelo(settings.modelo_vision)
    with _candado:  # que dos hilos del worker no lo carguen a la vez
        if ruta not in _cargados:
            _cargados[ruta] = _cargar(ruta)
        return _cargados[ruta]
