from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="EventoPendiente",
            fields=[
                ("id", models.UUIDField(editable=False, primary_key=True, serialize=False)),
                ("tipo", models.CharField(max_length=80)),
                ("version", models.PositiveSmallIntegerField()),
                (
                    "fecha",
                    models.CharField(help_text="Fecha del sobre, tal como viaja.", max_length=40),
                ),
                ("origen", models.CharField(max_length=40)),
                ("correlacion_id", models.UUIDField()),
                ("datos", models.JSONField()),
                ("creado", models.DateTimeField(auto_now_add=True)),
                ("publicado_en", models.DateTimeField(blank=True, null=True)),
                ("intentos", models.PositiveIntegerField(default=0)),
                ("ultimo_error", models.CharField(blank=True, max_length=300)),
            ],
            options={
                "db_table": "outbox_evento",
                "ordering": ["creado"],
                "indexes": [
                    models.Index(
                        condition=models.Q(("publicado_en__isnull", True)),
                        fields=["creado"],
                        name="outbox_pendientes_idx",
                    ),
                    models.Index(fields=["publicado_en"], name="outbox_publicados_idx"),
                ],
            },
        ),
    ]
