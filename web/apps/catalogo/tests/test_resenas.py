"""Reseñas en el detalle del producto (BK-57): lista pública, formulario solo para quien puede,
publicar, errores del servicio y texto escapado. svc-tienda está simulado."""

import httpx
import pytest

from tests.servicios_falsos import error
from tests.tienda_falsa import resena, resenas

pytestmark = pytest.mark.django_db

DETALLE = "/catalogo/caldo-bordeles/"
NUEVA = "/catalogo/caldo-bordeles/resenas/nueva/"
API_MIA = "/api/v1/productos/caldo-bordeles/resenas/mia/"
API_RESENAS = "/api/v1/productos/caldo-bordeles/resenas/"
XSS = '<script>alert("xss")</script><img src=x onerror=alert(1)>'


def estado_propio(servicios, puede=False, mia=None):
    servicios.responder(
        "GET",
        "svc-tienda",
        API_MIA,
        httpx.Response(200, json={"puede_resenar": puede, "resena": mia}),
    )


# --- Lista pública ------------------------------------------------------------------------


def test_sin_resenas_lo_dice(client, tienda_falsa):
    html = client.get(DETALLE).content.decode()

    assert 'id="resenas"' in html and "Todavía no hay reseñas" in html


def test_muestra_promedio_reparto_y_autor_verificado(client, tienda_falsa):
    tienda_falsa.resenas = resenas(
        resena(5, "Excelente.", id=2), resena(4, "Bien.", id=1), promedio="4.5"
    )

    html = client.get(DETALLE).content.decode()

    assert "4.5" in html and "2 reseñas" in html
    assert "Excelente." in html and "Bien." in html
    assert html.count("Cliente verificado") >= 2
    assert 'aria-label="5 de 5 estrellas"' in html and "★★★★★" in html
    assert 'aria-label="Promedio de 4.5 de 5 estrellas"' in html


def test_el_detalle_es_publico_y_no_pide_el_estado_propio_sin_sesion(
    client, tienda_falsa, servicios
):
    html = client.get(DETALLE).content.decode()

    assert "Inicia sesión" in html and "para reseñar este producto" in html
    assert servicios.de("svc-tienda") == []  # sin token no se llama a nadie con token


def test_el_texto_de_una_reseña_se_escapa(client, tienda_falsa):
    tienda_falsa.resenas = resenas(resena(1, XSS), promedio="1.0")

    html = client.get(DETALLE).content.decode()

    assert "<script>alert" not in html and "<img src=x" not in html
    assert "&lt;script&gt;alert" in html and "&lt;img src=x onerror=alert(1)&gt;" in html


def test_si_las_resenas_fallan_el_detalle_se_muestra_igual(client, tienda_falsa):
    tienda_falsa.resenas_caidas = True

    respuesta = client.get(DETALLE)

    assert respuesta.status_code == 200
    html = respuesta.content.decode()
    assert "Caldo bordelés 1 kg" in html and "No pudimos cargar las reseñas" in html


def test_paginas_de_resenas_con_htmx(client, tienda_falsa):
    tienda_falsa.resenas = resenas(*[resena(5, f"Reseña {i}", id=i) for i in range(1, 4)], total=45)

    html = client.get(
        "/catalogo/caldo-bordeles/resenas/", {"page": "2"}, HTTP_HX_REQUEST="true"
    ).content.decode()

    assert "<html" not in html and 'id="resenas"' in html
    assert "Página 2 de 3" in html and "Anteriores" in html and "Siguientes" in html
    peticion = [p for p in tienda_falsa.peticiones if p.url.path.endswith("/resenas/")][-1]
    assert peticion.url.params["page"] == "2"


def test_la_pagina_de_resenas_sin_htmx_vuelve_al_detalle(client, tienda_falsa):
    respuesta = client.get("/catalogo/caldo-bordeles/resenas/", {"page": "2"})

    assert respuesta.status_code == 302
    assert respuesta["Location"] == "/catalogo/caldo-bordeles/?resenas=2#resenas"


def test_el_detalle_sin_javascript_pide_la_pagina_de_resenas_de_la_url(client, tienda_falsa):
    tienda_falsa.resenas = resenas(resena(5, id=1), total=45)

    client.get(DETALLE, {"resenas": "3"})

    peticion = [p for p in tienda_falsa.peticiones if p.url.path.endswith("/resenas/")][-1]
    assert peticion.url.params["page"] == "3"


# --- El formulario ------------------------------------------------------------------------


def test_quien_recibio_el_producto_ve_el_formulario(client, tienda_falsa, servicios, con_sesion):
    con_sesion()
    estado_propio(servicios, puede=True)

    html = client.get(DETALLE).content.decode()

    assert 'action="/catalogo/caldo-bordeles/resenas/nueva/"' in html
    assert 'name="calificacion"' in html and 'for="resena-texto"' in html
    peticion = servicios.de("svc-tienda", API_MIA)[0]
    assert peticion.headers["authorization"].startswith("Bearer ")


def test_quien_no_lo_ha_recibido_no_ve_el_formulario(client, tienda_falsa, servicios, con_sesion):
    con_sesion()
    estado_propio(servicios, puede=False)

    html = client.get(DETALLE).content.decode()

    assert 'name="calificacion"' not in html
    assert "cuando recibas tu pedido" in html


