from drf_spectacular.utils import OpenApiExample, extend_schema_serializer
from rest_framework import serializers

from apps.resenas.models import Resena

AUTOR_PUBLICO = "Cliente verificado"


@extend_schema_serializer(
    examples=[
        OpenApiExample(
            "Reseña",
            value={
                "id": 12,
                "calificacion": 5,
                "texto": "Funcionó muy bien en mi huerta.",
                "autor": AUTOR_PUBLICO,
                "creado_en": "2026-12-07T13:20:00-06:00",
            },
            response_only=True,
        )
    ]
)
class ResenaSerializer(serializers.ModelSerializer):
    """Lo que ve el público: nunca el `usuario_id`."""

    autor = serializers.SerializerMethodField(
        help_text="Siempre «Cliente verificado»: svc-tienda no conoce nombres."
    )

    class Meta:
        model = Resena
        fields = ["id", "calificacion", "texto", "autor", "creado_en"]
        read_only_fields = fields

    def get_autor(self, resena: Resena) -> str:
        return AUTOR_PUBLICO


class ResenaPropiaSerializer(ResenaSerializer):
    """La reseña de quien la escribió: además dice si el administrador la ocultó."""

    class Meta(ResenaSerializer.Meta):
        fields = [*ResenaSerializer.Meta.fields, "visible"]
        read_only_fields = fields


class CrearResenaSerializer(serializers.Serializer):
    calificacion = serializers.IntegerField(min_value=1, max_value=5)
    texto = serializers.CharField(
        max_length=1000,
        required=False,
        allow_blank=True,
        default="",
        help_text="Opcional, hasta 1000 caracteres. Se guarda como texto: no se interpreta HTML.",
    )


class ResenaAdminSerializer(serializers.ModelSerializer):
    """Para el panel de moderación: con el producto y el `usuario_id`."""

    producto = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)

    class Meta:
        model = Resena
        fields = [
            "id",
            "producto",
            "producto_nombre",
            "usuario_id",
            "calificacion",
            "texto",
            "visible",
            "creado_en",
        ]
        read_only_fields = fields


class CambiarVisibilidadSerializer(serializers.Serializer):
    visible = serializers.BooleanField(help_text="false la oculta; true la vuelve a mostrar.")


class ResumenResenasSerializer(serializers.Serializer):
    promedio = serializers.CharField(allow_null=True, help_text="Un decimal («4.5») o null.")
    distribucion = serializers.DictField(
        child=serializers.IntegerField(), help_text="Cuántas reseñas tiene cada calificación."
    )


class EstadoPropioSerializer(serializers.Serializer):
    puede_resenar = serializers.BooleanField(
        help_text="Recibió el producto y todavía no lo ha reseñado."
    )
    resena = ResenaPropiaSerializer(allow_null=True)
