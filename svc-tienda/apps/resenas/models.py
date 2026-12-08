from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.catalogo.models import Producto


class Resena(models.Model):
    """La opinión de un cliente sobre un producto que ya recibió (BK-57)."""

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="resenas")
    # usuario_id es el id (UUID) de svc-usuarios, sin ForeignKey: vive en otra base. svc-tienda
    # no conoce nombres: la reseña se muestra como «Cliente verificado».
    usuario_id = models.UUIDField(db_index=True)
    calificacion = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    texto = models.TextField(blank=True, max_length=1000)
    # El administrador la oculta (moderación); no se borra, para poder volver a mostrarla.
    visible = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado_en", "-id"]
        verbose_name = "reseña"
        verbose_name_plural = "reseñas"
        constraints = [
            models.UniqueConstraint(
                fields=["usuario_id", "producto"], name="resena_unica_por_usuario_y_producto"
            ),
            models.CheckConstraint(
                condition=models.Q(calificacion__gte=1, calificacion__lte=5),
                name="resena_calificacion_de_1_a_5",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.producto_id}: {self.calificacion}/5"
