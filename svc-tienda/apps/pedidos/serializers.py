from decimal import Decimal

from drf_spectacular.utils import OpenApiExample, extend_schema_field, extend_schema_serializer
from rest_framework import serializers

from agroia_comun.permisos import es_administrador
from apps.catalogo.imagenes import ImagenField
from apps.catalogo.models import Producto
from apps.pedidos import servicios
from apps.pedidos.models import Carrito, ItemCarrito, ItemPedido, Pedido

EJEMPLO_DIRECCION = {
    "alias": "Huerta",
    "calle": "Camino a La Palma",
    "numero": "km 3",
    "colonia": "La Palma",
    "municipio": "Jiquilpan",
    "estado": "Michoacán",
    "codigo_postal": "59510",
    "referencias": "Portón verde junto a la bodega",
}


# --- Carrito ------------------------------------------------------------------


class ProductoEnCarritoSerializer(serializers.ModelSerializer):
    imagen = ImagenField(read_only=True)  # la ruta de svc-tienda, no la del almacenamiento

    class Meta:
        model = Producto
        fields = ["slug", "nombre", "precio", "unidad", "imagen", "stock"]


class ItemCarritoSerializer(serializers.ModelSerializer):
    producto = ProductoEnCarritoSerializer(read_only=True)
    importe = serializers.SerializerMethodField()

    class Meta:
        model = ItemCarrito
        fields = ["id", "producto", "cantidad", "importe"]

    @extend_schema_field(serializers.DecimalField(max_digits=10, decimal_places=2))
    def get_importe(self, item: ItemCarrito) -> str:
        return f"{item.producto.precio * item.cantidad:.2f}"


@extend_schema_serializer(
    examples=[
        OpenApiExample(
            "Carrito",
            value={
                "id": 1,
                "items": [
                    {
                        "id": 4,
                        "producto": {
                            "slug": "oxicloruro-de-cobre-50-ph-1-kg",
                            "nombre": "Oxicloruro de cobre 50% PH 1 kg",
                            "precio": "245.00",
                            "unidad": "kg",
                            "imagen": None,
                            "stock": 30,
                        },
                        "cantidad": 3,
                        "importe": "735.00",
                    }
                ],
                "subtotal": "735.00",
                "envio": "150.00",
                "total": "885.00",
                "actualizado_en": "2026-11-18T22:50:12-06:00",
            },
            response_only=True,
        )
    ]
)
class CarritoSerializer(serializers.ModelSerializer):
    """Carrito con totales estimados con los precios actuales."""

    items = ItemCarritoSerializer(many=True, read_only=True)
    subtotal = serializers.SerializerMethodField()
    envio = serializers.SerializerMethodField()
    total = serializers.SerializerMethodField()

    class Meta:
        model = Carrito
        fields = ["id", "items", "subtotal", "envio", "total", "actualizado_en"]

    def _totales(self, carrito: Carrito) -> tuple[Decimal, Decimal, Decimal]:
        if not hasattr(self, "_cache_totales"):
            self._cache_totales = servicios.totales_del_carrito(carrito)
        return self._cache_totales

    @extend_schema_field(serializers.DecimalField(max_digits=10, decimal_places=2))
    def get_subtotal(self, carrito: Carrito) -> str:
        return f"{self._totales(carrito)[0]:.2f}"

    @extend_schema_field(serializers.DecimalField(max_digits=10, decimal_places=2))
    def get_envio(self, carrito: Carrito) -> str:
        return f"{self._totales(carrito)[1]:.2f}"

    @extend_schema_field(serializers.DecimalField(max_digits=10, decimal_places=2))
    def get_total(self, carrito: Carrito) -> str:
        return f"{self._totales(carrito)[2]:.2f}"


@extend_schema_serializer(
    examples=[OpenApiExample("Agregar", value={"producto": "urea-46-25-kg", "cantidad": 2})]
)
class AgregarItemSerializer(serializers.Serializer):
    producto = serializers.SlugRelatedField(
        slug_field="slug",
        queryset=Producto.objects.select_related("categoria"),
        help_text="Slug del producto.",
    )
    cantidad = serializers.IntegerField(min_value=1)


@extend_schema_serializer(examples=[OpenApiExample("Cambiar cantidad", value={"cantidad": 3})])
class CambiarCantidadSerializer(serializers.Serializer):
    cantidad = serializers.IntegerField(min_value=1)


# --- Pedidos ------------------------------------------------------------------


class DireccionEnvioSerializer(serializers.Serializer):
    """Mismos campos que `Direccion` de svc-usuarios (sin el usuario)."""

    alias = serializers.CharField(max_length=50, required=False, allow_blank=True)
    calle = serializers.CharField(max_length=150)
    numero = serializers.CharField(max_length=20)
    colonia = serializers.CharField(max_length=100)
    municipio = serializers.CharField(max_length=100)
    estado = serializers.CharField(max_length=100)
    codigo_postal = serializers.RegexField(
        r"^\d{5}$", error_messages={"invalid": "El código postal debe tener 5 dígitos."}
    )
    referencias = serializers.CharField(max_length=255, required=False, allow_blank=True)


@extend_schema_serializer(
    examples=[
        OpenApiExample(
            "Crear pedido",
            value={"direccion_envio": EJEMPLO_DIRECCION, "metodo_pago": "tarjeta"},
            request_only=True,
        )
    ]
)
class CrearPedidoSerializer(serializers.Serializer):
    direccion_envio = DireccionEnvioSerializer()
    metodo_pago = serializers.ChoiceField(
        choices=Pedido.MetodoPago.choices, help_text="Todos los métodos son simulados."
    )


