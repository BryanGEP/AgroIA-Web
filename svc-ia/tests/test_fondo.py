"""Quitar el fondo (app/fondo.py) y el diagnóstico completo (app/diagnostico.py), sin el modelo de
U²-Net: la máscara la da una función falsa. La equivalencia con rembg 2.0.87 se comprueba aparte
con svc-ia/entrenamiento/comparar_rembg.py (necesita el modelo real)."""

import io

import numpy as np
import pytest
from PIL import Image

from app import diagnostico, fondo
from app.config import Settings, validar
from app.vision import ImagenIlegible, ResultadoClasificacion
from tests.imagenes import blanca, foto


def abrir(datos: bytes) -> Image.Image:
    return Image.open(io.BytesIO(datos)).convert("RGB")


def mascara_de_la_elipse(imagen: Image.Image) -> Image.Image:
    """Lo que haría U²-Net con `foto()`: el objeto es lo que no es del color del fondo."""
    arreglo = np.asarray(imagen.convert("RGB"), dtype=np.int16)
    distinto = np.abs(arreglo - np.array([200, 210, 190])).sum(axis=2) > 60
    return Image.fromarray((distinto * 255).astype("uint8"), mode="L")


class ClasificadorFijo:
    modelo_version = "aguacate-prueba-v1"

    def __init__(self, confianza=0.91):
        self.confianza = confianza
        self.recibida = None

    def clasificar_imagen(self, imagen):
        self.recibida = imagen
        resto = round((1 - self.confianza) / 2, 4)
        return ResultadoClasificacion(
            "sano", self.confianza, {"sano": self.confianza, "rona": resto, "antracnosis": resto}
        )


# --- app/fondo.py ------------------------------------------------------------------------------


