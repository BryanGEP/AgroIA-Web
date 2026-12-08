"""Reseñas (BK-57): solo con pedido entregado, una por producto, ocultar, 401/403 y XSS."""

import pytest

from apps.catalogo.tests.factories import ProductoFactory
from apps.pedidos.models import Pedido
from apps.pedidos.tests.factories import ItemPedidoFactory, PedidoFactory
from apps.resenas.models import Resena
from tests.datos import CLIENTE_ID, OTRO_CLIENTE_ID

pytestmark = pytest.mark.django_db

SCRIPT = '<script>alert("xss")</script><img src=x onerror=alert(1)>'


@pytest.fixture
def urea():
    return ProductoFactory(nombre="Urea 46%", slug="urea-46")


def comprar(producto, usuario_id=CLIENTE_ID, estado=Pedido.Estado.ENTREGADO) -> Pedido:
    pedido = PedidoFactory(usuario_id=usuario_id, estado=estado)
    ItemPedidoFactory(pedido=pedido, producto=producto)
    return pedido


def url(slug: str = "urea-46", sufijo: str = "") -> str:
    return f"/api/v1/productos/{slug}/resenas/{sufijo}"


def resenar(cliente, calificacion=5, texto="Funcionó muy bien.", slug="urea-46"):
    return cliente.post(url(slug), {"calificacion": calificacion, "texto": texto}, format="json")


# --- Crear --------------------------------------------------------------------------------


def test_reseñar_con_un_pedido_entregado_responde_201(cliente, urea):
    comprar(urea)

    respuesta = resenar(cliente, 4, "Buen producto.")

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["calificacion"] == 4 and cuerpo["texto"] == "Buen producto."
    assert cuerpo["autor"] == "Cliente verificado" and cuerpo["visible"] is True
    assert "usuario_id" not in cuerpo
    assert Resena.objects.get().usuario_id == CLIENTE_ID


def test_el_texto_es_opcional(cliente, urea):
    comprar(urea)

    respuesta = cliente.post(url(), {"calificacion": 3}, format="json")

    assert respuesta.status_code == 201 and respuesta.json()["texto"] == ""


@pytest.mark.parametrize("estado", ["pendiente", "pagado", "enviado", "cancelado"])
def test_sin_pedido_entregado_403(cliente, urea, estado):
    comprar(urea, estado=estado)

    respuesta = resenar(cliente)

    assert respuesta.status_code == 403
    assert respuesta.json()["error"] == "sin_compra_entregada"
    assert Resena.objects.count() == 0


def test_sin_haber_comprado_403(cliente, urea):
    assert resenar(cliente).status_code == 403


def test_el_pedido_entregado_de_otro_producto_no_sirve(cliente, urea):
    comprar(ProductoFactory(slug="otro"))

    assert resenar(cliente).status_code == 403


def test_el_pedido_entregado_de_otro_cliente_no_sirve(cliente, urea):
    comprar(urea, usuario_id=OTRO_CLIENTE_ID)

    assert resenar(cliente).status_code == 403


def test_una_segunda_reseña_del_mismo_producto_409(cliente, urea):
    comprar(urea)
    resenar(cliente, 5)

    respuesta = resenar(cliente, 1, "Cambié de opinión.")

    assert respuesta.status_code == 409
    assert respuesta.json()["error"] == "resena_existente"
    assert Resena.objects.get().calificacion == 5  # la primera no se toca


@pytest.mark.parametrize("calificacion", [0, 6, -1, "mucho", None, 4.5])
def test_calificacion_fuera_de_1_a_5_400(cliente, urea, calificacion):
    comprar(urea)

    respuesta = cliente.post(url(), {"calificacion": calificacion}, format="json")

    assert respuesta.status_code == 400 and "calificacion" in respuesta.json()["campos"]


def test_sin_calificacion_400(cliente, urea):
    comprar(urea)

    assert cliente.post(url(), {"texto": "hola"}, format="json").status_code == 400


