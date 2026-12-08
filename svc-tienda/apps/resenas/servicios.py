"""Lógica de negocio de las reseñas (BK-57)."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, QuerySet

from agroia_comun.errores import ErrorDeNegocio
from apps.catalogo.models import Producto
from apps.catalogo.servicios import productos_visibles
from apps.pedidos.models import Pedido
from apps.resenas.models import Resena


def producto_a_la_venta(slug: str) -> Producto:
    producto = productos_visibles(es_admin=False).filter(slug=slug).first()
    if producto is None:
        raise ErrorDeNegocio(
            "producto_no_encontrado", "No encontramos ese producto.", status_code=404
        )
    return producto


def recibio_el_producto(usuario_id, producto: Producto) -> bool:
    """Tiene al menos un pedido entregado con ese producto."""
    return Pedido.objects.filter(
        usuario_id=usuario_id, estado=Pedido.Estado.ENTREGADO, items__producto=producto
    ).exists()


def visibles_de(producto: Producto) -> QuerySet[Resena]:
    return Resena.objects.filter(producto=producto, visible=True)


def resumen_de(producto: Producto) -> dict:
    """Promedio (un decimal, o None sin reseñas) y cuántas hay de cada calificación.
    Solo cuentan las visibles."""
    visibles = visibles_de(producto)
    promedio = visibles.aggregate(promedio=Avg("calificacion"))["promedio"]
    por_calificacion = dict(
        visibles.values_list("calificacion").annotate(total=Count("id")).order_by()
    )
    return {
        "promedio": (
            str(Decimal(str(promedio)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
            if promedio is not None
            else None
        ),
        "distribucion": {str(n): por_calificacion.get(n, 0) for n in range(5, 0, -1)},
    }


def propia_de(usuario_id, producto: Producto) -> Resena | None:
    return Resena.objects.filter(usuario_id=usuario_id, producto=producto).first()


def crear_resena(usuario_id, slug: str, calificacion: int, texto: str) -> Resena:
    """Una reseña por cliente y producto, y solo si recibió el producto (pedido entregado).

    403 `sin_compra_entregada` si no lo ha recibido; 409 `resena_existente` si ya reseñó."""
    producto = producto_a_la_venta(slug)
    if not recibio_el_producto(usuario_id, producto):
        raise ErrorDeNegocio(
            "sin_compra_entregada",
            "Solo puedes reseñar un producto después de recibirlo (pedido entregado).",
            status_code=403,
        )
    ya_reseno = ErrorDeNegocio("resena_existente", "Ya reseñaste este producto.", status_code=409)
    if propia_de(usuario_id, producto) is not None:
        raise ya_reseno
    try:
        with transaction.atomic():
            return Resena.objects.create(
                producto=producto,
                usuario_id=usuario_id,
                calificacion=calificacion,
                texto=texto.strip(),
            )
    except IntegrityError as error:  # dos envíos a la vez: gana el primero
        raise ya_reseno from error


def cambiar_visibilidad(resena: Resena, visible: bool) -> Resena:
    resena.visible = visible
    resena.save(update_fields=["visible"])
    return resena
