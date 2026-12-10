# Modelo de visión · Quitar el fondo antes de clasificar

**Fecha:** 9 de diciembre de 2026 · **Entregable:** Entrega 5 · **Rama:** `feat/vision-quitar-fondo`

## Resumen

El modelo de visión (`aguacate-vgg16-v1`) acierta el 91.7 % con las fotos de prueba del dataset (un fruto sobre fondo blanco), pero solo 17 de 55 con fotos de campo ([avance anterior](modelo-vision.md)). Ahora `svc-ia` hace lo mismo que el prototipo `deteccion-aguacate/v2` antes de clasificar:

1. quita el fondo con **U²-Net (u2netp)** y lo deja blanco;
2. recorta al aguacate con 5 % de margen;
3. centra el recorte en un lienzo cuadrado blanco;
4. después clasifica igual que antes (224×224 NEAREST, /255).

Con las mismas 55 fotos de campo pasa de **17 a 26 aciertos** (sano de 4 a 14 de 40; roña de 13 a 12 de 15). Sigue equivocándose con frecuencia, así que la pantalla marca el diagnóstico como **experimental**, ya **no sugiere productos** y muestra la imagen que analizó el modelo. No hay umbral de confianza: con estas fotos la confianza no separa aciertos de errores. Si no se encuentra un aguacate o falla quitar el fondo, el resultado es **«no concluyente»**, nunca un error 500.

Antracnosis **no se midió con fotos de campo** (Commons no tiene fotos con licencia libre). Las 399 fotos de prueba del dataset con quitar el fondo también quedan pendientes.

## Qué se construyó

### svc-ia

- **`app/fondo.py`** reproduce la parte de **rembg 2.0.87** que hace falta, con su atribución (MIT):
  - la sesión de U²-Net: LANCZOS a 320×320, normalización ImageNet, salida min-max y máscara reescalada con LANCZOS;
  - el recorte con la máscara y el pegado sobre blanco;
  - las funciones de v2 (recortar a lo que no es blanco con 5 % de margen y centrar en un cuadrado).

  No se instaló rembg: arrastraría scipy, scikit-image, pymatting, numba y llvmlite, y pide `numpy>=2.3`, que choca con `numpy==2.1.3` del servicio. Motivos de «no concluyente»:
  - `sin_objeto`: el objeto ocupa menos del 0.5 % de la foto;
  - `fondo_fallo`: U²-Net lanzó una excepción;
  - `sin_modelo_fondo`: el modelo no está en `U2NET_HOME`.
- **`app/diagnostico.py`** junta todo el flujo:
  1. abre la foto (EXIF);
  2. quita el fondo y recorta;
  3. clasifica;
  4. aplica el umbral, que por omisión está apagado;
  5. entrega la imagen procesada como JPEG de hasta 512 px.

  Lo usan el worker y `POST /diagnostico/`.
- **`app/vision.py`** separa `abrir_foto`, `preparar` y `clasificar_imagen`, para clasificar una imagen ya procesada. Además, `ClasificadorOnnx` acepta otra interpolación, solo para medir.
- **Configuración** (`app/config.py`, `.env.example`, `docker-compose.yml`): tres variables nuevas, revisadas al arrancar.
  - `IA_FONDO_MODELO`: `u2netp`.
  - `U2NET_HOME`: `/opt/u2net`.
  - `IA_VISION_CONFIANZA_MINIMA`: `0`, apagado.
- **`Dockerfile`:** descarga `u2netp.onnx` de las publicaciones de rembg **en el build** y comprueba su sha256; si no coincide, el build falla. Lo deja en `/opt/u2net`, fuera del volumen `/app`, con permisos 644 para el usuario `agroia`. Nunca se descarga al ejecutar.
- **Worker:** si el resultado es concluyente, deja la imagen procesada en Redis (`agroia:ia:imagen-procesada:<solicitud_id>`, vence con la solicitud y dura al menos 60 s) antes de publicar `diagnostico_generado` con `imagen_procesada: true`. Si no es concluyente, publica `diagnostico_generado` con `concluyente: false` y su `motivo`, sin clase.
- **`POST /diagnostico/`:** responde 200 con `concluyente`, `motivo` y `preprocesamiento`. Si no es concluyente, `clase`, `confianza` y `probabilidades` van en `null`.

