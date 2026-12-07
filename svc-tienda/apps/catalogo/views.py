from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import generics, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from agroia_comun.permisos import EsAdministrador, EsDuenoOAdmin, es_administrador, usuario_id
from apps.catalogo import servicios
from apps.catalogo.filters import ProductoFilter
from apps.catalogo.models import Categoria, Producto
from apps.catalogo.serializers import (
    AgregarFavoritoSerializer,
    CategoriaSerializer,
    FavoritoSerializer,
    ProductoSerializer,
)

ERRORES_ADMIN = {
    400: OpenApiResponse(description="Datos inválidos (`validacion`, con `campos`)."),
    401: OpenApiResponse(description="Sin token o token inválido."),
    403: OpenApiResponse(description="El usuario no es administrador."),
}
NO_ENCONTRADO = {404: OpenApiResponse(description="No existe o no está activo.")}
PAGINA_INEXISTENTE = {404: OpenApiResponse(description="La página pedida no existe.")}
FILTRO_INVALIDO = {400: OpenApiResponse(description="Filtro con un valor inválido (`validacion`).")}


class _SoloAdminEscribe:
    """Lectura pública; escritura solo para administradores."""

    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]
        return [EsAdministrador()]


@extend_schema_view(
    list=extend_schema(
        summary="Listar categorías",
        description="Público. Solo categorías activas; el administrador ve también las inactivas.",
        auth=[],
        responses={200: CategoriaSerializer(many=True), **PAGINA_INEXISTENTE},
    ),
    retrieve=extend_schema(
        summary="Ver una categoría", auth=[], responses={200: CategoriaSerializer, **NO_ENCONTRADO}
    ),
    create=extend_schema(
        summary="Crear categoría",
        description="Solo administrador. El slug se genera del nombre si no se envía.",
        responses={201: CategoriaSerializer, **ERRORES_ADMIN},
    ),
    partial_update=extend_schema(
        summary="Editar categoría",
        description="Solo administrador.",
        responses={200: CategoriaSerializer, **ERRORES_ADMIN, **NO_ENCONTRADO},
    ),
    destroy=extend_schema(
        summary="Desactivar categoría",
        description="Solo administrador. Borrado lógico: `activa=False`.",
        responses={204: None, **ERRORES_ADMIN, **NO_ENCONTRADO},
    ),
)
class CategoriaViewSet(_SoloAdminEscribe, viewsets.ModelViewSet):
    serializer_class = CategoriaSerializer
    lookup_field = "slug"
    filterset_fields = ["activa"]
    ordering_fields = ["nombre"]
    ordering = ["nombre"]

    def get_queryset(self):
        return servicios.categorias_visibles(es_administrador(self.request))

    def perform_create(self, serializer):
        slug = serializer.validated_data.get("slug") or servicios.generar_slug_unico(
            Categoria, serializer.validated_data["nombre"]
        )
        serializer.save(slug=slug)

    def perform_destroy(self, instance):
        servicios.desactivar_categoria(instance)


@extend_schema_view(
    list=extend_schema(
        summary="Listar productos",
        description=(
            "Público, paginado de 20 en 20 (`?page=`). Filtros: `categoria` (slug), "
            "`precio_min`, `precio_max`, `disponible` y `q` (busca en nombre y descripción). "
            "Orden con `ordering`: `precio`, `nombre`, `creado_en` (con `-` para descendente). "
            "El público solo ve productos activos de categorías activas."
        ),
        auth=[],
        responses={200: ProductoSerializer(many=True), **FILTRO_INVALIDO, **PAGINA_INEXISTENTE},
    ),
    retrieve=extend_schema(
        summary="Ver un producto por slug",
        auth=[],
        responses={200: ProductoSerializer, **NO_ENCONTRADO},
    ),
    create=extend_schema(
        summary="Crear producto",
        description=(
            "Solo administrador. Acepta JSON o `multipart/form-data` para subir la imagen "
            "(JPG, PNG o WebP, máximo 5 MB). En multipart, `ficha_tecnica` va como texto JSON."
        ),
        request={
            "application/json": ProductoSerializer,
            "multipart/form-data": ProductoSerializer,
        },
        responses={201: ProductoSerializer, **ERRORES_ADMIN},
    ),
    partial_update=extend_schema(
        summary="Editar producto",
        description="Solo administrador. `activo=true` reactiva un producto desactivado.",
        request={
            "application/json": ProductoSerializer,
            "multipart/form-data": ProductoSerializer,
        },
        responses={200: ProductoSerializer, **ERRORES_ADMIN, **NO_ENCONTRADO},
    ),
    destroy=extend_schema(
        summary="Desactivar producto",
        description="Solo administrador. Borrado lógico: `activo=False`; los pedidos lo conservan.",
        responses={204: None, **ERRORES_ADMIN, **NO_ENCONTRADO},
    ),
)
class ProductoViewSet(_SoloAdminEscribe, viewsets.ModelViewSet):
    serializer_class = ProductoSerializer
    lookup_field = "slug"
    filterset_class = ProductoFilter
    ordering_fields = ["precio", "nombre", "creado_en", "stock"]
    ordering = ["-creado_en", "-id"]

    def get_queryset(self):
        return servicios.productos_visibles(es_administrador(self.request))

    def perform_create(self, serializer):
        slug = serializer.validated_data.get("slug") or servicios.generar_slug_unico(
            Producto, serializer.validated_data["nombre"]
        )
        serializer.save(slug=slug)

    def perform_destroy(self, instance):
        servicios.desactivar_producto(instance)


