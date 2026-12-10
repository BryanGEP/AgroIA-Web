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

# Modelo de U²-Net para quitar el fondo antes de clasificar (app/fondo.py). Se descarga aquí,
# en el build, y se comprueba su sha256: nada se descarga al ejecutar. u2netp (4.6 MB) es el
# elegido (ver docs/avances/vision-quitar-fondo.md); es de rembg (MIT) y U²-Net (Apache-2.0).
# Queda en /opt/u2net, fuera de /app (que en desarrollo es un volumen), con permisos de lectura
# para el usuario agroia.
ARG U2NET_MODELO=u2netp
ARG U2NET_URL=https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx
ARG U2NET_SHA256=309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8
ENV U2NET_HOME=/opt/u2net \
    IA_FONDO_MODELO=${U2NET_MODELO}
RUN mkdir -p /opt/u2net \
    && python -c "import hashlib, sys, urllib.request; \
datos = urllib.request.urlopen(sys.argv[1], timeout=120).read(); \
huella = hashlib.sha256(datos).hexdigest(); \
sys.exit(f'sha256 distinto: {huella}') if huella != sys.argv[2] else open(sys.argv[3], 'wb').write(datos)" \
       "$U2NET_URL" "$U2NET_SHA256" "/opt/u2net/${U2NET_MODELO}.onnx" \
    && chmod 755 /opt/u2net && chmod 644 /opt/u2net/*.onnx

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
