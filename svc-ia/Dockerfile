# Imagen de svc-ia (FastAPI) en varias etapas (multi-stage). Mismo Python que el agente de
# AgroIA. El build context es la raíz del repo (ver docker-compose.yml). svc-ia instala solo el
# núcleo de comun/ (sin Django ni DRF), para los eventos (agroia_comun.eventos); el JWT lo
# valida con PyJWT en app/seguridad.py.
#
#   dependencias  venv en /opt/venv con requirements.txt y el núcleo de comun (editable)
#   dev-deps      el mismo venv más requirements-dev.txt (pytest, ruff...)
#   modelo-fondo  descarga el modelo de U²-Net y comprueba su sha256
#   desarrollo    lo que usa docker-compose.override.yml (target: desarrollo)
#   produccion    la final y la que se construye por omisión (docker-compose.yml, Cloud Run)

# Modelo de U²-Net (una sola vez para todas las etapas).
ARG U2NET_MODELO=u2netp

# --- base: lo común a todas las etapas ---------------------------------------------------
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10 \
    PATH=/opt/venv/bin:$PATH

# Usuario sin privilegios (BK-04). UID 1000, como el primer usuario de Linux; si el tuyo es
# otro: `docker compose build --build-arg UID_USUARIO=$(id -u)`.
ARG UID_USUARIO=1000
RUN useradd --create-home --uid ${UID_USUARIO} --shell /usr/sbin/nologin agroia \
    && mkdir /app && chown agroia:agroia /app
WORKDIR /app

# Modelo de U²-Net para quitar el fondo antes de clasificar (app/fondo.py): lo copia la etapa
# modelo-fondo a /opt/u2net, fuera de /app (que en desarrollo es un volumen). u2netp es el
# elegido (ver docs/avances/vision-quitar-fondo.md); es de rembg (MIT) y U²-Net (Apache-2.0).
ARG U2NET_MODELO
ENV U2NET_HOME=/opt/u2net \
    IA_FONDO_MODELO=${U2NET_MODELO}

# --- dependencias: el venv de ejecución --------------------------------------------------
FROM base AS dependencias
RUN python -m venv /opt/venv
# Núcleo de comun en modo editable: el venv apunta a /comun, que las etapas finales copian
# (y que en desarrollo docker-compose.override.yml monta).
COPY comun /comun
RUN pip install -e /comun
COPY svc-ia/requirements.txt /tmp/requisitos/
RUN pip install -r /tmp/requisitos/requirements.txt

# --- dev-deps: más las herramientas de pruebas y estilo ----------------------------------
FROM dependencias AS dev-deps
COPY svc-ia/requirements-dev.txt /tmp/requisitos/
RUN pip install -r /tmp/requisitos/requirements-dev.txt

# --- modelo-fondo: se descarga aquí, en el build, y se comprueba su sha256 ----------------
# Nada se descarga al ejecutar. Si el sha256 no coincide, el build falla.
FROM base AS modelo-fondo
ARG U2NET_MODELO
ARG U2NET_URL=https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx
ARG U2NET_SHA256=309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8
RUN mkdir -p /opt/u2net \
    && python -c "import hashlib, sys, urllib.request; \
datos = urllib.request.urlopen(sys.argv[1], timeout=120).read(); \
huella = hashlib.sha256(datos).hexdigest(); \
sys.exit(f'sha256 distinto: {huella}') if huella != sys.argv[2] else open(sys.argv[3], 'wb').write(datos)" \
       "$U2NET_URL" "$U2NET_SHA256" "/opt/u2net/${U2NET_MODELO}.onnx" \
    && chmod 755 /opt/u2net && chmod 644 /opt/u2net/*.onnx

# --- desarrollo ---------------------------------------------------------------------------
FROM base AS desarrollo
COPY --from=dev-deps /opt/venv /opt/venv
COPY --from=modelo-fondo /opt/u2net /opt/u2net
COPY comun /comun
COPY ruff.toml /ruff.toml
COPY --chown=agroia:agroia svc-ia/ .
USER agroia
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# --- produccion (la final) ---------------------------------------------------------------
FROM base AS produccion
COPY --from=dependencias /opt/venv /opt/venv
COPY --from=modelo-fondo /opt/u2net /opt/u2net
COPY comun /comun
COPY --chown=agroia:agroia svc-ia/ .
USER agroia
EXPOSE 8000
# Producción (BK-05): uvicorn sin --reload y con UN solo proceso: el registro de solicitudes y
# el clasificador ONNX viven en memoria. En desarrollo, docker-compose.override.yml añade
# --reload.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