class ItemPedidoSerializer(serializers.ModelSerializer):
    producto = serializers.SlugRelatedField(slug_field="slug", read_only=True)

    class Meta:
        model = ItemPedido
        fields = ["id", "producto", "nombre_producto", "precio_unitario", "cantidad", "importe"]


@extend_schema_serializer(
    examples=[
        OpenApiExample(
            "Pedido",
            value={
                "id": 12,
                "usuario_id": "8d3f6c2a-1b4e-4f7a-9c5d-2e6f8a0b1c3d",
                "estado": "pendiente",
                "direccion_envio": EJEMPLO_DIRECCION,
                "items": [
                    {
                        "id": 13,
                        "producto": "oxicloruro-de-cobre-50-ph-1-kg",
                        "nombre_producto": "Oxicloruro de cobre 50% PH 1 kg",
                        "precio_unitario": "245.00",
                        "cantidad": 3,
                        "importe": "735.00",
                    }
                ],
                "subtotal": "735.00",
                "envio": "150.00",
                "total": "885.00",
                "metodo_pago": "tarjeta",
                "pago_simulado": True,
                "creado_en": "2026-11-18T22:50:13-06:00",
                "transiciones_permitidas": [],
            },
            response_only=True,
        ),
        OpenApiExample(
            "Pedido visto por un administrador",
            value={
                "id": 12,
                "usuario_id": "8d3f6c2a-1b4e-4f7a-9c5d-2e6f8a0b1c3d",
                "estado": "pagado",
                "direccion_envio": EJEMPLO_DIRECCION,
                "items": [],
                "subtotal": "735.00",
                "envio": "150.00",
                "total": "885.00",
                "metodo_pago": "tarjeta",
                "pago_simulado": True,
                "creado_en": "2026-11-18T22:50:13-06:00",
                "transiciones_permitidas": ["enviado", "cancelado"],
            },
            response_only=True,
        ),
    ]
)
class PedidoSerializer(serializers.ModelSerializer):
    items = ItemPedidoSerializer(many=True, read_only=True)
    pago_simulado = serializers.SerializerMethodField(
        help_text="Siempre true: ninguna entrega integra una pasarela de pago."
    )
    transiciones_permitidas = serializers.SerializerMethodField(
        help_text=(
            "Estados a los que el pedido puede pasar con PATCH /pedidos/<id>/estado/. Solo "
            "para administradores; para un cliente siempre es una lista vacía."
        )
    )

    class Meta:
        model = Pedido
        fields = [
            "id",
            "usuario_id",
            "estado",
            "direccion_envio",
            "items",
            "subtotal",
            "envio",
            "total",
            "metodo_pago",
            "pago_simulado",
            "creado_en",
            "pagado_en",
            "transiciones_permitidas",
        ]
        read_only_fields = fields

    def get_pago_simulado(self, pedido: Pedido) -> bool:
        return True

    @extend_schema_field(
        serializers.ListField(child=serializers.ChoiceField(choices=Pedido.Estado.choices))
    )
    def get_transiciones_permitidas(self, pedido: Pedido) -> list[str]:
        """Estados a los que el administrador puede pasar el pedido; vacía para clientes."""
        request = self.context.get("request")
        if request is None or not es_administrador(request):
            return []
        return servicios.transiciones_permitidas(pedido)


@extend_schema_serializer(examples=[OpenApiExample("Enviar", value={"estado": "enviado"})])
class CambiarEstadoSerializer(serializers.Serializer):
    estado = serializers.ChoiceField(choices=Pedido.Estado.choices)


# --- Resumen del panel ---------------------------------------------------------------------


class FiltroResumenSerializer(serializers.Serializer):
    umbral = serializers.IntegerField(
        required=False,
        default=5,
        min_value=0,
        max_value=1000,
        help_text="Existencias a partir de las cuales un producto tiene stock bajo (inclusive).",
    )


class _VentasSerializer(serializers.Serializer):
    total = serializers.DecimalField(max_digits=12, decimal_places=2)
    pedidos = serializers.IntegerField()


class _RespaldoSerializer(serializers.Serializer):
    pedidos_sin_pagado_en = serializers.IntegerField(
        help_text="Ventas pagadas antes de que existiera pagado_en: cuentan por creado_en."
    )
    primer_pagado_en = serializers.DateField(allow_null=True)


class _VentasResumenSerializer(serializers.Serializer):
    hoy = _VentasSerializer()
    ultimos_7_dias = _VentasSerializer()
    mes = _VentasSerializer()
    respaldo = _RespaldoSerializer()


class _ProductoStockSerializer(serializers.Serializer):
    slug = serializers.SlugField()
    nombre = serializers.CharField()
    stock = serializers.IntegerField()


class _ListaStockSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    productos = _ProductoStockSerializer(many=True, help_text="Hasta 10, de menor a mayor stock.")


class _StockSerializer(serializers.Serializer):
    umbral = serializers.IntegerField()
    bajo = _ListaStockSerializer()
    agotados = _ListaStockSerializer()


class _PedidosResumenSerializer(serializers.Serializer):
    pendientes = serializers.IntegerField()
    por_enviar = serializers.IntegerField(help_text="Pagados que falta enviar.")


class _UltimoPedidoSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    estado = serializers.CharField()
    total = serializers.DecimalField(max_digits=10, decimal_places=2)
    creado_en = serializers.DateTimeField()
    usuario_id = serializers.UUIDField()


class ResumenSerializer(serializers.Serializer):
    fecha = serializers.DateField(help_text="Hoy en America/Mexico_City.")
    pedidos = _PedidosResumenSerializer()
    ventas = _VentasResumenSerializer()
    stock = _StockSerializer()
    ultimos_pedidos = _UltimoPedidoSerializer(many=True)
