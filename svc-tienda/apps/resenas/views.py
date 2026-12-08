from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from agroia_comun.permisos import EsAdministrador, EsDuenoOAdmin, usuario_id
from apps.resenas import servicios
from apps.resenas.filters import ResenaFilter
from apps.resenas.models import Resena
from apps.resenas.serializers import (
    CambiarVisibilidadSerializer,
    CrearResenaSerializer,
    EstadoPropioSerializer,
    ResenaAdminSerializer,
    ResenaPropiaSerializer,
    ResenaSerializer,
)

ERRORES_AUTENTICADO = {
    401: OpenApiResponse(description="Sin token o token inválido."),
    403: OpenApiResponse(description="El token no trae un rol válido."),
}
ERRORES_ADMIN = {
    401: OpenApiResponse(description="Sin token o token inválido."),
    403: OpenApiResponse(description="El usuario no es administrador."),
}
PRODUCTO_NO_ENCONTRADO = {404: OpenApiResponse(description="No existe o no está a la venta.")}


class ResenasProductoView(generics.GenericAPIView):
    """Las reseñas de un producto: lectura pública, escribir solo quien lo recibió."""

    serializer_class = ResenaSerializer
    filter_backends = []

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated(), EsDuenoOAdmin()]

    @extend_schema(
        summary="Listar las reseñas de un producto",
        description=(
            "Público, paginado de 20 en 20, de la más reciente a la más vieja. Solo las "
            "visibles. Además de `count`, `next`, `previous` y `results`, trae `promedio` "
            "(un decimal, o `null` sin reseñas) y `distribucion` (cuántas hay de cada "
            "calificación). Nunca trae el usuario: el autor es «Cliente verificado»."
        ),
        auth=[],
        responses={200: ResenaSerializer(many=True), **PRODUCTO_NO_ENCONTRADO},
    )
    def get(self, request, slug: str):
        producto = servicios.producto_a_la_venta(slug)
        pagina = self.paginate_queryset(servicios.visibles_de(producto))
        respuesta = self.get_paginated_response(self.get_serializer(pagina, many=True).data)
        respuesta.data.update(servicios.resumen_de(producto))
        return respuesta

    @extend_schema(
        summary="Reseñar un producto",
        description=(
            "Calificación de 1 a 5 y un texto opcional (hasta 1000 caracteres, se guarda como "
            "texto). Solo si el usuario tiene un pedido **entregado** con ese producto "
            "(403 `sin_compra_entregada`) y una sola vez por producto (409 `resena_existente`)."
        ),
        request=CrearResenaSerializer,
        responses={
            201: ResenaPropiaSerializer,
            400: OpenApiResponse(description="Datos inválidos (`validacion`, con `campos`)."),
            403: OpenApiResponse(description="No recibió el producto o no tiene un rol válido."),
            409: OpenApiResponse(description="Ya reseñó este producto (`resena_existente`)."),
            401: ERRORES_AUTENTICADO[401],
            **PRODUCTO_NO_ENCONTRADO,
        },
        examples=[
            OpenApiExample(
                "Reseñar",
                request_only=True,
                value={"calificacion": 5, "texto": "Funcionó muy bien en mi huerta."},
            )
        ],
    )
    def post(self, request, slug: str):
        datos = CrearResenaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        resena = servicios.crear_resena(usuario_id(request), slug, **datos.validated_data)
        return Response(ResenaPropiaSerializer(resena).data, status=status.HTTP_201_CREATED)


class MiResenaView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated, EsDuenoOAdmin]
    serializer_class = EstadoPropioSerializer
    filter_backends = []

    @extend_schema(
        summary="Mi reseña de un producto",
        description=(
            "Si el usuario ya reseñó el producto (aunque el administrador la haya ocultado, "
            "con `visible`) y si todavía puede hacerlo. La pantalla lo usa para mostrar el "
            "formulario solo a quien puede reseñar."
        ),
        responses={200: EstadoPropioSerializer, **ERRORES_AUTENTICADO, **PRODUCTO_NO_ENCONTRADO},
    )
    def get(self, request, slug: str):
        producto = servicios.producto_a_la_venta(slug)
        resena = servicios.propia_de(usuario_id(request), producto)
        puede = resena is None and servicios.recibio_el_producto(usuario_id(request), producto)
        return Response(
            {
                "puede_resenar": puede,
                "resena": ResenaPropiaSerializer(resena).data if resena else None,
            }
        )


class ResenasAdminView(generics.ListAPIView):
    permission_classes = [IsAuthenticated, EsAdministrador]
    serializer_class = ResenaAdminSerializer
    queryset = Resena.objects.select_related("producto")
    filterset_class = ResenaFilter
    ordering_fields = ["creado_en", "calificacion"]
    ordering = ["-creado_en", "-id"]

    @extend_schema(
        summary="Listar todas las reseñas (moderación)",
        description=(
            "Solo administrador. Incluye las ocultas, con el producto y el `usuario_id`. "
            "Filtros: `producto` (slug) y `visible`. Paginado de 20 en 20."
        ),
        responses={200: ResenaAdminSerializer(many=True), **ERRORES_ADMIN},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class ResenaAdminView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated, EsAdministrador]
    serializer_class = ResenaAdminSerializer
    queryset = Resena.objects.select_related("producto")
    filter_backends = []

    @extend_schema(
        summary="Ocultar o mostrar una reseña",
        description=(
            'Solo administrador. `{"visible": false}` la oculta (deja de salir en el producto '
            "y en el promedio); `true` la vuelve a mostrar. No se borra."
        ),
        request=CambiarVisibilidadSerializer,
        responses={
            200: ResenaAdminSerializer,
            400: OpenApiResponse(description="Falta `visible` (`validacion`)."),
            404: OpenApiResponse(description="No existe."),
            **ERRORES_ADMIN,
        },
    )
    def patch(self, request, pk: int):
        datos = CambiarVisibilidadSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        resena = servicios.cambiar_visibilidad(self.get_object(), datos.validated_data["visible"])
        return Response(ResenaAdminSerializer(resena).data)
