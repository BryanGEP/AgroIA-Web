from django.urls import path

from apps.resenas.views import MiResenaView, ResenaAdminView, ResenasAdminView, ResenasProductoView

urlpatterns = [
    path("productos/<slug:slug>/resenas/", ResenasProductoView.as_view(), name="resenas"),
    path("productos/<slug:slug>/resenas/mia/", MiResenaView.as_view(), name="resena-propia"),
    path("resenas/", ResenasAdminView.as_view(), name="resenas-admin"),
    path("resenas/<int:pk>/", ResenaAdminView.as_view(), name="resena-admin"),
]
