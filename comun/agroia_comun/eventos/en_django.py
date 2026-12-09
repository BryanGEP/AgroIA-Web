"""Eventos desde los servicios Django: publicar después de confirmar la transacción.

    from agroia_comun.eventos.en_django import correlacion_de, publicar_al_confirmar

    with transaction.atomic():
        usuario = ...
        publicar_al_confirmar("usuario_registrado", {...}, correlacion_de(request))

- Si la transacción se revierte, no se publica nada: el evento se guarda en la tabla
  `outbox_evento` **dentro de la misma transacción** (patrón outbox, BK-68).
- Al confirmar se intenta publicar enseguida. Si Redis no responde, o el proceso muere
  antes, la respuesta al usuario no cambia y el evento no se pierde: el relevo
  (`agroia_comun.outbox.relevo`) lo publica cuando se pueda. Ver docs/eventos.md, «Outbox».

El servicio debe tener `agroia_comun.outbox` en INSTALLED_APPS.
"""

from django.conf import settings
from django.db import transaction

from agroia_comun.eventos import correlacion
from agroia_comun.eventos.sobre import ENCABEZADO_CORRELACION, correlacion_valida, crear_sobre


def correlacion_de(request) -> str:
    """La correlación de la petición: la que puso CorrelacionMiddleware o, sin él, la del
    encabezado X-Correlacion-Id si es un UUID válido (si no, una nueva)."""
    ya_puesta = getattr(request, "correlacion_id", None)
    if ya_puesta:
        return ya_puesta
    encabezados = getattr(request, "headers", None) or {}
    return correlacion_valida(encabezados.get(ENCABEZADO_CORRELACION))


def publicar_al_confirmar(tipo: str, datos: dict, correlacion_id=None) -> None:
    """Guarda el evento en el outbox, en la transacción en curso, y lo publica al confirmar.
    Sin `correlacion_id`, usa la de la petición en curso (la pone CorrelacionMiddleware);
    se toma ahora, no al confirmar."""
    # Importación tardía: comun también se usa sin Django cargado (svc-ia, sus pruebas).
    from agroia_comun.outbox.models import EventoPendiente
    from agroia_comun.outbox.relevo import publicar_ahora

    if correlacion_id is None:
        correlacion_id = correlacion.actual()
    # crear_sobre valida el tipo y los datos ya, dentro de la operación: un evento mal
    # armado es un error de código.
    sobre = crear_sobre(tipo, datos, settings.NOMBRE_SERVICIO, correlacion_id)
    EventoPendiente.guardar(sobre)
    transaction.on_commit(lambda: publicar_ahora(sobre.id))
