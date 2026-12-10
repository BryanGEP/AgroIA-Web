# Imagen de desarrollo de svc-contenido.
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
COPY svc-contenido/requirements.txt svc-contenido/requirements-dev.txt ./
RUN pip install -r requirements-dev.txt

COPY ruff.toml /ruff.toml
COPY --chown=agroia:agroia svc-contenido/ .

USER agroia
# Carpeta de los archivos que se suben en ejecución (default_storage), creada aquí con dueño
# agroia: el contenedor arranca sin chmod a mano (en Cloud Run no hay forma de hacerlo).
RUN mkdir -p /app/media
EXPOSE 8000

# Sin base relacional no hay migraciones (ver config/settings.py); en su lugar se
# crean los índices de MongoDB, que se puede repetir sin problema.
# Producción (BK-05): gunicorn. En desarrollo, docker-compose.override.yml lo cambia por
# runserver con autorreload. `exec` para que SIGTERM llegue a gunicorn y cierre con calma.
CMD ["sh", "-c", "python manage.py crear_indices && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers ${GUNICORN_WORKERS:-2} --threads ${GUNICORN_HILOS:-4} --timeout 60"]
