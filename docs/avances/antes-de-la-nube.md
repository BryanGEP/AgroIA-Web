# Antes de la nube · Contenedores que arrancan solos, fotos demo en WebP y acciones del panel

**Fecha:** 9 de diciembre de 2026 · **Entregable:** Entrega 5 · **Rama:** `fix/antes-de-la-nube`

## Resumen

Ajustes para que las imágenes funcionen en Cloud Run sin intervención manual:

- **web** compila el CSS y reúne los estáticos al construir la imagen.
- Los servicios Django crean `media/` con dueño `agroia`.
- svc-contenido comparte su `media/` con su consumidor de eventos.
- Las fotos demo pasan a WebP (de 40.0 MB a 2.0 MB).
- Reprocesar y descartar del panel validan el id, ya no filtran el detalle de los errores y registran qué administrador lo hizo.

## Qué se construyó

### Permisos y estáticos

- **`web/Dockerfile`:** `tailwind build` y `collectstatic` pasan al build, como `agroia`.
  - Usan variables solo de ese paso: `DEBUG=True`, una clave de relleno, una llave JWT vacía temporal y una base que no se usa. Nada queda en la imagen.
  - El `CMD` de producción queda en `migrate` y gunicorn.
  - `.dockerignore` excluye `web/static/css/agroia.css`, para que una copia local vieja no entre en la imagen.
- **`media/` en la imagen:** web, svc-usuarios, svc-tienda y svc-contenido crean `/app/media` como `agroia`. svc-ia no escribe archivos.
- **Volumen `contenido_media`** en `docker-compose.yml`, montado en svc-contenido y svc-contenido-eventos.
  - Sin él, la imagen procesada que guarda el consumidor quedaba en otro sistema de archivos y svc-contenido respondía 404. En desarrollo lo ocultaba el montaje compartido del código.
  - El volumen hereda el dueño `agroia` de la imagen.
  - En la Entrega 5 este almacenamiento pasa a Cloud Storage.
- **Override de desarrollo:** borra `static/css/agroia.css` antes de compilarlo, porque un archivo viejo de otro dueño causaba el EACCES.
- **`image/webp`:** svc-tienda y svc-contenido lo registran en `mimetypes`. `python:3.12-slim` no lo conoce, así que las `.webp` salían como `application/octet-stream` y el gateway respondía 404.

### Fotos demo

Las 21 fotos de `svc-tienda/apps/catalogo/management/commands/fotos_demo/` pasaron a WebP: 1200 px como máximo, calidad 80, orientación EXIF aplicada. Pesaban 40,043,863 bytes y ahora 2,015,494 (−95 %). `cargar_datos_demo` y `docs/creditos-imagenes.md` usan ahora los `.webp`.

### Reprocesar y descartar (`svc-contenido/apps/bitacora/views.py`)

Las dos vistas comparten `_sobre_fallido`:

- `evento_id` tiene que ser un id de mensaje de Redis Streams (`^\d{1,20}-\d{1,10}$`); si no, responde 400 `validacion` sin tocar Redis.
- En un error responde 500 con `detalle` igual al nombre de la excepción; el detalle va al log con `logger.exception`.
- `registrar_evento("fallido_reprocesar" | "fallido_descartar")` deja en el log de seguridad quién lo hizo, con `evento_id` y `resultado`, sin los datos del evento.
- Se agregó `@extend_schema`.

## Verificación

- **Desde cero sin el override:** se borró el CSS compilado y se corrió `docker compose -f docker-compose.yml up --build`. Los 14 contenedores arrancaron, sin chmod a mano y sin `down -v`.
  - `curl`: inicio de web, `/static/css/agroia.css`, `/static/vendor/alpine-csp-3.17.4.min.js` y una foto WebP por `/media/tienda/` responden 200.
  - `/salud/` de web y de los cuatro servicios responde 200.
  - `/app/media` es de `agroia` en los cuatro servicios Django.
- **Paso 11 de `infra/prueba_eventos.py`** (sin el agente), con `COMPOSE_FILE=docker-compose.yml`: 8 de 8, foto e imagen procesada guardadas y servidas. Antes del volumen compartido daba 7 de 8 (la imagen procesada, 404).
- **pytest** (en los contenedores construidos): web 527, svc-usuarios 215, svc-tienda 266 y svc-contenido 190. Todo pasa, con las 18 pruebas nuevas de reprocesar y descartar.
- **ruff check y format:** sin errores en los cuatro servicios.

## Pendientes

- Las fotos de productos de svc-tienda no tienen volumen en `docker-compose.yml`: se pierden al recrear el contenedor (`cargar_datos_demo` las repone). Se resuelve con Cloud Storage.
- En desarrollo, las fotos de diagnóstico van ahora al volumen `contenido_media` y ya no a `svc-contenido/media/` del host: las que hubiera ahí dejan de verse.
