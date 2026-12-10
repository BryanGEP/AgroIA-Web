"""Configuración de Django para svc-tienda.

Todo sale de variables de entorno, documentadas en el .env.example de la raíz. En
Docker las pasa docker-compose.yml; en pytest, config/settings_pruebas.py completa
las que falten.
"""

import mimetypes
import os
from decimal import Decimal
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from agroia_comun.configuracion import (
    ISSUER_POR_DEFECTO,
    configurar_https,
    configurar_jwt,
    configurar_logging,
    leer_llave_publica,
    validar_modo_auth,
    validar_secret_key,
)

BASE_DIR = Path(__file__).resolve().parent.parent


def variable(nombre: str, defecto: str | None = None) -> str:
    """Lee una variable de entorno; si es obligatoria y no existe, falla al arrancar."""
    valor = os.environ.get(nombre, defecto)
    if valor is None or valor == "":
        raise ImproperlyConfigured(f"Falta la variable de entorno {nombre}")
    return valor


def booleano(nombre: str, defecto: bool) -> bool:
    return os.environ.get(nombre, str(defecto)).strip().lower() in {"1", "true", "si", "yes"}


def lista(nombre: str, defecto: str = "") -> list[str]:
    return [valor.strip() for valor in os.environ.get(nombre, defecto).split(",") if valor.strip()]


NOMBRE_SERVICIO = "svc-tienda"
SECRET_KEY = variable("DJANGO_SECRET_KEY")
DEBUG = booleano("DJANGO_DEBUG", False)
# Con DEBUG=False no arranca con la clave de .env.example ni con una débil.
validar_secret_key(SECRET_KEY, DEBUG)
ALLOWED_HOSTS = lista("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
# HTTPS detrás de Cloud Run (BK-06): cookies seguras con DEBUG=False y, por variables de
# entorno, SECURE_SSL_REDIRECT, SECURE_PROXY_SSL_HEADER y HSTS (ver .env.example).
globals().update(configurar_https(DEBUG))

# Autenticación: True por defecto. Solo el .env local puede ponerla en False, y solo
# con DEBUG=True. Con False se apagan las revisiones de rol, pero carrito y pedidos
# siguen pidiendo token (ver comun/README.md).
AUTH_ACTIVA = booleano("AUTH_ACTIVA", True)
validar_modo_auth(AUTH_ACTIVA, DEBUG)
JWT_PUBLIC_KEY_PATH = os.environ.get("JWT_PUBLIC_KEY_PATH", "")
# Emisor esperado en `iss` (el JWT_ISSUER de svc-usuarios). Ver docs/contrato-identidad.md.
JWT_ISSUER = os.environ.get("JWT_ISSUER", ISSUER_POR_DEFECTO)
SIMPLE_JWT = configurar_jwt(leer_llave_publica(JWT_PUBLIC_KEY_PATH, AUTH_ACTIVA), issuer=JWT_ISSUER)

# Envío: costo fijo, gratis si el subtotal supera ENVIO_GRATIS_DESDE.
COSTO_ENVIO = Decimal(variable("COSTO_ENVIO", "150.00"))
ENVIO_GRATIS_DESDE = Decimal(variable("ENVIO_GRATIS_DESDE", "1500.00"))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    # Outbox de eventos (BK-68): tabla outbox_evento, migraciones en comun.
    "agroia_comun.outbox",
    "apps.catalogo",
    "apps.pedidos",
    "apps.resenas",
]

MIDDLEWARE = [
    # Correlación de la petición (X-Correlacion-Id); primero, para que la tengan todos.
    "agroia_comun.correlacion.CorrelacionMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": variable("POSTGRES_DB"),
        "USER": variable("POSTGRES_USER"),
        "PASSWORD": variable("POSTGRES_PASSWORD"),
        "HOST": variable("POSTGRES_HOST", "postgres"),
        "PORT": variable("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}

LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
# python:3.12-slim no trae /etc/mime.types y Python 3.12 no conoce .webp: sin esto los
# archivos .webp salen como application/octet-stream y el gateway (que solo reenvía image/*)
# responde 404.
mimetypes.add_type("image/webp", ".webp")

# Archivos siempre con default_storage: en la Entrega 5 se pasa a Cloud Storage
# cambiando solo esta configuración.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["agroia_comun.autenticacion.AutenticacionJWT"],
    # Todo pide token salvo los endpoints que declaran AllowAny.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "EXCEPTION_HANDLER": "agroia_comun.errores.manejador_de_excepciones",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ],
}

SPECTACULAR_SETTINGS = {
    # `estado` y `transiciones_permitidas` del pedido usan el mismo conjunto de estados.
    "ENUM_NAME_OVERRIDES": {"EstadoPedidoEnum": "apps.pedidos.models.Pedido.Estado"},
    "TITLE": "AgroIA-Web · svc-tienda",
    "DESCRIPTION": "Categorías, productos, stock, carrito y pedidos (pago simulado).",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # Esquemas separados de entrada y salida (necesario para subir la imagen con multipart).
    "COMPONENT_SPLIT_REQUEST": True,
    "SWAGGER_UI_SETTINGS": {"persistAuthorization": True},
    # Esquema y ejemplos comunes en las respuestas de error (ver agroia_comun/openapi.py).
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "agroia_comun.openapi.documentar_errores",
    ],
}

# Log de seguridad: los 401 y 403 (acceso_denegado) en una línea JSON por evento.
LOGGING = configurar_logging()
