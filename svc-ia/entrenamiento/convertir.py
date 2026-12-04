"""Convierte el .keras original a ONNX y escribe svc-ia/modelos/vision-v1.json.

1. Convierte con tf2onnx (opset 17) a modelos/vision-v1-fp32.onnx: entrada "imagen"
   float32 [lote, 224, 224, 3] (NHWC, lote variable) y salida "probabilidades" [lote, 3].
2. Comprueba con hasta 20 fotos (mínimo 15) de datos/prueba/ que onnxruntime y Keras
   difieren menos de 1e-4.
3. Si el float32 pesa 25 MB o menos, ese es vision-v1.onnx. Si pesa más, aplica cuantización
   dinámica int8 de onnxruntime y comprueba que la clase predicha no cambia en esas fotos.
4. Escribe vision-v1.json con las clases, la entrada, el preprocesamiento y el sha256.

Uso (desde svc-ia/entrenamiento, con el venv activo):
    python convertir.py --tipo-foto frutos
"""

import argparse
import datetime
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import keras
import numpy as np
import onnx
import onnxruntime as ort
import tensorflow as tf
import tf2onnx
from onnxruntime.quantization import QuantType, quantize_dynamic
from onnxruntime.quantization.shape_inference import quant_pre_process

from comun import (
    CLASES_ORIGINALES,
    CLASES_SALIDA,
    DIR_MODELOS,
    ESCALA,
    RUTA_KERAS,
    RUTA_METADATOS,
    RUTA_ONNX,
    TAMANIO,
    cargar_imagen,
    fotos_de_prueba,
    usar_utf8,
)

OPSET = 17
ENTRADA = "imagen"
SALIDA = "probabilidades"
LIMITE_BYTES = 25 * 1024 * 1024
TOLERANCIA = 1e-4
# Se comparan hasta 20 fotos; con menos de 15 no se sigue (acordado con el equipo: hay 15).
N_FOTOS = 20
MIN_FOTOS = 15
RUTA_FP32 = DIR_MODELOS / "vision-v1-fp32.onnx"


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def mb(ruta: Path) -> str:
    return f"{ruta.stat().st_size / 1024 / 1024:.1f} MB"


def elegir_fotos(n: int) -> list[tuple[Path, str]]:
    """n fotos repartidas entre las clases, siempre las mismas (orden estable)."""
    por_clase = {c: [r for r, k in fotos_de_prueba() if k == c] for c in CLASES_SALIDA}
    elegidas = []
    while len(elegidas) < n and any(por_clase.values()):
        for clase in CLASES_SALIDA:
            if por_clase[clase] and len(elegidas) < n:
                elegidas.append((por_clase[clase].pop(0), clase))
    return elegidas


def convertir(modelo) -> None:
    firma = (tf.TensorSpec((None, TAMANIO[1], TAMANIO[0], 3), tf.float32, name=ENTRADA),)

    @tf.function(input_signature=firma)
    def inferir(imagen):
        return {SALIDA: modelo(imagen, training=False)}

    proto, _ = tf2onnx.convert.from_function(inferir, input_signature=firma, opset=OPSET)
    # Nombres estables de entrada y salida, sin depender de cómo los genere tf2onnx.
    _renombrar(proto, proto.graph.input[0].name, ENTRADA)
    _renombrar(proto, proto.graph.output[0].name, SALIDA)
    proto.producer_name = "tf2onnx (svc-ia/entrenamiento/convertir.py)"
    onnx.checker.check_model(proto)
    DIR_MODELOS.mkdir(parents=True, exist_ok=True)
    onnx.save(proto, RUTA_FP32)


def _renombrar(proto, viejo: str, nuevo: str) -> None:
    if viejo == nuevo:
        return
    for valor in (*proto.graph.input, *proto.graph.output):
        if valor.name == viejo:
            valor.name = nuevo
    for nodo in proto.graph.node:
        for lista in (nodo.input, nodo.output):
            for i, nombre in enumerate(lista):
                if nombre == viejo:
                    lista[i] = nuevo


def sesion(ruta: Path) -> ort.InferenceSession:
    return ort.InferenceSession(str(ruta), providers=["CPUExecutionProvider"])


def predecir_onnx(s: ort.InferenceSession, lote: np.ndarray) -> np.ndarray:
    return s.run([SALIDA], {ENTRADA: lote})[0]


def cuantizar() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        preparado = Path(tmp) / "preparado.onnx"
        quant_pre_process(str(RUTA_FP32), str(preparado))
        # QUInt8: ConvInteger de onnxruntime en CPU solo tiene implementación para uint8.
        quantize_dynamic(str(preparado), str(RUTA_ONNX), weight_type=QuantType.QUInt8)


