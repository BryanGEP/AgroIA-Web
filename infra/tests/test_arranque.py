"""Servidores de producción por defecto y desarrollo solo en el override (BK-05).

Desde la raíz, con el venv activo:

    python -m pytest infra/tests
"""

from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent.parent
DJANGO = ["web", "svc-usuarios", "svc-tienda", "svc-contenido"]


def leer(ruta: str) -> str:
    return (RAIZ / ruta).read_text(encoding="utf-8")


def sin_comentarios(texto: str) -> str:
    return "\n".join(linea for linea in texto.splitlines() if not linea.lstrip().startswith("#"))


@pytest.mark.parametrize("servicio", DJANGO)
def test_dockerfile_django_arranca_con_gunicorn(servicio):
    dockerfile = sin_comentarios(leer(f"{servicio}/Dockerfile"))

    assert "gunicorn config.wsgi:application" in dockerfile
    assert "runserver" not in dockerfile


def test_dockerfile_de_ia_no_usa_reload():
    dockerfile = sin_comentarios(leer("svc-ia/Dockerfile"))

    assert "uvicorn" in dockerfile
    assert "--reload" not in dockerfile


@pytest.mark.parametrize("servicio", DJANGO)
def test_requirements_fijan_gunicorn(servicio):
    assert "gunicorn==" in leer(f"{servicio}/requirements.txt")


def test_web_fija_whitenoise():
    assert "whitenoise==" in leer("web/requirements.txt")


def test_compose_base_no_monta_codigo():
    """La base no monta carpetas del repo en /app (eso es del override). Los volúmenes con
    nombre, como contenido_media:/app/media, sí se permiten."""
    base = sin_comentarios(leer("docker-compose.yml"))
    montajes_de_codigo = [
        linea.strip()
        for linea in base.splitlines()
        if linea.strip().startswith(("- ./", "- ../")) and ":/app" in linea
    ]

    assert montajes_de_codigo == []
    assert "contenido_media:/app/media" in base  # un volumen con nombre no es código
    assert "WATCHFILES" not in base


def test_override_trae_el_desarrollo():
    override = sin_comentarios(leer("docker-compose.override.yml"))

    assert override.count("runserver") == 4
    assert "--reload" in override
    for servicio in [*DJANGO, "svc-ia"]:
        assert f"./{servicio}:/app" in override
