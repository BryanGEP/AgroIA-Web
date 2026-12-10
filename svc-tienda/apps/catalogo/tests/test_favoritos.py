"""Favoritos: caso correcto, repetido, ajeno, 401 y 403 (BK-58)."""

import pytest

from apps.catalogo.models import Favorito
from apps.catalogo.servicios import MAX_FAVORITOS
from apps.catalogo.tests.factories import CategoriaFactory, ProductoFactory
from tests.datos import CLIENTE_ID, OTRO_CLIENTE_ID

pytestmark = pytest.mark.django_db

FAVORITOS = "/api/v1/favoritos/"
SLUGS = "/api/v1/favoritos/slugs/"


def uno(slug: str):
    return f"/api/v1/favoritos/{slug}/"


def slugs(respuesta) -> list[str]:
    return [p["slug"] for p in respuesta.json()["results"]]


@pytest.fixture
def urea():
    return ProductoFactory(nombre="Urea 46%", slug="urea-46")


# --- Agregar -----------------------------------------------------------------------------------


def test_agregar_un_favorito_responde_201_con_el_producto(cliente, urea):
    respuesta = cliente.post(FAVORITOS, {"producto": "urea-46"}, format="json")

    assert respuesta.status_code == 201
    assert respuesta.json()["slug"] == "urea-46"
    assert Favorito.objects.filter(usuario_id=CLIENTE_ID, producto=urea).count() == 1


def test_agregar_dos_veces_no_duplica_y_responde_200(cliente, urea):
    cliente.post(FAVORITOS, {"producto": "urea-46"}, format="json")

    respuesta = cliente.post(FAVORITOS, {"producto": "urea-46"}, format="json")

    assert respuesta.status_code == 200
    assert Favorito.objects.filter(usuario_id=CLIENTE_ID).count() == 1


def test_agregar_sin_producto_400(cliente):
    respuesta = cliente.post(FAVORITOS, {}, format="json")

    assert respuesta.status_code == 400
    assert respuesta.json()["error"] == "validacion"


def test_agregar_un_producto_que_no_existe_404(cliente):
    respuesta = cliente.post(FAVORITOS, {"producto": "no-existe"}, format="json")

    assert respuesta.status_code == 404
    assert respuesta.json()["error"] == "producto_no_encontrado"


def test_no_se_agrega_un_producto_desactivado(cliente):
    ProductoFactory(slug="viejo", activo=False)

    assert cliente.post(FAVORITOS, {"producto": "viejo"}, format="json").status_code == 404


def test_no_se_agrega_un_producto_de_categoria_desactivada(cliente):
    ProductoFactory(slug="oculto", categoria=CategoriaFactory(activa=False))

    assert cliente.post(FAVORITOS, {"producto": "oculto"}, format="json").status_code == 404


def test_limite_de_favoritos_409(cliente, urea):
    for _ in range(MAX_FAVORITOS):
        Favorito.objects.create(usuario_id=CLIENTE_ID, producto=ProductoFactory())

    respuesta = cliente.post(FAVORITOS, {"producto": "urea-46"}, format="json")

    assert respuesta.status_code == 409
    assert respuesta.json()["error"] == "limite_de_favoritos"


def test_con_el_limite_lleno_repetir_uno_ya_guardado_sigue_en_200(cliente, urea):
    Favorito.objects.create(usuario_id=CLIENTE_ID, producto=urea)
    for _ in range(MAX_FAVORITOS - 1):
        Favorito.objects.create(usuario_id=CLIENTE_ID, producto=ProductoFactory())

    assert cliente.post(FAVORITOS, {"producto": "urea-46"}, format="json").status_code == 200


# --- Listar ------------------------------------------------------------------------------------


def test_listar_muestra_los_propios_del_mas_reciente_al_mas_viejo(cliente, otro_cliente):
    primero, segundo, ajeno = ProductoFactory(), ProductoFactory(), ProductoFactory()
    Favorito.objects.create(usuario_id=CLIENTE_ID, producto=primero)
    Favorito.objects.create(usuario_id=CLIENTE_ID, producto=segundo)
    Favorito.objects.create(usuario_id=OTRO_CLIENTE_ID, producto=ajeno)

    respuesta = cliente.get(FAVORITOS)

    assert respuesta.status_code == 200
    assert respuesta.json()["count"] == 2
    assert slugs(respuesta) == [segundo.slug, primero.slug]


def test_listar_sin_favoritos_devuelve_una_lista_vacia(cliente):
    respuesta = cliente.get(FAVORITOS)

    assert respuesta.status_code == 200
    assert respuesta.json()["results"] == []


def test_un_producto_desactivado_no_aparece_pero_su_favorito_se_conserva(cliente, urea):
    Favorito.objects.create(usuario_id=CLIENTE_ID, producto=urea)
    urea.activo = False
    urea.save()

    assert slugs(cliente.get(FAVORITOS)) == []
    assert Favorito.objects.filter(usuario_id=CLIENTE_ID).count() == 1

    urea.activo = True
    urea.save()

    assert slugs(cliente.get(FAVORITOS)) == ["urea-46"]


def test_los_slugs_son_solo_los_propios(cliente, urea):
    ajeno = ProductoFactory(slug="ajeno")
    Favorito.objects.create(usuario_id=CLIENTE_ID, producto=urea)
    Favorito.objects.create(usuario_id=OTRO_CLIENTE_ID, producto=ajeno)

    respuesta = cliente.get(SLUGS)

    assert respuesta.status_code == 200
    assert respuesta.json() == {"slugs": ["urea-46"]}


# --- Quitar ------------------------------------------------------------------------------------


def test_quitar_un_favorito_204(cliente, urea):
    Favorito.objects.create(usuario_id=CLIENTE_ID, producto=urea)

    respuesta = cliente.delete(uno("urea-46"))

    assert respuesta.status_code == 204
    assert not Favorito.objects.exists()


def test_quitar_uno_que_no_estaba_404(cliente, urea):
    respuesta = cliente.delete(uno("urea-46"))

    assert respuesta.status_code == 404
    assert respuesta.json()["error"] == "favorito_no_encontrado"


def test_no_se_puede_quitar_el_favorito_de_otro_usuario(cliente, urea):
    Favorito.objects.create(usuario_id=OTRO_CLIENTE_ID, producto=urea)

    assert cliente.delete(uno("urea-46")).status_code == 404
    assert Favorito.objects.filter(usuario_id=OTRO_CLIENTE_ID).count() == 1


def test_cada_usuario_puede_tener_el_mismo_favorito(cliente, otro_cliente, urea):
    assert cliente.post(FAVORITOS, {"producto": "urea-46"}, format="json").status_code == 201
    assert otro_cliente.post(FAVORITOS, {"producto": "urea-46"}, format="json").status_code == 201


# --- Acceso ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [
        ("get", FAVORITOS),
        ("post", FAVORITOS),
        ("get", SLUGS),
        ("delete", uno("urea-46")),
    ],
)
def test_sin_token_401(anonimo, metodo, ruta):
    assert getattr(anonimo, metodo)(ruta).status_code == 401


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [
        ("get", FAVORITOS),
        ("post", FAVORITOS),
        ("get", SLUGS),
        ("delete", uno("urea-46")),
    ],
)
def test_sin_rol_403(sin_rol, metodo, ruta):
    assert getattr(sin_rol, metodo)(ruta).status_code == 403
