"""Fotos de productos con un almacenamiento remoto simulado (sin disco y sin Google): se suben,
la API devuelve la ruta de svc-tienda (/media/...) y se sirven por /media/productos/."""

from unittest import mock

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import storages
from django.test import override_settings

from agroia_comun.configuracion import configurar_almacenamiento
from apps.catalogo.tests.test_endpoints import PRODUCTOS, datos_producto, png

pytestmark = pytest.mark.django_db

# InMemoryStorage no tiene path() ni disco, como Cloud Storage.
EN_MEMORIA = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


@override_settings(STORAGES=EN_MEMORIA)
def test_foto_subida_a_un_almacenamiento_remoto_se_sirve_por_svc_tienda(admin, anonimo):
    respuesta = admin.post(
        PRODUCTOS, {**datos_producto(ficha_tecnica="{}"), "imagen": png()}, format="multipart"
    )

    assert respuesta.status_code == 201, respuesta.json()
    url = respuesta.json()["imagen"]
    assert url.startswith("http://testserver/media/productos/") and url.endswith(".png")
    foto = anonimo.get(url.removeprefix("http://testserver"))
    assert foto.status_code == 200 and foto["Content-Type"] == "image/png"
    assert b"".join(foto.streaming_content).startswith(b"\x89PNG")


@pytest.mark.parametrize("ruta", ["productos/no-existe.png", "otros/x.png", "productos/../x.png"])
def test_fotos_que_no_existen_o_fuera_de_productos_404(anonimo, ruta):
    assert anonimo.get(f"/media/{ruta}").status_code == 404


def test_sin_variables_se_queda_en_disco():
    assert configurar_almacenamiento(entorno={})["default"]["BACKEND"].endswith("FileSystemStorage")


@pytest.mark.parametrize(
    "entorno", [{"ALMACENAMIENTO": "gcs"}, {"ALMACENAMIENTO": "s3", "GCS_BUCKET": "x"}]
)
def test_configuracion_invalida_no_arranca(entorno):
    with pytest.raises(ImproperlyConfigured):
        configurar_almacenamiento(entorno=entorno)


def test_cloud_storage_con_un_cliente_simulado():
    """El backend de django-storages con las opciones de ALMACENAMIENTO=gcs. El cliente de
    Google se simula: nada se conecta ni busca credenciales."""
    config = configurar_almacenamiento(
        "tienda", entorno={"ALMACENAMIENTO": "gcs", "GCS_BUCKET": "agroia-prueba"}
    )
    with override_settings(STORAGES=config):
        storages._storages.pop("default", None)
        almacenamiento = storages["default"]
        almacenamiento._client = mock.MagicMock()

        assert almacenamiento.exists("productos/urea.webp")

        almacenamiento._client.bucket.assert_called_with("agroia-prueba")
        bucket = almacenamiento._client.bucket.return_value
        bucket.get_blob.assert_called_with("tienda/productos/urea.webp")
        assert almacenamiento.file_overwrite is False and almacenamiento.querystring_auth is False
    storages._storages.pop("default", None)