def test_quien_ya_reseno_lo_ve_y_no_tiene_formulario(client, tienda_falsa, servicios, con_sesion):
    con_sesion()
    estado_propio(servicios, mia={**resena(), "visible": True})

    html = client.get(DETALLE).content.decode()

    assert "Ya reseñaste este producto" in html and 'name="calificacion"' not in html


def test_si_el_administrador_oculto_la_reseña_se_le_dice(
    client, tienda_falsa, servicios, con_sesion
):
    con_sesion()
    estado_propio(servicios, mia={**resena(), "visible": False})

    assert "fue ocultada" in client.get(DETALLE).content.decode()


def test_si_no_se_puede_saber_si_puede_reseñar_no_se_muestra_el_formulario(
    client, tienda_falsa, servicios, con_sesion
):
    con_sesion()
    servicios.caidos.add("svc-tienda")

    respuesta = client.get(DETALLE)

    assert respuesta.status_code == 200 and 'name="calificacion"' not in respuesta.content.decode()


# --- Publicar -----------------------------------------------------------------------------


def publicar(client, **datos):
    return client.post(NUEVA, datos, HTTP_HX_REQUEST="true")


def test_publicar_una_reseña_con_htmx(client, tienda_falsa, servicios, con_sesion):
    tokens = con_sesion()
    servicios.responder("POST", "svc-tienda", API_RESENAS, httpx.Response(201, json=resena()))
    estado_propio(servicios, mia={**resena(), "visible": True})

    respuesta = publicar(client, calificacion="4", texto="  Buen producto.  ")

    assert respuesta.status_code == 200
    html = respuesta.content.decode()
    assert "<html" not in html and 'id="resenas"' in html and "Publicamos tu reseña" in html
    peticion = servicios.de("svc-tienda", API_RESENAS)[0]
    assert servicios.cuerpo(peticion) == {"calificacion": 4, "texto": "Buen producto."}
    assert peticion.headers["authorization"] == f"Bearer {tokens['access']}"


def test_publicar_sin_calificacion_no_llama_al_servicio(
    client, tienda_falsa, servicios, con_sesion
):
    con_sesion()
    estado_propio(servicios, puede=True)

    html = publicar(client, texto="Hola").content.decode()

    assert "Elige una calificación de 1 a 5." in html
    assert servicios.de("svc-tienda", API_RESENAS) == []


@pytest.mark.parametrize("calificacion", ["0", "6", "mucho"])
def test_calificacion_invalida_no_llega_al_servicio(
    client, tienda_falsa, servicios, con_sesion, calificacion
):
    con_sesion()
    estado_propio(servicios, puede=True)

    html = publicar(client, calificacion=calificacion).content.decode()

    assert "Elige una calificación de 1 a 5." in html
    assert servicios.de("svc-tienda", API_RESENAS) == []


def test_texto_de_mas_de_1000_caracteres_se_rechaza_aqui(
    client, tienda_falsa, servicios, con_sesion
):
    con_sesion()
    estado_propio(servicios, puede=True)

    html = publicar(client, calificacion="5", texto="x" * 1001).content.decode()

    assert "1000" in html and servicios.de("svc-tienda", API_RESENAS) == []


def test_sin_pedido_entregado_muestra_el_mensaje_del_servicio(
    client, tienda_falsa, servicios, con_sesion
):
    con_sesion()
    servicios.responder(
        "POST",
        "svc-tienda",
        API_RESENAS,
        error(403, "sin_compra_entregada", "Solo puedes reseñar un producto después de recibirlo."),
    )
    estado_propio(servicios, puede=True)

    html = publicar(client, calificacion="5").content.decode()

    assert "Solo puedes reseñar un producto después de recibirlo." in html


def test_una_segunda_reseña_muestra_el_aviso_de_409(client, tienda_falsa, servicios, con_sesion):
    con_sesion()
    servicios.responder(
        "POST",
        "svc-tienda",
        API_RESENAS,
        error(409, "resena_existente", "Ya reseñaste este producto."),
    )
    estado_propio(servicios, puede=True)

    assert "Ya reseñaste este producto." in publicar(client, calificacion="5").content.decode()


def test_publicar_sin_sesion_va_al_login(client, servicios):
    respuesta = client.post(NUEVA, {"calificacion": "5"})

    assert respuesta.status_code == 302 and respuesta["Location"].startswith("/iniciar-sesion/")
    assert servicios.peticiones == []


def test_publicar_sin_javascript_vuelve_al_detalle_con_un_aviso(
    client, tienda_falsa, servicios, con_sesion
):
    con_sesion()
    servicios.responder("POST", "svc-tienda", API_RESENAS, httpx.Response(201, json=resena()))

    respuesta = client.post(NUEVA, {"calificacion": "5"}, follow=True)

    assert respuesta.redirect_chain[-1][0] == "/catalogo/caldo-bordeles/#resenas"
    assert "Publicamos tu reseña" in respuesta.content.decode()


def test_publicar_solo_acepta_post(client, con_sesion):
    con_sesion()

    assert client.get(NUEVA).status_code == 405
