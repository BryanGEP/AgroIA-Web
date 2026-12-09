# Despliegue

Notas de despliegue en Google Cloud. Este archivo empieza con lo que ya está decidido y se amplía con ella.

## HTTPS y cookies seguras 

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

## Cuota de Groq 

**Fecha de la decisión:** 9 de diciembre de 2026.

**Problema:** La llave gratuita de Groq tiene un límite de tokens por minuto y una cuota diaria. Las pruebas completas (matriz de seguridad, prueba de eventos) y la demo de la Entrega 5 gastan tokens, y con la llave gratuita el agente puede responder 503 si se agota la cuota.

**Opción elegida (propuesta para revisar con el equipo):** Usar la **llave gratuita** con un **modelo de respaldo** configurable en el repo del agente (BryanGEP/AgroIA). Si el equipo decide usar una llave de pago, se actualizará este documento.

**Cómo funciona la opción elegida:**
- La llave gratuita se sigue usando por defecto.
- Si Groq rechaza una llamada por límite de cuota, el agente puede usar un **modelo de respaldo** configurado con `LLM_PROVIDER` y `LLM_MODEL` en el repo del agente.
- El cambio se hace en el repo del agente, no en este repo.
- `IA_WORKER_HILOS` se mantiene en 2 (el valor actual para la llave gratuita).

**Costo:** 0 (solo la llave gratuita).

**Si el equipo prefiere una llave de pago:**
- Se necesitaría una tarjeta con límite de gasto.
- La llave viviría en Secret Manager (nunca en el repo).
- `IA_WORKER_HILOS` se podría subir (por ejemplo, a 4).
- El costo dependería del uso (Groq cobra por tokens).

**Decisión pendiente:** Confirmar con Bryan e Isis si están de acuerdo con la opción de la llave gratuita con modelo de respaldo, o si prefieren la llave de pago.
