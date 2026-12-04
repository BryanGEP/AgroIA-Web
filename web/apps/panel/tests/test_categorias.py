"""Panel de administración: categorías (listado, crear, editar, desactivar y acceso por rol)."""

import httpx
import pytest

from tests.servicios_falsos import error

pytestmark = pytest.mark.django_db

LISTADO = "/administracion/categorias/"
NUEVA = "/administracion/categorias/nueva/"
EDITAR = "/administracion/categorias/fungicidas/"
DESACTIVAR = "/administracion/categorias/fungicidas/desactivar/"
API_LISTA = "/api/v1/categorias/"
API_FUNGICIDAS = "/api/v1/categorias/fungicidas/"

FUNGICIDAS = {
    "id": 1,
    "nombre": "Fungicidas",
    "slug": "fungicidas",
    "descripcion": "Control de roña y antracnosis.",
    "activa": True,
    "productos": 4,
}
SEMILLAS = {
    "id": 2,
    "nombre": "Semillas",
    "slug": "semillas",
    "descripcion": "",
    "activa": False,
    "productos": 0,
}


def pagina(*categorias, siguiente=None) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "count": len(categorias),
            "next": siguiente,
            "previous": None,
            "results": list(categorias),
        },
    )


def campos_del_formulario(**cambios) -> dict:
    return {"nombre": "Fungicidas", "descripcion": "", "activa": "on", **cambios}


# --- Listado --------------------------------------------------------------------------------


def test_listado_de_categorias(client, servicios, con_sesion):
    tokens = con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API_LISTA, pagina(FUNGICIDAS, SEMILLAS))

    respuesta = client.get(LISTADO)

    assert respuesta.status_code == 200
    html = respuesta.content.decode()
    assert "Fungicidas" in html and "Semillas" in html
    assert "Control de roña y antracnosis." in html
    assert 'href="/administracion/productos/?categoria=fungicidas"' in html
    assert "Activa" in html and "Desactivada" in html
    # Solo la activa trae el botón para desactivarla.
    assert 'action="/administracion/categorias/fungicidas/desactivar/"' in html
    assert 'action="/administracion/categorias/semillas/desactivar/"' not in html
    assert 'href="/administracion/categorias/nueva/"' in html
    [peticion] = servicios.de("svc-tienda", API_LISTA)
    assert peticion.headers["authorization"] == f"Bearer {tokens['access']}"


def test_listado_vacio_invita_a_crear_la_primera(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API_LISTA, pagina())

    html = client.get(LISTADO).content.decode()

    assert "Todavía no hay categorías" in html


def test_listado_con_la_tienda_caida_responde_503(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.caidos.add("svc-tienda")

    assert client.get(LISTADO).status_code == 503


def en_paginas_de_20(total: int):
    """Responde como svc-tienda con `total` categorías, 20 por página (según ?page=)."""
    todas = [
        {**FUNGICIDAS, "id": i, "nombre": f"Categoría {i:02d}", "slug": f"categoria-{i:02d}"}
        for i in range(1, total + 1)
    ]

    def responder(peticion: httpx.Request) -> httpx.Response:
        numero = int(peticion.url.params.get("page", "1"))
        inicio = (numero - 1) * 20
        hay_mas = total > inicio + 20
        siguiente = f"http://svc-tienda:8000{API_LISTA}?page={numero + 1}" if hay_mas else None
        return pagina(*todas[inicio : inicio + 20], siguiente=siguiente)

    return responder


def test_listado_con_mas_de_20_categorias_las_muestra_todas(client, servicios, con_sesion):
    # svc-tienda pagina de 20 en 20: antes el panel solo mostraba la primera página.
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API_LISTA, en_paginas_de_20(45))

    html = client.get(LISTADO).content.decode()

    assert "Categoría 01" in html and "Categoría 21" in html and "Categoría 45" in html
    paginas = [p.url.params["page"] for p in servicios.de("svc-tienda", API_LISTA)]
    assert paginas == ["1", "2", "3"]


