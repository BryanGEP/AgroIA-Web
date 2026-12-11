"""El CI audita las dependencias con pip-audit en cada servicio (BK-43).

Desde la raíz, con el venv activo:

    python -m pytest infra/tests
"""

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent.parent
SERVICIOS = ["web", "svc-usuarios", "svc-tienda", "svc-contenido", "svc-ia"]


def leer(ruta: str) -> str:
    return (RAIZ / ruta).read_text(encoding="utf-8")


def test_el_ci_corre_pip_audit_en_cada_servicio():
    ci = leer(".github/workflows/ci.yml")

    assert 'pip-audit -r "${{ matrix.servicio }}/requirements.txt"' in ci
    assert f"servicio: [{', '.join(SERVICIOS)}]" in ci


def test_pip_audit_esta_fijado_y_solo_en_el_ci():
    assert re.search(r"pip install pip-audit==\d+\.\d+\.\d+", leer(".github/workflows/ci.yml"))
    for servicio in SERVICIOS:
        for nombre in ("requirements.txt", "requirements-dev.txt"):
            assert "pip-audit" not in leer(f"{servicio}/{nombre}")


