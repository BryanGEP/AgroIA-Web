"""Relevo del outbox: publica en Redis los eventos que quedaron guardados (BK-68).

Dos caminos usan la misma función y no se estorban:

- `publicar_ahora(id)`: lo llama `publicar_al_confirmar` después del commit. Es el camino
  rápido, casi siempre el único que hace falta.
- `publicar_pendientes()`: lo llama el relevo en un ciclo. Recoge lo que el camino rápido
  no pudo publicar (Redis caído, proceso muerto entre el commit y el XADD).

Cada fila se toma con `SELECT … FOR UPDATE SKIP LOCKED`: dos procesos (varias réplicas del
relevo, o el relevo y el camino rápido) nunca publican la misma fila al mismo tiempo.

Garantía: **al menos una vez**. Si el XADD sale bien y el proceso muere antes de marcar la
fila, se publica otra vez con el mismo id de sobre; los consumidores ya descartan los
duplicados por ese id (`evento_duplicado`).
"""

import logging
import threading
import time
from datetime import timedelta
from typing import NamedTuple

import redis
from django.db import close_old_connections, connection, transaction
from django.utils import timezone

from agroia_comun.eventos.catalogo import ErrorEvento
from agroia_comun.eventos.productor import publicar_sobre
from agroia_comun.eventos.registro import motivo_de, registrar
from agroia_comun.outbox.models import EventoPendiente

LOTE = 100
INTERVALO = 2.0
ESPERA_MAXIMA = 30.0
# Las filas ya publicadas se borran pasado este tiempo (llevan los datos del evento).
RETENCION_PUBLICADOS = timedelta(hours=24)
CADA_CUANTO_LIMPIAR = 3600.0

SUCESO_FALLO = "outbox_publicacion_fallida"


class Resultado(NamedTuple):
    publicados: int
    redis_caido: bool


def _publicar_filas(filas, cliente) -> Resultado:
    """Publica las filas en orden. Si Redis no responde, anota el intento y se detiene: el
    resto va a fallar igual y se reintenta en la siguiente vuelta."""
    publicados = 0
    for fila in filas:
        fila.intentos += 1
        try:
            sobre = publicar_sobre(fila.a_sobre(), cliente=cliente, suceso_fallo=SUCESO_FALLO)
        except ErrorEvento as error:
            # Un tipo que este servicio no conoce: reintentar no lo arregla, pero no debe
            # detener a los demás.
            fila.ultimo_error = motivo_de(error)
            fila.save(update_fields=["intentos", "ultimo_error"])
            registrar(
                "outbox_evento_invalido",
                logging.ERROR,
                evento_id=str(fila.id),
                tipo=fila.tipo,
                motivo=fila.ultimo_error,
            )
            continue
        if sobre is None:
            fila.ultimo_error = "Redis no respondió."
            fila.save(update_fields=["intentos", "ultimo_error"])
            return Resultado(publicados, True)
        fila.publicado_en = timezone.now()
        fila.ultimo_error = ""
        fila.save(update_fields=["intentos", "ultimo_error", "publicado_en"])
        publicados += 1
    return Resultado(publicados, False)


def _pendientes():
    return EventoPendiente.objects.filter(publicado_en__isnull=True)


def publicar_ahora(evento_id, cliente: redis.Redis | None = None) -> Resultado:
    """Publica un evento recién confirmado. Nunca lanza: si algo falla (la base, Redis), la
    fila sigue pendiente y la recoge el relevo."""
    try:
        with transaction.atomic():
            filas = list(_pendientes().select_for_update(skip_locked=True).filter(pk=evento_id))
            return _publicar_filas(filas, cliente)
    except Exception as error:  # el commit de negocio ya ocurrió: nunca debe romper la respuesta
        registrar(
            "outbox_publicacion_inmediata_fallida",
            logging.ERROR,
            evento_id=str(evento_id),
            motivo=motivo_de(error),
        )
        return Resultado(0, False)


def publicar_pendientes(lote: int = LOTE, cliente: redis.Redis | None = None) -> Resultado:
    """Una vuelta del relevo: publica hasta `lote` eventos pendientes, los más viejos primero."""
    with transaction.atomic():
        filas = list(_pendientes().select_for_update(skip_locked=True).order_by("creado")[:lote])
        return _publicar_filas(filas, cliente)


def limpiar_publicados(retencion: timedelta = RETENCION_PUBLICADOS) -> int:
    limite = timezone.now() - retencion
    borrados, _ = EventoPendiente.objects.filter(publicado_en__lt=limite).delete()
    return borrados


def correr(
    detener: threading.Event,
    *,
    intervalo: float = INTERVALO,
    lote: int = LOTE,
    cliente: redis.Redis | None = None,
) -> None:
    """Ciclo del relevo hasta que `detener` se active. Si Redis o la base fallan, espera
    cada vez más (hasta 30 s) y sigue; no termina nunca por un error."""
    fallos = 0
    ultima_limpieza = time.monotonic() - CADA_CUANTO_LIMPIAR
    registrar("outbox_relevo_iniciado", intervalo=intervalo, lote=lote)
    try:
        while not detener.is_set():
            try:
                close_old_connections()
                resultado = publicar_pendientes(lote, cliente)
                if resultado.redis_caido:
                    fallos += 1
                    espera = min(ESPERA_MAXIMA, 2.0**fallos)
                else:
                    fallos = 0
                    # Lote lleno: probablemente hay más, sin esperar.
                    espera = 0.0 if resultado.publicados >= lote else intervalo
                if time.monotonic() - ultima_limpieza >= CADA_CUANTO_LIMPIAR:
                    borrados = limpiar_publicados()
                    ultima_limpieza = time.monotonic()
                    if borrados:
                        registrar("outbox_limpiado", borrados=borrados)
            except Exception as error:
                fallos += 1
                espera = min(ESPERA_MAXIMA, 2.0**fallos)
                registrar(
                    "outbox_relevo_error",
                    logging.ERROR,
                    motivo=motivo_de(error),
                    reintento_en_segundos=espera,
                )
            detener.wait(espera)
    finally:
        registrar("outbox_relevo_detenido")
        connection.close()
