# Imagen de desarrollo de web.
# El build context es la raíz del repo (ver docker-compose.yml) para poder instalar comun/.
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

# Paquete compartido, en modo editable: docker-compose.yml monta ./comun en /comun.
COPY comun /comun
RUN pip install -e "/comun[django]"

# Incluye las dependencias de desarrollo para correr pytest y ruff dentro del contenedor.
COPY web/requirements.txt web/requirements-dev.txt ./
RUN pip install -r requirements-dev.txt

# Ejecutable de Tailwind CSS 4 con daisyUI 5 (tailwind-cli-extra), versión fija. Va en
# /opt/tailwind, fuera del volumen del código, para que el montaje no lo oculte.
ARG TAILWIND_EXTRA_VERSION=2.10.32
ENV TAILWIND_CLI_PATH=/opt/tailwind/tailwindcss-extra
RUN python -c "import os, platform, urllib.request; arquitectura = {'x86_64': 'x64', 'aarch64': 'arm64'}[platform.machine()]; os.makedirs('/opt/tailwind', exist_ok=True); url = 'https://github.com/dobicinaitis/tailwind-cli-extra/releases/download/v${TAILWIND_EXTRA_VERSION}/tailwindcss-extra-linux-' + arquitectura; urllib.request.urlretrieve(url, os.environ['TAILWIND_CLI_PATH']); os.chmod(os.environ['TAILWIND_CLI_PATH'], 0o755)"

COPY ruff.toml /ruff.toml
COPY --chown=agroia:agroia web/ .

USER agroia
# Carpeta de los archivos que se suben en ejecución (default_storage), creada aquí con dueño
# agroia: el contenedor arranca sin chmod a mano (en Cloud Run no hay forma de hacerlo).
RUN mkdir -p /app/media
# CSS de Tailwind y estáticos reunidos al construir la imagen, no al arrancar: así el
# contenedor no escribe en static/ en tiempo de ejecución. Estas variables y la llave vacía
# solo existen en este paso (no quedan en la imagen): tailwind build y collectstatic no usan
# la base, no firman nada ni validan tokens, pero settings.py las pide.
RUN touch /tmp/sin-llave.pem \
    && DJANGO_DEBUG=True JWT_PUBLIC_KEY_PATH=/tmp/sin-llave.pem \
       DJANGO_SECRET_KEY=solo-para-construir-los-estaticos \
       POSTGRES_DB=sin-base POSTGRES_USER=sin-base POSTGRES_PASSWORD=sin-base \
       sh -c "python manage.py tailwind build && python manage.py collectstatic --noinput" \
    && rm /tmp/sin-llave.pem
EXPOSE 8000

# Producción (BK-05): migraciones y gunicorn (el CSS y staticfiles/, que sirve WhiteNoise, ya
# vienen en la imagen). En desarrollo, docker-compose.override.yml lo cambia por runserver. El timeout de 60 s deja margen a las
# llamadas a la IA (IA_TIMEOUT, 50 s).
CMD ["sh", "-c", "python manage.py migrate && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers ${GUNICORN_WORKERS:-2} --threads ${GUNICORN_HILOS:-4} --timeout 60"]
