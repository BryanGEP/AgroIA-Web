# Preparar Cloud Run · Archivos en Cloud Storage e imágenes multi-stage

**Fecha:** 9 de diciembre de 2026 · **Entregable:** Entrega 5 · **Rama:** `feat/preparar-cloud-run`

## Resumen

Dos cambios de código antes de desplegar en Google Cloud Run, que no dependen de la cuenta de Google Cloud:

- **Archivos en Cloud Storage:** con `ALMACENAMIENTO=gcs` y `GCS_BUCKET`, las fotos de productos, las de diagnóstico y las imágenes procesadas van a Cloud Storage (django-storages). Sin esas variables, todo sigue en el disco como antes.
- **Dockerfiles multi-stage:** los cinco Dockerfile tienen etapas de compilación y una final `produccion` (la de `docker-compose.yml` y Cloud Run) que solo lleva lo necesario. Las imágenes bajan entre 6 % y 45 %.

## Qué se construyó

### Archivos en Cloud Storage

- **`agroia_comun.configuracion.configurar_almacenamiento(prefijo)`** arma `STORAGES`:
  - `local` (por omisión) usa `FileSystemStorage`;
  - `gcs` usa `storages.backends.gcloud.GoogleCloudStorage`, con `GCS_BUCKET` obligatorio (si falta, el servicio no arranca) y cada servicio en su carpeta (`tienda/`, `contenido/`; `GCS_PREFIJO` la cambia);
  - opciones: `file_overwrite=False` (como el disco), `querystring_auth=False` (nunca firma URLs) y `default_acl=None` (los objetos heredan los permisos del bucket).

  Lo usan svc-tienda y svc-contenido, los dos servicios que guardan archivos, con `django-storages[google]==1.14.6` y `google-cloud-storage==3.18.0`.
- **Autenticación:** las credenciales por omisión de Google, es decir, la cuenta de servicio de Cloud Run. Ninguna llave en archivos. La cuenta necesita el rol *Storage Object User* en el bucket.
- **Bucket privado para todo.** Las fotos de diagnóstico siguen saliendo solo por el endpoint autenticado de svc-contenido (dueño o administrador), sin cambios en su código: ya usaba `default_storage`.
- **Fotos de productos por el gateway**, la opción más simple: el bucket no se hace público, la CSP (`img-src 'self'`) no cambia y el navegador sigue hablando solo con web.
  - svc-tienda sirve `/media/productos/<archivo>` con una vista que lee del almacenamiento (`apps/catalogo/imagenes.py`) con cualquier `DEBUG`. Antes solo se servían con `DEBUG=True`, lo que en Cloud Run habría dejado el catálogo sin fotos.
  - La API devuelve esa ruta (`ImagenField`), nunca la URL del bucket: `storage.url()` con Cloud Storage pediría firmar URLs con una llave.
  - El gateway ya las reenvía en `/media/tienda/`.
- **Variables nuevas:** `ALMACENAMIENTO` y `GCS_BUCKET`, en `.env.example` y en `docker-compose.yml`. `GCS_PREFIJO` es opcional.

### Dockerfiles multi-stage

Etapas comunes a los cinco Dockerfile:

| Etapa | Qué hace |
|---|---|
| `base` | Usuario `agroia` y variables |
| `dependencias` | venv en `/opt/venv` con `requirements.txt` y `comun` editable |
| `dev-deps` | Añade `requirements-dev.txt` |
| `desarrollo` | Con pytest y ruff; la usa `docker-compose.override.yml` (`target: desarrollo`) |
| `produccion` | La final, la que se construye por omisión: venv de ejecución, código y usuario `agroia` |

Etapas propias:

- **web:** `estaticos` descarga Tailwind, compila el CSS y corre `collectstatic` (como en la rama anterior). Producción copia solo `agroia.css` y `staticfiles/`, sin el ejecutable de Tailwind. Desarrollo sí lo lleva, porque el override compila al arrancar.
- **svc-ia:** `modelo-fondo` descarga u2netp y comprueba su sha256. Las dos finales lo copian a `/opt/u2net`.

En todas, `/app/media` se crea con dueño `agroia`.

## Tamaños

| Imagen | Antes | Después (`produccion`) | Diferencia |
|---|---|---|---|
| web | 643 MB | 356 MB | −45 % |
| svc-usuarios | 482 MB | 341 MB | −29 % |
| svc-tienda | 511 MB | 403 MB | −21 % (con django-storages y google-cloud-storage) |
| svc-contenido | 497 MB | 384 MB | −23 % (también con las bibliotecas de Google) |
| svc-ia | 668 MB | 626 MB | −6 % (onnxruntime y numpy son casi todo) |

La etapa `desarrollo` pesa más (pytest y ruff; web, además, Tailwind): web 595 MB, svc-tienda 490 MB, svc-contenido 476 MB y svc-ia 685 MB.

## Verificación

- **`docker compose -f docker-compose.yml up --build`** con los servicios propios: los 14 contenedores arriba.
  - `/salud/` responde 200 en web, svc-usuarios, svc-tienda, svc-contenido y svc-ia.
  - También responden 200 la página de inicio, `/static/css/agroia.css` y una foto de producto por `/media/tienda/`.
  - La imagen final de web no lleva `/opt/tailwind` ni pytest; svc-ia tiene `/opt/u2net/u2netp.onnx`.
  - El `agente`, que se construye desde GitHub, falló una vez al clonar (la red devolvió 403); no es de este cambio y se usó su imagen ya construida.
- **pytest** (etapa `desarrollo`): web 527, svc-usuarios 215, svc-tienda 274, svc-contenido 191, svc-ia 129 y comun 149. Todo pasa. Las pruebas nuevas no se conectan a Google:
  - `InMemoryStorage` simula un almacenamiento remoto sin disco: subir, servir y la URL de la API;
  - un cliente de Cloud Storage simulado comprueba el bucket, la carpeta y las opciones;
  - las fotos de diagnóstico y la imagen procesada se sirven sin disco y siguen siendo privadas (404 a otro cliente, 401 sin token);
  - la configuración inválida no arranca.
- **ruff check y format:** sin errores en todo el repo.

## Pendientes para el despliegue

- Crear el bucket (privado, con acceso uniforme) y dar a las cuentas de servicio de svc-tienda y svc-contenido el rol *Storage Object User*.
- En Cloud Run: `ALMACENAMIENTO=gcs` y `GCS_BUCKET` en los dos servicios y en sus consumidores de eventos (`svc-contenido-eventos` guarda las imágenes procesadas).
- Subir las fotos demo al bucket con `cargar_datos_demo` ya apuntando a Cloud Storage.
