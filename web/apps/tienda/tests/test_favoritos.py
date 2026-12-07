"""Favoritos en el gateway: corazón en tarjetas y detalle, agregar, quitar y /favoritos/.
svc-tienda está simulado (tests/servicios_falsos.py y tests/tienda_falsa.py)."""

import httpx
import pytest

from apps.tienda import servicios as servicios_tienda
from tests.servicios_falsos import error
from tests.tienda_falsa import producto

pytestmark = pytest.mark.django_db

API_FAVORITOS = "/api/v1/favoritos/"
API_CALDO = "/api/v1/favoritos/caldo-bordeles/"
AGREGAR = "/favoritos/caldo-bordeles/agregar/"
QUITAR = "/favoritos/caldo-bordeles/quitar/"
CALDO = producto()


def pagina(*productos, total=None):
    return httpx.Response(
        200,
        json={
            "count": len(productos) if total is None else total,
            "next": None,
            "previous": None,
            "results": list(productos),
        },
    )


def con_favoritos(client, *slugs):
    sesion = client.session
    sesion["favoritos"] = list(slugs)
    sesion.save()


# --- El corazón en las tarjetas y en el detalle --------------------------------------------------


def test_con_sesion_cada_tarjeta_trae_su_boton_de_favorito(client, tienda_falsa, con_sesion):
    con_sesion()

    html = client.get("/catalogo/").content.decode()

    assert 'action="/favoritos/caldo-bordeles/agregar/"' in html
    assert 'action="/favoritos/manguera/agregar/"' in html
    assert 'aria-label="Agregar Caldo bordelés 1 kg a favoritos"' in html
    assert 'aria-pressed="false"' in html and 'aria-pressed="true"' not in html


def test_el_favorito_guardado_sale_marcado_y_ofrece_quitarlo(client, tienda_falsa, con_sesion):
    con_sesion()
    con_favoritos(client, "caldo-bordeles")

    html = client.get("/catalogo/").content.decode()

    assert 'action="/favoritos/caldo-bordeles/quitar/"' in html
    assert html.count('aria-pressed="true"') == 1
    assert 'action="/favoritos/manguera/agregar/"' in html


def test_el_detalle_tambien_trae_el_corazon(client, tienda_falsa, con_sesion):
    con_sesion()
    con_favoritos(client, "caldo-bordeles")

    html = client.get("/catalogo/caldo-bordeles/").content.decode()

    assert 'action="/favoritos/caldo-bordeles/quitar/"' in html
    assert 'aria-label="Agregar Caldo bordelés 1 kg a favoritos"' in html


def test_sin_sesion_el_corazon_lleva_al_login_y_regresa(client, tienda_falsa):
    html = client.get("/catalogo/caldo-bordeles/").content.decode()

    assert "Inicia sesión para guardar Caldo bordelés 1 kg en favoritos" in html
    assert "/iniciar-sesion/?next=/catalogo/caldo-bordeles/" in html
    assert "/favoritos/caldo-bordeles/agregar/" not in html


def test_la_primera_vez_los_slugs_se_piden_una_sola_vez(
    client, tienda_falsa, con_sesion, monkeypatch
):
    con_sesion()
    llamadas = []

    def pedir(request):
        llamadas.append(1)
        return ["manguera"]

    monkeypatch.setattr(servicios_tienda, "slugs_favoritos", pedir)

    primera = client.get("/catalogo/").content.decode()
    client.get("/catalogo/")

    assert 'action="/favoritos/manguera/quitar/"' in primera
    assert len(llamadas) == 1
    assert client.session["favoritos"] == ["manguera"]


def test_si_svc_tienda_no_responde_la_pagina_se_ve_sin_corazones_marcados(
    client, tienda_falsa, con_sesion, monkeypatch
):
    con_sesion()

    def caido(request):
        raise servicios_tienda.ErrorApi(503, "servicio_no_disponible", "Sin servicio.")

    monkeypatch.setattr(servicios_tienda, "slugs_favoritos", caido)

    respuesta = client.get("/catalogo/")

    assert respuesta.status_code == 200
    assert 'aria-pressed="true"' not in respuesta.content.decode()
    assert "favoritos" not in client.session  # se vuelve a intentar en la siguiente página


# --- Agregar y quitar ------------------------------------------------------------------------


def test_agregar_sin_sesion_lleva_al_login(client):
    respuesta = client.post(AGREGAR)

    assert respuesta.status_code == 302
    assert respuesta["Location"].startswith("/iniciar-sesion/?next=")


def test_agregar_con_htmx_devuelve_el_boton_marcado(client, servicios, con_sesion):
    con_sesion()
    servicios.responder("POST", "svc-tienda", API_FAVORITOS, httpx.Response(201, json=CALDO))

    respuesta = client.post(
        AGREGAR,
        {"nombre": "Caldo bordelés 1 kg", "next": "/catalogo/"},
        HTTP_HX_REQUEST="true",
    )

    html = respuesta.content.decode()
    assert respuesta.status_code == 200
    assert html.lstrip().startswith('<form id="favorito-caldo-bordeles"') and "<html" not in html
    assert 'aria-pressed="true"' in html
    assert 'action="/favoritos/caldo-bordeles/quitar/"' in html
    assert 'name="next" value="/catalogo/"' in html
    (peticion,) = servicios.de("svc-tienda", API_FAVORITOS)
    assert servicios.cuerpo(peticion) == {"producto": "caldo-bordeles"}
    assert client.session["favoritos"] == ["caldo-bordeles"]


