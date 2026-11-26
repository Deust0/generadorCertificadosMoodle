"""Generación y descarga masiva de certificados de un curso."""

from __future__ import annotations

import csv
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from threading import Event
from typing import Callable

from ..moodle import CustomCertManager, MoodleError, MoodleWebSession
from ..moodle.customcert import download_own_certificate
from . import esign, layout

MODE_AUTO = "auto"          # admin si ya está emitido; si no, inicia sesión como el estudiante
MODE_ADMIN = "admin"        # solo certificados ya emitidos
MODE_STUDENT = "student"    # siempre como el estudiante (comportamiento del script original)

PASSWORD_CEDULA = "cedula"
PASSWORD_FIXED = "fixed"


@dataclass
class Student:
    id: int
    username: str
    fullname: str
    email: str = ""

    @property
    def filename(self) -> str:
        name = re.sub(r'[<>:"/\\|?*]+', "", self.fullname.upper()).strip()
        return f"{name}_{self.username}.pdf"


@dataclass
class GenerationOptions:
    cmid: int
    output_dir: Path
    mode: str = MODE_AUTO
    password_mode: str = PASSWORD_CEDULA
    fixed_password: str = ""
    skip_existing: bool = True
    delay_seconds: float = 1.0
    verify_ssl: bool = True
    expected_pages: int | None = None   # para revisar el diseño de cada PDF
    signers: list = field(default_factory=list)   # firmas electrónicas (.p12) a aplicar a cada PDF
    slots: dict = field(default_factory=dict)     # recuadros de firma del certificado (firma visible)
    issued: set[int] | None = None                # usuarios con el certificado ya emitido (se consulta solo)


@dataclass
class GenerationRow:
    student: Student
    status: str      # descargado | omitido | error
    detail: str = ""
    file: str = ""
    warning: str = ""   # problema de diseño detectado en el PDF descargado


def students_from_enrolled(users: list[dict]) -> list[Student]:
    """Filtra los matriculados con rol de estudiante."""
    students = []
    for u in users:
        roles = {r.get("shortname") for r in u.get("roles", [])}
        if roles and "student" not in roles:
            continue
        students.append(Student(id=u["id"], username=u["username"],
                                fullname=u.get("fullname") or f"{u.get('firstname', '')} {u.get('lastname', '')}",
                                email=u.get("email", "")))
    return sorted(students, key=lambda s: s.fullname.lower())


def generate_certificates(base_url: str, manager: CustomCertManager | None, students: list[Student],
                          opts: GenerationOptions, log: Callable[[str], None],
                          progress: Callable[[float], None], on_row: Callable[[GenerationRow], None],
                          cancel: Event | None = None) -> list[GenerationRow]:
    opts.output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[GenerationRow] = []
    if manager and opts.mode != MODE_STUDENT and opts.issued is None:
        # Moodle deja que el administrador descargue un certificado no emitido, pero sin código:
        # su QR no abriría la verificación. Por eso primero se consulta quién lo tiene emitido.
        try:
            opts.issued = manager.issued_user_ids(opts.cmid)
            log(f"Certificados ya emitidos en Moodle: {len(opts.issued)}")
        except MoodleError as e:
            log(f"No se pudo consultar qué certificados están emitidos ({e}): se emitirán como cada estudiante.")
            opts.issued = set()

    for i, student in enumerate(students, 1):
        if cancel and cancel.is_set():
            log("Proceso cancelado por el usuario.")
            break
        target = opts.output_dir / student.filename
        log(f"[{i}/{len(students)}] {student.fullname} ({student.username})")

        # Un PDF existente de alguien sin certificado emitido tiene el QR vacío: se rehace.
        if opts.skip_existing and target.exists() and (opts.issued is None or student.id in opts.issued
                                                       or opts.mode == MODE_STUDENT):
            row = GenerationRow(student, "omitido", "Ya existía en la carpeta", str(target))
        else:
            row = _generate_one(base_url, manager, student, target, opts, log)
            if row.status != "omitido" and i < len(students):
                time.sleep(opts.delay_seconds)
        rows.append(row)
        on_row(row)
        progress(i / len(students))

    _write_report(opts.output_dir, rows)
    ok = sum(r.status == "descargado" for r in rows)
    skipped = sum(r.status == "omitido" for r in rows)
    review = sum(bool(r.warning) for r in rows)
    log(f"Resumen: {ok} descargados · {skipped} omitidos · {len(rows) - ok - skipped} con error"
        + (f" · {review} para revisar" if review else ""))
    return rows


