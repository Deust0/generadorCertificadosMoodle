"""
Preparación del certificado de un curso:

1. Carga la plantilla del sitio (con marcadores {{…}}) en la actividad del curso.
2. Reemplaza los marcadores por los valores ingresados en la interfaz.
3. Genera la vista previa, revisa el diseño y, si algo se sale o se superpone,
   reduce el tamaño de letra de los elementos afectados y vuelve a revisar.

La plantilla del sitio nunca se modifica: es el «molde» que se vuelve a cargar
cada vez que cambian los datos.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from ..moodle import CustomCertManager, ElementForm, MoodleError
from . import layout
from .designer import PT_MM, is_serif, text_width_mm, top_for_baseline
from .signature_image import SignatureError, prepare_signature
from .variables import ScanResult, clean_value, image_key, plain_text, scan_texts, spec_for, substitute

MAX_ROUNDS = 8
MIN_SCALE = 0.6           # no reducir la letra por debajo del 60 % del original
MIN_FONT = 7


@dataclass
class SetupReport:
    pdf: bytes
    pages: int = 1
    adjustments: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


@dataclass(eq=False)
class Adjustable:
    form: ElementForm
    text: str                 # texto visible (para ubicarlo en el PDF)
    size: int
    original: int
    student_name: bool = False
    wrapped: bool = False
    base_posy: float | None = None   # posición original (mm), para mantener la línea base al achicar

    @property
    def min_size(self) -> int:
        return min(self.original, max(MIN_FONT, math.ceil(self.original * MIN_SCALE)))

    def matches(self, line: layout.TextLine) -> bool:
        own = layout.norm(self.text)
        if not own:
            return False
        # La línea puede ser un trozo de este elemento (texto en varias líneas) o un
        # renglón donde este elemento va junto a otro (cada uno es un «span»).
        pieces = [line.text] + [text for _, _, text in line.spans]
        for piece in map(layout.norm, pieces):
            if piece == own or (len(piece) >= 4 and piece in own):
                return True
        return False


NO_TEXT_KINDS = {"bgimage", "image", "qrcode", "border", "digitalsignature"}


def scan_template(manager: CustomCertManager, tid: int) -> tuple[ScanResult, list[ElementForm]]:
    """
    Lee los formularios de los elementos que tienen texto (se omiten imágenes, QR, bordes…)
    y detecta los espacios de firma: elementos «Imagen» llamados firma_profesor, firma_representante…
    """
    forms = []
    images: dict[str, list[int]] = {}
    has_qr = False
    for element in manager.list_elements(tid):
        kind = element.kind.lower()
        has_qr = has_qr or kind == "qrcode"
        if kind == "image" and (key := image_key(element.name)):
            images.setdefault(key, []).append(element.id)
        if kind in NO_TEXT_KINDS:
            continue
        try:
            forms.append(manager.get_element_form(element))
        except MoodleError:
            continue   # elemento sin tipografía (imagen, firma…): no lleva variables
    scan = scan_texts({f.element.id: f.get("text") for f in forms if f.is_text})
    scan.images, scan.has_qr = images, has_qr
    return scan, forms


def apply_certificate(manager: CustomCertManager, cmid: int, site_template_id: int | None,
                      values: dict[str, str], log: Callable[[str], None],
                      preview_name: str = "", longest_name: str = "",
                      images: dict[str, tuple[str, bool]] | None = None) -> SetupReport:
    """
    `images`: firma_… → (archivo de imagen, quitar fondo) para los elementos «Imagen» de firma.
    Las firmas sin imagen elegida conservan la que traiga la plantilla.
    """
    if site_template_id:
        log("Cargando la plantilla en el certificado del curso…")
        manager.load_template(cmid, site_template_id)
    tid = manager.get_activity_template_id(cmid)

    log("Leyendo los elementos del certificado…")
    scan, forms = scan_template(manager, tid)
    missing = [spec_for(k).label for k in scan.keys if not clean_value(values.get(k, ""))]
    if missing:
        raise MoodleError("Faltan datos para el certificado: " + ", ".join(missing))
    warnings = list(scan.warnings)
    if not scan.keys:
        warnings.append("El certificado no tiene variables {{…}}: se usa tal como está en la plantilla.")
    warnings += _qr_warnings(manager, cmid, scan)

    # ─── Imágenes de firma ────────────────────────────────────────────────────
    if scan.images:
        elements = {e.id: e for e in manager.list_elements(tid)}
        for key, ids in scan.images.items():
            chosen = (images or {}).get(key)
            if not chosen:
                warnings.append(f"No eligió imagen para «{spec_for(key).label}»: se mantiene la de la plantilla.")
                continue
            source, remove_background = chosen
            for element_id in ids:
                element = elements.get(element_id)
                if not element:
                    continue
                form = manager.get_element_form(element, has_field="fileid")
                box = (_number(form.get("width")) or 50, _number(form.get("height")) or 20)
                try:
                    prepared = prepare_signature(source, key, box, remove_background)
                except SignatureError as e:
                    raise MoodleError(f"{spec_for(key).label}: {e}") from None
                manager.set_element_image(element, prepared.png, prepared.filename)
                log(f"  ✔ Firma colocada en «{element.name}» ({box[0]:g} × {box[1]:g} mm)")

    # ─── Reemplazo de variables ───────────────────────────────────────────────
    adjustables: list[Adjustable] = []
    for form in forms:
        if form.is_text and form.element.id in scan.by_element:
            new_text, _ = substitute(form.get("text"), values)
            form.set("text", new_text)
            manager.save_element_form(form)
            log(f"  ✔ Datos colocados en «{form.element.name}»")
            adjustables.append(Adjustable(form, plain_text(new_text), form.fontsize, form.fontsize))
        elif form.element.is_student_name and preview_name:
            adjustables.append(Adjustable(form, preview_name, form.fontsize, form.fontsize, student_name=True))

    # ─── Revisión del diseño y ajuste automático ──────────────────────────────
    _match_id_to_name(manager, tid, forms, log)
    expected_pages = manager.count_pages(tid)
    report = SetupReport(pdf=b"", pages=expected_pages, warnings=warnings)
    for round_number in range(1, MAX_ROUNDS + 1):
        log("Generando la vista previa y revisando el diseño…" if round_number == 1
            else f"Revisando de nuevo (intento {round_number})…")
        report.pdf = manager.preview_template(tid)
        issues, pages = layout.analyze(report.pdf, expected_pages)
        issues += _student_name_issues(pages, adjustables, preview_name, longest_name)
        if not issues:
            report.problems = []
            return report

        changes: dict[Adjustable, int] = {}
        wraps: dict[Adjustable, int] = {}
        unresolved: list[str] = []
        for issue in issues:
            targets = {a for line in issue.lines for a in adjustables if a.matches(line)}
            if not targets:
                unresolved.append(issue.message + " (es un texto fijo de la plantilla: corríjalo en Moodle)")
                continue
            for target in targets:
                raw = (math.floor(target.size * issue.scale) if issue.scale < 0.97
                       else target.size - 1)
                can_wrap = (issue.kind in ("fuera", "margen") and not target.student_name
                            and not target.form.width and bool(issue.lines))
                proposed = max(raw, target.min_size)
                if raw < target.min_size and can_wrap:
                    proposed = target.size   # reducir no alcanza: mejor pasar a varias líneas
                if proposed < target.size:
                    changes[target] = min(changes.get(target, target.size), proposed)
                elif can_wrap:
                    # Ya está en la letra mínima: permitir que el texto pase a varias líneas
                    page = pages[issue.lines[0].page]
                    wraps[target] = int(page.width / layout.MM * 0.85)
                else:
                    unresolved.append(f"{issue.message} Ya se redujo la letra al mínimo; acorte el texto.")
        report.problems = list(dict.fromkeys(unresolved))
        if not changes and not wraps:
            break
        for target in set(changes) | set(wraps):
            if target in changes:
                log(f"  ↘ Letra de «{target.form.element.name}»: {target.size} → {changes[target]} pt")
                target.size = changes[target]
                target.form.set("fontsize", target.size)
            if target in wraps:
                log(f"  ↵ «{target.form.element.name}» ahora ocupa varias líneas (ancho {wraps[target]} mm)")
                target.form.set("width", wraps[target])
                target.wrapped = True
                # Con varias líneas vuelve a caber la letra original; si ahora choca con
                # otro elemento, la siguiente vuelta la reducirá lo necesario.
                target.size = target.original
                target.form.set("fontsize", target.size)
            manager.save_element_form(target.form)
        _keep_baselines(manager, tid, [a for a in adjustables if a.size != a.original or a.base_posy is not None])
        _match_id_to_name(manager, tid, forms, log)
        report.adjustments = [
            f"Letra de «{a.form.element.name}» reducida de {a.original} a {a.size} pt"
            f"{' (para que quepan los nombres largos)' if a.student_name else ''}"
            for a in adjustables if a.size < a.original]
        report.adjustments += [f"«{a.form.element.name}» se ajustó a varias líneas para no salirse de la hoja"
                               for a in adjustables if a.wrapped]
    else:
        report.pdf = manager.preview_template(tid)
        issues, pages = layout.analyze(report.pdf, expected_pages)
        issues += _student_name_issues(pages, adjustables, preview_name, longest_name)
        report.problems = list(dict.fromkeys(i.message for i in issues))
    return report


def _keep_baselines(manager: CustomCertManager, tid: int, adjusted: list[Adjustable]) -> None:
    """
    Al reducir la letra de un texto de una línea, Moodle lo dibuja desde el mismo borde superior,
    así que «sube». Se baja lo necesario para que siga apoyado en la misma línea base (por ejemplo,
    el nombre del estudiante sobre su raya).
    """
    if not adjusted:
        return
    try:
        positions: dict[int, dict] = {}
        for page_id in manager.page_ids(tid):
            positions.update(manager.element_positions(page_id))
        updates = {}
        for a in adjusted:
            data = positions.get(a.form.element.id) or {}
            if data.get("posy") in (None, "") or data.get("posx") in (None, ""):
                continue
            if a.base_posy is None:
                a.base_posy = float(data["posy"])
            factor = 0.96 if is_serif(a.form.get("font", "helvetica")) else 0.985
            shift = 0 if a.wrapped else (a.original - a.size) * PT_MM * factor
            updates[a.form.element.id] = (float(data["posx"]), a.base_posy + shift)
        if updates:
            manager.set_positions(tid, updates)
    except MoodleError:
        pass   # sin acceso a las posiciones: el texto queda un poco más arriba, pero no se descuadra


ID_LABEL, ID_VALUE = "ci_etiqueta", "cedula"   # elementos «CI:» y cédula que pone el diseñador


def _match_id_to_name(manager: CustomCertManager, tid: int, forms: list[ElementForm],
                      log: Callable[[str], None]) -> None:
    """
    «CI: cédula» va con la misma letra y tamaño que el nombre del estudiante. Si el nombre se
    achicó (nombres largos), se achica también la cédula, centrada bajo el nombre y sobre la
    misma línea base.
    """
    name = next((f for f in forms if f.element.is_student_name), None)
    by_name = {f.element.name.lower(): f for f in forms}
    label, value = by_name.get(ID_LABEL), by_name.get(ID_VALUE)
    if not name or not label or not value:
        return
    size, font = name.fontsize, name.get("font") or "times"
    if all(f.fontsize == size and f.get("font") == font for f in (label, value)):
        return
    try:
        positions: dict[int, dict] = {}
        for page_id in manager.page_ids(tid):
            positions.update(manager.element_positions(page_id))
        name_pos, label_pos = positions.get(name.element.id), positions.get(label.element.id)
        old_size, old_font = label.fontsize, label.get("font") or font
        for f in (label, value):
            f.set("fontsize", size)
            f.set("font", font)
            manager.save_element_form(f)
        if not name_pos or not label_pos:
            return
        baseline = float(label_pos["posy"]) + old_size * PT_MM * (0.96 if is_serif(old_font) else 0.985)
        top = top_for_baseline(baseline, font, size)
        text = (label.get("text") or "CI:").strip() + " "
        label_w = text_width_mm(text, font, size)
        x0 = float(name_pos["posx"]) - (label_w + text_width_mm("0" * 10, font, size)) / 2
        manager.set_positions(tid, {label.element.id: (x0, top), value.element.id: (x0 + label_w, top)})
        log(f"  ↘ «CI: cédula» con el mismo tamaño que el nombre ({size} pt)")
    except MoodleError:
        pass


def signature_slots(manager: CustomCertManager, cmid: int):
    """Recuadros (mm) de los elementos de firma (firma_profesor, firma_representante…) del certificado."""
    import json
    from .esign import SignatureSlot

    tid = manager.get_activity_template_id(cmid)
    slots = {}
    for index, page_id in enumerate(manager.page_ids(tid)):
        for data in manager.element_positions(page_id).values():
            key = image_key(str(data.get("name", "")))
            if data.get("element") != "image" or not key or key in slots:
                continue
            try:
                size = json.loads(data.get("data") or "{}")
                slot = SignatureSlot(index, float(data["posx"]), float(data["posy"]),
                                     float(size.get("width") or 0), float(size.get("height") or 0))
            except (TypeError, ValueError, KeyError):
                continue
            if slot.width > 0 and slot.height > 0:
                slots[key] = slot
    return slots


def _number(text: str) -> float:
    try:
        return float(text or 0)
    except ValueError:
        return 0.0


def _qr_warnings(manager: CustomCertManager, cmid: int, scan: ScanResult) -> list[str]:
    if not scan.has_qr:
        return ["El certificado no tiene código QR de verificación (agréguelo con el diseñador o en Moodle)."]
    try:
        settings = manager.activity_settings(cmid)
    except MoodleError:
        return []
    if settings.get("verifyany") == "0":
        return ["El QR de cada certificado abre la página de verificación, pero la actividad no permite que "
                "cualquiera verifique: en Moodle active «Permitir a cualquiera verificar un certificado»."]
    return []


def _student_name_issues(pages, adjustables, preview_name, longest_name) -> list[layout.Issue]:
    """
    Comprueba que el nombre más largo del curso (o, si no se conoce, el de la vista previa) quepa
    en su renglón sin salirse de la hoja ni tocar los textos vecinos («A:», la cédula…).
    """
    target = next((a for a in adjustables if a.student_name), None)
    if not target or not preview_name:
        return []
    found = layout.find_segment(pages, preview_name)
    if not found:
        return []
    page, seg = found
    longest = longest_name or preview_name
    size = seg.line.size
    ratio = layout.text_width(longest, size) / max(layout.text_width(preview_name, size), 1)
    predicted = (seg.x1 - seg.x0) * max(ratio, 1.0)
    left, right = layout.row_bounds(page, seg)
    refpoint = target.form.get("refpoint", "1")
    if refpoint == "0":
        room = right - seg.x0
    elif refpoint == "2":
        room = seg.x1 - left
    else:
        room = 2 * min(seg.center_x - left, right - seg.center_x)
    if target.form.width:
        room = min(room, target.form.width * layout.MM)
    if predicted <= room:
        return []
    who = f"El nombre más largo del curso («{longest}»)" if longest_name else f"El nombre «{preview_name}»"
    return [layout.Issue("nombre", f"{who} no cabe en su renglón sin tocar los textos vecinos.",
                         [seg.line], max(room, 1) / predicted)]
