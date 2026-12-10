# Despliegue en Google Cloud (Entrega 5)

AgroIA Web está desplegado en el proyecto **`agroia-web-tecnm`** de Google Cloud, región `us-central1`.

**Sitio:** https://web-479655467518.us-central1.run.app

## Arquitectura

| Dónde | Qué | Acceso |
|---|---|---|
| **Cloud Run** | `web` (gateway) | Pública, única entrada desde internet |
| **Cloud Run** | `svc-usuarios`, `svc-tienda`, `svc-contenido`, `svc-ia` | Solo tráfico interno (`--ingress=internal`) |
| **Máquina virtual** `agroia-vm` (`e2-standard-2`, 8 GB, IP privada fija `10.128.0.10`) | PostgreSQL, base del agente (pgvector), MongoDB, Redis, el agente, los tres consumidores de eventos, el relevo del outbox y `svc-ia-worker` | Solo red privada (VPC) |
| **Cloud Storage** `agroia-web-tecnm-archivos` | Fotos de productos y de diagnóstico | Privado; se sirven por el gateway |
| **Secret Manager** | 16 secretos (contraseñas, llaves JWT, `DJANGO_SECRET_KEY`, Groq, SMTP, URL de Redis y MongoDB) | Solo la cuenta de servicio `agroia-app` |
| **Artifact Registry** `agroia` | Imágenes de los seis contenedores | — |

### Por qué los consumidores, el worker y el agente van en la máquina virtual

Cloud Run cobra y escala por petición HTTP y apaga las instancias sin tráfico. Los consumidores de
eventos y `svc-ia-worker` no atienden HTTP: leen Redis todo el tiempo, así que en Cloud Run
necesitarían instancias siempre encendidas con CPU asignada, que es lo más caro. En la máquina
virtual corren junto a Redis y las bases con las **mismas imágenes** de Artifact Registry.

El agente también va ahí: es el componente que gasta la cuota de Groq, y así nunca queda expuesto a
internet. `svc-ia` (Cloud Run) lo alcanza por la IP privada y el worker por la red de Docker.

PostgreSQL, MongoDB y Redis son autogestionados en la máquina virtual (el PDF lo permite: «servidor
independiente con Postgres», Redis «autogestionado»). Cloud SQL y Memorystore costarían varias veces más.

### Red y seguridad

- Cloud Run sale a la VPC con **Direct VPC egress** (sin conector). `web` usa `--vpc-egress=all-traffic`
  para que sus llamadas a los servicios internos cuenten como tráfico interno.
- Firewall: sin SSH ni RDP abiertos a internet; SSH solo por IAP (`35.235.240.0/20`). Las reglas
  de entrada de la VM solo permiten la red interna `10.128.0.0/9` y SSH por IAP (confirmado), así
  que los puertos que publica `infra/gcp/vm.override.yml` (PostgreSQL 5432, MongoDB 27017,
  Redis 6379 y el agente 8005) no quedan expuestos a internet. MongoDB y Redis tienen contraseña.
- La llave privada del JWT queda en la VM con dueño `agroia` (uid y gid 1000, el usuario de las
  imágenes) y permisos 600; la pública, 644 (`arranque-vm.sh`).
- El remitente de los correos (`DEFAULT_FROM_EMAIL`) se arma con la cuenta del secreto
  `smtp-usuario`: ninguna dirección queda escrita en el repo.
- La subred tiene **Private Google Access**.
- Los servicios internos aceptan peticiones sin token de Google (`--allow-unauthenticated`), pero solo
  desde la VPC (`--ingress=internal`); la autenticación de usuarios sigue siendo el JWT del proyecto.
- Las llaves JWT se montan como archivos desde Secret Manager (`/secretos/jwt-publica/jwt.pem`,
  `/secretos/jwt-privada/jwt.pem`).
- Correo: Gmail con contraseña de aplicación (`smtp-usuario`, `smtp-password`). Revocarla al terminar
  el semestre.

## Máquina virtual

Al encender, el script `infra/gcp/arranque-vm.sh` (metadato `startup-script`):

1. instala Docker si falta y manda los logs de los contenedores a Cloud Logging;
2. clona el repo en el commit del metadato `commit`;
3. escribe `.env` y las llaves JWT leyendo Secret Manager (nada de esto va al repo);
4. baja las imágenes y levanta los nueve contenedores con
   `docker compose -f docker-compose.yml -f infra/gcp/vm.override.yml`;
5. la primera vez carga la base de conocimiento del agente (71 fragmentos).

**Encender y apagar** (lo único que cobra por hora; apágala cuando no se use):

```bash
gcloud compute instances start agroia-vm --zone=us-central1-a --project=agroia-web-tecnm
gcloud compute instances stop  agroia-vm --zone=us-central1-a --project=agroia-web-tecnm
```

Tarda unos 3 minutos en tener todo arriba. Con la máquina apagada el sitio abre, pero falla todo lo que
usa las bases.

## CI/CD

- **CI** (`.github/workflows/ci.yml`): ruff, pytest y pip-audit en cada PR.
- **CD** (`.github/workflows/despliegue.yml`): al hacer push a `main`, construye las cinco imágenes,
  las sube a Artifact Registry y actualiza cada servicio de Cloud Run con la imagen nueva.
  La configuración (variables y secretos) ya vive en Cloud Run y no cambia.
- GitHub se autentica **sin llaves** con Workload Identity Federation: pool `github`, proveedor
  `agroia-web`, restringido al repositorio `BryanGEP/AgroIA-Web`, con la cuenta de servicio
  `agroia-deploy` (roles: Cloud Run Developer, Artifact Registry Writer y actuar como `agroia-app`).
- Los consumidores de la máquina virtual usan la etiqueta `latest`: toman la versión nueva al
  reiniciar la máquina.

## Datos iniciales (Cloud Run Jobs)

Se corren una vez con la misma imagen y configuración que su servicio:

```bash
gcloud run jobs execute tienda-datos-demo      --region=us-central1 --project=agroia-web-tecnm --wait
gcloud run jobs execute usuarios-asignar-admin --region=us-central1 --project=agroia-web-tecnm --wait
```

`tienda-datos-demo` carga 5 categorías y 20 productos con sus fotos. `usuarios-asignar-admin` hace
administrador a la cuenta del secreto `smtp-usuario`. Las cuentas demo con contraseñas débiles
(`cargar_usuarios_demo`) no existen en producción.

## Costos y alertas

- Alerta de presupuesto: **180 MXN al mes** (unos 10 USD), con avisos al 50, 90 y 100 % y al pronóstico.
  Avisa, pero no detiene el gasto.
- La máquina virtual cobra unos 1.20 MXN por hora encendida; su disco, unos 25 MXN al mes aunque esté
  apagada. Cloud Run, Storage, Secret Manager y Artifact Registry caben casi por completo en el nivel
  gratuito.
- **Al terminar el semestre, borrar el proyecto completo**:
  `gcloud projects delete agroia-web-tecnm`.

## Prueba en la nube (9 de diciembre de 2026)

| Flujo | Resultado |
|---|---|
| Registro y verificación por correo (Gmail) | Correcto |
| Pedido, pago simulado y cambio de estado por el administrador | Correcto; cada paso en la bitácora |
| Comunicación asíncrona por Redis | Correcta: 7 eventos procesados por los consumidores de la máquina virtual |
| Chat con AgroIA (Cloud Run → Redis → worker → agente → Groq) | Correcto, con fuentes |
| Diagnóstico por imagen (quitado de fondo y modelo) | Correcto; detalle pendiente: la imagen procesada no se muestra en el gateway |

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
