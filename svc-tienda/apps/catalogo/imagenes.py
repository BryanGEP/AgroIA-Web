"""Fotos de productos desde el almacenamiento (disco o Cloud Storage), con cualquier DEBUG.

El bucket de Cloud Storage es privado: svc-tienda lee el archivo con default_storage y lo sirve
en /media/productos/<archivo>, y el gateway lo reenvía en /media/tienda/ (el navegador solo
habla con web y la CSP `img-src 'self'` sigue igual). La API devuelve esa ruta, nunca la URL
del bucket: storage.url() con Cloud Storage pediría firmar URLs con una llave.
"""

import mimetypes
import re

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from django.views.decorators.http import require_GET
from rest_framework import serializers

RUTA = re.compile(r"^productos/[\w\-.]+$")


@require_GET
def imagen_de_producto(request, ruta: str):
    if not RUTA.match(ruta) or ".." in ruta:
        raise Http404
    tipo = mimetypes.guess_type(ruta)[0] or ""
    if not tipo.startswith("image/") or not default_storage.exists(ruta):
        raise Http404
    respuesta = FileResponse(default_storage.open(ruta, "rb"), content_type=tipo)
    respuesta["Cache-Control"] = "public, max-age=3600"
    respuesta["X-Content-Type-Options"] = "nosniff"
    return respuesta


class ImagenField(serializers.ImageField):
    """Como ImageField, pero la URL es la ruta de svc-tienda (/media/<nombre>), no la del
    almacenamiento: funciona igual con el disco y con Cloud Storage."""

    def to_representation(self, valor):
        if not valor:
            return None
        url = "/" + settings.MEDIA_URL.strip("/") + "/" + valor.name
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url
