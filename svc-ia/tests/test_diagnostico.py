"""POST /diagnostico/: validación de la imagen, 503 sin modelo de visión y 400 si no se lee."""

import pytest

from app.main import TAMANO_MAXIMO_IMAGEN, app
from app.vision import ImagenIlegible, ResultadoClasificacion, obtener_clasificador
from tests.imagenes import foto

URL = "/diagnostico/"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


class ClasificadorDePrueba:
    """Solo para pruebas: devuelve siempre el mismo resultado."""

    modelo_version = "prueba-1"

    def __init__(self):
        self.recibido = None

    def clasificar_imagen(self, imagen) -> ResultadoClasificacion:
        """Recibe la imagen ya sin fondo y recortada (app.diagnostico)."""
        self.recibido = imagen
        return ResultadoClasificacion(
            clase="antracnosis",
            confianza=0.91,
            probabilidades={"sano": 0.03, "rona": 0.06, "antracnosis": 0.91},
        )


def subir(cliente_http, encabezados, contenido=PNG, nombre="hoja.png", tipo="image/png"):
    return cliente_http.post(URL, files={"imagen": (nombre, contenido, tipo)}, headers=encabezados)


def test_sin_modelo_responde_503(cliente_http, como_cliente):
    respuesta = subir(cliente_http, como_cliente)

    assert respuesta.status_code == 503
    assert respuesta.json() == {
        "error": "modelo_no_disponible",
        "detalle": "El modelo de diagnóstico no está disponible en este momento.",
    }


def test_sin_el_archivo_del_modelo_no_hay_clasificador():
    # conftest apunta IA_MODELO_VISION a un archivo que no existe.
    assert obtener_clasificador() is None


class ClasificadorQueNoLee:
    modelo_version = "prueba-1"

    def clasificar(self, imagen: bytes) -> ResultadoClasificacion:
        raise ImagenIlegible("No se pudo leer la imagen.")


def test_una_imagen_que_no_se_puede_leer_400(cliente_http, como_cliente):
    app.dependency_overrides[obtener_clasificador] = ClasificadorQueNoLee

    respuesta = subir(cliente_http, como_cliente)

    assert respuesta.status_code == 400
    assert respuesta.json()["campos"]["imagen"] == ["No se pudo leer la imagen."]


def test_con_clasificador_devuelve_el_formato_del_contrato(cliente_http, como_cliente):
    clasificador = ClasificadorDePrueba()
    app.dependency_overrides[obtener_clasificador] = lambda: clasificador

    respuesta = subir(cliente_http, como_cliente, foto(), "hoja.jpg", "image/jpeg")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["concluyente"] is True
    assert cuerpo["preprocesamiento"] == "fondo-u2netp-v1"
    assert "motivo" not in cuerpo or cuerpo["motivo"] is None
    assert cuerpo["estado"] == "listo"
    assert cuerpo["clase"] == "antracnosis"
    assert cuerpo["confianza"] == 0.91
    assert cuerpo["probabilidades"] == {"sano": 0.03, "rona": 0.06, "antracnosis": 0.91}
    assert cuerpo["modelo_version"] == "prueba-1"
    assert len(cuerpo["id"]) == 32
    # Recibió la imagen procesada: recortada al objeto en un lienzo cuadrado.
    assert clasificador.recibido.width == clasificador.recibido.height


@pytest.mark.parametrize(
    ("contenido", "nombre", "tipo"),
    [
        (b"GIF89a" + b"\x00" * 10, "hoja.gif", "image/gif"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "hoja.webp", "image/webp"),
        (b"%PDF-1.7", "hoja.png", "image/png"),  # extensión engañosa
        (b"", "vacia.png", "image/png"),
    ],
)
def test_formato_no_permitido_400(cliente_http, como_cliente, contenido, nombre, tipo):
    respuesta = subir(cliente_http, como_cliente, contenido, nombre, tipo)

    assert respuesta.status_code == 400
    assert respuesta.json()["campos"]["imagen"] == ["Solo se aceptan imágenes JPG o PNG."]


def test_imagen_de_mas_de_5_mb_400(cliente_http, como_cliente):
    grande = b"\x89PNG\r\n\x1a\n" + b"\x00" * TAMANO_MAXIMO_IMAGEN

    respuesta = subir(cliente_http, como_cliente, grande)

    assert respuesta.status_code == 400
    assert "5 MB" in respuesta.json()["campos"]["imagen"][0]


def test_sin_imagen_400(cliente_http, como_cliente):
    respuesta = cliente_http.post(URL, headers=como_cliente)

    assert respuesta.status_code == 400
    assert "imagen" in respuesta.json()["campos"]


def test_la_imagen_se_valida_antes_de_revisar_el_modelo(cliente_http, como_cliente):
    respuesta = subir(cliente_http, como_cliente, b"no es imagen", "x.png", "image/png")

    assert respuesta.status_code == 400


def test_401_y_403(cliente_http, sin_rol):
    assert subir(cliente_http, {}).status_code == 401
    assert subir(cliente_http, sin_rol).status_code == 403


def test_sin_objeto_responde_200_no_concluyente_sin_clase(cliente_http, como_cliente, monkeypatch):
    from PIL import Image

    from app import diagnostico, fondo
    from tests.imagenes import blanca

    vacio = fondo.QuitadorDeFondo(lambda imagen: Image.new("L", imagen.size, 255), "u2netp")
    monkeypatch.setattr(diagnostico, "obtener_quitador", lambda: vacio)
    app.dependency_overrides[obtener_clasificador] = ClasificadorDePrueba

    respuesta = subir(cliente_http, como_cliente, blanca(), "hoja.png", "image/png")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["concluyente"] is False and cuerpo["motivo"] == "sin_objeto"
    assert cuerpo["clase"] is None and cuerpo["confianza"] is None
