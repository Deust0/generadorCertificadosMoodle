"""
Diseñador de plantillas: crea en Moodle una plantilla del sitio con todos los elementos
colocados con medidas exactas (mm) y alineados entre sí.

Disposición (A4 horizontal, 297 × 210 mm), inspirada en el certificado de Clave Empresarial:

    encabezado  ·  TÍTULO
    A: ________ Nombre del estudiante ________ cédula
    párrafo con los datos del curso ({{curso}}, {{duracion}}, {{ciudad}}, {{fecha}}…)
    {{ciudad}}, {{fecha_emision}}
    [QR]        firma instructor        firma representante legal
    código      {{profesor}}            {{representante}}
                {{cargo_profesor}}      {{cargo_representante}}

Los textos se ubican por su línea base, así que quedan alineados aunque tengan
distinto tamaño de letra, y nada queda pegado a los bordes de impresión.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..moodle import CustomCertManager, MoodleError, Template
from . import layout
from .variables import find_placeholders

PAGE_W, PAGE_H = 297, 210
MARGIN_X = 30
CENTER_X = PAGE_W / 2
PT_MM = 25.4 / 72

REF_LEFT, REF_CENTER, REF_RIGHT = 0, 1, 2

DEFAULT_PARAGRAPH = ('Por haber aprobado el curso {{modalidad|minus}}: <b>"{{curso|mayus}}"</b> de {{duracion}} '
                     'de duración, realizado en la ciudad de {{ciudad}} el {{fecha}}, bajo el enfoque de '
                     'capacitación continua.')


@dataclass(frozen=True)
class Style:
    key: str
    name: str
    description: str
    intro_font: str
    title_font: str
    title_size: int
    title_color: str
    name_font: str
    name_size: int
    name_color: str
    id_font: str
    id_size: int
    body_font: str
    body_size: int
    signer_font: str
    cargo_font: str
    centered: bool = False
    intro_size: int = 14
    intro_color: str = "#000000"
    text_color: str = "#000000"
    rule_color: str = "#070019"


STYLES: dict[str, Style] = {s.key: s for s in (
    Style("clasico", "Clásico", "Como su certificado actual: Helvetica, título gris y nombre en cursiva.",
          intro_font="helvetica", title_font="helveticab", title_size=26, title_color="#A9A9A9",
          name_font="timesi", name_size=30, name_color="#000000", id_font="timesi", id_size=22,
          body_font="helvetica", body_size=15, signer_font="helvetica", cargo_font="helveticab"),
    Style("elegante", "Elegante", "Serif con título y nombre en azul marino, todo centrado.",
          intro_font="freeserifi", intro_size=15, intro_color="#333333",
          title_font="freeserifb", title_size=30, title_color="#1F3A5F",
          name_font="freeserifbi", name_size=32, name_color="#1F3A5F", id_font="freeserifi", id_size=20,
          body_font="freeserif", body_size=15, signer_font="freeserif", cargo_font="freeserifb", centered=True),
    Style("moderno", "Moderno", "Sans serif limpio, título rojo corporativo y nombre en negrita.",
          intro_font="freesans", intro_size=13, intro_color="#555555",
          title_font="freesansb", title_size=28, title_color="#B71C1C",
          name_font="freesansb", name_size=28, name_color="#212121", id_font="freesans", id_size=18,
          body_font="freesans", body_size=14, signer_font="freesans", cargo_font="freesansb"),
    Style("formal", "Formal", "Times clásico en negro, centrado, ideal para diplomas.",
          intro_font="times", intro_size=15, title_font="timesb", title_size=30, title_color="#000000",
          name_font="timesbi", name_size=30, name_color="#000000", id_font="times", id_size=20,
          body_font="times", body_size=15, signer_font="times", cargo_font="timesb", centered=True),
)}

TITLE_COLORS = {
    "Del estilo": "",
    "Gris": "#8C8C8C",
    "Azul marino": "#1F3A5F",
    "Rojo": "#B71C1C",
    "Dorado": "#9C7A1E",
    "Verde": "#1B5E20",
    "Negro": "#000000",
}

BACKGROUND_COURSE = "course"    # el fondo del certificado del curso actual
BACKGROUND_FILE = "file"        # una imagen elegida en el equipo
BACKGROUND_NONE = "none"


@dataclass
class DesignOptions:
    style: str = "clasico"
    title_color: str = ""
    intro: str = "Otorga el presente:"
    title: str = "CERTIFICADO DE CAPACITACIÓN"
    recipient_label: str = "A:"
    paragraph: str = DEFAULT_PARAGRAPH
    place_date: str = "{{ciudad}}, {{fecha_emision}}"
    include_id: bool = True
    include_instructor: bool = True
    include_representative: bool = True
    include_qr: bool = True
    include_code: bool = True
    background: str = BACKGROUND_COURSE
    background_png: bytes | None = None
    background_name: str = ""


@dataclass
class ElementSpec:
    name: str
    kind: str
    values: dict
    x: float
    y: float


@dataclass
class DesignResult:
    template: Template
    pdf: bytes = b""
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ─── Geometría ────────────────────────────────────────────────────────────────
def is_serif(font: str) -> bool:
    return font.startswith(("times", "freeserif", "courier", "freemono"))


def top_for_baseline(baseline_mm: float, font: str, size_pt: float) -> float:
    """posy (borde superior) para que la línea base del texto quede en `baseline_mm`.
    Medido en el sitio: la línea base cae a 0,96 (serif) – 0,985 (sans) del tamaño."""
    factor = 0.96 if is_serif(font) else 0.985
    return baseline_mm - size_pt * PT_MM * factor


def rule(width_mm: float, size_pt: int = 12) -> str:
    """Línea de guiones bajos de `width_mm` en Times (cada «_» mide medio cuadratín)."""
    return "_" * max(4, int(width_mm / (0.5 * size_pt * PT_MM)))


def _text(name, text, font, size, colour, x, baseline, ref, align="L", width=0) -> ElementSpec:
    return ElementSpec(name, "text", {"name": name, "text": text, "font": font, "fontsize": size,
                                      "colour": colour, "width": width, "refpoint": ref, "alignment": align},
                       x, top_for_baseline(baseline, font, size))


def plan_layout(opts: DesignOptions) -> list[ElementSpec]:
    style = STYLES.get(opts.style, STYLES["clasico"])
    title_color = opts.title_color or style.title_color
    bold_body = _bold(style.body_font)
    specs: list[ElementSpec] = []

    # Encabezado y título
    if opts.intro.strip():
        specs.append(_text("encabezado", opts.intro.strip(), style.intro_font, style.intro_size, style.intro_color,
                           CENTER_X, 44, REF_CENTER, "C"))
    specs.append(_text("titulo", opts.title.strip() or "CERTIFICADO", style.title_font, style.title_size,
                       title_color, CENTER_X, 61, REF_CENTER, "C"))

    # Renglón del nombre: «A:» + línea + nombre + cédula, todo sobre la misma línea base
    name_base = 87
    rule_start = MARGIN_X
    if opts.recipient_label.strip():
        specs.append(_text("destinatario", opts.recipient_label.strip(), bold_body, 18, style.text_color,
                           MARGIN_X, name_base, REF_LEFT))
        rule_start = MARGIN_X + 10
    rule_end = PAGE_W - MARGIN_X
    specs.append(_text("linea_nombre", rule(rule_end - rule_start), "times", 12, style.rule_color,
                       rule_start, name_base + 2.5, REF_LEFT))
    name_right = rule_end - (48 if opts.include_id else 0)
    name_center = (rule_start + name_right) / 2 if not style.centered or opts.include_id else CENTER_X
    specs.append(ElementSpec("nombre_estudiante", "studentname", {
        "name": "nombre_estudiante", "font": style.name_font, "fontsize": style.name_size,
        "colour": style.name_color, "width": 0, "refpoint": REF_CENTER, "alignment": "C"},
        name_center, top_for_baseline(name_base, style.name_font, style.name_size)))
    if opts.include_id:
        specs.append(ElementSpec("cedula", "userfield", {
            "name": "cedula", "userfield": "idnumber", "font": style.id_font, "fontsize": style.id_size,
            "colour": style.name_color, "width": 0, "refpoint": REF_RIGHT, "alignment": "R"},
            rule_end, top_for_baseline(name_base, style.id_font, style.id_size)))

    # Párrafo del curso (ancho fijo: se reparte en líneas sin salirse de los márgenes)
    body_width = PAGE_W - 2 * MARGIN_X
    if style.centered:
        specs.append(_text("parrafo", opts.paragraph.strip(), style.body_font, style.body_size, style.text_color,
                           CENTER_X, 106, REF_CENTER, "C", body_width))
    else:
        specs.append(_text("parrafo", opts.paragraph.strip(), style.body_font, style.body_size, style.text_color,
                           MARGIN_X, 106, REF_LEFT, "L", body_width))

    if opts.place_date.strip():
        if style.centered:
            specs.append(_text("lugar_fecha", opts.place_date.strip(), style.body_font, style.body_size - 1,
                               style.text_color, CENTER_X, 138, REF_CENTER, "C"))
        else:
            specs.append(_text("lugar_fecha", opts.place_date.strip(), style.body_font, style.body_size - 1,
                               style.text_color, MARGIN_X, 138, REF_LEFT))

    # Firmas: bloques simétricos respecto al centro de la hoja
    signers = []
    if opts.include_instructor:
        signers.append(("profesor", "{{profesor}}", "{{cargo_profesor}}"))
    if opts.include_representative:
        signers.append(("representante", "{{representante}}", "{{cargo_representante}}"))
    centers = {0: [], 1: [CENTER_X], 2: [CENTER_X - 50, CENTER_X + 50]}[len(signers)]
    for (key, person, cargo), cx in zip(signers, centers):
        specs.append(ElementSpec(f"firma_{key}", "image", {
            "name": f"firma_{key}", "fileid": 0, "width": 50, "height": 20, "alphachannel": 1},
            cx - 25, 145))
        specs.append(_text(f"linea_{key}", rule(64), "times", 12, style.rule_color, cx, 167, REF_CENTER, "C"))
        specs.append(_text(f"nombre_{key}", person, style.signer_font, 13, style.text_color, cx, 173.5,
                           REF_CENTER, "C"))
        specs.append(_text(f"cargo_{key}", cargo, style.cargo_font, 12, style.text_color, cx, 179.5,
                           REF_CENTER, "C"))

    # QR de verificación (único por certificado) y su código
    if opts.include_qr:
        specs.append(ElementSpec("qr_verificacion", "qrcode", {"name": "qr_verificacion", "width": 32,
                                                               "height": 32}, MARGIN_X, 148))
        if opts.include_code:
            specs.append(ElementSpec("codigo", "code", {
                "name": "codigo", "font": "helvetica", "fontsize": 8, "colour": "#555555", "width": 0,
                "refpoint": REF_CENTER, "alignment": "C"}, MARGIN_X + 16, top_for_baseline(185, "helvetica", 8)))
    return specs


def _bold(font: str) -> str:
    for family in ("helvetica", "times", "freesans", "freeserif", "courier", "freemono"):
        if font.startswith(family):
            return family + "b"
    return font


def check_options(opts: DesignOptions) -> list[str]:
    """Errores que impiden crear la plantilla (y que se muestran antes de tocar Moodle)."""
    errors = []
    if not opts.title.strip():
        errors.append("Escriba el título del certificado.")
    if not opts.paragraph.strip():
        errors.append("Escriba el párrafo del certificado.")
    if opts.background == BACKGROUND_FILE and not opts.background_png:
        errors.append("Elija la imagen de fondo.")
    for label, text in (("Encabezado", opts.intro), ("Título", opts.title), ("Párrafo", opts.paragraph),
                        ("Lugar y fecha", opts.place_date)):
        _, warnings = find_placeholders(text)
        errors += [f"{label}: {w}" for w in warnings]
        if text.count("<b>") != text.count("</b>"):
            errors.append(f"{label}: falta cerrar la negrita (<b> … </b>).")
    return errors


# ─── Creación en Moodle ───────────────────────────────────────────────────────
def build_template(manager: CustomCertManager, opts: DesignOptions, log: Callable[[str], None], *,
                   name: str = "", source_tid: int | None = None,
                   target: Template | None = None) -> DesignResult:
    """
    - `target`: rediseña esa plantilla (se borran sus elementos; se conserva su fondo si se elige).
    - si no, crea la plantilla `name`; con fondo «course», copia el fondo de `source_tid`
      (una plantilla del sitio o el certificado de un curso).
    """
    errors = check_options(opts)
    if errors:
        raise MoodleError("Revise el diseño:\n• " + "\n• ".join(errors))
    if target:
        log(f"Rediseñando la plantilla «{target.name}»…")
        template = target
    elif opts.background == BACKGROUND_COURSE and source_tid:
        log("Creando la plantilla con el fondo elegido…")
        template = manager.create_site_template_from(name, source_tid)
    else:
        log("Creando la plantilla (A4 horizontal)…")
        template = manager.create_site_template(name)
    result = DesignResult(template)
    tid = template.id

    pages = manager.page_ids(tid)
    if not pages:
        raise MoodleError("La plantilla nueva no tiene páginas.")
    page_id = pages[0]
    if len(pages) > 1:
        result.warnings.append("La plantilla copiada tenía varias páginas: el diseño se colocó en la primera.")

    keep_background = opts.background == BACKGROUND_COURSE and bool(source_tid or target)
    kept = False
    for element in manager.list_elements(tid):
        if keep_background and not kept and element.kind.lower() == "bgimage":
            kept = True
            continue
        manager.delete_element(tid, element.id)
    if keep_background and not kept:
        result.warnings.append("La plantilla de origen no tenía imagen de fondo.")

    if opts.background == BACKGROUND_FILE and opts.background_png:
        log("Subiendo la imagen de fondo…")
        manager.add_element(tid, page_id, "bgimage", {"name": "fondo"})
        element = next(e for e in manager.list_elements(tid) if e.kind.lower() == "bgimage")
        manager.set_element_image(element, opts.background_png, opts.background_name or "fondo.png")

    specs = plan_layout(opts)
    for spec in specs:
        log(f"  + {spec.name}")
        try:
            manager.add_element(tid, page_id, spec.kind, spec.values)
        except MoodleError as e:
            if spec.kind == "code":
                result.warnings.append(f"No se pudo agregar el código de verificación: {e}")
                continue
            raise

    log("Colocando los elementos en su posición…")
    by_name = {e.name: e for e in manager.list_elements(tid)}
    positions = {by_name[s.name].id: (s.x, s.y) for s in specs if s.name in by_name}
    missing = [s.name for s in specs if s.name not in by_name and s.kind != "code"]
    if missing:
        raise MoodleError("Moodle no guardó estos elementos: " + ", ".join(missing))
    manager.set_positions(tid, positions)

    log("Generando la vista previa…")
    result.pdf = manager.preview_template(tid)
    issues, _ = layout.analyze(result.pdf, 1)
    result.problems = [i.message for i in issues if i.kind != "margen"]
    return result
