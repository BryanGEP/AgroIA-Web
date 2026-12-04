"""Clasificador ONNX (app.vision) sin cargar el modelo real: una sesión falsa de onnxruntime
devuelve una salida fija, y el `.onnx` es un archivo de bytes cualquiera con su sha256."""

import hashlib
import io
import json
import math
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app import vision
from app.config import settings
from app.vision import (
    CLASES,
    ClasificadorDePrueba,
    ClasificadorOnnx,
    ImagenIlegible,
    obtener_clasificador,
)

JSON_REAL = Path(__file__).resolve().parent.parent / "modelos" / "vision-v1.json"


def metadatos(**cambios) -> dict:
    """Como el vision-v1.json real (orden de salida: antracnosis, sano, rona)."""
    meta = {
        "modelo_version": "aguacate-prueba-v1",
        "sha256": "",
        "clases": ["antracnosis", "sano", "rona"],
        "entrada": {"nombre": "imagen", "forma": [None, 224, 224, 3], "layout": "NHWC"},
        "salida": {"nombre": "probabilidades", "forma": [None, 3], "softmax": True},
        "preprocesamiento": {
            "interpolacion": "nearest",
            "escala": 1 / 255,
            "media": None,
            "desviacion": None,
        },
    }
    meta.update(cambios)
    return meta


class SesionFalsa:
    """Sustituye a onnxruntime.InferenceSession: devuelve `salida` y guarda la entrada."""

    salida: list[float] = [0.2, 0.5, 0.3]
    creadas = 0

    def __init__(self, ruta, providers):
        assert providers == ["CPUExecutionProvider"]
        type(self).creadas += 1
        self.recibido = None

    def run(self, salidas, entradas):
        assert salidas == ["probabilidades"]
        [(nombre, lote)] = entradas.items()
        assert nombre == "imagen"
        self.recibido = lote
        return [np.array([type(self).salida], dtype=np.float32)]


@pytest.fixture
def modelo(tmp_path, monkeypatch):
    """Escribe un .onnx falso con su .json; devuelve una función para cambiar el .json."""
    SesionFalsa.creadas = 0
    monkeypatch.setattr(vision.ort, "InferenceSession", SesionFalsa)
    ruta = tmp_path / "vision-v1.onnx"
    ruta.write_bytes(b"no es un modelo de verdad")

    def escribir(valores=(0.2, 0.5, 0.3), sha256=None, **cambios) -> Path:
        """`valores`: lo que devuelve la sesión; `cambios`: llaves del .json."""
        monkeypatch.setattr(SesionFalsa, "salida", list(valores))
        meta = metadatos(**cambios)
        meta["sha256"] = sha256 or hashlib.sha256(ruta.read_bytes()).hexdigest()
        ruta.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
        return ruta

    return escribir


def png(ancho=10, alto=6, color=(51, 102, 255)) -> bytes:
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), color).save(salida, "PNG")
    return salida.getvalue()


# --- Clasificar -----------------------------------------------------------------------------


def test_con_logits_aplica_softmax_y_mapea_en_el_orden_del_json(modelo):
    salida = {"nombre": "probabilidades", "forma": [None, 3], "softmax": False}
    clasificador = ClasificadorOnnx(modelo(valores=(2.0, 0.5, -1.0), salida=salida))

    resultado = clasificador.clasificar(png())

    assert list(resultado.probabilidades) == ["antracnosis", "sano", "rona"]
    esperado = np.exp([2.0, 0.5, -1.0]) / np.exp([2.0, 0.5, -1.0]).sum()
    for clase, p in zip(["antracnosis", "sano", "rona"], esperado, strict=True):
        assert resultado.probabilidades[clase] == pytest.approx(p, abs=1e-4)
    assert math.isclose(sum(resultado.probabilidades.values()), 1, abs_tol=1e-9)
    assert resultado.clase == "antracnosis"
    assert resultado.confianza == max(resultado.probabilidades.values())
    assert clasificador.modelo_version == "aguacate-prueba-v1"


def test_con_softmax_no_lo_vuelve_a_aplicar_y_ajusta_el_redondeo(modelo):
    clasificador = ClasificadorOnnx(modelo(valores=(0.33333, 0.33333, 0.33334)))

    resultado = clasificador.clasificar(png())

    # 0.3333 * 3 = 0.9999: la diferencia va a la mayor (rona), que sigue siendo la elegida.
    assert resultado.probabilidades == {"antracnosis": 0.3333, "sano": 0.3333, "rona": 0.3334}
    assert math.isclose(sum(resultado.probabilidades.values()), 1, abs_tol=1e-9)
    assert (resultado.clase, resultado.confianza) == ("rona", 0.3334)


def test_si_empatan_al_redondear_gana_la_mayor_sin_redondear(modelo):
    resultado = ClasificadorOnnx(modelo(valores=(0.33333, 0.33334, 0.33333))).clasificar(png())

    assert (resultado.clase, resultado.confianza) == ("sano", 0.3334)


def test_las_probabilidades_tienen_4_decimales(modelo):
    resultado = ClasificadorOnnx(modelo(valores=(0.123456, 0.654321, 0.222223))).clasificar(png())

    assert all(round(p, 4) == p for p in resultado.probabilidades.values())
    assert resultado.clase == "sano"


# --- Preprocesamiento -----------------------------------------------------------------------


def test_preprocesa_con_la_forma_y_la_escala_del_json(modelo):
    clasificador = ClasificadorOnnx(modelo())

    lote = clasificador.preprocesar(png(color=(51, 102, 255)))

    assert lote.shape == (1, 224, 224, 3)
    assert lote.dtype == np.float32
    np.testing.assert_allclose(lote[0, 0, 0], [0.2, 0.4, 1.0], rtol=1e-6)


