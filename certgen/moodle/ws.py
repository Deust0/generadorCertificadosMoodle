"""
Cliente de Web Services REST de Moodle (token).

Se usa para todo lo que Moodle expone de forma oficial: cursos, contenidos,
usuarios y matriculaciones. Ver README.md para la lista de funciones que
debe tener habilitadas el servicio externo.
"""

from __future__ import annotations

import time
from typing import Any, Iterable

import requests

from .errors import RETRY_DELAYS, MoodleError, network_message

REQUIRED_FUNCTIONS = [
    "core_webservice_get_site_info",
    "core_course_get_courses",
    "core_course_get_contents",
    "core_enrol_get_enrolled_users",
    "core_user_get_users_by_field",
    "core_user_create_users",
    "core_user_update_users",
    "enrol_manual_enrol_users",
]
OPTIONAL_FUNCTIONS = ["mod_customcert_list_issues"]


def _flatten(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    """Convierte dicts/listas anidados al formato key[0][campo]=valor de Moodle."""
    items: list[tuple[str, Any]] = []
    if isinstance(value, dict):
        for k, v in value.items():
            items += _flatten(v, f"{prefix}[{k}]" if prefix else str(k))
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            items += _flatten(v, f"{prefix}[{i}]")
    elif isinstance(value, bool):
        items.append((prefix, int(value)))
    elif value is not None:
        items.append((prefix, value))
    return items


def _chunks(seq: list, size: int) -> Iterable[list]:
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


class MoodleWS:
    def __init__(self, base_url: str, token: str, verify: bool = True, timeout: int = 60):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.http = requests.Session()
        self.http.verify = verify

    def call(self, function: str, **params) -> Any:
        if not self.token:
            raise MoodleError("No se ha configurado el token de Web Services.")
        data = [("wstoken", self.token), ("wsfunction", function),
                ("moodlewsrestformat", "json")] + _flatten(params)
        # Las consultas se reintentan ante cortes pasajeros; las que modifican datos no, para no
        # repetir una operación que Moodle quizá sí alcanzó a hacer.
        read_only = "_get_" in function or function.endswith(("_get_site_info", "list_issues"))
        delays = RETRY_DELAYS if read_only else ()
        for attempt in range(len(delays) + 1):
            try:
                resp = self.http.post(f"{self.base_url}/webservice/rest/server.php",
                                      data=data, timeout=self.timeout)
                resp.raise_for_status()
                result = resp.json()
                break
            except (requests.ConnectionError, requests.Timeout) as e:
                if attempt < len(delays):
                    time.sleep(delays[attempt])
                    continue
                raise MoodleError(f"Error de red llamando a {function}: {network_message(e)}") from e
            except ValueError as e:   # va antes: JSONDecodeError también es RequestException
                raise MoodleError(f"Respuesta no válida de Moodle en {function}.") from e
            except requests.RequestException as e:
                raise MoodleError(f"Error de red llamando a {function}: {network_message(e)}") from e
        if isinstance(result, dict) and "exception" in result:
            raise MoodleError(result.get("message", "Error desconocido"),
                              errorcode=result.get("errorcode", ""), function=function)
        return result

    # ─── Sitio ────────────────────────────────────────────────────────────────
    def site_info(self) -> dict:
        return self.call("core_webservice_get_site_info")

    def missing_functions(self, info: dict | None = None) -> tuple[list[str], list[str]]:
        """Devuelve (obligatorias_faltantes, opcionales_faltantes)."""
        info = info or self.site_info()
        available = {f["name"] for f in info.get("functions", [])}
        return ([f for f in REQUIRED_FUNCTIONS if f not in available],
                [f for f in OPTIONAL_FUNCTIONS if f not in available])

    # ─── Cursos ───────────────────────────────────────────────────────────────
    def get_courses(self) -> list[dict]:
        courses = self.call("core_course_get_courses")
        courses = [c for c in courses if c.get("format") != "site" and c.get("id") != 1]
        return sorted(courses, key=lambda c: c.get("fullname", "").lower())

    def get_certificate_activities(self, course_id: int) -> list[dict]:
        """Actividades customcert del curso: [{'cmid', 'instance', 'name', 'visible'}]."""
        sections = self.call("core_course_get_contents", courseid=course_id)
        certs = []
        for section in sections:
            for mod in section.get("modules", []):
                if mod.get("modname") == "customcert":
                    certs.append({"cmid": mod["id"], "instance": mod["instance"],
                                  "name": mod["name"], "visible": mod.get("visible", 1)})
        return certs

    def get_enrolled_users(self, course_id: int) -> list[dict]:
        return self.call("core_enrol_get_enrolled_users", courseid=course_id)

    # ─── Usuarios ─────────────────────────────────────────────────────────────
    def get_users_by_username(self, usernames: list[str]) -> dict[str, dict]:
        found: dict[str, dict] = {}
        for chunk in _chunks(usernames, 100):
            for u in self.call("core_user_get_users_by_field", field="username", values=chunk):
                found[u["username"]] = u
        return found

    def create_users(self, users: list[dict]) -> list[dict]:
        return self.call("core_user_create_users", users=users)

    def update_users(self, users: list[dict]) -> None:
        self.call("core_user_update_users", users=users)

    def enrol_users(self, course_id: int, user_ids: list[int], role_id: int) -> None:
        for chunk in _chunks(user_ids, 200):
            enrolments = [{"roleid": role_id, "userid": uid, "courseid": course_id} for uid in chunk]
            self.call("enrol_manual_enrol_users", enrolments=enrolments)

    # ─── Certificados ─────────────────────────────────────────────────────────
    def list_issues(self, customcert_id: int) -> list[dict] | None:
        """Certificados ya emitidos. Devuelve None si la función no está disponible."""
        try:
            issues, offset = [], 0
            while True:
                page = self.call("mod_customcert_list_issues", customcertid=customcert_id,
                                 limit=500, offset=offset)
                issues += page
                if len(page) < 500:
                    return issues
                offset += 500
        except MoodleError:
            return None
