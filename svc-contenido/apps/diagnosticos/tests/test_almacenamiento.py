"""Fotos de diagnóstico e imagen procesada con un almacenamiento remoto simulado (sin disco y
sin Google, como Cloud Storage): se guardan y se sirven solo por el endpoint autenticado."""

import pytest
from django.test import override_settings

from apps.diagnosticos import servicios
from apps.diagnosticos.tests.test_ia import JPEG_PROCESADA, con_procesada, resultado
from tests.datos import imagen

EN_MEMORIA = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


@pytest.fixture
def pedido(redis_de_eventos):
    def _pedido():
        from apps.diagnosticos.tests.test_ia import pedidos

        [p] = pedidos(redis_de_eventos)
        return p

    return _pedido


@override_settings(STORAGES=EN_MEMORIA)
def test_foto_e_imagen_procesada_en_un_almacenamiento_remoto(
    cliente, otro_cliente, anonimo, pedido
):
    solicitud = cliente.post("/api/v1/diagnosticos/solicitar/", {"imagen": imagen()},
                             format="multipart")  # fmt: skip
    assert solicitud.status_code == 202
    ident, sobre = solicitud.json()["id"], pedido()
    con_procesada(sobre)
    servicios.guardar_resultado(
        resultado("diagnostico_generado", sobre, clase="rona", confianza=0.8,
                  probabilidades={"sano": 0.1, "rona": 0.8, "antracnosis": 0.1},
                  modelo_version="aguacate-vgg16-v1", imagen_procesada=True)
    )  # fmt: skip

    foto = cliente.get(f"/api/v1/diagnosticos/{ident}/imagen/")
    procesada = cliente.get(f"/api/v1/diagnosticos/{ident}/imagen-procesada/")

    assert foto.status_code == 200 and foto["Cache-Control"].startswith("private")
    assert b"".join(procesada.streaming_content) == JPEG_PROCESADA
    for ruta in ("imagen", "imagen-procesada"):  # sigue siendo un dato personal
        assert otro_cliente.get(f"/api/v1/diagnosticos/{ident}/{ruta}/").status_code == 404
        assert anonimo.get(f"/api/v1/diagnosticos/{ident}/{ruta}/").status_code == 401
