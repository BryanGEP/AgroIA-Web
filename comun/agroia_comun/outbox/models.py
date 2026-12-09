from django.db import models

from agroia_comun.eventos.sobre import Sobre


class EventoPendiente(models.Model):
    """Un evento de negocio guardado en la misma transacción que la operación que lo causó.

    La fila es el sobre completo (el `id` es el id del sobre, el que usan los consumidores
    para no repetir trabajo). Mientras `publicado_en` es nulo, falta publicarlo en Redis.
    """

    id = models.UUIDField(primary_key=True, editable=False)
    tipo = models.CharField(max_length=80)
    version = models.PositiveSmallIntegerField()
    fecha = models.CharField(max_length=40, help_text="Fecha del sobre, tal como viaja.")
    origen = models.CharField(max_length=40)
    correlacion_id = models.UUIDField()
    datos = models.JSONField()
    creado = models.DateTimeField(auto_now_add=True)
    publicado_en = models.DateTimeField(null=True, blank=True)
    intentos = models.PositiveIntegerField(default=0)
    ultimo_error = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "outbox_evento"
        ordering = ["creado"]
        indexes = [
            # Solo los pendientes: el relevo los busca en cada vuelta y casi siempre son pocos.
            models.Index(
                fields=["creado"],
                name="outbox_pendientes_idx",
                condition=models.Q(publicado_en__isnull=True),
            ),
            models.Index(fields=["publicado_en"], name="outbox_publicados_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.tipo} {self.id}"

    def a_sobre(self) -> Sobre:
        return Sobre(
            id=str(self.id),
            tipo=self.tipo,
            version=self.version,
            fecha=self.fecha,
            origen=self.origen,
            correlacion_id=str(self.correlacion_id),
            datos=self.datos,
        )

    @classmethod
    def guardar(cls, sobre: Sobre) -> "EventoPendiente":
        return cls.objects.create(
            id=sobre.id,
            tipo=sobre.tipo,
            version=sobre.version,
            fecha=sobre.fecha,
            origen=sobre.origen,
            correlacion_id=sobre.correlacion_id,
            datos=sobre.datos,
        )