### Contrato del evento (`comun`)

`diagnostico_generado` sigue en la **versión 1**. Los campos nuevos son opcionales: `concluyente`, `motivo` (con sus valores), `preprocesamiento` e `imagen_procesada`. `clase`, `confianza` y `probabilidades` pasan a ser opcionales. Un evento de antes sigue siendo válido y se toma como concluyente. La imagen nunca viaja en el evento.

### svc-contenido

- **`guardar_resultado`** guarda `concluyente`, `motivo` y `preprocesamiento`. Si llega `imagen_procesada: true`, toma la copia de Redis, la guarda con `default_storage` junto a la foto (`diagnosticos/<foto>-procesada.jpg`) y borra la copia. Si otro consumidor ya guardó el resultado, borra el archivo que acaba de crear.
- **`GET /api/v1/diagnosticos/<id>/imagen-procesada/`** sigue las mismas reglas que la foto: dueño o administrador (404 para los demás), `Cache-Control: private` y `nosniff`.
- **Serializer:** `concluyente` (los de antes, true), `motivo`, `preprocesamiento` e `imagen_procesada_url`.
- **La imagen procesada se borra con el diagnóstico:** al fallar o vencer, y con `limpiar_datos_prueba`.

### web

- **Etiqueta «Experimental»** (contorno y texto en `aviso`, que ya tenía AA) en la pantalla de diagnóstico y en cada resultado, con el aviso: «Diagnóstico experimental y orientativo: el modelo todavía se equivoca con frecuencia en fotos de campo. No sustituye la revisión de un profesional». Está en `diagnostico/parciales/_experimental.html`.
- **Sin productos sugeridos:** `DIAGNOSTICO_SUGERIR_PRODUCTOS` vale `False` por omisión y `servicios.sugeridos()` devuelve una lista vacía sin consultar svc-tienda. El código y la plantilla siguen ahí; para reactivarlo basta poner la variable en `True`.
- **Imagen procesada junto al resultado** («Lo que analizó el modelo»). El gateway la sirve en `/diagnostico/<id>/imagen-procesada/` con el token del usuario, como la foto.
- **No concluyente:** «Sin resultado», con el porqué, una invitación a seguir los consejos para una buena foto y el botón «Analizar otra foto». En el historial aparece como «Sin resultado».

### Herramientas de medición (`svc-ia/entrenamiento/`)

- `evaluar.py --fondo … --interpolacion … --en-uso …`: guarda todas las variantes en `metricas-campo.json`. Las fotos no concluyentes cuentan como error. Dice qué clases no se midieron (`clases_no_medidas`).
- `comparar_rembg.py`: compara `app/fondo.py` con rembg 2.0.87 más las funciones de v2.
- `medir_fondo.py`: tiempo por foto y memoria dentro del contenedor.

## Decisiones técnicas

- **u2netp y no u2net.** La regla acordada era usar u2netp salvo que u2net acertara al menos 4 fotos más. u2net acierta 3 más (29 contra 26) y pesa 176 MB contra 4.6 MB. isnet también llega a 29, pero pesa 179 MB y su entrada es de 1024 px; su medición se detuvo por lenta.
- **NEAREST**, la interpolación del entrenamiento (`flow_from_dataframe` sin `interpolation`), y no la bicúbica de v2. Con u2netp, bicúbica da 27 y NEAREST 26: una foto de diferencia no justifica apartarse del entrenamiento.
- **Sin umbral de confianza** (`IA_VISION_CONFIANZA_MINIMA=0`). Con u2netp, el porcentaje de aciertos casi no cambia con la confianza (tabla abajo). Un umbral solo escondería aciertos sin quitar errores. El código del umbral queda (`confianza_baja`) por si un modelo futuro sí separa.
- **Reproducir rembg en lugar de instalarlo:** es una equivalencia exacta comprobada, sin las dependencias pesadas ni el conflicto de numpy.
- **La imagen procesada viaja como copia temporal en Redis**, como la foto de entrada: svc-ia no guarda nada ni toca el almacenamiento de svc-contenido, y en la Entrega 5 el almacenamiento pasa a Cloud Storage sin cambiar el flujo.

