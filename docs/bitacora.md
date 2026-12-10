# Bitácora diaria

Registro de lo que hace cada integrante en cada sesión de trabajo: qué hizo, qué sigue y qué lo bloquea.
Se cargará a Jira como evidencia de los dailies de cada sprint.

## 2026-10-22 · Sprint 2
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** aprobación de decisiones de arquitectura con el equipo; configuración de Claude Code (CLAUDE.md, settings); fase 0 completa (base del monorepo, cinco servicios con `/salud/`, docker-compose verificado).
- **Qué sigue:** fase 2, API de svc-tienda (modelos, CRUD, filtros, carrito y pedidos).
- **Bloqueos:** Docker y Python 3.12 no estaban instalados; se resolvió instalándolos.


## 2026-10-22 · Sprint 2
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** fase 2, API de svc-tienda: catálogo con filtros y paginación, carrito, pedidos con descuento de stock en transacción, pago simulado y estados; validación JWT RS256, permisos por rol y formato de errores en comun; script de tokens de desarrollo; datos de demostración, Swagger y colección de Postman. 144 pruebas en svc-tienda y 26 en comun.
- **Qué sigue:** fase 3: API de svc-contenido (MongoDB) y svc-ia (agente y modelo de visión). Avisar al equipo del endpoint nuevo POST /pedidos/<id>/pagar/.
- **Bloqueos:** Ninguno.


## 2026-10-22 · Sprint 2
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** fase 3: API de svc-contenido en MongoDB (conversaciones con límite de 200 mensajes, diagnósticos con imagen y bitácora, índices al arrancar); svc-ia como adaptador del agente del repo AgroIA, que corre en su propio contenedor construido desde GitHub; diagnóstico con interfaz de clasificador y 503 mientras no haya modelo. Pregunta real verificada a través de svc-ia. 69 pruebas en svc-contenido y 55 en svc-ia.
- **Qué sigue:** svc-usuarios básico (modelo Usuario, registro y perfil, sin login JWT); avisar al equipo de los cambios de contrato; en el repo AgroIA, fijar versiones del agente, aceptar historial y no acumular sesiones.
- **Bloqueos:** Ninguno.


## 2026-10-22 · Sprint 2
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** fase 1 básica de svc-usuarios: modelo Usuario por correo y Direccion con una sola predeterminada, registro con aviso de privacidad, perfil, direcciones, listado del administrador y comando asignar_admin; reinicio solo de usuarios_db para el modelo propio. 71 pruebas en svc-usuarios, sin regresiones en los demás servicios.
- **Qué sigue:** completar calidad de la Entrega 2 (revisión de Swagger y Postman de todos los servicios) y documentar los sprints en Jira.
- **Bloqueos:** Ninguno.


## 2026-10-22 · Sprint 2
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** base visual del gateway web (Tailwind 4 + daisyUI 5 sin Node, tema agroia claro y oscuro, HTMX y Alpine locales, base.html y componentes) y páginas públicas: inicio, catálogo con filtros HTMX que también funciona sin JavaScript, detalle con ficha técnica y aviso de privacidad; reenvío de imágenes desde svc-tienda. Revisado en celular, tableta y escritorio. 45 pruebas en web, sin regresiones.
- **Qué sigue:** revisión final de calidad de la Entrega 2 (Swagger y Postman de todos los servicios) y documentar los sprints en Jira.
- **Bloqueos:** Ninguno.


## 2026-11-18 · Sprint 2
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** revisión final de calidad de la Entrega 2: base de conocimiento del agente en un contenedor propio (agente-db con pgvector) e ingesta repetible; svc-ia manda el historial al agente y devuelve sus fuentes; Swagger con ejemplos y errores documentados en todos los servicios; colección de Postman completa en verde (95 de 95 aserciones, dos corridas); documentación corregida y documento del Entregable 2 con capturas. 418 pruebas en verde.
- **Qué sigue:** documentar los sprints de la Entrega 2 en Jira y fusionar develop en main.
- **Bloqueos:** Ninguno.


