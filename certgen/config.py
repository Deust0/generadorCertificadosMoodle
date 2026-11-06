"""
Configuración persistente de la aplicación.

Los datos no sensibles se guardan en %APPDATA%/GeneradorCertificados/config.json.
El token y la contraseña del administrador se guardan en el Administrador de
credenciales de Windows (keyring) cuando está disponible; si no, solo viven en
memoria mientras la app está abierta.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

try:
    import keyring
except Exception:  # pragma: no cover - keyring es opcional
    keyring = None

APP_NAME = "GeneradorCertificados"
KEYRING_SERVICE = "GeneradorCertificadosMoodle"


def config_dir() -> Path:
    base = Path(os.environ.get("APPDATA") or Path.home())
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


CONFIG_FILE = config_dir() / "config.json"


@dataclass
class Settings:
    base_url: str = "https://www.claveempresarialec.net"
    admin_user: str = ""
    output_dir: str = str(Path.home() / "Documents" / "Certificados")
    delay_seconds: float = 1.0
    student_role_id: int = 5
    email_placeholder_domain: str = "sincorreo.invalid"
    verify_ssl: bool = True
    remember_secrets: bool = True
    # Firma electrónica (.p12): solo se guardan las rutas; las contraseñas nunca se guardan
    esign_enabled: bool = False
    esign_file_1: str = ""
    esign_file_2: str = ""
    esign_slot_1: str = "firma_representante"
    esign_slot_2: str = "firma_profesor"
    # Secretos: no se serializan en el JSON
    ws_token: str = ""
    admin_password: str = ""

    _SECRETS = ("ws_token", "admin_password")

    @classmethod
    def load(cls) -> "Settings":
        data = {}
        if CONFIG_FILE.exists():
            try:
                data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        known = {f.name for f in fields(cls)}
        settings = cls(**{k: v for k, v in data.items() if k in known and k not in cls._SECRETS})
        if keyring and settings.remember_secrets:
            for name in cls._SECRETS:
                try:
                    setattr(settings, name, keyring.get_password(KEYRING_SERVICE, name) or "")
                except Exception:
                    pass
        return settings

    def save(self) -> None:
        data = {k: v for k, v in asdict(self).items() if k not in self._SECRETS}
        CONFIG_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        if not keyring:
            return
        for name in self._SECRETS:
            try:
                if self.remember_secrets and getattr(self, name):
                    keyring.set_password(KEYRING_SERVICE, name, getattr(self, name))
                else:
                    keyring.delete_password(KEYRING_SERVICE, name)
            except Exception:
                pass

    @property
    def secrets_supported(self) -> bool:
        return keyring is not None
