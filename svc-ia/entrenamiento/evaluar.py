"""Evalúa svc-ia/modelos/vision-v1.onnx con y sin quitar el fondo, y guarda exactitud,
precisión, recall, F1 por clase, la matriz de confusión y la confianza de cada foto.

Usa el mismo código que svc-ia (`app.vision` y `app.fondo`), así lo que se mide es lo que corre
en el servicio: orientación EXIF, quitar el fondo y recortar (si se pide), y redimensionar con
la interpolación del entrenamiento.

--carpeta prueba (por defecto): datos/prueba/<clase>/, el conjunto de prueba del notebook (fotos
que el modelo no vio al entrenar ni en validación). Resultado en metricas.json, con el criterio
de BK-19 (exactitud >= 0.85 y recall >= 0.80 por clase).

--carpeta campo: datos/campo/<clase>/, fotos de Wikimedia Commons (fotos_campo.py), de otras
cámaras y otros lugares. Resultado en metricas-campo.json, sin criterio. Una clase con menos de
10 fotos se reporta solo como «aciertos de total», sin porcentajes; si alguna clase tiene menos
de 10, la exactitud global tampoco se calcula.

--fondo: ninguno (como estaba svc-ia hasta diciembre), u2net, u2netp o isnet-general-use (los
modelos van en modelos-fondo/, ver el README), o «todos».
--interpolacion: nearest (la del entrenamiento), bicubic (la de v2) o «ambas».

Cada combinación es una variante (`<preprocesamiento>/<interpolación>`, por ejemplo
`fondo-u2netp-v1/nearest`). El archivo de métricas guarda todas las variantes medidas en
`variantes`; arriba, con detalle por foto, la que usa svc-ia (`--en-uso`). Una foto en la que no
se encuentra un aguacate («sin_objeto») o falla el quitar el fondo cuenta como no concluyente:
no es un acierto.

Uso (desde svc-ia/entrenamiento, con el venv-fondo activo):
    python evaluar.py --carpeta campo --fondo todos --interpolacion ambas
    python evaluar.py --en-uso fondo-u2netp-v1/nearest
"""

import argparse
import datetime
import hashlib
import json
import sys
import time
import types

import numpy as np

from comun import (
    CLASES_SALIDA,
    DIR,
    DIR_CAMPO,
    DIR_PRUEBA,
    RUTA_METADATOS,
    RUTA_METRICAS,
    RUTA_METRICAS_CAMPO,
    RUTA_ONNX,
    fotos_de_prueba,
    usar_utf8,
)

# app.eventos importa FastAPI; aquí solo hace falta que registrar_evento exista.
sys.path.insert(0, str(DIR.parent))
sys.modules.setdefault("app.eventos", types.SimpleNamespace(registrar_evento=lambda *a, **k: None))
from app import fondo, vision  # noqa: E402

EXACTITUD_MINIMA = 0.85
RECALL_MINIMO = 0.80
MIN_FOTOS_POR_CLASE = 10  # con menos, un porcentaje no dice nada (1 foto = 0 % o 100 %)
CARPETAS = {"prueba": (DIR_PRUEBA, RUTA_METRICAS), "campo": (DIR_CAMPO, RUTA_METRICAS_CAMPO)}
DIR_MODELOS_FONDO = DIR / "modelos-fondo"
FONDOS = ("ninguno", *fondo.MODELOS)
INTERPOLACIONES = ("nearest", "bicubic")
NO_CONCLUYENTE = "no_concluyente"


def nombre_preprocesamiento(modelo_fondo: str) -> str:
    return "directo" if modelo_fondo == "ninguno" else f"fondo-{modelo_fondo}-v1"


