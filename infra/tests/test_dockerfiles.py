"""Los cinco Dockerfile propios corren con un usuario sin privilegios (BK-04).

Desde la raíz, con el venv activo:

    python -m pytest infra/tests
"""

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent.parent
SERVICIOS = ["web", "svc-usuarios", "svc-tienda", "svc-contenido", "svc-ia"]


def instrucciones(servicio: str) -> list[tuple[str, str]]:
    """(instrucción, argumentos) de cada línea del Dockerfile, sin comentarios."""
    resultado = []
    for linea in (RAIZ / servicio / "Dockerfile").read_text(encoding="utf-8").splitlines():
        coincide = re.match(r"^\s*([A-Za-z]+)\s+(.*)$", linea)
        if coincide:
            resultado.append((coincide.group(1).upper(), coincide.group(2).strip()))
    return resultado


@pytest.mark.parametrize("servicio", SERVICIOS)
def test_el_ultimo_user_no_es_root(servicio):
    usuarios = [
        argumentos for instruccion, argumentos in instrucciones(servicio) if instruccion == "USER"
    ]

    assert usuarios, f"{servicio}/Dockerfile no tiene USER"
    assert usuarios[-1].split(":")[0] not in {"root", "0"}


@pytest.mark.parametrize("servicio", SERVICIOS)
def test_user_va_despues_de_instalar_y_antes_de_arrancar(servicio):
    lista = instrucciones(servicio)
    posicion_user = next(i for i, (instruccion, _) in enumerate(lista) if instruccion == "USER")
    pips = [
        i for i, (instruccion, a) in enumerate(lista) if instruccion == "RUN" and "pip install" in a
    ]

    assert pips and max(pips) < posicion_user  # pip corre como root, no como el usuario
    assert all(
        i < posicion_user for i, (instruccion, _) in enumerate(lista) if instruccion == "COPY"
    )
    assert lista[-1][0] == "CMD"
