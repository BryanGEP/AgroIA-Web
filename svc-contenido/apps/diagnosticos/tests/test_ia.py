"""Diagnóstico asíncrono: solicitar, copia temporal de la imagen, resultado del worker,
fallo (borra la foto) y vencimiento."""

import json

import fakeredis
import pytest
from django.core.files.storage import default_storage

from agroia_comun.eventos import conexion, publicar
from agroia_comun.eventos.catalogo import STREAM_IA_SOLICITUDES
from apps.diagnosticos import servicios
from config import mongo
from tests.datos import CLIENTE_ID, OTRO_CLIENTE_ID, imagen

SOLICITAR = "/api/v1/diagnosticos/solicitar/"
PROBABILIDADES = {"sano": 0.1, "rona": 0.2, "antracnosis": 0.7}


def pedidos(redis_de_eventos) -> list[dict]:
    return [json.loads(c["sobre"]) for _, c in redis_de_eventos.xrange(STREAM_IA_SOLICITUDES)]


def resultado(tipo: str, pedido: dict, **datos):
    base = {k: pedido["datos"][k] for k in ("solicitud_id", "diagnostico_id", "usuario_id")}
    return publicar(tipo, {**base, **datos}, origen="svc-ia",
                    cliente=fakeredis.FakeRedis(decode_responses=True))  # fmt: skip


@pytest.fixture
def solicitado(cliente, redis_de_eventos) -> tuple[dict, dict]:
    respuesta = cliente.post(SOLICITAR, {"imagen": imagen()}, format="multipart")
    assert respuesta.status_code == 202
    [pedido] = pedidos(redis_de_eventos)
    return respuesta.json(), pedido


def test_solicitar_deja_el_diagnostico_pendiente_y_la_imagen_en_redis(solicitado):
    diagnostico, pedido = solicitado

    assert diagnostico["estado"] == "pendiente" and diagnostico["clase"] is None
    assert pedido["tipo"] == "diagnostico_solicitado"
    assert pedido["datos"]["diagnostico_id"] == diagnostico["id"]
    assert pedido["datos"]["usuario_id"] == str(CLIENTE_ID)
    assert "imagen" not in json.dumps(pedido["datos"])  # la imagen no viaja en el evento
    llave = servicios.llave_de_imagen(pedido["datos"]["solicitud_id"])
    copia = conexion.cliente_binario().get(llave)
    assert copia.startswith(b"\x89PNG")
    assert 0 < conexion.cliente_binario().ttl(llave) <= 180


def test_solicitar_rechaza_lo_que_no_es_jpg_ni_png(cliente):
    respuesta = cliente.post(SOLICITAR, {"imagen": imagen("hoja.webp", "WEBP")},
                             format="multipart")  # fmt: skip
    assert respuesta.status_code == 400


def test_sin_token_401(anonimo):
    assert anonimo.post(SOLICITAR, {"imagen": imagen()}, format="multipart").status_code == 401


def test_el_resultado_queda_guardado_una_sola_vez(cliente, solicitado):
    diagnostico, pedido = solicitado
    sobre = resultado("diagnostico_generado", pedido, clase="antracnosis", confianza=0.7,
                      probabilidades=PROBABILIDADES, modelo_version="v1")  # fmt: skip

    servicios.guardar_resultado(sobre)
    servicios.guardar_resultado(sobre)

    guardado = cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").json()
    assert guardado["estado"] == "listo"
    assert guardado["clase"] == "antracnosis" and guardado["es_prueba"] is False
    assert cliente.get("/api/v1/diagnosticos/").json()["count"] == 1


def test_un_resultado_del_clasificador_de_prueba_se_marca(cliente, solicitado):
    diagnostico, pedido = solicitado
    servicios.guardar_resultado(
        resultado("diagnostico_generado", pedido, clase="sano", confianza=0.8,
                  probabilidades={"sano": 0.8, "rona": 0.1, "antracnosis": 0.1},
                  modelo_version="prueba-no-es-un-modelo")
    )  # fmt: skip

    assert cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").json()["es_prueba"] is True