def metricas_de(clases, fotos, predichas, campo) -> dict:
    n = len(clases)
    reales = [clases.index(c) for _, c in fotos]
    matriz = np.zeros((n, n), dtype=int)  # filas: real; columnas: predicha
    no_concluyentes = dict.fromkeys(clases, 0)
    for (_, real), r, p in zip(fotos, reales, predichas, strict=True):
        if p == NO_CONCLUYENTE:
            no_concluyentes[real] += 1
        else:
            matriz[r, clases.index(p)] += 1
    por_clase = {}
    for i, clase in enumerate(clases):
        vp = int(matriz[i, i])
        predichas_i = int(matriz[:, i].sum())
        reales_i = int(matriz[i, :].sum()) + no_concluyentes[clase]
        if campo and reales_i < MIN_FOTOS_POR_CLASE:
            por_clase[clase] = {"aciertos": vp, "fotos": reales_i, "pocas_fotos": True}
            continue
        precision = vp / predichas_i if predichas_i else 0.0
        recall = vp / reales_i if reales_i else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        por_clase[clase] = {
            "aciertos": vp,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "fotos": reales_i,
            "no_concluyentes": no_concluyentes[clase],
        }
    aciertos = int(np.trace(matriz))
    pocas = [c for c, m in por_clase.items() if m.get("pocas_fotos")]
    return {
        "fotos": len(fotos),
        "aciertos": aciertos,
        "no_concluyentes": sum(no_concluyentes.values()),
        "exactitud": None if pocas else round(aciertos / len(fotos), 4),
        "por_clase": por_clase,
        "matriz_confusion": {
            "clases": clases,
            "filas": "real",
            "columnas": "predicha (sin las no concluyentes)",
            "valores": matriz.tolist(),
        },
    }


def evaluar_variante(fotos, modelo_fondo, interpolacion) -> tuple[list[dict], float]:
    clasificador = vision.ClasificadorOnnx(RUTA_ONNX, RUTA_METADATOS, interpolacion=interpolacion)
    quitador = None
    if modelo_fondo != "ninguno":
        ruta = DIR_MODELOS_FONDO / f"{modelo_fondo}.onnx"
        if not ruta.is_file():
            raise SystemExit(f"Falta {ruta}. Ver «Quitar el fondo» en el README.")
        quitador = fondo.QuitadorDeFondo(fondo.SesionU2Net(ruta, modelo_fondo), modelo_fondo)
    resultados = []
    inicio = time.perf_counter()
    for i, (ruta, real) in enumerate(fotos, 1):
        foto = vision.abrir_foto(ruta.read_bytes())
        motivo = None
        if quitador is not None:
            procesada = quitador.procesar(foto)
            motivo = procesada.motivo
            foto = procesada.imagen
        if foto is None:
            fila = {"archivo": ruta.name, "real": real, "predicha": NO_CONCLUYENTE}
            resultados.append({**fila, "confianza": None, "motivo": motivo})
        else:
            r = clasificador.clasificar_imagen(foto)
            fila = {"archivo": ruta.name, "real": real, "predicha": r.clase}
            resultados.append(
                {**fila, "confianza": r.confianza, "probabilidades": r.probabilidades}
            )
        print(f"\r  {modelo_fondo}/{interpolacion}: {i}/{len(fotos)} fotos", end="", flush=True)
    print()
    return resultados, time.perf_counter() - inicio


