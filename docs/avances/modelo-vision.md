# Modelo de visión · Conversión, servicio y evaluación con fotos de campo

**Fecha:** 4 de diciembre de 2026 · **Entregable:** Entrega 5 · **Tareas:** BK-19 y BK-18

## Resumen

El modelo del equipo para detectar enfermedades del aguacate (`modeloV4_aguacate.keras`, VGG16 con tres clases: sano, roña y antracnosis) se convirtió a ONNX int8 y ahora lo sirve `svc-ia` con onnxruntime, sin TensorFlow. Con las 399 fotos de prueba del notebook acierta el 91.7 % y cumple el criterio de BK-19. Después (BK-18) se evaluó con 55 fotos de Wikimedia Commons, de otras cámaras y otros lugares: ahí reconoce la roña (13 de 15) pero casi nunca el fruto sano (4 de 40), y en Commons no hay fotos de antracnosis del aguacate con licencia libre. El modelo funciona con fotos parecidas a las del dataset, pero todavía no generaliza a fotos de campo.

## Qué se construyó

### BK-19 parte 1 · Conversión a ONNX (`svc-ia/entrenamiento/`)

| Archivo | Para qué |
| --- | --- |
| `requirements-conversion.txt` | Entorno solo para convertir y evaluar (TensorFlow 2.20.0, Keras 3.13.2, tf2onnx 1.17.0, onnxruntime 1.23.2). No entra en la imagen de `svc-ia`. |
| `comun.py` | Rutas, orden de las clases y el preprocesamiento del notebook (RGB, 224×224 con `nearest`, ×1/255). |
| `inspeccionar.py` | Revisa capas, entrada, salida y orden de las clases del `.keras`. |
| `preparar_prueba.py` | Repite la división del notebook (`random_state=42`) y copia las 399 fotos de prueba a `datos/prueba/<clase>/`. |
| `convertir.py` | Convierte a ONNX (opset 17, entrada `imagen`, lote variable), compara con Keras y cuantiza a int8. Escribe `svc-ia/modelos/vision-v1.json`. |
| `evaluar.py` | Exactitud, precisión, recall, F1 y matriz de confusión; guarda `metricas.json`. |

### BK-19 parte 2 · Servir el modelo en `svc-ia`

- `app/vision.py`: `ClasificadorOnnx` lee `vision-v1.json`, comprueba el sha256 del `.onnx`, preprocesa igual que el entrenamiento (incluido el giro por EXIF) y clasifica de una foto a la vez.
- Variable `IA_MODELO_VISION` (por defecto `modelos/vision-v1.onnx`) en `svc-ia` y `svc-ia-worker`.
- Una imagen que Pillow no puede abrir da 400 en `POST /diagnostico/` y `clasificador_fallo` inmediato en el worker; sin modelo, 503.
- El paso 11 de `infra/prueba_eventos.py` espera el diagnóstico `listo` con el `modelo_version` de `vision-v1.json`.

### BK-18 · Fotos de campo de Wikimedia Commons

| Archivo | Para qué |
| --- | --- |
| `fotos_campo.py` | Busca en la API de Commons (categorías y búsquedas de texto) fotos de frutos de aguacate, lee licencia y autor (`imageinfo` + `extmetadata`) y descarga una miniatura de 1024 px a `datos/campo/<clase>/` (ignorado por git). |
| `fotos_campo.csv` | Va en git: archivo, clase, página de Commons, autor, licencia, URL de la licencia y fecha de consulta de cada foto. |
| `evaluar.py --carpeta campo` | Evalúa con `datos/campo/` y guarda `metricas-campo.json` (con la predicción de cada foto). |

Reglas de `fotos_campo.py`:

