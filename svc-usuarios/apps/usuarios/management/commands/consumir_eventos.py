"""Consumidor de correos de svc-usuarios. Corre en su propio contenedor:

    docker compose up svc-usuarios-eventos      (comando: python manage.py consumir_eventos)

Consume `correo_solicitado` con el grupo svc-usuarios hasta recibir SIGTERM. Reintentos,
fallidos y apagado limpio: agroia_comun.eventos.

El mismo proceso lleva el relevo del outbox (BK-68), en un hilo: publica en Redis los
eventos de svc-usuarios que quedaron guardados en su base (Redis caído, proceso muerto
entre el commit y el XADD). Ver agroia_comun.outbox.relevo.
"""

import threading

from django.core.management.base import BaseCommand

from agroia_comun.eventos import Consumidor
from agroia_comun.outbox import relevo
from apps.usuarios.eventos import GRUPO, MANEJADORES


class Command(BaseCommand):
    help = "Envía los correos que piden los eventos correo_solicitado y publica el outbox."

    def handle(self, *args, **options):
        detener = threading.Event()
        hilo = threading.Thread(target=relevo.correr, args=(detener,), name="outbox", daemon=True)
        hilo.start()
        try:
            # Consumidor.correr atiende SIGTERM y SIGINT (hilo principal) y vuelve al terminar.
            Consumidor(GRUPO, MANEJADORES).correr()
        finally:
            detener.set()
            hilo.join(timeout=10)
