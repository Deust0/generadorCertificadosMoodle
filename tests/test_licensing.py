"""Licencias: se usa una clave de prueba propia y un registro de Windows simulado."""

from datetime import date, datetime, timezone

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from certgen import licensing as lic

GUID = "11111111-2222-3333-4444-555555555555"
OTHER = "99999999-8888-7777-6666-555555555555"


@pytest.fixture
def env(monkeypatch, isolated_config):
    key = Ed25519PrivateKey.generate()
    registry = {}
    monkeypatch.setattr(lic, "config_dir", lambda: isolated_config)
    monkeypatch.setattr(lic, "_read_registry", lambda: registry.get("v"))
    monkeypatch.setattr(lic, "_write_registry", lambda blob: registry.__setitem__("v", blob))

    def period(serial, start, end, months=6):
        payload = lic.pack_payload(lic.KIND_PERIOD, serial, start, end, months)
        return lic.encode_code(payload, key.sign(payload))

    def machine(serial, until, guid=GUID):
        payload = lic.pack_payload(lic.KIND_MACHINE, serial, date(2026, 1, 1), until, 6, lic.machine_hash(guid))
        return lic.encode_code(payload, key.sign(payload))

    env = type("Env", (), {})()
    env.pub, env.period, env.machine, env.registry, env.folder = key.public_key(), period, machine, registry, \
        isolated_config
    return env


def at(y, m, d):
    return datetime(y, m, d, 15, 0, tzinfo=timezone.utc)


def test_sin_activar(env):
    status = lic.check(env.pub, at(2026, 11, 6), GUID)
    assert not status.valid and "no está activado" in status.message


def test_activar_periodo_y_validar(env):
    code = env.period(1001, date(2026, 7, 1), date(2026, 12, 31))
    status = lic.activate(code, env.pub, at(2026, 11, 6), GUID)
    assert status.valid and status.expires == date(2027, 5, 6)
    assert lic.check(env.pub, at(2027, 5, 6), GUID).valid
    assert not lic.check(env.pub, at(2027, 5, 7), GUID).valid           # venció


def test_codigo_de_un_solo_uso(env):
    code = env.period(1001, date(2026, 7, 1), date(2026, 12, 31))
    lic.activate(code, env.pub, at(2026, 11, 6), GUID)
    with pytest.raises(lic.LicenseError, match="ya fue utilizado"):
        lic.activate(code, env.pub, at(2026, 11, 7), GUID)


def test_un_solo_uso_aunque_borren_el_archivo(env):
    code = env.period(1001, date(2026, 7, 1), date(2026, 12, 31))
    lic.activate(code, env.pub, at(2026, 11, 6), GUID)
    lic.store_path().unlink()                                           # queda la copia del registro
    assert lic.check(env.pub, at(2026, 12, 1), GUID).valid
    with pytest.raises(lic.LicenseError, match="ya fue utilizado"):
        lic.activate(code, env.pub, at(2026, 12, 1), GUID)


def test_ventana_de_activacion(env):
    code = env.period(1001, date(2027, 1, 1), date(2027, 6, 30))
    with pytest.raises(lic.LicenseError, match="a partir del"):
        lic.activate(code, env.pub, at(2026, 11, 6), GUID)
    with pytest.raises(lic.LicenseError, match="debía activarse"):
        lic.activate(code, env.pub, at(2027, 7, 2), GUID)


def test_renovacion_suma_desde_el_vencimiento(env):
    lic.activate(env.period(1001, date(2026, 7, 1), date(2026, 12, 31)), env.pub, at(2026, 11, 6), GUID)
    status = lic.activate(env.period(1002, date(2027, 1, 1), date(2027, 6, 30)), env.pub, at(2027, 4, 20), GUID)
    assert status.expires == date(2027, 11, 6)


def test_codigo_falso_o_alterado(env):
    other_key = Ed25519PrivateKey.generate()
    payload = lic.pack_payload(lic.KIND_PERIOD, 7, date(2026, 1, 1), date(2030, 12, 31), 60)
    forged = lic.encode_code(payload, other_key.sign(payload))
    with pytest.raises(lic.LicenseError, match="no es válido"):
        lic.activate(forged, env.pub, at(2026, 11, 6), GUID)
    good = env.period(1001, date(2026, 7, 1), date(2026, 12, 31))
    tampered = good[:-3] + ("A" if good[-3] != "A" else "B") + good[-2:]
    with pytest.raises(lic.LicenseError):
        lic.activate(tampered, env.pub, at(2026, 11, 6), GUID)
    with pytest.raises(lic.LicenseError):
        lic.activate(good[:40], env.pub, at(2026, 11, 6), GUID)


def test_codigo_de_equipo(env):
    with pytest.raises(lic.LicenseError, match="otro equipo"):
        lic.activate(env.machine(2001, date(2027, 6, 30), guid=OTHER), env.pub, at(2026, 11, 6), GUID)
    status = lic.activate(env.machine(2002, date(2027, 6, 30)), env.pub, at(2026, 11, 6), GUID)
    assert status.valid and status.expires == date(2027, 6, 30)


def test_activacion_copiada_a_otro_equipo(env):
    lic.activate(env.period(1001, date(2026, 7, 1), date(2026, 12, 31)), env.pub, at(2026, 11, 6), GUID)
    status = lic.check(env.pub, at(2026, 11, 7), OTHER)
    assert not status.valid and "otro equipo" in status.message


def test_reloj_atrasado(env):
    lic.activate(env.period(1001, date(2026, 7, 1), date(2026, 12, 31)), env.pub, at(2026, 11, 6), GUID)
    assert lic.check(env.pub, at(2027, 3, 1), GUID).valid
    status = lic.check(env.pub, at(2026, 12, 1), GUID)                 # alguien atrasó el reloj
    assert not status.valid and "atrasada" in status.message


def test_formato_tolerante(env):
    code = env.period(1001, date(2026, 7, 1), date(2026, 12, 31))
    messy = "  " + code.lower().replace("-", " - ").replace("0", "o") + "\n"
    assert lic.parse_code(messy, env.pub).serial == 1001
    assert lic.parse_machine_code(lic.machine_code(GUID)) == lic.machine_hash(GUID)


def test_clave_publica_de_la_app_es_valida():
    assert lic._public_key() is not None
