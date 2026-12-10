from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.catalogo.views import (
    CategoriaViewSet,
    FavoritosSlugsView,
    FavoritosView,
    FavoritoView,
    ProductoViewSet,
)

router = DefaultRouter()
router.register("categorias", CategoriaViewSet, basename="categoria")
router.register("productos", ProductoViewSet, basename="producto")

urlpatterns = [
    path("favoritos/", FavoritosView.as_view(), name="favoritos"),
    path("favoritos/slugs/", FavoritosSlugsView.as_view(), name="favoritos-slugs"),
    path("favoritos/<slug:slug>/", FavoritoView.as_view(), name="favorito"),
    *router.urls,
]