def test_el_selector_del_producto_trae_las_categorias_de_todas_las_paginas(
    client, servicios, con_sesion
):
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API_LISTA, en_paginas_de_20(21))

    html = client.get("/administracion/productos/nuevo/").content.decode()

    assert 'value="categoria-21"' in html


def test_el_listado_deja_de_pedir_paginas_al_llegar_al_tope(
    client, servicios, con_sesion, monkeypatch
):
    # Si svc-tienda siempre trajera `next`, el panel no se queda pidiendo páginas sin fin.
    from apps.panel import servicios as servicios_panel

    monkeypatch.setattr(servicios_panel, "MAX_PAGINAS_CATEGORIAS", 3)
    con_sesion(rol="administrador")
    servicios.responder(
        "GET",
        "svc-tienda",
        API_LISTA,
        pagina(FUNGICIDAS, siguiente=f"http://svc-tienda:8000{API_LISTA}?page=2"),
    )

    assert client.get(LISTADO).status_code == 200
    assert len(servicios.de("svc-tienda", API_LISTA)) == 3


# --- Crear ----------------------------------------------------------------------------------


def test_el_formulario_nuevo_viene_activo_y_vacio(client, servicios, con_sesion):
    con_sesion(rol="administrador")

    respuesta = client.get(NUEVA)

    assert respuesta.status_code == 200
    html = respuesta.content.decode()
    assert "Nueva categoría" in html
    assert 'name="activa"' in html and "checked" in html
    assert servicios.peticiones == []


