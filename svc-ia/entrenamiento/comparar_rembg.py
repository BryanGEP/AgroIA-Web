"""Comprueba que app/fondo.py da lo mismo que rembg==2.0.87 con el pipeline de v2.

Por cada foto y cada modelo de U²-Net compara:
- la máscara de `SesionU2Net` contra la de la sesión de rembg (diferencia máxima por píxel, 0-255);
- la imagen recortada de `QuitadorDeFondo` contra `remove_background` + `crop_to_subject` de v2
  (que llama a `rembg.remove`) (diferencia máxima por píxel);
- la clase que predice el modelo de visión con cada una (deben ser la misma).

Necesita el venv-fondo (rembg==2.0.87) y los modelos en modelos-fondo/ (ver el README).

Uso: python comparar_rembg.py [--carpeta campo|prueba] [--modelos u2net,u2netp,isnet-general-use]
"""

import argparse
import io
import json
import os
import sys
import types

import numpy as np
from PIL import Image

from comun import DIR, DIR_CAMPO, DIR_PRUEBA, RUTA_METADATOS, RUTA_ONNX, fotos_de_prueba, usar_utf8

DIR_MODELOS_FONDO = DIR / "modelos-fondo"
os.environ["U2NET_HOME"] = str(DIR_MODELOS_FONDO)  # rembg usa los ya descargados (comprueba el md5)
import rembg  # noqa: E402

sys.path.insert(0, str(DIR.parent))
sys.modules.setdefault("app.eventos", types.SimpleNamespace(registrar_evento=lambda *a, **k: None))
from app import fondo, vision  # noqa: E402

PADDING_PCT = 0.05


# --- v2 (deteccion-aguacate/v2/main.py), copiado tal cual salvo los nombres de la sesión -------
def remove_background(image_bytes: bytes, rembg_session) -> Image.Image:
    result_bytes = rembg.remove(image_bytes, session=rembg_session)
    img_rgba = Image.open(io.BytesIO(result_bytes)).convert("RGBA")
    background = Image.new("RGBA", img_rgba.size, (255, 255, 255, 255))
    background.paste(img_rgba, mask=img_rgba.split()[3])
    return background.convert("RGB")


def crop_to_subject(img_rgb: Image.Image, padding: float = PADDING_PCT) -> Image.Image:
    arr = np.array(img_rgb)
    mask = np.any(arr < 250, axis=2)
    rows = np.any(mask, axis=1)
    cols = np.any(mask, axis=0)
    if not rows.any():
        return img_rgb
    rmin, rmax = np.where(rows)[0][[0, -1]]
    cmin, cmax = np.where(cols)[0][[0, -1]]
    h, w = arr.shape[:2]
    pad_r = int((rmax - rmin) * padding)
    pad_c = int((cmax - cmin) * padding)
    rmin = max(0, rmin - pad_r)
    rmax = min(h, rmax + pad_r)
    cmin = max(0, cmin - pad_c)
    cmax = min(w, cmax + pad_c)
    cropped = img_rgb.crop((cmin, rmin, cmax, rmax))
    side = max(cropped.width, cropped.height)
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(cropped, ((side - cropped.width) // 2, (side - cropped.height) // 2))
    return canvas


def diferencia(a: Image.Image, b: Image.Image) -> int | None:
    if a.size != b.size:
        return None
    return int(np.abs(np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16)).max())


def main():
    usar_utf8()
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--carpeta", choices=("campo", "prueba"), default="campo")
    parser.add_argument("--modelos", default=",".join(fondo.MODELOS))
    args = parser.parse_args()
    fotos = fotos_de_prueba(DIR_CAMPO if args.carpeta == "campo" else DIR_PRUEBA)
    clasificador = vision.ClasificadorOnnx(RUTA_ONNX, RUTA_METADATOS)
    resumen = {}
    for modelo in args.modelos.split(","):
        sesion_rembg = rembg.new_session(modelo, providers=["CPUExecutionProvider"])
        nuestra = fondo.SesionU2Net(DIR_MODELOS_FONDO / f"{modelo}.onnx", modelo)
        quitador = fondo.QuitadorDeFondo(nuestra, modelo)
        dif_mascara, dif_imagen, clases_distintas, tamanios_distintos = [], [], [], []
        for i, (ruta, _) in enumerate(fotos, 1):
            datos = ruta.read_bytes()
            foto_rembg = rembg.bg.fix_image_orientation(Image.open(io.BytesIO(datos)))
            mascara_rembg = sesion_rembg.predict(foto_rembg)[0]
            foto = fondo.abrir(datos)
            dif_mascara.append(diferencia(mascara_rembg, nuestra(foto)))
            v2 = crop_to_subject(remove_background(datos, sesion_rembg))
            procesada = quitador.procesar(foto)
            if procesada.imagen is None:
                clases_distintas.append((ruta.name, "v2 clasifica, nosotros: " + procesada.motivo))
                continue
            d = diferencia(v2, procesada.imagen)
            if d is None:
                tamanios_distintos.append(ruta.name)
            else:
                dif_imagen.append(d)
            clase_v2 = clasificador.clasificar_imagen(v2).clase
            clase_nuestra = clasificador.clasificar_imagen(procesada.imagen).clase
            if clase_v2 != clase_nuestra:
                clases_distintas.append((ruta.name, f"{clase_v2} contra {clase_nuestra}"))
            print(f"\r  {modelo}: {i}/{len(fotos)}", end="", flush=True)
        print()
        resumen[modelo] = {
            "fotos": len(fotos),
            "diferencia_max_mascara": max(d for d in dif_mascara if d is not None),
            "mascaras_de_otro_tamanio": sum(d is None for d in dif_mascara),
            "diferencia_max_imagen": max(dif_imagen) if dif_imagen else None,
            "imagenes_de_otro_tamanio": tamanios_distintos,
            "misma_clase": len(fotos) - len(clases_distintas),
            "clases_distintas": clases_distintas,
        }
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    (DIR / f"comparacion-rembg-{args.carpeta}.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