def test_un_fallo_borra_la_foto_y_lo_oculta_del_historial(cliente, solicitado):
    diagnostico, pedido = solicitado
    nombre = mongo.coleccion("diagnosticos").find_one({})["imagen"]
    assert default_storage.exists(nombre)

    servicios.guardar_fallido(resultado("diagnostico_fallido", pedido,
                                        codigo="modelo_no_disponible"))  # fmt: skip

    guardado = cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").json()
    assert (guardado["estado"], guardado["codigo"]) == ("fallido", "modelo_no_disponible")
    assert guardado["imagen_url"] is None
    assert not default_storage.exists(nombre)
    assert cliente.get("/api/v1/diagnosticos/").json()["count"] == 0


def test_un_resultado_de_otro_usuario_no_se_guarda(cliente, solicitado):
    diagnostico, pedido = solicitado
    pedido["datos"]["usuario_id"] = str(OTRO_CLIENTE_ID)

    servicios.guardar_resultado(
        resultado("diagnostico_generado", pedido, clase="sano", confianza=0.8,
                  probabilidades={"sano": 0.8, "rona": 0.1, "antracnosis": 0.1},
                  modelo_version="v1")
    )  # fmt: skip

    assert cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").json()["estado"] == (
        "pendiente"
    )


def test_un_diagnostico_vencido_queda_fallido(cliente, settings, redis_de_eventos):
    settings.IA_SOLICITUD_VENCE_SEGUNDOS = -1
    diagnostico = cliente.post(SOLICITAR, {"imagen": imagen()}, format="multipart").json()

    guardado = cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").json()

    assert (guardado["estado"], guardado["codigo"]) == ("fallido", "vencida")
    assert guardado["imagen_url"] is None


def test_el_diagnostico_ajeno_responde_404(otro_cliente, solicitado):
    diagnostico, _ = solicitado
    assert otro_cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").status_code == 404


def test_cien_consultas_de_estado_sin_429(cliente, solicitado):
    diagnostico, _ = solicitado
    estados = {cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").status_code
               for _ in range(100)}  # fmt: skip
    assert estados == {200}


# --- Quitar el fondo: imagen procesada y no concluyente -----------------------------------------

JPEG_PROCESADA = b"\xff\xd8\xff\xe0" + b"procesada" * 20


def con_procesada(pedido: dict) -> None:
    """Lo que hace el worker de svc-ia antes de publicar: deja la imagen procesada en Redis."""
    llave = servicios.llave_de_imagen_procesada(pedido["datos"]["solicitud_id"])
    conexion.cliente_binario().set(llave, JPEG_PROCESADA, ex=120)


def test_guarda_la_imagen_procesada_y_la_sirve_con_las_reglas_de_la_foto(
    cliente, otro_cliente, admin, anonimo, solicitado
):
    diagnostico, pedido = solicitado
    con_procesada(pedido)
    sobre = resultado(
        "diagnostico_generado",
        pedido,
        clase="rona",
        confianza=0.8,
        probabilidades={"sano": 0.1, "rona": 0.8, "antracnosis": 0.1},
        modelo_version="aguacate-vgg16-v1",
        concluyente=True,
        preprocesamiento="fondo-u2netp-v1",
        imagen_procesada=True,
    )  # fmt: skip
    servicios.guardar_resultado(sobre)

    detalle = cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").json()
    assert detalle["concluyente"] is True
    assert detalle["preprocesamiento"] == "fondo-u2netp-v1"
    url = f"/api/v1/diagnosticos/{diagnostico['id']}/imagen-procesada/"
    assert detalle["imagen_procesada_url"].endswith(url)
    respuesta = cliente.get(url)
    assert respuesta.status_code == 200 and respuesta["Content-Type"] == "image/jpeg"
    assert b"".join(respuesta.streaming_content) == JPEG_PROCESADA
    assert respuesta["Cache-Control"] == "private, max-age=3600"
    assert admin.get(url).status_code == 200
    assert otro_cliente.get(url).status_code == 404  # como la foto original
    assert anonimo.get(url).status_code == 401
    # La copia temporal ya no está en Redis.
    llave = servicios.llave_de_imagen_procesada(pedido["datos"]["solicitud_id"])
    assert conexion.cliente_binario().get(llave) is None


