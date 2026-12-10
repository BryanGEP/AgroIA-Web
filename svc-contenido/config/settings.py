"""Configuración de Django para svc-contenido.

Todo sale de variables de entorno, documentadas en el .env.example de la raíz. En
Docker las pasa docker-compose.yml; en pytest, config/settings_pruebas.py completa
las que falten.
"""

import mimetypes
import os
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


NOMBRE_SERVICIO = "svc-contenido"

# Tiempo máximo de una solicitud a la IA (pregunta o diagnóstico). Pasado, se marca fallida
# con el código `vencida` y una respuesta que llegue después se descarta (docs/eventos.md).
IA_SOLICITUD_VENCE_SEGUNDOS = int(os.environ.get("IA_SOLICITUD_VENCE_SEGUNDOS", "180"))

# Límite de solicitudes a la IA por usuario (preguntar, reintentar y solicitar un
# diagnóstico; los GET del polling no cuentan). Un solo usuario no debe agotar el límite
# de tokens del LLM, que es de toda la aplicación. Ver config/limites.py.
IA_SOLICITUDES_POR_MINUTO = int(os.environ.get("IA_SOLICITUDES_POR_MINUTO", "10"))
IA_SOLICITUDES_POR_HORA = int(os.environ.get("IA_SOLICITUDES_POR_HORA", "30"))

# Caché de los contadores del límite: la misma instancia de Redis que el límite de
# intentos de svc-usuarios (base 0), con su propio prefijo.
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "svc-contenido",
    }
}
SECRET_KEY = variable("DJANGO_SECRET_KEY")
DEBUG = booleano("DJANGO_DEBUG", False)
# Con DEBUG=False no arranca con la clave de .env.example ni con una débil.
validar_secret_key(SECRET_KEY, DEBUG)
ALLOWED_HOSTS = lista("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
# HTTPS detrás de Cloud Run (BK-06): cookies seguras con DEBUG=False y, por variables de
# entorno, SECURE_SSL_REDIRECT, SECURE_PROXY_SSL_HEADER y HSTS (ver .env.example).
globals().update(configurar_https(DEBUG))

# Autenticación: True por defecto. Solo el .env local puede ponerla en False, y solo
# con DEBUG=True. Con False se apagan las revisiones de rol, pero los endpoints siguen
# pidiendo token porque todo es por usuario (ver comun/README.md).
AUTH_ACTIVA = booleano("AUTH_ACTIVA", True)
validar_modo_auth(AUTH_ACTIVA, DEBUG)
JWT_PUBLIC_KEY_PATH = os.environ.get("JWT_PUBLIC_KEY_PATH", "")
# Emisor esperado en `iss` (el JWT_ISSUER de svc-usuarios). Ver docs/contrato-identidad.md.
JWT_ISSUER = os.environ.get("JWT_ISSUER", ISSUER_POR_DEFECTO)
SIMPLE_JWT = configurar_jwt(leer_llave_publica(JWT_PUBLIC_KEY_PATH, AUTH_ACTIVA), issuer=JWT_ISSUER)

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "apps.conversaciones",
    "apps.diagnosticos",
    "apps.bitacora",
]

MIDDLEWARE = [
    # Correlación de la petición (X-Correlacion-Id); primero, para que la tengan todos.
    "agroia_comun.correlacion.CorrelacionMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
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
            ],
        },
    },
]

# svc-contenido no usa base relacional: sus datos viven en MongoDB (pymongo).
# Con DATABASES vacío Django usa su backend "dummy": cualquier uso del ORM falla con
# un error claro. Por eso no hay admin ni sesiones, y no se corre migrate.
# contenttypes y auth quedan instaladas solo para que DRF y, en la fase 4, el
# usuario del token (sin base) puedan importarse.
DATABASES = {}

MONGO_URL = variable("MONGO_URL")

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
    "TITLE": "AgroIA-Web · svc-contenido",
    "DESCRIPTION": "Conversaciones con el agente, historial de diagnósticos y bitácora.",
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
