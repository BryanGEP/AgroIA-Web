# Imagen de web en varias etapas (multi-stage). El build context es la raíz del repo
# (ver docker-compose.yml).
#
#   dependencias  venv en /opt/venv con requirements.txt y comun (editable, en /comun)
#   dev-deps      el mismo venv más requirements-dev.txt (pytest, ruff...)
#   estaticos     compila el CSS de Tailwind y reúne los estáticos (collectstatic)
#   desarrollo    lo que usa docker-compose.override.yml (target: desarrollo): con pytest y ruff
#   produccion    la final y la que se construye por omisión (docker-compose.yml, Cloud Run):
#                 solo el venv de ejecución, el código y el CSS y staticfiles/ ya compilados, el usuario agroia
#
# Las etapas de compilación no llegan a la imagen final: pip, sus cachés y el ejecutable de Tailwind se
# quedan fuera.

# --- base: lo común a todas las etapas ---------------------------------------------------
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10 \
    PATH=/opt/venv/bin:$PATH

# Usuario sin privilegios (BK-04). El UID 1000 coincide con el del primer usuario de Linux,
# para que los archivos creados en la carpeta montada en desarrollo sean de quien corre
# Docker; si el tuyo es otro: `docker compose build --build-arg UID_USUARIO=$(id -u)`.
ARG UID_USUARIO=1000
RUN useradd --create-home --uid ${UID_USUARIO} --shell /usr/sbin/nologin agroia \
    && mkdir /app && chown agroia:agroia /app
WORKDIR /app

# --- dependencias: el venv de ejecución --------------------------------------------------
FROM base AS dependencias
RUN python -m venv /opt/venv
# comun en modo editable: el venv apunta a /comun, que las etapas finales copian (y que en
# desarrollo docker-compose.override.yml monta).
COPY comun /comun
RUN pip install -e "/comun[django]"
COPY web/requirements.txt /tmp/requisitos/
RUN pip install -r /tmp/requisitos/requirements.txt

# --- dev-deps: más las herramientas de pruebas y estilo ----------------------------------
FROM dependencias AS dev-deps
COPY web/requirements-dev.txt /tmp/requisitos/
RUN pip install -r /tmp/requisitos/requirements-dev.txt

# --- estaticos (solo web): CSS de Tailwind y collectstatic al construir ------------------
FROM dependencias AS estaticos
# Ejecutable de Tailwind CSS 4 con daisyUI 5 (tailwind-cli-extra), versión fija. Solo se usa
# para compilar: la imagen de producción no lo lleva (la de desarrollo sí, porque el override
# compila el CSS al arrancar).
ARG TAILWIND_EXTRA_VERSION=2.10.32
ENV TAILWIND_CLI_PATH=/opt/tailwind/tailwindcss-extra
RUN python -c "import os, platform, urllib.request; arquitectura = {'x86_64': 'x64', 'aarch64': 'arm64'}[platform.machine()]; os.makedirs('/opt/tailwind', exist_ok=True); url = 'https://github.com/dobicinaitis/tailwind-cli-extra/releases/download/v${TAILWIND_EXTRA_VERSION}/tailwindcss-extra-linux-' + arquitectura; urllib.request.urlretrieve(url, os.environ['TAILWIND_CLI_PATH']); os.chmod(os.environ['TAILWIND_CLI_PATH'], 0o755)"
COPY web/ .
# Estas variables y la llave vacía solo existen en este paso: tailwind build y collectstatic
# no usan la base, no firman nada ni validan tokens, pero settings.py las pide.
RUN touch /tmp/sin-llave.pem \
    && DJANGO_DEBUG=True JWT_PUBLIC_KEY_PATH=/tmp/sin-llave.pem \
       DJANGO_SECRET_KEY=solo-para-construir-los-estaticos \
       POSTGRES_DB=sin-base POSTGRES_USER=sin-base POSTGRES_PASSWORD=sin-base \
       sh -c "python manage.py tailwind build && python manage.py collectstatic --noinput"

# --- desarrollo ---------------------------------------------------------------------------
FROM base AS desarrollo
COPY --from=dev-deps /opt/venv /opt/venv
COPY comun /comun
COPY ruff.toml /ruff.toml
ENV TAILWIND_CLI_PATH=/opt/tailwind/tailwindcss-extra
COPY --from=estaticos /opt/tailwind /opt/tailwind
COPY --chown=agroia:agroia web/ .
USER agroia
# Carpeta de los archivos que se suben en ejecución (default_storage), con dueño agroia: el
# contenedor arranca sin chmod a mano.
RUN mkdir -p /app/media
EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers ${GUNICORN_WORKERS:-2} --threads ${GUNICORN_HILOS:-4} --timeout 60"]

# --- produccion (la final) ---------------------------------------------------------------
FROM base AS produccion
COPY --from=dependencias /opt/venv /opt/venv
COPY comun /comun
COPY --chown=agroia:agroia web/ .
COPY --from=estaticos --chown=agroia:agroia /app/static/css/agroia.css static/css/agroia.css
COPY --from=estaticos --chown=agroia:agroia /app/staticfiles staticfiles
USER agroia
# Con ALMACENAMIENTO=gcs los archivos van a Cloud Storage; con el disco local, aquí.
RUN mkdir -p /app/media
EXPOSE 8000
# Producción (BK-05): migraciones y gunicorn (WhiteNoise sirve staticfiles/). El
# timeout de 60 s deja margen a las llamadas a la IA (IA_TIMEOUT, 50 s).
CMD ["sh", "-c", "python manage.py migrate && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers ${GUNICORN_WORKERS:-2} --threads ${GUNICORN_HILOS:-4} --timeout 60"]
