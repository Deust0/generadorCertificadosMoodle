"""Ventana del diseñador: arma una plantilla alineada con estilo, firmas y QR."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from ..moodle import Template
from ..services.designer import (BACKGROUND_COURSE, BACKGROUND_FILE, BACKGROUND_NONE, DEFAULT_PARAGRAPH, PRESETS,
                                 STYLES, TITLE_COLORS, DesignOptions, check_options)
from .widgets import PAD, fit_to_screen

PARAGRAPH_HELP = ("Use {{curso}}, {{duracion}}, {{ciudad}}, {{fecha}}, {{modalidad|minus}}… y <b>texto</b> "
                  "para negrita. El párrafo se reparte solo en líneas dentro de los márgenes.")


class DesignerDialog(ctk.CTkToplevel):
    """
    Pide las opciones del diseño. `on_accept(options, name, source_tid, target)` se llama
    al confirmar; la creación en Moodle la hace la vista (en segundo plano).
    """

    def __init__(self, master, *, selected: Template | None, course_tid_getter, on_accept):
        super().__init__(master)
        self.title("Diseñar plantilla de certificado")
        fit_to_screen(self, 720, 760, min_width=560, min_height=420)
        self.transient(master.winfo_toplevel())
        self.selected = selected
        self.course_tid_getter = course_tid_getter
        self.on_accept = on_accept
        self.background_file = ""

        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=PAD, pady=(PAD, 0))
        body.grid_columnconfigure(1, weight=1)
        row = 0

        def label(text, r, top=8):
            ctk.CTkLabel(body, text=text, anchor="w", font=("Segoe UI", 12, "bold")).grid(
                row=r, column=0, sticky="nw", pady=(top, 0), padx=(0, 10))

        # Modelo: rellena párrafo, firmas y nombre según las plantillas acordadas con el cliente
        label("Modelo", row)
        self.preset = ctk.CTkOptionMenu(body, values=["Personalizado"] + list(PRESETS), width=330,
                                        command=self._preset_changed)
        self.preset.set("Personalizado")
        self.preset.grid(row=row, column=1, sticky="w", pady=(8, 0))
        row += 1

        # Dónde
        label("Dónde", row)
        self.where = ctk.CTkSegmentedButton(body, values=["Crear plantilla nueva", "Rediseñar la seleccionada"],
                                            command=self._where_changed)
        self.where.set("Crear plantilla nueva")
        if not selected:
            self.where.configure(state="disabled")
        self.where.grid(row=row, column=1, sticky="w", pady=(8, 0))
        row += 1
        self.name = ctk.CTkEntry(body, placeholder_text="Nombre de la plantilla nueva")
        self.name.insert(0, "Certificado de capacitación")
        self.name.grid(row=row, column=1, sticky="ew", pady=(4, 0))
        row += 1

        # Estilo
        label("Estilo", row)
        names = [s.name for s in STYLES.values()]
        self.style = ctk.CTkOptionMenu(body, values=names, command=self._style_changed)
        self.style.set(names[0])
        self.style.grid(row=row, column=1, sticky="w", pady=(8, 0))
        row += 1
        self.style_help = ctk.CTkLabel(body, text="", anchor="w", justify="left", wraplength=520,
                                       text_color=("gray35", "gray70"))
        self.style_help.grid(row=row, column=1, sticky="ew")
        row += 1
        label("Color del título", row)
        self.color = ctk.CTkOptionMenu(body, values=list(TITLE_COLORS))
        self.color.set("Del estilo")
        self.color.grid(row=row, column=1, sticky="w", pady=(8, 0))
        row += 1

        # Fondo
        label("Fondo", row)
        self.bg_options = {}
        if selected:
            self.bg_options[f"El de la plantilla «{selected.name}»"] = (BACKGROUND_COURSE, "selected")
        self.bg_options["El del certificado del curso"] = (BACKGROUND_COURSE, "course")
        self.bg_options["Imagen desde un archivo…"] = (BACKGROUND_FILE, "")
        self.bg_options["Sin fondo"] = (BACKGROUND_NONE, "")
        self.background = ctk.CTkOptionMenu(body, values=list(self.bg_options), width=360,
                                            command=self._background_changed)
        self.background.set(next(iter(self.bg_options)))
        self.background.grid(row=row, column=1, sticky="w", pady=(8, 0))
        row += 1
        self.bg_label = ctk.CTkLabel(body, text="", anchor="w", text_color=("gray35", "gray70"))
        self.bg_label.grid(row=row, column=1, sticky="ew")
        row += 1

        # Textos
        def entry(text, value, r):
            label(text, r)
            e = ctk.CTkEntry(body)
            e.insert(0, value)
            e.grid(row=r, column=1, sticky="ew", pady=(8, 0))
            return e

        defaults = DesignOptions()
        self.intro = entry("Encabezado", defaults.intro, row); row += 1
        self.title_entry = entry("Título", defaults.title, row); row += 1
        self.recipient = entry("Antes del nombre", defaults.recipient_label, row); row += 1
        label("Párrafo", row)
        self.paragraph = ctk.CTkTextbox(body, height=110, wrap="word")
        self.paragraph.insert("1.0", DEFAULT_PARAGRAPH)
        self.paragraph.grid(row=row, column=1, sticky="ew", pady=(8, 0))
        row += 1
        ctk.CTkLabel(body, text=PARAGRAPH_HELP, anchor="w", justify="left", wraplength=520,
                     text_color=("gray35", "gray70"), font=("Segoe UI", 11)).grid(row=row, column=1, sticky="ew")
        row += 1
        self.place = entry("Lugar y fecha", defaults.place_date, row); row += 1

        # Elementos
        label("Incluir", row)
        checks = ctk.CTkFrame(body, fg_color="transparent")
        checks.grid(row=row, column=1, sticky="w", pady=(8, 0))
        self.chk = {}
        for key, text in (("id", "«CI: cédula» debajo del nombre (mismo tamaño)"),
                          ("representative", "Firma del representante legal, a la izquierda ({{representante}})"),
                          ("instructor", "Firma del instructor, a la derecha ({{profesor}})"),
                          ("qr", "Código QR de verificación (único por certificado)"),
                          ("code", "Código de verificación bajo el QR")):
            box = ctk.CTkCheckBox(checks, text=text)
            box.select()
            box.pack(anchor="w", pady=2)
            self.chk[key] = box
        row += 1

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=PAD, pady=PAD)
        ctk.CTkButton(bar, text="Cancelar", fg_color="gray50", width=100, command=self.destroy).pack(side="right")
        ctk.CTkButton(bar, text="🎨  Crear diseño", width=160, fg_color="#2E7D32", hover_color="#1B5E20",
                      command=self._accept).pack(side="right", padx=8)
        self._style_changed(names[0])
        self.after(100, self.focus)

    # ─── Eventos ──────────────────────────────────────────────────────────────
    def _preset_changed(self, value) -> None:
        if value not in PRESETS:
            return
        name, values = PRESETS[value]
        defaults = DesignOptions(**values)
        if str(self.name.cget("state")) == "normal":
            self.name.delete(0, "end")
            self.name.insert(0, name)
        self.paragraph.delete("1.0", "end")
        self.paragraph.insert("1.0", defaults.paragraph)
        self.place.delete(0, "end")
        self.place.insert(0, defaults.place_date)
        for key, flag in (("id", defaults.include_id), ("instructor", defaults.include_instructor),
                          ("representative", defaults.include_representative), ("qr", defaults.include_qr),
                          ("code", defaults.include_code)):
            (self.chk[key].select if flag else self.chk[key].deselect)()

    def _style_key(self) -> str:
        return next(k for k, s in STYLES.items() if s.name == self.style.get())

    def _style_changed(self, _value=None) -> None:
        self.style_help.configure(text=STYLES[self._style_key()].description)

    def _where_changed(self, value) -> None:
        self.name.configure(state="normal" if value == "Crear plantilla nueva" else "disabled")

    def _background_changed(self, value) -> None:
        kind, _ = self.bg_options[value]
        if kind == BACKGROUND_FILE:
            path = filedialog.askopenfilename(title="Imagen de fondo (A4 horizontal)", parent=self,
                                              filetypes=[("Imágenes", "*.png *.jpg *.jpeg"), ("Todos", "*.*")])
            self.background_file = path or ""
            self.bg_label.configure(text=Path(path).name if path else "No eligió ninguna imagen.")
        else:
            self.bg_label.configure(text="")

    def _accept(self) -> None:
        kind, origin = self.bg_options[self.background.get()]
        opts = DesignOptions(
            style=self._style_key(), title_color=TITLE_COLORS[self.color.get()],
            intro=self.intro.get(), title=self.title_entry.get(), recipient_label=self.recipient.get(),
            paragraph=self.paragraph.get("1.0", "end").strip(), place_date=self.place.get(),
            include_id=bool(self.chk["id"].get()), include_instructor=bool(self.chk["instructor"].get()),
            include_representative=bool(self.chk["representative"].get()),
            include_qr=bool(self.chk["qr"].get()), include_code=bool(self.chk["code"].get()),
            background=kind)
        if kind == BACKGROUND_FILE and self.background_file:
            try:
                opts.background_png = Path(self.background_file).read_bytes()
                opts.background_name = "fondo_" + Path(self.background_file).name.replace(" ", "_")
            except OSError as e:
                messagebox.showerror("Fondo", f"No se pudo leer la imagen: {e}", parent=self)
                return
        errors = check_options(opts)
        redesign = self.where.get() != "Crear plantilla nueva"
        name = self.name.get().strip()
        if not redesign and not name:
            errors.append("Escriba el nombre de la plantilla nueva.")
        source_tid = None
        if kind == BACKGROUND_COURSE:
            if origin == "selected":
                source_tid = self.selected.id if self.selected else None
            else:
                source_tid = self.course_tid_getter()
                if not source_tid:
                    errors.append("Para usar el fondo del certificado del curso, elija antes un curso con "
                                  "actividad de certificado.")
        if errors:
            messagebox.showwarning("Revise el diseño", "• " + "\n• ".join(errors), parent=self)
            return
        target = None
        if redesign:
            target = self.selected
            if origin == "course" and kind == BACKGROUND_COURSE:
                messagebox.showwarning("Fondo", "Al rediseñar la plantilla seleccionada se conserva su propio "
                                                "fondo; elija «El de la plantilla…» o una imagen.", parent=self)
                return
            if not messagebox.askyesno(
                    "Rediseñar plantilla",
                    f"Se borrarán todos los elementos de «{target.name}» (salvo el fondo, si lo conserva) y se "
                    "colocará el diseño nuevo.\n\nLos cursos que ya usan esta plantilla no cambian hasta que "
                    "vuelva a aplicarla.\n\n¿Continuar?", parent=self):
                return
        self.destroy()
        self.on_accept(opts, name, None if redesign else source_tid, target)
