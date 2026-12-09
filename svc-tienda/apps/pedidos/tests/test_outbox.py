"""Outbox de eventos (BK-68): el evento se guarda con la operación y se publica aunque
Redis esté caído al confirmar. Un evento se publica una vez cuando Redis vuelve."""

import json
import logging
import uuid
from datetime import timedelta
from decimal import Decimal

import fakeredis
import pytest
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

from agroia_comun.eventos import conexion
from agroia_comun.eventos.catalogo import STREAM_TIENDA, ErrorEvento
from agroia_comun.eventos.en_django import publicar_al_confirmar
from agroia_comun.outbox import relevo
from agroia_comun.outbox.models import EventoPendiente
from apps.catalogo.tests.factories import ProductoFactory
from apps.pedidos.models import Carrito, ItemCarrito, Pedido
from tests.datos import CLIENTE_ID

pytestmark = pytest.mark.django_db

PEDIDOS = "/api/v1/pedidos/"
DATOS_PEDIDO = {
    "pedido_id": 7,
    "usuario_id": str(CLIENTE_ID),
    "total": "1005.00",
    "productos": 2,
    "unidades": 5,
    "metodo_pago": "transferencia",
}


@pytest.fixture
def servidor_redis():
    """Un Redis simulado que se puede «apagar»: `servidor.connected = False`."""
    servidor = fakeredis.FakeServer()
    conexion.usar(fakeredis.FakeRedis(server=servidor, decode_responses=True))
    yield servidor
    conexion.usar(None)