## Resultados

### Equivalencia con rembg 2.0.87 (`comparacion-rembg-campo.json`)

Con las 55 fotos de campo, `app/fondo.py` contra rembg más las funciones de v2:

| Modelo | Diferencia máxima de la máscara | Diferencia máxima de la imagen final | Misma clase |
|---|---|---|---|
| u2net | 0 | 0 | 55/55 |
| u2netp | 0 | 0 | 55/55 |
| isnet-general-use | 0 | 0 | 55/55 |

### Fotos de campo (`metricas-campo.json`; 40 sano, 15 roña, 0 antracnosis)

| Variante | Aciertos | Sano | Roña |
|---|---|---|---|
| directo / nearest (antes) | 17/55 | 4/40 | 13/15 |
| directo / bicubic | 20/55 | 6/40 | 14/15 |
| **fondo u2netp / nearest (en uso)** | **26/55** | **14/40** | **12/15** |
| fondo u2netp / bicubic | 27/55 | 14/40 | 13/15 |
| fondo u2net / nearest | 29/55 | 15/40 | 14/15 |
| fondo u2net / bicubic | 26/55 | 12/40 | 14/15 |
| fondo isnet / nearest | 29/55 | 16/40 | 13/15 |
| fondo isnet / bicubic | 29/55 | 15/40 | 14/15 |

- Ninguna foto salió no concluyente.
- Antracnosis **no se midió** con fotos de campo.
- Matriz de confusión de u2netp/nearest (filas reales: antracnosis, sano, roña): `[[0,0,0],[17,14,9],[2,1,12]]`. El error más común es un sano clasificado como antracnosis (17 de 40).
- Muchas fotos «sano» de Commons no se parecen al dataset: varios frutos, canastas, Hass maduro oscuro o variedades moradas. En algunas fotos en el árbol, U²-Net casi borra el fruto.

### Confianza contra aciertos (u2netp / nearest)

| Umbral | Por encima | Por debajo |
|---|---|---|
| 0.60 | 54 fotos, 25 aciertos (46 %) | 1 foto, 1 acierto |
| 0.70 | 50 fotos, 25 aciertos (50 %) | 5 fotos, 1 acierto (20 %) |
| 0.80 | 43 fotos, 22 aciertos (51 %) | 12 fotos, 4 aciertos |
| 0.90 | 40 fotos, 20 aciertos (50 %) | 15 fotos, 6 aciertos |
| 0.95 | 35 fotos, 17 aciertos (49 %) | 20 fotos, 9 aciertos |

Con 0.70, el umbral provisional, se habrían escondido 5 fotos y los aciertos de las que quedan pasarían de 47 % a 50 %. Por eso no hay umbral.

### Costo en el contenedor (`medicion-u2netp.json`)

Contenedor de svc-ia con `--cpus 2 --memory 2g` (lo mínimo previsto para Cloud Run), con las 55 fotos de campo (mediana 1.2 MP, máximo 2.9 MP):

| Medida | u2netp |
|---|---|
| Archivo del modelo | 4.6 MB |
| Carga de la sesión | 1.3 s |
| Quitar el fondo, por foto (mediana / p95) | 3.5 s / 4.5 s |
| Diagnóstico completo, por foto (mediana / p95) | 4.8 s / 6.0 s |
| Memoria con el clasificador cargado | 171 MB |
| Memoria con los dos modelos cargados | 182 MB |
| Pico de memoria al procesar | 757 MB |
| Imagen de svc-ia | 668 MB (antes 659 MB; se estimaba ~664 MB) |

- En el entorno local, sin límite de CPU, un diagnóstico de punta a punta tardó 0.6 s.
- El worker quedó con 708 MB residentes (pico de 736 MB) después de dos diagnósticos reales, dentro de lo medido. **Para Cloud Run conviene 2 GiB en `svc-ia-worker`**: con 1 GiB, el pico (unos 757 MB) deja poco margen.

## Verificación