# --- Favoritos (BK-58) -------------------------------------------------------------------------

ERRORES_FAVORITOS = {
    401: OpenApiResponse(description="Sin token o token inválido."),
    403: OpenApiResponse(description="El token no trae un rol válido."),
}


class _DeUsuario:
    """Favoritos: cualquier usuario autenticado con rol válido, sobre los suyos."""

    permission_classes = [IsAuthenticated, EsDuenoOAdmin]


class FavoritosView(_DeUsuario, generics.GenericAPIView):
    serializer_class = FavoritoSerializer
    filter_backends = []

    @extend_schema(
        summary="Listar mis favoritos",
        description=(
            "Los productos que el usuario guardó, del más reciente al más viejo, con el mismo "
            "formato que `/productos/`. Paginado de 20 en 20. Un producto desactivado no se "
            "muestra mientras siga desactivado."
        ),
        responses={200: ProductoSerializer(many=True), **ERRORES_FAVORITOS},
    )
    def get(self, request):
        pagina = self.paginate_queryset(servicios.favoritos_de(usuario_id(request)))
        serializer = self.get_serializer(pagina, many=True)
        return self.get_paginated_response(serializer.data)

    @extend_schema(
        summary="Agregar un favorito",
        description=(
            "Guarda un producto a la venta. Es idempotente: si ya estaba responde 200 y no "
            "lo duplica; si es nuevo, 201. Máximo 100 por usuario (`limite_de_favoritos`)."
        ),
        request=AgregarFavoritoSerializer,
        responses={
            200: ProductoSerializer,
            201: ProductoSerializer,
            400: OpenApiResponse(description="Falta el producto (`validacion`)."),
            404: OpenApiResponse(description="No existe o no está a la venta."),
            409: OpenApiResponse(description="Ya tiene 100 favoritos (`limite_de_favoritos`)."),
            **ERRORES_FAVORITOS,
        },
        examples=[
            OpenApiExample("Agregar", request_only=True, value={"producto": "urea-46"}),
        ],
    )
    def post(self, request):
        datos = AgregarFavoritoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        favorito, creado = servicios.agregar_favorito(
            usuario_id(request), datos.validated_data["producto"]
        )
        return Response(
            self.get_serializer(favorito).data,
            status=status.HTTP_201_CREATED if creado else status.HTTP_200_OK,
        )


class FavoritosSlugsView(_DeUsuario, APIView):
    @extend_schema(
        summary="Slugs de mis favoritos",
        description=(
            "Solo los slugs (hasta 100), sin paginar: el gateway los usa para marcar los "
            "corazones en el catálogo."
        ),
        responses={200: OpenApiResponse(description='`{"slugs": ["urea-46", ...]}`')},
    )
    def get(self, request):
        return Response({"slugs": servicios.slugs_favoritos(usuario_id(request))})


class FavoritoView(_DeUsuario, APIView):
    @extend_schema(
        summary="Quitar un favorito",
        description="Quita un favorito propio. 404 si no estaba o si es de otro usuario.",
        responses={
            204: None,
            404: OpenApiResponse(description="No está en sus favoritos."),
            **ERRORES_FAVORITOS,
        },
    )
    def delete(self, request, slug: str):
        servicios.quitar_favorito(usuario_id(request), slug)
        return Response(status=status.HTTP_204_NO_CONTENT)
