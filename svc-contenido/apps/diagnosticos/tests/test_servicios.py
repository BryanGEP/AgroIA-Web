"""Lógica de negocio de los diagnósticos asíncronos (BK-30), probada directo sobre
servicios.py con mongomock y fakeredis: lo que no cubren test_ia.py ni test_endpoints.py.

- La solicitud que no se pudo publicar queda `fallido` con `servicio_no_disponible`.
- La vencida, y las que no deben vencerse.
- La foto se borra al fallar, y solo al fallar.
- Un resultado tardío (o que no coincide) se descarta.
"""

import logging
from datetime import timedelta

import fakeredis
import pytest
from django.core.files.storage import default_storage

from agroia_comun.eventos import conexion
from agroia_comun.eventos.sobre import crear_sobre
from apps.diagnosticos import servicios
from config import mongo
from tests.datos import CLIENTE_ID, OTRO_CLIENTE_ID, PROBABILIDADES, imagen


def coleccion():
    return mongo.coleccion("diagnosticos")


def en_mongo(diagnostico: dict) -> dict:
    return coleccion().find_one({"_id": diagnostico["_id"]})


def vencer(diagnostico: dict) -> dict:
    """Pone la fecha de vencimiento en el pasado y devuelve el documento como está en Mongo."""
    coleccion().update_one(
        {"_id": diagnostico["_id"]},
        {"$set": {"solicitud.vence_en": mongo.ahora() - timedelta(seconds=1)}},
    )
    return en_mongo(diagnostico)


def evento(tipo: str, diagnostico: dict, **datos):
    base = {
        "solicitud_id": diagnostico["solicitud"]["id"],
        "diagnostico_id": str(diagnostico["_id"]),
        "usuario_id": diagnostico["usuario_id"],
    }
    return crear_sobre(tipo, {**base, **datos}, origen="svc-ia")


def generado(diagnostico: dict, **cambios):
    datos = {
        "clase": "antracnosis",
        "confianza": 0.91,
        "probabilidades": PROBABILIDADES,
        "modelo_version": "v1",
    }
    return evento("diagnostico_generado", diagnostico, **{**datos, **cambios})


@pytest.fixture
def pendiente() -> dict:
    diagnostico = servicios.solicitar(CLIENTE_ID, imagen())
    assert diagnostico["estado"] == "pendiente"
    assert default_storage.exists(diagnostico["imagen"])
    return diagnostico


@pytest.fixture
def redis_caido():
    """Redis no responde: ni la copia de la imagen ni el evento llegan."""
    servidor = fakeredis.FakeServer()
    servidor.connected = False
    conexion.usar(
        fakeredis.FakeRedis(server=servidor, decode_responses=True),
        binario=fakeredis.FakeRedis(server=servidor),
    )
    # El fixture redis_de_eventos (autouse) vuelve a dejar el cliente real al terminar.


def fotos_guardadas() -> list[str]:
    if not default_storage.exists("diagnosticos"):
        return []
    return default_storage.listdir("diagnosticos")[1]


# --- Solicitud que no se pudo publicar ------------------------------------------------------


def test_con_redis_caido_la_solicitud_queda_fallida_y_sin_foto(redis_caido):
    antes = fotos_guardadas()

    diagnostico = servicios.solicitar(CLIENTE_ID, imagen())

    assert (diagnostico["estado"], diagnostico["codigo"]) == ("fallido", "servicio_no_disponible")
    assert "imagen" not in diagnostico
    guardado = en_mongo(diagnostico)
    assert (guardado["estado"], guardado["codigo"]) == ("fallido", "servicio_no_disponible")
    assert "imagen" not in guardado
    assert fotos_guardadas() == antes  # la foto se guardó y se borró


def test_si_el_evento_no_se_publica_la_solicitud_queda_fallida(monkeypatch):
    # La copia de la imagen sí se guarda, pero publicar() devuelve None (Redis no respondió).
    monkeypatch.setattr(servicios, "publicar", lambda *args, **kwargs: None)
    antes = fotos_guardadas()

    diagnostico = servicios.solicitar(CLIENTE_ID, imagen())

    guardado = en_mongo(diagnostico)
    assert (guardado["estado"], guardado["codigo"]) == ("fallido", "servicio_no_disponible")
    assert "imagen" not in guardado
    assert fotos_guardadas() == antes


def test_la_solicitud_fallida_no_aparece_en_el_historial(redis_caido):
    servicios.solicitar(CLIENTE_ID, imagen())

    assert servicios.consulta(CLIENTE_ID, es_admin=False).count() == 0
    assert servicios.consulta(CLIENTE_ID, es_admin=True).count() == 0


# --- Vencimiento ----------------------------------------------------------------------------


def test_vencer_si_toca_marca_la_vencida_y_borra_su_foto(pendiente):
    foto = pendiente["imagen"]

    diagnostico = servicios.vencer_si_toca(vencer(pendiente))

    assert (diagnostico["estado"], diagnostico["codigo"]) == ("fallido", "vencida")
    assert "imagen" not in diagnostico
    guardado = en_mongo(pendiente)
    assert (guardado["estado"], guardado["codigo"]) == ("fallido", "vencida")
    assert "imagen" not in guardado
    assert not default_storage.exists(foto)


