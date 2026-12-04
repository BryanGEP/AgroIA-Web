# AgroIA-Web Â· DefiniciÃ³n tÃ©cnica

Aprobada el 22 de octubre de 2026 Â· actualizada el 4 de diciembre de 2026 (Entrega 5: versiÃ³n aceptada del aviso de privacidad y endpoint para aceptarla)

## Stack decidido

AgroIA-Web se construye con Django 5.2 LTS y DRF en el backend, y Tailwind + daisyUI + HTMX + Alpine en las plantillas del gateway. Todo corre localmente con Docker Compose.

| Capa | TecnologÃ­a | VersiÃ³n | Para quÃ© |
| --- | --- | --- | --- |
| Lenguaje | Python | 3.12 | Todos los servicios |
| Framework | Django | 5.2 LTS | Gateway y microservicios. Es LTS con soporte hasta abril de 2028; la 6.0 ya saliÃ³ de soporte principal |
| API | Django REST Framework | Ãºltima estable | Endpoints REST de cada servicio |
| DocumentaciÃ³n API | drf-spectacular | Ãºltima estable | Swagger / OpenAPI en `/api/docs/` |
| Filtros | django-filter | Ãºltima estable | Filtros y ordenamiento de listados |
| AutenticaciÃ³n | djangorestframework-simplejwt + django-axes | Ãºltima estable | JWT, blacklist y bloqueo por intentos |
| Base relacional | PostgreSQL | 16 | Usuarios, catÃ¡logo y pedidos |
| Base de documentos | MongoDB + pymongo | 7 | Conversaciones, diagnÃ³sticos y bitÃ¡cora |
| CachÃ© / mensajerÃ­a | Redis | 7 | Throttling (base 0) y eventos con Redis Streams (base 1; ver [`eventos.md`](eventos.md)) |
| Servicio de IA | FastAPI | la del repo AgroIA | Adaptador del agente (contenedor `agente` del repo AgroIA, LangChain + Groq) y modelo de visiÃ³n (VGG16 en ONNX, con onnxruntime en CPU, sin TensorFlow) |
| Estilos | Tailwind CSS + daisyUI | 4.x + 5.x | DiseÃ±o y componentes, sin Node con `django-tailwind-cli` |
| Interactividad | HTMX + django-htmx | 2.x | Actualizar partes de la pÃ¡gina sin recargar |
| Interactividad ligera | Alpine.js | 3.x | MenÃºs, modales, vista previa de imÃ¡genes |
| Pruebas | pytest + pytest-django | Ãºltima estable | Pruebas unitarias y de endpoints |
| Estilo de cÃ³digo | ruff | Ãºltima estable | Linter y formateador |
| Contenedores | Docker + Docker Compose | actual | Levantar todo con `docker compose up` |

Las versiones "Ãºltima estable" se fijan en el `requirements.txt` de cada servicio el dÃ­a que se crea. Nada de Node.js: `django-tailwind-cli` descarga el ejecutable de Tailwind con daisyUI incluido.