def test_crear_una_categoria(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("POST", "svc-tienda", API_LISTA, httpx.Response(201, json=FUNGICIDAS))

    respuesta = client.post(
        NUEVA,
        campos_del_formulario(descripcion="Control de roña y antracnosis."),
        follow=True,
    )

    assert respuesta.redirect_chain[0] == (LISTADO, 302)
    assert "Guardamos la categoría." in respuesta.content.decode()
    [creada] = [p for p in servicios.de("svc-tienda", API_LISTA) if p.method == "POST"]
    assert servicios.cuerpo(creada) == {
        "nombre": "Fungicidas",
        "descripcion": "Control de roña y antracnosis.",
        "activa": True,
    }


def test_crear_sin_nombre_no_llega_a_la_api(client, servicios, con_sesion):
    con_sesion(rol="administrador")

    respuesta = client.post(NUEVA, campos_del_formulario(nombre=""))

    assert respuesta.status_code == 400
    assert 'id="id_nombre-error"' in respuesta.content.decode()
    assert servicios.peticiones == []


# --- Editar ---------------------------------------------------------------------------------


def test_editar_muestra_los_datos_actuales(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API_FUNGICIDAS, httpx.Response(200, json=FUNGICIDAS))

    html = client.get(EDITAR).content.decode()

    assert 'value="Fungicidas"' in html
    assert "Control de roña y antracnosis." in html
    assert "Nueva categoría" not in html


def test_editar_una_categoria(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("GET", "svc-tienda", API_FUNGICIDAS, httpx.Response(200, json=FUNGICIDAS))
    servicios.responder(
        "PATCH",
        "svc-tienda",
        API_FUNGICIDAS,
        httpx.Response(200, json={**FUNGICIDAS, "nombre": "Fungicidas cúpricos", "activa": False}),
    )

    respuesta = client.post(
        EDITAR, {"nombre": "Fungicidas cúpricos", "descripcion": "Con cobre."}, follow=True
    )

    assert respuesta.redirect_chain[0] == (LISTADO, 302)
    assert "Guardamos la categoría." in respuesta.content.decode()
    [editada] = [p for p in servicios.de("svc-tienda", API_FUNGICIDAS) if p.method == "PATCH"]
    # Sin la casilla marcada, la categoría queda desactivada.
    assert servicios.cuerpo(editada) == {
        "nombre": "Fungicidas cúpricos",
        "descripcion": "Con cobre.",
        "activa": False,
    }


def test_editar_una_categoria_que_no_existe_responde_404(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder(
        "GET",
        "svc-tienda",
        "/api/v1/categorias/no-existe/",
        error(404, "no_encontrado", "No encontramos la categoría."),
    )

    assert client.get("/administracion/categorias/no-existe/").status_code == 404


# --- Error de validación de svc-tienda ------------------------------------------------------


def test_error_de_validacion_de_la_tienda_se_muestra_junto_al_campo(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder(
        "POST",
        "svc-tienda",
        API_LISTA,
        error(
            400,
            "validacion",
            "Revisa los datos.",
            campos={"nombre": ["Ya existe una categoría con este nombre."]},
        ),
    )

    respuesta = client.post(NUEVA, campos_del_formulario())

    assert respuesta.status_code == 400
    html = respuesta.content.decode()
    assert (
        '<p id="id_nombre-error" class="text-sm text-error">'
        "Ya existe una categoría con este nombre.</p>"
    ) in html
    # Lo escrito se conserva para corregirlo.
    assert 'value="Fungicidas"' in html


def test_error_sin_campos_de_la_tienda_se_muestra_arriba(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder(
        "PATCH",
        "svc-tienda",
        API_FUNGICIDAS,
        error(409, "conflicto", "La categoría cambió mientras la editabas."),
    )
    servicios.responder("GET", "svc-tienda", API_FUNGICIDAS, httpx.Response(200, json=FUNGICIDAS))

    respuesta = client.post(EDITAR, campos_del_formulario())

    assert respuesta.status_code == 400
    assert "La categoría cambió mientras la editabas." in respuesta.content.decode()


# --- Desactivar -----------------------------------------------------------------------------


def test_desactivar_una_categoria(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder("DELETE", "svc-tienda", API_FUNGICIDAS, httpx.Response(204))
    servicios.responder("GET", "svc-tienda", API_LISTA, pagina({**FUNGICIDAS, "activa": False}))

    respuesta = client.post(DESACTIVAR, follow=True)

    assert respuesta.redirect_chain == [(LISTADO, 302)]
    assert "Desactivamos la categoría." in respuesta.content.decode()
    assert [p.method for p in servicios.de("svc-tienda", API_FUNGICIDAS)] == ["DELETE"]


def test_desactivar_con_error_de_la_tienda_muestra_su_mensaje(client, servicios, con_sesion):
    con_sesion(rol="administrador")
    servicios.responder(
        "DELETE",
        "svc-tienda",
        API_FUNGICIDAS,
        error(404, "no_encontrado", "No encontramos la categoría."),
    )
    servicios.responder("GET", "svc-tienda", API_LISTA, pagina(FUNGICIDAS))

    html = client.post(DESACTIVAR, follow=True).content.decode()

    assert "No encontramos la categoría." in html
    assert "Desactivamos la categoría." not in html


def test_desactivar_solo_acepta_post(client, servicios, con_sesion):
    con_sesion(rol="administrador")

    assert client.get(DESACTIVAR).status_code == 405
    assert servicios.peticiones == []


# --- Acceso ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [
        ("get", LISTADO),
        ("get", NUEVA),
        ("post", NUEVA),
        ("get", EDITAR),
        ("post", EDITAR),
        ("post", DESACTIVAR),
    ],
)
def test_un_cliente_recibe_no_tienes_permiso(
    client, servicios, con_sesion, tienda_falsa, metodo, ruta
):
    con_sesion(rol="cliente")

    respuesta = getattr(client, metodo)(ruta, campos_del_formulario(), follow=True)

    assert respuesta.redirect_chain == [("/", 302)]
    assert "No tienes permiso" in respuesta.content.decode()
    assert servicios.peticiones == []


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [("get", LISTADO), ("get", NUEVA), ("get", EDITAR), ("post", EDITAR), ("post", DESACTIVAR)],
)
def test_sin_sesion_va_al_login(client, servicios, metodo, ruta):
    respuesta = getattr(client, metodo)(ruta)

    assert respuesta.status_code == 302
    assert respuesta["Location"].startswith("/iniciar-sesion/?next=")
    assert servicios.peticiones == []