def test_agregar_con_error_lo_muestra_y_no_lo_marca(client, servicios, con_sesion):
    con_sesion()
    servicios.responder(
        "POST",
        "svc-tienda",
        API_FAVORITOS,
        error(409, "limite_de_favoritos", "Puedes guardar hasta 100 favoritos."),
    )

    html = client.post(AGREGAR, HTTP_HX_REQUEST="true").content.decode()

    assert "Puedes guardar hasta 100 favoritos." in html
    assert 'aria-pressed="false"' in html
    assert client.session.get("favoritos", []) == []


def test_agregar_sin_javascript_regresa_a_donde_estaba(client, servicios, con_sesion):
    con_sesion()
    servicios.responder("POST", "svc-tienda", API_FAVORITOS, httpx.Response(201, json=CALDO))

    respuesta = client.post(AGREGAR, {"next": "/catalogo/caldo-bordeles/"}, follow=False)

    assert respuesta.status_code == 302
    assert respuesta["Location"] == "/catalogo/caldo-bordeles/"


def test_quitar_con_htmx_devuelve_el_boton_sin_marcar(client, servicios, con_sesion):
    con_sesion()
    con_favoritos(client, "caldo-bordeles", "manguera")
    servicios.responder("DELETE", "svc-tienda", API_CALDO, httpx.Response(204))

    html = client.post(
        QUITAR, {"nombre": "Caldo bordelés 1 kg"}, HTTP_HX_REQUEST="true"
    ).content.decode()

    assert 'aria-pressed="false"' in html
    assert 'action="/favoritos/caldo-bordeles/agregar/"' in html
    assert client.session["favoritos"] == ["manguera"]


def test_quitar_uno_que_ya_no_estaba_no_es_un_error(client, servicios, con_sesion):
    con_sesion()
    con_favoritos(client, "caldo-bordeles")
    servicios.responder(
        "DELETE",
        "svc-tienda",
        API_CALDO,
        error(404, "favorito_no_encontrado", "Ese producto no está en tus favoritos."),
    )

    html = client.post(QUITAR, HTTP_HX_REQUEST="true").content.decode()

    assert 'aria-pressed="false"' in html and 'role="alert"' not in html
    assert client.session["favoritos"] == []


@pytest.mark.parametrize("ruta", [AGREGAR, QUITAR])
def test_agregar_y_quitar_solo_aceptan_post(client, servicios, con_sesion, ruta):
    con_sesion()

    assert client.get(ruta).status_code == 405
    assert servicios.peticiones == []


# --- /favoritos/ ---------------------------------------------------------------------------


def test_favoritos_sin_sesion_lleva_al_login(client):
    respuesta = client.get("/favoritos/")

    assert respuesta.status_code == 302
    assert respuesta["Location"].startswith("/iniciar-sesion/?next=")


def test_la_pagina_lista_los_favoritos_con_su_boton(client, servicios, tienda_falsa, con_sesion):
    con_sesion()
    con_favoritos(client, "caldo-bordeles")
    servicios.responder("GET", "svc-tienda", API_FAVORITOS, pagina(CALDO))

    html = client.get("/favoritos/").content.decode()

    assert "Mis favoritos" in html and "Caldo bordelés 1 kg" in html
    assert "1 favorito" in html
    assert 'action="/favoritos/caldo-bordeles/quitar/"' in html


def test_sin_favoritos_hay_un_estado_vacio_propio(client, servicios, tienda_falsa, con_sesion):
    con_sesion()
    servicios.responder("GET", "svc-tienda", API_FAVORITOS, pagina())

    html = client.get("/favoritos/").content.decode()

    assert "Todavía no tienes favoritos" in html
    assert 'href="/catalogo/"' in html


def test_la_pagina_pide_la_pagina_que_se_le_indica(client, servicios, tienda_falsa, con_sesion):
    con_sesion()
    servicios.responder("GET", "svc-tienda", API_FAVORITOS, pagina(CALDO, total=45))

    html = client.get("/favoritos/?page=2").content.decode()

    (peticion,) = servicios.de("svc-tienda", API_FAVORITOS)
    assert peticion.url.params["page"] == "2"
    assert "página 2 de 3" in html


def test_una_pagina_que_ya_no_existe_regresa_a_la_primera(
    client, servicios, tienda_falsa, con_sesion
):
    con_sesion()
    servicios.responder(
        "GET", "svc-tienda", API_FAVORITOS, error(404, "no_encontrado", "Página inexistente.")
    )

    respuesta = client.get("/favoritos/?page=9")

    assert respuesta.status_code == 302 and respuesta["Location"] == "/favoritos/"


def test_con_htmx_solo_devuelve_la_lista(client, servicios, tienda_falsa, con_sesion):
    con_sesion()
    servicios.responder("GET", "svc-tienda", API_FAVORITOS, pagina(CALDO))

    html = client.get("/favoritos/", HTTP_HX_REQUEST="true").content.decode()

    assert "<html" not in html and "Caldo bordelés 1 kg" in html


def test_si_svc_tienda_no_responde_muestra_el_aviso(client, servicios, tienda_falsa, con_sesion):
    con_sesion()
    servicios.caidos.add("svc-tienda")

    respuesta = client.get("/favoritos/")

    assert respuesta.status_code == 503


def test_el_menu_tiene_el_enlace_a_favoritos(client, tienda_falsa, con_sesion):
    con_sesion()

    html = client.get("/catalogo/").content.decode()

    assert 'href="/favoritos/"' in html