def test_vencer_si_toca_no_toca_la_que_aun_no_vence(pendiente):
    diagnostico = servicios.vencer_si_toca(en_mongo(pendiente))

    assert diagnostico["estado"] == "pendiente"
    assert en_mongo(pendiente)["estado"] == "pendiente"
    assert default_storage.exists(pendiente["imagen"])


def test_vencer_si_toca_no_toca_la_lista_aunque_haya_pasado_la_fecha(pendiente):
    servicios.guardar_resultado(generado(pendiente))

    diagnostico = servicios.vencer_si_toca(vencer(pendiente))

    assert diagnostico["estado"] == "listo"
    assert default_storage.exists(pendiente["imagen"])


def test_vencer_si_toca_no_toca_los_de_antes_sin_estado():
    antiguo = servicios.crear(CLIENTE_ID, imagen(), "sano", 0.8, PROBABILIDADES, "v1")

    diagnostico = servicios.vencer_si_toca(en_mongo(antiguo))

    assert "estado" not in diagnostico
    assert default_storage.exists(antiguo["imagen"])


def test_vencer_dos_veces_no_cambia_el_codigo(pendiente):
    vencido = vencer(pendiente)
    servicios.vencer_si_toca(dict(vencido))

    # Una copia vieja del documento (todavía pendiente) ya no puede volver a fallarlo.
    servicios.vencer_si_toca(dict(vencido))

    guardado = en_mongo(pendiente)
    assert (guardado["estado"], guardado["codigo"]) == ("fallido", "vencida")


# --- Resultados tardíos o que no coinciden --------------------------------------------------


def test_un_resultado_que_llega_vencida_la_solicitud_se_descarta(pendiente, caplog):
    caplog.set_level(logging.INFO, logger="eventos")
    vencer(pendiente)

    servicios.guardar_resultado(generado(pendiente))

    guardado = en_mongo(pendiente)
    assert (guardado["estado"], guardado["codigo"]) == ("fallido", "vencida")
    assert "clase" not in guardado and "probabilidades" not in guardado
    assert "respuesta_tardia" in caplog.text


def test_un_resultado_despues_de_un_fallo_se_descarta(pendiente, caplog):
    caplog.set_level(logging.INFO, logger="eventos")
    servicios.guardar_fallido(evento("diagnostico_fallido", pendiente, codigo="clasificador_fallo"))

    servicios.guardar_resultado(generado(pendiente))

    guardado = en_mongo(pendiente)
    assert (guardado["estado"], guardado["codigo"]) == ("fallido", "clasificador_fallo")
    assert "clase" not in guardado
    assert "respuesta_tardia" in caplog.text


def test_un_fallo_despues_del_resultado_no_borra_la_foto(pendiente):
    servicios.guardar_resultado(generado(pendiente))

    servicios.guardar_fallido(evento("diagnostico_fallido", pendiente, codigo="clasificador_fallo"))

    guardado = en_mongo(pendiente)
    assert guardado["estado"] == "listo" and guardado["clase"] == "antracnosis"
    assert default_storage.exists(pendiente["imagen"])


def test_un_resultado_de_otra_solicitud_no_se_guarda(pendiente, caplog):
    caplog.set_level(logging.INFO, logger="eventos")
    otra = {**pendiente, "solicitud": {"id": "00000000-0000-4000-8000-000000000000"}}

    servicios.guardar_resultado(generado(otra))
    servicios.guardar_fallido(evento("diagnostico_fallido", otra, codigo="clasificador_fallo"))

    assert en_mongo(pendiente)["estado"] == "pendiente"
    assert default_storage.exists(pendiente["imagen"])
    assert "solicitud_no_coincide" in caplog.text


def test_un_resultado_con_diagnostico_id_invalido_se_ignora(pendiente, caplog):
    caplog.set_level(logging.INFO, logger="eventos")
    sobre = generado(pendiente)
    sobre.datos["diagnostico_id"] = "no-es-un-object-id"

    servicios.guardar_resultado(sobre)

    assert en_mongo(pendiente)["estado"] == "pendiente"
    assert "solicitud_no_coincide" in caplog.text


def test_el_resultado_guarda_numeros_aunque_lleguen_como_texto(pendiente):
    servicios.guardar_resultado(
        generado(pendiente, confianza=0.91, probabilidades={"sano": "0.03", "rona": "0.06",
                                                            "antracnosis": "0.91"})
    )  # fmt: skip

    guardado = en_mongo(pendiente)
    assert guardado["probabilidades"] == {"sano": 0.03, "rona": 0.06, "antracnosis": 0.91}
    assert isinstance(guardado["confianza"], float)


def test_un_resultado_de_otro_usuario_con_el_mismo_diagnostico_no_se_guarda(pendiente):
    ajeno = {**pendiente, "usuario_id": str(OTRO_CLIENTE_ID)}

    servicios.guardar_fallido(evento("diagnostico_fallido", ajeno, codigo="clasificador_fallo"))

    assert en_mongo(pendiente)["estado"] == "pendiente"
    assert default_storage.exists(pendiente["imagen"])