## 2026-11-19 · Sprint 3
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** Entrega 3, identidad en svc-usuarios: login con JWT RS256 (access 15 min, refresh 7 días), renovación con rotación y blacklist, logout y logout-todo; correos con plantillas, verificación de correo, recuperación y cambio de contraseña; cambio de rol con registro; límite de intentos con DRF + Redis y bloqueo con django-axes; log de seguridad y registro de 401/403 en todos los servicios. Id de usuario como UUID en todos los servicios, JWT_ISSUER configurable y contrato de identidad con las diferencias con ms-usuarios. Revisión de seguridad con Semgrep, CodeQL y check --deploy, sin hallazgos de gravedad alta; se corrigieron los medios y bajos aplicables. Postman con login automático y carpeta de seguridad. 534 pruebas en verde.
- **Qué sigue:** fase del gateway (sesión, enrutamiento, CORS y pantallas de login, registro y perfil).
- **Bloqueos:** Ninguno.


## 2026-11-20 · Sprint 3
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** gateway web de la Entrega 3: sesión con los JWT guardados en el servidor y renovación automática; proxy /api/<servicio>/ que valida el token antes de reenviar (defensa en dos capas) y pone la IP real del cliente; CORS con rechazo de orígenes no permitidos; CSP estricta sin unsafe-inline ni unsafe-eval (Alpine en su versión CSP); pantallas de login, registro, verificación de correo, recuperación y restablecimiento de contraseña, mi cuenta con direcciones, cambio de contraseña y cierre de sesión. Flujo verificado en el navegador sin violaciones de la CSP. Postman con carpeta Gateway (180 aserciones, 0 fallas en dos corridas). 634 pruebas en verde.
- **Qué sigue:** pantallas protegidas (carrito, checkout, mis pedidos, chat con AgroIA, diagnóstico y panel de administrador).
- **Bloqueos:** Docker Desktop se detuvo dos veces durante la sesión; se reinició sin pérdida de datos.


## 2026-11-20 · Sprint 3
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** pantallas protegidas de la Entrega 3: carrito con contador en el menú, checkout con direcciones y aviso de correo sin verificar, mis pedidos con pago simulado; chat con AgroIA orquestado por el gateway (svc-contenido + svc-ia) con fuentes, reintento y manejo de fallos; diagnóstico con vista previa y flujo listo para el modelo; panel de administrador (productos, categorías, pedidos con transiciones que da svc-tienda y usuarios). Correcciones de seguridad: fotos de diagnóstico solo para su dueño o un administrador, redirección sin validar en el cambio de rol y filtro de Markdown del chat probado contra XSS. Timeout del agente a 45 s. 768 pruebas en verde.
- **Qué sigue:** cierre de la Entrega 3: documento de arquitectura de seguridad y matriz de pruebas de acceso permitido y denegado.
- **Bloqueos:** Ninguno.


## 2026-11-20 · Sprint 3
- **Integrante:** Bryan Gael Esquivel Pérez
- **Qué se hizo:** cierre de la Entrega 3: verificación completa desde cero (10 contenedores, 789 pruebas en verde, Postman sin fallas); matriz de accesos automatizada a través del gateway con 106 de 106 casos correctos (26 permitidos y 80 denegados); análisis estático de todo el código con CodeQL y Semgrep sin hallazgos reales; documento del Entregable 3 con la arquitectura de seguridad, diagramas de secuencia, evidencia y capturas; comandos de desarrollo para limpiar datos de prueba y reiniciar límites; documentación alineada con el código.
- **Qué sigue:** fusionar develop en main (v3.0) y empezar la Entrega 4 (comunicación asíncrona entre microservicios).
- **Bloqueos:** Ninguno.


## 2026-11-22 · Sprint 4

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- Diseño de la comunicación asíncrona: catálogo de eventos, sobre común y diagrama del flujo en `docs/eventos.md`.
- Librería de eventos en `comun` sobre Redis Streams con grupos de consumidores: publicación validada, confirmación, reintentos con espera creciente, reclamo de mensajes colgados, stream de fallidos, reproceso e idempotencia. El núcleo no depende de Django, así que también lo usa `svc-ia`.
- Redis con persistencia (`appendonly`) y `noeviction`; eventos separados de la caché del límite de intentos.
- Primer evento real: `usuario_registrado`, de `svc-usuarios` a la bitácora de `svc-contenido`, con un contenedor consumidor propio (11 contenedores).
- Prueba de punta a punta en Docker (`infra/prueba_eventos.py`): flujo completo, consumidor caído, evento fallido y reproceso, y apagado limpio.

