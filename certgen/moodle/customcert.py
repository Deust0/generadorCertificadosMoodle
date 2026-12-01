"""
Operaciones sobre el plugin mod_customcert mediante la sesión web.

- Listar plantillas del sitio (Administración > Plantillas de certificados).
- Vista previa en PDF de una plantilla (botón "Vista previa" del editor).
- Cargar una plantilla del sitio en el certificado de un curso.
- Crear la actividad de certificado en un curso.
- Descargar certificados (como administrador o como el propio estudiante).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .errors import MoodleError
from .web import MoodleWebSession, extract_notification, find_sesskey, parse_form, set_field

CERT_VIEW = "/mod/customcert/view.php"


@dataclass
class Template:
    id: int
    name: str

    def __str__(self) -> str:
        return f"{self.name}  (#{self.id})"


@dataclass
class Element:
    id: int
    tid: int
    name: str
    kind: str        # tipo tal como lo muestra el editor (text, studentname, …)
    edit_url: str

    @property
    def is_student_name(self) -> bool:
        return bool(re.search(r"studentname|student name|nombre del (estudiante|alumno)", self.kind, re.I))


@dataclass
class ElementForm:
    """Formulario de edición de un elemento, con los valores que tiene guardados."""
    element: Element
    action: str
    fields: list[tuple[str, str]]

    def get(self, name: str, default: str = "") -> str:
        return next((v for k, v in self.fields if k == name), default)

    def set(self, name: str, value) -> None:
        self.fields = set_field(self.fields, name, value)

    def has(self, name: str) -> bool:
        return any(k == name for k, _ in self.fields)

    @property
    def is_text(self) -> bool:
        return self.has("text")

    @property
    def fontsize(self) -> int:
        try:
            return int(float(self.get("fontsize", "12")))
        except ValueError:
            return 12

    @property
    def width(self) -> float:
        try:
            return float(self.get("width", "0") or 0)
        except ValueError:
            return 0.0


def _image_option(page_html: str, filename: str) -> str | None:
    """id del archivo `filename` en la lista de imágenes del formulario de un elemento."""
    soup = BeautifulSoup(page_html, "html.parser")
    select = soup.find("select", attrs={"name": "fileid"})
    if not select:
        return None
    for option in select.find_all("option"):
        if filename in option.get_text() and option.get("value") not in (None, "", "0"):
            return option["value"]
    return None


def is_pdf(resp) -> bool:
    return "pdf" in resp.headers.get("Content-Type", "").lower() or resp.content[:4] == b"%PDF"


class CustomCertManager:
    """Acciones de gestión; requiere una sesión web de administrador o docente."""

    def __init__(self, web: MoodleWebSession):
        self.web = web

    # ─── Plantillas ───────────────────────────────────────────────────────────
    def list_site_templates(self) -> list[Template]:
        resp = self.web.get("/mod/customcert/manage_templates.php")
        if "/login/" in resp.url:
            raise MoodleError("La sesión de administrador expiró.")
        soup = BeautifulSoup(resp.text, "html.parser")
        templates: dict[int, Template] = {}
        for row in soup.find_all("tr"):
            link = row.find("a", href=re.compile(r"edit\.php\?tid=\d+"))
            if not link:
                continue
            tid = int(re.search(r"tid=(\d+)", link["href"]).group(1))
            cell = row.find("td")
            name = cell.get_text(" ", strip=True) if cell else ""
            templates[tid] = Template(tid, name or link.get_text(strip=True) or f"Plantilla {tid}")
        if not templates and "manage_templates" not in resp.url:
            raise MoodleError("No se pudo abrir la gestión de plantillas (¿permisos de administrador?).")
        return sorted(templates.values(), key=lambda t: t.name.lower())

    def preview_template(self, tid: int) -> bytes:
        """PDF de vista previa de una plantilla, generado con los datos del administrador."""
        resp = self.web.get("/mod/customcert/edit.php", params={"tid": tid})
        action, fields = parse_form(resp.text, has_field="previewbtn")
        fields = set_field(fields, "previewbtn", "Vista previa")
        result = self.web.post(urljoin(resp.url, action) if action else resp.url, data=fields)
        if not is_pdf(result):
            reason = extract_notification(result.text) or "Moodle no devolvió un PDF."
            raise MoodleError(f"No se pudo generar la vista previa: {reason}")
        return result.content

    def get_activity_template_id(self, cmid: int) -> int:
        """tid de la plantilla propia de una actividad de certificado."""
        resp = self.web.get(CERT_VIEW, params={"id": cmid})
        match = re.search(r"edit\.php\?tid=(\d+)", resp.text)
        if not match:
            raise MoodleError("No se encontró el editor de la plantilla de esta actividad "
                              "(¿la cuenta de administrador tiene permiso de gestión?).")
        return int(match.group(1))

    def load_template(self, cmid: int, site_template_id: int) -> None:
        """Reemplaza el diseño del certificado de la actividad por una plantilla del sitio."""
        tid = self.get_activity_template_id(cmid)
        sesskey = self.web.sesskey or self.web.refresh_sesskey()
        resp = self.web.get("/mod/customcert/load_template.php",
                            params={"tid": tid, "ltid": site_template_id,
                                    "confirm": 1, "sesskey": sesskey})
        if "edit.php" not in resp.url:
            reason = extract_notification(resp.text) or "respuesta inesperada"
            raise MoodleError(f"No se pudo cargar la plantilla: {reason}")

    def create_site_template(self, name: str, width_mm: int = 297, height_mm: int = 210) -> Template:
        """Crea una plantilla del sitio vacía (por defecto A4 horizontal)."""
        page = self.web.get("/mod/customcert/manage_templates.php")
        # El botón «Crear plantilla» es un formulario GET con contextid oculto (contexto del sistema)
        match = (re.search(r"edit\.php\?contextid=(\d+)", page.text)
                 or re.search(r'name="contextid"\s+value="(\d+)"', page.text))
        contextid = match.group(1) if match else "1"
        resp = self.web.get("/mod/customcert/edit.php", params={"contextid": contextid})
        action, fields = parse_form(resp.text, has_field="pagewidth_0")
        fields = set_field(fields, "name", name)
        fields = set_field(fields, "pagewidth_0", width_mm)
        fields = set_field(fields, "pageheight_0", height_mm)
        fields = set_field(fields, "submitbtn", "Guardar cambios")
        result = self.web.post(urljoin(resp.url, action) if action else resp.url, data=fields)
        created = re.search(r"edit\.php\?tid=(\d+)", result.url)
        if not created:
            reason = extract_notification(result.text) or "Moodle no confirmó la creación"
            raise MoodleError(f"No se pudo crear la plantilla: {reason}")
        return Template(int(created.group(1)), name)

    def copy_template_into(self, tid: int, source_tid: int) -> None:
        """Reemplaza el contenido de la plantilla `tid` por una copia de `source_tid`."""
        sesskey = self.web.sesskey or self.web.refresh_sesskey()
        copy = self.web.get("/mod/customcert/load_template.php",
                            params={"tid": tid, "ltid": source_tid, "confirm": 1, "sesskey": sesskey})
        if "edit.php" not in copy.url:
            reason = extract_notification(copy.text) or "respuesta inesperada"
            raise MoodleError(f"No se pudo copiar el diseño: {reason}")

    def create_site_template_from(self, name: str, source_tid: int) -> Template:
        """
        Crea una plantilla del sitio y le copia el diseño (páginas, elementos e imágenes)
        de otra plantilla, por ejemplo la del certificado de un curso.
        """
        template = self.create_site_template(name)
        try:
            self.copy_template_into(template.id, source_tid)
        except MoodleError as e:
            raise MoodleError(f"Se creó la plantilla «{name}» pero no se pudo copiar el diseño: {e}") from None
        return template

    def rename_template(self, tid: int, name: str) -> None:
        resp = self.web.get("/mod/customcert/edit.php", params={"tid": tid})
        action, fields = parse_form(resp.text, has_field="submitbtn")
        if not any(k == "name" for k, _ in fields):
            raise MoodleError("Esta plantilla no se puede renombrar desde aquí.")
        fields = set_field(fields, "name", name)
        result = self.web.post(urljoin(resp.url, action) if action else resp.url, data=fields)
        if "_qf__" in result.text and extract_notification(result.text):
            raise MoodleError(f"No se pudo renombrar la plantilla: {extract_notification(result.text)}")

    def remove_element_image(self, element: Element, filename: str | None = None) -> None:
        """Quita la imagen del elemento y, si se indica, borra ese archivo del área de imágenes."""
        resp = self.web.get(element.edit_url)
        action, fields = parse_form(resp.text, has_field="fileid")
        if filename:
            draft = next((v for k, v in fields if k == "customcertimage"), "")
            client = re.search(r'"client_id":"([^"]+)"', resp.text)
            if draft:
                self.web.post("/repository/draftfiles_ajax.php?action=delete", data={
                    "sesskey": find_sesskey(resp.text) or self.web.sesskey, "itemid": draft,
                    "filepath": "/", "filename": filename, "client_id": client.group(1) if client else ""})
        form = ElementForm(element, urljoin(resp.url, action) if action else resp.url, fields)
        form.set("fileid", 0)
        self.save_element_form(form)

    def template_edit_url(self, tid: int) -> str:
        return self.web.url(f"/mod/customcert/edit.php?tid={tid}")

    def preview_activity(self, cmid: int) -> bytes:
        return self.preview_template(self.get_activity_template_id(cmid))

    # ─── Elementos de una plantilla ───────────────────────────────────────────
    def list_elements(self, tid: int) -> list[Element]:
        """Elementos de todas las páginas de la plantilla, en el orden del editor."""
        resp = self.web.get("/mod/customcert/edit.php", params={"tid": tid})
        if "/login/" in resp.url:
            raise MoodleError("La sesión de administrador expiró.")
        soup = BeautifulSoup(resp.text, "html.parser")
        elements: dict[int, Element] = {}
        for row in soup.find_all("tr"):
            link = row.find("a", href=re.compile(r"edit_element\.php\?.*action=edit"))
            if not link:
                continue
            match = re.search(r"[?&;]id=(\d+)", link["href"].replace("&amp;", "&"))
            if not match:
                continue
            cells = row.find_all("td")
            name = cells[0].get_text(" ", strip=True) if cells else ""
            kind = cells[1].get_text(" ", strip=True) if len(cells) > 1 else ""
            eid = int(match.group(1))
            elements[eid] = Element(eid, tid, name, kind, urljoin(resp.url, link["href"]))
        return list(elements.values())

    def count_pages(self, tid: int) -> int:
        resp = self.web.get("/mod/customcert/edit.php", params={"tid": tid})
        return max(len(set(re.findall(r'name="pagewidth_(\d+)"', resp.text))), 1)

    def page_ids(self, tid: int) -> list[int]:
        resp = self.web.get("/mod/customcert/edit.php", params={"tid": tid})
        return [int(x) for x in dict.fromkeys(re.findall(r'name="element_(\d+)"', resp.text))]

    def get_element_form(self, element: Element, has_field: str = "fontsize") -> ElementForm:
        resp = self.web.get(element.edit_url)
        action, fields = parse_form(resp.text, has_field=has_field)
        return ElementForm(element, urljoin(resp.url, action) if action else resp.url, fields)

    def save_element_form(self, form: ElementForm) -> None:
        # Moodle 4.0 usa «submitbutton»; versiones recientes, «savechanges»
        fields = set_field(form.fields, "submitbutton", "Guardar cambios")
        fields = set_field(fields, "savechanges", "Guardar cambios")
        resp = self.web.post(form.action, data=fields)
        # Si se guardó, Moodle vuelve al editor (edit.php); si hay errores, muestra otra vez el formulario
        if "edit_element.php" in resp.url and "_qf__mod_customcert_edit_element_form" in resp.text:
            soup = BeautifulSoup(resp.text, "html.parser")
            errors = [e.get_text(" ", strip=True) for e in soup.select(".error, .invalid-feedback")
                      if e.get_text(strip=True)]
            raise MoodleError(f"Moodle rechazó los cambios del elemento «{form.element.name}»: "
                              f"{'; '.join(errors) or extract_notification(resp.text) or 'error desconocido'}")

    def add_element(self, tid: int, page_id: int, kind: str, values: dict) -> None:
        """Agrega un elemento (text, image, qrcode, studentname…) con los valores indicados."""
        url = self.web.url(f"/mod/customcert/edit_element.php?tid={tid}&element={kind}"
                           f"&pageid={page_id}&action=add")
        resp = self.web.get(url)
        action, fields = parse_form(resp.text, has_field="name")
        if not fields:
            raise MoodleError(f"Moodle no permitió agregar un elemento de tipo «{kind}».")
        form = ElementForm(Element(0, tid, str(values.get("name", kind)), kind, url),
                           urljoin(resp.url, action) if action else resp.url, fields)
        for key, value in values.items():
            form.set(key, value)
        self.save_element_form(form)

    def delete_element(self, tid: int, element_id: int) -> None:
        sesskey = self.web.sesskey or self.web.refresh_sesskey()
        self.web.get("/mod/customcert/edit.php", params={
            "tid": tid, "action": "deleteelement", "aid": element_id, "confirm": 1, "sesskey": sesskey})

    def set_positions(self, tid: int, positions: dict[int, tuple[float, float]]) -> None:
        """Posición (mm) de varios elementos, como la guarda «Cambiar la posición de los elementos»."""
        values = [{"id": eid, "posx": int(round(x)), "posy": int(round(y))} for eid, (x, y) in positions.items()]
        resp = self.web.post("/mod/customcert/ajax.php", data={"tid": tid, "values": json.dumps(values)})
        if resp.status_code != 200 or "/login/" in resp.url or '"error"' in resp.text[:500]:
            raise MoodleError("Moodle no aceptó las posiciones de los elementos.")

    def element_positions(self, page_id: int) -> dict[int, dict]:
        """Datos guardados de cada elemento de una página (posx, posy, ancho…)."""
        resp = self.web.get("/mod/customcert/rearrange.php", params={"pid": page_id})
        match = re.search(r"rearrange\.init\((?:Y,\s*)?\"?\d+\"?,\s*(\{[^{}]*\}),\s*(\{.*?\}\})\);", resp.text, re.S)
        if not match:
            return {}
        try:
            return {int(k): v for k, v in json.loads(match.group(2)).items()}
        except ValueError:
            return {}

    # ─── Imágenes (firmas, fondo) ─────────────────────────────────────────────
    def set_element_image(self, element: Element, png: bytes, filename: str) -> None:
        """
        Sube `png` al área de imágenes del certificado y la asigna al elemento «Imagen»
        (o «Imagen de fondo»). Si ya existe un archivo con ese nombre, lo reutiliza.
        """
        resp = self.web.get(element.edit_url)
        file_id = _image_option(resp.text, filename)
        if not file_id:
            action, fields = parse_form(resp.text, has_field="fileid")
            draft = next((v for k, v in fields if k == "customcertimage"), "")
            if not draft:
                raise MoodleError(f"El elemento «{element.name}» no permite subir imágenes.")
            self._upload_to_draft(resp.text, draft, filename, png)
            self.save_element_form(ElementForm(element, urljoin(resp.url, action) if action else resp.url,
                                               fields))
            resp = self.web.get(element.edit_url)
            file_id = _image_option(resp.text, filename)
            if not file_id:
                raise MoodleError(f"Moodle no guardó la imagen «{filename}».")
        action, fields = parse_form(resp.text, has_field="fileid")
        form = ElementForm(element, urljoin(resp.url, action) if action else resp.url, fields)
        form.set("fileid", file_id)
        self.save_element_form(form)

    def _upload_to_draft(self, page_html: str, draft_itemid: str, filename: str, data: bytes) -> None:
        repo = re.search(r'"(\d+)":\{"id":"\d+","name":"[^"]*","type":"upload"', page_html)
        ctx = re.search(r'"context":\{"id":(\d+)', page_html)
        client = re.search(r'"client_id":"([^"]+)"', page_html)
        if not repo:
            raise MoodleError("El sitio no tiene habilitado el repositorio «Subir un archivo».")
        sesskey = find_sesskey(page_html) or self.web.sesskey
        resp = self.web.post(
            "/repository/repository_ajax.php?action=upload",
            data={"sesskey": sesskey, "repo_id": repo.group(1), "itemid": draft_itemid,
                  "ctx_id": ctx.group(1) if ctx else "1", "client_id": client.group(1) if client else "",
                  "title": filename, "savepath": "/", "author": "Generador de certificados",
                  "license": "allrightsreserved", "maxbytes": "-1", "areamaxbytes": "-1", "env": "filemanager"},
            files={"repo_upload_file": (filename, data, "image/png")})
        try:
            result = resp.json()
        except ValueError:
            raise MoodleError("Moodle no aceptó la imagen (respuesta inesperada al subirla).") from None
        if result.get("error"):
            raise MoodleError(f"Moodle no aceptó la imagen: {result['error']}")

    # ─── Actividad ────────────────────────────────────────────────────────────
    def activity_settings(self, cmid: int) -> dict[str, str]:
        resp = self.web.get("/course/modedit.php", params={"update": cmid})
        _, fields = parse_form(resp.text, has_field="modulename")
        return dict(fields)

    # ─── Actividad ────────────────────────────────────────────────────────────
    def create_activity(self, course_id: int, name: str, section: int = 0) -> None:
        resp = self.web.get("/course/modedit.php", params={
            "add": "customcert", "type": "", "course": course_id,
            "section": section, "return": 0, "sr": 0})
        action, fields = parse_form(resp.text, has_field="modulename")
        fields = set_field(fields, "name", name)
        fields = set_field(fields, "submitbutton2", "Guardar cambios y regresar al curso")
        result = self.web.post(urljoin(resp.url, action) if action else resp.url, data=fields)
        if "course/view.php" not in result.url:
            reason = extract_notification(result.text) or "revise el formulario en Moodle"
            raise MoodleError(f"No se pudo crear la actividad: {reason}")

    # ─── Descargas ────────────────────────────────────────────────────────────
    def issued_user_ids(self, cmid: int) -> set[int]:
        """
        Usuarios a quienes ya se emitió el certificado (informe de la actividad, todas las páginas).
        """
        ids: set[int] = set()
        for page in range(200):
            resp = self.web.get(CERT_VIEW, params={"id": cmid, "perpage": 5000, "page": page})
            if "/login/" in resp.url:
                raise MoodleError("La sesión de administrador expiró.")
            found = {int(x) for x in re.findall(r"downloadissue=(\d+)", resp.text)}
            if not found - ids:
                break
            ids |= found
        return ids

    def download_issue(self, cmid: int, user_id: int) -> bytes | None:
        """
        Certificado de un usuario, tal como lo ve el administrador.

        Ojo: Moodle entrega el PDF aunque el certificado no se haya emitido, y en ese caso el QR
        y el código de verificación salen vacíos. Use `issued_user_ids` para saber si ya se emitió.
        """
        resp = self.web.get(CERT_VIEW, params={"id": cmid, "downloadissue": user_id})
        return resp.content if is_pdf(resp) else None


def download_own_certificate(web: MoodleWebSession, cmid: int) -> bytes:
    """
    Descarga el certificado del usuario autenticado en `web` (lo emite si no existía).
    Las versiones nuevas del plugin exigen POST con sesskey; las antiguas aceptan GET.
    """
    resp = web.post(CERT_VIEW, data={"id": cmid, "downloadown": 1, "sesskey": web.sesskey})
    if not is_pdf(resp):
        resp = web.get(CERT_VIEW, params={"id": cmid, "downloadown": 1})
    if not is_pdf(resp):
        if "/user/edit.php" in resp.url:
            raise MoodleError(incomplete_profile_message(resp.text))
        reason = extract_notification(resp.text) or "Moodle no devolvió el PDF"
        raise MoodleError(f"Certificado no disponible: {reason}")
    return resp.content


def incomplete_profile_message(html: str) -> str:
    """
    Moodle manda a «Editar perfil» a quien tiene campos obligatorios vacíos y no le deja ver el
    curso hasta completarlos. Devuelve el aviso con los campos vacíos que se puedan identificar.
    """
    soup = BeautifulSoup(html, "html.parser")
    missing = []
    for item in soup.select("div.fitem"):
        mark = item.select_one('[title="Requerido"], [title="Required"], .req')
        field = item.select_one("input[type=text], input[type=email], textarea, select")
        if not mark or field is None:
            continue
        empty = (not (field.get("value") or "").strip() if field.name == "input"
                 else not field.get_text(strip=True) if field.name == "textarea"
                 else not (field.select_one("option[selected]") or {}).get("value", ""))
        label = item.select_one("label")
        if empty and label and label.get_text(strip=True):
            missing.append(" ".join(label.get_text(" ", strip=True).split()))
    detail = f" Campos vacíos: {', '.join(dict.fromkeys(missing))}." if missing else ""
    return ("Perfil incompleto en Moodle: el estudiante tiene campos obligatorios sin llenar y Moodle no "
            "le deja ver el curso hasta completarlos." + detail + " Complételos en Administración del "
            "sitio › Usuarios › (estudiante) › Editar perfil y vuelva a generar.")
