"""Aviso de privacidad: versión aceptada en el login y en el perfil, y el endpoint para
aceptar la vigente (sección 14 de docs/requerimientos-autenticacion.md)."""

import json
from datetime import datetime
from io import StringIO
from unittest import mock
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from apps.usuarios.models import Usuario
from apps.usuarios.tests.factories import PASSWORD_DE_PRUEBA, UsuarioFactory

pytestmark = pytest.mark.django_db

ACEPTAR = "/api/v1/auth/aceptar-privacidad/"
LOGIN = "/api/v1/auth/login/"
YO = "/api/v1/usuarios/yo/"
VIGENTE = "2026-11"
ANTERIOR = "2026-10"
ANTES = datetime(2026, 10, 22, 12, 0, tzinfo=ZoneInfo("UTC"))
AHORA = datetime(2026, 12, 3, 18, 30, tzinfo=ZoneInfo("UTC"))


def reloj(fecha: datetime):
    """Fija timezone.now() (la fecha de aceptación). No se congela el reloj de todo el
    proceso: si la primera petición ocurre así, DRF guarda el reloj falso en el límite de
    intentos y las pruebas siguientes fallan."""
    return mock.patch("django.utils.timezone.now", return_value=fecha)


def con_version(usuario: Usuario, version: str, fecha=ANTES) -> Usuario:
    usuario.version_privacidad = version
    usuario.acepto_privacidad_en = fecha
    usuario.save(update_fields=["version_privacidad", "acepto_privacidad_en"])
    return usuario


def login(email="cliente@example.com"):
    return APIClient().post(LOGIN, {"email": email, "password": PASSWORD_DE_PRUEBA}, format="json")


# --- Aceptar la versión vigente ---------------------------------------------------------


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE)
def test_aceptar_guarda_la_version_vigente_y_la_fecha(cliente, usuario_cliente):
    con_version(usuario_cliente, ANTERIOR)

    with reloj(AHORA):
        respuesta = cliente.post(ACEPTAR)

    assert respuesta.status_code == 200
    usuario_cliente.refresh_from_db()
    assert usuario_cliente.version_privacidad == VIGENTE
    assert usuario_cliente.acepto_privacidad_en == AHORA
    cuerpo = respuesta.json()
    assert cuerpo["id"] == str(usuario_cliente.id)
    assert cuerpo["version_privacidad"] == VIGENTE
    assert cuerpo["version_privacidad_vigente"] == VIGENTE
    assert cuerpo["debe_aceptar_privacidad"] is False


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE)
def test_aceptar_dos_veces_responde_200_y_conserva_la_primera_fecha(cliente, usuario_cliente):
    con_version(usuario_cliente, ANTERIOR)
    with reloj(AHORA):
        assert cliente.post(ACEPTAR).status_code == 200

    with reloj(datetime(2026, 12, 10, tzinfo=ZoneInfo("UTC"))):
        respuesta = cliente.post(ACEPTAR)

    assert respuesta.status_code == 200
    assert respuesta.json()["debe_aceptar_privacidad"] is False
    usuario_cliente.refresh_from_db()
    assert usuario_cliente.version_privacidad == VIGENTE
    assert usuario_cliente.acepto_privacidad_en == AHORA


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE)
def test_aceptar_ignora_lo_que_venga_en_el_cuerpo(cliente, usuario_cliente):
    con_version(usuario_cliente, ANTERIOR)

    respuesta = cliente.post(ACEPTAR, {"version_privacidad": "1999-01"}, format="json")

    assert respuesta.status_code == 200
    usuario_cliente.refresh_from_db()
    assert usuario_cliente.version_privacidad == VIGENTE


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE)
def test_aceptar_queda_en_el_log_de_seguridad_solo_si_cambia(cliente, usuario_cliente, caplog):
    con_version(usuario_cliente, ANTERIOR)
    caplog.set_level("INFO", logger="seguridad")

    cliente.post(ACEPTAR)
    cliente.post(ACEPTAR)

    eventos = [
        json.loads(r.getMessage())
        for r in caplog.records
        if r.name == "seguridad" and "privacidad_aceptada" in r.getMessage()
    ]
    assert len(eventos) == 1
    assert eventos[0]["version"] == VIGENTE
    assert eventos[0]["version_anterior"] == ANTERIOR


def test_aceptar_sin_token_401(anonimo):
    respuesta = anonimo.post(ACEPTAR)

    assert respuesta.status_code == 401


def test_aceptar_con_token_sin_rol_403(sin_rol):
    assert sin_rol.post(ACEPTAR).status_code == 403


