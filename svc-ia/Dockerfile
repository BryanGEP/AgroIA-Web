# Imagen de desarrollo de svc-ia (FastAPI). Mismo Python que el agente de AgroIA.
# El build context es la raíz del repo (ver docker-compose.yml). svc-ia instala solo el
# núcleo de comun/ (sin Django ni DRF), para los eventos (agroia_comun.eventos). El JWT lo
# sigue validando con PyJWT en app/seguridad.py.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10

# Usuario sin privilegios (BK-04). Los archivos que el servicio escribe (media, el CSS que
# compila Tailwind, cachés) quedan en /app, que es suyo. El UID 1000 coincide con el del
# primer usuario de Linux, para que los archivos creados en la carpeta montada en desarrollo
# sean de quien corre Docker; si el tuyo es otro: `docker compose build --build-arg UID_USUARIO=$(id -u)`.
ARG UID_USUARIO=1000
RUN useradd --create-home --uid ${UID_USUARIO} --shell /usr/sbin/nologin agroia \
    && mkdir /app && chown agroia:agroia /app
WORKDIR /app

# Núcleo de comun en modo editable: docker-compose.yml monta ./comun en /comun.
COPY comun /comun
RUN pip install -e /comun

# Incluye las dependencias de desarrollo para correr pytest y ruff dentro del contenedor.
COPY svc-ia/requirements.txt svc-ia/requirements-dev.txt ./
RUN pip install -r requirements-dev.txt

COPY ruff.toml /ruff.toml
COPY --chown=agroia:agroia svc-ia/ .

USER agroia
EXPOSE 8000

# --reload porque en desarrollo el código se monta como volumen.
# Producción (BK-05): uvicorn sin --reload y con UN solo proceso: el registro de solicitudes
# y el clasificador ONNX viven en memoria. En desarrollo, docker-compose.override.yml añade
# --reload.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