def main():
    usar_utf8()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--carpeta", choices=CARPETAS, default="prueba")
    parser.add_argument("--fondo", choices=(*FONDOS, "todos"), default="todos")
    parser.add_argument("--interpolacion", choices=(*INTERPOLACIONES, "ambas"), default="ambas")
    parser.add_argument(
        "--en-uso",
        default="directo/nearest",
        help="Variante que usa svc-ia: va arriba del archivo, con detalle por foto.",
    )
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

    fotos = fotos_de_prueba(directorio)
    fondos = FONDOS if args.fondo == "todos" else (args.fondo,)
    interpolaciones = INTERPOLACIONES if args.interpolacion == "ambas" else (args.interpolacion,)

    anterior = {}
    if ruta_metricas.is_file():
        anterior = json.loads(ruta_metricas.read_text(encoding="utf-8"))
    variantes = anterior.get("variantes", {}) if anterior.get("sha256") == huella else {}
    detalle = anterior.get("detalle_en_uso") if anterior.get("en_uso") == args.en_uso else None

    for modelo_fondo in fondos:
        for interpolacion in interpolaciones:
            clave = f"{nombre_preprocesamiento(modelo_fondo)}/{interpolacion}"
            resultados, segundos = evaluar_variante(fotos, modelo_fondo, interpolacion)
            metricas = metricas_de(clases, fotos, [r["predicha"] for r in resultados], campo)
            metricas["segundos_en_esta_computadora"] = round(segundos, 1)
            metricas["predicciones"] = resultados
            variantes[clave] = metricas
            if clave == args.en_uso:
                detalle = metricas

    salida = {
        "modelo_version": metadatos["modelo_version"],
        "archivo": RUTA_ONNX.name,
        "sha256": huella,
        "fecha": datetime.date.today().isoformat(),
        "carpeta": f"datos/{args.carpeta}",
        "en_uso": args.en_uso,
        "preprocesamiento": {
            "directo": "la foto entera, redimensionada directo a 224x224",
            "fondo-<modelo>-v1": (
                "quitar el fondo con U²-Net (app/fondo.py, equivalente a rembg 2.0.87), "
                "recortar al aguacate con 5 % de margen y centrar en un lienzo cuadrado "
                "blanco; después, 224x224"
            ),
            "interpolacion": (
                "nearest = la del entrenamiento (flow_from_dataframe); bicubic = la de v2"
            ),
        },
        "min_fotos_por_clase": MIN_FOTOS_POR_CLASE if campo else None,
        "resumen": {
            clave: {
                "aciertos": m["aciertos"],
                "fotos": m["fotos"],
                "exactitud": m["exactitud"],
                "no_concluyentes": m["no_concluyentes"],
                "aciertos_por_clase": {
                    c: f"{v['aciertos']}/{v['fotos']}" for c, v in m["por_clase"].items()
                },
            }
            for clave, m in sorted(variantes.items())
        },
        "detalle_en_uso": detalle,
        "variantes": variantes,
    }
    sin_fotos = [c for c in clases if not any(real == c for _, real in fotos)]
    if sin_fotos:
        salida["clases_no_medidas"] = sin_fotos
        salida["nota"] = (
            f"Sin fotos de {', '.join(sin_fotos)} en esta carpeta: esa clase NO se midió aquí "
            "(sus aciertos salen 0/0). Su único resultado es el del conjunto de prueba."
        )
    if not campo and detalle is not None:
        cumple = (detalle["exactitud"] or 0) >= EXACTITUD_MINIMA and all(
            m.get("recall", 0) >= RECALL_MINIMO and m["fotos"] > 0
            for m in detalle["por_clase"].values()
        )
        salida["criterio"] = {
            "exactitud_minima": EXACTITUD_MINIMA,
            "recall_minimo_por_clase": RECALL_MINIMO,
            "cumple": cumple,
        }
    ruta_metricas.write_text(
        json.dumps(salida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"\n{'variante':<34} {'aciertos':>10} {'exactitud':>9} {'no concl.':>9}  por clase")
    for clave, m in salida["resumen"].items():
        exactitud = "—" if m["exactitud"] is None else f"{m['exactitud']:.3f}"
        por_clase = ", ".join(f"{c} {v}" for c, v in m["aciertos_por_clase"].items())
        aciertos = f"{m['aciertos']:>4}/{m['fotos']:<5}"
        print(f"{clave:<34} {aciertos} {exactitud:>9} {m['no_concluyentes']:>9}  {por_clase}")
    print(f"\nGuardado en {ruta_metricas.name} (en uso: {args.en_uso})")


if __name__ == "__main__":
    main()
