"""
Diseñador de plantillas: crea en Moodle una plantilla del sitio con todos los elementos
colocados con medidas exactas (mm) y alineados entre sí.

Disposición (A4 horizontal, 297 × 210 mm), inspirada en el certificado de Clave Empresarial:

    encabezado  ·  TÍTULO
    A:          Nombre del Estudiante
                 CI: 1712345675              (mismo tamaño que el nombre)
    párrafo con los datos del curso ({{curso}}, {{duracion}}, {{ciudad}}, {{fecha}}…)
    {{ciudad}}, {{fecha_emision}}
    párrafo justificado; QR en la esquina inferior izquierda si hay dos firmas
    [QR]     firma representante legal     firma instructor
    código   {{representante}}             {{profesor}}
             {{cargo_representante}}       {{cargo_profesor}}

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

# QR (x, y, lado) en mm: junto a una sola firma, o en la esquina inferior izquierda con dos
QR_BESIDE = (MARGIN_X, 144, 32)
QR_CORNER = (16, 160, 30)

ENFOQUE = "bajo el enfoque de educación continua."
_COURSE = '<b>"{{curso|mayus}}"</b> de {{duracion}} de duración'
DEFAULT_PARAGRAPH = ('Por haber aprobado el curso {{modalidad|minus}}: ' + _COURSE +
                     ', realizado en la ciudad de {{ciudad}} el {{fecha}}, ' + ENFOQUE)

# Párrafos de las plantillas por modalidad (sin huecos: cada frase depende solo de sus datos)
PARAGRAPHS = {
    "presencial_dia": 'Por haber aprobado el curso presencial: ' + _COURSE +
                      ', realizado en la ciudad de {{ciudad}} el {{fecha}}, ' + ENFOQUE,
    "presencial_rango": 'Por haber aprobado el curso presencial: ' + _COURSE +
                        ', realizado en la ciudad de {{ciudad}} {{fechas}}, ' + ENFOQUE,
    "virtual_dia": 'Por haber aprobado el curso virtual: ' + _COURSE + ', realizado el {{fecha}}, ' + ENFOQUE,
    "virtual_rango": 'Por haber aprobado el curso virtual: ' + _COURSE + ', realizado {{fechas}}, ' + ENFOQUE,
}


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
          name_font="timesi", name_size=26, name_color="#000000", id_font="timesi", id_size=26,
          body_font="helvetica", body_size=15, signer_font="helvetica", cargo_font="helveticab"),
    Style("elegante", "Elegante", "Serif con título y nombre en azul marino, todo centrado.",
          intro_font="freeserifi", intro_size=15, intro_color="#333333",
          title_font="freeserifb", title_size=30, title_color="#1F3A5F",
          name_font="freeserifbi", name_size=26, name_color="#1F3A5F", id_font="freeserifbi", id_size=26,
          body_font="freeserif", body_size=15, signer_font="freeserif", cargo_font="freeserifb", centered=True),
    Style("moderno", "Moderno", "Sans serif limpio, título rojo corporativo y nombre en negrita.",
          intro_font="freesans", intro_size=13, intro_color="#555555",
          title_font="freesansb", title_size=28, title_color="#B71C1C",
          name_font="freesansb", name_size=24, name_color="#212121", id_font="freesansb", id_size=24,
          body_font="freesans", body_size=14, signer_font="freesans", cargo_font="freesansb"),
    Style("formal", "Formal", "Times clásico en negro, centrado, ideal para diplomas.",
          intro_font="times", intro_size=15, title_font="timesb", title_size=30, title_color="#000000",
          name_font="timesbi", name_size=26, name_color="#000000", id_font="timesbi", id_size=26,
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
    include_id: bool = True           # «CI: cédula» debajo del nombre, del mismo tamaño
    include_instructor: bool = True
    include_representative: bool = True
    include_qr: bool = True
    include_code: bool = False        # dígitos bajo el QR: no se usan (el QR ya verifica)
    background: str = BACKGROUND_COURSE
    background_png: bytes | None = None
    background_name: str = ""


PRESETS: dict[str, tuple[str, dict]] = {
    # nombre del modelo: (nombre sugerido de la plantilla, opciones)
    "Presencial · un día": ("Certificado Presencial - Un día", {"paragraph": PARAGRAPHS["presencial_dia"]}),
    "Presencial · rango de fechas": ("Certificado Presencial - Rango de fechas",
                                     {"paragraph": PARAGRAPHS["presencial_rango"]}),
    "Virtual · un día": ("Certificado Virtual - Un día", {"paragraph": PARAGRAPHS["virtual_dia"]}),
    "Virtual · rango de fechas": ("Certificado Virtual - Rango de fechas",
                                  {"paragraph": PARAGRAPHS["virtual_rango"]}),
    "Curso corto presencial · solo representante legal": (
        "Certificado Curso corto Presencial - Representante legal",
        {"paragraph": PARAGRAPHS["presencial_dia"], "include_instructor": False}),
    "Curso corto virtual · solo representante legal": (
        "Certificado Curso corto Virtual - Representante legal",
        {"paragraph": PARAGRAPHS["virtual_dia"], "include_instructor": False}),
    "Curso virtual por rango de fechas · solo representante legal": (
        "Certificado Curso virtual por rango de fechas",
        {"paragraph": PARAGRAPHS["virtual_rango"], "include_instructor": False}),
}


def preset_options(preset: str, **overrides) -> DesignOptions:
    _, values = PRESETS[preset]
    return DesignOptions(**{**values, **overrides})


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


def _base14(font: str) -> str:
    family = next((f for f in ("helvetica", "freesans", "times", "freeserif", "courier", "freemono")
                   if font.startswith(f)), "helvetica")
    variant = font[len(family):]
    base = {"helvetica": "he", "freesans": "he", "times": "ti", "freeserif": "ti",
            "courier": "co", "freemono": "co"}[family]
    names = {"he": {"": "helv", "b": "hebo", "i": "heit", "bi": "hebi"},
             "ti": {"": "tiro", "b": "tibo", "i": "tiit", "bi": "tibi"},
             "co": {"": "cour", "b": "cobo", "i": "coit", "bi": "cobi"}}[base]
    return names.get(variant, names[""])


def text_width_mm(text: str, font: str, size_pt: float) -> float:
    try:
        import pymupdf
    except ImportError:  # pragma: no cover
        import fitz as pymupdf
    return pymupdf.get_text_length(text, fontname=_base14(font), fontsize=size_pt) * PT_MM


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

    # Renglón del nombre: «A:» + nombre centrado en el espacio que queda (sin línea debajo)
    name_base = 80
    row_start = MARGIN_X
    if opts.recipient_label.strip():
        specs.append(_text("destinatario", opts.recipient_label.strip(), bold_body, 18, style.text_color,
                           MARGIN_X, name_base, REF_LEFT))
        row_start = MARGIN_X + 10
    name_center = (row_start + PAGE_W - MARGIN_X) / 2
    specs.append(ElementSpec("nombre_estudiante", "studentname", {
        "name": "nombre_estudiante", "font": style.name_font, "fontsize": style.name_size,
        "colour": style.name_color, "width": 0, "refpoint": REF_CENTER, "alignment": "C"},
        name_center, top_for_baseline(name_base, style.name_font, style.name_size)))

    # «CI: 1712345675» centrado bajo el nombre, con la misma letra y tamaño. Son dos elementos
    # («CI:» y la cédula del perfil); se centran calculando el ancho de una cédula de 10 dígitos.
    if opts.include_id:
        id_base = name_base + style.name_size * PT_MM * 1.35
        label = "CI: "
        label_w = text_width_mm(label, style.name_font, style.name_size)
        total = label_w + text_width_mm("0" * 10, style.name_font, style.name_size)
        x0 = name_center - total / 2
        specs.append(_text("ci_etiqueta", label.strip(), style.name_font, style.name_size, style.name_color,
                           round(x0), id_base, REF_LEFT))
        specs.append(ElementSpec("cedula", "userfield", {
            "name": "cedula", "userfield": "idnumber", "font": style.name_font, "fontsize": style.name_size,
            "colour": style.name_color, "width": 0, "refpoint": REF_LEFT, "alignment": "L"},
            round(x0 + label_w), top_for_baseline(id_base, style.name_font, style.name_size)))

    # Párrafo del curso (ancho fijo: se reparte en líneas sin salirse de los márgenes).
    # Moodle solo ofrece alinear a la izquierda, al centro o a la derecha: el texto justificado se
    # pide con HTML, que el PDF respeta.
    body_width = PAGE_W - 2 * MARGIN_X
    paragraph_base = 104
    if style.centered:
        specs.append(_text("parrafo", opts.paragraph.strip(), style.body_font, style.body_size, style.text_color,
                           CENTER_X, paragraph_base, REF_CENTER, "C", body_width))
    else:
        specs.append(_text("parrafo", justified(opts.paragraph.strip()), style.body_font, style.body_size,
                           style.text_color, MARGIN_X, paragraph_base, REF_LEFT, "L", body_width))

    # Ciudad y fecha de emisión (mismo formato en todas las plantillas)
    if opts.place_date.strip():
        if style.centered:
            specs.append(_text("lugar_fecha", opts.place_date.strip(), style.body_font, style.body_size - 1,
                               style.text_color, CENTER_X, 135, REF_CENTER, "C"))
        else:
            specs.append(_text("lugar_fecha", opts.place_date.strip(), style.body_font, style.body_size - 1,
                               style.text_color, MARGIN_X, 135, REF_LEFT))

    # Firmas: representante legal a la izquierda e instructor a la derecha; con una sola, centrada
    signers = []
    if opts.include_representative:
        signers.append(("representante", "{{representante}}", "{{cargo_representante}}"))
    if opts.include_instructor:
        signers.append(("profesor", "{{profesor}}", "{{cargo_profesor}}"))
    centers = {0: [], 1: [CENTER_X], 2: [CENTER_X - 50, CENTER_X + 50]}[len(signers)]
    for (key, person, cargo), cx in zip(signers, centers):
        specs.append(ElementSpec(f"firma_{key}", "image", {
            "name": f"firma_{key}", "fileid": 0, "width": 50, "height": 20, "alphachannel": 1},
            cx - 25, 141))
        specs.append(_text(f"linea_{key}", rule(64), "times", 12, style.rule_color, cx, 163, REF_CENTER, "C"))
        specs.append(_text(f"nombre_{key}", person, style.signer_font, 13, style.text_color, cx, 169.5,
                           REF_CENTER, "C"))
        specs.append(_text(f"cargo_{key}", cargo, style.cargo_font, 12, style.text_color, cx, 175.5,
                           REF_CENTER, "C"))

    # QR de verificación (único por certificado) y su código. Con dos firmas se lleva a la esquina
    # inferior izquierda para que no quede pegado a la firma del representante legal.
    if opts.include_qr:
        qr_x, qr_y, qr_size = (QR_CORNER if len(signers) > 1 else QR_BESIDE)
        specs.append(ElementSpec("qr_verificacion", "qrcode", {"name": "qr_verificacion", "width": qr_size,
                                                               "height": qr_size}, qr_x, qr_y))
        if opts.include_code:
            specs.append(ElementSpec("codigo", "code", {
                "name": "codigo", "font": "helvetica", "fontsize": 8, "colour": "#555555", "width": 0,
                "refpoint": REF_CENTER, "alignment": "C"}, qr_x + qr_size / 2,
                top_for_baseline(qr_y + qr_size + 5, "helvetica", 8)))
    return specs


def justified(text: str) -> str:
    """Párrafo justificado (si ya trae su propio bloque HTML, se deja como está)."""
    if text.lstrip().lower().startswith(("<p", "<div")):
        return text
    return f'<p style="text-align: justify;">{text}</p>'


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