def test_quita_el_fondo_y_recorta_al_objeto_en_un_cuadrado_blanco():
    quitador = fondo.QuitadorDeFondo(mascara_de_la_elipse, "u2netp")

    resultado = quitador.procesar(abrir(foto(tamanio=(120, 60))))

    assert resultado.concluyente and resultado.motivo is None
    imagen = resultado.imagen
    assert imagen.width == imagen.height  # lienzo cuadrado
    arreglo = np.asarray(imagen)
    assert (arreglo[0, 0] == 255).all() and (arreglo[-1, -1] == 255).all()  # fondo blanco
    centro = arreglo[imagen.height // 2, imagen.width // 2]
    assert abs(int(centro[1]) - 120) < 10  # el verde del objeto quedó al centro
    # Recortado: la elipse ocupa la mitad del ancho de la foto (60 de 120 px) más el 5 %.
    assert imagen.width < 80
    assert 0 < resultado.fraccion_objeto < 1


def test_una_imagen_sin_objeto_no_es_concluyente():
    quitador = fondo.QuitadorDeFondo(lambda imagen: Image.new("L", imagen.size, 255), "u2netp")

    resultado = quitador.procesar(abrir(blanca()))

    assert not resultado.concluyente
    assert resultado.motivo == fondo.SIN_OBJETO
    assert resultado.imagen is None


def test_una_mascara_vacia_no_es_concluyente():
    quitador = fondo.QuitadorDeFondo(lambda imagen: Image.new("L", imagen.size, 0), "u2netp")

    assert quitador.procesar(abrir(foto())).motivo == fondo.SIN_OBJETO


def test_si_la_mascara_falla_no_es_concluyente_ni_lanza():
    def falla(imagen):
        raise RuntimeError("onnxruntime: error")

    resultado = fondo.QuitadorDeFondo(falla, "u2netp").procesar(abrir(foto()))

    assert resultado.motivo == fondo.FONDO_FALLO and resultado.imagen is None


def test_sin_el_modelo_de_fondo_no_es_concluyente(monkeypatch, tmp_path):
    from app.config import settings

    monkeypatch.setattr(settings, "u2net_home", str(tmp_path))  # no hay u2netp.onnx
    fondo.olvidar_quitador()

    quitador = fondo.obtener_quitador()

    assert quitador.procesar(abrir(foto())).motivo == fondo.SIN_MODELO_FONDO
    assert quitador.version == "fondo-u2netp-v1"
    fondo.olvidar_quitador()


def test_la_sesion_normaliza_la_salida_y_devuelve_la_mascara_del_tamanio_de_la_foto(monkeypatch):
    """SesionU2Net con una InferenceSession falsa: entrada 1x3x320x320 y salida reescalada."""
    recibido = {}

    class SesionFalsa:
        def __init__(self, *args, **kwargs):
            pass

        def get_inputs(self):
            return [type("Entrada", (), {"name": "input.1"})()]

        def run(self, salidas, entradas):
            recibido.update(entradas)
            pred = np.zeros((1, 1, 320, 320), dtype=np.float32)
            pred[0, 0, 80:240, 80:240] = 7.0  # cualquier escala: se normaliza entre 0 y 1
            pred[0, 0, 0, 0] = -3.0
            return [pred]

    monkeypatch.setattr(fondo.ort, "InferenceSession", SesionFalsa)
    sesion = fondo.SesionU2Net("u2netp.onnx", "u2netp")

    mascara = sesion(abrir(foto(tamanio=(200, 100))))

    assert recibido["input.1"].shape == (1, 3, 320, 320)
    assert recibido["input.1"].dtype == np.float32
    assert mascara.mode == "L" and mascara.size == (200, 100)
    arreglo = np.asarray(mascara)
    assert arreglo[50, 100] == 255 and arreglo[2, 2] < 128


def test_un_modelo_de_fondo_desconocido_no_arranca():
    with pytest.raises(RuntimeError, match="IA_FONDO_MODELO"):
        validar(Settings(fondo_modelo="otro"))
    with pytest.raises(RuntimeError, match="IA_VISION_CONFIANZA_MINIMA"):
        validar(Settings(vision_confianza_minima=1.5))


# --- app/diagnostico.py ------------------------------------------------------------------------


def test_diagnostico_concluyente_con_la_imagen_procesada():
    clasificador = ClasificadorFijo()
    quitador = fondo.QuitadorDeFondo(mascara_de_la_elipse, "u2netp")

    resultado = diagnostico.diagnosticar(foto(), clasificador, quitador, confianza_minima=0)

    assert resultado.concluyente and resultado.clase == "sano"
    assert resultado.preprocesamiento == "fondo-u2netp-v1"
    assert clasificador.recibida is resultado.imagen_procesada  # clasificó la procesada
    assert resultado.datos() == {
        "concluyente": True,
        "preprocesamiento": "fondo-u2netp-v1",
        "clase": "sano",
        "confianza": 0.91,
        "probabilidades": {"sano": 0.91, "rona": 0.045, "antracnosis": 0.045},
    }


@pytest.mark.parametrize(
    ("confianza", "minima", "concluyente"), [(0.91, 0.8, True), (0.5, 0.8, False), (0.01, 0, True)]
)
def test_umbral_de_confianza(confianza, minima, concluyente):
    quitador = fondo.QuitadorDeFondo(mascara_de_la_elipse, "u2netp")

    resultado = diagnostico.diagnosticar(foto(), ClasificadorFijo(confianza), quitador, minima)

    assert resultado.concluyente is concluyente
    assert resultado.motivo == (None if concluyente else diagnostico.CONFIANZA_BAJA)


def test_el_umbral_por_omision_esta_desactivado():
    assert Settings().vision_confianza_minima == 0


def test_sin_objeto_no_llama_al_clasificador():
    clasificador = ClasificadorFijo()
    quitador = fondo.QuitadorDeFondo(lambda imagen: Image.new("L", imagen.size, 255), "u2netp")

    resultado = diagnostico.diagnosticar(blanca(), clasificador, quitador, 0)

    assert not resultado.concluyente and resultado.motivo == "sin_objeto"
    assert clasificador.recibida is None
    assert resultado.datos() == {
        "concluyente": False,
        "preprocesamiento": "fondo-u2netp-v1",
        "motivo": "sin_objeto",
    }


def test_una_foto_que_no_se_abre_lanza_imagen_ilegible():
    with pytest.raises(ImagenIlegible):
        diagnostico.diagnosticar(b"\x89PNG\r\n\x1a\n" + b"0" * 64, ClasificadorFijo(), None, 0)


def test_la_imagen_procesada_se_entrega_como_jpeg_de_hasta_512_px():
    datos = diagnostico.a_jpeg(Image.new("RGB", (1200, 1200), (60, 120, 40)))

    imagen = Image.open(io.BytesIO(datos))
    assert imagen.format == "JPEG" and imagen.size == (512, 512)