**Qué sigue:**
- Fase 2: eventos de negocio (`correo_verificado`, `rol_cambiado`, eventos de pedidos y `correo_solicitado`) y `correlacion_id` generado por el gateway.

**Bloqueos:** Ninguno.


## 2026-11-22 · Sprint 4

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- Eventos de negocio: `correo_verificado`, `rol_cambiado`, `password_cambiada` y `sesiones_cerradas` (svc-usuarios); `pedido_creado` y `pedido_estado_cambiado` (svc-tienda). Todos se registran en la bitácora de svc-contenido. El pago es una transición más y publica un solo evento.
- Correos de verificación, recuperación y aviso de contraseña en segundo plano con `correo_solicitado` y un consumidor propio (`svc-usuarios-eventos`). El token se genera al procesar y nunca viaja en el evento.
- Riesgo B5 cerrado: la recuperación tarda lo mismo con un correo que existe y con uno que no (15 contra 17 ms; antes, 10 s y 504 contra 57 ms).
- `correlacion_id` de punta a punta: lo genera el gateway, viaja entre servicios y aparece en logs y en la bitácora. Log por petición en el gateway sin tokens.
- Filtros de la bitácora por usuario y correlación; prueba de punta a punta ampliada (37 de 37) y 12 contenedores.

**Qué sigue:**
- Fase 3: IA asíncrona (pregunta y diagnóstico por eventos con svc-ia como worker) y el widget flotante del chat en todas las páginas.

**Bloqueos:** Ninguno.


## 2026-11-24 · Sprint 4

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- IA asíncrona: la pregunta al agente y el diagnóstico por imagen van por eventos. svc-contenido publica la solicitud, el nuevo `svc-ia-worker` la procesa y svc-contenido guarda el resultado en MongoDB. La página consulta el estado con polling de HTMX.
- Reintentos según el tipo de error (2 para la IA), vencimiento de 180 s, «Reintentar» en la interfaz y descarte de respuestas tardías.
- Concurrencia con 2 hilos en el worker y latido en la librería, para que un mensaje no se reclame mientras se procesa. Comprobado con 5 preguntas a la vez, sin entregas de más.
- Límite de preguntas por usuario (10 por minuto y 30 por hora) con contadores atómicos, para que nadie agote la cuota de Groq de todos.
- Diagnóstico con copia temporal de la imagen en Redis y clasificador de prueba solo para desarrollo, marcado en la interfaz.
- Pregunta, historial y respuesta fuera de logs y de fallidos; recorte por tiempo de los streams de IA; comando `descartar`.
- Matriz de la Entrega 4 en `docs/entregable-4/` (154 de 154) y prueba de punta a punta de 62 de 62.

**Qué sigue:**
- Fase 3, segunda parte: widget flotante del chat AgroIA en todas las páginas, con invitación a iniciar sesión para visitantes.

**Bloqueos:** La cuota gratuita de Groq limita las pruebas de concurrencia; se resolvió con 2 hilos y pausas en el script.


## 2026-11-24 · Sprint 4

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- Widget flotante de AgroIA en todas las páginas, basado en el del repo del agente: mascota del aguacate, preguntas sugeridas según la sección, «Reiniciar», «Ver historial completo» y botón «Copiar» (también en /agroia/).
- Usa el mismo flujo asíncrono del chat (polling, «Reintentar», vencida y límite por usuario), con la conversación del widget guardada en la sesión. El polling continúa al cambiar de página con una pregunta pendiente.
- Visitantes: saludo e invitación a iniciar sesión o crear cuenta, con regreso a la página de origen.
- Dictado por voz detrás de un aviso de consentimiento, sonido opcional y cabecera Permissions-Policy.
- Accesibilidad: foco atrapado solo en móvil (pantalla completa), Esc para cerrar y anuncios con aria-live.
- Aviso de privacidad 2026-11 con historial de versiones; la nueva aceptación del aviso queda pendiente para la Entrega 5.
- La matriz de accesos marca aparte las filas en las que el agente no está disponible (cuota de Groq), sin contarlas como falla.

