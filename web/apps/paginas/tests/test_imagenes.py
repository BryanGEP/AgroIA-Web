"""Toda <img> de las plantillas lleva alt, width y height, y loading="lazy" salvo la imagen
principal de arriba de la página (regla del frontend en CLAUDE.md).

Se revisa el texto de las plantillas, no el HTML ya generado: así entra cada <img>, aunque
esté detrás de un {% if %} que las pruebas de vistas no recorren.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

# Imágenes que pueden ir sin loading="lazy": la principal de arriba de la página, que se ve
# al abrirla. Llave: (plantilla, un fragmento que identifica la <img>) → motivo.
EXCEPCIONES_LAZY = {
    ("catalogo/detalle.html", 'src="{{ producto.imagen }}"'): "foto del producto, arriba",
    ("diagnostico/detalle.html", 'alt="Foto analizada"'): "foto del diagnóstico, arriba",
}
# componentes/foto_ambiente.html no necesita excepción: con `prioridad` (el hero) quita
# loading="lazy" dentro de un {% if %}, y el atributo está escrito en la etiqueta.

OBLIGATORIOS = ("alt", "width", "height")
COMENTARIO_BLOQUE = re.compile(r"\{%\s*comment\b.*?%\}.*?\{%\s*endcomment\s*%\}", re.S)
COMENTARIO_LINEA = re.compile(r"\{#.*?#\}")
INICIO_IMG = re.compile(r"<img\b", re.I)
LAZY = re.compile(r"""(?<![\w:.-])loading\s*=\s*(["'])lazy\1""", re.I)


def _sin_comentarios(texto: str) -> str:
    """Quita los comentarios de plantilla y deja sus saltos de línea, para que los números
    de línea sigan siendo los del archivo."""

    def vaciar(coincidencia: re.Match) -> str:
        return "\n" * coincidencia.group(0).count("\n")

    return COMENTARIO_LINEA.sub(vaciar, COMENTARIO_BLOQUE.sub(vaciar, texto))


def _fin_de_etiqueta(texto: str, inicio: int) -> int:
    """Posición del `>` que cierra la etiqueta. Salta comillas, {{ … }} y {% … %}, que
    pueden llevar `>` (por ejemplo, {% if a > b %}) o partir la etiqueta en varias líneas."""
    i = inicio
    while i < len(texto):
        if texto.startswith(("{{", "{%"), i):
            cierre = texto.find("}}" if texto[i + 1] == "{" else "%}", i + 2)
            i = cierre + 2 if cierre != -1 else len(texto)
        elif texto[i] in "\"'":
            cierre = texto.find(texto[i], i + 1)
            i = cierre + 1 if cierre != -1 else len(texto)
        elif texto[i] == ">":
            return i
        else:
            i += 1
    return len(texto)


def _tiene(etiqueta: str, atributo: str) -> bool:
    # alt="{{ producto.nombre }}" cuenta; :alt o x-bind:alt no (solo existen con JavaScript).
    return re.search(rf"(?<![\w:.-]){atributo}\s*=", etiqueta, re.I) is not None


def imagenes(texto: str) -> list[tuple[int, str]]:
    """Cada <img> fuera de comentarios: (línea donde empieza, texto de la etiqueta)."""
    limpio = _sin_comentarios(texto)
    return [
        (
            limpio.count("\n", 0, m.start()) + 1,
            limpio[m.start() : _fin_de_etiqueta(limpio, m.end()) + 1],
        )
        for m in INICIO_IMG.finditer(limpio)
    ]


def faltantes(plantilla: str, etiqueta: str) -> list[str]:
    faltan = [a for a in OBLIGATORIOS if not _tiene(etiqueta, a)]
    exenta = any(p == plantilla and f in etiqueta for p, f in EXCEPCIONES_LAZY)
    if not LAZY.search(etiqueta) and not exenta:
        faltan.append('loading="lazy"')
    return faltan


def _plantillas():
    for carpeta in settings.TEMPLATES[0]["DIRS"]:
        for ruta in sorted(Path(carpeta).rglob("*.html")):
            yield ruta.relative_to(carpeta).as_posix(), ruta.read_text(encoding="utf-8")


def revisar(plantillas) -> list[str]:
    errores = []
    for nombre, texto in plantillas:
        for linea, etiqueta in imagenes(texto):
            if faltan := faltantes(nombre, etiqueta):
                errores.append(f"{nombre}:{linea}: a la <img> le falta {', '.join(faltan)}")
    return errores


def test_toda_imagen_tiene_alt_dimensiones_y_carga_diferida():
    errores = revisar(_plantillas())

    assert not errores, "\n" + "\n".join(errores)


def test_las_excepciones_siguen_existiendo():
    # Si se borra o cambia la imagen exenta, su excepción debe salir de la lista.
    textos = dict(_plantillas())
    for plantilla, fragmento in EXCEPCIONES_LAZY:
        etiquetas = [e for _, e in imagenes(textos.get(plantilla, ""))]
        assert any(fragmento in e for e in etiquetas), (plantilla, fragmento)


# --- El revisor mismo -------------------------------------------------------------------


COMPLETA = 'alt="Foto" width="400" height="300" loading="lazy"'


def test_revisor_acepta_variables_de_plantilla_y_etiquetas_partidas():
    texto = (
        "<p>Hola</p>\n"
        '<img src="{{ p.imagen }}" alt="{{ p.nombre }}"\n'
        '     width="{{ ancho|default:400 }}" height="300"\n'
        '     {% if a > b %}fetchpriority="high"{% else %}loading="lazy"{% endif %}>\n'
    )

    assert revisar([("x.html", texto)]) == []


@pytest.mark.parametrize(
    ("atributos", "falta"),
    [
        ('width="400" height="300" loading="lazy"', "alt"),
        (':alt="nombre" width="400" height="300" loading="lazy"', "alt"),
        ('alt="Foto" height="300" loading="lazy"', "width"),
        ('alt="Foto" width="400" loading="lazy"', "height"),
        ('alt="Foto" width="400" height="300"', 'loading="lazy"'),
        ('alt="Foto" width="400" height="300" loading="eager"', 'loading="lazy"'),
    ],
)
def test_revisor_dice_archivo_linea_y_atributo(atributos, falta):
    texto = f'<div>\n  <p>texto</p>\n  <img src="a.webp"\n       {atributos}>\n</div>\n'

    assert revisar([("carpeta/x.html", texto)]) == [
        f"carpeta/x.html:3: a la <img> le falta {falta}"
    ]


def test_revisor_ignora_imagenes_dentro_de_comentarios():
    texto = (
        "{% comment %} Ejemplo:\n"
        '  <img src="a.webp">\n'
        "{% endcomment %}\n"
        '{# <img src="b.webp"> #}\n'
        f'<img src="c.webp" {COMPLETA}>\n'
        '<img src="d.webp">\n'
    )

    assert revisar([("x.html", texto)]) == [
        'x.html:6: a la <img> le falta alt, width, height, loading="lazy"'
    ]


def test_revisor_respeta_las_excepciones_solo_en_su_plantilla():
    principal = '<img src="{{ producto.imagen }}" alt="Foto" width="800" height="600">'

    assert revisar([("catalogo/detalle.html", principal)]) == []
    assert revisar([("catalogo/otra.html", principal)]) == [
        'catalogo/otra.html:1: a la <img> le falta loading="lazy"'
    ]
