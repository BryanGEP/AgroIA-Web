from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.bitacora import views
from apps.bitacora.views import BitacoraViewSet, EstadoEventosView

router = DefaultRouter()
router.register("bitacora", BitacoraViewSet, basename="bitacora")

urlpatterns = [
    path("eventos/estado/", EstadoEventosView.as_view(), name="estado-eventos"),
    path("eventos/reprocesar/", views.eventos_reprocesar, name="eventos_reprocesar"),
    path("eventos/descartar/", views.eventos_descartar, name="eventos_descartar"),
    *router.urls,
]
