from django.apps import AppConfig


class OutboxConfig(AppConfig):
    name = "agroia_comun.outbox"
    label = "outbox"
    verbose_name = "Outbox de eventos"
    default_auto_field = "django.db.models.BigAutoField"