def test_texto_de_mas_de_1000_caracteres_400(cliente, urea):
    comprar(urea)

    respuesta = resenar(cliente, 5, "x" * 1001)

    assert respuesta.status_code == 400 and "texto" in respuesta.json()["campos"]


def test_reseñar_un_producto_que_no_existe_404(cliente):
    assert resenar(cliente, slug="no-existe").status_code == 404


def test_reseñar_un_producto_desactivado_404(cliente):
    comprar(ProductoFactory(slug="viejo", activo=False))

    assert resenar(cliente, slug="viejo").status_code == 404


def test_sin_token_401(anonimo, urea):
    assert resenar(anonimo).status_code == 401


def test_sin_rol_403(sin_rol, urea):
    comprar(urea)

    assert resenar(sin_rol).status_code == 403


# --- Texto escapado -----------------------------------------------------------------------


def test_el_texto_se_guarda_y_se_devuelve_como_texto_sin_interpretarlo(cliente, anonimo, urea):
    comprar(urea)
    resenar(cliente, 5, SCRIPT)

    respuesta = anonimo.get(url())

    assert respuesta["Content-Type"].startswith("application/json")  # nunca text/html
    assert respuesta.json()["results"][0]["texto"] == SCRIPT


# --- Listar (público) ---------------------------------------------------------------------


def test_listar_es_publico_y_trae_promedio_y_distribucion(cliente, anonimo, urea):
    for usuario, nota in [(CLIENTE_ID, 5), (OTRO_CLIENTE_ID, 4)]:
        comprar(urea, usuario)
        Resena.objects.create(producto=urea, usuario_id=usuario, calificacion=nota)

    respuesta = anonimo.get(url())

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["count"] == 2 and cuerpo["promedio"] == "4.5"
    assert cuerpo["distribucion"] == {"5": 1, "4": 1, "3": 0, "2": 0, "1": 0}
    assert all(r["autor"] == "Cliente verificado" for r in cuerpo["results"])
    assert str(CLIENTE_ID) not in respuesta.content.decode()  # nunca el usuario


def test_sin_reseñas_el_promedio_es_null(anonimo, urea):
    cuerpo = anonimo.get(url()).json()

    assert cuerpo["count"] == 0 and cuerpo["promedio"] is None and cuerpo["results"] == []


def test_las_reseñas_se_ordenan_de_la_mas_reciente_a_la_mas_vieja(anonimo, urea):
    vieja = Resena.objects.create(producto=urea, usuario_id=CLIENTE_ID, calificacion=1)
    nueva = Resena.objects.create(producto=urea, usuario_id=OTRO_CLIENTE_ID, calificacion=5)

    ids = [r["id"] for r in anonimo.get(url()).json()["results"]]

    assert ids == [nueva.id, vieja.id]


def test_solo_salen_las_del_producto(anonimo, urea):
    Resena.objects.create(producto=ProductoFactory(), usuario_id=CLIENTE_ID, calificacion=2)

    assert anonimo.get(url()).json()["count"] == 0


def test_listar_de_un_producto_que_no_existe_404(anonimo):
    assert anonimo.get(url("no-existe")).status_code == 404


# --- Mi reseña ----------------------------------------------------------------------------


def test_mi_reseña_antes_de_recibir_el_producto(cliente, urea):
    cuerpo = cliente.get(url(sufijo="mia/")).json()

    assert cuerpo == {"puede_resenar": False, "resena": None}


def test_mi_reseña_puede_reseñar_cuando_lo_recibio(cliente, urea):
    comprar(urea)

    assert cliente.get(url(sufijo="mia/")).json() == {"puede_resenar": True, "resena": None}