def main():
    usar_utf8()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--tipo-foto",
        required=True,
        choices=["frutos", "hojas", "ambos"],
        help="Qué fotos se usaron para entrenar (va en vision-v1.json).",
    )
    args = parser.parse_args()

    fotos = elegir_fotos(N_FOTOS)
    if len(fotos) < MIN_FOTOS:
        raise SystemExit(f"Hacen falta {MIN_FOTOS} fotos en datos/prueba/; hay {len(fotos)}.")
    lote = np.stack([cargar_imagen(r) for r, _ in fotos])

    print(f"Abriendo {RUTA_KERAS.name}...")
    modelo = keras.models.load_model(RUTA_KERAS, compile=False)
    p_keras = modelo.predict(lote, verbose=0)

    print(f"Convirtiendo con tf2onnx {tf2onnx.__version__} (opset {OPSET})...")
    convertir(modelo)
    print(f"  {RUTA_FP32.relative_to(DIR_MODELOS.parent)}: {mb(RUTA_FP32)}")

    s32 = sesion(RUTA_FP32)
    entrada = s32.get_inputs()[0]
    print(f"  entrada: {entrada.name} {entrada.shape} {entrada.type}")
    p_fp32 = predecir_onnx(s32, lote)
    # Lote variable: la misma foto sola debe dar lo mismo que dentro del lote.
    p_uno = predecir_onnx(s32, lote[:1])
    dif_fp32 = float(np.abs(p_fp32 - p_keras).max())
    dif_lote = float(np.abs(p_uno[0] - p_fp32[0]).max())
    print(f"\nKeras vs onnxruntime float32 ({len(fotos)} fotos): diferencia máxima {dif_fp32:.2e}")
    print(f"  lote de 1 vs lote de {len(fotos)}: diferencia máxima {dif_lote:.2e}")
    if dif_fp32 >= TOLERANCIA or dif_lote >= TOLERANCIA:
        raise SystemExit(f"La conversión no pasa: diferencia >= {TOLERANCIA}. No se sigue.")

    clases_keras = p_keras.argmax(axis=1)
    cuantizacion = None
    if RUTA_FP32.stat().st_size <= LIMITE_BYTES:
        shutil.copyfile(RUTA_FP32, RUTA_ONNX)
        p_final = p_fp32
    else:
        print(f"\n{mb(RUTA_FP32)} > 25 MB: cuantización dinámica int8...")
        cuantizar()
        # De una en una, como svc-ia: la escala de la cuantización dinámica depende del lote.
        s8 = sesion(RUTA_ONNX)
        p_final = np.concatenate([predecir_onnx(s8, lote[i : i + 1]) for i in range(len(lote))])
        cuantizacion = "int8 dinámica (onnxruntime.quantization.quantize_dynamic, pesos QUInt8)"
        cambian = [
            (fotos[i][0].name, CLASES_SALIDA[clases_keras[i]], CLASES_SALIDA[c])
            for i, c in enumerate(p_final.argmax(axis=1))
            if c != clases_keras[i]
        ]
        dif = np.abs(p_final - p_keras)
        print(f"  {RUTA_ONNX.name}: {mb(RUTA_ONNX)}")
        print(f"  cambio de probabilidad vs Keras: máximo {dif.max():.4f}, medio {dif.mean():.4f}")
        print(f"  fotos con clase distinta a Keras: {len(cambian)} de {len(fotos)}")
        for nombre, antes, despues in cambian:
            print(f"    {nombre}: {antes} -> {despues}")
        if cambian:
            raise SystemExit("La cuantización cambia la clase predicha. No se escribe el JSON.")

    print(f"\nFoto | real | Keras | ONNX final (probabilidades en orden {CLASES_SALIDA})")
    for (ruta, real), pk, pf in zip(fotos, p_keras, p_final, strict=True):
        print(
            f"  {ruta.name:<28} {real:<12} {CLASES_SALIDA[pk.argmax()]:<12} "
            f"{CLASES_SALIDA[pf.argmax()]:<12} {np.round(pf.astype(float), 4).tolist()}"
        )

    pesa_mas = RUTA_ONNX.stat().st_size > LIMITE_BYTES
    metadatos = {
        "modelo_version": "aguacate-vgg16-v1",
        "archivo": RUTA_ONNX.name,
        "sha256": sha256(RUTA_ONNX),
        "fecha": datetime.date.today().isoformat(),
        "clases": list(CLASES_SALIDA),
        "clases_originales": list(CLASES_ORIGINALES),
        "entrada": {
            "nombre": ENTRADA,
            "forma": [None, TAMANIO[1], TAMANIO[0], 3],
            "layout": "NHWC",
            "tipo": "float32",
            "color": "RGB",
        },
        "salida": {"nombre": SALIDA, "forma": [None, len(CLASES_SALIDA)], "softmax": True},
        "preprocesamiento": {
            "redimensionado": "directo a 224x224, sin conservar la proporción ni recortar",
            "interpolacion": "nearest",
            "escala": ESCALA,
            "media": None,
            "desviacion": None,
            "rango": [0.0, 1.0],
        },
        "tipo_foto": args.tipo_foto,
        "opset": OPSET,
        "cuantizacion": cuantizacion,
        "origen": {
            "archivo": RUTA_KERAS.name,
            "sha256": sha256(RUTA_KERAS),
            "keras": keras.__version__,
            "tensorflow": tf.__version__,
            "notebook": "Entregable3V4.ipynb",
        },
        "conversion": {
            "tf2onnx": tf2onnx.__version__,
            "onnxruntime": ort.__version__,
            "diferencia_max_fp32_vs_keras": dif_fp32,
            "fotos_comparadas": len(fotos),
        },
    }
    RUTA_METADATOS.write_text(
        json.dumps(metadatos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\nEscrito {RUTA_METADATOS.name} (sha256 {metadatos['sha256'][:16]}...)")
    if pesa_mas:
        print(
            f"\nAVISO: {RUTA_ONNX.name} pesa {mb(RUTA_ONNX)} (> 25 MB): NO va en git. "
            "Agrega svc-ia/modelos/vision-v1.onnx a .gitignore y guárdalo fuera del repo."
        )


if __name__ == "__main__":
    main()
