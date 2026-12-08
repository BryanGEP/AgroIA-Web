import django_filters

from apps.resenas.models import Resena


class ResenaFilter(django_filters.FilterSet):
    producto = django_filters.CharFilter(
        field_name="producto__slug", help_text="Slug del producto."
    )
    visible = django_filters.BooleanFilter(help_text="false: solo las ocultas.")

    class Meta:
        model = Resena
        fields = ["producto", "visible"]
