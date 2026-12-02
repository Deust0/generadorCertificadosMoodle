"""Vista principal: plantilla del certificado, vista previa y generación masiva."""

from __future__ import annotations

import re
import threading
import webbrowser
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

import customtkinter as ctk

from ...moodle import Template
from ...services import course_store, esign, layout
from ...services.certificate_setup import apply_certificate, scan_template, signature_slots
from ...services.designer import build_template
from ...services.enrolment import fix_course_name_case, users_needing_fix
from ...services.names import proper_name
from ...services.profile import complete_profiles
from ...services.certificates import (MODE_ADMIN, MODE_AUTO, MODE_STUDENT, GenerationOptions,
                                      Student, generate_certificates, students_from_enrolled)
from ..designer_dialog import DesignerDialog
from ..variables_form import TEMPLATE_HELP, VariablesForm
from ..widgets import (PAD, LogBox, PasswordRule, PdfPreview, Section, Table, add_reveal, auto_wrap,
                       fit_to_screen, open_folder)
from .common import CourseSelector, header

MODES = {
    "Automático (recomendado)": MODE_AUTO,
    "Solo certificados ya emitidos (administrador)": MODE_ADMIN,
    "Iniciar sesión como cada estudiante": MODE_STUDENT,
}
MODE_HELP = {
    MODE_AUTO: "Descarga como administrador los certificados ya emitidos; para los demás inicia "
               "sesión como el estudiante, lo que emite su certificado.",
    MODE_ADMIN: "No inicia sesión como estudiantes. Solo descarga a quienes ya se les emitió el certificado.",
    MODE_STUDENT: "Igual que el script original: inicia sesión con la cuenta de cada estudiante.",
}
CHECKED, UNCHECKED = "☑", "☐"
ESIGN_SLOTS = {
    "Firma del representante legal": "firma_representante",
    "Firma del instructor": "firma_profesor",
    "Sin sello visible": "",
}


def safe_name(text: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "", text).strip()[:80] or "curso"


