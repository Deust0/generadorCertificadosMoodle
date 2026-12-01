"""
Sesión web de Moodle (navegación HTML con cookies).

El plugin de certificados (mod_customcert) no expone por Web Services la vista
previa, la carga de plantillas ni la descarga de PDFs, así que esas acciones se
hacen igual que en el navegador, a partir del script original.
"""

from __future__ import annotations

import html
import re
import time
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .errors import RETRY_DELAYS, MoodleError, network_message

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/130.0 Safari/537.36 GeneradorCertificados")


class MoodleWebSession:
    def __init__(self, base_url: str, verify: bool = True, timeout: int = 60):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.http = requests.Session()
        self.http.verify = verify
        self.http.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        })
        self.sesskey: str = ""
        self.username: str = ""

    # ─── HTTP ─────────────────────────────────────────────────────────────────
    def url(self, path: str) -> str:
        return urljoin(self.base_url + "/", path.lstrip("/"))

    def get(self, path: str, **kwargs) -> requests.Response:
        kwargs.setdefault("timeout", self.timeout)
        for attempt in range(len(RETRY_DELAYS) + 1):   # GET no modifica nada: se puede reintentar
            try:
                return self.http.get(self.url(path), **kwargs)
            except (requests.ConnectionError, requests.Timeout) as e:
                if attempt == len(RETRY_DELAYS):
                    raise MoodleError(f"Error de red: {network_message(e)}") from e
                time.sleep(RETRY_DELAYS[attempt])
            except requests.RequestException as e:
                raise MoodleError(f"Error de red: {network_message(e)}") from e

    def post(self, path: str, data=None, **kwargs) -> requests.Response:
        kwargs.setdefault("timeout", self.timeout)
        try:
            return self.http.post(self.url(path), data=data, **kwargs)
        except requests.RequestException as e:
            raise MoodleError(f"Error de red: {network_message(e)}") from e

    # ─── Autenticación ────────────────────────────────────────────────────────
    def login(self, username: str, password: str) -> None:
        """Inicia sesión; lanza MoodleError con un motivo legible si falla."""
        login_path = "/login/index.php"
        page = self.get(login_path)
        page.raise_for_status()
        token = re.search(r'name="logintoken"\s+value="([^"]+)"', page.text)
        payload = {"anchor": "", "username": username, "password": password}
        if token:
            payload["logintoken"] = token.group(1)
        resp = self.post(login_path, data=payload,
                         headers={"Referer": self.url(login_path), "Origin": self.base_url})

        if "change_password.php" in resp.url:
            raise MoodleError("Moodle exige que el usuario cambie su contraseña.")
        if "policy.php" in resp.url:
            raise MoodleError("El usuario debe aceptar la política del sitio antes de continuar.")

        check = self.get("/user/profile.php")
        if "/login/" in check.url or "logout.php" not in check.text:
            msg = extract_notification(resp.text) or "Usuario o contraseña incorrectos."
            raise MoodleError(f"Inicio de sesión fallido: {msg}")
        self.username = username
        self.sesskey = find_sesskey(check.text)

    def refresh_sesskey(self) -> str:
        self.sesskey = find_sesskey(self.get("/my/").text)
        return self.sesskey

    def is_logged_in(self) -> bool:
        if not self.sesskey:
            return False
        try:
            resp = self.get("/user/profile.php")
        except MoodleError:
            return False
        return "/login/" not in resp.url and "logout.php" in resp.text

    def logout(self) -> None:
        try:
            if self.sesskey:
                self.get("/login/logout.php", params={"sesskey": self.sesskey}, timeout=15)
        except Exception:
            pass  # el cierre de sesión no debe interrumpir el flujo
        self.sesskey = ""


# ─── Utilidades HTML ──────────────────────────────────────────────────────────
def find_sesskey(text: str) -> str:
    match = (re.search(r'"sesskey":"([A-Za-z0-9]+)"', text)
             or re.search(r'sesskey=([A-Za-z0-9]+)', text))
    return match.group(1) if match else ""


def extract_notification(text: str) -> str:
    """Primer mensaje de error/aviso visible en una página de Moodle."""
    soup = BeautifulSoup(text, "html.parser")
    for selector in ("#loginerrormessage", ".loginerrors", ".alert-danger", ".errormessage",
                     ".alert-warning", ".notifyproblem", ".alert-info", ".box.generalbox"):
        node = soup.select_one(selector)
        if node and node.get_text(strip=True):
            return " ".join(node.get_text(" ", strip=True).split())[:300]
    return ""


def parse_form(text: str, *, form_id: str | None = None, has_field: str | None = None):
    """
    Devuelve (action, campos) del formulario indicado, con los valores que el
    navegador enviaría por defecto. campos es una lista de (nombre, valor).
    """
    soup = BeautifulSoup(text, "html.parser")
    form = None
    if form_id:
        form = soup.find("form", id=form_id)
    if form is None and has_field:
        for candidate in soup.find_all("form"):
            if candidate.find(attrs={"name": has_field}):
                form = candidate
                break
    if form is None:
        raise MoodleError("No se encontró el formulario esperado en la página de Moodle.")

    fields: list[tuple[str, str]] = []
    for el in form.find_all(["input", "select", "textarea"]):
        name = el.get("name")
        if not name or el.has_attr("disabled"):
            continue
        if el.name == "input":
            kind = (el.get("type") or "text").lower()
            if kind in ("submit", "button", "image", "reset", "file"):
                continue
            if kind in ("checkbox", "radio") and not el.has_attr("checked"):
                continue
            fields.append((name, el.get("value", "on" if kind == "checkbox" else "")))
        elif el.name == "select":
            options = el.find_all("option")
            selected = [o for o in options if o.has_attr("selected")]
            if not selected and options and not el.has_attr("multiple"):
                selected = [options[0]]
            for o in selected:
                fields.append((name, o.get("value", o.get_text())))
        else:
            fields.append((name, el.get_text()))
    action = html.unescape(form.get("action") or "")
    return action, fields


def set_field(fields: list[tuple[str, str]], name: str, value) -> list[tuple[str, str]]:
    """Reemplaza (o agrega) el valor de un campo de formulario."""
    out = [(k, v) for k, v in fields if k != name]
    out.append((name, str(value)))
    return out
