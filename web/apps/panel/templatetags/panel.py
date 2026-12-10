"""Filtros de plantilla del panel: resumen legible de la bitácora, fechas y ids cortos."""

from django import template

from apps.catalogo.templatetags.agroia import fecha
from apps.panel import bitacora

register = template.Library()

# La conversión a la hora local vive en las etiquetas comunes (agroia.py); el panel la reutiliza
# con el mismo nombre para que sus plantillas no cambien.
register.filter("fecha", fecha)


@register.filter
def resumen_evento(evento: dict) -> str:
    return bitacora.resumir(evento)


@register.filter
def nombre_tipo(tipo: str) -> str:
    return bitacora.nombre_de_tipo(tipo or "")


@register.filter
def id_corto(valor) -> str:
    return str(valor or "")[:8]


@register.filter
def segundos(milisegundos) -> str:
    """Tiempo inactivo de un consumidor en palabras cortas."""
    try:
        total = int(milisegundos) // 1000
    except (TypeError, ValueError):
        return "?"
    if total < 60:
        return f"{total} s"
    if total < 3600:
        return f"{total // 60} min"
    if total < 86400:
        return f"{total // 3600} h {total % 3600 // 60} min"
    return f"{total // 86400} d"


@register.simple_tag
def elegir_usuario(nombres: dict, usuario_id):
    return (nombres or {}).get(str(usuario_id or ""))


@register.simple_tag
def secciones_panel() -> list[tuple[str, str]]:
    from django.urls import reverse

    return [
        ("Resumen", reverse("panel:inicio")),
        ("Pedidos", reverse("panel:pedidos")),
        ("Productos", reverse("panel:productos")),
        ("Categorías", reverse("panel:categorias")),
        ("Reseñas", reverse("panel:resenas")),
        ("Usuarios", reverse("panel:usuarios")),
        ("Bitácora", reverse("panel:bitacora")),
        ("Eventos", reverse("panel:eventos")),
    ]
