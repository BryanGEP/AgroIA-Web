"""Reseñas en el detalle del producto (BK-57).

Leer es público (sin token); escribir y saber si el usuario puede hacerlo lleva el token de la
sesión. Si svc-tienda no responde, el detalle se muestra igual, sin la sección de reseñas.
"""

import math

from clientes import tienda
from clientes.api import SesionExpirada
from clientes.tienda import NoEncontrado, TiendaNoDisponible
from django.http import HttpRequest

from apps.cuentas.servicios import ErrorApi, con_sesion

POR_PAGINA = 20  # el tamaño de página de svc-tienda


def estado_propio(request: HttpRequest, slug: str) -> dict:
    """`{"puede_resenar", "resena"}` del usuario con sesión; sin sesión (o si svc-tienda no
    responde) no puede reseñar."""
    vacio = {"puede_resenar": False, "resena": None}
    if not request.session.get("access"):
        return vacio
    try:
        return con_sesion(request, "tienda", "GET", f"productos/{slug}/resenas/mia/")
    except (ErrorApi, SesionExpirada):
        return vacio


def contexto(request: HttpRequest, slug: str, pagina: int = 1) -> dict:
    """Lo que necesita `catalogo/parciales/_resenas.html`."""
    datos = {"slug": slug, "pagina": pagina, "resenas_error": False}
    try:
        lista = tienda.obtener_cliente().resenas(slug, {"page": pagina})
    except NoEncontrado:  # la página ya no existe (se ocultaron reseñas): la primera
        if pagina > 1:
            return contexto(request, slug, 1)
        lista = {}
        datos["resenas_error"] = True
    except TiendaNoDisponible:
        lista = {}
        datos["resenas_error"] = True
    total = lista.get("count", 0)
    paginas = max(math.ceil(total / POR_PAGINA), 1)
    propio = estado_propio(request, slug)
    datos.update(
        resenas=lista.get("results", []),
        total_resenas=total,
        promedio=lista.get("promedio"),
        distribucion=[
            (n, (lista.get("distribucion") or {}).get(str(n), 0)) for n in range(5, 0, -1)
        ],
        total_paginas=paginas,
        hay_anterior=pagina > 1,
        hay_siguiente=pagina < paginas,
        puede_resenar=propio.get("puede_resenar", False),
        mia=propio.get("resena"),
    )
    return datos


def crear(request: HttpRequest, slug: str, calificacion: int, texto: str) -> dict:
    return con_sesion(
        request,
        "tienda",
        "POST",
        f"productos/{slug}/resenas/",
        json={"calificacion": calificacion, "texto": texto},
    )
