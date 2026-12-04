# Modelo de visión: conversión y evaluación

Scripts para pasar el modelo entrenado en Keras (`original/modeloV4_aguacate.keras`, VGG16) a
ONNX, que es lo que sirve `svc-ia` con onnxruntime en CPU. No se reentrena y TensorFlow no
entra en la imagen de `svc-ia`: solo vive en el venv de esta carpeta.

Nada de esta carpeta se ejecuta dentro de Docker ni entra en `svc-ia/requirements.txt`.

## Qué va en git y qué no

| Ruta | En git | Qué es |
|---|---|---|
| `original/` | no | El `.keras` (160 MB) y el notebook de entrenamiento `Entregable3V4.ipynb` |
| `datos/prueba/<clase>/` | no | Las 399 fotos de prueba del notebook, en `sano/`, `rona/` y `antracnosis/` (`preparar_prueba.py`) |
| `datos/prueba-orden.txt` | no | Esas fotos en el orden de `X_test` del notebook |
| `datos/externas/<clase>/` | no | 15 fotos de internet (5 por clase), solo para revisar a ojo; no cuentan en las métricas |
| `venv/` | no | Entorno virtual con TensorFlow |
| `../modelos/vision-v1-fp32.onnx` | no | Conversión directa en float32 (pasa de 25 MB) |
| `../modelos/vision-v1.onnx` | sí (14.5 MB, int8) | El modelo que sirve `svc-ia` |
| `../modelos/vision-v1.json` | sí | Clases, entrada, preprocesamiento y sha256 del `.onnx` |
| `metricas.json` | sí | Resultado de `evaluar.py` |

El `.keras`, el CSV `Avocado labels 1.csv` y la carpeta `ImagenesAguacate` (3983 fotos) se
piden al equipo (están en el Drive del proyecto, `MachineLearning2026/ProyectoMachineLearning/`).

## Lo que hay que saber del modelo

Sacado del notebook y comprobado con `inspeccionar.py`:

- VGG16 (pesos de ImageNet, bloques 4 y 5 afinados) + GlobalAveragePooling + BatchNorm +
  Dense 512 + Dense 256 + Dense 3 con softmax. 15.1 M de parámetros.
- Guardado con Keras 3.13.2 y TensorFlow 2.20.0.
- Entrada `[lote, 224, 224, 3]`, float32, RGB, NHWC, valores de 0 a 1 (`rescale=1./255`). El
  modelo no normaliza por dentro y **no** usa el `preprocess_input` de VGG16.
- La foto se redimensiona directo a 224x224 (sin conservar la proporción ni recortar), con
  interpolación NEAREST, como `flow_from_dataframe` en validación y prueba.
- Orden de la salida: `LabelEncoder` ordena alfabéticamente las etiquetas del CSV:
  `Anthracnose` (0), `Healthy` (1), `Scab` (2) → `antracnosis`, `sano`, `rona`.
- Fotos de frutos (no hojas): 3983, divididas 80/10/10 con `random_state=42`.
- Cuantización dinámica: la escala de las activaciones se calcula con todo el lote, así que
  el int8 da resultados un poco distintos si se clasifican varias fotos juntas. svc-ia
  clasifica de una en una, y `convertir.py` y `evaluar.py` también.

## Pasos

PowerShell, desde la raíz del repo. Hace falta Python 3.13 (o 3.10 a 3.12).

```powershell
cd svc-ia\entrenamiento
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-conversion.txt
```

Si PowerShell no deja activar el venv:
`Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.

1. Copiar `original\modeloV4_aguacate.keras` (y el notebook) y sacar las fotos de prueba:

   ```powershell
   python preparar_prueba.py --csv "ruta\Avocado labels 1.csv" --imagenes ruta\ImagenesAguacate
   ```

   Repite la división del notebook y copia a `datos\prueba\<clase>\` solo las 399 fotos de
   **prueba**. Comprueba que salgan 3186 / 398 / 399 y que las primeras 384 tengan 99 / 168 /
   117 por clase, como en el notebook. No copia nada si `datos\prueba\` ya tiene fotos.
2. Revisar el modelo: `python inspeccionar.py`
3. Convertir: `python convertir.py --tipo-foto <frutos|hojas|ambos>`
   - Convierte con tf2onnx (opset 17) y compara hasta 20 fotos (mínimo 15): Keras y
     onnxruntime deben diferir menos de 1e-4.
   - Si el float32 pasa de 25 MB, aplica cuantización dinámica int8 y comprueba que la clase
     predicha no cambie en esas fotos.
   - Escribe `..\modelos\vision-v1.onnx` y `..\modelos\vision-v1.json`.
4. Evaluar: `python evaluar.py` → `metricas.json`.
   Criterio para usar el modelo: exactitud de al menos 0.85 y recall de al menos 0.80 en cada
   clase.

## Resultados (4 de diciembre de 2026)

- Conversión: Keras y ONNX en float32 difieren como máximo 6e-7 en 20 fotos de prueba. El
  float32 pesa 57.7 MB; el int8, 14.5 MB, sin cambiar ninguna clase en esas fotos
  (probabilidades a 0.039 como máximo de Keras).
- Con el float32, las primeras 384 fotos de prueba dan 352 aciertos (92/99, 147/168 y
  113/117), igual que el reporte del notebook: la división es la misma.
- `evaluar.py` con el int8 y las 399 fotos de prueba: exactitud 0.917. El error más común
  son 19 frutos sanos clasificados como antracnosis.

| Clase | Precisión | Recall | F1 | Fotos |
|---|---|---|---|---|
| antracnosis | 0.805 | 0.931 | 0.864 | 102 |
| sano | 0.952 | 0.887 | 0.918 | 177 |
| rona | 0.983 | 0.950 | 0.966 | 120 |

Con las 15 fotos de internet de `datos/externas/` acierta 10 y falla en 3 de las 5 de
antracnosis: con fotos de campo muy distintas a las del dataset rinde bastante menos.

Las métricas solo valen con fotos que el modelo no vio: ni las de entrenamiento ni las de
validación (con ellas se eligió el mejor checkpoint).

## Fotos de campo (BK-18)

`python fotos_campo.py` busca en Wikimedia Commons fotos de frutos de aguacate con licencia
libre (dominio público, CC0, CC BY, CC BY-SA), las descarga a `datos/campo/<clase>/` (no va en
git) y escribe `fotos_campo.csv` con la página, el autor y la licencia de cada una. Las dudosas
quedan en `datos/campo/dudosas.csv`. Se puede repetir: no vuelve a bajar lo que ya existe y borra
lo que ya no está en la selección.

`python evaluar.py --carpeta campo` evalúa con esas fotos y guarda `metricas-campo.json`. Una
clase con menos de 10 fotos se reporta como «aciertos de total», sin porcentajes.

Resultado del 4 de diciembre de 2026: 17 aciertos de 55 (sano 4 de 40, roña 13 de 15, sin fotos
de antracnosis en Commons). Detalle en `docs/avances/modelo-vision.md`.
