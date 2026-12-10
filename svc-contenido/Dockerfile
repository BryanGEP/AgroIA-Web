# Imagen de svc-contenido en varias etapas (multi-stage). El build context es la raíz del repo
# (ver docker-compose.yml).
#
#   dependencias  venv en /opt/venv con requirements.txt y comun (editable, en /comun)
#   dev-deps      el mismo venv más requirements-dev.txt (pytest, ruff...)
#   desarrollo    lo que usa docker-compose.override.yml (target: desarrollo): con pytest y ruff
#   produccion    la final y la que se construye por omisión (docker-compose.yml, Cloud Run):
#                 solo el venv de ejecución, el código y el usuario agroia
#
# Las etapas de compilación no llegan a la imagen final: pip, sus cachés y requirements-dev.txt se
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
COPY svc-contenido/requirements.txt /tmp/requisitos/
RUN pip install -r /tmp/requisitos/requirements.txt

# --- dev-deps: más las herramientas de pruebas y estilo ----------------------------------
FROM dependencias AS dev-deps
COPY svc-contenido/requirements-dev.txt /tmp/requisitos/
RUN pip install -r /tmp/requisitos/requirements-dev.txt

# --- desarrollo ---------------------------------------------------------------------------
FROM base AS desarrollo
COPY --from=dev-deps /opt/venv /opt/venv
COPY comun /comun
COPY ruff.toml /ruff.toml
COPY --chown=agroia:agroia svc-contenido/ .
USER agroia
# Carpeta de los archivos que se suben en ejecución (default_storage), con dueño agroia: el
# contenedor arranca sin chmod a mano.
RUN mkdir -p /app/media
EXPOSE 8000
CMD ["sh", "-c", "python manage.py crear_indices && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers ${GUNICORN_WORKERS:-2} --threads ${GUNICORN_HILOS:-4} --timeout 60"]

# --- produccion (la final) ---------------------------------------------------------------
FROM base AS produccion
COPY --from=dependencias /opt/venv /opt/venv
COPY comun /comun
COPY --chown=agroia:agroia svc-contenido/ .
USER agroia
# Con ALMACENAMIENTO=gcs los archivos van a Cloud Storage; con el disco local, aquí.
RUN mkdir -p /app/media
EXPOSE 8000
# Producción (BK-05): índices de MongoDB y gunicorn.
CMD ["sh", "-c", "python manage.py crear_indices && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers ${GUNICORN_WORKERS:-2} --threads ${GUNICORN_HILOS:-4} --timeout 60"]