def test_no_concluyente_queda_listo_sin_clase_ni_imagen_procesada(cliente, solicitado):
    diagnostico, pedido = solicitado
    sobre = resultado(
        "diagnostico_generado",
        pedido,
        modelo_version="aguacate-vgg16-v1",
        concluyente=False,
        motivo="sin_objeto",
        preprocesamiento="fondo-u2netp-v1",
        imagen_procesada=False,
    )  # fmt: skip
    servicios.guardar_resultado(sobre)

    detalle = cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").json()
    assert detalle["estado"] == "listo"
    assert detalle["concluyente"] is False and detalle["motivo"] == "sin_objeto"
    assert detalle["clase"] is None and detalle["imagen_procesada_url"] is None
    url = f"/api/v1/diagnosticos/{diagnostico['id']}/imagen-procesada/"
    assert cliente.get(url).status_code == 404


def test_un_resultado_de_antes_sigue_siendo_concluyente(cliente, solicitado):
    diagnostico, pedido = solicitado
    sobre = resultado(
        "diagnostico_generado",
        pedido,
        clase="sano",
        confianza=0.8,
        probabilidades={"sano": 0.8, "rona": 0.1, "antracnosis": 0.1},
        modelo_version="aguacate-vgg16-v1",
    )  # fmt: skip
    servicios.guardar_resultado(sobre)

    detalle = cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/").json()
    assert detalle["concluyente"] is True and detalle["imagen_procesada_url"] is None


def test_limpiar_datos_de_prueba_borra_tambien_la_imagen_procesada(solicitado):
    from django.core.management import call_command
    from django.test import override_settings

    _, pedido = solicitado
    con_procesada(pedido)
    sobre = resultado(
        "diagnostico_generado",
        pedido,
        clase="rona",
        confianza=0.8,
        probabilidades={"sano": 0.1, "rona": 0.8, "antracnosis": 0.1},
        modelo_version="aguacate-vgg16-v1",
        imagen_procesada=True,
    )  # fmt: skip
    servicios.guardar_resultado(sobre)
    guardado = mongo.coleccion(servicios.COLECCION).find_one({})
    assert default_storage.exists(guardado["imagen_procesada"])

    with override_settings(DEBUG=True):
        call_command("limpiar_datos_prueba", usuarios=str(CLIENTE_ID))

    assert not default_storage.exists(guardado["imagen_procesada"])
    assert not default_storage.exists(guardado["imagen"])


@pytest.mark.parametrize(
    ("contenido", "estado", "tipo"),
    [(JPEG_PROCESADA, 200, "image/jpeg"), (b"no es una imagen", 404, None)],
)
def test_sin_tipo_por_el_nombre_manda_la_firma_del_archivo(
    cliente, solicitado, contenido, estado, tipo
):
    """Un nombre que no dice el tipo (como puede pasar con Cloud Storage): se sirve con el tipo
    de su firma si es una imagen; si no, 404."""
    from django.core.files.base import ContentFile

    diagnostico, _ = solicitado
    nombre = default_storage.save("diagnosticos/sin-extension", ContentFile(contenido))
    mongo.coleccion(servicios.COLECCION).update_one(
        {"estado": "pendiente"}, {"$set": {"estado": "listo", "imagen_procesada": nombre}}
    )

    respuesta = cliente.get(f"/api/v1/diagnosticos/{diagnostico['id']}/imagen-procesada/")

    assert respuesta.status_code == estado
    if tipo:
        assert respuesta["Content-Type"] == tipo
        assert b"".join(respuesta.streaming_content) == contenido
    default_storage.delete(nombre)