@pytest.fixture
def capturar(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


def en_stream(servidor) -> list[dict]:
    servidor.connected = True
    cliente = fakeredis.FakeRedis(server=servidor, decode_responses=True)
    return [json.loads(c["sobre"]) for _, c in cliente.xrange(STREAM_TIENDA)]


def pendientes() -> int:
    return EventoPendiente.objects.filter(publicado_en__isnull=True).count()


def crear_pedido(cliente, direccion, capturar):
    carrito = Carrito.objects.create(usuario_id=CLIENTE_ID)
    producto = ProductoFactory(precio=Decimal("300.00"), stock=5)
    ItemCarrito.objects.create(carrito=carrito, producto=producto, cantidad=2)
    with capturar():
        return cliente.post(
            PEDIDOS,
            {"direccion_envio": direccion, "metodo_pago": "transferencia"},
            format="json",
        )


def test_con_redis_disponible_se_guarda_y_se_publica_una_vez(
    cliente, direccion, servidor_redis, capturar
):
    respuesta = crear_pedido(cliente, direccion, capturar)

    assert respuesta.status_code == 201
    [fila] = EventoPendiente.objects.all()
    assert fila.tipo == "pedido_creado" and fila.publicado_en is not None
    [sobre] = en_stream(servidor_redis)
    assert sobre["id"] == str(fila.id)
    assert relevo.publicar_pendientes().publicados == 0
    assert len(en_stream(servidor_redis)) == 1


def test_redis_caido_el_pedido_se_crea_y_el_evento_se_publica_al_volver(
    cliente, direccion, servidor_redis, capturar, caplog
):
    caplog.set_level(logging.INFO, logger="eventos")
    servidor_redis.connected = False

    respuesta = crear_pedido(cliente, direccion, capturar)

    assert respuesta.status_code == 201
    assert Pedido.objects.filter(pk=respuesta.json()["id"]).exists()
    assert pendientes() == 1
    fila = EventoPendiente.objects.get()
    assert fila.intentos == 1 and fila.publicado_en is None
    sucesos = [json.loads(r.getMessage())["evento"] for r in caplog.records if r.name == "eventos"]
    assert sucesos == ["outbox_publicacion_fallida"]

    # El relevo con Redis todavía caído no avanza y no pierde nada.
    assert relevo.publicar_pendientes().redis_caido is True
    assert pendientes() == 1
    assert en_stream(servidor_redis) == []

    # Redis vuelve: se publica una sola vez, con el id del sobre guardado.
    servidor_redis.connected = True
    assert relevo.publicar_pendientes().publicados == 1
    assert pendientes() == 0
    [sobre] = en_stream(servidor_redis)
    assert sobre["id"] == str(fila.id)
    assert sobre["datos"]["pedido_id"] == respuesta.json()["id"]
    assert relevo.publicar_pendientes().publicados == 0
    assert len(en_stream(servidor_redis)) == 1


def test_si_la_transaccion_se_revierte_no_queda_evento(servidor_redis, capturar):
    with pytest.raises(RuntimeError), capturar(), transaction.atomic():
        publicar_al_confirmar("pedido_creado", DATOS_PEDIDO)
        raise RuntimeError("falló la operación")

    assert EventoPendiente.objects.count() == 0
    assert en_stream(servidor_redis) == []


def test_un_evento_mal_armado_falla_en_la_operacion_y_no_se_guarda(servidor_redis):
    with pytest.raises(ErrorEvento):
        publicar_al_confirmar("pedido_creado", {"pedido_id": 1})

    assert EventoPendiente.objects.count() == 0


def test_la_correlacion_y_la_fecha_del_sobre_se_conservan(servidor_redis, capturar):
    correlacion = str(uuid.uuid4())
    with capturar():
        publicar_al_confirmar("pedido_creado", DATOS_PEDIDO, correlacion_id=correlacion)

    fila = EventoPendiente.objects.get()
    [sobre] = en_stream(servidor_redis)
    assert str(fila.correlacion_id) == correlacion == sobre["correlacion_id"]
    assert sobre["fecha"] == fila.fecha and sobre["origen"] == "svc-tienda"


def test_si_el_proceso_muere_tras_el_xadd_se_repite_con_el_mismo_id(servidor_redis, capturar):
    """Al menos una vez: el duplicado lleva el mismo id y los consumidores lo descartan."""
    servidor_redis.connected = True
    with capturar():
        publicar_al_confirmar("pedido_creado", DATOS_PEDIDO)
    EventoPendiente.objects.update(publicado_en=None)  # como si no se hubiera alcanzado a marcar

    assert relevo.publicar_pendientes().publicados == 1

    ids = [s["id"] for s in en_stream(servidor_redis)]
    assert len(ids) == 2 and len(set(ids)) == 1


def test_un_tipo_desconocido_no_detiene_a_los_demas(servidor_redis, capturar):
    servidor_redis.connected = False
    with capturar():
        publicar_al_confirmar("pedido_creado", DATOS_PEDIDO)
    EventoPendiente.objects.create(
        id=uuid.uuid4(),
        tipo="tipo_que_no_existe",
        version=1,
        fecha="2026-01-01T00:00:00.000+00:00",
        origen="svc-tienda",
        correlacion_id=uuid.uuid4(),
        datos={},
    )
    servidor_redis.connected = True

    resultado = relevo.publicar_pendientes()

    assert resultado.publicados == 1
    [invalido] = EventoPendiente.objects.filter(tipo="tipo_que_no_existe")
    assert invalido.publicado_en is None and "desconocido" in invalido.ultimo_error
    assert [s["tipo"] for s in en_stream(servidor_redis)] == ["pedido_creado"]


def test_el_lote_publica_en_orden_de_creacion(servidor_redis, capturar):
    servidor_redis.connected = False
    for numero in (1, 2, 3):
        with capturar():
            publicar_al_confirmar("pedido_creado", {**DATOS_PEDIDO, "pedido_id": numero})
    servidor_redis.connected = True

    assert relevo.publicar_pendientes(lote=2).publicados == 2
    assert [s["datos"]["pedido_id"] for s in en_stream(servidor_redis)] == [1, 2]
    assert relevo.publicar_pendientes(lote=2).publicados == 1
    assert [s["datos"]["pedido_id"] for s in en_stream(servidor_redis)] == [1, 2, 3]


def test_se_limpian_las_filas_publicadas_viejas_y_no_las_pendientes(servidor_redis, capturar):
    with capturar():
        publicar_al_confirmar("pedido_creado", DATOS_PEDIDO)
    servidor_redis.connected = False
    with capturar():
        publicar_al_confirmar("pedido_creado", {**DATOS_PEDIDO, "pedido_id": 8})
    vieja = timezone.now() - relevo.RETENCION_PUBLICADOS - timedelta(minutes=1)
    EventoPendiente.objects.filter(publicado_en__isnull=False).update(publicado_en=vieja)

    assert relevo.limpiar_publicados() == 1
    assert pendientes() == 1


def test_el_comando_publicar_outbox_una_vez(servidor_redis, capturar, capsys):
    servidor_redis.connected = False
    with capturar():
        publicar_al_confirmar("pedido_creado", DATOS_PEDIDO)
    servidor_redis.connected = True

    call_command("publicar_outbox", "--una-vez")

    assert "Publicados: 1." in capsys.readouterr().out
    assert pendientes() == 0