class CertificatesView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.course: dict | None = None
        self.activities: list[dict] = []
        self.templates: list[Template] = []
        self.students: list[Student] = []
        self.checked: set[int] = set()
        self.verified_cmids: set[int] = set()
        self.scan_cache: dict = {}
        self.course_data: dict = {}
        self.dirty = False
        self._form_ready = False
        self._issue_status: dict[int, str] = {}
        self.cancel = threading.Event()
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header(self, "Generar certificados",
               "Elija el curso, complete los datos del certificado, revise la vista previa y "
               "genere los PDFs de los estudiantes.").grid(row=0, column=0, sticky="ew", pady=(0, PAD))
        self._build_selector()
        self.tabs = ctk.CTkTabview(self, corner_radius=10)
        self.tabs.grid(row=2, column=0, sticky="nsew")
        self._build_template_tab(self.tabs.add("1 · Plantilla y datos"))
        self._build_generate_tab(self.tabs.add("2 · Generar certificados"))

    # ══════════════════════════════════════════════════════════════════════════
    # Curso y actividad
    # ══════════════════════════════════════════════════════════════════════════
    def _build_selector(self) -> None:
        sec = Section(self, "Curso y actividad de certificado")
        sec.grid(row=1, column=0, sticky="ew", pady=(0, PAD))
        b = sec.body
        b.grid_columnconfigure(1, weight=1)
        self.course_sel = CourseSelector(b, self.app, on_change=self._course_changed)
        self.course_sel.grid(row=0, column=0, columnspan=3, sticky="ew")
        ctk.CTkLabel(b, text="Certificado:").grid(row=1, column=0, sticky="w", pady=(8, 0), padx=(0, 8))
        self.activity_menu = ctk.CTkOptionMenu(b, values=["—"], command=self._activity_changed, width=480)
        self.activity_menu.grid(row=1, column=1, sticky="w", pady=(8, 0))
        self.create_btn = ctk.CTkButton(b, text="＋ Crear actividad de certificado", state="disabled",
                                        command=self._create_activity)
        self.create_btn.grid(row=1, column=2, padx=(8, 0), pady=(8, 0))
        self.selector_info = ctk.CTkLabel(b, text="", anchor="w", text_color=("gray35", "gray70"))
        self.selector_info.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(6, 0))

    def activity(self) -> dict | None:
        label = self.activity_menu.get()
        return next((a for a in self.activities if self._activity_label(a) == label), None)

    @staticmethod
    def _activity_label(a: dict) -> str:
        return f"{a['name']}{'' if a.get('visible', 1) else '  (oculta)'}  · id {a['cmid']}"

    def _course_changed(self, course: dict | None) -> None:
        self.course = course
        self.course_data = course_store.load(course["id"]) if course else {}
        self.dirty = False
        self.activities = []
        self.activity_menu.configure(values=["—"])
        self.activity_menu.set("—")
        self.create_btn.configure(state="normal" if course else "disabled")
        self._activity_changed()
        if not course:
            return
        self.selector_info.configure(text="Cargando actividades y estudiantes…")
        ws = self.app.ctx.ws()

        def load():
            acts = ws.get_certificate_activities(course["id"])
            users = students_from_enrolled(ws.get_enrolled_users(course["id"]))
            return acts, users

        def done(result):
            if self.course is not course:
                return
            self.activities, self.students = result
            self.checked = {s.id for s in self.students}
            if self.activities:
                labels = [self._activity_label(a) for a in self.activities]
                self.activity_menu.configure(values=labels)
                self.activity_menu.set(labels[0])
            else:
                self.activity_menu.set("— (el curso no tiene certificado) —")
            self._activity_changed()
            self._preselect_template()

        self.app.run_task(load, done)

    def _activity_changed(self, *_):
        act = self.activity()
        self._issue_status = {}
        self._update_apply_state()
        self.report_label.configure(text="")
        self.current_btn.configure(state="normal" if act else "disabled")
        self.preview.clear()
        n = len(self.students)
        if not self.course:
            self.selector_info.configure(text="Seleccione un curso.")
        elif not act:
            self.selector_info.configure(text=f"{n} estudiantes matriculados. Este curso no tiene actividad de "
                                              "certificado: créela con el botón de la derecha.")
        else:
            self.selector_info.configure(text=f"{n} estudiantes matriculados.")
        self._update_verification()
        self._fill_students()
        if act:
            self._load_issue_status(act)

    def _create_activity(self) -> None:
        if not self.course:
            return
        name = simpledialog.askstring("Nueva actividad", "Nombre del certificado:",
                                      initialvalue=f"Certificado - {self.course['fullname']}"[:250], parent=self)
        if not name:
            return
        course = self.course

        def create():
            self.app.ctx.manager().create_activity(course["id"], name)
            return self.app.ctx.ws().get_certificate_activities(course["id"])

        def done(acts):
            self.activities = acts
            labels = [self._activity_label(a) for a in acts]
            self.activity_menu.configure(values=labels or ["—"])
            new = next((a for a in acts if a["name"] == name), acts[-1] if acts else None)
            if new:
                self.activity_menu.set(self._activity_label(new))
            self._activity_changed()
            messagebox.showinfo("Actividad creada", "Se creó la actividad. Ahora elija una plantilla, revise la "
                                                    "vista previa y aplíquela al certificado.")
            self.tabs.set("1 · Plantilla y datos")

        self.app.run_task(create, done)

    # ══════════════════════════════════════════════════════════════════════════
    # Pestaña 1: plantilla y datos
    # ══════════════════════════════════════════════════════════════════════════
    def _build_template_tab(self, tab) -> None:
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)
        left = ctk.CTkScrollableFrame(tab, width=380, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsw", padx=(0, PAD))
        left.grid_columnconfigure(0, weight=1)

        def step(row, text, button=None):
            bar = ctk.CTkFrame(left, fg_color="transparent")
            bar.grid(row=row, column=0, sticky="ew", pady=(10 if row else 0, 4))
            ctk.CTkLabel(bar, text=text, font=("Segoe UI", 14, "bold")).pack(side="left")
            if button:
                button(bar).pack(side="right")

        step(0, "① Plantilla", lambda bar: ctk.CTkButton(bar, text="↻", width=32, command=self._load_templates))
        self.template_var = tk.IntVar(value=0)
        self.template_list = ctk.CTkScrollableFrame(left, height=60)
        self.template_list.grid(row=1, column=0, sticky="ew")
        ctk.CTkLabel(self.template_list, text="Pulse ↻ para cargar las plantillas",
                     text_color=("gray40", "gray65")).pack(anchor="w")
        tools = ctk.CTkFrame(left, fg_color="transparent")
        tools.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        tools.grid_columnconfigure(0, weight=1)
        self.preview_btn = ctk.CTkButton(tools, text="👁  Ver plantilla original", height=30,
                                         fg_color="transparent", border_width=1, text_color=("gray10", "gray90"),
                                         command=self._preview_template)
        self.preview_btn.grid(row=0, column=0, sticky="ew")
        self.save_template_btn = ctk.CTkButton(
            tools, text="💾  Guardar el certificado del curso como plantilla", height=30, state="disabled",
            fg_color="transparent", border_width=1, text_color=("gray10", "gray90"),
            command=self._save_as_site_template)
        self.save_template_btn.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.design_btn = ctk.CTkButton(
            tools, text="🎨  Diseñar plantilla alineada (estilos, firmas y QR)…", height=30,
            fg_color="transparent", border_width=1, text_color=("gray10", "gray90"), command=self._open_designer)
        self.design_btn.grid(row=2, column=0, sticky="ew", pady=(4, 0))

        step(3, "② Datos del certificado", lambda bar: ctk.CTkButton(
            bar, text="¿Cómo agregar variables?", width=10, height=24, fg_color="transparent",
            text_color=("#1F6AA5", "#5DADE2"), hover_color=("gray85", "gray25"), command=self._show_variables_help))
        self.scan_warnings = ctk.CTkLabel(left, text="", text_color="#B26A00", justify="left", anchor="w",
                                          wraplength=360)
        self.scan_warnings.grid(row=4, column=0, sticky="ew")
        self.var_form = VariablesForm(left, on_change=self._inputs_changed)
        self.var_form.grid(row=5, column=0, sticky="ew")

        step(6, "③ Aplicar y revisar")
        self.apply_btn = ctk.CTkButton(left, text="✔  Aplicar al curso y revisar diseño", height=38,
                                       fg_color="#2E7D32", hover_color="#1B5E20", state="disabled",
                                       command=self._apply_template)
        self.apply_btn.grid(row=7, column=0, sticky="ew", pady=3)
        self.current_btn = ctk.CTkButton(left, text="📄  Ver certificado actual del curso", height=32,
                                         fg_color="transparent", border_width=1, text_color=("gray10", "gray90"),
                                         state="disabled", command=self._preview_current)
        self.current_btn.grid(row=8, column=0, sticky="ew", pady=3)
        self.progress_label = ctk.CTkLabel(left, text="", anchor="w", justify="left", wraplength=360,
                                           text_color=("gray35", "gray70"))
        self.progress_label.grid(row=9, column=0, sticky="ew")
        self.verify_label = ctk.CTkLabel(left, text="", wraplength=360, justify="left", anchor="w")
        self.verify_label.grid(row=10, column=0, sticky="ew", pady=(6, 0))
        self.report_label = ctk.CTkLabel(left, text="", wraplength=360, justify="left", anchor="w")
        self.report_label.grid(row=11, column=0, sticky="ew", pady=(4, 0))

        self.preview = PdfPreview(tab)
        self.preview.grid(row=0, column=1, sticky="nsew")

    def on_show(self) -> None:
        if not (self.app.license and self.app.license.valid):
            return   # sin licencia válida no se conecta a Moodle
        if not self.templates and self.app.settings.admin_user and self.app.settings.admin_password:
            self._load_templates(quiet=True)

    def _show_variables_help(self) -> None:
        win = ctk.CTkToplevel(self)
        win.title("Variables en las plantillas")
        fit_to_screen(win, 760, 620)
        win.transient(self.winfo_toplevel())
        box = ctk.CTkTextbox(win, font=("Consolas", 13), wrap="word")
        box.pack(fill="both", expand=True, padx=PAD, pady=PAD)
        box.insert("1.0", TEMPLATE_HELP)
        box.configure(state="disabled")
        win.after(100, win.focus)

    def _load_templates(self, quiet: bool = False) -> None:
        def done(templates):
            self.templates = templates
            self.scan_cache.clear()
            for w in self.template_list.winfo_children():
                w.destroy()
            if not templates:
                ctk.CTkLabel(self.template_list, text="No hay plantillas en el sitio.\nCréelas en Moodle: "
                                                      "Administración › Plantillas de certificados.",
                             justify="left").pack(anchor="w")
            for t in templates:
                ctk.CTkRadioButton(self.template_list, text=t.name, variable=self.template_var, value=t.id,
                                   command=self._template_selected).pack(anchor="w", pady=3, fill="x")
            self._preselect_template()

        self.app.run_task(lambda: self.app.ctx.manager().list_site_templates(), done,
                          on_error=None if not quiet else (lambda e: None), quiet=quiet)

    def _preselect_template(self) -> None:
        """Marca la plantilla usada la última vez en este curso."""
        tid = self.course_data.get("template_id")
        if tid and any(t.id == tid for t in self.templates):
            self.template_var.set(tid)
            self._template_selected()
        elif self._selected_template():
            self._template_selected()   # recargar el formulario con los datos de este curso

    def _selected_template(self) -> Template | None:
        return next((t for t in self.templates if t.id == self.template_var.get()), None)

    def _template_selected(self) -> None:
        template = self._selected_template()
        self._update_apply_state()
        if not template:
            return
        if template.id in self.scan_cache:
            self._show_scan(template.id)
            return
        self.var_form.build([], {})
        self.var_form.empty.configure(text="Leyendo las variables de la plantilla…")
        self.scan_warnings.configure(text="")

        def done(result):
            self.scan_cache[template.id] = result[0]
            if self._selected_template() is template:
                self._show_scan(template.id)

        def failed(exc):
            self.var_form.empty.configure(text=f"No se pudieron leer las variables: {exc}")

        self.app.run_task(lambda: scan_template(self.app.ctx.manager(), template.id), done, failed, quiet=True)

    def _show_scan(self, tid: int) -> None:
        scan = self.scan_cache[tid]
        self._form_ready = False
        defaults = {"curso": self.course["fullname"]} if self.course else {}
        self.var_form.build(scan.specs, self.course_data.get("inputs", {}), defaults)
        self._form_ready = True
        warnings = list(dict.fromkeys(scan.warnings))
        self.scan_warnings.configure(text="\n".join("⚠ " + w for w in warnings[:6]))
        self._update_apply_state()

    def _inputs_changed(self) -> None:
        if self._form_ready and self.course_data.get("applied"):
            self.dirty = True
            self._update_verification()

    def _update_apply_state(self) -> None:
        ok = bool(self._selected_template() and self.activity())
        self.apply_btn.configure(state="normal" if ok else "disabled")
        self.save_template_btn.configure(state="normal" if self.activity() else "disabled")

    def _save_as_site_template(self) -> None:
        """Convierte el diseño del certificado del curso en una plantilla del sitio reutilizable."""
        act, course = self.activity(), self.course
        if not act or not course:
            return
        name = simpledialog.askstring(
            "Guardar como plantilla",
            "Se creará una plantilla del sitio con una copia del diseño de este certificado\n"
            "(fondo, imágenes, textos y posiciones). El certificado del curso no cambia.\n\nNombre de la plantilla:",
            initialvalue=f"Plantilla - {course.get('shortname') or course['fullname']}"[:200], parent=self)
        if not name or not name.strip():
            return
        name = name.strip()

        def create():
            manager = self.app.ctx.manager()
            template = manager.create_site_template_from(name, manager.get_activity_template_id(act["cmid"]))
            return template, manager.template_edit_url(template.id)

        def done(result):
            template, url = result
            self.course_data["template_id"] = template.id
            self._load_templates()
            if messagebox.askyesno(
                    "Plantilla creada",
                    f"Se creó la plantilla «{template.name}».\n\nPaso siguiente: en Moodle, edite sus elementos "
                    "de texto y reemplace los datos fijos por marcadores, por ejemplo:\n\n"
                    "   «realizado en la ciudad de Cuenca el»  →  «realizado en la ciudad de {{ciudad}} el»\n"
                    "   «Raúl Flores Vega»  →  «{{profesor}}»\n\n"
                    "Luego pulse ↻ en la lista de plantillas para ver los campos.\n\n"
                    "¿Abrir ahora el editor de la plantilla en el navegador?"):
                webbrowser.open(url)

        self.app.run_task(create, done)

    def _open_designer(self) -> None:
        def course_tid():
            act = self.activity()
            return ("course", act["cmid"]) if act else None

        DesignerDialog(self, selected=self._selected_template(), course_tid_getter=course_tid,
                       on_accept=self._build_design)

    def _build_design(self, opts, name, source, target) -> None:
        progress = lambda m: self.app.ui(lambda: self.progress_label.configure(text=m))
        self.preview.clear("Creando el diseño en Moodle…")

        def work():
            manager = self.app.ctx.manager()
            source_tid = source
            if isinstance(source, tuple):          # fondo del certificado del curso (cmid)
                source_tid = manager.get_activity_template_id(source[1])
            return build_template(manager, opts, progress, name=name, source_tid=source_tid, target=target)

        def done(result):
            self.progress_label.configure(text="")
            self.preview.show_pdf(result.pdf, f"Diseño: {result.template.name} (con los marcadores sin llenar)")
            self.scan_cache.pop(result.template.id, None)
            self.course_data["template_id"] = result.template.id
            self._load_templates()
            parts = [f"✔ Plantilla «{result.template.name}» lista y seleccionada. Complete los datos en ② y "
                     "pulse «Aplicar al curso»."]
            color = "#2E7D32"
            if result.problems:
                parts.append("✖ Revise:\n" + "\n".join("• " + p for p in result.problems[:5]))
                color = "#C62828"
            if result.warnings:
                parts.append("⚠ " + "\n⚠ ".join(result.warnings))
            self.report_label.configure(text="\n\n".join(parts), text_color=color)

        def failed(exc):
            self.progress_label.configure(text="")
            self.preview.clear("No se pudo crear el diseño")
            self.app.show_error(exc)

        self.app.run_task(work, done, failed)

    def _preview_template(self) -> None:
        template = self._selected_template()
        if not template:
            messagebox.showinfo("Plantilla", "Seleccione una plantilla de la lista.")
            return
        self.preview.clear("Generando vista previa…")

        def done(pdf):
            self.preview.show_pdf(pdf, f"Plantilla original: {template.name}")

        self.app.run_task(lambda: self.app.ctx.manager().preview_template(template.id), done,
                          on_error=self._preview_failed)

    def _preview_current(self) -> None:
        act = self.activity()
        if not act:
            return
        self.preview.clear("Generando vista previa…")

        def done(pdf):
            self.preview.show_pdf(pdf, f"Certificado actual: {act['name']}")
            issues, _ = layout.analyze(pdf, self.course_data.get("applied", {}).get("pages"))
            issues = [i for i in issues if i.kind != "margen"]
            if issues:
                self.report_label.configure(text="✖ Problemas de diseño:\n" + "\n".join(
                    "• " + i.message for i in issues[:5]), text_color="#C62828")
            if messagebox.askyesno("Verificar certificado", "¿El certificado se ve correcto y listo para emitirse?"):
                self.verified_cmids.add(act["cmid"])
            self._update_verification()

        self.app.run_task(lambda: self.app.ctx.manager().preview_activity(act["cmid"]), done,
                          on_error=self._preview_failed)

    def _preview_failed(self, exc) -> None:
        self.preview.clear("No se pudo generar la vista previa")
        self.app.show_error(exc)

    def _apply_template(self) -> None:
        act, template, course = self.activity(), self._selected_template(), self.course
        if not act or not template or not course or not self.app.require_license():
            return
        if template.id not in self.scan_cache:
            messagebox.showinfo("Espere", "Aún se están leyendo las variables de la plantilla.")
            return
        values, inputs, errors = self.var_form.collect()
        if errors:
            messagebox.showwarning("Revise los datos", "Corrija estos datos antes de aplicar:\n\n• "
                                   + "\n• ".join(errors))
            return
        images = dict(self.var_form.images)
        summary = "\n".join([f"   {self.var_form.fields[k].spec.label}: {v}" for k, v in values.items()]
                            + [f"   {line}" for line in self.var_form.image_summary()])
        if not messagebox.askyesno(
                "Aplicar plantilla",
                f"Se reemplazará el diseño del certificado «{act['name']}» por «{template.name}» con:\n\n"
                f"{summary or '   (sin datos variables)'}\n\nLos certificados ya emitidos conservan su código, "
                f"pero al descargarlos de nuevo usarán este diseño.\n\n¿Continuar?"):
            return

        longest = max((s.fullname for s in self.students), default="",
                      key=lambda name: layout.text_width(name, 12))
        progress = lambda m: self.app.ui(lambda: self.progress_label.configure(text=m))

        def apply():
            ctx = self.app.ctx
            if not getattr(self.app, "_admin_fullname", ""):
                self.app._admin_fullname = ctx.ws().site_info().get("fullname", "")
            return apply_certificate(ctx.manager(), act["cmid"], template.id, values, progress,
                                     preview_name=self.app._admin_fullname, longest_name=longest,
                                     images=images)

        def done(report):
            self.preview.show_pdf(report.pdf, f"Certificado del curso con «{template.name}»")
            self.progress_label.configure(text="")
            self.course_data.update({
                "template_id": template.id, "inputs": inputs,
                "applied": {"cmid": act["cmid"],
                            "signature": course_store.signature(template.id, {**values, **{
                                k: str(v) for k, v in images.items()}}),
                            "pages": report.pages, "ok": report.ok,
                            "at": datetime.now().isoformat(timespec="seconds")}})
            course_store.save(course["id"], self.course_data)
            self.dirty = False
            self._show_report(report)
            if report.ok:
                question = "La plantilla se aplicó y el diseño pasó la revisión automática.\n\n"
            else:
                question = ("La plantilla se aplicó, pero quedaron problemas de diseño (vea el detalle a la "
                            "izquierda).\n\n")
            if messagebox.askyesno("Revisar certificado", question + "¿El certificado se ve correcto y listo "
                                                                     "para emitirse?"):
                self.verified_cmids.add(act["cmid"])
            else:
                self.verified_cmids.discard(act["cmid"])
            self._update_verification()

        def failed(exc):
            self.progress_label.configure(text="")
            self.preview.clear("No se pudo aplicar la plantilla")
            self.app.show_error(exc)

        self.apply_btn.configure(state="disabled")
        self.app.run_task(apply, done, failed, on_finally=self._update_apply_state)

    def _show_report(self, report) -> None:
        parts, color = [], "#2E7D32"
        if report.adjustments:
            parts.append("Ajustes automáticos:\n" + "\n".join("• " + a for a in report.adjustments))
        if report.problems:
            parts.append("✖ Requiere atención:\n" + "\n".join("• " + p for p in report.problems))
            color = "#C62828"
        if report.warnings:
            parts.append("⚠ Avisos de la plantilla:\n" + "\n".join("• " + w for w in report.warnings[:5]))
            if not report.problems:
                color = "#B26A00"
        if not parts:
            parts.append("✔ Todo el texto cabe en la hoja sin superposiciones.")
        self.report_label.configure(text="\n\n".join(parts), text_color=color)

    def _update_verification(self) -> None:
        act = self.activity()
        if not act:
            self.verify_label.configure(text="")
        elif self.dirty:
            self.verify_label.configure(text="⚠ Cambió los datos: pulse «Aplicar al curso y revisar diseño» para "
                                             "actualizar el certificado.", text_color="#B26A00")
        elif act["cmid"] in self.verified_cmids:
            self.verify_label.configure(text="✔ Certificado del curso verificado", text_color="#2E7D32")
        else:
            self.verify_label.configure(text="⚠ Certificado del curso sin verificar: aplique la plantilla "
                                             "o revise el certificado actual.", text_color="#B26A00")

    # ══════════════════════════════════════════════════════════════════════════
    # Pestaña 2: generación
    # ══════════════════════════════════════════════════════════════════════════
    def _build_generate_tab(self, tab) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(bar, text="Marcar todos", width=110, command=lambda: self._check_all(True)).pack(side="left")
        ctk.CTkButton(bar, text="Desmarcar todos", width=120, fg_color="gray50",
                      command=lambda: self._check_all(False)).pack(side="left", padx=6)
        self.count_label = ctk.CTkLabel(bar, text="")
        self.count_label.pack(side="left", padx=10)
        ctk.CTkButton(bar, text="Aa  Corregir mayúsculas y tildes de los nombres", width=10, fg_color="transparent",
                      border_width=1, text_color=("gray10", "gray90"), command=self._fix_name_case
                      ).pack(side="left", padx=6)
        self.search = ctk.CTkEntry(bar, placeholder_text="Buscar por nombre o cédula…", width=260)
        self.search.pack(side="right")
        self.search.bind("<KeyRelease>", lambda e: self._fill_students())

        self.table = Table(tab, [("sel", "✔", 40), ("cedula", "Cédula / usuario", 130),
                                 ("nombre", "Nombre", 300), ("email", "Correo", 240),
                                 ("estado", "Estado", 220)], height=9)
        self.table.grid(row=1, column=0, sticky="nsew", pady=8)
        self.table.tree.bind("<Button-1>", self._toggle_row)
        self.table.tree.bind("<space>", self._toggle_selected)

        opts = ctk.CTkFrame(tab, fg_color="transparent")
        opts.grid(row=2, column=0, sticky="ew")
        opts.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(opts, text="Modo de descarga:").grid(row=0, column=0, sticky="w")
        self.mode = ctk.CTkOptionMenu(opts, values=list(MODES), width=330, command=self._mode_changed)
        self.mode.set(next(iter(MODES)))
        self.mode.grid(row=0, column=1, sticky="w", padx=8)
        self.mode_help = ctk.CTkLabel(opts, text=MODE_HELP[MODE_AUTO], anchor="w", justify="left",
                                      text_color=("gray35", "gray70"))
        self.mode_help.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(2, 6))
        auto_wrap(self.mode_help)
        self.password = PasswordRule(opts)
        self.password.grid(row=2, column=0, columnspan=3, sticky="w")
        self.skip_existing = ctk.CTkCheckBox(opts, text="Omitir los que ya están descargados en la carpeta")
        self.skip_existing.select()
        self.skip_existing.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self._build_esign(opts)

        act = ctk.CTkFrame(tab, fg_color="transparent")
        act.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        act.grid_columnconfigure(3, weight=1)
        self.gen_btn = ctk.CTkButton(act, text="Generar certificados", height=40, font=("Segoe UI", 14, "bold"),
                                     command=self._generate)
        self.gen_btn.grid(row=0, column=0)
        self.gen_cancel = ctk.CTkButton(act, text="Cancelar", width=90, fg_color="gray50", state="disabled",
                                        command=self.cancel.set)
        self.gen_cancel.grid(row=0, column=1, padx=6)
        ctk.CTkButton(act, text="📂 Abrir carpeta", width=120, fg_color="transparent", border_width=1,
                      text_color=("gray10", "gray90"), command=lambda: open_folder(self._output_dir())
                      ).grid(row=0, column=2)
        self.gen_progress = ctk.CTkProgressBar(act)
        self.gen_progress.set(0)
        self.gen_progress.grid(row=0, column=3, sticky="ew", padx=10)
        self.gen_log = LogBox(tab, height=70)
        self.gen_log.grid(row=4, column=0, sticky="ew", pady=(8, 0))

    def _build_esign(self, parent) -> None:
        """Firma electrónica opcional (.p12) aplicada a cada PDF en este equipo."""
        box = ctk.CTkFrame(parent, corner_radius=8)
        box.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        box.grid_columnconfigure(1, weight=1)
        s = self.app.settings
        self.esign_on = ctk.CTkCheckBox(box, text="🔏  Firmar electrónicamente los PDF (archivo .p12 / .pfx)",
                                        font=("Segoe UI", 12, "bold"), command=self._esign_toggled)
        if s.esign_enabled:
            self.esign_on.select()
        self.esign_on.grid(row=0, column=0, columnspan=4, sticky="w", padx=8, pady=(6, 2))
        auto_wrap(ctk.CTkLabel(box, text="El sello de la firma electrónica reemplaza en el certificado a la imagen de la firma "
                               "de ese firmante; quien no tenga .p12 conserva su imagen. La firma se hace en este "
                               "equipo: el archivo y la contraseña no se envían a Moodle ni se guardan.",
                     text_color=("gray35", "gray70"), anchor="w", justify="left",
                     font=("Segoe UI", 11))).grid(row=1, column=0, columnspan=4, sticky="ew", padx=8)
        self.esign_rows = []
        for i, (path, slot) in enumerate(((s.esign_file_1, s.esign_slot_1), (s.esign_file_2, s.esign_slot_2)),
                                         start=1):
            r = 2 * i
            ctk.CTkLabel(box, text=f"Firma {i}:").grid(row=r, column=0, sticky="w", padx=8, pady=(3, 0))
            file_entry = ctk.CTkEntry(box, placeholder_text="Archivo .p12 / .pfx")
            if path:
                file_entry.insert(0, path)
            file_entry.grid(row=r, column=1, sticky="ew", pady=(3, 0))
            pw = ctk.CTkEntry(box, placeholder_text="Contraseña", show="•", width=150)
            pw.grid(row=r, column=3, padx=(6, 6), pady=(3, 0))
            add_reveal(pw)
            where = ctk.CTkOptionMenu(box, values=list(ESIGN_SLOTS), width=210)
            where.set(next((k for k, v in ESIGN_SLOTS.items() if v == slot), "Sin sello visible"))
            where.grid(row=r, column=4, padx=(0, 8), pady=(3, 0))
            status = ctk.CTkLabel(box, text="", anchor="w", font=("Segoe UI", 11), height=16)
            status.grid(row=r + 1, column=1, columnspan=3, sticky="w")

            def choose(entry=file_entry):
                chosen = filedialog.askopenfilename(title="Archivo de firma electrónica", parent=self,
                                                    filetypes=[("Firma electrónica", "*.p12 *.pfx")])
                if chosen:
                    entry.delete(0, "end")
                    entry.insert(0, chosen)

            ctk.CTkButton(box, text="…", width=32, command=choose).grid(row=r, column=2, padx=(4, 0), pady=(3, 0))
            pw.bind("<FocusOut>", lambda _e, n=i - 1: self._check_esign_row(n))
            self.esign_rows.append((file_entry, pw, status, where))
        self._esign_toggled()

    def _esign_toggled(self) -> None:
        state = "normal" if self.esign_on.get() else "disabled"
        for file_entry, pw, _, where in self.esign_rows:
            file_entry.configure(state=state)
            pw.configure(state=state)
            where.configure(state=state)

    def _check_esign_row(self, index: int) -> None:
        file_entry, pw, status, _ = self.esign_rows[index]
        if not file_entry.get().strip() or not pw.get():
            status.configure(text="")
            return
        try:
            info = esign.read_p12(file_entry.get().strip(), pw.get())
            status.configure(text=("✖ " if info.expired else "✔ ") + info.describe(),
                             text_color="#C62828" if info.expired else "#2E7D32")
        except esign.SignatureFileError as e:
            status.configure(text=f"✖ {e}", text_color="#C62828")

    def _load_signers(self) -> list | None:
        """Firmantes listos, [] si la firma está desactivada, o None si hay un error (ya avisado)."""
        if not self.esign_on.get():
            return []
        city = (self.course_data.get("inputs", {}).get("ciudad") or "") if self.course_data else ""
        signers = []
        used = {}
        for i, (file_entry, pw, status, where) in enumerate(self.esign_rows, start=1):
            path = file_entry.get().strip()
            if not path:
                if i == 1:
                    messagebox.showwarning("Firma electrónica", "Elija el archivo .p12 de la firma 1 o desactive "
                                                                "la firma electrónica.")
                    return None
                continue
            slot = ESIGN_SLOTS[where.get()]
            if slot and slot in used:
                messagebox.showwarning("Firma electrónica", f"Las firmas {used[slot]} y {i} van en el mismo "
                                                            f"recuadro («{where.get()}»). Elija otro para una de ellas.")
                return None
            used[slot] = i
            try:
                signers.append(esign.load_signer(path, pw.get(), f"Firma{i}", "Certificado de capacitación",
                                                 city if isinstance(city, str) else "", slot=slot))
            except esign.SignatureFileError as e:
                status.configure(text=f"✖ {e}", text_color="#C62828")
                messagebox.showwarning("Firma electrónica", f"Firma {i}: {e}")
                return None
        s = self.app.settings
        s.esign_enabled = True
        s.esign_file_1 = self.esign_rows[0][0].get().strip()
        s.esign_file_2 = self.esign_rows[1][0].get().strip()
        s.esign_slot_1 = ESIGN_SLOTS[self.esign_rows[0][3].get()]
        s.esign_slot_2 = ESIGN_SLOTS[self.esign_rows[1][3].get()]
        s.save()
        return signers

    def _prepare_visible_signatures(self, opts, signers, log) -> None:
        """Ubica en la plantilla del curso los recuadros donde irá el sello de cada firma electrónica."""
        try:
            opts.slots = signature_slots(self.app.ctx.manager(), opts.cmid)
        except Exception as e:  # noqa: BLE001 - sin acceso: se firma igual, sin sello visible
            log(f"⚠ No se pudieron leer los recuadros de firma ({e}): la firma electrónica será invisible.")
            return
        for signer in signers:
            if signer.slot and signer.slot in opts.slots:
                log(f"Sello de {signer.label()} en el recuadro «{signer.slot}» (reemplaza la imagen de esa firma).")
            elif signer.slot:
                log(f"⚠ El certificado no tiene el elemento «{signer.slot}»: la firma de {signer.label()} "
                    "será invisible (solo en el panel de firmas del lector PDF).")

    def _rename_row(self, student) -> None:
        iid = str(student.id)
        if self.table.tree.exists(iid):
            self.table.tree.set(iid, "nombre", student.fullname)

    def _fix_name_case(self) -> None:
        """Moodle imprime el nombre tal como está guardado: aquí se pasa «MARIA PEREZ» a «María Pérez»."""
        if not self.course or not self.app.require_license():
            return
        course, ws = self.course, self.app.ctx.ws()

        def find():
            users = ws.get_enrolled_users(course["id"])
            ids = {s.id for s in self.students}
            return [u for u in users_needing_fix(users) if u["id"] in ids]

        def found(users):
            if not users:
                messagebox.showinfo("Nombres", "Todos los nombres de los estudiantes ya tienen mayúscula inicial y tildes.")
                return
            sample = "\n".join(f"   {u['firstname']} {u['lastname']}  →  {proper_name(u['firstname'])} "
                                f"{proper_name(u['lastname'], surname=True)}" for u in users[:6])
            more = f"\n   … y {len(users) - 6} más" if len(users) > 6 else ""
            if not messagebox.askyesno("Corregir nombres",
                                       f"Se corregirán {len(users)} nombres en Moodle:\n\n{sample}{more}\n\n"
                                       "Se ponen la mayúscula inicial y las tildes que faltan. ¿Continuar?"):
                return
            log = lambda m: self.app.ui(self.gen_log.write, m)
            ids = {u["id"] for u in users}

            def fix():
                return fix_course_name_case(ws, course["id"], log, only_ids=ids)

            def done(count):
                self.gen_log.write(f"✔ {count} nombres corregidos.")
                self._course_changed(course)   # recargar la lista con los nombres nuevos

            self.app.run_task(fix, done)

        self.app.run_task(find, found)

    def _mode_changed(self, label: str) -> None:
        mode = MODES[label]
        self.mode_help.configure(text=MODE_HELP[mode])
        state = "disabled" if mode == MODE_ADMIN else "normal"
        for child in self.password.winfo_children():
            if isinstance(child, ctk.CTkRadioButton):
                child.configure(state=state)

    def _fill_students(self) -> None:
        text = self.search.get().lower().strip() if hasattr(self, "search") else ""
        self.table.clear()
        for s in self.students:
            if text and text not in s.fullname.lower() and text not in s.username.lower():
                continue
            mark = CHECKED if s.id in self.checked else UNCHECKED
            status = self._issue_status.get(s.id, "")
            self.table.add((mark, s.username, s.fullname, s.email, status), iid=str(s.id))
        self._update_count()

    def _update_count(self) -> None:
        self.count_label.configure(text=f"{len(self.checked)} de {len(self.students)} seleccionados")
        self.gen_btn.configure(text=f"Generar certificados ({len(self.checked)})")

    def _set_row_check(self, iid: str, value: bool) -> None:
        uid = int(iid)
        (self.checked.add if value else self.checked.discard)(uid)
        self.table.tree.set(iid, "sel", CHECKED if value else UNCHECKED)

    def _toggle_row(self, event) -> None:
        if self.table.tree.identify_region(event.x, event.y) != "cell":
            return
        iid = self.table.tree.identify_row(event.y)
        if iid and self.table.tree.identify_column(event.x) == "#1":
            self._set_row_check(iid, int(iid) not in self.checked)
            self._update_count()

    def _toggle_selected(self, _event=None) -> None:
        for iid in self.table.tree.selection():
            self._set_row_check(iid, int(iid) not in self.checked)
        self._update_count()

    def _check_all(self, value: bool) -> None:
        for iid in self.table.tree.get_children():
            self._set_row_check(iid, value)
        self._update_count()

    def _load_issue_status(self, act: dict) -> None:
        """Marca quién ya tiene el certificado emitido (si el servicio lo permite)."""
        ws = self.app.ctx.ws()

        def load():
            return ws.list_issues(act["instance"])

        def done(issues):
            if issues is None or self.activity() is not act:
                return
            issued = {i["user"]["id"] for i in issues}
            self._issue_status = {s.id: ("Emitido" if s.id in issued else "Pendiente") for s in self.students}
            for s in self.students:
                if self.table.tree.exists(str(s.id)):
                    self.table.tree.set(str(s.id), "estado", self._issue_status[s.id])

        self.app.run_task(load, done, on_error=lambda e: None, quiet=True)

    def _output_dir(self) -> Path:
        base = Path(self.app.settings.output_dir or Path.home() / "Documents" / "Certificados")
        if not self.course:
            return base
        folder = safe_name(self.course.get("shortname") or self.course["fullname"])
        act = self.activity()
        if act and len(self.activities) > 1:
            folder += f" - {safe_name(act['name'])}"
        return base / folder

    def _generate(self) -> None:
        if not self.app.require_license():
            return
        act = self.activity()
        if not self.course or not act:
            messagebox.showwarning("Falta información", "Seleccione un curso con actividad de certificado.")
            return
        selected = [s for s in self.students if s.id in self.checked]
        if not selected:
            messagebox.showwarning("Sin estudiantes", "Marque al menos un estudiante.")
            return
        if self.dirty and not messagebox.askyesno(
                "Datos sin aplicar",
                "Cambió los datos del certificado pero no los aplicó al curso: los certificados saldrían con "
                "los datos anteriores.\n\n¿Generar de todos modos?"):
            self.tabs.set("1 · Plantilla y datos")
            return
        if act["cmid"] not in self.verified_cmids and not messagebox.askyesno(
                "Certificado sin verificar",
                "Aún no ha revisado la plantilla de este certificado en la pestaña «1 · Plantilla y vista "
                "previa».\n\n¿Desea generar de todos modos?"):
            self.tabs.set("1 · Plantilla y datos")
            return
        mode = MODES[self.mode.get()]
        pw_mode, pw_fixed = self.password.value()
        if mode != MODE_ADMIN and pw_mode == "fixed" and not pw_fixed:
            messagebox.showwarning("Falta la contraseña", "Escriba la contraseña fija de los estudiantes.")
            return

        signers = self._load_signers()
        if signers is None:
            return
        if not self.esign_on.get() and self.app.settings.esign_enabled:
            self.app.settings.esign_enabled = False
            self.app.settings.save()
        s = self.app.settings
        opts = GenerationOptions(cmid=act["cmid"], output_dir=self._output_dir(), mode=mode, signers=signers,
                                 password_mode=pw_mode, fixed_password=pw_fixed,
                                 skip_existing=bool(self.skip_existing.get()),
                                 delay_seconds=s.delay_seconds, verify_ssl=s.verify_ssl,
                                 expected_pages=self.course_data.get("applied", {}).get("pages"))
        self.cancel.clear()
        self.gen_log.clear()
        self.gen_progress.set(0)
        self.gen_log.write(f"Generando {len(selected)} certificados en: {opts.output_dir}")
        if signers:
            self.gen_log.write("Firma electrónica: " + ", ".join(x.label() for x in signers))
        log = lambda m: self.app.ui(self.gen_log.write, m)
        progress = lambda v: self.app.ui(self.gen_progress.set, v)
        labels = {"descargado": "✔ Descargado", "omitido": "⏩ Ya existía", "error": "✖ "}

        def on_row(row):
            def update():
                iid = str(row.student.id)
                if self.table.tree.exists(iid):
                    text = labels[row.status] + (row.detail if row.status == "error" else "")
                    if row.warning:
                        text += "  ⚠ revisar diseño"
                    self.table.tree.set(iid, "estado", text)
                    tag = "error" if row.status == "error" else "warning" if row.warning else "ok"
                    self.table.tree.item(iid, tags=(tag,))
            self.app.ui(update)

        def work():
            manager = self.app.ctx.manager() if mode != MODE_STUDENT else None
            # Tildes en los nombres (Moodle imprime el nombre tal como está guardado) y, si se entra
            # como estudiante, perfil completo
            renamed = complete_profiles(self.app.ctx.ws(), [x.username for x in selected], log,
                                        birthdates=mode != MODE_ADMIN)
            for student in selected:
                if student.username in renamed:
                    student.fullname = renamed[student.username]
                    self.app.ui(self._rename_row, student)
            if any(x.slot for x in signers):
                self._prepare_visible_signatures(opts, signers, log)
            return generate_certificates(s.base_url, manager, selected, opts, log, progress, on_row, self.cancel)

        def done(rows):
            ok = sum(r.status == "descargado" for r in rows)
            skipped = sum(r.status == "omitido" for r in rows)
            failed = len(rows) - ok - skipped
            review = sum(bool(r.warning) for r in rows)
            if messagebox.askyesno("Proceso terminado",
                                   f"Descargados: {ok}\nOmitidos: {skipped}\nCon error: {failed}\n"
                                   f"Para revisar el diseño: {review}\n\n"
                                   f"Se guardó un reporte CSV en la carpeta.\n¿Abrir la carpeta ahora?"):
                open_folder(opts.output_dir)

        def finished():
            self.gen_btn.configure(state="normal")
            self.gen_cancel.configure(state="disabled")

        if self.app.run_task(work, done, on_finally=finished):
            self.gen_btn.configure(state="disabled")
            self.gen_cancel.configure(state="normal")
