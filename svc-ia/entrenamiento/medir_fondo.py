"""Tiempo por foto y memoria de quitar el fondo con cada modelo de U²-Net, dentro del contenedor
de svc-ia (CPU, mismas versiones que el servicio).

Cada modelo se mide en un proceso aparte, para que la memoria de uno no se sume a la del otro:
- memoria residente (RSS) con el clasificador de visión cargado, después de cargar U²-Net y el
  máximo al procesar las fotos;
- tiempo por foto de quitar el fondo y recortar (mediana y p95) y de todo el diagnóstico
  (quitar el fondo + clasificar), con las fotos de datos/campo.

Uso, desde la raíz del repo (Cloud Run: 2 vCPU y 2 GiB):
    docker run --rm --cpus 2 --memory 2g -v "$PWD/svc-ia:/app" -w /app/entrenamiento \
        agroia-web-svc-ia python medir_fondo.py
"""

import json
import os
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path

DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DIR.parent))
MODELOS = ("u2netp", "u2net", "isnet-general-use")


def rss_mb() -> float:
    with open("/proc/self/status") as estado:
        for linea in estado:
            if linea.startswith("VmRSS:"):
                return int(linea.split()[1]) / 1024
    return 0.0


def medir(modelo: str) -> dict:
    from app import fondo, vision

    fotos = sorted(
        p
        for p in (DIR / "datos" / "campo").rglob("*")
        if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )
    clasificador = vision.ClasificadorOnnx(DIR.parent / "modelos" / "vision-v1.onnx")
    clasificador.clasificar_imagen(vision.abrir_foto(fotos[0].read_bytes()))  # calienta la sesión
    rss_base = rss_mb()
    inicio = time.perf_counter()
    sesion = fondo.SesionU2Net(DIR / "modelos-fondo" / f"{modelo}.onnx", modelo)
    carga = time.perf_counter() - inicio
    quitador = fondo.QuitadorDeFondo(sesion, modelo)
    rss_cargado = rss_mb()
    quitador.procesar(
        vision.abrir_foto(fotos[0].read_bytes())
    )  # primera inferencia, fuera de la cuenta
    tiempos_fondo, tiempos_total = [], []
    for ruta in fotos:
        foto = vision.abrir_foto(ruta.read_bytes())
        t0 = time.perf_counter()
        resultado = quitador.procesar(foto)
        t1 = time.perf_counter()
        if resultado.imagen is not None:
            clasificador.clasificar_imagen(resultado.imagen)
        t2 = time.perf_counter()
        tiempos_fondo.append(t1 - t0)
        tiempos_total.append(t2 - t0)
    pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    p95 = lambda xs: sorted(xs)[max(0, round(0.95 * len(xs)) - 1)]  # noqa: E731
    return {
        "modelo": modelo,
        "archivo_mb": round((DIR / "modelos-fondo" / f"{modelo}.onnx").stat().st_size / 1e6, 1),
        "fotos": len(fotos),
        "cpus": os.cpu_count(),
        "carga_s": round(carga, 2),
        "rss_clasificador_mb": round(rss_base),
        "rss_con_fondo_mb": round(rss_cargado),
        "rss_pico_mb": round(pico),
        "fondo_mediana_s": round(statistics.median(tiempos_fondo), 3),
        "fondo_p95_s": round(p95(tiempos_fondo), 3),
        "diagnostico_mediana_s": round(statistics.median(tiempos_total), 3),
        "diagnostico_p95_s": round(p95(tiempos_total), 3),
    }


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(medir(sys.argv[1])))
        sys.exit(0)
    resultados = []
    for modelo in MODELOS:
        salida = subprocess.run(
            [sys.executable, __file__, modelo], capture_output=True, text=True, check=True
        )
        resultados.append(json.loads(salida.stdout.strip().splitlines()[-1]))
        print(json.dumps(resultados[-1], ensure_ascii=False))
    (DIR / "medicion-fondo.json").write_text(
        json.dumps(resultados, ensure_ascii=False, indent=2) + "\n"
    )