def _generate_one(base_url, manager, student, target, opts, log) -> GenerationRow:
    errors = []
    if opts.mode in (MODE_AUTO, MODE_ADMIN) and manager:
        # Solo se descarga como administrador lo ya emitido: si no, el QR saldría sin código.
        if opts.issued is None or student.id in opts.issued:
            try:
                pdf = manager.download_issue(opts.cmid, student.id)
                if pdf:
                    log(f"    ✔ Descargado como administrador ({len(pdf) / 1024:.0f} KB)")
                    return _save(GenerationRow(student, "descargado", "Administrador", str(target)), pdf, target,
                                 opts, log)
                errors.append("aún no emitido")
            except MoodleError as e:
                errors.append(str(e))
        if opts.mode == MODE_ADMIN:
            log("    ✖ El certificado aún no ha sido emitido para este usuario")
            return GenerationRow(student, "error", "No emitido todavía")
        log("    · Aún no emitido: se emite iniciando sesión como el estudiante")

    password = opts.fixed_password if opts.password_mode == PASSWORD_FIXED else student.username
    web = MoodleWebSession(base_url, verify=opts.verify_ssl)
    try:
        web.login(student.username, password)
        pdf = download_own_certificate(web, opts.cmid)
        log(f"    ✔ Emitido y descargado como estudiante ({len(pdf) / 1024:.0f} KB)")
        if opts.issued is not None:
            opts.issued.add(student.id)
        return _save(GenerationRow(student, "descargado", "Estudiante", str(target)), pdf, target, opts, log)
    except MoodleError as e:
        log(f"    ✖ {e}")
        return GenerationRow(student, "error", str(e))
    finally:
        web.logout()


def _save(row: GenerationRow, pdf: bytes, target: Path, opts: GenerationOptions, log) -> GenerationRow:
    """Revisa el diseño, aplica la firma electrónica (si se configuró) y guarda el PDF."""
    row = _checked(row, pdf, opts, log)
    if opts.signers:
        try:
            pdf = esign.sign_pdf(pdf, opts.signers, opts.slots)
            log(f"    🔏 Firmado electrónicamente por {', '.join(s.label() for s in opts.signers)}")
            row.detail += " · firmado"
        except Exception as e:  # noqa: BLE001 - no guardar un certificado sin la firma pedida
            log(f"    ✖ No se pudo firmar electrónicamente: {e}")
            return GenerationRow(row.student, "error", f"No se pudo firmar: {e}")
    target.write_bytes(pdf)
    return row


def _checked(row: GenerationRow, pdf: bytes, opts: GenerationOptions, log) -> GenerationRow:
    """Revisa el PDF descargado (texto fuera de la hoja, superpuesto o páginas de más)."""
    try:
        issues, _ = layout.analyze(pdf, opts.expected_pages)
    except Exception:  # noqa: BLE001 - un PDF ilegible no debe detener la generación
        return row
    issues = [i for i in issues if i.kind != "margen"]
    if issues:
        row.warning = issues[0].message
        log(f"    ⚠ Revise este certificado: {row.warning}")
    return row


def _write_report(output_dir: Path, rows: list[GenerationRow]) -> None:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = output_dir / f"reporte_{stamp}.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["cedula", "nombre", "estado", "detalle", "revision_diseno", "archivo"])
        for r in rows:
            writer.writerow([r.student.username, r.student.fullname, r.status, r.detail, r.warning, r.file])
