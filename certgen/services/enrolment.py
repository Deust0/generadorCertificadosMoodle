"""Alta masiva de usuarios y matriculación en un curso vía Web Services."""

from __future__ import annotations

from dataclasses import dataclass, field
from threading import Event
from typing import Callable

from ..moodle import MoodleError, MoodleWS
from .importer import Participant
from .names import needs_fix, proper_name
from .profile import birthdate_customfields, fill_missing_birthdates

PASSWORD_CEDULA = "cedula"
PASSWORD_FIXED = "fixed"


@dataclass
class EnrolmentOptions:
    course_id: int
    role_id: int = 5
    password_mode: str = PASSWORD_CEDULA
    fixed_password: str = ""
    reset_existing_passwords: bool = False
    fix_name_case: bool = True        # «MARIA PEREZ» → «María Pérez» en las cuentas que ya existían
    email_domain: str = "sincorreo.invalid"


@dataclass
class EnrolmentResult:
    created: list[str] = field(default_factory=list)
    existing: list[str] = field(default_factory=list)
    enrolled: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)


def _password_for(p: Participant, opts: EnrolmentOptions) -> str:
    if p.password:
        return p.password
    return opts.fixed_password if opts.password_mode == PASSWORD_FIXED else p.cedula


def _fix_case(ws: MoodleWS, user: dict, log: Callable[[str], None]) -> bool:
    """Escribe con mayúscula inicial y con tildes el nombre y apellido de una cuenta."""
    first, last = user.get("firstname", ""), user.get("lastname", "")
    if not (needs_fix(first) or needs_fix(last, surname=True)):
        return False
    try:
        ws.update_users([{"id": user["id"], "firstname": proper_name(first),
                          "lastname": proper_name(last, surname=True)}])
        log(f"  Aa {first} {last} → {proper_name(first)} {proper_name(last, surname=True)}")
        return True
    except MoodleError as e:
        log(f"  ⚠ No se pudo corregir el nombre de {user.get('username', user['id'])}: {e}")
        return False


def fix_course_name_case(ws: MoodleWS, course_id: int, log: Callable[[str], None],
                         only_ids: set[int] | None = None) -> int:
    """Corrige las mayúsculas de los nombres de los estudiantes de un curso. Devuelve cuántos cambió."""
    changed = 0
    for user in ws.get_enrolled_users(course_id):
        if only_ids is not None and user.get("id") not in only_ids:
            continue
        if _fix_case(ws, user, log):
            changed += 1
    return changed


def users_needing_fix(users: list[dict]) -> list[dict]:
    return [u for u in users if needs_fix(u.get("firstname", "")) or needs_fix(u.get("lastname", ""), surname=True)]


def enrol_participants(ws: MoodleWS, participants: list[Participant], opts: EnrolmentOptions,
                       log: Callable[[str], None], progress: Callable[[float], None],
                       cancel: Event | None = None) -> EnrolmentResult:
    result = EnrolmentResult()
    valid = [p for p in participants if p.ok]
    for p in participants:
        if not p.ok:
            result.failed[p.cedula or f"fila {p.row}"] = "; ".join(p.errors)

    if not valid:
        log("No hay filas válidas para procesar.")
        return result

    log(f"Buscando {len(valid)} usuarios en Moodle…")
    existing = ws.get_users_by_username([p.cedula for p in valid])
    progress(0.1)

    # 1. Crear los usuarios que no existen (uno a uno para aislar errores por fila)
    to_create = [p for p in valid if p.cedula not in existing]
    log(f"Usuarios existentes: {len(valid) - len(to_create)} · por crear: {len(to_create)}")
    user_ids: dict[str, int] = {u: d["id"] for u, d in existing.items()}
    for i, p in enumerate(to_create, 1):
        if cancel and cancel.is_set():
            log("Proceso cancelado por el usuario.")
            return result
        payload = {
            "username": p.cedula,
            "password": _password_for(p, opts),
            "firstname": p.nombres,
            "lastname": p.apellidos or ".",
            "email": p.email or f"{p.cedula}@{opts.email_domain}",
            "idnumber": p.cedula,
            "auth": "manual",
            "customfields": birthdate_customfields(),   # obligatoria para entrar al curso
        }
        try:
            created = ws.create_users([payload])
            user_ids[p.cedula] = created[0]["id"]
            result.created.append(p.cedula)
            log(f"  ✔ Creado: {p.fullname} ({p.cedula})")
        except MoodleError as e:
            result.failed[p.cedula] = str(e)
            log(f"  ✖ {p.fullname} ({p.cedula}): {e}")
        progress(0.1 + 0.6 * i / max(len(to_create), 1))

    # 2. Restablecer contraseña de existentes (opcional) y corregir mayúsculas de sus nombres
    for p in valid:
        if p.cedula in existing:
            result.existing.append(p.cedula)
            if opts.fix_name_case:
                _fix_case(ws, existing[p.cedula], log)
            if opts.reset_existing_passwords:
                try:
                    ws.update_users([{"id": existing[p.cedula]["id"],
                                      "password": _password_for(p, opts)}])
                    log(f"  ↻ Contraseña restablecida: {p.cedula}")
                except MoodleError as e:
                    log(f"  ⚠ No se pudo restablecer la contraseña de {p.cedula}: {e}")

    fill_missing_birthdates(ws, [existing[p.cedula] for p in valid if p.cedula in existing], log)

    # 3. Matricular (la matriculación manual es idempotente en Moodle)
    ids = [user_ids[p.cedula] for p in valid if p.cedula in user_ids]
    if ids:
        log(f"Matriculando {len(ids)} usuarios en el curso…")
        try:
            ws.enrol_users(opts.course_id, ids, opts.role_id)
            result.enrolled = [p.cedula for p in valid if p.cedula in user_ids]
        except MoodleError as e:
            log(f"  ✖ Error al matricular: {e}")
            for p in valid:
                if p.cedula in user_ids:
                    result.failed.setdefault(p.cedula, f"No matriculado: {e}")
    progress(1.0)
    return result
