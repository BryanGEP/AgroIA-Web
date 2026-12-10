"""Configuración de la validación de JWT y del log de seguridad para config/settings.py.

Está separada de autenticacion.py porque settings.py se carga antes que Django y no
puede importar simplejwt. Ver autenticacion.py para el uso completo.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

# Emisor de los tokens (claim `iss`) si no se define JWT_ISSUER. svc-usuarios firma con
# este valor y los demás servicios rechazan cualquier otro (ver docs/contrato-identidad.md).
ISSUER_POR_DEFECTO = "agroia-usuarios"


def validar_modo_auth(auth_activa: bool, debug: bool) -> None:
    """Impide arrancar con la autenticación apagada fuera del desarrollo local."""
    if not auth_activa and not debug:
        raise ImproperlyConfigured(
            "AUTH_ACTIVA=False solo se permite con DJANGO_DEBUG=True (desarrollo local)."
        )


# Valor de DJANGO_SECRET_KEY en .env.example: es público, así que nunca sirve fuera del
# desarrollo local.
SECRET_KEY_DE_EJEMPLO = "cambia-esta-clave-por-una-cadena-larga-y-aleatoria"
LARGO_MINIMO_SECRET_KEY = 50
CARACTERES_DISTINTOS_SECRET_KEY = 5


def validar_secret_key(secret_key: str, debug: bool) -> None:
    """Con DEBUG=False no arranca con la clave de ejemplo ni con una clave débil.

    Firma los enlaces de verificación de correo y de recuperación, y las sesiones. Mismos
    criterios que la advertencia security.W009 de `manage.py check --deploy`.
    """
    if debug:
        return
    if secret_key == SECRET_KEY_DE_EJEMPLO:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY es la de .env.example, que es pública. Genera una propia: "
            'python -c "import secrets; print(secrets.token_urlsafe(50))"'
        )
    if (
        len(secret_key) < LARGO_MINIMO_SECRET_KEY
        or len(set(secret_key)) < CARACTERES_DISTINTOS_SECRET_KEY
        or secret_key.startswith("django-insecure-")
    ):
        raise ImproperlyConfigured(
            f"DJANGO_SECRET_KEY es débil: usa al menos {LARGO_MINIMO_SECRET_KEY} caracteres "
            'aleatorios (python -c "import secrets; print(secrets.token_urlsafe(50))").'
        )


# Backends que no entregan el correo: lo imprimen, lo guardan en memoria o lo descartan.
BACKENDS_DE_CORREO_SOLO_DESARROLLO = (
    "django.core.mail.backends.console.EmailBackend",
    "django.core.mail.backends.locmem.EmailBackend",
    "django.core.mail.backends.dummy.EmailBackend",
    "django.core.mail.backends.filebased.EmailBackend",
)


def validar_backend_de_correo(backend: str, debug: bool) -> None:
    """Con DEBUG=False exige un backend que envíe de verdad (SMTP): el de consola dejaría
    los enlaces de recuperación de contraseña escritos en el log."""
    if not debug and backend in BACKENDS_DE_CORREO_SOLO_DESARROLLO:
        raise ImproperlyConfigured(
            f"EMAIL_BACKEND={backend} solo se permite con DJANGO_DEBUG=True: imprime los "
            "enlaces de los correos en el log. Configura SMTP (EMAIL_BACKEND, EMAIL_HOST...)."
        )


def leer_llave_publica(ruta: str, auth_activa: bool) -> str:
    """Lee la llave pública PEM. Con AUTH_ACTIVA, si no existe, el servicio no arranca."""
    if ruta and Path(ruta).is_file():
        return Path(ruta).read_text(encoding="utf-8")
    if auth_activa:
        raise ImproperlyConfigured(
            f"No se encontró la llave pública JWT en '{ruta}'. "
            "Genera las llaves con infra/generar_llaves.py."
        )
    return ""


def configurar_jwt(llave_publica: str, issuer: str = ISSUER_POR_DEFECTO) -> dict:
    """Bloque SIMPLE_JWT para validar tokens: solo la llave pública, nunca la privada."""
    if not issuer:
        raise ImproperlyConfigured("JWT_ISSUER no puede estar vacío.")
    return {
        "ALGORITHM": "RS256",
        "VERIFYING_KEY": llave_publica,
        "ISSUER": issuer,
        "AUTH_HEADER_TYPES": ("Bearer",),
        "USER_ID_CLAIM": "user_id",
        "TOKEN_TYPE_CLAIM": "token_type",
        "JTI_CLAIM": "jti",
        "LEEWAY": 0,
    }


def configurar_logging(nivel: str = "INFO") -> dict:
    """LOGGING de Django: los loggers `seguridad` (ver seguridad.py) y `eventos` (ver
    eventos/registro.py) escriben una línea JSON por suceso en la consola; lo demás
    conserva el comportamiento de Django."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"solo_mensaje": {"format": "%(message)s"}},
        "handlers": {
            "seguridad": {"class": "logging.StreamHandler", "formatter": "solo_mensaje"},
        },
        "loggers": {
            "seguridad": {"handlers": ["seguridad"], "level": nivel, "propagate": False},
            "eventos": {"handlers": ["seguridad"], "level": nivel, "propagate": False},
            # Una línea por petición del gateway (web/config/peticiones.py).
            "peticiones": {"handlers": ["seguridad"], "level": nivel, "propagate": False},
        },
    }


