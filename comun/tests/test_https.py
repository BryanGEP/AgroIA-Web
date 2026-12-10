"""Ajustes de HTTPS para Cloud Run (BK-06): apagados por defecto, se encienden por variables."""

import pytest
from django.core.exceptions import ImproperlyConfigured

from agroia_comun.configuracion import configurar_https


def test_con_debug_las_cookies_viajan_por_http_y_todo_lo_demas_esta_apagado():
    ajustes = configurar_https(True, {})

    assert ajustes["SESSION_COOKIE_SECURE"] is False
    assert ajustes["CSRF_COOKIE_SECURE"] is False
    assert ajustes["SECURE_SSL_REDIRECT"] is False
    assert ajustes["SECURE_HSTS_SECONDS"] == 0
    assert "SECURE_PROXY_SSL_HEADER" not in ajustes


def test_sin_debug_las_cookies_son_seguras_aunque_no_haya_variables():
    ajustes = configurar_https(False, {})

    assert ajustes["SESSION_COOKIE_SECURE"] is True
    assert ajustes["CSRF_COOKIE_SECURE"] is True
    # La demo local con DEBUG=False sigue funcionando por http://localhost.
    assert ajustes["SECURE_SSL_REDIRECT"] is False
    assert ajustes["SECURE_HSTS_SECONDS"] == 0


def test_configuracion_de_produccion_en_cloud_run():
    ajustes = configurar_https(
        False,
        {
            "DJANGO_PROXY_SSL": "True",
            "DJANGO_SSL_REDIRECT": "True",
            "DJANGO_HSTS_SEGUNDOS": "31536000",
            "DJANGO_HSTS_SUBDOMINIOS": "True",
        },
    )

    assert ajustes["SECURE_PROXY_SSL_HEADER"] == ("HTTP_X_FORWARDED_PROTO", "https")
    assert ajustes["SECURE_SSL_REDIRECT"] is True
    assert ajustes["SECURE_HSTS_SECONDS"] == 31536000
    assert ajustes["SECURE_HSTS_INCLUDE_SUBDOMAINS"] is True
    assert ajustes["SECURE_HSTS_PRELOAD"] is False


def test_la_salud_queda_fuera_de_la_redireccion():
    assert configurar_https(False, {})["SECURE_REDIRECT_EXEMPT"] == [r"^salud/$"]


def test_subdominios_y_preload_no_hacen_nada_sin_hsts():
    ajustes = configurar_https(
        False, {"DJANGO_HSTS_SUBDOMINIOS": "True", "DJANGO_HSTS_PRELOAD": "True"}
    )

    assert ajustes["SECURE_HSTS_INCLUDE_SUBDOMAINS"] is False
    assert ajustes["SECURE_HSTS_PRELOAD"] is False


@pytest.mark.parametrize("valor", ["mucho", "-1"])
def test_hsts_invalido_no_arranca(valor):
    with pytest.raises(ImproperlyConfigured):
        configurar_https(False, {"DJANGO_HSTS_SEGUNDOS": valor})
