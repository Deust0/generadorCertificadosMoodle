"""Cortes de red pasajeros: las consultas se reintentan y el error se explica en español."""
import pytest
import requests

from certgen.moodle import MoodleError, MoodleWS, errors
from certgen.moodle import ws as ws_mod

RESET = requests.ConnectionError("('Connection aborted.', ConnectionResetError(10054, 'host remoto', None, 10054, None))")


class Resp:
    def raise_for_status(self):
        pass

    def json(self):
        return {"release": "4.0.1"}


def make(monkeypatch, fails):
    monkeypatch.setattr(ws_mod.time, "sleep", lambda _s: None)
    client = MoodleWS("https://x", "t")
    calls = []

    def post(*_a, **_k):
        calls.append(1)
        if len(calls) <= fails:
            raise RESET
        return Resp()

    client.http.post = post
    return client, calls


def test_reintenta_consulta(monkeypatch):
    client, calls = make(monkeypatch, fails=2)
    assert client.site_info()["release"] == "4.0.1"
    assert len(calls) == 3


def test_mensaje_claro_si_persiste(monkeypatch):
    client, calls = make(monkeypatch, fails=9)
    with pytest.raises(MoodleError, match="servidor cerró la conexión"):
        client.site_info()
    assert len(calls) == 1 + len(errors.RETRY_DELAYS)


def test_no_reintenta_modificaciones(monkeypatch):
    client, calls = make(monkeypatch, fails=9)
    with pytest.raises(MoodleError):
        client.update_users([{"id": 1}])
    assert len(calls) == 1
