"""Configuración común de las pruebas: sin red y sin tocar la configuración real del usuario."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Redirige %APPDATA%/GeneradorCertificados a una carpeta temporal."""
    import certgen.config as cfg
    import certgen.services.course_store as store
    import certgen.services.signature_image as sigimg

    folder = tmp_path / "config"
    folder.mkdir()
    for module in (cfg, store, sigimg):
        monkeypatch.setattr(module, "config_dir", lambda: folder)
    monkeypatch.setattr(cfg, "CONFIG_FILE", folder / "config.json")
    monkeypatch.setattr(cfg, "keyring", None)
    return folder
