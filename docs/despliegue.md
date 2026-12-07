# Despliegue

Notas de despliegue en Google Cloud. El plan completo es la tarea BK-01; este archivo empieza con lo que ya está decidido y se amplía con ella.

## HTTPS y cookies seguras (BK-06)

Cloud Run termina el HTTPS y reenvía la petición al contenedor por HTTP con `X-Forwarded-Proto: https`. Los cuatro servicios Django (`web`, `svc-usuarios`, `svc-tienda`, `svc-contenido`) leen lo mismo, con `configurar_https` de `comun/agroia_comun/configuracion.py`.

| Variable | Defecto | En producción | Qué hace |
| --- | --- | --- | --- |
| `DJANGO_PROXY_SSL` | `False` | `True` | Confía en `X-Forwarded-Proto` (`SECURE_PROXY_SSL_HEADER`). Solo detrás de Cloud Run: si el contenedor se expone directo, ese encabezado se puede falsificar. |
| `DJANGO_SSL_REDIRECT` | `False` | `True` | Redirige http a https (`SECURE_SSL_REDIRECT`). Necesita `DJANGO_PROXY_SSL`; sin él, cada petición parecería http y habría un bucle de redirecciones. `/salud/` queda fuera. |
| `DJANGO_HSTS_SEGUNDOS` | `0` | `31536000` | Duración de HSTS. Empezar con `300` y subir cuando todo funcione por https. |
| `DJANGO_HSTS_SUBDOMINIOS` | `False` | `True` | `includeSubDomains`. Solo aplica con HSTS encendido. |
| `DJANGO_HSTS_PRELOAD` | `False` | `False` | Ver el aviso que queda. |

Las cookies de sesión y de CSRF son seguras siempre que `DJANGO_DEBUG=False`. Con `DJANGO_DEBUG=True` y los valores por defecto todo funciona por `http://localhost`. La demo local con `DJANGO_DEBUG=False` también, mientras no se enciendan `DJANGO_SSL_REDIRECT` ni HSTS.

Las llamadas entre servicios dentro de Docker Compose usan `http://svc-...:8000`: por eso la redirección está apagada por defecto. En Cloud Run, cada servicio se llama por su URL `https`.

### Avisos de `check --deploy` que quedan

- **`security.W021` (`SECURE_HSTS_PRELOAD`)**: se deja en `False` a propósito. Entrar a la lista de precarga de los navegadores es difícil de deshacer y requiere dominio propio; con una URL `*.run.app` no aplica. Si se compra un dominio, se reevalúa.

- **`security.W003` (middleware de CSRF), solo en `svc-contenido`**: no lo lleva a propósito. Es una API que se autentica únicamente con JWT en el encabezado `Authorization`: no usa sesiones ni cookies, y CSRF solo protege peticiones que dependen de cookies. Los otros tres servicios sí lo tienen.

### Cómo comprobarlo

Con la configuración de producción, en cada servicio Django:

```powershell
docker compose exec -e DJANGO_DEBUG=False -e DJANGO_PROXY_SSL=True -e DJANGO_SSL_REDIRECT=True -e DJANGO_HSTS_SEGUNDOS=31536000 -e DJANGO_HSTS_SUBDOMINIOS=True web python manage.py check --deploy
```

Repetir con `svc-usuarios`, `svc-tienda` y `svc-contenido`. Solo debe quedar el aviso justificado arriba.
