"""Evalúa svc-ia/modelos/vision-v1.onnx con las fotos de datos/prueba/<clase>/ y guarda
exactitud, precisión, recall, F1 por clase y la matriz de confusión en metricas.json.

Las métricas solo valen con fotos que el modelo no vio al entrenar (ni en validación, que
eligió el mejor checkpoint): el conjunto de prueba del notebook.

Uso (desde svc-ia/entrenamiento, con el venv activo):  python evaluar.py
"""

import datetime
import hashlib
import json

import numpy as np
import onnxruntime as ort

from comun import (
    CLASES_SALIDA,
    RUTA_METADATOS,
    RUTA_METRICAS,
    RUTA_ONNX,
    cargar_imagen,
    fotos_de_prueba,
    usar_utf8,
)

# De una en una, como svc-ia: con cuantización dinámica la escala de las activaciones se
# calcula con todo el lote, así que en lotes el resultado de una foto depende de las demás.
LOTE = 1
EXACTITUD_MINIMA = 0.85
RECALL_MINIMO = 0.80


def main():
    usar_utf8()
    metadatos = json.loads(RUTA_METADATOS.read_text(encoding="utf-8"))
    huella = hashlib.sha256(RUTA_ONNX.read_bytes()).hexdigest()
    if huella != metadatos["sha256"]:
        raise SystemExit(f"{RUTA_ONNX.name} no coincide con el sha256 de {RUTA_METADATOS.name}.")
    clases = metadatos["clases"]
    if tuple(clases) != CLASES_SALIDA:
        raise SystemExit(f"Las clases de {RUTA_METADATOS.name} ({clases}) no son {CLASES_SALIDA}.")
    nombre_entrada = metadatos["entrada"]["nombre"]

    fotos = fotos_de_prueba()
    sesion = ort.InferenceSession(str(RUTA_ONNX), providers=["CPUExecutionProvider"])
    reales = np.array([clases.index(c) for _, c in fotos])
    predichas = []
    for i in range(0, len(fotos), LOTE):
        lote = np.stack([cargar_imagen(r) for r, _ in fotos[i : i + LOTE]])
        predichas.append(sesion.run(None, {nombre_entrada: lote})[0].argmax(axis=1))
        print(f"\r{min(i + LOTE, len(fotos))}/{len(fotos)} fotos", end="", flush=True)
    print()
    predichas = np.concatenate(predichas)

    n = len(clases)
    # Filas: clase real; columnas: clase predicha (en el orden de `clases`).
    matriz = np.zeros((n, n), dtype=int)
    for r, p in zip(reales, predichas, strict=True):
        matriz[r, p] += 1

    por_clase = {}
    for i, clase in enumerate(clases):
        vp = int(matriz[i, i])
        predichas_i = int(matriz[:, i].sum())
        reales_i = int(matriz[i, :].sum())
        precision = vp / predichas_i if predichas_i else 0.0
        recall = vp / reales_i if reales_i else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        por_clase[clase] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "fotos": reales_i,
        }
    exactitud = float(np.trace(matriz) / matriz.sum())
    cumple = exactitud >= EXACTITUD_MINIMA and all(
        m["recall"] >= RECALL_MINIMO and m["fotos"] > 0 for m in por_clase.values()
    )

    metricas = {
        "modelo_version": metadatos["modelo_version"],
        "archivo": RUTA_ONNX.name,
        "sha256": huella,
        "fecha": datetime.date.today().isoformat(),
        "fotos": len(fotos),
        "exactitud": round(exactitud, 4),
        "por_clase": por_clase,
        "matriz_confusion": {
            "clases": clases,
            "filas": "real",
            "columnas": "predicha",
            "valores": matriz.tolist(),
        },
        "criterio": {
            "exactitud_minima": EXACTITUD_MINIMA,
            "recall_minimo_por_clase": RECALL_MINIMO,
            "cumple": cumple,
        },
    }
    RUTA_METRICAS.write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"\nExactitud: {exactitud:.4f} ({len(fotos)} fotos)\n")
    print(f"{'clase':<12} {'precisión':>9} {'recall':>7} {'F1':>7} {'fotos':>6}")
    for clase, m in por_clase.items():
        print(
            f"{clase:<12} {m['precision']:>9.4f} {m['recall']:>7.4f} {m['f1']:>7.4f} "
            f"{m['fotos']:>6}"
        )
    print("\nMatriz de confusión (filas: real, columnas: predicha)")
    print(" " * 13 + "".join(f"{c:>12}" for c in clases))
    for clase, fila in zip(clases, matriz, strict=True):
        print(f"{clase:<13}" + "".join(f"{v:>12}" for v in fila))
    print(
        f"\nCriterio (exactitud >= {EXACTITUD_MINIMA}, recall >= {RECALL_MINIMO} por clase): "
        + ("CUMPLE" if cumple else "NO CUMPLE")
    )
    print(f"Guardado en {RUTA_METRICAS.name}")


if __name__ == "__main__":
    main()
