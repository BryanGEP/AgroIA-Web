"""Rutas del servicio: /salud/, /api/docs/ y /api/v1/."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.catalogo.imagenes import imagen_de_producto
from config.views import salud

urlpatterns = [
    path("salud/", salud, name="salud"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("api/v1/", include("apps.catalogo.urls")),
    path("api/v1/", include("apps.pedidos.urls")),
    path("api/v1/", include("apps.resenas.urls")),
    path("admin/", admin.site.urls),
]

# Fotos de productos, con cualquier DEBUG y desde el disco o Cloud Storage (el gateway las
# reenvía en /media/tienda/). Ver apps/catalogo/imagenes.py.
urlpatterns += [path("media/<path:ruta>", imagen_de_producto, name="imagen-producto")]
