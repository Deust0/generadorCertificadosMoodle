"""Datos del certificado guardados por curso (y valores por defecto globales)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..config import config_dir

GLOBAL_KEYS = ("ciudad", "institucion", "profesor", "modalidad", "cargo_profesor", "representante",
               "cargo_representante", "firma_profesor", "firma_representante")


def _dir() -> Path:
    path = config_dir() / "cursos"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # archivo inexistente o dañado: se empieza de cero
        return {}


def _write(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load(course_id: int) -> dict:
    data = _read(_dir() / f"{course_id}.json")
    data.setdefault("inputs", {})
    defaults = _read(_dir() / "_predeterminados.json")
    for key, value in defaults.items():
        data["inputs"].setdefault(key, value)
    return data


def save(course_id: int, data: dict) -> None:
    _write(_dir() / f"{course_id}.json", data)
    # Recordar ciudad/institución/… para el próximo curso
    defaults = _read(_dir() / "_predeterminados.json")
    for key in GLOBAL_KEYS:
        if data.get("inputs", {}).get(key):
            defaults[key] = data["inputs"][key]
    _write(_dir() / "_predeterminados.json", defaults)


def signature(template_id: int | None, values: dict[str, str]) -> str:
    raw = json.dumps({"t": template_id, "v": values}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()