def configurar_https(debug: bool, entorno=None) -> dict:
    """Ajustes de HTTPS para `settings.py` (BK-06), pensados para Cloud Run, que termina el
    HTTPS y reenvía la petición al contenedor por HTTP con `X-Forwarded-Proto: https`.

    Las cookies de sesión y de CSRF solo viajan por HTTPS cuando DEBUG es False. Lo demás se
    enciende con variables de entorno, apagado por defecto para que la demo local con
    DEBUG=False siga funcionando por http://localhost:

    - DJANGO_PROXY_SSL: confía en `X-Forwarded-Proto` (solo detrás de un proxy que lo pone).
    - DJANGO_SSL_REDIRECT: redirige http a https. Necesita DJANGO_PROXY_SSL detrás de Cloud
      Run; sin él, cada petición parecería http y habría un bucle de redirecciones.
    - DJANGO_HSTS_SEGUNDOS (0 = apagado), DJANGO_HSTS_SUBDOMINIOS y DJANGO_HSTS_PRELOAD.

    /salud/ queda fuera de la redirección: las comprobaciones de salud entran por http.
    """
    entorno = os.environ if entorno is None else entorno

    def booleano(nombre: str) -> bool:
        return entorno.get(nombre, "False").strip().lower() in {"1", "true", "si", "yes"}

    try:
        hsts = int(entorno.get("DJANGO_HSTS_SEGUNDOS", "0") or "0")
    except ValueError as error:
        raise ImproperlyConfigured(
            "DJANGO_HSTS_SEGUNDOS debe ser un número de segundos."
        ) from error
    if hsts < 0:
        raise ImproperlyConfigured("DJANGO_HSTS_SEGUNDOS no puede ser negativo.")

    ajustes = {
        "SESSION_COOKIE_SECURE": not debug,
        "CSRF_COOKIE_SECURE": not debug,
        "SECURE_SSL_REDIRECT": booleano("DJANGO_SSL_REDIRECT"),
        "SECURE_REDIRECT_EXEMPT": [r"^salud/$"],
        "SECURE_HSTS_SECONDS": hsts,
        "SECURE_HSTS_INCLUDE_SUBDOMAINS": hsts > 0 and booleano("DJANGO_HSTS_SUBDOMINIOS"),
        "SECURE_HSTS_PRELOAD": hsts > 0 and booleano("DJANGO_HSTS_PRELOAD"),
    }
    if booleano("DJANGO_PROXY_SSL"):
        ajustes["SECURE_PROXY_SSL_HEADER"] = ("HTTP_X_FORWARDED_PROTO", "https")
    return ajustes


ALMACENAMIENTOS = ("local", "gcs")


def configurar_almacenamiento(prefijo: str = "", entorno=None) -> dict:
    """STORAGES de Django según ALMACENAMIENTO: `local` (disco, por omisión) o `gcs` (Google
    Cloud Storage con django-storages, para Cloud Run, que no tiene disco propio).

    Con `gcs`, GCS_BUCKET es obligatorio. Cada servicio guarda bajo su carpeta (`prefijo`, por
    ejemplo `tienda`), así varios servicios comparten un bucket sin chocar; GCS_PREFIJO la
    cambia. El bucket es privado: los archivos se
    sirven por los endpoints de cada servicio, nunca con URLs del bucket (sin firmar URLs, que
    pediría una llave). La autenticación es la cuenta de servicio de Cloud Run (credenciales
    por omisión de Google): ninguna llave en archivos. Los estáticos siguen en el disco de la
    imagen (los sirve WhiteNoise en web).
    """
    entorno = os.environ if entorno is None else entorno
    tipo = entorno.get("ALMACENAMIENTO", "local").strip().lower() or "local"
    estaticos = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}
    if tipo not in ALMACENAMIENTOS:
        raise ImproperlyConfigured(f"ALMACENAMIENTO debe ser local o gcs, no '{tipo}'.")
    if tipo == "local":
        return {
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": estaticos,
        }
    bucket = entorno.get("GCS_BUCKET", "").strip()
    if not bucket:
        raise ImproperlyConfigured("ALMACENAMIENTO=gcs necesita GCS_BUCKET.")
    return {
        "default": {
            "BACKEND": "storages.backends.gcloud.GoogleCloudStorage",
            "OPTIONS": {
                "bucket_name": bucket,
                "location": entorno.get("GCS_PREFIJO", prefijo).strip().strip("/"),
                "file_overwrite": False,  # como el disco: un nombre repetido no pisa al otro
                "querystring_auth": False,  # nunca se firman URLs
                "default_acl": None,  # los objetos heredan los permisos (privados) del bucket
            },
        },
        "staticfiles": estaticos,
    }