- Solo frutos (el `tipo_foto` de `vision-v1.json`).
- Licencias: dominio público, CC0, CC BY y CC BY-SA. Se rechazan GFDL sola, NC y ND.
- Una foto entra a una clase solo si su título, descripción o categorías lo dicen: roña (scab, *Sphaceloma perseae*, *Elsinoë perseae*), antracnosis (anthracnose, *Colletotrichum*) y sano (fruto de aguacate sin ninguna mención de enfermedad, plaga, daño ni podredumbre).
- Se descarta lo que menciona IA generativa, las composiciones con otras frutas, hojas, flores, semillas, ilustraciones, herbario, cortes y platillos.
- Las que mencionan un daño sin decir cuál son dudosas: no se descargan y se listan en `datos/campo/dudosas.csv`.
- Las 40 fotos de sano son una muestra estable (orden del sha256 del título, máximo 5 por autor) de 233 candidatas. Se revisaron a ojo y 32 que pasaron las reglas de texto pero no eran un fruto (plantas en maceta, árboles de lejos, platillos, mercados) quedaron en `EXCLUIDAS_A_MANO`, cada una con su motivo.

## Decisiones técnicas

| Decisión | Motivo |
| --- | --- |
| Cuantización int8 dinámica | El float32 pesa 57.7 MB; el int8, 14.5 MB, sin cambiar ninguna clase en las 20 fotos comparadas. |
| Clasificar de una foto a la vez, también al evaluar | En la cuantización dinámica la escala de las activaciones se calcula con todo el lote: en lote, el resultado de una foto dependía de las demás. |
| Fotos de campo solo de Commons | Decisión del equipo: una sola fuente con licencia y autor verificables por API. |
| Aceptar las 15 fotos de `Category:Avocado scabs` | Son fotos reales de roña con CC0, aunque son de un solo autor y de frutos sueltos, no de huerta. |
| Antracnosis sin fotos de campo | Commons no tiene fotos de antracnosis del aguacate; se deja así y se reporta. |
| Sin porcentajes para una clase con menos de 10 fotos | Con tan pocas, un porcentaje no dice nada. Se reporta «aciertos de total» y tampoco se calcula la exactitud global. |
| `certifi` en `requirements-conversion.txt` | El almacén de certificados de Windows tenía una raíz vencida; con `certifi` la verificación de HTTPS sigue activa. Ya venía instalado con `requests`. |

## Resultados

### BK-19 · Fotos de prueba del notebook (`metricas.json`)

399 fotos que el modelo no vio ni en entrenamiento ni en validación. Exactitud **0.917**; cumple el criterio (exactitud ≥ 0.85 y recall ≥ 0.80 en cada clase).

| Clase | Precisión | Recall | F1 | Fotos |
| --- | --- | --- | --- | --- |
| antracnosis | 0.805 | 0.931 | 0.864 | 102 |
| sano | 0.952 | 0.887 | 0.918 | 177 |
| rona | 0.983 | 0.950 | 0.966 | 120 |

Matriz de confusión (filas: real; columnas: predicha):

| Real \ Predicha | antracnosis | sano | rona |
| --- | --- | --- | --- |
| antracnosis | 95 | 6 | 1 |
| sano | 19 | 157 | 1 |
| rona | 4 | 2 | 114 |

### BK-18 · Fotos de campo de Commons (`metricas-campo.json`)

Consulta del 4 de diciembre de 2026. 55 fotos: 40 de sano (32 autores) y 15 de roña (un autor). **17 aciertos de 55**. No se calcula la exactitud global porque antracnosis tiene menos de 10 fotos.

| Clase | Precisión | Recall | F1 | Fotos |
| --- | --- | --- | --- | --- |
| antracnosis | — | — | — | 0 (sin fotos en Commons: sin porcentajes) |
| sano | 0.800 | 0.100 | 0.178 | 40 |
| rona | 0.406 | 0.867 | 0.553 | 15 |

| Real \ Predicha | antracnosis | sano | rona |
| --- | --- | --- | --- |
| antracnosis | 0 | 0 | 0 |
| sano | 17 | 4 | 19 |
| rona | 1 | 1 | 13 |

Qué se observa:

- De 40 frutos sanos, 17 salen como antracnosis y 19 como roña. Los 4 aciertos son de un solo fruto sobre un fondo liso; las fotos con varios frutos, follaje, cajas o mercados fallan todas.
- La roña se reconoce (13 de 15), pero como el modelo dice «roña» en muchas fotos sanas, su precisión baja a 0.41.
- Las fotos de roña son de un solo autor, de frutos sueltos sobre fondo blanco: no prueban fotos de huerta.
- Antracnosis queda sin evaluar con fotos de campo.

