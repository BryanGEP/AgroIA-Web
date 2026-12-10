"""Relevo del outbox como proceso propio (BK-68):

    docker compose up svc-tienda-eventos      (comando: python manage.py publicar_outbox)

Publica en Redis los eventos que quedaron guardados en la tabla `outbox_evento`, hasta
recibir SIGTERM. `--una-vez` hace una sola vuelta y termina (útil para pruebas y para
vaciar a mano). svc-usuarios no lo usa: su relevo corre dentro de `consumir_eventos`.
"""

import signal
import threading

from django.core.management.base import BaseCommand

from agroia_comun.outbox import relevo


class Command(BaseCommand):
    help = "Publica en Redis los eventos pendientes del outbox."

    def add_arguments(self, parser):
        parser.add_argument("--una-vez", action="store_true", help="Una sola vuelta y termina.")

    def handle(self, *args, **options):
        if options["una_vez"]:
            resultado = relevo.publicar_pendientes()
            self.stdout.write(f"Publicados: {resultado.publicados}.")
            return
        detener = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: detener.set())
        signal.signal(signal.SIGINT, lambda *_: detener.set())
        relevo.correr(detener)
