"""Un diagnóstico completo: abrir la foto, quitar el fondo y recortar (app/fondo.py), y clasificar
(app/vision.py). Lo usan el worker (diagnostico_solicitado) y POST /diagnostico/.

«No concluyente» quiere decir que no hay un resultado que mostrar: no se encontró un aguacate
(`sin_objeto`), falló el quitar el fondo (`fondo_fallo`) o el modelo de fondo no está
(`sin_modelo_fondo`). Nunca es un error 500. Además existe `confianza_baja` (confianza menor que
IA_VISION_CONFIANZA_MINIMA), **desactivado** (0): con las fotos de campo la confianza no distingue
aciertos de errores (ver docs/avances/vision-quitar-fondo.md).
"""

import io
from dataclasses import dataclass

from PIL import Image

from app.fondo import QuitadorDeFondo, obtener_quitador
from app.vision import Clasificador, ClasificadorDePrueba, abrir_foto

CONFIANZA_BAJA = "confianza_baja"
LADO_MAXIMO_PROCESADA = 512  # la imagen procesada que ve el usuario (JPEG); el modelo usa 224x224
CALIDAD_JPEG = 90


@dataclass(frozen=True)
class ResultadoDiagnostico:
    concluyente: bool
    motivo: str | None
    preprocesamiento: str
    clase: str | None = None
    confianza: float | None = None
    probabilidades: dict[str, float] | None = None
    imagen_procesada: Image.Image | None = None

    def datos(self) -> dict:
        """Los campos del evento `diagnostico_generado` y de POST /diagnostico/ (sin la imagen)."""
        datos = {"concluyente": self.concluyente, "preprocesamiento": self.preprocesamiento}
        if self.motivo:
            datos["motivo"] = self.motivo
        if self.clase is not None:
            datos.update(
                clase=self.clase, confianza=self.confianza, probabilidades=self.probabilidades
            )
        return datos


def diagnosticar(
    imagen: bytes,
    clasificador: Clasificador,
    quitador: QuitadorDeFondo | None = None,
    confianza_minima: float | None = None,
) -> ResultadoDiagnostico:
    """Lanza ImagenIlegible si la foto no se puede abrir; todo lo demás termina en un resultado."""
    if isinstance(clasificador, ClasificadorDePrueba):
        # El de prueba no mira la imagen: no tiene sentido quitarle el fondo.
        r = clasificador.clasificar(imagen)
        return ResultadoDiagnostico(True, None, "directo", r.clase, r.confianza, r.probabilidades)
    if confianza_minima is None:
        from app.config import settings

        confianza_minima = settings.vision_confianza_minima
    foto = abrir_foto(imagen)
    quitador = quitador or obtener_quitador()
    fondo = quitador.procesar(foto)
    if not fondo.concluyente:
        return ResultadoDiagnostico(False, fondo.motivo, quitador.version)
    r = clasificador.clasificar_imagen(fondo.imagen)
    concluyente = r.confianza >= confianza_minima
    return ResultadoDiagnostico(
        concluyente,
        None if concluyente else CONFIANZA_BAJA,
        quitador.version,
        r.clase,
        r.confianza,
        r.probabilidades,
        fondo.imagen,
    )


def a_jpeg(imagen: Image.Image) -> bytes:
    """La imagen procesada para mostrarla: JPEG de hasta 512 px por lado."""
    copia = imagen.convert("RGB")
    copia.thumbnail((LADO_MAXIMO_PROCESADA, LADO_MAXIMO_PROCESADA), Image.Resampling.LANCZOS)
    salida = io.BytesIO()
    copia.save(salida, format="JPEG", quality=CALIDAD_JPEG)
    return salida.getvalue()
