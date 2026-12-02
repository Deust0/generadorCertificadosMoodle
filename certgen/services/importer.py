"""
Lectura de listados de participantes desde Excel (.xlsx), CSV o TXT.

Columnas reconocidas (sin importar mayúsculas ni tildes):
  cedula | nombres | apellidos | nombre_completo | email | password

También acepta el formato del script original, sin encabezado:
  cedula,Nombre Completo
"""

from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from .names import proper_name

ALIASES = {
    "cedula": {"cedula", "ci", "identificacion", "documento", "username", "usuario", "dni", "id"},
    "nombres": {"nombres", "nombre", "firstname", "primer nombre"},
    "apellidos": {"apellidos", "apellido", "lastname"},
    "nombre_completo": {"nombre completo", "nombrecompleto", "fullname", "nombres y apellidos",
                        "apellidos y nombres", "participante", "estudiante"},
    "email": {"email", "correo", "correo electronico", "e-mail", "mail"},
    "password": {"password", "contrasena", "clave"},
}

ORDER_NOMBRES_APELLIDOS = "nombres_apellidos"
ORDER_APELLIDOS_NOMBRES = "apellidos_nombres"

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class Participant:
    row: int
    cedula: str
    nombres: str
    apellidos: str
    email: str = ""
    password: str = ""
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def fullname(self) -> str:
        return f"{self.nombres} {self.apellidos}".strip()

    @property
    def ok(self) -> bool:
        return not self.errors


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"[\s_]+", " ", text.strip().lower())


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def clean_cedula(value) -> str:
    text = _cell(value).replace("-", "").replace(" ", "")
    # Excel suele perder el cero inicial (provincias 01-09)
    if text.isdigit() and len(text) == 9:
        text = "0" + text
    return text.lower()


def valid_ecuadorian_id(cedula: str) -> bool:
    """Validación del dígito verificador de la cédula ecuatoriana (módulo 10)."""
    if not (cedula.isdigit() and len(cedula) in (10, 13)):
        return False
    province, third = int(cedula[:2]), int(cedula[2])
    if not (1 <= province <= 24 or province == 30) or third > 5:
        return False
    total = 0
    for i, digit in enumerate(cedula[:9]):
        n = int(digit) * (2 if i % 2 == 0 else 1)
        total += n - 9 if n > 9 else n
    return (10 - total % 10) % 10 == int(cedula[9])


def split_fullname(fullname: str, order: str) -> tuple[str, str]:
    """Separa un nombre completo en (nombres, apellidos)."""
    words = fullname.split()
    if len(words) <= 1:
        return fullname, ""
    # Se asumen dos apellidos (uso habitual en Ecuador), salvo con solo dos palabras
    n_last = 1 if len(words) == 2 else 2
    if order == ORDER_APELLIDOS_NOMBRES:
        return " ".join(words[n_last:]), " ".join(words[:n_last])
    return " ".join(words[:-n_last]), " ".join(words[-n_last:])


def _read_rows(path: Path) -> list[list[str]]:
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        rows = [[_cell(v) for v in row] for row in ws.iter_rows(values_only=True)]
        wb.close()
        return rows
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    lines = [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines[:20]), delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","
    rows = list(csv.reader(lines, delimiter=delimiter))
    # Formato original "cedula,Nombre Completo": unir comas sobrantes del nombre
    return [[c.strip() for c in row] for row in rows]


def read_participants(path: str | Path, name_order: str = ORDER_NOMBRES_APELLIDOS) -> list[Participant]:
    path = Path(path)
    rows = [r for r in _read_rows(path) if any(c for c in r)]
    if not rows:
        return []

    header = [_normalize(c) for c in rows[0]]
    columns: dict[str, int] = {}
    for idx, name in enumerate(header):
        for key, aliases in ALIASES.items():
            if name in aliases and key not in columns:
                columns[key] = idx

    if "cedula" in columns:
        data, first_row = rows[1:], 2
    else:
        # Sin encabezado: formato del script original (cedula, nombre completo)
        columns = {"cedula": 0, "nombre_completo": 1}
        data, first_row = rows, 1

    def get(row: list[str], key: str) -> str:
        idx = columns.get(key)
        if idx is None or idx >= len(row):
            return ""
        if key == "nombre_completo" and "cedula" in columns and len(columns) == 2:
            return ",".join(row[idx:]).strip()  # el nombre podía contener comas
        return row[idx].strip()

    participants: list[Participant] = []
    seen: dict[str, int] = {}
    for offset, row in enumerate(data):
        p = Participant(row=first_row + offset, cedula=clean_cedula(get(row, "cedula")),
                        nombres=get(row, "nombres"), apellidos=get(row, "apellidos"),
                        email=get(row, "email").lower(), password=get(row, "password"))
        if not p.nombres and not p.apellidos and get(row, "nombre_completo"):
            p.nombres, p.apellidos = split_fullname(get(row, "nombre_completo"), name_order)
        p.nombres, p.apellidos = proper_name(p.nombres), proper_name(p.apellidos, surname=True)

        if not p.cedula:
            p.errors.append("Falta la cédula")
        elif not re.fullmatch(r"[a-z0-9._@-]+", p.cedula):
            p.errors.append("Cédula con caracteres no válidos")
        elif not valid_ecuadorian_id(p.cedula):
            p.warnings.append("Cédula no válida en Ecuador (se usará igual)")
        if not p.nombres:
            p.errors.append("Faltan los nombres")
        if not p.apellidos:
            p.warnings.append("Sin apellidos")
        if p.email and not EMAIL_RE.match(p.email):
            p.warnings.append("Correo no válido (se usará uno genérico)")
            p.email = ""
        if p.cedula in seen:
            p.errors.append(f"Duplicada (fila {seen[p.cedula]})")
        else:
            seen[p.cedula] = p.row
        participants.append(p)
    return participants


def write_template(path: str | Path) -> None:
    """Crea un Excel de ejemplo con las columnas esperadas."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Participantes"
    headers = ["cedula", "nombres", "apellidos", "email", "password"]
    ws.append(headers)
    ws.append(["1712345678", "Juan Carlos", "Pérez López", "juan.perez@correo.com", ""])
    ws.append(["0912345678", "María José", "Andrade Ruiz", "", ""])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F6AA5")
    for col, width in zip("ABCDE", (16, 24, 24, 32, 16)):
        ws.column_dimensions[col].width = width
    # Columna de cédula como texto para no perder ceros iniciales
    for row in range(2, 1001):
        ws[f"A{row}"].number_format = "@"
    notes = wb.create_sheet("Instrucciones")
    notes.column_dimensions["A"].width = 100
    for line in ("La app lee solo la primera hoja («Participantes»). Borre las filas de ejemplo.",
                 "• cedula, nombres y apellidos son obligatorios; email y password son opcionales.",
                 "• Si no hay password, se usa la regla elegida en la app (por defecto, la cédula).",
                 "• Sin email se asigna uno genérico: cedula@sincorreo.invalid",
                 "• Puede reemplazar nombres/apellidos por una sola columna 'nombre_completo'."):
        notes.append([line])
    wb.save(path)
