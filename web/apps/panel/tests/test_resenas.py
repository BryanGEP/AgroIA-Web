"""Panel: moderación de reseñas (BK-57). Los servicios están simulados."""

import httpx
import pytest

from tests.servicios_falsos import USUARIO_ID, error

pytestmark = pytest.mark.django_db

API = "/api/v1/resenas/"
RESENA = {
    "id": 12,
    "producto": "urea-46",
    "producto_nombre": "Urea 46%",
    "usuario_id": USUARIO_ID,
    "calificacion": 2,
    "texto": "No me funcionó.",
    "visible": True,
    "creado_en": "2026-12-07T13:20:00-06:00",
}
OCULTA = {**RESENA, "id": 13, "visible": False, "texto": "Muy malo."}


def pagina(*resenas, siguiente=None):
    return httpx.Response(
        200,
        json={"count": len(resenas), "next": siguiente, "previous": None, "results": list(resenas)},
    )


def test_el_administrador_ve_las_resenas_con_su_estado(client, servicios, con_sesion):
    tokens = con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API, pagina(RESENA, OCULTA))

    respuesta = client.get("/administracion/resenas/")

    html = respuesta.content.decode()
    assert respuesta.status_code == 200
    assert "Urea 46%" in html and "No me funcionó." in html and "Muy malo." in html
    assert "Visible" in html and "Oculta" in html
    assert 'action="/administracion/resenas/12/visibilidad/"' in html and "Ocultar" in html
    assert "Mostrar" in html
    assert 'aria-label="2 de 5 estrellas"' in html
    peticion = servicios.de("svc-tienda", API)[0]
    assert peticion.headers["authorization"] == f"Bearer {tokens['access']}"
    assert dict(peticion.url.params) == {"page": "1"}


def test_el_texto_de_la_reseña_se_escapa_en_el_panel(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    xss = {**RESENA, "texto": "<script>alert(1)</script>"}
    servicios.responder("GET", "svc-tienda", API, pagina(xss))

    html = client.get("/administracion/resenas/").content.decode()

    assert "<script>alert(1)" not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_los_filtros_llegan_a_svc_tienda(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API, pagina())

    client.get("/administracion/resenas/?producto=urea-46&visible=false&page=2")

    peticion = servicios.de("svc-tienda", API)[0]
    assert dict(peticion.url.params) == {"producto": "urea-46", "visible": "false", "page": "2"}


def test_un_valor_raro_de_visible_se_ignora(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API, pagina())

    client.get("/administracion/resenas/?visible=quizas")

    assert "visible" not in dict(servicios.de("svc-tienda", API)[0].url.params)


def test_sin_resenas_muestra_el_estado_vacio(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API, pagina())

    assert (
        "No hay reseñas con estos filtros"
        in client.get("/administracion/resenas/").content.decode()
    )


def test_si_svc_tienda_no_responde_se_dice(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.caidos.add("svc-tienda")

    assert client.get("/administracion/resenas/").status_code == 503


def test_ocultar_una_reseña(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder(
        "PATCH",
        "svc-tienda",
        "/api/v1/resenas/12/",
        httpx.Response(200, json={**RESENA, "visible": False}),
    )

    respuesta = client.post(
        "/administracion/resenas/12/visibilidad/",
        {"visible": "false", "producto": "urea-46", "visible_filtro": "true", "page": "2"},
    )

    assert servicios.cuerpo(servicios.de("svc-tienda", "/api/v1/resenas/12/")[0]) == {
        "visible": False
    }
    assert respuesta.status_code == 302
    assert respuesta["Location"] == "/administracion/resenas/?producto=urea-46&visible=true&page=2"


def test_volver_a_mostrar_una_reseña(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder(
        "PATCH", "svc-tienda", "/api/v1/resenas/13/", httpx.Response(200, json=RESENA)
    )

    respuesta = client.post("/administracion/resenas/13/visibilidad/", {"visible": "true"})

    assert servicios.cuerpo(servicios.de("svc-tienda", "/api/v1/resenas/13/")[0]) == {
        "visible": True
    }
    assert respuesta["Location"] == "/administracion/resenas/"


def test_si_el_servicio_rechaza_el_cambio_se_muestra_el_error(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API, pagina())
    servicios.responder(
        "PATCH", "svc-tienda", "/api/v1/resenas/99/", error(404, "no_encontrado", "No existe.")
    )

    respuesta = client.post(
        "/administracion/resenas/99/visibilidad/", {"visible": "false"}, follow=True
    )

    assert "No existe." in respuesta.content.decode()


def test_un_cliente_recibe_no_tienes_permiso(client, servicios, con_sesion, tienda_falsa):
    con_sesion(rol="cliente")

    respuesta = client.get("/administracion/resenas/", follow=True)

    assert respuesta.redirect_chain == [("/", 302)]
    assert "No tienes permiso" in respuesta.content.decode()
    assert servicios.peticiones == []


def test_un_cliente_no_puede_ocultar_por_url(client, servicios, con_sesion):
    con_sesion(rol="cliente")

    client.post("/administracion/resenas/12/visibilidad/", {"visible": "false"})

    assert servicios.peticiones == []


def test_sin_sesion_va_al_login(client):
    assert client.get("/administracion/resenas/")["Location"].startswith("/iniciar-sesion/?next=")


def test_el_menu_del_panel_tiene_resenas(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API, pagina())

    html = client.get("/administracion/resenas/").content.decode()

    assert 'href="/administracion/resenas/"' in html and 'aria-current="page"' in html


def test_ocultar_solo_acepta_post(client, con_sesion):
    con_sesion(rol="administrador")

    assert client.get("/administracion/resenas/12/visibilidad/").status_code == 405


def test_una_pagina_que_ya_no_existe_vuelve_a_la_primera(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder(
        "GET", "svc-tienda", API, error(404, "no_encontrado", "Página inexistente.")
    )

    respuesta = client.get("/administracion/resenas/?page=9")

    assert respuesta.status_code == 302 and respuesta["Location"] == "/administracion/resenas/"


def test_solo_ocultar_pide_confirmacion(client, servicios, con_sesion):
    # «Mostrar» no tiene diálogo: con x-data="confirmar" el botón no enviaría nada.
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API, pagina(RESENA, OCULTA))

    html = client.get("/administracion/resenas/").content.decode()

    ocultar = html.split('action="/administracion/resenas/12/visibilidad/"')[1].split(">")[0]
    mostrar = html.split('action="/administracion/resenas/13/visibilidad/"')[1].split(">")[0]
    assert 'x-data="confirmar"' in ocultar
    assert "x-data" not in mostrar and "@submit" not in mostrar
    assert html.count("<dialog") == 1
