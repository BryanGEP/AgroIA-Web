from django.contrib import admin

from apps.resenas.models import Resena


@admin.register(Resena)
class ResenaAdmin(admin.ModelAdmin):
    list_display = ["producto", "calificacion", "visible", "creado_en"]
    list_filter = ["visible", "calificacion"]
    search_fields = ["producto__nombre", "texto"]
    readonly_fields = ["creado_en"]