def test_preprocesa_en_nchw_si_el_json_lo_pide(modelo):
    entrada = {"nombre": "imagen", "forma": [None, 3, 224, 224], "layout": "NCHW"}
    clasificador = ClasificadorOnnx(modelo(entrada=entrada))

    assert clasificador.preprocesar(png()).shape == (1, 3, 224, 224)


def test_aplica_media_y_desviacion_si_el_json_las_trae(modelo):
    pre = {"interpolacion": "bilinear", "escala": 1 / 255, "media": [0.5, 0.5, 0.5],
           "desviacion": [0.5, 0.5, 0.5]}  # fmt: skip
    clasificador = ClasificadorOnnx(modelo(preprocesamiento=pre))

    lote = clasificador.preprocesar(png(color=(0, 255, 51)))

    np.testing.assert_allclose(lote[0, 5, 5], [-1.0, 1.0, -0.6], atol=1e-6)


def test_gira_la_foto_segun_su_exif_antes_de_redimensionar(modelo):
    # Guardada horizontal: mitad de arriba roja y de abajo azul. EXIF 6 = el celular la
    # tomó girada; al mostrarla (90° a la derecha) lo de arriba queda a la derecha.
    foto = Image.new("RGB", (40, 20), (0, 0, 255))
    foto.paste((255, 0, 0), (0, 0, 40, 10))
    exif = Image.Exif()
    exif[0x0112] = 6
    salida = io.BytesIO()
    foto.save(salida, "JPEG", quality=95, exif=exif.tobytes())

    lote = ClasificadorOnnx(modelo()).preprocesar(salida.getvalue())

    izquierda, derecha = lote[0, 112, 20], lote[0, 112, 200]
    assert derecha[0] > 0.8 and derecha[2] < 0.2  # roja
    assert izquierda[2] > 0.8 and izquierda[0] < 0.2  # azul


def test_png_con_transparencia_se_convierte_a_rgb(modelo):
    salida = io.BytesIO()
    Image.new("RGBA", (8, 8), (255, 0, 0, 128)).save(salida, "PNG")

    assert ClasificadorOnnx(modelo()).preprocesar(salida.getvalue()).shape == (1, 224, 224, 3)


@pytest.mark.parametrize(
    "contenido",
    [b"\xff\xd8\xff\xe0" + b"\x00" * 64, png()[:40], b"\x89PNG\r\n\x1a\n" + b"basura" * 10],
)
def test_una_imagen_que_pillow_no_puede_abrir_lanza_imagen_ilegible(modelo, contenido):
    with pytest.raises(ImagenIlegible):
        ClasificadorOnnx(modelo()).clasificar(contenido)


def test_una_imagen_con_demasiados_pixeles_lanza_imagen_ilegible(modelo, monkeypatch):
    monkeypatch.setattr(vision, "MAX_PIXELES", 59)

    with pytest.raises(ImagenIlegible, match="píxeles"):
        ClasificadorOnnx(modelo()).preprocesar(png(10, 6))


# --- obtener_clasificador -------------------------------------------------------------------


@pytest.fixture
def avisos(monkeypatch):
    registrados = []
    monkeypatch.setattr(
        vision, "registrar_evento", lambda evento, **datos: registrados.append((evento, datos))
    )
    return registrados


def test_con_el_archivo_y_el_sha256_correcto_carga_el_modelo_una_sola_vez(modelo, monkeypatch):
    monkeypatch.setattr(settings, "modelo_vision", str(modelo()))

    primero, segundo = obtener_clasificador(), obtener_clasificador()

    assert isinstance(primero, ClasificadorOnnx)
    assert primero is segundo
    assert SesionFalsa.creadas == 1


def test_sha256_distinto_devuelve_none_y_avisa(modelo, monkeypatch, avisos):
    monkeypatch.setattr(settings, "modelo_vision", str(modelo(sha256="0" * 64)))

    assert obtener_clasificador() is None
    assert SesionFalsa.creadas == 0
    [(evento, datos)] = avisos
    assert evento == "modelo_vision_no_disponible"
    assert datos["motivo"] == "sha256_distinto"


def test_archivo_inexistente_devuelve_none_y_avisa(tmp_path, monkeypatch, avisos):
    monkeypatch.setattr(settings, "modelo_vision", str(tmp_path / "no-existe.onnx"))

    assert obtener_clasificador() is None
    assert avisos[0][1]["motivo"] == "sin_archivo_onnx"


def test_clases_distintas_en_el_json_devuelve_none(modelo, monkeypatch, avisos):
    ruta = modelo(clases=["sano", "rona", "mildiu"])
    monkeypatch.setattr(settings, "modelo_vision", str(ruta))

    assert obtener_clasificador() is None
    assert avisos[0][1]["motivo"] == "metadatos_invalidos"


def test_con_debug_y_la_variable_gana_el_de_prueba(modelo, monkeypatch):
    monkeypatch.setattr(settings, "modelo_vision", str(modelo()))
    monkeypatch.setattr(settings, "clasificador_prueba", True)
    monkeypatch.setattr(settings, "debug", True)

    assert isinstance(obtener_clasificador(), ClasificadorDePrueba)
    assert SesionFalsa.creadas == 0


def test_una_ruta_relativa_se_toma_desde_svc_ia():
    assert vision.ruta_del_modelo("modelos/vision-v1.onnx") == JSON_REAL.with_suffix(".onnx")


# --- El vision-v1.json real -----------------------------------------------------------------


def test_el_json_real_tiene_exactamente_las_clases_de_clases():
    meta = json.loads(JSON_REAL.read_text(encoding="utf-8"))

    assert len(meta["clases"]) == len(CLASES)
    assert set(meta["clases"]) == set(CLASES)
