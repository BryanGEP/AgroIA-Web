"""Servicios simulados con httpx.MockTransport: las pruebas no dependen de otros contenedores."""

import httpx
import pytest
from clientes import api, tienda

from tests.servicios_falsos import ServiciosFalsos, par
from tests.tienda_falsa import TiendaFalsa


@pytest.fixture
def tienda_falsa(monkeypatch, settings) -> TiendaFalsa:
    falsa = TiendaFalsa()
    monkeypatch.setattr(
        tienda,
        "obtener_cliente",
        lambda: tienda.ClienteTienda(
            settings.URL_SVC_TIENDA,
            settings.SERVICIOS_TIMEOUT,
            transport=httpx.MockTransport(falsa),
        ),
    )
    return falsa


@pytest.fixture
def servicios(monkeypatch) -> ServiciosFalsos:
    """Los cuatro servicios simulados para el cliente común (clientes/api.py)."""
    falsos = ServiciosFalsos()
    monkeypatch.setattr(api, "obtener_transporte", lambda: httpx.MockTransport(falsos))
    return falsos


@pytest.fixture
def con_sesion(client, db):
    """El navegador con una sesión iniciada (los tokens solo viven en web_db)."""

    def iniciar(rol: str = "cliente", verificado: bool = True, nombre: str = "Juan") -> dict:
        tokens = par(rol, verificado)
        sesion = client.session
        sesion["access"] = tokens["access"]
        sesion["refresh"] = tokens["refresh"]
        sesion["usuario"] = {
            "id": "c1e2a3b4-0000-4000-8000-000000000010",
            "nombre": nombre,
            "rol": rol,
            "email_verificado": verificado,
        }
        sesion.save()
        return tokens

    return iniciar


@pytest.fixture(autouse=True)
def sin_favoritos(monkeypatch):
    """Por defecto nadie tiene favoritos y las páginas no llaman a svc-tienda para saberlo
    (BK-58). Las pruebas de favoritos ponen `favoritos` en la sesión o simulan la llamada."""
    from apps.tienda import servicios as servicios_tienda

    monkeypatch.setattr(servicios_tienda, "slugs_favoritos", lambda request: [])


@pytest.fixture(autouse=True)
def sin_estado_de_resenas(monkeypatch, request):
    """Por defecto, con sesión, el detalle no llama a svc-tienda para saber si el usuario puede
    reseñar (BK-57). Las pruebas que usan `servicios` sí hacen la llamada simulada."""
    if "servicios" in request.fixturenames:
        return
    from apps.catalogo import resenas as resenas_catalogo

    monkeypatch.setattr(
        resenas_catalogo,
        "estado_propio",
        lambda request, slug: {"puede_resenar": False, "resena": None},
    )
