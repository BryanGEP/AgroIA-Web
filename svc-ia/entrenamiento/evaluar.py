"""Evalúa svc-ia/modelos/vision-v1.onnx y guarda exactitud, precisión, recall, F1 por clase
y la matriz de confusión.

--carpeta prueba (por defecto): datos/prueba/<clase>/, el conjunto de prueba del notebook (fotos
que el modelo no vio al entrenar ni en validación). Resultado en metricas.json, con el criterio
de BK-19 (exactitud >= 0.85 y recall >= 0.80 por clase).

--carpeta campo: datos/campo/<clase>/, fotos de Wikimedia Commons (fotos_campo.py), de otras
cámaras y otros lugares. Resultado en metricas-campo.json, sin criterio: sirve para ver cómo
generaliza el modelo. Una clase con menos de 10 fotos se reporta solo como «aciertos de total»,
sin porcentajes; si alguna clase tiene menos de 10, la exactitud global tampoco se calcula.

Uso (desde svc-ia/entrenamiento, con el venv activo):
    python evaluar.py                  # prueba
    python evaluar.py --carpeta campo
"""

import argparse
import datetime
import hashlib
import json

import numpy as np
import onnxruntime as ort

from comun import (
    CLASES_SALIDA,
    DIR_CAMPO,
    DIR_PRUEBA,
    RUTA_METADATOS,
    RUTA_METRICAS,
    RUTA_METRICAS_CAMPO,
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
MIN_FOTOS_POR_CLASE = 10  # con menos, un porcentaje no dice nada (1 foto = 0 % o 100 %)
CARPETAS = {"prueba": (DIR_PRUEBA, RUTA_METRICAS), "campo": (DIR_CAMPO, RUTA_METRICAS_CAMPO)}


def main():
    usar_utf8()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--carpeta", choices=CARPETAS, default="prueba")
    args = parser.parse_args()
    directorio, ruta_metricas = CARPETAS[args.carpeta]
    campo = args.carpeta == "campo"
    metadatos = json.loads(RUTA_METADATOS.read_text(encoding="utf-8"))
    huella = hashlib.sha256(RUTA_ONNX.read_bytes()).hexdigest()
    if huella != metadatos["sha256"]:
        raise SystemExit(f"{RUTA_ONNX.name} no coincide con el sha256 de {RUTA_METADATOS.name}.")
    clases = metadatos["clases"]
    if tuple(clases) != CLASES_SALIDA:
        raise SystemExit(f"Las clases de {RUTA_METADATOS.name} ({clases}) no son {CLASES_SALIDA}.")
    nombre_entrada = metadatos["entrada"]["nombre"]

    fotos = fotos_de_prueba(directorio)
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
        if campo and reales_i < MIN_FOTOS_POR_CLASE:
            por_clase[clase] = {"aciertos": vp, "fotos": reales_i, "pocas_fotos": True}
            continue
        precision = vp / predichas_i if predichas_i else 0.0
        recall = vp / reales_i if reales_i else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        por_clase[clase] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "fotos": reales_i,
        }
    aciertos = int(np.trace(matriz))
    exactitud = aciertos / len(fotos)
    pocas = [c for c, m in por_clase.items() if m.get("pocas_fotos")]

    metricas = {
        "modelo_version": metadatos["modelo_version"],
        "archivo": RUTA_ONNX.name,
        "sha256": huella,
        "fecha": datetime.date.today().isoformat(),
        "carpeta": f"datos/{args.carpeta}",
        "fotos": len(fotos),
        "aciertos": aciertos,
        "exactitud": None if pocas else round(exactitud, 4),
        "por_clase": por_clase,
        "matriz_confusion": {
            "clases": clases,
            "filas": "real",
            "columnas": "predicha",
            "valores": matriz.tolist(),
        },
    }
    if campo:
        metricas["min_fotos_por_clase"] = MIN_FOTOS_POR_CLASE
        metricas["predicciones"] = [
            {"archivo": r.name, "real": c, "predicha": clases[p]}
            for (r, c), p in zip(fotos, predichas, strict=True)
        ]
    else:
        cumple = exactitud >= EXACTITUD_MINIMA and all(
            m["recall"] >= RECALL_MINIMO and m["fotos"] > 0 for m in por_clase.values()
        )
        metricas["criterio"] = {
            "exactitud_minima": EXACTITUD_MINIMA,
            "recall_minimo_por_clase": RECALL_MINIMO,
            "cumple": cumple,
        }
    ruta_metricas.write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    if pocas:
        print(f"\nAciertos: {aciertos} de {len(fotos)} fotos. Sin exactitud global: {pocas} "
              f"tiene(n) menos de {MIN_FOTOS_POR_CLASE} fotos.\n")  # fmt: skip
    else:
        print(f"\nExactitud: {exactitud:.4f} ({len(fotos)} fotos)\n")
    print(f"{'clase':<12} {'precisión':>9} {'recall':>7} {'F1':>7} {'fotos':>6}")
    for clase, m in por_clase.items():
        if m.get("pocas_fotos"):
            print(f"{clase:<12} {m['aciertos']} de {m['fotos']} aciertos "
                  f"(menos de {MIN_FOTOS_POR_CLASE} fotos: sin porcentajes)")  # fmt: skip
            continue
        print(
            f"{clase:<12} {m['precision']:>9.4f} {m['recall']:>7.4f} {m['f1']:>7.4f} "
            f"{m['fotos']:>6}"
        )
    print("\nMatriz de confusión (filas: real, columnas: predicha)")
    print(" " * 13 + "".join(f"{c:>12}" for c in clases))
    for clase, fila in zip(clases, matriz, strict=True):
        print(f"{clase:<13}" + "".join(f"{v:>12}" for v in fila))
    if not campo:
        print(
            f"\nCriterio (exactitud >= {EXACTITUD_MINIMA}, recall >= {RECALL_MINIMO} por "
            "clase): " + ("CUMPLE" if metricas["criterio"]["cumple"] else "NO CUMPLE")
        )
    print(f"Guardado en {ruta_metricas.name}")


if __name__ == "__main__":
    main()