**Qué sigue:**
- Fase 4: cierre de la Entrega 4 (pruebas de integración finales, evidencia con logs, capturas y video, `docs/entregable-4.md` y release v4.0).

**Bloqueos:** La cuota diaria gratuita de Groq se agota con las corridas completas de pruebas.


## 2026-11-24 · Sprint 4

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- Rediseño del frontend con la dirección «Altura»: curvas de nivel de la Meseta Purépecha como elemento gráfico, paleta Bosque, Cáscara y Pulpa sobre el verde aguacate, y tipografía Barlow con escala definida.
- Encabezado y pie nuevos (como componentes), inicio con la conversación de AgroIA en el hero y tarjetas de producto con la «parcela» del color de su categoría.
- Catálogo, detalle, carrito, checkout, pedidos, AgroIA, diagnóstico (selector de foto en español), cuentas y panel de administración (tablas en tarjetas en celular) alineados al diseño.
- Estados vacíos y páginas de error con la mascota; la burbuja de AgroIA se oculta al bajar en celular.
- Contraste AA en 50 pares de color (modo claro y oscuro) y espacios preparados para fotos de ambiente, con su documento de créditos.

**Qué sigue:**
- Mejorar el panel de administración y sus pantallas.
- Después, la fase 4: cierre de la Entrega 4.

**Bloqueos:** Ninguno.


## 2026-11-26 · Sprint 4

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- Resumen del panel de administración: pedidos pendientes y por enviar, ventas de hoy, 7 días y mes (por la nueva fecha `pagado_en`, en hora de México), stock bajo y agotados, usuarios nuevos y últimos pedidos. Si un servicio falla, solo su tarjeta muestra el error.
- Pantalla de bitácora con eventos legibles y filtros por tipo, usuario, correlación, pedido y fechas; tocar una correlación muestra el flujo completo.
- Pantalla de solo lectura del estado de los eventos (streams, grupos, pendientes y fallidos sin datos).
- Mejoras en productos (filtro de existencias, vista previa de foto, editor de ficha técnica), pedidos (búsqueda, fechas, cliente y línea de tiempo), usuarios (detalle y filtros) y categorías.
- Barra lateral en escritorio, menú en móvil y confirmaciones con `<dialog>` en lugar del diálogo nativo.
- Endpoints nuevos solo para administrador en svc-tienda, svc-usuarios y svc-contenido; filtros de fecha compartidos en `comun`.

**Qué sigue:**
- Fase 4: cierre de la Entrega 4 (corrida final, evidencia con logs, capturas y video, `docs/entregable-4.md`, métricas de Scrum y release v4.0).

**Bloqueos:** Ninguno.


## 2026-11-26 · Sprint 4

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- Corrida final de la Entrega 4: 1124 pruebas, Postman (258 aserciones), prueba de punta a punta (62 de 62) y matriz de accesos (186 de 186), todo en verde.
- Evidencia del flujo asíncrono: logs por correlación de una pregunta, de un fallo con reintento y de un flujo de negocio, sin datos sensibles; 13 capturas y un video sin narración.
- `docs/entregable-4.md` con la decisión de Redis Streams, el catálogo y el diagrama de eventos, productores y consumidores, confiabilidad, seguridad, pruebas, evidencia y pendientes de la Entrega 5.
- Propuesta de Scrum del Sprint 4 (7 historias, 63 puntos) y guion del video narrado.

**Qué sigue:**
- Validar los puntos del Sprint 4 con el equipo y grabar el video narrado.
- Release v4.0 y, después, la Entrega 5 (despliegue en Cloud Run y CI/CD).

**Bloqueos:** Ninguno.


## 2026-12-04

