"""Vista de carga masiva de usuarios y matriculación en un curso."""

from __future__ import annotations

import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from ...services.enrolment import EnrolmentOptions, enrol_participants
from ...services.importer import (ORDER_APELLIDOS_NOMBRES, ORDER_NOMBRES_APELLIDOS, Participant,
                                  read_participants, write_template)
from ..widgets import PAD, LogBox, PasswordRule, Section, Table
from .common import CourseSelector, header

ORDERS = {"Nombres Apellidos": ORDER_NOMBRES_APELLIDOS, "Apellidos Nombres": ORDER_APELLIDOS_NOMBRES}


class UsersView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.file: Path | None = None
        self.participants: list[Participant] = []
        self.cancel = threading.Event()
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header(self, "Usuarios y matrícula",
               "Cargue un Excel o CSV con los participantes: se crean las cuentas que no existan "
               "y todos quedan matriculados como estudiantes en el curso.").grid(
            row=0, column=0, sticky="ew", pady=(0, PAD))

        # ─── Paso 1: archivo ──────────────────────────────────────────────────
        source = Section(self, "1 · Archivo de participantes",
                         "Columnas: cedula, nombres, apellidos, email (opcional), password (opcional). "
                         "También sirve el formato antiguo «cedula,Nombre Completo».")
        source.grid(row=1, column=0, sticky="ew", pady=(0, PAD))
        f = source.body
        ctk.CTkButton(f, text="📂  Seleccionar archivo…", command=self._pick_file).grid(row=0, column=0)
        ctk.CTkButton(f, text="⬇  Descargar plantilla Excel", fg_color="transparent", border_width=1,
                      text_color=("gray10", "gray90"), command=self._save_template).grid(row=0, column=1, padx=8)
        self.file_label = ctk.CTkLabel(f, text="Ningún archivo seleccionado", text_color=("gray40", "gray65"))
        self.file_label.grid(row=0, column=2, padx=8, sticky="w")
        ctk.CTkLabel(f, text="Si hay «nombre completo», el orden es:").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.order = ctk.CTkSegmentedButton(f, values=list(ORDERS), command=lambda _v: self._reload())
        self.order.set("Nombres Apellidos")
        self.order.grid(row=1, column=1, columnspan=2, sticky="w", pady=(10, 0), padx=8)

        # ─── Paso 2: revisión ─────────────────────────────────────────────────
        review = Section(self, "2 · Revisión")
        review.grid(row=2, column=0, sticky="nsew", pady=(0, PAD))
        review.body.grid_columnconfigure(0, weight=1)
        review.body.grid_rowconfigure(0, weight=1)
        self.table = Table(review.body, [("fila", "Fila", 50), ("cedula", "Cédula", 110),
                                         ("nombres", "Nombres", 200), ("apellidos", "Apellidos", 200),
                                         ("email", "Correo", 200), ("obs", "Observaciones", 300)], height=10)
        self.table.grid(row=0, column=0, sticky="nsew")
        self.summary = ctk.CTkLabel(review.body, text="", anchor="w")
        self.summary.grid(row=1, column=0, sticky="ew", pady=(6, 0))

        # ─── Paso 3: matrícula ────────────────────────────────────────────────
        run = Section(self, "3 · Crear y matricular")
        run.grid(row=3, column=0, sticky="ew")
        r = run.body
        r.grid_columnconfigure(0, weight=1)
        self.course = CourseSelector(r, app)
        self.course.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.password = PasswordRule(r, label="Contraseña para cuentas nuevas:")
        self.password.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.reset_pw = ctk.CTkCheckBox(r, text="Restablecer también la contraseña de los usuarios que ya existían\n"
                                                "(necesario si se descargará el certificado iniciando sesión como ellos)")
        self.reset_pw.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.fix_case = ctk.CTkCheckBox(r, text="Escribir los nombres con mayúscula inicial y tildes también en las\n"
                                                "cuentas que ya existían (MARIA PEREZ → María Pérez)")
        self.fix_case.select()
        self.fix_case.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        actions = ctk.CTkFrame(r, fg_color="transparent")
        actions.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        actions.grid_columnconfigure(2, weight=1)
        self.run_btn = ctk.CTkButton(actions, text="Crear usuarios y matricular", height=38,
                                     command=self._run, state="disabled")
        self.run_btn.grid(row=0, column=0)
        self.cancel_btn = ctk.CTkButton(actions, text="Cancelar", width=90, fg_color="gray50",
                                        command=self.cancel.set, state="disabled")
        self.cancel_btn.grid(row=0, column=1, padx=8)
        self.progress = ctk.CTkProgressBar(actions)
        self.progress.set(0)
        self.progress.grid(row=0, column=2, sticky="ew", padx=8)
        self.log = LogBox(r, height=70)
        self.log.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(10, 0))

    # ─── Archivo ──────────────────────────────────────────────────────────────
    def _pick_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Archivo de participantes",
            filetypes=[("Excel o CSV", "*.xlsx *.xlsm *.csv *.txt"), ("Todos", "*.*")])
        if path:
            self.file = Path(path)
            self.file_label.configure(text=self.file.name)
            self._reload()

    def _save_template(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="plantilla_participantes.xlsx",
                                            filetypes=[("Excel", "*.xlsx")])
        if path:
            write_template(path)
            messagebox.showinfo("Plantilla creada", f"Se guardó la plantilla en:\n{path}")

    def _reload(self) -> None:
        self.table.clear()
        self.participants = []
        if not self.file:
            return
        try:
            self.participants = read_participants(self.file, ORDERS[self.order.get()])
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("No se pudo leer el archivo", str(e))
            return
        for p in self.participants:
            notes = "; ".join(p.errors + p.warnings)
            tag = "error" if p.errors else "warning" if p.warnings else ""
            self.table.add((p.row, p.cedula, p.nombres, p.apellidos, p.email, notes), tags=(tag,))
        valid = sum(p.ok for p in self.participants)
        errors = len(self.participants) - valid
        warnings = sum(bool(p.warnings) for p in self.participants if p.ok)
        self.summary.configure(text=f"{len(self.participants)} filas  ·  {valid} válidas  ·  "
                                    f"{warnings} con advertencias  ·  {errors} con errores (se omitirán)")
        self.run_btn.configure(state="normal" if valid else "disabled")

    # ─── Ejecución ────────────────────────────────────────────────────────────
    def _run(self) -> None:
        if not self.app.require_license():
            return
        course = self.course.selected()
        if not course:
            messagebox.showwarning("Falta el curso", "Seleccione el curso donde se matricularán los usuarios.")
            return
        mode, fixed = self.password.value()
        if mode == "fixed" and not fixed:
            messagebox.showwarning("Falta la contraseña", "Escriba la contraseña fija.")
            return
        valid = [p for p in self.participants if p.ok]
        if not messagebox.askyesno("Confirmar", f"Se procesarán {len(valid)} participantes y se matricularán en:\n\n"
                                                f"{course['fullname']}\n\n¿Continuar?"):
            return

        s = self.app.settings
        opts = EnrolmentOptions(course_id=course["id"], role_id=s.student_role_id, password_mode=mode,
                                fixed_password=fixed, reset_existing_passwords=bool(self.reset_pw.get()),
                                fix_name_case=bool(self.fix_case.get()),
                                email_domain=s.email_placeholder_domain)
        self.cancel.clear()
        self.log.clear()
        self.progress.set(0)
        log = lambda m: self.app.ui(self.log.write, m)
        progress = lambda v: self.app.ui(self.progress.set, v)

        def done(result):
            self.log.write(f"Terminado: {len(result.created)} creados · {len(result.existing)} ya existían · "
                           f"{len(result.enrolled)} matriculados · {len(result.failed)} con error")
            for ced, reason in result.failed.items():
                self.log.write(f"   ✖ {ced}: {reason}")
            messagebox.showinfo("Proceso terminado",
                                f"Creados: {len(result.created)}\nYa existían: {len(result.existing)}\n"
                                f"Matriculados: {len(result.enrolled)}\nCon error: {len(result.failed)}")

        def finished():
            self.run_btn.configure(state="normal")
            self.cancel_btn.configure(state="disabled")

        if self.app.run_task(lambda: enrol_participants(self.app.ctx.ws(), self.participants, opts,
                                                         log, progress, self.cancel),
                             done, on_finally=finished):
            self.run_btn.configure(state="disabled")
            self.cancel_btn.configure(state="normal")
