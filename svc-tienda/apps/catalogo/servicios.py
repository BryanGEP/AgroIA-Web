"""Lógica de negocio del catálogo."""

from django.db.models import Count, Model, QuerySet
from django.utils.text import slugify

from agroia_comun.errores import ErrorDeNegocio
from apps.catalogo.models import Categoria, Favorito, Producto


def generar_slug_unico(modelo: type[Model], nombre: str, excluir_pk: int | None = None) -> str:
    """Slug a partir del nombre; si ya existe, agrega -2, -3..."""
    base = slugify(nombre)[:160] or "sin-nombre"
    existentes = modelo.objects.filter(slug__startswith=base)
    if excluir_pk is not None:
        existentes = existentes.exclude(pk=excluir_pk)
    ocupados = set(existentes.values_list("slug", flat=True))
    slug, numero = base, 2
    while slug in ocupados:
        slug = f"{base}-{numero}"
        numero += 1
    return slug


def categorias_visibles(es_admin: bool) -> QuerySet[Categoria]:
    """El administrador ve todas; el público, solo las activas."""
    categorias = Categoria.objects.annotate(total_productos=Count("productos"))
    return categorias if es_admin else categorias.filter(activa=True)


def productos_visibles(es_admin: bool) -> QuerySet[Producto]:
    """El administrador ve todos; el público, solo activos de categorías activas."""
    productos = Producto.objects.select_related("categoria")
    if es_admin:
        return productos
    return productos.filter(activo=True, categoria__activa=True)


def desactivar_categoria(categoria: Categoria) -> None:
    """Borrado lógico: los productos la referencian y los pedidos a ellos."""
    categoria.activa = False
    categoria.save(update_fields=["activa"])


def desactivar_producto(producto: Producto) -> None:
    """Borrado lógico: los pedidos conservan la referencia al producto."""
    producto.activo = False
    producto.save(update_fields=["activo"])


# --- Favoritos (BK-58) -------------------------------------------------------------------------

# Tope por usuario: la lista de slugs que usa el gateway para pintar los corazones se pide
# completa en cada página del catálogo.
MAX_FAVORITOS = 100


def favoritos_de(usuario_id) -> QuerySet[Favorito]:
    """Los favoritos del usuario cuyo producto sigue a la venta, del más reciente al más
    viejo. Un producto desactivado no se borra de la lista: reaparece si se reactiva."""
    return Favorito.objects.filter(
        usuario_id=usuario_id, producto__activo=True, producto__categoria__activa=True
    ).select_related("producto__categoria")


def slugs_favoritos(usuario_id) -> list[str]:
    return list(favoritos_de(usuario_id).values_list("producto__slug", flat=True)[:MAX_FAVORITOS])


def agregar_favorito(usuario_id, slug: str) -> tuple[Favorito, bool]:
    """Guarda el producto como favorito. Repetirlo no falla ni duplica: devuelve
    (favorito, creado). Solo productos a la venta."""
    producto = productos_visibles(es_admin=False).filter(slug=slug).first()
    if producto is None:
        raise ErrorDeNegocio(
            "producto_no_encontrado", "No encontramos ese producto.", status_code=404
        )
    existente = Favorito.objects.filter(usuario_id=usuario_id, producto=producto).first()
    if existente is not None:
        return existente, False
    if Favorito.objects.filter(usuario_id=usuario_id).count() >= MAX_FAVORITOS:
        raise ErrorDeNegocio(
            "limite_de_favoritos",
            f"Puedes guardar hasta {MAX_FAVORITOS} favoritos. Quita alguno para agregar otro.",
            status_code=409,
        )
    return Favorito.objects.get_or_create(usuario_id=usuario_id, producto=producto)


def quitar_favorito(usuario_id, slug: str) -> None:
    """Quita un favorito propio. Lanza 404 si no estaba (también si es de otro usuario)."""
    borrados, _ = Favorito.objects.filter(usuario_id=usuario_id, producto__slug=slug).delete()
    if not borrados:
        raise ErrorDeNegocio(
            "favorito_no_encontrado", "Ese producto no está en tus favoritos.", status_code=404
        )