**Qué se hizo:**
- BK-19, modelo de visión (partes 1 y 2 de 3). El modelo VGG16 entrenado en Keras se convirtió a ONNX con tf2onnx y se cuantizó a int8: pasó de 57.7 MB a 14.5 MB y va en git. Keras y ONNX en float32 difieren menos de 1e-6.
- Evaluación con las 399 fotos de prueba del notebook, sacadas con la misma división del entrenamiento (la comprueba el reporte del notebook): exactitud 0.917; recall 0.93 antracnosis, 0.89 sano y 0.95 roña. Cumple el criterio (exactitud ≥ 0.85, recall ≥ 0.80).
- svc-ia sirve el modelo con onnxruntime en CPU, sin TensorFlow: verifica el sha256, carga una sola sesión por proceso, preprocesa como en el entrenamiento y gira la foto según su EXIF. Una imagen que no se puede leer da 400 en el endpoint y `clasificador_fallo` al momento en el worker.
- Diagnóstico de punta a punta por el gateway: el resultado guardado en svc-contenido coincide con el de `evaluar.py`. 110 pruebas de svc-ia en verde.
- Dependencias nuevas en svc-ia: onnxruntime, numpy y Pillow.

**Qué sigue:**
- Parte 3 de BK-19: actualizar la documentación (definición técnica, eventos, Postman, README) que todavía dice que no hay modelo.

**Bloqueos:** Ninguno.


## 2026-12-09 · Sprint 5

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- Quitado de fondo con U²-Net (u2netp) en svc-ia antes de clasificar, igual que en el proyecto original de detección: recorta el aguacate y lo centra sobre fondo blanco. Es idéntico a rembg 2.0.87 sin instalarlo completo.
- Aciertos con fotos de campo: de 17 a 26 de 55. La confianza del modelo no separa aciertos de errores, así que no se usa umbral.
- Diagnóstico marcado como «Experimental», con aviso, imagen procesada junto al resultado, sin productos sugeridos y «no concluyente» cuando no hay aguacate o falla el quitado de fondo.
- Imagen procesada guardada en svc-contenido con las mismas reglas de acceso que la foto original.

**Qué sigue:**
- Revisión antes de la nube: configuración de producción, permisos de los contenedores sin root, fotos en WebP, panel de eventos, matriz y Postman.
- Despliegue en Cloud Run.

**Bloqueos:** No se tienen las fotos del dataset ni fotos de campo de antracnosis para completar la medición.

## 2026-12-09 · Sprint 5

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- Archivos en Cloud Storage con django-storages, activados solo por variables de entorno (`ALMACENAMIENTO=gcs` y `GCS_BUCKET`), con bucket privado y autenticación por la cuenta de servicio de Cloud Run. Las fotos de productos se sirven por el gateway y las de diagnóstico solo por el endpoint autenticado.
- Dockerfiles multi-stage: la etapa de producción ya no lleva herramientas de desarrollo (web de 643 a 356 MB; svc-usuarios de 482 a 341 MB).
- Prueba de infra corregida: el compose de producción acepta volúmenes con nombre y solo rechaza montar carpetas del repo.

**Qué sigue:**
- Crear el proyecto en Google Cloud y desplegar.

**Bloqueos:** Ninguno.

## 2026-12-09 · Sprint 5

**Integrante:** Bryan Gael Esquivel Pérez

**Qué se hizo:**
- Despliegue en Google Cloud (proyecto `agroia-web-tecnm`): web, svc-usuarios, svc-tienda, svc-contenido y svc-ia en Cloud Run (solo web pública), y una máquina virtual con PostgreSQL, MongoDB, Redis, el agente, los consumidores de eventos y el worker de IA.
- Fotos en Cloud Storage privado, 16 secretos en Secret Manager, imágenes en Artifact Registry construidas con Cloud Build y firewall sin SSH ni RDP abiertos a internet.
- Datos iniciales con Cloud Run Jobs: catálogo demo y asignación del administrador.
- CD con GitHub Actions al hacer push a main, autenticado con Workload Identity Federation (sin llaves).
- Prueba en la nube: registro y verificación por correo, pedido y pago, eventos por Redis en la bitácora, chat con el agente y diagnóstico por imagen.
- Alerta de presupuesto de 180 MXN; la máquina virtual se apaga cuando no se usa.
- Corrección: la imagen procesada del diagnóstico se sirve con su tipo real.

**Qué sigue:**
- Documento de la Entrega 5, Jira con todos los sprints y demo final.

**Bloqueos:** Ninguno.