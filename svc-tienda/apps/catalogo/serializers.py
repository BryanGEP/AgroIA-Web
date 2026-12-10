import json

from django.db import models
from drf_spectacular.utils import OpenApiExample, extend_schema_serializer
from rest_framework import serializers

from apps.catalogo.imagenes import ImagenField
from apps.catalogo.models import Categoria, Producto


@extend_schema_serializer(
    examples=[
        OpenApiExample(
            "Categoría",
            value={
                "nombre": "Fungicidas",
                "descripcion": "Control de antracnosis, roña y otras enfermedades.",
            },
            request_only=True,
        ),
        OpenApiExample(
            "Categoría guardada",
            value={
                "id": 1,
                "nombre": "Fungicidas",
                "slug": "fungicidas",
                "descripcion": "Control de antracnosis, roña y otras enfermedades.",
                "activa": True,
            },
            response_only=True,
        ),
    ]
)
class CategoriaSerializer(serializers.ModelSerializer):
    slug = serializers.SlugField(
        max_length=120, required=False, help_text="Se genera a partir del nombre si no se envía."
    )
    productos = serializers.SerializerMethodField(
        help_text="Cuántos productos tiene (activos e inactivos)."
    )

    class Meta:
        model = Categoria
        fields = ["id", "nombre", "slug", "descripcion", "activa", "productos"]
        read_only_fields = ["id", "productos"]

    def get_productos(self, categoria: Categoria) -> int:
        anotado = getattr(categoria, "total_productos", None)
        return anotado if anotado is not None else categoria.productos.count()

    def validate_slug(self, valor: str) -> str:
        repetidos = Categoria.objects.filter(slug=valor)
        if self.instance is not None:
            repetidos = repetidos.exclude(pk=self.instance.pk)
        if repetidos.exists():
            raise serializers.ValidationError("Ya existe una categoría con este slug.")
        return valor


@extend_schema_serializer(
    examples=[
        OpenApiExample(
            "Producto",
            value={
                "nombre": "Oxicloruro de cobre 50% PH",
                "categoria": "fungicidas",
                "descripcion": "Fungicida preventivo de contacto para antracnosis y roña.",
                "precio": "245.50",
                "stock": 30,
                "unidad": "kg",
                "ficha_tecnica": {
                    "ingrediente_activo": "Oxicloruro de cobre 50%",
                    "dosis": "2 a 3 kg/ha",
                    "presentacion": "Bolsa de 1 kg",
                },
            },
            request_only=True,
        ),
        OpenApiExample(
            "Producto guardado",
            value={
                "id": 1,
                "nombre": "Oxicloruro de cobre 50% PH 1 kg",
                "slug": "oxicloruro-de-cobre-50-ph-1-kg",
                "categoria": "fungicidas",
                "descripcion": "Fungicida preventivo de contacto para antracnosis y roña.",
                "precio": "245.00",
                "stock": 30,
                "unidad": "kg",
                "imagen": None,
                "ficha_tecnica": {
                    "ingrediente_activo": "Oxicloruro de cobre 50%",
                    "presentacion": "Bolsa de 1 kg",
                },
                "activo": True,
                "disponible": True,
                "creado_en": "2026-10-22T16:08:35-06:00",
            },
            response_only=True,
        ),
    ]
)
class ProductoSerializer(serializers.ModelSerializer):
    serializer_field_mapping = {
        **serializers.ModelSerializer.serializer_field_mapping,
        models.ImageField: ImagenField,
    }
    categoria = serializers.SlugRelatedField(
        slug_field="slug", queryset=Categoria.objects.all(), help_text="Slug de la categoría."
    )
    slug = serializers.SlugField(
        max_length=170, required=False, help_text="Se genera a partir del nombre si no se envía."
    )
    disponible = serializers.SerializerMethodField(help_text="Hay stock (stock > 0).")

    class Meta:
        model = Producto
        fields = [
            "id",
            "nombre",
            "slug",
            "categoria",
            "descripcion",
            "precio",
            "stock",
            "unidad",
            "imagen",
            "ficha_tecnica",
            "activo",
            "disponible",
            "creado_en",
        ]
        read_only_fields = ["id", "creado_en"]

    def get_disponible(self, producto: Producto) -> bool:
        return producto.stock > 0

    def validate_slug(self, valor: str) -> str:
        repetidos = Producto.objects.filter(slug=valor)
        if self.instance is not None:
            repetidos = repetidos.exclude(pk=self.instance.pk)
        if repetidos.exists():
            raise serializers.ValidationError("Ya existe un producto con este slug.")
        return valor

    def validate_ficha_tecnica(self, valor):
        # Con multipart (al subir imagen) la ficha llega como texto JSON.
        if isinstance(valor, str):
            try:
                valor = json.loads(valor)
            except json.JSONDecodeError as error:
                raise serializers.ValidationError("La ficha técnica no es JSON válido.") from error
        if not isinstance(valor, dict):
            raise serializers.ValidationError("La ficha técnica debe ser un objeto JSON.")
        return valor


class AgregarFavoritoSerializer(serializers.Serializer):
    producto = serializers.SlugField(max_length=170, help_text="Slug del producto.")


class FavoritoSerializer(serializers.Serializer):
    """Un favorito se muestra como el producto que guarda (el mismo JSON que /productos/)."""

    def to_representation(self, favorito):
        return ProductoSerializer(favorito.producto, context=self.context).data
