"""POST /api/v1/eventos/reprocesar/ y /descartar/ (panel): validación de evento_id, errores
sin detalle en la respuesta y registro de quién lo hizo en el log de seguridad."""

import logging

import pytest

from apps.bitacora import views
from tests.datos import ADMIN_ID

ACCIONES = [("reprocesar", "reprocesar"), ("descartar", "descartar")]
ID = "1795210684000-0"


def url(accion: str) -> str:
    return f"/api/v1/eventos/{accion}/"


@pytest.fixture
def seguridad(monkeypatch):
    registros = []
    monkeypatch.setattr(
        views, "registrar_evento", lambda evento, request, **datos: registros.append(
            (evento, str(request.user.id) if hasattr(request.user, "id") else None, datos)
        )
    )  # fmt: skip
    return registros


@pytest.mark.parametrize(("accion", "funcion"), ACCIONES)
def test_sin_token_401_y_cliente_403(anonimo, cliente, accion, funcion):
    assert anonimo.post(url(accion), {"evento_id": ID}, format="json").status_code == 401
    assert cliente.post(url(accion), {"evento_id": ID}, format="json").status_code == 403


@pytest.mark.parametrize(("accion", "funcion"), ACCIONES)
@pytest.mark.parametrize("evento_id", [None, "", "abc", "1-2-3", "1795210684000-0 OR 1", 5])
def test_evento_id_invalido_400_sin_tocar_redis(admin, monkeypatch, accion, funcion, evento_id):
    def no_debe_llamarse(**_):
        raise AssertionError("no debe llamarse")

    monkeypatch.setattr(views.eventos_lib, funcion, no_debe_llamarse)
    cuerpo = {} if evento_id is None else {"evento_id": evento_id}

    respuesta = admin.post(url(accion), cuerpo, format="json")

    assert respuesta.status_code == 400
    assert respuesta.json()["error"] == "validacion"


@pytest.mark.parametrize(("accion", "funcion"), ACCIONES)
def test_correcto_registra_quien_lo_hizo(admin, monkeypatch, seguridad, accion, funcion):
    recibido = {}

    def operacion(ids):
        recibido["ids"] = ids
        return {"ids": ids, "total": 1}

    monkeypatch.setattr(views.eventos_lib, funcion, operacion)

    respuesta = admin.post(url(accion), {"evento_id": ID}, format="json")

    assert respuesta.status_code == 200
    assert recibido["ids"] == [ID]
    [(evento, usuario, datos)] = seguridad
    assert evento == f"fallido_{accion}" and usuario == str(ADMIN_ID)
    assert datos == {"evento_id": ID, "resultado": "ok"}  # nada de los datos del evento


@pytest.mark.parametrize(("accion", "funcion"), ACCIONES)
def test_un_error_responde_solo_el_nombre_de_la_excepcion(
    admin, monkeypatch, seguridad, caplog, accion, funcion
):
    def falla(ids):
        raise RuntimeError("detalle interno: redis://usuario:clave@redis:6379")

    monkeypatch.setattr(views.eventos_lib, funcion, falla)

    with caplog.at_level(logging.ERROR, logger=views.logger.name):
        respuesta = admin.post(url(accion), {"evento_id": ID}, format="json")

    assert respuesta.status_code == 500
    assert respuesta.json() == {"error": f"{accion}_fallido", "detalle": "RuntimeError"}
    assert "clave" not in respuesta.content.decode()
    assert "detalle interno" in caplog.text  # el detalle queda en el log
    assert seguridad[0][2] == {"evento_id": ID, "resultado": "RuntimeError"}
