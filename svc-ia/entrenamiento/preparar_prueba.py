"""Copia a datos/prueba/<clase>/ las fotos de PRUEBA del notebook, las que el modelo no vio.

Repite la división de Entregable3V4.ipynb (celdas 5 y 7) con el CSV de etiquetas:
- conserva las filas cuya foto existe, en el orden del CSV;
- LabelEncoder sobre `Condition` (orden alfabético: Anthracnose, Healthy, Scab);
- train_test_split(test_size=0.2, random_state=42, stratify=y) y, sobre ese 20 %,
  train_test_split(test_size=0.5, random_state=42, stratify=y_temp): el segundo es prueba.

Comprueba que salgan 3186 / 398 / 399, como en el notebook, y que las primeras 384 fotos de
prueba (las 12 tandas de 32 que evaluó el notebook) tengan 99 / 168 / 117 por clase.

Uso (desde svc-ia/entrenamiento, con el venv activo):
    python preparar_prueba.py --csv "ruta/Avocado labels 1.csv" --imagenes ruta/ImagenesAguacate
"""

import argparse
import csv
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder

from comun import CLASES_ORIGINALES, CLASES_SALIDA, DIR_PRUEBA, usar_utf8

SEMILLA = 42
TAMANIOS_NOTEBOOK = (3186, 398, 399)
SOPORTE_384_NOTEBOOK = {"Anthracnose": 99, "Healthy": 168, "Scab": 117}
A_CLASE = dict(zip(CLASES_ORIGINALES, CLASES_SALIDA, strict=True))


def dividir(ruta_csv: Path, dir_imagenes: Path):
    with open(ruta_csv, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f))
    rutas, condiciones = [], []
    for fila in filas:
        ruta = dir_imagenes / f"{fila['Identification']}.jpg"
        if ruta.exists():
            rutas.append(ruta)
            condiciones.append(fila["Condition"])
    if len(rutas) != len(filas):
        raise SystemExit(
            f"Faltan fotos: {len(filas) - len(rutas)} de {len(filas)}. Con otra cantidad la "
            "división no es la del notebook."
        )
    le = LabelEncoder()
    y = le.fit_transform(condiciones)
    if tuple(le.classes_) != CLASES_ORIGINALES:
        raise SystemExit(f"Clases del CSV {tuple(le.classes_)} != {CLASES_ORIGINALES}.")
    x = np.array(rutas, dtype=object)
    x_train, x_temp, _, y_temp = train_test_split(
        x, y, test_size=0.2, random_state=SEMILLA, stratify=y
    )
    x_val, x_test, _, y_test = train_test_split(
        x_temp, y_temp, test_size=0.5, random_state=SEMILLA, stratify=y_temp
    )
    tamanios = (len(x_train), len(x_val), len(x_test))
    if tamanios != TAMANIOS_NOTEBOOK:
        raise SystemExit(f"La división da {tamanios}, el notebook {TAMANIOS_NOTEBOOK}.")
    soporte = Counter(CLASES_ORIGINALES[i] for i in y_test[:384])
    if dict(soporte) != SOPORTE_384_NOTEBOOK:
        raise SystemExit(f"Las primeras 384 de prueba dan {dict(soporte)}, no las del notebook.")
    return list(x_test), [CLASES_ORIGINALES[i] for i in y_test]


def main():
    usar_utf8()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--csv", type=Path, required=True, help="Avocado labels 1.csv")
    parser.add_argument("--imagenes", type=Path, required=True, help="Carpeta ImagenesAguacate")
    args = parser.parse_args()

    x_test, y_test = dividir(args.csv, args.imagenes)
    existentes = [p for p in DIR_PRUEBA.glob("*/*") if p.is_file()] if DIR_PRUEBA.is_dir() else []
    if existentes:
        raise SystemExit(f"{DIR_PRUEBA} ya tiene fotos; vacíala antes para no mezclar.")
    for ruta, condicion in zip(x_test, y_test, strict=True):
        destino = DIR_PRUEBA / A_CLASE[condicion]
        destino.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ruta, destino / ruta.name)
    # El orden de prueba del notebook, por si se quiere comparar con su reporte.
    (DIR_PRUEBA.parent / "prueba-orden.txt").write_text(
        "".join(f"{r.name}\t{A_CLASE[c]}\n" for r, c in zip(x_test, y_test, strict=True)),
        encoding="utf-8",
    )
    conteo = Counter(A_CLASE[c] for c in y_test)
    print(f"Copiadas {len(x_test)} fotos de prueba a {DIR_PRUEBA}: {dict(conteo)}")


if __name__ == "__main__":
    main()
