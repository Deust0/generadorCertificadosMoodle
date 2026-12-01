"""
Campos obligatorios del perfil de Moodle.

En Clave Empresarial «Fecha de nacimiento» (`fechanacimiento`, texto dd/mm/aaaa) es obligatoria:
si está vacía, Moodle envía al estudiante a «Editar perfil» al iniciar sesión y no le deja ver el
curso ni emitir su certificado. Por eso se llena con una fecha fija a quien no la tenga (las fechas
ya registradas no se tocan).
"""

from __future__ import annotations

from typing import Callable

from ..moodle import MoodleError, MoodleWS

BIRTHDATE_FIELD = "fechanacimiento"
DEFAULT_BIRTHDATE = "01/01/1996"


def birthdate_customfields(value: str = DEFAULT_BIRTHDATE) -> list[dict]:
    return [{"type": BIRTHDATE_FIELD, "value": value}]


def has_birthdate(user: dict) -> bool:
    return any(cf.get("shortname") == BIRTHDATE_FIELD and str(cf.get("value") or "").strip()
               for cf in user.get("customfields") or [])


def fill_missing_birthdates(ws: MoodleWS, users: list[dict], log: Callable[[str], None]) -> int:
    """Pone DEFAULT_BIRTHDATE a los usuarios (dicts de core_user_get_users_by_field) sin fecha."""
    todo = [u for u in users if not has_birthdate(u)]
    done = 0
    for i in range(0, len(todo), 50):
        chunk = todo[i:i + 50]
        try:
            ws.update_users([{"id": u["id"], "customfields": birthdate_customfields()} for u in chunk])
            done += len(chunk)
        except MoodleError as e:
            log(f"  ⚠ No se pudo completar la fecha de nacimiento: {e}")
    if done:
        log(f"Fecha de nacimiento {DEFAULT_BIRTHDATE} puesta a {done} estudiante(s) que no la tenían "
            "(Moodle la exige para entrar al curso).")
    return done


def complete_profiles(ws: MoodleWS, usernames: list[str], log: Callable[[str], None]) -> int:
    try:
        users = list(ws.get_users_by_username(usernames).values())
    except MoodleError as e:
        log(f"  ⚠ No se pudo revisar el perfil de los estudiantes: {e}")
        return 0
    return fill_missing_birthdates(ws, users, log)
