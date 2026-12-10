"""Configuración de pytest para svc-ia.

Prepara las variables de entorno ANTES de importar la app: AUTH_ACTIVA=True y un par de
llaves RSA generado al vuelo, para no depender de infra/llaves/. El agente y el
clasificador se simulan; las pruebas no dependen de otros contenedores.
"""

import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(__file__))

from tests.tokens import (
    ADMIN_ID,
    CLIENTE_ID,
    LLAVE_PUBLICA,
    OTRO_CLIENTE_ID,
    encabezado,
    firmar_token,
)

_RUTA = Path(tempfile.mkdtemp(prefix="agroia-ia-")) / "publica.pem"
_RUTA.write_text(LLAVE_PUBLICA, encoding="utf-8")

os.environ["AUTH_ACTIVA"] = "True"
os.environ["DEBUG"] = "False"
os.environ["JWT_PUBLIC_KEY_PATH"] = str(_RUTA)
os.environ["URL_AGENTE"] = "http://agente-de-prueba:8000"
os.environ["AGENTE_TIMEOUT"] = "45"
os.environ["JWT_ISSUER"] = "agroia-usuarios"
# Las pruebas nunca cargan el modelo real: las de app.vision usan una sesión falsa.
os.environ["IA_MODELO_VISION"] = str(_RUTA.parent / "no-existe.onnx")
# Ni el de quitar el fondo: no se descarga en el CI. Por omisión, `quitador_falso` (abajo).
os.environ["U2NET_HOME"] = str(_RUTA.parent / "sin-u2net")
os.environ["IA_FONDO_MODELO"] = "u2netp"
os.environ["IA_VISION_CONFIANZA_MINIMA"] = "0"


@pytest.fixture(autouse=True)
def _sin_modelo_cargado():
    """Cada prueba empieza sin el clasificador ONNX en caché."""
    from app.vision import olvidar_clasificador

    olvidar_clasificador()
    yield
    olvidar_clasificador()


@pytest.fixture(autouse=True)
def quitador_falso(monkeypatch):
    """Quitar el fondo sin el modelo de U²-Net: una máscara blanca (todo es objeto), así la foto
    pasa entera al recorte. Las pruebas de app/fondo.py y las que necesitan otro caso inyectan
    el suyo."""
    from PIL import Image

    from app import diagnostico, fondo

    falso = fondo.QuitadorDeFondo(lambda imagen: Image.new("L", imagen.size, 255), "u2netp")
    monkeypatch.setattr(diagnostico, "obtener_quitador", lambda: falso)
    fondo.olvidar_quitador()
    yield falso
    fondo.olvidar_quitador()


@pytest.fixture
def cliente_http():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.solicitudes import registro

    registro.limpiar()
    with TestClient(app) as cliente:
        yield cliente
    app.dependency_overrides.clear()
    registro.limpiar()


@pytest.fixture
def como_cliente() -> dict[str, str]:
    return encabezado(firmar_token(CLIENTE_ID, "cliente"))


@pytest.fixture
def como_otro_cliente() -> dict[str, str]:
    return encabezado(firmar_token(OTRO_CLIENTE_ID, "cliente"))


@pytest.fixture
def como_admin() -> dict[str, str]:
    return encabezado(firmar_token(ADMIN_ID, "administrador"))


@pytest.fixture
def sin_rol() -> dict[str, str]:
    return encabezado(firmar_token(CLIENTE_ID, None))