Fuentes: [ciclo de soporte de Django](https://versionlog.com/django/), [django-tailwind-cli](https://pypi.org/project/django-tailwind-cli/4.8.1/), [daisyUI sin Node](https://daisyui.com/docs/install/standalone/).

## Arquitectura

```mermaid
flowchart LR
    nav([Navegador]) --> web
    subgraph red["Red interna de Docker"]
        web["web Â· gateway<br/>Django + plantillas"]
        usu["svc-usuarios<br/>Django"]
        tie["svc-tienda<br/>Django"]
        con["svc-contenido<br/>Django"]
        ia["svc-ia<br/>FastAPI"]
        age["agente<br/>repo AgroIA"]
        adb[("agente-db<br/>pgvector Â· conocimiento")]
        pg[("postgres<br/>usuarios_db Â· tienda_db Â· web_db")]
        mo[("mongo<br/>contenido")]
        re[("redis")]
        web -->|HTTP + JWT| usu & tie & con & ia
        ia -->|POST /chat| age
        age -->|RAG| adb
        usu & tie & web --> pg
        con --> mo
        usu & web -.-> re
    end
    age -->|LLM| groq([Groq])
```

El gateway es el Ãºnico punto de entrada: recibe al navegador y reparte cada peticiÃ³n al servicio que corresponde con el JWT del usuario. NingÃºn servicio lee la base de otro.

## Servicios

Son cinco servicios propios, tres procesos de eventos (`svc-contenido-eventos`, `svc-usuarios-eventos` y `svc-ia-worker`), el contenedor `agente` (construido desde el repo AgroIA) con su base de conocimiento `agente-db`, y tres de infraestructura: trece contenedores. CatÃ¡logo y pedidos se juntan en `svc-tienda`, y agente y diagnÃ³stico en `svc-ia`, para no mantener seis servicios en cuatro semanas.

| Servicio | Responsabilidad | Base de datos | Puerto local | Pieza del maestro |
| --- | --- | --- | --- | --- |
| `web` | Gateway: plantillas, sesiÃ³n, enruta al resto y valida JWT (Entrega 3) | sesiones en PostgreSQL `web_db` | 8000 | API Gateway |
| `svc-usuarios` | Registro, login, JWT, recuperaciÃ³n, roles, perfil y direcciones | PostgreSQL `usuarios_db` | 8001 | Identidad y usuarios |
| `svc-tienda` | CategorÃ­as, productos, stock, carrito y pedidos | PostgreSQL `tienda_db` | 8002 | Negocio principal |
| `svc-contenido` | Conversaciones con el agente, historial de diagnÃ³sticos y bitÃ¡cora de actividad | MongoDB `contenido` | 8003 | Datos no estructurados |
| `svc-contenido-eventos` | Consumidor de eventos de svc-contenido (misma imagen, `python manage.py consumir_eventos`): guarda en la bitÃ¡cora, y en la conversaciÃ³n o el diagnÃ³stico lo que responde la IA | MongoDB `contenido` | no se publica | ComunicaciÃ³n asÃ­ncrona |
| `svc-usuarios-eventos` | Consumidor de correos de svc-usuarios (misma imagen, `python manage.py consumir_eventos`): envÃ­a los correos de `correo_solicitado` y genera el token de cada enlace. Monta la llave privada JWT en solo lectura porque la configuraciÃ³n del servicio la exige; no firma tokens | PostgreSQL `usuarios_db` | no se publica | ComunicaciÃ³n asÃ­ncrona |
| `svc-ia` | Adaptador: traduce el contrato al agente y clasifica imÃ¡genes de aguacate (modelo pendiente). Sus endpoints sÃ­ncronos quedan por compatibilidad | ninguna | 8004 | IntegraciÃ³n de IA |
| `svc-ia-worker` | Worker de svc-ia (misma imagen, `python -m app.worker`, `IA_WORKER_HILOS` hilos): atiende las solicitudes de IA que llegan por eventos, llama al agente o al clasificador y publica el resultado | ninguna (Redis para los eventos y la copia temporal de la foto) | no se publica | ComunicaciÃ³n asÃ­ncrona |
| `agente` | Agente conversacional del repo BryanGEP/AgroIA, construido desde GitHub (`main:svc-agente`): LangChain + Groq con herramientas (RAG, reglas y Bayes). Solo red interna | PostgreSQL + pgvector `conocimiento` (en `agente-db`) | 8005 (solo pruebas) | â€” |
| `agente-db` | Base de conocimiento del agente (`pgvector/pgvector:pg16`). Separada de `postgres`: es del agente. Se llena con `docker compose run --rm agente python -m ingesta.cargar` | â€” | no se publica | â€” |
| `postgres` | Un contenedor con una base por servicio | â€” | 5432 | â€” |
| `mongo` | Base de documentos | â€” | 27017 | â€” |
| `redis` | CachÃ© del lÃ­mite de intentos (base 0) y eventos con Redis Streams (base 1), con persistencia AOF | â€” | 6379 | BrÃ³ker de eventos |

**Reglas entre servicios:**

- El navegador solo habla con `web`. NingÃºn servicio interno se publica hacia afuera.
- Cada servicio es dueÃ±o de su base: nadie lee la base de otro. Si necesita un dato, llama a su API.
- Lo que necesita respuesta inmediata va por HTTP sÃ­ncrono, siempre con timeout. Los avisos entre servicios y lo lento van por eventos con Redis Streams: catÃ¡logo, sobre comÃºn, reintentos, fallidos y diagrama en [`eventos.md`](eventos.md). En la Entrega 4: primero `usuario_registrado` (hecho), despuÃ©s los eventos de negocio y, al final, el chat y el diagnÃ³stico (guardar en `svc-contenido` pasa a ser un evento).
- Dentro de Docker, los servicios se llaman por su nombre: `http://svc-tienda:8000`. El puerto local solo sirve para probar desde la computadora.

## Estructura del monorepo

Cada servicio es un proyecto independiente con su propio `requirements.txt`, `Dockerfile` y pruebas. Lo compartido vive en `comun/` y se instala en cada servicio como paquete local.

```text
AgroIA-Web/
â”œâ”€â”€ CLAUDE.md                 # reglas para Claude Code
â”œâ”€â”€ README.md
â”œâ”€â”€ CONTRIBUTING.md
â”œâ”€â”€ docker-compose.yml
â”œâ”€â”€ .env.example
â”œâ”€â”€ .github/
â”œâ”€â”€ docs/                     # entregables y documentaciÃ³n
â”œâ”€â”€ infra/                    # postgres/init.sql, generar_llaves.py
â”œâ”€â”€ comun/                    # paquete compartido: auth JWT, permisos, errores
â”‚   â”œâ”€â”€ pyproject.toml
â”‚   â””â”€â”€ agroia_comun/
â”‚       â”œâ”€â”€ autenticacion.py      # validaciÃ³n del JWT RS256
â”‚       â”œâ”€â”€ configuracion.py      # lectura de la llave pÃºblica y de AUTH_ACTIVA
â”‚       â”œâ”€â”€ permisos.py
â”‚       â”œâ”€â”€ errores.py            # formato comÃºn de errores
â”‚       â”œâ”€â”€ openapi.py            # esquema y ejemplos de error en Swagger
â”‚       â””â”€â”€ pruebas.py            # llaves y tokens para las pruebas
â”œâ”€â”€ web/                      # gateway con plantillas
â”œâ”€â”€ svc-usuarios/
â”œâ”€â”€ svc-tienda/
â”œâ”€â”€ svc-contenido/
â””â”€â”€ svc-ia/                   # FastAPI
```

Estructura interna de un servicio Django (ejemplo `svc-tienda`):

```text
svc-tienda/
â”œâ”€â”€ Dockerfile
â”œâ”€â”€ requirements.txt          # dependencias de ejecuciÃ³n
â”œâ”€â”€ requirements-dev.txt      # pytest, ruff, factory-boy
â”œâ”€â”€ pytest.ini
â”œâ”€â”€ manage.py
â”œâ”€â”€ config/                   # proyecto Django
â”‚   â”œâ”€â”€ settings.py           # lee todo de variables de entorno
â”‚   â””â”€â”€ urls.py               # /api/v1/, /api/docs/, /salud/
â””â”€â”€ apps/
    â”œâ”€â”€ catalogo/
    â”‚   â”œâ”€â”€ models.py
    â”‚   â”œâ”€â”€ serializers.py
    â”‚   â”œâ”€â”€ views.py          # ViewSets
    â”‚   â”œâ”€â”€ filters.py
    â”‚   â”œâ”€â”€ urls.py
    â”‚   â”œâ”€â”€ admin.py
    â”‚   â””â”€â”€ tests/
    â””â”€â”€ pedidos/
```

El gateway `web/` sigue la misma base, con `templates/` (una carpeta por mÃ³dulo y `parciales/` para los fragmentos que devuelve HTMX), `static/css/fuente.css` (entrada de Tailwind) y `clientes/` (un cliente HTTP por servicio).

El agente vive en el repo AgroIA y sigue evolucionando ahÃ­; no se copia su cÃ³digo. Docker Compose construye el contenedor `agente` desde `https://github.com/BryanGEP/AgroIA.git#main:svc-agente` y `svc-ia` lo llama por HTTP, traduciendo el contrato de AgroIA-Web a la API del agente (`POST /chat`). Los cambios del agente se hacen en AgroIA.

## Contratos de API

Los servicios Django exponen `/api/v1/...` (svc-ia es la excepciÃ³n: sus rutas no llevan prefijo, ver su contrato abajo), documentaciÃ³n en `/api/docs/` y un `GET /salud/` que responde `{"estado": "ok"}` para Docker. Los listados usan paginaciÃ³n `?page=` con 20 elementos.

**Formato de errores** (manejador comÃºn en `comun/agroia_comun/errores.py`): `{"error": "codigo_corto", "detalle": "mensaje para el usuario"}`. Los errores de validaciÃ³n agregan `"campos"` con los mensajes por campo:

```json
{"error": "validacion", "detalle": "Revisa los datos enviados.",
 "campos": {"direccion_envio": {"codigo_postal": ["El cÃ³digo postal debe tener 5 dÃ­gitos."]}}}
```

| CÃ³digo | HTTP | CuÃ¡ndo |
| --- | --- | --- |
| `validacion` | 400 | Datos invÃ¡lidos; trae `campos`. En el registro, los casos propios llegan como mensaje del campo: `email` â†’ `email_registrado`, `password_confirmacion` â†’ `password_no_coincide`, `acepto_privacidad` â†’ `privacidad_no_aceptada` |
| `json_invalido` | 400 | El cuerpo no es JSON vÃ¡lido |
| `no_autenticado` | 401 | Falta el token |
| `token_invalido` | 401 | Token con firma, emisor o tipo incorrectos, vencido o con un `user_id` que no es UUID |
| `credenciales_invalidas` | 401 | Login con correo inexistente, contraseÃ±a incorrecta o cuenta desactivada (mismo mensaje) |
| `refresh_invalido` | 401 | Renovar con un refresh vencido, alterado, en blacklist o de una sesiÃ³n cerrada (400 si el logout recibe algo que no es un refresh) |
| `sin_permiso` | 403 | Rol equivocado |
| `email_no_verificado` | 403 | AcciÃ³n que exige correo verificado (crear un pedido) |
| `cuenta_bloqueada_temporalmente` | 403 | 5 logins fallidos con el mismo correo desde la misma IP; 15 minutos |
| `token_expirado`, `enlace_invalido` | 400 | Enlace de verificaciÃ³n vencido (`token_invalido` si se alterÃ³); enlace de recuperaciÃ³n invÃ¡lido, usado o vencido |
| `password_actual_incorrecta`, `password_repetida` | 400 | Cambio de contraseÃ±a |
| `auto_degradacion` | 409 | Un administrador intenta quitarse su propio rol |
| `demasiados_intentos` | 429 | Se rebasÃ³ el lÃ­mite de intentos; trae `Retry-After` |
| `2fa_no_disponible` | 501 | La cuenta tiene 2FA, que todavÃ­a no se implementa |
| `no_encontrado` | 404 | No existe, o no es del usuario (no se revela que existe) |
| `metodo_no_permitido` | 405 | MÃ©todo HTTP no soportado en esa ruta |
| `carrito_vacio` | 400 | Se intenta crear un pedido sin productos en el carrito |
| `stock_insuficiente` | 409 | La cantidad pedida supera el stock disponible |
| `producto_no_disponible` | 409 | El producto o su categorÃ­a estÃ¡n desactivados |
| `transicion_invalida` | 409 | Cambio de estado del pedido no permitido |
| `conversacion_llena` | 409 | La conversaciÃ³n llegÃ³ a 200 mensajes; hay que iniciar otra |
| `agente_no_disponible` | 503 | El agente no respondiÃ³, fallÃ³ o tardÃ³ mÃ¡s que `AGENTE_TIMEOUT` (svc-ia) |
| `modelo_no_disponible` | 503 | El modelo de visiÃ³n no estÃ¡ disponible: falta el archivo de `IA_MODELO_VISION` o su sha256 no coincide con el de su `.json` (svc-ia) |

Los cÃ³digos de negocio (`carrito_vacio` en adelante) se lanzan con `ErrorDeNegocio` desde `servicios.py`; svc-ia, que no usa `comun`, produce los suyos con el mismo formato. Un ObjectId mal formado en svc-contenido responde `no_encontrado` (404), igual que uno inexistente o ajeno.

**`svc-usuarios`** â€” detalle completo en el documento de requerimientos de autenticaciÃ³n y en su [README](../svc-usuarios/README.md#endpoints--rol); el contrato de los tokens estÃ¡ en [`contrato-identidad.md`](contrato-identidad.md).

| MÃ©todo | Ruta | Acceso |
| --- | --- | --- |
| POST | `/auth/registro/` | pÃºblico. Responde `{"id", "email", "mensaje"}`, sin tokens, y envÃ­a el correo de verificaciÃ³n. 5 por hora por IP |
| POST | `/auth/login/` | pÃºblico. `{"access", "refresh", "usuario": {"id", "nombre", "rol", "email_verificado", "version_privacidad", "version_privacidad_vigente", "debe_aceptar_privacidad"}}`. 10 por minuto por IP y bloqueo por correo + IP. Los tres campos del aviso se agregaron en la Entrega 5 |
| POST | `/auth/token/renovar/` | pÃºblico. `{"access", "refresh"}`; rota el refresh |
| POST | `/auth/verificar-correo/`, `/auth/reenviar-verificacion/` | pÃºblico. El reenvÃ­o: 3 por hora por IP y por correo |
| POST | `/auth/recuperar/`, `/auth/restablecer/` | pÃºblico. Recuperar: 3 por hora por IP y por correo |
| POST | `/auth/logout/`, `/auth/logout-todo/`, `/auth/cambiar-password/` | autenticado. Cambiar contraseÃ±a: 5 por hora por usuario |
| POST | `/auth/aceptar-privacidad/` | autenticado. Sin cuerpo: guarda la versiÃ³n vigente del aviso (`VERSION_AVISO_PRIVACIDAD`) y la fecha, y responde el perfil. Si ya tenÃ­a la vigente, 200 sin cambiar nada (conserva la fecha). **Entrega 5** |
| GET, PATCH | `/usuarios/yo/` | autenticado. Solo se editan `nombre`, `apellidos` y `telefono`. Trae `version_privacidad`, `version_privacidad_vigente` y `debe_aceptar_privacidad` (los dos Ãºltimos, Entrega 5), de solo lectura. **Entrega 2** |
| CRUD | `/usuarios/yo/direcciones/` | autenticado, solo las propias (tambiÃ©n el administrador). Una sola predeterminada. **Entrega 2** |
| GET | `/usuarios/` | administrador. Filtros `rol` y `q`. **Entrega 2**. Para el panel ([avance](avances/panel-admin.md)): `email_verificado` (true o false), `desde` (fecha de registro, AAAA-MM-DD, hora de MÃ©xico) e `ids` (hasta 20 UUID separados por comas; 400 si alguno no es UUID o si pasan de 20) |
| GET | `/usuarios/<id>/` | administrador. Los mismos campos que el listado (`UsuarioAdminSerializer`); 404 si no existe o el id no es UUID. Panel |
| PATCH | `/usuarios/<id>/rol/` | administrador. No puede quitarse su propio rol; cada cambio queda en `CambioRol` |

**`svc-tienda`**

| MÃ©todo | Ruta | Acceso | Notas |
| --- | --- | --- | --- |
| GET | `/categorias/` | pÃºblico | Cada categorÃ­a trae `productos` (solo lectura: cuÃ¡ntos tiene, activos e inactivos). Panel |
| POST, PATCH, DELETE | `/categorias/...` | administrador | Borrado lÃ³gico (`activa=False`) |
| GET | `/productos/` | pÃºblico | Filtros: `categoria`, `precio_min`, `precio_max`, `disponible`, `q` (bÃºsqueda), `activo` (solo administrador) y `stock_max` (existencias menores o iguales, para el stock bajo del panel). Orden: `precio`, `nombre`, `creado_en`, `stock` |
| GET | `/productos/<slug>/` | pÃºblico |  |
| POST, PATCH, DELETE | `/productos/...` | administrador | Borrado lÃ³gico (`activo=False`) |
| GET, DELETE | `/carrito/` | autenticado | Ver o vaciar. Un carrito por usuario; se crea al primer uso |
| POST | `/carrito/items/` | autenticado | `{"producto": "<slug>", "cantidad"}`. Si ya estÃ¡, suma; valida stock |
| PATCH, DELETE | `/carrito/items/<id>/` | autenticado | Cambiar cantidad o quitar |
| POST | `/pedidos/` | cliente con correo verificado | Recibe `direccion_envio` y `metodo_pago` (`tarjeta`, `transferencia`, `contra_entrega`; todos simulados). Convierte el carrito en pedido, valida y descuenta stock en una transacciÃ³n. EnvÃ­o `COSTO_ENVIO`, gratis si el subtotal supera `ENVIO_GRATIS_DESDE` |
| GET | `/pedidos/`, `/pedidos/<id>/` | dueÃ±o o administrador | Filtros: `estado`, `id` (nÃºmero exacto), `usuario_id` y `desde` / `hasta` (fecha de creaciÃ³n, AAAA-MM-DD, inclusivos, hora de MÃ©xico). El pedido trae `pagado_en` (ver el modelo) |
| POST | `/pedidos/<id>/pagar/` | cliente dueÃ±o | Pago simulado: `pendiente â†’ pagado`; responde `"pago_simulado": true`. Agregado en la fase 2 |
| PATCH | `/pedidos/<id>/estado/` | administrador | `pendiente â†’ pagado â†’ enviado â†’ entregado`, o `cancelado` desde `pendiente` o `pagado`; el pedido trae `transiciones_permitidas` (solo lectura, vacÃ­a para clientes) con los estados a los que el administrador puede pasarlo; al cancelar se devuelve el stock |
| GET | `/resumen/?umbral=5` | administrador | Inicio del panel. `umbral` de 0 a 1000 (400 `validacion` fuera de rango). Devuelve `fecha` (hoy en MÃ©xico); `pedidos` (`pendientes`, `por_enviar` = pagados); `ventas` de `hoy`, `ultimos_7_dias` y `mes` (`{"total": "texto decimal", "pedidos": n}`: pedidos pagados, enviados o entregados, por `pagado_en`, o por `creado_en` en los pagados antes de que existiera ese campo; `respaldo` dice cuÃ¡ntos y desde cuÃ¡ndo); `stock` (`umbral`, `bajo` y `agotados`, cada uno con `total` y hasta 10 `productos` activos `{slug, nombre, stock}`) y los 5 `ultimos_pedidos` `{id, estado, total, creado_en, usuario_id}`. Los dÃ­as se cuentan en America/Mexico_City aunque la base guarde en UTC |

**`svc-contenido`**

| MÃ©todo | Ruta | Acceso |
| --- | --- | --- |
| GET, POST | `/conversaciones/` | autenticado (solo las propias; tambiÃ©n el administrador) |
| GET, DELETE | `/conversaciones/<id>/` | dueÃ±o (las conversaciones son privadas: el administrador recibe 404) |
| POST | `/conversaciones/<id>/mensajes/` | dueÃ±o. `{"rol": "usuario" \| "agente", "texto", "fuentes"?}`; mÃ¡ximo 200 mensajes (`conversacion_llena`) |
| POST | `/conversaciones/<id>/preguntar/` | dueÃ±o. `{"texto"}` (mÃ¡x. 4000). Guarda la pregunta, publica `ia_pregunta_solicitada` y responde **202** con la solicitud `{"id", "estado": "pendiente", "codigo", "creada_en", "vence_en"}` (`fallido` con `servicio_no_disponible` si no se pudo publicar). 409 `solicitud_en_curso` si ya hay una pendiente; 409 `conversacion_llena`; 429 `demasiados_intentos` al pasar el lÃ­mite por usuario (10 por minuto y 30 por hora, compartido con `reintentar` y `diagnosticos/solicitar`). Entrega 4 |
| POST | `/conversaciones/<id>/reintentar/` | dueÃ±o. Otra solicitud para la Ãºltima pregunta, sin repetirla: **202**. 409 `sin_pregunta_pendiente` si el Ãºltimo mensaje no es una pregunta; 409 `solicitud_en_curso`. Entrega 4 |
| GET | `/conversaciones/<id>/solicitud/` | dueÃ±o (404 para los demÃ¡s, tambiÃ©n el administrador). La solicitud actual; con `listo` trae `respuesta` y `fuentes`, con `fallido` el `codigo`. La vencida (mÃ¡s de `IA_SOLICITUD_VENCE_SEGUNDOS`) se marca `fallido` con `vencida` al leerla. La conversaciÃ³n (`GET /conversaciones/<id>/`) trae tambiÃ©n `solicitud`. Entrega 4 |
| GET, POST | `/diagnosticos/` | autenticado (solo los propios; el administrador lista todos). POST en `multipart`: imagen JPG, PNG o WebP (mÃ¡x. 5 MB) y el resultado de svc-ia |
| POST | `/diagnosticos/solicitar/` | autenticado. Solo la foto en `multipart` (JPG o PNG, mÃ¡x. 5 MB). La guarda, deja el diagnÃ³stico `pendiente` y una copia temporal en Redis, publica `diagnostico_solicitado` y responde **202** con el diagnÃ³stico. Entrega 4 |
| GET | `/diagnosticos/<id>/` | dueÃ±o o administrador. `imagen_url` apunta al endpoint de la foto (`null` si no hay foto). Desde la Entrega 4 trae `estado` (`pendiente`, `listo` o `fallido`), `codigo` y `es_prueba` (true si lo dio el clasificador de prueba). El listado solo muestra los `listo` |
| GET | `/diagnosticos/<id>/imagen/` | dueÃ±o o administrador (404 para los demÃ¡s). Devuelve el archivo con `Cache-Control: private`. Las fotos no se sirven como archivos estÃ¡ticos, ni con `DEBUG=True` |
| GET, POST | `/bitacora/` | administrador. Filtros `tipo`, `desde`, `hasta`. Filtros tambiÃ©n `usuario_id` y `correlacion_id` (UUID) y, para la lÃ­nea de tiempo del panel, `pedido_id` (entero; busca en `datos.pedido_id`, con su Ã­ndice). La llenan los eventos de negocio (cada documento trae `evento_id` y `correlacion_id`); el POST queda para registros manuales |
| GET | `/eventos/estado/` | administrador. Lo mismo que `python -m agroia_comun.eventos estado`: cada stream con su `largo` y sus `grupos` (`pendientes`, `sin_leer`, `consumidores` con `inactivo_ms`), y `fallidos` (`total` y los 10 Ãºltimos con `id`, `fecha`, `tipo`, `grupo`, `stream`, `intentos`, `motivo` y `datos_omitidos`). **Nunca el sobre ni sus datos**, y `motivo` es solo el nombre de la excepciÃ³n (el texto completo, con el comando). 503 `eventos_no_disponible` si Redis no responde. Reprocesar y descartar siguen siendo comandos. Panel |

**`svc-ia`** â€” cada respuesta trae `id` y `estado`. **Desde la Entrega 4 estos endpoints quedan por compatibilidad** (Postman, la matriz y pruebas directas del agente): el chat y el diagnÃ³stico de la aplicaciÃ³n van por eventos con `svc-ia-worker` (ver [`eventos.md`](eventos.md#ia-asÃ­ncrona)).

| MÃ©todo | Ruta | Recibe | Devuelve |
| --- | --- | --- | --- |
| POST | `/agente/preguntar/` | `{"pregunta", "historial": [...]}` | `{"id", "estado": "listo", "respuesta", "fuentes"}` |
| POST | `/diagnostico/` | imagen `multipart`, mÃ¡x. 5 MB, JPG o PNG | `{"id", "estado": "listo", "clase": "sano" \| "rona" \| "antracnosis", "confianza": 0.0â€“1.0, "probabilidades", "modelo_version"}`. Clasifica con el modelo de visiÃ³n (`modelo_version`: `aguacate-vgg16-v1`); `probabilidades` a 4 decimales, suman 1. 400 `validacion` si la imagen no es JPG o PNG, pesa mÃ¡s de 5 MB o no se puede leer; 503 `modelo_no_disponible` si el modelo no estÃ¡ |
| GET | `/solicitudes/<id>/` | â€” | Estado de una solicitud (dueÃ±o o administrador); por ahora siempre `listo`, guardada en memoria del proceso (pendiente de mover a Redis) |

`historial` es una lista de `{"rol": "usuario" | "agente", "texto"}`; svc-ia envÃ­a al agente las Ãºltimas 10 entradas en su campo `history` (el agente no guarda nada cuando lo recibe). `fuentes` son las referencias de la base de conocimiento del agente (RAG) que usÃ³ para responder; va vacÃ­a en saludos o temas no tÃ©cnicos. Si el agente falla: 503 `agente_no_disponible`.

Hasta la Entrega 3, `web` llamaba a `svc-ia` y despuÃ©s guardaba el resultado en `svc-contenido` (la orquestaciÃ³n vivÃ­a en el gateway). **Desde la Entrega 4 la IA es asÃ­ncrona:** web pide a `svc-contenido` (`preguntar` o `diagnosticos/solicitar`, 202); svc-contenido guarda la solicitud y publica el evento; `svc-ia-worker` llama al agente o al clasificador y publica el resultado, y `svc-contenido-eventos` lo guarda. La pantalla consulta el estado con HTMX (cada 2 s, cada 5 s despuÃ©s de 20 s). svc-ia y svc-contenido siguen sin llamarse por HTTP. El detalle, los cÃ³digos de error y la retenciÃ³n en Redis estÃ¡n en [`eventos.md`](eventos.md#ia-asÃ­ncrona).

## Modelo de datos

PostgreSQL guarda lo que necesita integridad y transacciones (usuarios, stock, pedidos). MongoDB guarda lo que crece y cambia de forma (mensajes, resultados de IA, bitÃ¡cora). Entre servicios no hay llaves forÃ¡neas: se guarda el `usuario_id` como UUID (en MongoDB, como texto). Desde la Entrega 3 el `id` del usuario es UUID, igual que en ms-usuarios.

**PostgreSQL Â· `usuarios_db`**

| Tabla | Campos principales |
| --- | --- |
| `Usuario` | `AbstractUser` sin `username`; `id` (UUID), `email` (Ãºnico, es el login), `nombre`, `apellidos`, `telefono`, `rol`, `email_verificado`, `token_version`, `acepto_privacidad_en`, `version_privacidad`, `tiene_2fa`. `AUTH_USER_MODEL = "usuarios.Usuario"`; su `id` es el `user_id` del JWT |
| `Direccion` | `usuario` FK, `alias`, `calle`, `numero`, `colonia`, `municipio`, `estado`, `codigo_postal`, `referencias`, `predeterminada` (una sola por usuario, con `UniqueConstraint` condicional), `creada_en` |
| `Dispositivo2FA`, `CodigoRespaldo` | Ver secciÃ³n 12 del documento de autenticaciÃ³n |

**PostgreSQL Â· `tienda_db`**

| Tabla | Campos principales |
| --- | --- |
| `Categoria` | `nombre`, `slug` (Ãºnico), `descripcion`, `activa` |
| `Producto` | `categoria` FK, `nombre`, `slug` (Ãºnico), `descripcion`, `precio` (Decimal 10,2), `stock` (â‰¥ 0), `unidad` (pieza, kg, litro, costal), `imagen`, `ficha_tecnica` (JSON: dosis, composiciÃ³n, etc.), `activo`, `creado_en` |
| `Carrito` | `usuario_id`, `creado_en`, `actualizado_en` |
| `ItemCarrito` | `carrito` FK, `producto` FK, `cantidad` (> 0); Ãºnico por carrito y producto |
| `Pedido` | `usuario_id`, `estado`, `direccion_envio` (JSON, copia al momento de comprar), `subtotal`, `envio`, `total`, `metodo_pago`, `creado_en`, `pagado_en` (nullable; lo pone `_cambiar_estado_bloqueado` al pasar a pagado, una sola vez y dentro de la transacciÃ³n; Ã­ndice `estado` + `pagado_en`). El evento `pedido_estado_cambiado` no lo lleva: el catÃ¡logo de eventos no cambiÃ³ |
| `ItemPedido` | `pedido` FK, `producto` FK, `nombre_producto` y `precio_unitario` (copias), `cantidad`, `importe` |

Los pedidos copian el nombre, el precio y la direcciÃ³n: si despuÃ©s cambian, el pedido conserva lo que se comprÃ³. La ficha tÃ©cnica variable va como `JSONField` en PostgreSQL para no repartir un producto entre dos bases.

**MongoDB Â· `contenido`**

```json
// conversaciones
{ "_id": ObjectId, "usuario_id": "8d3f6c2a-â€¦", "titulo": "Manchas en hojas",
  "creada_en": ISODate, "actualizada_en": ISODate,
  "mensajes": [ { "rol": "usuario", "texto": "...", "fecha": ISODate },
                { "rol": "agente", "texto": "...", "fuentes": ["..."], "fecha": ISODate,
                  "solicitud_id": "5b8e2f1c-â€¦" } ],
  // Entrega 4: la solicitud a la IA en curso o la Ãºltima (sin colecciÃ³n aparte)
  "solicitud": { "id": "5b8e2f1c-â€¦", "estado": "pendiente" | "listo" | "fallido",
                 "codigo": null, "creada_en": ISODate, "vence_en": ISODate,
                 "actualizada_en": ISODate } }

// diagnosticos
{ "_id": ObjectId, "usuario_id": "8d3f6c2a-â€¦", "imagen": "diagnosticos/<uuid>.png",
  "clase": "antracnosis", "confianza": 0.91,
  "probabilidades": { "sano": 0.03, "rona": 0.06, "antracnosis": 0.91 },
  "modelo_version": "v1", "creado_en": ISODate,
  // Entrega 4: los pedidos por eventos nacen pendientes (sin clase hasta que llega)
  "estado": "pendiente" | "listo" | "fallido", "codigo": null,
  "solicitud": { "id": "â€¦", "vence_en": ISODate } }

// bitacora
{ "_id": ObjectId, "tipo": "pedido_creado", "usuario_id": "8d3f6c2a-â€¦",
  "servicio": "svc-tienda", "datos": { ... }, "fecha": ISODate }
```

Ãndices: `usuario_id` + `actualizada_en` en conversaciones, `usuario_id` + `creado_en` en diagnÃ³sticos, `tipo` + `fecha`, `fecha`, `usuario_id` + `fecha`, `correlacion_id` y `datos.pedido_id` + `fecha` en bitÃ¡cora; los crea `python manage.py crear_indices` al arrancar el contenedor. En diagnÃ³sticos se guarda el nombre del archivo en `default_storage` (`imagen`) y la API calcula `imagen_url`, para que siga funcionando al pasar a Cloud Storage. Los mensajes van dentro de su conversaciÃ³n porque siempre se leen juntos; si una conversaciÃ³n pasa de 200 mensajes, se inicia otra.

## Frontend

El gateway renderiza HTML con plantillas de Django. daisyUI da los componentes, Tailwind ajusta el diseÃ±o, HTMX actualiza partes de la pÃ¡gina y Alpine maneja lo que solo pasa en el navegador.

**QuiÃ©n hace quÃ©:**

| Necesidad | Herramienta | Ejemplo en AgroIA-Web |
| --- | --- | --- |
| Componente estÃ¡ndar | daisyUI | `btn btn-primary`, `card`, `navbar`, `modal`, `alert`, `badge`, `input` |
| Ajuste de diseÃ±o | Tailwind | `grid md:grid-cols-3 gap-6`, `max-w-6xl mx-auto` |
| Algo cambia con datos del servidor | HTMX | Enviar pregunta al agente, agregar al carrito, filtrar productos, paginar |
| Algo cambia solo en el navegador | Alpine | Abrir un menÃº, vista previa de la imagen antes de subirla, mostrar u ocultar contraseÃ±a |

**Reglas:**

1. **Tema propio de daisyUI** llamado `agroia` en `static/css/fuente.css`: primario verde aguacate, secundario cafÃ© tierra, fondo claro. Modo oscuro opcional con el tema `agroia-oscuro`.
2. **Plantilla base Ãºnica** (`templates/base.html`) con navbar, mensajes de Django como `alert` y pie con el aviso de privacidad. Todas las pÃ¡ginas la extienden.
3. **Fragmentos para HTMX** en `templates/<modulo>/parciales/_nombre.html`. La vista revisa `request.htmx` (django-htmx): si es peticiÃ³n HTMX devuelve el parcial; si no, la pÃ¡gina completa.
4. **CSRF en HTMX:** en `base.html`, `<body hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'>`.
5. **Componentes repetidos como `{% include %}`** con parÃ¡metros, en `templates/componentes/`: tarjeta de producto, campo de formulario, paginador, estado vacÃ­o.
6. **Indicadores de carga** en toda peticiÃ³n HTMX que tarde: `hx-indicator` con un `loading` de daisyUI. El agente y el diagnÃ³stico pueden tardar varios segundos.
7. **Responsive desde el inicio:** primero celular, despuÃ©s `md:` y `lg:`. Muchos productores van a entrar desde el telÃ©fono.
8. **HTMX y Alpine se sirven desde `static/vendor/`**, no desde un CDN, para que funcione sin internet en la demo. Las fuentes (Barlow y Barlow Semi Condensed, OFL) tambiÃ©n son locales, en `static/fonts/`.
9. **Accesibilidad mÃ­nima:** cada `input` con `label`, imÃ¡genes con `alt`, contraste del tema revisado.
10. **ImÃ¡genes de otros servicios:** el navegador no alcanza las direcciones internas. El gateway reescribe las URLs de imagen de svc-tienda a `/media/tienda/<ruta>` y esa ruta reenvÃ­a el archivo (solo `productos/` e `image/*`), sin publicar svc-tienda. Con Cloud Storage (Entrega 5) las URLs serÃ¡n pÃºblicas y no se reescriben. Las **fotos de diagnÃ³stico** son datos personales: el gateway las sirve por id en `/diagnostico/<id>/imagen/`, pidiÃ©ndolas a `GET /api/v1/diagnosticos/<id>/imagen/` de svc-contenido con el token del usuario (svc-contenido comprueba que sea el dueÃ±o o un administrador); el gateway no conoce la ruta del archivo.
11. **CSS compilado:** `static/css/agroia.css` se genera a partir de `fuente.css` y no se sube al repo; el contenedor `web` lo compila al arrancar.

**Base visual hecha** (ver `docs/avances/web-base-catalogo.md`): temas `agroia` y `agroia-oscuro`, `base.html`, componentes, inicio, catÃ¡logo con filtros HTMX que tambiÃ©n funciona sin JavaScript, detalle y aviso de privacidad.

**Pantallas hechas en la Entrega 2:** inicio, catÃ¡logo con filtros, detalle de producto y aviso de privacidad.

**Pantallas hechas en la Entrega 3** ([avance](avances/e3-gateway.md)): iniciar sesiÃ³n (`/iniciar-sesion/`), registro, verificar correo (el enlace del correo), reenviar verificaciÃ³n, recuperar y restablecer contraseÃ±a, mi cuenta con direcciones y cambiar contraseÃ±a; menÃº con el nombre del usuario y banner Â«Verifica tu correo para poder comprarÂ».

**Pantallas protegidas de la Entrega 3** ([avance](avances/e3-pantallas.md)): carrito con contador en el menÃº, checkout, mis pedidos con pago simulado, chat con AgroIA (el gateway orquesta svc-contenido y svc-ia), diagnÃ³stico por imagen con historial y panel de administrador (productos, categorÃ­as, pedidos y usuarios). Las respuestas del agente se muestran con el filtro `markdown_seguro`, que escapa el HTML antes de dar formato.

**Panel de administraciÃ³n ampliado (Entrega 4, [avance](avances/panel-admin.md)):** barra lateral (menÃº en celular) con Resumen, Pedidos, Productos, CategorÃ­as, Usuarios, BitÃ¡cora y Eventos. El resumen (`/administracion/`) pide a svc-tienda (`/resumen/`) y a svc-usuarios (`/usuarios/?desde=`) por separado: si uno no responde, solo sus tarjetas muestran el error. La bitÃ¡cora (`/administracion/bitacora/`) muestra un resumen legible de cada evento y filtra por correlaciÃ³n; el estado de los eventos (`/administracion/eventos/`) es de solo lectura y se actualiza con un botÃ³n (HTMX), sin polling. El detalle de usuario (`/administracion/usuarios/<id>/`) y el de pedido enlazan a su bitÃ¡cora; el pedido muestra su lÃ­nea de tiempo. Las acciones que cambian algo piden confirmaciÃ³n con un `<dialog>` propio (componente `confirmar`); sin JavaScript el formulario se envÃ­a sin confirmar. El umbral de stock bajo es `PANEL_UMBRAL_STOCK_BAJO` (web, 5 por omisiÃ³n). Las pÃ¡ginas mantienen el comportamiento del panel: sin sesiÃ³n van al login y con rol cliente vuelven al inicio con Â«No tienes permisoÂ»; los 401 y 403 los responden los servicios y el proxy `/api/`.

**Content-Security-Policy:** el gateway manda `default-src 'self'` sin `unsafe-inline` ni `unsafe-eval`. Por eso Alpine es la versiÃ³n CSP (`@alpinejs/csp` 3.17.4), la lÃ³gica compleja va en `Alpine.data()` en `static/js/componentes.js`, no hay `hx-on` ni scripts o estilos en lÃ­nea, y HTMX corre con `allowEval: false`. `img-src` permite `blob:` para la vista previa de la foto del diagnÃ³stico antes de enviarla (`URL.createObjectURL`). La misma respuesta lleva `Permissions-Policy: microphone=(self), camera=(), geolocation=(), payment=(), usb=()` (el micrÃ³fono solo para el dictado por voz del widget). En `htmx-config`, `style` no estÃ¡ en `attributesToSettle`: al reemplazar un elemento con el mismo id, HTMX copiarÃ­a el `style` en lÃ­nea y la CSP lo bloquea.

**Widget flotante de AgroIA (Entrega 4, [avance](avances/e4-widget-agroia.md)):** burbuja abajo a la derecha en todas las pÃ¡ginas, salvo /agroia/ (el chat completo), las pantallas de acceso, el panel de administraciÃ³n y las pÃ¡ginas de error.

| Ruta del gateway | QuÃ© hace |
| --- | --- |
| `GET /agroia/widget/` | El contenido del panel, con HTMX. Al visitante: el saludo y la invitaciÃ³n a iniciar sesiÃ³n o crear cuenta (con `?next=` a la pÃ¡gina donde estaba), sin llamar a servicios. Al usuario: su conversaciÃ³n del widget, o el saludo con las preguntas sugeridas de la secciÃ³n |
| `POST /agroia/widget/preguntar/` | Pregunta en la conversaciÃ³n del widget (guardada en la sesiÃ³n del gateway y creada con el primer mensaje), con el mismo flujo asÃ­ncrono de /agroia/ (202, polling, Â«ReintentarÂ», vencida, 429) |
| `POST /agroia/widget/reiniciar/` | Empieza otra conversaciÃ³n sin borrar la anterior, que sigue en /agroia/ |

- **Carga diferida:** la pÃ¡gina trae solo la burbuja y el panel vacÃ­o. El contenido se pide la primera vez que se abre, al cargar la pÃ¡gina si estaba abierto (se recuerda por pestaÃ±a) o si hay una pregunta pendiente (marca en la sesiÃ³n), para que el polling siga al cambiar de pÃ¡gina. Cerrado y sin pendiente, no hace peticiones.
- **Comparte con /agroia/** los parciales `_conversacion`, `_formulario`, `_turno`, `_espera`, `_fallida`, `_reintentar` y `mensaje_chat` (con Â«CopiarÂ» en cada respuesta), y las vistas `solicitud` y `reintentar`.
- **Accesibilidad:** en celular el panel ocupa la pantalla y es modal (foco atrapado); en escritorio flota sin ser modal. Esc lo cierra y el foco vuelve a la burbuja.
- **Dictado por voz** (Web Speech API): solo si el navegador la tiene, con un aviso antes del primer uso. El texto se queda en el campo sin enviarse. **Sonido** de aviso al llegar la respuesta (Web Audio, apagado por defecto).

## AutenticaciÃ³n

La implementa el equipo en `svc-usuarios` desde ahora; despuÃ©s se adaptarÃ¡ al mÃ³dulo que arma el grupo. El detalle de cada tarea estÃ¡ en [Requerimientos de autenticaciÃ³n](requerimientos-autenticacion.md).

**CÃ³mo viaja la identidad:**

1. El usuario inicia sesiÃ³n en `web`. El gateway llama a `svc-usuarios`, recibe access y refresh, y los guarda en su sesiÃ³n de servidor.
2. El navegador solo recibe la cookie de sesiÃ³n de Django (`HttpOnly`).
3. En cada peticiÃ³n, el gateway reenvÃ­a `Authorization: Bearer <access>` al servicio que corresponda.
4. Para clientes que no son navegador, el gateway expone el proxy `/api/<servicio>/<ruta>`, que valida el access del encabezado `Authorization` antes de reenviar (primera capa) y nunca usa la sesiÃ³n. Ver [`contrato-identidad.md`](contrato-identidad.md#dos-capas-de-validaciÃ³n).
5. Cada servicio valida la firma RS256 con la llave pÃºblica y el emisor (`JWT_ISSUER`), sin consultar `svc-usuarios`, y lee `user_id` (UUID), `rol` y `email_verificado` del token. Claims, duraciones y lÃ­mites en [`contrato-identidad.md`](contrato-identidad.md).
6. Si el access venciÃ³, el gateway renueva con el refresh y repite la peticiÃ³n.
7. Al reenviar cada peticiÃ³n, el gateway pone en `X-Forwarded-For` la IP real del cliente (la `REMOTE_ADDR` de la conexiÃ³n que recibe) y **no** reenvÃ­a el `X-Forwarded-For` que mande el cliente.

**AdaptaciÃ³n para que no estorbe en la Entrega 2:** las clases de autenticaciÃ³n y permisos se escriben una vez en `comun/` (implementadas en la fase 2) y se controlan con la variable `AUTH_ACTIVA`. Con `True`, aplican JWT y roles. Con `False` se apagan solo las revisiones de rol: un token que llega se valida igual, y los endpoints que necesitan saber quiÃ©n es el usuario (carrito, pedidos) responden 401 sin token. Desde la Entrega 3 los tokens salen del login de `svc-usuarios`; `infra/emitir_token.py` queda solo para pruebas. Su valor por defecto en el cÃ³digo es `True`; solo el `.env` local puede apagarla, y solo junto con `DJANGO_DEBUG=True` (si no, el servicio no arranca). Para la entrega debe estar en `True`.

La autenticaciÃ³n se revisÃ³ con las skills `insecure-defaults` y `static-analysis` de Claude Code el 19 de noviembre de 2026 ([revisiÃ³n](avances/e3-identidad.md#revisiÃ³n-de-seguridad)); al cerrar la Entrega 3 se repitieron Semgrep y CodeQL sobre todo el cÃ³digo ([documento de la entrega](entregable-3.md#evidencia-de-pruebas-de-seguridad)).

## Entorno local

Todo el sistema se levanta con `docker compose up --build` desde la raÃ­z. Cada servicio escucha en el puerto 8000 dentro de su contenedor y se publica en su puerto local (8000â€“8004).

**`docker-compose.yml` debe incluir:**

- Los trece contenedores de la tabla de servicios (incluidos `agente`, `agente-db` y los tres procesos de eventos), en una red interna comÃºn. El modelo de embeddings del agente (~471 MB) se guarda en el volumen `modelos_hf`.
- `postgres` con un script en `infra/postgres/init.sql` que crea `usuarios_db`, `tienda_db` y `web_db` (sesiones del gateway), cada una con su propio usuario (`usuarios`, `tienda`, `web`). Las contraseÃ±as no van en el script: psql las lee del entorno con `\getenv`. Solo corre la primera vez que se crea el volumen; para repetirlo, `docker compose down -v` (borra los datos).
- VolÃºmenes con nombre para PostgreSQL, MongoDB y Redis, para no perder datos al reiniciar. Redis con `--appendonly yes` y `--maxmemory-policy noeviction` (ver [`eventos.md`](eventos.md#infraestructura)).
- Puertos publicados solo en `127.0.0.1` (tambiÃ©n los de las bases): sirven para probar desde la computadora y no quedan visibles en la red.
- `healthcheck` en las bases y `depends_on: condition: service_healthy` en los servicios que las usan.
- CÃ³digo montado como volumen en desarrollo, para que los cambios se vean sin reconstruir la imagen.
- Al arrancar cada servicio Django: `python manage.py migrate` y luego el servidor.

**Variables de entorno** (un solo `.env` en la raÃ­z, documentado en `.env.example`):

| Variable | Ejemplo | Usada por |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | cadena aleatoria larga | servicios Django |
| `DJANGO_DEBUG` | `True` en local | servicios Django |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,web,svc-usuarios,...` | servicios Django |
| `AUTH_ACTIVA` | `True` | todos |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `postgres`, `5432` | usuarios, tienda, web |
| `POSTGRES_SUPERUSER_PASSWORD` | contraseÃ±a de desarrollo | contenedor `postgres` |
| `USUARIOS_DB_PASSWORD`, `TIENDA_DB_PASSWORD`, `WEB_DB_PASSWORD` | contraseÃ±a de desarrollo | `init.sql` y cada servicio |
| `MONGO_URL` | `mongodb://mongo:27017/contenido` | svc-contenido |
| `REDIS_URL` | `redis://redis:6379/0` (cachÃ© del lÃ­mite de intentos) | usuarios (web la recibe, pero hoy no la usa) |
| `EVENTOS_REDIS_URL`, `EVENTOS_MAX_REINTENTOS`, `EVENTOS_ESPERA_BASE` | `redis://redis:6379/1`, `5`, `2` segundos | usuarios, tienda, contenido, los dos consumidores, ia |
| `JWT_PRIVATE_KEY_PATH` / `JWT_PUBLIC_KEY_PATH` | `/run/secrets/jwt_privada.pem` / `/run/secrets/jwt_publica.pem` | usuarios / todos |
| `JWT_ISSUER` | `agroia-usuarios` (emisor de los tokens; ver `contrato-identidad.md`) | todos menos web |
| `URL_SVC_USUARIOS`, `URL_SVC_TIENDA`, `URL_SVC_CONTENIDO`, `URL_SVC_IA` | `http://svc-tienda:8000` | web |
| `SERVICIOS_TIMEOUT`, `IA_TIMEOUT` | `10` y `50` segundos | web |
| `CORS_ALLOWED_ORIGINS` | vacÃ­o (solo el propio gateway); nunca `*` | web |
| `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_TIMEOUT`, `DEFAULT_FROM_EMAIL` | backend de consola en local; `EMAIL_TIMEOUT` 10 s | svc-usuarios y `svc-usuarios-eventos` (el que envÃ­a) |
| `FRONTEND_URL` | `http://localhost:8000` | svc-usuarios (enlaces de correo) |
| `VERSION_AVISO_PRIVACIDAD` | `2026-11` | svc-usuarios (versiÃ³n del aviso que se guarda al registrarse) |
| `COSTO_ENVIO`, `ENVIO_GRATIS_DESDE` | `150.00`, `1500.00` | svc-tienda |
| `GROQ_API_KEY`, `LLM_PROVIDER`, `LLM_MODEL` | llave propia de cada integrante, `groq`, `openai/gpt-oss-120b` | contenedor `agente` |
| `AGENTE_DB_PASSWORD` | contraseÃ±a de desarrollo | `agente` y `agente-db` (base `conocimiento`, usuario `agroia`) |
| `URL_AGENTE`, `AGENTE_TIMEOUT` | `http://agente:8000`, `45` | svc-ia |

Cada servicio Django recibe en su contenedor `POSTGRES_DB`, `POSTGRES_USER` y `POSTGRES_PASSWORD` con los de su propia base; `docker-compose.yml` los traduce desde las variables de arriba, y cada contenedor recibe solo las variables que usa.

Las llaves `.pem` viven en `infra/llaves/`, que estÃ¡ en `.gitignore`. El script `infra/generar_llaves.py` (Python con `cryptography`, funciona igual en Windows y Linux, sin `openssl`) las crea la primera vez y nunca las sobrescribe. `docker-compose.yml` las monta como *secrets* en `/run/secrets/`: la pÃºblica en todos los servicios y la privada solo en `svc-usuarios`.

**Comandos del dÃ­a a dÃ­a:**

```bash
docker compose up --build                       # levantar todo
docker compose exec svc-tienda pytest           # pruebas de un servicio
docker compose exec svc-tienda python manage.py makemigrations
docker compose exec web python manage.py tailwind build
docker compose logs -f svc-ia                   # ver logs de un servicio
```

## Convenciones de cÃ³digo, pruebas y documentaciÃ³n

El cÃ³digo se escribe en espaÃ±ol (modelos, campos, variables, URLs, mensajes) sin acentos ni Ã± en los identificadores: `Direccion`, `rona`, `anio`. Los nombres propios de Django y DRF se quedan en inglÃ©s (`models`, `serializers`, `get_queryset`).

**CÃ³digo:**

- `ruff check` y `ruff format` pasan antes de cada commit; configuraciÃ³n Ãºnica en `ruff.toml` en la raÃ­z, lÃ­nea de 100 caracteres.
- Vistas con `ViewSet` + `router` para CRUD; `APIView` solo para acciones que no son CRUD (login, crear pedido).
- La lÃ³gica de negocio va en `servicios.py` de cada app, no en las vistas ni en los serializers. Ejemplo: `crear_pedido_desde_carrito(usuario_id)`.
- Toda operaciÃ³n que toca stock o dinero va en `transaction.atomic()` y usa `select_for_update()` sobre los productos.
- Dinero siempre en `Decimal`, nunca `float`.
- Nada de secretos en el cÃ³digo: todo sale de variables de entorno.
- Docstring corto en funciones de `servicios.py` y en endpoints no obvios.

**Pruebas** (`pytest` + `pytest-django` + `factory-boy`):

- Cada app tiene `tests/` con `test_modelos.py`, `test_endpoints.py` y, si aplica, `test_servicios.py`.
- Por cada endpoint: el caso correcto, una validaciÃ³n que falla y, con `AUTH_ACTIVA`, el acceso sin token (401) y con rol equivocado (403).
- Las llamadas a otros servicios y al LLM se simulan con `responses` o `unittest.mock`; las pruebas no dependen de que otro contenedor estÃ© arriba.
- `svc-contenido` usa `mongomock` en pruebas.
- Meta: las pruebas de un servicio corren en menos de 30 segundos.

**DocumentaciÃ³n:**

- `drf-spectacular` genera Swagger en `/api/docs/`; cada serializer y endpoint tiene descripciÃ³n y ejemplos con `@extend_schema`. Las respuestas de error solo llevan su descripciÃ³n en la vista: el hook `agroia_comun.openapi.documentar_errores` les agrega el esquema comÃºn y un ejemplo por cÃ³digo. `svc-ia` usa el Swagger que trae FastAPI.
- Cada servicio tiene su `README.md`: quÃ© hace, variables que usa, cÃ³mo correr pruebas y su matriz de endpoints Ã— rol.
- ColecciÃ³n de Postman en `docs/postman/AgroIA-Web.postman_collection.json`, con un entorno `local` y una carpeta por servicio. Se actualiza en el mismo PR que agrega un endpoint.

**Ramas y commits:** igual que en `CONTRIBUTING.md`. Un PR por historia; el PR no se fusiona si fallan `ruff` o `pytest`.

## Trabajo con Claude Code

Un `CLAUDE.md` en la raÃ­z resume este documento en reglas que Claude Code lee al iniciar cada sesiÃ³n, para que los tres obtengan cÃ³digo con la misma estructura. Cada servicio puede tener su propio `CLAUDE.md` corto con lo especÃ­fico (por ejemplo, `svc-ia` explica cÃ³mo cargar el modelo de visiÃ³n).

**Forma de trabajar una historia:**

1. Crear la rama desde `develop` (`feat/...`).
2. Pedirle a Claude Code un plan antes de cÃ³digo, con la skill de planeaciÃ³n de *superpowers*. Revisar el plan y corregirlo.
3. Implementar con pruebas primero (skill de TDD de *superpowers*) para la lÃ³gica de negocio y los endpoints.
4. Correr `ruff` y `pytest` dentro del contenedor del servicio.
5. Revisar el diff completo y hacer el commit y el push a mano. Claude Code no hace commits ni push en este proyecto, y quien hace el PR es responsable del cÃ³digo.

**Skills por tipo de tarea:**

| Tarea | Skill |
| --- | --- |
| Planear una historia o un servicio nuevo | `superpowers` (brainstorming, writing-plans) |
| LÃ³gica de negocio y endpoints | `superpowers` (test-driven-development) |
| Pantallas y componentes | `frontend-design`, `web-design-guidelines` |
| Probar pantallas en un navegador | `webapp-testing` (example-skills) |
| Revisar autenticaciÃ³n y configuraciÃ³n | `insecure-defaults`, `static-analysis` |
| Revisar un PR grande | `differential-review` |
| Revisar dependencias nuevas | `supply-chain-risk-auditor` |
| Documentos de entrega | `docx`, `pdf` |

`vercel-react-best-practices` no aplica, porque no se usa React.

**Contexto que conviene darle a Claude Code** en cada tarea: el servicio y la historia, el contrato del endpoint de este documento y quÃ© debe quedar probado. Pedidos vagos como "haz el carrito" producen cÃ³digo que no respeta los contratos.

## Plan de construcciÃ³n

La fase 0 la hace una sola persona porque todo depende de ella. DespuÃ©s, las fases 1, 2 y 3 pueden ir en paralelo, una por integrante. Jira se documenta al final, como acordÃ³ el equipo.

1. **Fase 0 Â· Base del monorepo.** `CLAUDE.md`, `ruff.toml`, `docker-compose.yml`, `.env.example`, script de llaves, init de PostgreSQL, paquete `comun/` vacÃ­o y el esqueleto de los cinco servicios respondiendo `GET /salud/`. Termina cuando `docker compose up` levanta todo en verde.
2. **Fase 1 Â· Usuarios y entrada.** Hecha en su versiÃ³n bÃ¡sica para la Entrega 2: modelos `Usuario` y `Direccion`, registro con aviso de privacidad, perfil, direcciones, listado del administrador y comando `asignar_admin`. En `web`: Tailwind + daisyUI, tema `agroia` y `base.html`. En la Entrega 3 (19 de noviembre de 2026, [avance](avances/e3-identidad.md)) se completaron envÃ­o de correos, verificaciÃ³n, login, renovaciÃ³n con rotaciÃ³n y blacklist, logout y el cambio de `id` a UUID. Las pantallas de registro, login y perfil se hicieron en la fase del gateway (20 de noviembre de 2026).
3. **Fase 2 Â· Tienda.** Hecha: modelos, CRUD con filtros, bÃºsqueda y paginaciÃ³n, carrito y creaciÃ³n de pedidos con stock. Se adelantÃ³ aquÃ­ la validaciÃ³n RS256 en `comun/` (autenticaciÃ³n, permisos y formato de errores) y el script `infra/emitir_token.py`. Pantallas: catÃ¡logo y detalle en la Entrega 2; carrito, checkout, mis pedidos y panel de administrador en la Entrega 3 ([avance](avances/e3-pantallas.md)).
4. **Fase 3 Â· IA y contenido.** Hecha: `svc-ia` como adaptador del agente del repo AgroIA (contenedor `agente`, con su base de conocimiento) y con la interfaz del clasificador; el modelo de visiÃ³n se integrÃ³ el 4 de diciembre de 2026 (VGG16 entrenado con fotos de frutos, convertido a ONNX y cuantizado a int8; exactitud 0.917 con las 399 fotos de prueba; ver [`svc-ia/entrenamiento/README.md`](../svc-ia/entrenamiento/README.md)); `svc-contenido` con conversaciones, diagnÃ³sticos y bitÃ¡cora. Las pantallas de chat y de diagnÃ³stico se hicieron en la Entrega 3 ([avance](avances/e3-pantallas.md)).
5. **Fase 4 Â· Seguridad completa.** Primera parte hecha el 19 de noviembre de 2026 ([avance](avances/e3-identidad.md)): recuperaciÃ³n y cambio de contraseÃ±a, cambio de rol con registro, revisiÃ³n de `token_version` al renovar, lÃ­mite de intentos (DRF + Redis y django-axes), log de seguridad en todos los servicios y contrato de identidad compatible con ms-usuarios. Segunda parte, la fase del gateway, hecha el 20 de noviembre de 2026 ([avance](avances/e3-gateway.md)): sesiÃ³n con los JWT en el servidor y renovaciÃ³n automÃ¡tica, proxy `/api/<servicio>/` que valida el JWT antes de reenviar, CORS solo para `/api/`, Content-Security-Policy y las pantallas de cuenta. **CondiciÃ³n de seguridad cumplida:** el gateway pone en `X-Forwarded-For` la IP real del cliente (la `REMOTE_ADDR` de la conexiÃ³n que recibe) y **no** reenvÃ­a el `X-Forwarded-For` que mande el cliente; los servicios confÃ­an en el Ãºltimo valor de ese encabezado para el lÃ­mite de intentos, el bloqueo de axes y el log de seguridad (ver [`contrato-identidad.md`](contrato-identidad.md#ip-del-cliente-y-puertos-publicados)). Tercera parte, el mismo dÃ­a ([avance](avances/e3-pantallas.md)): pantallas protegidas, fotos de diagnÃ³stico servidas solo al dueÃ±o o al administrador, y pruebas de XSS del filtro `markdown_seguro`. 2FA y los opcionales solo si sobra tiempo.
6. **Fase 5 Â· Calidad y entrega.** Hecha para la Entrega 2 el 18 de noviembre de 2026: pruebas, Swagger con ejemplos y errores documentados, colecciÃ³n de Postman en verde, READMEs revisados y [documento de la entrega](entregable-2.md). La revisiÃ³n con `insecure-defaults` y `static-analysis` de la autenticaciÃ³n se hizo el 19 de noviembre de 2026 (Semgrep, CodeQL y `check --deploy`; ver la [revisiÃ³n de seguridad](avances/e3-identidad.md#revisiÃ³n-de-seguridad)). Cierre de la Entrega 3 el 20 de noviembre de 2026: verificaciÃ³n desde cero, matriz de accesos automatizada (`infra/matriz_seguridad.py`), Semgrep y CodeQL sobre todo el cÃ³digo y [documento de la entrega](entregable-3.md).
7. **Fase 6 Â· Jira.** Cargar historias, sprints y retrospectivas con lo que realmente se hizo.
8. **Entrega 4 Â· Eventos.** Primera parte hecha el 22 de noviembre de 2026 ([avance](avances/e4-eventos-base.md)): Redis Streams con grupos de consumidores, librerÃ­a `agroia_comun.eventos` (sobre comÃºn, catÃ¡logo, reintentos con espera creciente, fallidos, idempotencia y reproceso), consumidor de svc-contenido en su propio contenedor y el evento `usuario_registrado` de punta a punta. Segunda parte, el mismo dÃ­a ([avance](avances/e4-eventos-negocio.md)): eventos de negocio de svc-usuarios y svc-tienda hacia la bitÃ¡cora, correos en segundo plano con su propio consumidor (cierra el riesgo B5), `X-Correlacion-Id` de punta a punta y filtros de la bitÃ¡cora por usuario y correlaciÃ³n. Tercera parte, el mismo dÃ­a ([avance](avances/e4-ia-asincrona.md)): chat y diagnÃ³stico asÃ­ncronos con `svc-ia-worker`, reintentos y polÃ­tica por stream, latido para no reprocesar lo que sigue en curso, fallidos sin datos no registrables, retenciÃ³n de 24 h en los streams de la IA, clasificador de prueba solo en desarrollo y correlaciÃ³n en svc-ia. Cuarta parte, el 24 de noviembre de 2026 ([avance](avances/e4-widget-agroia.md)): el widget flotante de AgroIA en todas las pÃ¡ginas, con el mismo flujo asÃ­ncrono, dictado por voz detrÃ¡s de un aviso y `Permissions-Policy`. El 26 de noviembre de 2026, el panel de administraciÃ³n ampliado ([avance](avances/panel-admin.md)): resumen, bitÃ¡cora legible, estado de los eventos, detalle de usuario, `pagado_en` en el pedido y endpoints de administrador nuevos en los tres servicios.
9. **Entrega 5 Â· Despliegue.** Solo se publica `web` (los puertos 8001 a 8005 y los de las bases quedan para desarrollo). AdemÃ¡s de Cloud Storage para las imÃ¡genes, quedan pendientes de la revisiÃ³n de seguridad de la Entrega 3: contenedores que no corran como root; gunicorn (Django) y uvicorn sin `--reload` (svc-ia) en lugar de los servidores de desarrollo; contraseÃ±a y TLS en Redis y MongoDB; opciones de HTTPS y cookies seguras (`SECURE_HSTS_SECONDS`, `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, que hoy reporta `check --deploy`; nota: web ya tiene las cookies seguras atadas a DEBUG), y SMTP real para los correos (con `DJANGO_DEBUG=False` svc-usuarios ya no arranca con el backend de consola). **Volver a aceptar el aviso de privacidad** (pendiente desde la fase 1; el aviso subiÃ³ a la versiÃ³n 2026-11 en la Entrega 4 y hoy la versiÃ³n solo se guarda al registrarse, asÃ­ que los usuarios existentes conservan la 2026-10 sin que se les pida aceptar la nueva):
   - **svc-usuarios:** hecho el 4 de diciembre de 2026 (BK-12). El login y `/usuarios/yo/` traen `version_privacidad`, `version_privacidad_vigente` y `debe_aceptar_privacidad`, y `POST /auth/aceptar-privacidad/` guarda la versiÃ³n vigente y la fecha.
   - **web:** al iniciar sesiÃ³n, si la versiÃ³n del usuario no es la vigente, una pantalla Â«Actualizamos el aviso de privacidadÂ» con el resumen del cambio, el enlace al historial y Â«AceptarÂ», y un middleware que lleve ahÃ­ al usuario mientras no la acepte.
   - **QuÃ© pasa si no la acepta:** decidido el 3 de diciembre de 2026 (fila Â«Aviso de privacidad no aceptadoÂ» en [Decisiones tomadas](#decisiones-tomadas)).
   - **`cargar_usuarios_demo`:** hecho el 4 de diciembre de 2026 (BK-12); las cuentas demo quedan con la versiÃ³n vigente y su fecha.

## Decisiones tomadas

El equipo aprobÃ³ estas decisiones el 22 de octubre de 2026. En el documento de la Entrega 2 van en una secciÃ³n de "ajustes a la arquitectura" respecto al Entregable 1.

| DecisiÃ³n | QuÃ© se hace | Por quÃ© |
| --- | --- | --- |
| Servicios fusionados | CatÃ¡logo y pedidos en `svc-tienda`; agente y diagnÃ³stico en `svc-ia` | Crear un pedido descuenta stock en la misma transacciÃ³n; separarlos obligarÃ­a a una transacciÃ³n distribuida. Agente y visiÃ³n comparten dependencias y despliegue |
| Ficha tÃ©cnica | `JSONField` en PostgreSQL | MongoDB queda para conversaciones, diagnÃ³sticos y bitÃ¡cora, que son los datos que realmente crecen y cambian de forma |
| `svc-ia` | FastAPI como adaptador: el agente corre en su propio contenedor, construido desde el repo AgroIA, y svc-ia traduce el contrato (decisiÃ³n revisada en la fase 3) | El agente sigue evolucionando en su repo sin copias que se desincronicen. Valida el JWT con PyJWT, porque las clases de `comun/` son de DRF |
| Proveedor del LLM | El que ya usa el agente | Llave solo en `.env` y lÃ­mite de gasto en la cuenta del proveedor |
| Pago | Simulado: botÃ³n "Pagar" que marca el pedido como `pagado`, con etiqueta visible "pago simulado" | Ninguna entrega califica pagos |
| ImÃ¡genes | Volumen local, siempre con `STORAGES` y `default_storage` de Django, nunca rutas a mano | En la Entrega 5 se pasa a Cloud Storage con `django-storages` cambiando solo la configuraciÃ³n. Las imÃ¡genes de diagnÃ³stico las guarda `svc-contenido`; `svc-ia` no guarda nada |
| Roles | Solo `cliente` y `administrador` | No hay funciones que requieran otro rol; agregar uno despuÃ©s es una migraciÃ³n pequeÃ±a |
| Commits y push | Siempre manuales, por cada integrante | Claude Code no ejecuta `git commit` ni `git push` en este proyecto |
| BrÃ³ker de eventos (Entrega 4, 22 de noviembre de 2026) | Redis Streams con un grupo de consumidores por servicio; librerÃ­a propia en `comun` para reintentos, fallidos, idempotencia y reproceso; svc-ia instala solo el nÃºcleo de `comun` (sin Django) | No pierde eventos si un consumidor estÃ¡ caÃ­do, confirma cada uno y permite que varios servicios escuchen el mismo evento, sin dependencias nuevas. Pub/sub pierde mensajes; Celery y RQ son colas de tareas para un solo destinatario. ComparaciÃ³n completa en [`eventos.md`](eventos.md) |
| Aviso de privacidad no aceptado (Entrega 5, 3 de diciembre de 2026, responsable: Isis) | Mientras no acepte la versiÃ³n vigente, el usuario solo puede ver el aviso, aceptarlo, cerrar sesiÃ³n, descargar sus datos y pedir la cancelaciÃ³n de su cuenta (estas dos llegan con BK-67). Cualquier otra pÃ¡gina lo lleva a la pantalla Â«Actualizamos el aviso de privacidadÂ» (BK-13). Rutas del gateway que quedan libres: `/aviso-de-privacidad/`, la pantalla de aceptaciÃ³n de BK-13, `/cerrar-sesion/`, los estÃ¡ticos (`/static/`) y los archivos de media (`/media/`), y las rutas de BK-67 cuando existan. Sus pedidos, direcciones y diagnÃ³sticos no se tocan: siguen ahÃ­ cuando acepte | El aviso nuevo no puede aplicarse a datos nuevos sin aceptaciÃ³n, pero el usuario debe poder ejercer sus derechos ARCO sin aceptarlo |
