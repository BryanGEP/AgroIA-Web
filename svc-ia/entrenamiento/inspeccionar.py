"""Abre el .keras original y muestra lo necesario para convertirlo y servirlo:
arquitectura, forma de la entrada, si las primeras capas ya normalizan, número de salidas
y si la última capa ya aplica softmax.

Uso (desde svc-ia/entrenamiento, con el venv activo):  python inspeccionar.py
"""

import json
import os
import zipfile

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import keras

from comun import RUTA_KERAS, usar_utf8

CAPAS_QUE_NORMALIZAN = {"Rescaling", "Normalization", "Lambda", "TFOpLambda"}


def capas_planas(modelo, prefijo=""):
    """Todas las capas, entrando en los submodelos (la VGG16 va anidada)."""
    for capa in modelo.layers:
        yield prefijo + capa.name, capa
        if isinstance(capa, keras.Model):
            yield from capas_planas(capa, prefijo + capa.name + "/")


def main():
    usar_utf8()
    with zipfile.ZipFile(RUTA_KERAS) as z:
        print("metadata.json:", z.read("metadata.json").decode())

    modelo = keras.models.load_model(RUTA_KERAS, compile=False)

    print("\n=== Arquitectura ===")
    modelo.summary(expand_nested=True)

    print("\n=== Entrada ===")
    print("forma:", modelo.input_shape, "| dtype:", modelo.inputs[0].dtype)

    print("\n=== Primeras capas (¿normalizan?) ===")
    planas = list(capas_planas(modelo))
    for nombre, capa in planas[:5]:
        print(f"  {nombre:<28} {type(capa).__name__}")
    normalizan = [
        (n, type(c).__name__) for n, c in planas if type(c).__name__ in CAPAS_QUE_NORMALIZAN
    ]
    if normalizan:
        print("  Capas que transforman la entrada:", normalizan)
    else:
        print(
            "  Ninguna capa Rescaling, Normalization ni Lambda: el modelo NO normaliza. "
            "Tampoco trae el preprocess_input de VGG16 (las aplicaciones de Keras no lo "
            "incluyen en el modelo). La normalización se hace antes, fuera del modelo."
        )

    print("\n=== Salida ===")
    ultima = modelo.layers[-1]
    activacion = getattr(ultima, "activation", None)
    nombre_act = getattr(activacion, "__name__", str(activacion))
    print("forma:", modelo.output_shape, "| número de salidas:", modelo.output_shape[-1])
    print(f"última capa: {ultima.name} ({type(ultima).__name__}), activación: {nombre_act}")
    print("¿ya aplica softmax?:", "sí" if nombre_act == "softmax" else "NO")

    resumen = {
        "keras_version_guardado": json.loads(zipfile.ZipFile(RUTA_KERAS).read("metadata.json")).get(
            "keras_version"
        ),
        "forma_entrada": list(modelo.input_shape),
        "capas_que_normalizan": normalizan,
        "salidas": modelo.output_shape[-1],
        "softmax": nombre_act == "softmax",
        "parametros": modelo.count_params(),
    }
    print("\n=== Resumen ===")
    print(json.dumps(resumen, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