def test_mi_reseña_ya_reseñada_incluye_si_esta_oculta(cliente, urea):
    comprar(urea)
    resena = Resena.objects.create(
        producto=urea, usuario_id=CLIENTE_ID, calificacion=3, visible=False
    )

    cuerpo = cliente.get(url(sufijo="mia/")).json()

    assert cuerpo["puede_resenar"] is False
    assert cuerpo["resena"]["id"] == resena.id and cuerpo["resena"]["visible"] is False


def test_mi_reseña_sin_token_401(anonimo, urea):
    assert anonimo.get(url(sufijo="mia/")).status_code == 401


def test_mi_reseña_sin_rol_403(sin_rol, urea):
    assert sin_rol.get(url(sufijo="mia/")).status_code == 403


# --- Moderación ---------------------------------------------------------------------------


@pytest.fixture
def resena(urea):
    return Resena.objects.create(producto=urea, usuario_id=CLIENTE_ID, calificacion=2, texto="Mal")


def test_ocultar_una_reseña_la_quita_del_producto_y_del_promedio(admin, anonimo, urea, resena):
    otra = Resena.objects.create(producto=urea, usuario_id=OTRO_CLIENTE_ID, calificacion=4)

    respuesta = admin.patch(f"/api/v1/resenas/{resena.id}/", {"visible": False}, format="json")

    assert respuesta.status_code == 200 and respuesta.json()["visible"] is False
    publico = anonimo.get(url()).json()
    assert [r["id"] for r in publico["results"]] == [otra.id]
    assert publico["promedio"] == "4.0" and publico["count"] == 1


def test_volver_a_mostrar_una_reseña(admin, anonimo, urea, resena):
    admin.patch(f"/api/v1/resenas/{resena.id}/", {"visible": False}, format="json")

    admin.patch(f"/api/v1/resenas/{resena.id}/", {"visible": True}, format="json")

    assert anonimo.get(url()).json()["count"] == 1


def test_ocultar_sin_visible_400(admin, resena):
    assert admin.patch(f"/api/v1/resenas/{resena.id}/", {}, format="json").status_code == 400


def test_ocultar_una_que_no_existe_404(admin):
    assert admin.patch("/api/v1/resenas/999/", {"visible": False}, format="json").status_code == 404


def test_ocultar_como_cliente_403_y_no_cambia_nada(cliente, resena):
    respuesta = cliente.patch(f"/api/v1/resenas/{resena.id}/", {"visible": False}, format="json")

    assert respuesta.status_code == 403
    resena.refresh_from_db()
    assert resena.visible is True


def test_ocultar_sin_token_401(anonimo, resena):
    respuesta = anonimo.patch(f"/api/v1/resenas/{resena.id}/", {"visible": False}, format="json")

    assert respuesta.status_code == 401


def test_el_administrador_lista_todas_con_las_ocultas_y_filtra(admin, urea, resena):
    oculta = Resena.objects.create(
        producto=ProductoFactory(slug="otro"), usuario_id=OTRO_CLIENTE_ID, calificacion=1,
        visible=False,
    )  # fmt: skip

    todas = admin.get("/api/v1/resenas/").json()
    ocultas = admin.get("/api/v1/resenas/?visible=false").json()
    del_producto = admin.get("/api/v1/resenas/?producto=urea-46").json()

    assert todas["count"] == 2
    assert [r["id"] for r in ocultas["results"]] == [oculta.id]
    assert [r["id"] for r in del_producto["results"]] == [resena.id]
    primera = todas["results"][0]
    assert {"producto", "producto_nombre", "usuario_id", "visible"} <= primera.keys()


def test_listar_para_moderar_como_cliente_403(cliente):
    assert cliente.get("/api/v1/resenas/").status_code == 403


def test_listar_para_moderar_sin_token_401(anonimo):
    assert anonimo.get("/api/v1/resenas/").status_code == 401


def test_borrar_el_producto_borra_sus_reseñas(urea, resena):
    urea.delete()

    assert Resena.objects.count() == 0
