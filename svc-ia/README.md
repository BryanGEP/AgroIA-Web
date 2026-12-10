# svc-ia

Responde preguntas con el agente AgroIA y clasifica imágenes de aguacate (`sano`, `rona`, `antracnosis`). Es un **adaptador** en FastAPI: expone el contrato de AgroIA-Web y lo traduce a la API del contenedor `agente`, que se construye desde el repo [BryanGEP/AgroIA](https://github.com/BryanGEP/AgroIA) (carpeta `svc-agente`, rama `main`). No copia el código del agente: el agente sigue evolucionando en su repo.

- **Puerto local:** 8004 (dentro de Docker escucha en el 8000 y se llama `http://svc-ia:8000`).
- **Datos:** ninguno. No guarda imágenes ni resultados; eso lo hace `svc-contenido`.
- **Documentación de la API:** http://localhost:8004/api/docs/ (Swagger de FastAPI, botón **Authorize**)
- **Salud:** `GET http://localhost:8004/salud/` → `{"estado": "ok"}`

**Desde la Entrega 4 la aplicación usa a svc-ia por eventos**, con el worker `svc-ia-worker` (misma imagen, `python -m app.worker`, [`app/worker.py`](app/worker.py)). La API HTTP sigue igual **por compatibilidad** (Postman, la matriz de accesos y pruebas directas del agente); sus respuestas traen `id` y `estado` (siempre `"listo"`).

```
web ──► svc-contenido ──evento ia-solicitudes──► svc-ia-worker ──HTTP──► agente ──► Groq (LLM)
              ▲                                       │                  └──► agente-db (pgvector)
              └──── svc-contenido-eventos ◄──evento ia-resultados──┘
```

### El worker

- Grupo `svc-ia` sobre `agroia:eventos:ia-solicitudes`, con `IA_WORKER_HILOS` hilos (2): una respuesta tarda hasta 30 s y las preguntas de varios usuarios no se forman en fila. 2 por defecto: con la llave gratuita de Groq, 3 llamadas a la vez provocan `RateLimitError` y respuestas de 11 a 39 s; con una llave de pago se puede subir.
- `ia_pregunta_solicitada` → llama al agente → publica `ia_respuesta_generada` o `ia_respuesta_fallida`. Reintenta (2 veces, 5 y 10 s) el tiempo agotado, la falta de conexión, los 5xx y el 429; al agotarlos publica la fallida con `agente_no_disponible`. Otro 4xx o una respuesta vacía: la fallida con `pregunta_invalida` al momento.
- `diagnostico_solicitado` → lee la copia temporal de la foto en Redis (`agroia:ia:imagen:<solicitud_id>`), comprueba la firma y clasifica con el modelo de visión; publica `diagnostico_generado`, o `diagnostico_fallido` con `modelo_no_disponible` (no hay modelo) o `clasificador_fallo` (la imagen no se puede leer, sin reintentar; o el modelo falla tras los reintentos). Borra la copia en cuanto la procesa. Carga el modelo al arrancar (`worker_iniciado` lleva `modelo_vision`).
- **Idempotencia:** candado `agroia:ia:candado:<solicitud_id>` (`procesando` con vencimiento y después `hecho`, 24 h): la misma solicitud no llama dos veces al agente. Una solicitud vencida no se atiende (`vencida`).
- **Correlación:** hereda la del sobre, así que el resultado sale con la de la petición del navegador. La API valida `X-Correlacion-Id` con un middleware y la incluye en el log `seguridad`.
- **Logs:** nunca la pregunta, el historial ni la respuesta; solo ids, tipos y motivos.
- **Clasificador de prueba:** `IA_CLASIFICADOR_PRUEBA=1`, solo con `DEBUG=True` (si no, no arranca). Resultados deterministas marcados `modelo_version: "prueba-no-es-un-modelo"`; la pantalla dice «Resultado de prueba: no es un diagnóstico real».

El detalle está en [`docs/eventos.md`](../docs/eventos.md#ia-asíncrona).

## Endpoints × rol

| Método | Ruta | Cliente | Admin | Sin token | Sin rol |
| --- | --- | --- | --- | --- | --- |
| POST | `/agente/preguntar/` | ✓ | ✓ | 401 | 403 |
| POST | `/diagnostico/` | ✓ | ✓ | 401 | 403 |
| GET | `/solicitudes/<id>/` | ✓ (propias) | ✓ (todas) | 401 | 403 |
| GET | `/salud/`, `/api/docs/`, `/api/schema/` | público | público | — | — |

### `POST /agente/preguntar/`

```json
// recibe
{"pregunta": "¿Y cada cuánto lo aplico?",
 "historial": [{"rol": "usuario", "texto": "Tengo manchas negras en el fruto."},
               {"rol": "agente", "texto": "Parece antracnosis."}]}
// devuelve
{"id": "b61761e4…", "estado": "listo", "respuesta": "…",
 "fuentes": ["Marroquín-Pimentel (1999), Revista Chapingo Serie Horticultura 5", "…"]}
```

**Traducción a la API del agente** (`app/agente.py`):

| AgroIA-Web | Agente (`POST /chat`) |
| --- | --- |
| `pregunta` | `message` |
| últimas **10** entradas de `historial` | `history`: `{"role": "user" \| "assistant", "content"}`. Con `history` el agente no guarda nada; svc-ia no manda `session_id` (las conversaciones las guarda svc-contenido) |
| `respuesta` | `response` |
| `fuentes` | `fuentes`: referencias de la base de conocimiento del agente que usó para responder. Vacía en saludos, temas no técnicos o si el agente no pudo consultar su base. Solo se aceptan textos; cualquier otra cosa se descarta |

Si el agente no responde, devuelve un error, una respuesta vacía o tarda más de `AGENTE_TIMEOUT` segundos: **503 `agente_no_disponible`**. Nunca se inventa una respuesta. El error se registra en el log sin el texto de la pregunta.

### `POST /diagnostico/`

`multipart/form-data` con `imagen` (JPG o PNG, máximo 5 MB, validada por sus primeros bytes, no por la extensión). Devuelve `{"id", "estado", "clase", "confianza", "probabilidades", "modelo_version"}`; `probabilidades` y `modelo_version` se agregaron al contrato porque svc-contenido los necesita para guardar el diagnóstico.

**Modelo de visión:** `modelos/vision-v1.onnx` (`aguacate-vgg16-v1`: VGG16 entrenado con 3983 fotos de frutos, convertido a ONNX y cuantizado a int8, 14.5 MB), servido con onnxruntime en CPU, sin TensorFlow. `modelos/vision-v1.json` dice el orden de las clases en la salida (`antracnosis`, `sano`, `rona`), la entrada (224×224, RGB, NHWC, de 0 a 1), el redimensionado (directo, NEAREST, como en el entrenamiento), si la salida ya es softmax y el sha256 del `.onnx`. Con las 399 fotos de prueba del notebook: exactitud 0.917; recall 0.93 antracnosis, 0.89 sano y 0.95 roña (`entrenamiento/metricas.json`). Cómo se convirtió y evaluó: [`entrenamiento/README.md`](entrenamiento/README.md).

`ClasificadorOnnx` (`app/vision.py`) verifica el sha256, crea una sola sesión por proceso (los hilos del worker la comparten), gira la foto según su EXIF, la pasa a RGB y la preprocesa como dice el `.json`; las probabilidades van a 4 decimales y suman 1. Responde **503 `modelo_no_disponible`** si el archivo no está o su sha256 no coincide (queda el aviso `modelo_vision_no_disponible` en el log), y **400** si la imagen no se puede leer. No se generan resultados aleatorios ni falsos.

**Quitar el fondo antes de clasificar** (`app/fondo.py` y `app/diagnostico.py`, [avance](../docs/avances/vision-quitar-fondo.md)). El modelo se entrenó con fotos de un solo fruto sobre fondo blanco; en fotos de campo acertaba 17 de 55. Antes de clasificar, como en `deteccion-aguacate/v2`:

1. quita el fondo con **U²-Net (u2netp)** y lo vuelve blanco;
2. recorta a los píxeles que no son blancos, con 5 % de margen;
3. centra el recorte en un lienzo cuadrado blanco;
4. clasifica como dice `vision-v1.json` (224×224 NEAREST, /255).

`app/fondo.py` reproduce la parte de rembg 2.0.87 que hace falta (sesión de U²-Net, normalización y recorte con la máscara) sin instalar rembg, que arrastraría scipy, scikit-image, pymatting y numba y pide `numpy>=2.3`. Se comprobó que da **exactamente** las mismas máscaras e imágenes que rembg 2.0.87 en las 55 fotos de campo (`entrenamiento/comparar_rembg.py`).

- **Resultado no concluyente, nunca 500:** sin aguacate (`sin_objeto`: el objeto ocupa menos del 0.5 % de la foto), si falla U²-Net (`fondo_fallo`) o si falta el modelo de fondo (`sin_modelo_fondo`), `POST /diagnostico/` responde 200 y el worker publica `diagnostico_generado` con `concluyente: false`, su `motivo` y sin clase.
- **Sin umbral de confianza** (`IA_VISION_CONFIANZA_MINIMA=0`): con las fotos de campo la confianza no separa aciertos de errores (con 0.70, 50 % de aciertos arriba y 20 % abajo; con 0.90, 50 % arriba). La pantalla marca todo el diagnóstico como **experimental**.
- **El modelo de U²-Net se descarga en el build** (`Dockerfile`: URL de rembg, sha256 comprobado; si no coincide, el build falla) a `/opt/u2net` (`U2NET_HOME`), fuera del volumen `/app` y legible por el usuario `agroia`. Nunca se descarga al ejecutar. Las pruebas no lo usan: simulan la máscara.
- **Costo** (contenedor con 2 vCPU y 2 GiB, 55 fotos de campo): diagnóstico completo de 4.8 s de mediana (p95 6.0 s), memoria del worker de 182 MB con los dos modelos cargados y un pico de 757 MB; la imagen pesa 668 MB (antes 659 MB).
- El worker deja la **imagen procesada** (JPEG de hasta 512 px) en Redis para que svc-contenido la guarde; `POST /diagnostico/` no la devuelve.

### `GET /solicitudes/<id>/`

Devuelve `{"id", "estado": "listo", "tipo": "agente" | "diagnostico", "creada_en", "resultado"}` al dueño o a un administrador; para cualquier otro, 404. Las solicitudes se guardan **en la memoria del proceso** (las últimas 1000) y se pierden al reiniciar el contenedor. En la Entrega 4 pasarán a Redis, cuando svc-ia responda `pendiente` y publique el resultado como evento. Las peticiones que fallan (503) no generan solicitud.

## Autenticación

svc-ia instala solo el núcleo de `comun` (sin Django ni DRF), para los eventos de `agroia_comun.eventos`. Las clases de autenticación de `comun` son de DRF, así que valida el JWT con PyJWT en `app/seguridad.py`, con las mismas reglas:

- RS256 con la llave pública (`JWT_PUBLIC_KEY_PATH`), emisor `JWT_ISSUER` (`agroia-usuarios` por defecto), `exp` obligatorio, `token_type: "access"` y `user_id` UUID (ver [`docs/contrato-identidad.md`](../docs/contrato-identidad.md)).
- Sin token o token inválido: **401**. Token sin rol válido: **403**. Cada 401 y 403 queda como `acceso_denegado` en el log `seguridad` (`app/eventos.py`, mismo formato que `agroia_comun.seguridad`).
- `AUTH_ACTIVA=False` solo apaga la revisión de rol; el token sigue siendo obligatorio. Solo se acepta con `DEBUG=True` (compose lo toma de `DJANGO_DEBUG`); si no, el servicio no arranca. Con `AUTH_ACTIVA=True` y sin la llave pública, tampoco arranca.
- Mismo formato de errores que los servicios Django. Los errores de validación responden **400** con `campos` (FastAPI usaría 422).

El token sale del login de svc-usuarios (ver el [README raíz](../README.md#iniciar-sesión-y-tokens)); `infra/emitir_token.py` queda solo para pruebas.

## Variables de entorno

| Variable | Uso |
| --- | --- |
| `AUTH_ACTIVA` | Revisión de rol (`True` por defecto) |
| `DEBUG` | Permite `AUTH_ACTIVA=False`; compose lo toma de `DJANGO_DEBUG` |
| `JWT_PUBLIC_KEY_PATH` | Llave pública para validar el JWT |
| `JWT_ISSUER` | Emisor esperado en el claim `iss` (`agroia-usuarios` por defecto; ver `docs/contrato-identidad.md`) |
| `URL_AGENTE` | Dirección del agente (`http://agente:8000`) |
| `AGENTE_TIMEOUT` | Segundos máximos de espera por una respuesta del agente (`45`; el LLM a veces tarda de 20 a 30 s en cualquier pregunta, ver el [README raíz](../README.md#tiempo-de-respuesta-del-agente)) |
| `IA_WORKER_HILOS` | Hilos del worker (`2`; ver arriba por qué) |
| `IA_CLASIFICADOR_PRUEBA` | Clasificador de prueba para el diagnóstico (`False`); solo se acepta con `DEBUG=True` |
| `IA_MODELO_VISION` | Modelo de visión (`modelos/vision-v1.onnx`, con su `.json` al lado); relativa, desde `svc-ia/`. Se carga una vez: tras cambiarlo, reiniciar svc-ia y svc-ia-worker |
| `IA_FONDO_MODELO` | Modelo de U²-Net para quitar el fondo (`u2netp`). Debe estar en `U2NET_HOME`: otro modelo pide reconstruir la imagen con `--build-arg U2NET_MODELO=… U2NET_URL=… U2NET_SHA256=…` |
| `U2NET_HOME` | Carpeta de los modelos de U²-Net (`/opt/u2net`, la pone el `Dockerfile`) |
| `IA_VISION_CONFIANZA_MINIMA` | Confianza mínima para dar un diagnóstico (`0` = desactivado; ver arriba por qué) |
| `EVENTOS_REDIS_URL` y demás `EVENTOS_*` | Eventos; ver [`docs/eventos.md`](../docs/eventos.md#infraestructura) |

Las variables del LLM (`GROQ_API_KEY`, `LLM_PROVIDER`, `LLM_MODEL`) ya no son de svc-ia: van al contenedor `agente`.

## El contenedor `agente`

- Se construye desde `https://github.com/BryanGEP/AgroIA.git#main:svc-agente`. Para tomar cambios nuevos del agente: `docker compose build --no-cache agente`.
- Solo está en la red interna; se publica en `127.0.0.1:8005` para probarlo (`GET /health`, `POST /chat` y su propio chat web en `/`).
- Su API: `POST /chat` `{"message", "history"?, "session_id"?}` → `{"response", "session_id", "fuentes"}`; 503 si el LLM falla. Con `history` (máximo 50 mensajes) el agente no guarda nada.
- El agente responde con herramientas: búsqueda en su base de conocimiento (RAG sobre pgvector), reglas y Teorema de Bayes. Su base vive en el contenedor `agente-db`; ver la ingesta en el [README raíz](../README.md#levantar-el-proyecto-por-primera-vez).

Los dos pendientes que había en el repo AgroIA se resolvieron: el agente ya acepta `history` sin guardar sesiones, y sus dependencias están fijadas con versiones exactas.

## Pruebas y estilo

```bash
docker compose exec svc-ia pytest
docker compose exec svc-ia ruff check .
docker compose exec svc-ia ruff format --check .
```

El agente se simula con `httpx.MockTransport` (respuesta correcta, error, timeout y agente caído) y el clasificador con uno falso inyectado con `dependency_overrides`. `tests/test_vision.py` prueba `ClasificadorOnnx` con una sesión de onnxruntime falsa (nunca carga el modelo real): salida en logits y en softmax, redondeo, preprocesamiento (forma, escala, NCHW, EXIF), imágenes ilegibles, sha256 distinto o archivo inexistente (`None`), y que las clases del `vision-v1.json` real sean las de `CLASES`; las pruebas no llaman a Groq ni a otros contenedores. Las del worker (`tests/test_worker.py`) usan Redis simulado (fakeredis): respuesta correcta, errores que se reintentan y que no, reintentos agotados, idempotencia, vencimiento, que la pregunta y la respuesta no salgan en los logs, varios hilos y el diagnóstico sin modelo, con el clasificador de prueba y con una imagen que no se puede leer. Siempre corren con `AUTH_ACTIVA=True` y un par de llaves generado al vuelo (`conftest.py`, `tests/tokens.py`).

### Entorno virtual local (opcional)

Sirve para el editor y para correr ruff y pytest sin Docker. svc-ia tiene su propio venv. En Windows, con PowerShell y Python 3.12:

```powershell
cd svc-ia
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest
```

Si PowerShell no deja ejecutar `Activate.ps1`, corre una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Licencias de terceros

- **rembg** (Daniel Gatis, licencia MIT): `app/fondo.py` reproduce su sesión de U²-Net y su recorte (versión 2.0.87); la atribución está al inicio del archivo. https://github.com/danielgatis/rembg
- **U²-Net** (Xuebin Qin et al., licencia Apache-2.0): el modelo `u2netp.onnx`, que el `Dockerfile` descarga de las publicaciones de rembg. https://github.com/xuebinqin/U-2-Net
