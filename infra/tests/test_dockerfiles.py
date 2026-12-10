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


def etapas(servicio: str) -> list[list[tuple[str, str]]]:
    """Las instrucciones de cada etapa (multi-stage: una por FROM)."""
    resultado = []
    for instruccion, argumentos in instrucciones(servicio):
        if instruccion == "FROM":
            resultado.append([])
        if resultado:
            resultado[-1].append((instruccion, argumentos))
    return resultado


@pytest.mark.parametrize("servicio", SERVICIOS)
def test_user_va_despues_de_instalar_y_antes_de_arrancar(servicio):
    """En cada etapa con USER, pip y los COPY van antes (como root); la final termina en CMD."""
    todas = etapas(servicio)
    pips = 0
    for etapa in todas:
        posicion_user = next((i for i, (ins, _) in enumerate(etapa) if ins == "USER"), len(etapa))
        for i, (instruccion, argumentos) in enumerate(etapa):
            if instruccion == "RUN" and "pip install" in argumentos:
                pips += 1
                assert i < posicion_user  # pip corre como root, no como el usuario
            if instruccion == "COPY":
                assert i < posicion_user

    assert pips
    assert any(ins == "USER" for ins, _ in todas[-1])  # la etapa final no corre como root
    assert todas[-1][-1][0] == "CMD"
