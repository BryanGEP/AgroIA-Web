"""Panel de administración: «Producto nuevo» (BK-27)."""

import httpx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from tests.servicios_falsos import error

pytestmark = pytest.mark.django_db

RUTA = "/administracion/productos/nuevo/"
CATEGORIAS = {
    "count": 1,
    "results": [
        {"id": 1, "nombre": "Fungicidas", "slug": "fungicidas", "descripcion": "", "activa": True}
    ],
}
CREADO = {"id": 4, "nombre": "Azufre en polvo", "slug": "azufre-en-polvo"}


@pytest.fixture
def administrador(servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder(
        "GET", "svc-tienda", "/api/v1/categorias/", httpx.Response(200, json=CATEGORIAS)
    )


def datos_del_formulario(**cambios) -> dict:
    datos = {
        "nombre": "Azufre en polvo",
        "categoria": "fungicidas",
        "precio": "120.50",
        "stock": "15",
        "unidad": "kg",
        "descripcion": "Para el control de ácaros.",
        "ficha_tecnica": "",
        "activo": "on",
    }
    datos.update(cambios)
    return datos


def escrituras(servicios) -> list[tuple[str, str]]:
    return [(p.method, p.url.path) for p in servicios.de("svc-tienda") if p.method != "GET"]


def test_crear_producto_sin_imagen(client, servicios, administrador):
    servicios.responder(
        "POST", "svc-tienda", "/api/v1/productos/", httpx.Response(201, json=CREADO)
    )

    respuesta = client.post(RUTA, datos_del_formulario())

    assert respuesta.status_code == 302
    assert respuesta["Location"] == "/administracion/productos/"
    assert escrituras(servicios) == [("POST", "/api/v1/productos/")]
    peticion = servicios.de("svc-tienda", "/api/v1/productos/")[0]
    cuerpo = servicios.cuerpo(peticion)
    assert cuerpo["nombre"] == "Azufre en polvo"
    assert cuerpo["categoria"] == "fungicidas"
    assert cuerpo["precio"] == "120.50"
    assert cuerpo["stock"] == 15
    assert cuerpo["ficha_tecnica"] == {}


def test_crear_producto_con_imagen(client, servicios, administrador):
    servicios.responder(
        "POST", "svc-tienda", "/api/v1/productos/", httpx.Response(201, json=CREADO)
    )
    servicios.responder(
        "PATCH",
        "svc-tienda",
        "/api/v1/productos/azufre-en-polvo/",
        httpx.Response(200, json=CREADO),
    )
    imagen = SimpleUploadedFile("azufre.png", b"\x89PNG\r\n\x1a\nxx", content_type="image/png")

    respuesta = client.post(RUTA, datos_del_formulario(imagen=imagen))

    assert respuesta.status_code == 302
    assert escrituras(servicios) == [
        ("POST", "/api/v1/productos/"),
        ("PATCH", "/api/v1/productos/azufre-en-polvo/"),
    ]
    archivo = servicios.de("svc-tienda", "/api/v1/productos/azufre-en-polvo/")[0]
    assert b'filename="azufre.png"' in archivo.content


def test_imagen_con_formato_no_permitido_no_llega_a_la_api(client, servicios, administrador):
    imagen = SimpleUploadedFile("azufre.gif", b"GIF89a", content_type="image/gif")

    respuesta = client.post(RUTA, datos_del_formulario(imagen=imagen))

    assert respuesta.status_code == 400
    assert "Elige una imagen JPG, PNG o WebP." in respuesta.content.decode()
    assert escrituras(servicios) == []


def test_precio_rechazado_por_la_tienda_se_muestra_en_el_formulario(
    client, servicios, administrador
):
    servicios.responder(
        "POST",
        "svc-tienda",
        "/api/v1/productos/",
        error(400, "validacion", campos={"precio": ["El precio debe ser mayor que cero."]}),
    )

    respuesta = client.post(RUTA, datos_del_formulario(precio="0"))

    assert respuesta.status_code == 400
    assert "El precio debe ser mayor que cero." in respuesta.content.decode()
    assert respuesta.context["formulario"].has_error("precio")