- **pytest:** web 527, svc-usuarios 215, svc-tienda 265, svc-contenido 172, svc-ia 129, comun 149 e infra 42. Todo pasa. Las pruebas simulan la máscara de U²-Net, así que no descargan nada en el CI.
- **ruff:** `ruff check` y `ruff format --check` limpios en todo el repo.
- **Postman** (Newman, 176 peticiones): 286 de 288 aserciones.
  - Todas las de diagnóstico pasan, incluidas las nuevas: concluyente con `archivos/fruto-sintetico.jpg`, no concluyente con la foto lisa, y la imagen procesada (404 sin ella o ajena, 401 sin token).
  - Las 2 que fallan son de «svc-tienda / Reseñas / Reseñar sin haber recibido el producto → 403». La misma colección marca el pedido del cliente como entregado antes de ese caso. Esta rama no toca svc-tienda ni esas peticiones.
- **Matriz de accesos:** 202 de 202, con la fila nueva de la imagen procesada ajena. Ninguna fila afectada por la cuota de Groq. El reporte se escribió aparte, sin tocar `docs/entregable-4/matriz-accesos.md`.
- **Prueba de punta a punta:** solo el **paso 11** (diagnóstico, sin el agente), 8 de 8:
  - concluyente, con imagen procesada servida como JPEG;
  - 1×1 no concluyente (`sin_objeto`);
  - clasificador de prueba;
  - ninguna copia en Redis.

  **La corrida completa no se hizo por decisión del usuario**: los pasos 8 a 10 gastan la cuota diaria de Groq, que hace falta para probar en la nube.
- **Diagnóstico real en Docker** con fotos de campo, por el gateway:
  - foto de roña: «roña» (99 %);
  - foto de frutos sanos: «antracnosis» (100 %), el tipo de error que justifica la etiqueta «Experimental».

  Las dos son `fondo-u2netp-v1`, con imagen procesada (200, `image/jpeg`) y sin copias en Redis.

## Problemas encontrados

- **Permisos de las carpetas montadas en Docker Desktop.** Esta vez `web/static/css/agroia.css` y `svc-contenido/media/` (y `svc-tienda/media/`) aparecieron como root con permisos 644/755 dentro de los contenedores. Por eso `web` no arrancaba (EACCES al compilar Tailwind) y svc-contenido respondía 500 al guardar fotos. Se arregló en local con `chmod` desde un contenedor como root. Son archivos ignorados por git, así que no cambió nada del repo. Si a alguien más le pasa: `docker compose run --rm --no-deps --user root --entrypoint sh web -c 'chmod 666 /app/static/css/agroia.css'` y `docker compose exec --user root svc-contenido chmod -R a+rwX /app/media`.
- **La medición de u2net no terminó:** se detuvo al decidir por u2netp. Su tiempo y memoria no están medidos; su tamaño sí (176 MB).
- **Las 3 pruebas de svc-ia** que usaban clasificadores falsos con la interfaz vieja (`clasificar(bytes)`) se adaptaron a `clasificar_imagen`. Lo que comprueban no cambió: el formato del contrato, una imagen ilegible da `clasificador_fallo` sin reintentar, y un fallo del modelo se reintenta. La de imagen ilegible ahora espera que el clasificador **no** se llame, porque la foto se rechaza al abrirla.

## Commits y Pull Requests

Sin commits todavía. Mensaje sugerido: `feat(ia): quitar el fondo con U²-Net antes de clasificar y diagnóstico experimental`.

## Pendientes y siguiente paso

- **Las 399 fotos de prueba del dataset con quitar el fondo.** Hacen falta las fotos de `ImagenesAguacate` en `svc-ia/entrenamiento/datos/prueba/` (`preparar_prueba.py`) y después `python evaluar.py --fondo todos --interpolacion ambas --en-uso fondo-u2netp-v1/nearest`. Hasta entonces no se sabe si quitar el fondo empeora el 91.7 % del dataset; `metricas.json` sigue siendo el de la foto directa.
- **Prueba manual de antracnosis** en Docker, pendiente hasta tener fotos del dataset o propias.
- **Fotos de campo propias** del equipo, sobre todo de antracnosis y de frutos sanos en el árbol, para medir lo que Commons no tiene.
- En Cloud Run: dar 2 GiB a `svc-ia-worker` y medir ahí el tiempo por diagnóstico.
- Reactivar los productos sugeridos (`DIAGNOSTICO_SUGERIR_PRODUCTOS=True`) solo cuando el modelo deje de ser experimental.
