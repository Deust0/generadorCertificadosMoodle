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
from .names import add_accents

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


def fix_accents(ws: MoodleWS, users: list[dict], log: Callable[[str], None]) -> dict[str, str]:
    """
    Pone en Moodle las tildes que faltan en nombres y apellidos («GARCIA» → «GARCÍA»), sin cambiar
    mayúsculas. Moodle imprime el nombre tal como está guardado. Devuelve {usuario: nombre nuevo}.
    """
    changes, renamed = [], {}
    for u in users:
        first, last = u.get("firstname", ""), u.get("lastname", "")
        new_first, new_last = add_accents(first), add_accents(last, surname=True)
        if (new_first, new_last) != (first, last):
            changes.append(({"id": u["id"], "firstname": new_first, "lastname": new_last},
                            u.get("username", ""), f"{first} {last}", f"{new_first} {new_last}"))
    for i in range(0, len(changes), 50):
        chunk = changes[i:i + 50]
        try:
            ws.update_users([c[0] for c in chunk])
        except MoodleError as e:
            log(f"  ⚠ No se pudieron poner las tildes en los nombres: {e}")
            continue
        for _, username, before, after in chunk:
            renamed[username] = after
            log(f"  ´ {before} → {after}")
    if renamed:
        log(f"Tildes puestas en {len(renamed)} nombre(s) para que el certificado salga bien escrito.")
    return renamed


def complete_profiles(ws: MoodleWS, usernames: list[str], log: Callable[[str], None],
                      birthdates: bool = True) -> dict[str, str]:
    """Antes de generar: tildes en los nombres y (si se entra como estudiante) fecha de nacimiento."""
    try:
        users = list(ws.get_users_by_username(usernames).values())
    except MoodleError as e:
        log(f"  ⚠ No se pudo revisar el perfil de los estudiantes: {e}")
        return {}
    renamed = fix_accents(ws, users, log)
    if birthdates:
        fill_missing_birthdates(ws, users, log)
    return renamed
