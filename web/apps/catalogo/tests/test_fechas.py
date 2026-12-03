"""Fechas en hora de México: el filtro `fecha` y las pantallas del cliente (BK-32)."""

import re
from pathlib import Path

import httpx
import pytest
from django.conf import settings
from django.template import Context, Template

from apps.catalogo.templatetags.agroia import fecha

pytestmark = pytest.mark.django_db

ID_DIAGNOSTICO = "6630c1f2a4b5c6d7e8f90123"
# 01:00 UTC del 27 de noviembre = 19:00 del 26 en México (UTC-6).
MEDIANOCHE_UTC = "2026-11-27T01:00:00Z"

PEDIDO = {
    "id": 12,
    "estado": "pagado",
    "direccion_envio": {
        "alias": "Huerta",
        "calle": "Camino a La Palma",
        "numero": "km 3",
        "colonia": "La Palma",
        "municipio": "Jiquilpan",
        "estado": "Michoacán",
        "codigo_postal": "59510",
        "referencias": "",
    },
    "items": [
        {
            "id": 1,
            "producto": "caldo",
            "nombre_producto": "Caldo bordelés",
            "precio_unitario": "250.00",
            "cantidad": 3,
            "importe": "750.00",
        }
    ],
    "subtotal": "750.00",
    "envio": "150.00",
    "total": "900.00",
    "metodo_pago": "tarjeta",
    "pago_simulado": True,
    "creado_en": MEDIANOCHE_UTC,
    "transiciones_permitidas": [],
}
DIAGNOSTICO = {
    "id": ID_DIAGNOSTICO,
    "estado": "listo",
    "codigo": None,
    "es_prueba": False,
    "clase": "antracnosis",
    "confianza": 0.91,
    "probabilidades": {"sano": 0.03, "rona": 0.06, "antracnosis": 0.91},
    "modelo_version": "v1",
    "creado_en": MEDIANOCHE_UTC,
    "imagen_url": None,
}


def mostrar(valor: str) -> str:
    plantilla = Template('{% load agroia %}{{ v|fecha|date:"j M Y"|lower }}')
    return plantilla.render(Context({"v": valor}))


# --- El filtro ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (MEDIANOCHE_UTC, "26 nov 2026"),
        ("2026-11-27T10:00:00-06:00", "27 nov 2026"),
        ("2026-11-27T10:00:00+00:00", "27 nov 2026"),
        ("2026-07-01T05:30:00Z", "30 jun 2026"),
    ],
)
def test_la_fecha_se_muestra_en_hora_de_mexico(valor, esperado):
    assert mostrar(valor) == esperado


@pytest.mark.parametrize("valor", [None, "", "no es una fecha"])
def test_un_valor_que_no_es_fecha_no_rompe_la_pagina(valor):
    assert fecha(valor) is None
    assert mostrar(valor) == ""


# --- Las pantallas del cliente -----------------------------------------------------------


def test_mis_pedidos_muestra_el_dia_en_hora_de_mexico(client, servicios, con_sesion):
    con_sesion()
    servicios.responder(
        "GET",
        "svc-tienda",
        "/api/v1/pedidos/",
        httpx.Response(200, json={"count": 1, "next": None, "previous": None, "results": [PEDIDO]}),
    )

    html = client.get("/mis-pedidos/").content.decode()

    assert "26 nov 2026" in html
    assert "2026-11-27" not in html


def test_el_detalle_del_pedido_muestra_su_fecha(client, servicios, con_sesion):
    con_sesion()
    servicios.responder(
        "GET", "svc-tienda", "/api/v1/pedidos/12/", httpx.Response(200, json=PEDIDO)
    )

    html = client.get("/mis-pedidos/12/").content.decode()

    assert "Fecha del pedido: 26 nov 2026" in html


def test_el_historial_de_diagnosticos_muestra_el_dia_en_hora_de_mexico(
    client, servicios, con_sesion
):
    con_sesion()
    servicios.responder(
        "GET",
        "svc-contenido",
        "/api/v1/diagnosticos/",
        httpx.Response(
            200,
            json={"count": 1, "next": None, "previous": None, "results": [DIAGNOSTICO]},
        ),
    )

    html = client.get("/diagnostico/historial/").content.decode()

    assert "26 nov 2026" in html
    assert 'alt="Foto del diagnóstico del 26 nov 2026"' in html
    assert "2026-11-27" not in html


def test_el_detalle_de_un_diagnostico_muestra_el_dia_en_hora_de_mexico(
    client, servicios, con_sesion
):
    con_sesion()
    servicios.responder(
        "GET",
        "svc-contenido",
        f"/api/v1/diagnosticos/{ID_DIAGNOSTICO}/",
        httpx.Response(200, json=DIAGNOSTICO),
    )

    html = client.get(f"/diagnostico/{ID_DIAGNOSTICO}/").content.decode()

    assert "Diagnóstico del 26 nov 2026" in html


# --- Ninguna plantilla corta el texto de una fecha ---------------------------------------


def test_ninguna_plantilla_usa_slice_para_las_fechas():
    # `creado_en|slice:":10"` da la fecha en UTC y como 2026-11-26: usar |fecha|date:"j M Y".
    patron = re.compile(r"(creado_en|pagado_en|fecha)\s*\|\s*slice")
    encontrados = []
    for carpeta in settings.TEMPLATES[0]["DIRS"]:
        for ruta in Path(carpeta).rglob("*.html"):
            for numero, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
                if patron.search(linea):
                    encontrados.append(f"{ruta.name}:{numero}")
    assert not encontrados, encontrados
