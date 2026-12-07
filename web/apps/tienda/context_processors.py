"""`favoritos` en todas las plantillas: los slugs que el usuario guardó, para marcar el
corazón de cada tarjeta (BK-58).

Es perezoso: solo consulta svc-tienda (una vez por sesión) cuando una página dibuja un
corazón, no en cada página.
"""

from apps.tienda.servicios import favoritos_en_sesion


class Favoritos:
    def __init__(self, request):
        self._request = request
        self._slugs = None

    def __contains__(self, slug) -> bool:
        if self._slugs is None:
            self._slugs = favoritos_en_sesion(self._request)
        return slug in self._slugs


def favoritos(request) -> dict:
    sesion = getattr(request, "session", None)
    if sesion is None or not sesion.get("access"):
        return {"favoritos": frozenset()}
    return {"favoritos": Favoritos(request)}
