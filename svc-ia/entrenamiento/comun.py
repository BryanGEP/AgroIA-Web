"""Rutas y preprocesamiento compartidos por inspeccionar.py, convertir.py y evaluar.py.

El preprocesamiento replica el de validación y prueba del notebook (Entregable3V4.ipynb):
`ImageDataGenerator(rescale=1./255).flow_from_dataframe(target_size=(224, 224))`, que carga
cada foto con `keras.utils.load_img`: la convierte a RGB y la redimensiona directo a 224x224
(sin conservar la proporción ni recortar) con interpolación NEAREST, que es la que usa
flow_from_dataframe por defecto. Después multiplica por 1/255: valores de 0 a 1.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

DIR = Path(__file__).resolve().parent
RUTA_KERAS = DIR / "original" / "modeloV4_aguacate.keras"
DIR_PRUEBA = DIR / "datos" / "prueba"
DIR_CAMPO = DIR / "datos" / "campo"  # fotos de Commons (fotos_campo.py)
DIR_MODELOS = DIR.parent / "modelos"
RUTA_ONNX = DIR_MODELOS / "vision-v1.onnx"
RUTA_ONNX_INT8 = DIR_MODELOS / "vision-v1-int8.onnx"
RUTA_METADATOS = DIR_MODELOS / "vision-v1.json"
RUTA_METRICAS = DIR / "metricas.json"
RUTA_METRICAS_CAMPO = DIR / "metricas-campo.json"
RUTA_FOTOS_CAMPO = DIR / "fotos_campo.csv"  # origen, autor y licencia de cada foto de campo

TAMANIO = (224, 224)  # (ancho, alto)
ESCALA = 1.0 / 255.0

# Orden de la salida del modelo. En el notebook, LabelEncoder().fit_transform(df["Condition"])
# ordena alfabéticamente: {'Anthracnose': 0, 'Healthy': 1, 'Scab': 2} (impreso en la celda 7).
CLASES_ORIGINALES = ("Anthracnose", "Healthy", "Scab")
# Las mismas, con los nombres de CLASES de svc-ia/app/vision.py (Scab = roña del aguacate).
CLASES_SALIDA = ("antracnosis", "sano", "rona")

EXTENSIONES = {".jpg", ".jpeg", ".png"}


def usar_utf8():
    """La consola de Windows usa cp1252; model.summary() y los acentos necesitan UTF-8."""
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8")


def cargar_imagen(ruta: Path) -> np.ndarray:
    """Foto -> arreglo float32 (224, 224, 3) RGB con valores de 0 a 1 (layout NHWC sin lote)."""
    with Image.open(ruta) as img:
        img = img.convert("RGB")
        if img.size != TAMANIO:
            img = img.resize(TAMANIO, Image.Resampling.NEAREST)
        arreglo = np.asarray(img, dtype=np.float32)
    return arreglo * np.float32(ESCALA)


def fotos_de_prueba(directorio: Path = DIR_PRUEBA) -> list[tuple[Path, str]]:
    """(ruta, clase) de <directorio>/<clase>/, con <clase> en CLASES_SALIDA. Orden estable."""
    if not directorio.is_dir():
        raise SystemExit(f"No existe {directorio}. Coloca las fotos en {directorio.name}/<clase>/.")
    desconocidas = sorted(
        d.name for d in directorio.iterdir() if d.is_dir() and d.name not in CLASES_SALIDA
    )
    if desconocidas:
        raise SystemExit(
            f"Carpetas que no son una clase {CLASES_SALIDA}: {desconocidas}. Renómbralas."
        )
    fotos = []
    for clase in CLASES_SALIDA:
        carpeta = directorio / clase
        if carpeta.is_dir():
            fotos += [
                (r, clase)
                for r in sorted(carpeta.iterdir())
                if r.is_file() and r.suffix.lower() in EXTENSIONES
            ]
    if not fotos:
        raise SystemExit(f"No hay fotos .jpg/.jpeg/.png en {directorio}/<clase>/.")
    return fotos