Con las 15 fotos de internet de la parte 2 (`datos/externas/`) había acertado 10. Con fotos de campo el modelo rinde mucho menos que con las del dataset, sobre todo en el fruto sano: un diagnóstico de «enfermo» en una foto de campo no es confiable todavía.

### Fotos dudosas (no se usaron)

| Archivo | Motivo |
| --- | --- |
| [Abacate deteriorado.jpg](https://commons.wikimedia.org/wiki/File:Abacate_deteriorado.jpg) | Dice «deteriorado» sin decir la causa. |
| [Parasite on Persea americana tree.jpg](https://commons.wikimedia.org/wiki/File:Parasite_on_Persea_americana_tree.jpg) | Menciona moho («mold»), no roña ni antracnosis. |
| [Sooty mold on Persea americana.jpg](https://commons.wikimedia.org/wiki/File:Sooty_mold_on_Persea_americana.jpg) | Fumagina («sooty mold»), otra enfermedad. |
| [Ube bekee.jpg](https://commons.wikimedia.org/wiki/File:Ube_bekee.jpg) | Menciona «disease» sin decir cuál. |

## Verificación

| Prueba | Resultado |
| --- | --- |
| Keras contra ONNX float32 (20 fotos) | Diferencia máxima 6e-7 |
| Primeras 384 fotos de prueba con float32 | 352 aciertos (92/99, 147/168, 113/117), igual que el reporte del notebook |
| `evaluar.py` con int8 | Exactitud 0.917; cumple el criterio |
| `svc-ia` contra `evaluar.py` | Mismas clases en las 399 fotos de prueba |
| Flujo completo por el gateway | Diagnóstico `listo` con `modelo_version` `aguacate-vgg16-v1`; `infra/prueba_eventos.py` 6 de 6 |
| `evaluar.py` después de agregar `--carpeta` | `metricas.json` con los mismos valores |
| `fotos_campo.py` | 55 fotos descargadas con licencia aceptada; las 55 revisadas a ojo |
| `evaluar.py --carpeta campo` | 17 aciertos de 55 |

## Problemas encontrados

| Problema | Solución |
| --- | --- |
| Una foto daba una clase distinta en `svc-ia` y en `evaluar.py` | La cuantización dinámica depende del lote. Se evalúa de una foto a la vez, como en `svc-ia`. |
| `CERTIFICATE_VERIFY_FAILED` al llamar a la API de Commons | Raíz vencida en el almacén de Windows. Se usa el paquete de `certifi` sin desactivar la verificación. |
| Muchas fotos con «avocado» en el título no son un fruto (plantas, árboles, platillos) | Filtros por título, descripción y categorías, y revisión a ojo de las 40 de sano con la lista `EXCLUIDAS_A_MANO`. |
| No hay fotos de antracnosis del aguacate en Commons | Se reporta la clase con 0 fotos, sin porcentajes. |

## Commits y Pull Requests

**PR #24 · `feat/modelovision` → `develop`** (BK-19)

| Commit | Título |
| --- | --- |
| `a0b85a0` | feat(ia): convertir el modelo de visión VGG16 a ONNX int8 y evaluarlo |
| `01a16ee` | feat(ia): servir el modelo de visión en svc-ia con onnxruntime |
| `b919496` | docs(ia): documentar el modelo de visión y actualizar Postman y la bitácora |
| `d9d2c15` | test(ia):add infra/prueba_eventos |

**`feat/fotos-campo-enfermedades` → `develop`** (BK-18): pendiente de commit.

## Pendientes y siguiente paso

- Conseguir fotos reales de antracnosis del aguacate con licencia libre (otra fuente o fotos propias en huerta) para evaluar esa clase.
- Reentrenar o ajustar el modelo con fotos de campo (varios frutos, follaje, distinta luz): con las de Commons confunde casi todos los frutos sanos.
- Mientras tanto, la interfaz debería pedir una foto de un solo fruto, de cerca y con fondo liso, que es donde el modelo sí acierta.
