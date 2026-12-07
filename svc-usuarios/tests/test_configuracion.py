"""El servicio no arranca con una configuración insegura (revisión de seguridad, Entrega 3)."""

from django.conf import settings

from agroia_comun.configuracion import SECRET_KEY_DE_EJEMPLO
from agroia_comun.pruebas import cargar_configuracion, leer_ajustes

CLAVE_FUERTE = "x7Kp2-Qm9vL4_tR8sW1zN6bY3cF5hJ0dG-aE7uI2oP9lK4mB8nV1"


def test_sin_debug_no_arranca_con_la_clave_de_env_example():
    resultado = cargar_configuracion(
        settings.BASE_DIR, DJANGO_DEBUG="False", DJANGO_SECRET_KEY=SECRET_KEY_DE_EJEMPLO
    )

    assert resultado.returncode != 0
    assert "ImproperlyConfigured" in resultado.stderr
    assert "es la de .env.example" in resultado.stderr


def test_sin_debug_arranca_con_una_clave_fuerte():
    resultado = cargar_configuracion(
        settings.BASE_DIR, DJANGO_DEBUG="False", DJANGO_SECRET_KEY=CLAVE_FUERTE
    )

    assert resultado.returncode == 0, resultado.stderr


def test_con_debug_se_permite_la_clave_de_ejemplo():
    resultado = cargar_configuracion(
        settings.BASE_DIR, DJANGO_DEBUG="True", DJANGO_SECRET_KEY=SECRET_KEY_DE_EJEMPLO
    )

    assert resultado.returncode == 0, resultado.stderr


def test_sin_debug_no_arranca_con_los_correos_en_consola():
    resultado = cargar_configuracion(
        settings.BASE_DIR,
        DJANGO_DEBUG="False",
        DJANGO_SECRET_KEY=CLAVE_FUERTE,
        EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
    )

    assert resultado.returncode != 0
    assert "EMAIL_BACKEND" in resultado.stderr


def test_con_debug_se_permite_la_consola():
    resultado = cargar_configuracion(
        settings.BASE_DIR,
        DJANGO_DEBUG="True",
        DJANGO_SECRET_KEY=CLAVE_FUERTE,
        EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend",
    )

    assert resultado.returncode == 0, resultado.stderr


AJUSTES_HTTPS = [
    "SESSION_COOKIE_SECURE",
    "CSRF_COOKIE_SECURE",
    "SECURE_SSL_REDIRECT",
    "SECURE_PROXY_SSL_HEADER",
    "SECURE_HSTS_SECONDS",
]


def test_sin_debug_las_cookies_son_seguras_y_la_demo_local_no_redirige():
    ajustes = leer_ajustes(
        settings.BASE_DIR, AJUSTES_HTTPS, DJANGO_DEBUG="False", DJANGO_SECRET_KEY=CLAVE_FUERTE
    )

    assert ajustes["SESSION_COOKIE_SECURE"] is True
    assert ajustes["CSRF_COOKIE_SECURE"] is True
    assert ajustes["SECURE_SSL_REDIRECT"] is False


def test_con_debug_todo_funciona_por_http():
    ajustes = leer_ajustes(
        settings.BASE_DIR, AJUSTES_HTTPS, DJANGO_DEBUG="True", DJANGO_SECRET_KEY=CLAVE_FUERTE
    )

    assert ajustes["SESSION_COOKIE_SECURE"] is False
    assert ajustes["CSRF_COOKIE_SECURE"] is False
    assert ajustes["SECURE_SSL_REDIRECT"] is False


def test_las_variables_de_https_llegan_a_la_configuracion():
    ajustes = leer_ajustes(
        settings.BASE_DIR,
        AJUSTES_HTTPS,
        DJANGO_DEBUG="False",
        DJANGO_SECRET_KEY=CLAVE_FUERTE,
        DJANGO_PROXY_SSL="True",
        DJANGO_SSL_REDIRECT="True",
        DJANGO_HSTS_SEGUNDOS="300",
    )

    assert ajustes["SECURE_SSL_REDIRECT"] is True
    assert ajustes["SECURE_PROXY_SSL_HEADER"] == ["HTTP_X_FORWARDED_PROTO", "https"]
    assert ajustes["SECURE_HSTS_SECONDS"] == 300
