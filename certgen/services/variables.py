"""
Variables de los textos del certificado.

En la plantilla (elemento «Texto» de customcert) se escriben marcadores como:

    Otorgado en {{ciudad}}, el {{fecha}}, por {{institucion}}.
    Curso de {{duracion}} en modalidad {{modalidad|minus}}, dictado por {{profesor|mayus}}.

La app detecta los marcadores, pide sus valores en la interfaz y los reemplaza al
aplicar la plantilla al curso. Los nombres no distinguen mayúsculas ni tildes, y
aceptan sinónimos (p. ej. {{docente}} = {{profesor}}). Cualquier otro nombre
({{horario}}, {{lugar}}…) aparece en la interfaz como campo de texto libre.

Filtros opcionales tras «|»: mayus, minus, titulo, oracion.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

KIND_TEXT = "text"
KIND_DATE = "date"
KIND_DURATION = "duration"
KIND_CHOICE = "choice"
KIND_IMAGE = "image"      # imagen de firma (elemento «Imagen» llamado firma_…)
KIND_DATE_RANGE = "daterange"   # desde – hasta: «del 11 al 15 de julio de 2026»


@dataclass(frozen=True)
class VarSpec:
    key: str
    label: str
    kind: str = KIND_TEXT
    hint: str = ""
    choices: tuple[str, ...] = ()
    max_length: int = 150
    default: str = ""


STANDARD: dict[str, VarSpec] = {s.key: s for s in (
    VarSpec("curso", "Nombre del curso", hint="Se propone el nombre del curso en Moodle", max_length=250),
    VarSpec("ciudad", "Ciudad", hint="Ej.: Quito"),
    VarSpec("fecha", "Fecha del curso", KIND_DATE),
    VarSpec("fechas", "Fechas del curso (desde – hasta)", KIND_DATE_RANGE),
    VarSpec("fecha_emision", "Fecha de emisión", KIND_DATE),
    VarSpec("institucion", "Institución", hint="Ej.: Clave Empresarial", max_length=200),
    VarSpec("duracion", "Duración", KIND_DURATION),
    VarSpec("modalidad", "Modalidad", KIND_CHOICE, choices=("Presencial", "Virtual", "Híbrida")),
    VarSpec("profesor", "Profesor / instructor", hint="Ej.: Ing. María Pérez", max_length=120),
    VarSpec("cargo_profesor", "Cargo del instructor", max_length=80, default="Instructor"),
    VarSpec("representante", "Representante legal", hint="Ej.: Raúl Flores Vega", max_length=120),
    VarSpec("cargo_representante", "Cargo del representante", max_length=80, default="Representante Legal"),
    VarSpec("firma_profesor", "Firma del instructor", KIND_IMAGE),
    VarSpec("firma_representante", "Firma del representante legal", KIND_IMAGE),
)}

ALIASES = {
    "city": "ciudad", "lugar_emision": "ciudad",
    "date": "fecha", "fecha_curso": "fecha", "fecha_del_curso": "fecha",
    "rango_fechas": "fechas", "rango_de_fechas": "fechas", "periodo": "fechas", "fechas_curso": "fechas",
    "fecha_de_emision": "fecha_emision", "emision": "fecha_emision", "fecha_certificado": "fecha_emision",
    "course": "curso", "coursename": "curso", "nombre_curso": "curso", "nombre_del_curso": "curso",
    "institution": "institucion", "empresa": "institucion", "organizacion": "institucion",
    "duration": "duracion", "horas": "duracion", "carga_horaria": "duracion",
    "teacher": "profesor", "teachername": "profesor", "teacher_name": "profesor",
    "docente": "profesor", "instructor": "profesor", "facilitador": "profesor", "tutor": "profesor",
    "cargo_instructor": "cargo_profesor", "cargo_docente": "cargo_profesor",
    "representante_legal": "representante", "gerente": "representante",
    "cargo_representante_legal": "cargo_representante", "cargo_gerente": "cargo_representante",
    "firma_instructor": "firma_profesor", "firma_docente": "firma_profesor", "firma_teacher": "firma_profesor",
    "firma_representante_legal": "firma_representante", "firma_gerente": "firma_representante",
    "modality": "modalidad", "modo": "modalidad",
}

FILTERS = {
    "mayus": str.upper, "mayusculas": str.upper, "upper": str.upper,
    "minus": str.lower, "minusculas": str.lower, "lower": str.lower,
    "titulo": str.title, "title": str.title,
    "oracion": lambda s: s[:1].upper() + s[1:].lower(),
}

MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")
DATE_FORMATS = {
    "4 de noviembre de 2026": lambda d: f"{d.day} de {MONTHS[d.month - 1]} de {d.year}",
    "04 de noviembre de 2026": lambda d: f"{d.day:02d} de {MONTHS[d.month - 1]} de {d.year}",
    "04/11/2026": lambda d: f"{d.day:02d}/{d.month:02d}/{d.year}",
    "noviembre de 2026": lambda d: f"{MONTHS[d.month - 1]} de {d.year}",
    "2026-11-04": lambda d: d.isoformat(),
}
DURATION_UNITS = ("horas", "días", "semanas", "meses")

PLACEHOLDER_RE = re.compile(r"\{\{\s*([^{}|]+?)\s*(?:\|\s*([^{}]*?)\s*)?\}\}")
# Marcadores mal escritos: {ciudad}, {{ciudad}, {ciudad}}, {{ ciudad }}} …
SUSPICIOUS_RE = re.compile(r"(?<!\{)\{(?!\{)\s*[A-Za-zÁÉÍÓÚáéíóúÑñ_ ]{2,30}\s*\}(?!\})|\{\{[^{}]*$|^[^{}]*\}\}")


def normalize_key(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return ALIASES.get(text, text)


def spec_for(key: str) -> VarSpec:
    if key in STANDARD:
        return STANDARD[key]
    if key.startswith("firma"):
        return VarSpec(key, key.replace("_", " ").capitalize(), KIND_IMAGE)
    if key.startswith("fecha"):
        return VarSpec(key, key.replace("_", " ").capitalize(), KIND_DATE)
    return VarSpec(key, key.replace("_", " ").capitalize())


@dataclass
class Placeholder:
    raw: str
    key: str
    filter: str = ""


@dataclass
class ScanResult:
    """Variables encontradas en los textos de una plantilla."""
    keys: list[str] = field(default_factory=list)                 # en orden de aparición
    by_element: dict[int, list[Placeholder]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    images: dict[str, list[int]] = field(default_factory=dict)   # firma_… → ids de elementos «Imagen»
    has_qr: bool = False

    @property
    def specs(self) -> list[VarSpec]:
        # Primero las variables conocidas en un orden lógico (curso, ciudad, fechas…), luego las propias
        order = list(STANDARD)
        keys = self.keys + [k for k in self.images if k not in self.keys]
        ranked = sorted(keys, key=lambda k: (order.index(k) if k in order else len(order), keys.index(k)))
        return [spec_for(k) for k in ranked]


def image_key(element_name: str) -> str | None:
    """Clave de firma si el nombre del elemento «Imagen» es firma_… (firma_profesor, firma_representante)."""
    key = normalize_key(element_name)
    return key if key.startswith("firma") else None


def find_placeholders(text: str) -> tuple[list[Placeholder], list[str]]:
    found, warnings = [], []
    for match in PLACEHOLDER_RE.finditer(text):
        key = normalize_key(match.group(1))
        filt = normalize_key(match.group(2) or "")
        if not key:
            warnings.append(f"Marcador vacío: {match.group(0)}")
            continue
        if filt and filt not in FILTERS:
            warnings.append(f"Filtro desconocido «{match.group(2)}» en {match.group(0)} (se ignorará). "
                            f"Use: mayus, minus, titulo, oracion.")
            filt = ""
        found.append(Placeholder(match.group(0), key, filt))
    leftover = PLACEHOLDER_RE.sub("", text)
    plain = re.sub(r"<[^>]+>", "", leftover)
    for line in plain.splitlines():
        for bad in SUSPICIOUS_RE.finditer(line):
            warnings.append(f"Posible variable mal escrita: «{bad.group(0).strip()}». Use {{{{nombre}}}}.")
    if "{{" in plain and not found:
        warnings.append("Hay «{{» que no forman una variable válida (¿hay formato HTML dentro del marcador?).")
    return found, warnings


def scan_texts(texts: dict[int, str]) -> ScanResult:
    result = ScanResult()
    for element_id, text in texts.items():
        found, warnings = find_placeholders(text)
        if found:
            result.by_element[element_id] = found
        result.warnings += warnings
        for p in found:
            if p.key not in result.keys:
                result.keys.append(p.key)
    return result


# ─── Valores ──────────────────────────────────────────────────────────────────
INVALID_CHARS_RE = re.compile(r"[{}<>\x00-\x08\x0b-\x1f\x7f]")


def clean_value(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def validate_value(spec: VarSpec, value: str) -> str | None:
    """Mensaje de error, o None si el valor es válido."""
    value = clean_value(value)
    if not value:
        return f"«{spec.label}» es obligatorio."
    if len(value) > spec.max_length:
        return f"«{spec.label}» es demasiado largo ({len(value)} de {spec.max_length} caracteres)."
    if INVALID_CHARS_RE.search(value):
        return f"«{spec.label}» contiene caracteres no permitidos ({{ }} < >)."
    if any(ord(c) > 0xFFFF for c in value):
        return f"«{spec.label}» contiene emojis u otros símbolos que el PDF no puede mostrar."
    return None


def format_date(d: date, fmt: str) -> str:
    return DATE_FORMATS.get(fmt, DATE_FORMATS["4 de noviembre de 2026"])(d)


def format_date_range(start: date, end: date) -> str:
    """
    Rango de fechas redactado sin repetir mes ni año:
    el 11 de julio de 2026 · del 11 al 15 de julio de 2026 · del 28 de julio al 2 de agosto de 2026 ·
    del 28 de diciembre de 2026 al 2 de enero de 2027.
    """
    if end < start:
        raise ValueError("La fecha final es anterior a la fecha inicial.")
    month = lambda d: MONTHS[d.month - 1]
    if start == end:
        return f"el {start.day} de {month(start)} de {start.year}"
    if (start.year, start.month) == (end.year, end.month):
        return f"del {start.day} al {end.day} de {month(end)} de {end.year}"
    if start.year == end.year:
        return f"del {start.day} de {month(start)} al {end.day} de {month(end)} de {end.year}"
    return f"del {start.day} de {month(start)} de {start.year} al {end.day} de {month(end)} de {end.year}"


def format_duration(amount: str, unit: str) -> str:
    """Normaliza «40» + «horas» → «40 horas»; «1» + «horas» → «1 hora»."""
    amount = clean_value(amount).replace(",", ".")
    try:
        number = float(amount)
    except ValueError:
        raise ValueError("La duración debe ser un número (por ejemplo 40).") from None
    if number <= 0:
        raise ValueError("La duración debe ser mayor que cero.")
    text = str(int(number)) if number.is_integer() else f"{number:g}".replace(".", ",")
    if number == 1:
        unit = {"horas": "hora", "días": "día", "semanas": "semana", "meses": "mes"}.get(unit, unit)
    return f"{text} {unit}"


def substitute(text: str, values: dict[str, str]) -> tuple[str, set[str]]:
    """Reemplaza los marcadores. Devuelve (texto, claves sin valor)."""
    missing: set[str] = set()

    def repl(match: re.Match) -> str:
        key = normalize_key(match.group(1))
        filt = normalize_key(match.group(2) or "")
        value = clean_value(values.get(key, ""))
        if not value:
            missing.add(key)
            return match.group(0)
        if filt in FILTERS:
            value = FILTERS[filt](value)
        # El texto del elemento se interpreta como HTML: escapar el valor
        return html.escape(value, quote=False)

    return PLACEHOLDER_RE.sub(repl, text), missing


def plain_text(html_text: str) -> str:
    """Texto visible de un fragmento HTML (para comparar con el PDF)."""
    text = re.sub(r"<br\s*/?>|</p>|</div>", " ", html_text, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\s+", " ", text).strip()