@override_settings(AUTH_ACTIVA=False)
def test_auth_apagada_aceptar_sigue_pidiendo_token(anonimo):
    assert anonimo.post(ACEPTAR).status_code == 401


def test_aceptar_solo_acepta_post(cliente, usuario_cliente):
    assert cliente.get(ACEPTAR).status_code == 405


# --- Login y perfil ---------------------------------------------------------------------


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE)
def test_login_con_version_anterior_debe_aceptar(usuario_cliente):
    con_version(usuario_cliente, ANTERIOR)

    usuario = login().json()["usuario"]

    assert usuario["version_privacidad"] == ANTERIOR
    assert usuario["version_privacidad_vigente"] == VIGENTE
    assert usuario["debe_aceptar_privacidad"] is True


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE)
def test_login_con_version_vigente_no_debe_aceptar(usuario_cliente):
    con_version(usuario_cliente, VIGENTE)

    usuario = login().json()["usuario"]

    assert usuario["version_privacidad"] == VIGENTE
    assert usuario["debe_aceptar_privacidad"] is False


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE)
def test_login_sin_version_debe_aceptar():
    UsuarioFactory(email="sin.version@example.com")

    usuario = login("sin.version@example.com").json()["usuario"]

    assert usuario["version_privacidad"] == ""
    assert usuario["debe_aceptar_privacidad"] is True


@override_settings(VERSION_AVISO_PRIVACIDAD="2027-01")
def test_si_sube_la_version_vigente_vuelve_a_pedir_aceptar(usuario_cliente):
    con_version(usuario_cliente, VIGENTE)

    usuario = login().json()["usuario"]

    assert usuario["version_privacidad_vigente"] == "2027-01"
    assert usuario["debe_aceptar_privacidad"] is True


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE)
def test_el_perfil_trae_los_campos_del_aviso(cliente, usuario_cliente):
    con_version(usuario_cliente, ANTERIOR)

    cuerpo = cliente.get(YO).json()

    assert cuerpo["version_privacidad"] == ANTERIOR
    assert cuerpo["version_privacidad_vigente"] == VIGENTE
    assert cuerpo["debe_aceptar_privacidad"] is True


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE)
def test_los_campos_del_aviso_no_se_editan_desde_el_perfil(cliente, usuario_cliente):
    con_version(usuario_cliente, ANTERIOR)

    respuesta = cliente.patch(
        YO,
        {"version_privacidad": VIGENTE, "debe_aceptar_privacidad": False},
        format="json",
    )

    assert respuesta.status_code == 200
    usuario_cliente.refresh_from_db()
    assert usuario_cliente.version_privacidad == ANTERIOR
    assert respuesta.json()["debe_aceptar_privacidad"] is True


# --- Cuentas demo -----------------------------------------------------------------------


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE, DEBUG=True)
def test_las_cuentas_demo_quedan_con_la_version_vigente():
    with reloj(AHORA):
        call_command("cargar_usuarios_demo", stdout=StringIO())

    demo = Usuario.objects.filter(email__endswith="@demo.agroia.test")
    assert demo.count() == 3
    for usuario in demo:
        assert usuario.version_privacidad == VIGENTE
        assert usuario.acepto_privacidad_en == AHORA


@override_settings(VERSION_AVISO_PRIVACIDAD=VIGENTE, DEBUG=True)
def test_cargar_demo_otra_vez_no_cambia_la_fecha_si_ya_tienen_la_vigente():
    with reloj(AHORA):
        call_command("cargar_usuarios_demo", stdout=StringIO())
    with reloj(datetime(2026, 12, 10, tzinfo=ZoneInfo("UTC"))):
        call_command("cargar_usuarios_demo", stdout=StringIO())

    for usuario in Usuario.objects.filter(email__endswith="@demo.agroia.test"):
        assert usuario.acepto_privacidad_en == AHORA


@override_settings(VERSION_AVISO_PRIVACIDAD="2027-01", DEBUG=True)
def test_cargar_demo_actualiza_una_cuenta_demo_con_version_anterior():
    with reloj(AHORA):
        call_command("cargar_usuarios_demo", stdout=StringIO())
    Usuario.objects.filter(email="cliente@demo.agroia.test").update(version_privacidad=VIGENTE)
    nueva = datetime(2027, 1, 5, tzinfo=ZoneInfo("UTC"))

    with reloj(nueva):
        call_command("cargar_usuarios_demo", stdout=StringIO())

    usuario = Usuario.objects.get(email="cliente@demo.agroia.test")
    assert usuario.version_privacidad == "2027-01"
    assert usuario.acepto_privacidad_en == nueva
