"""Formulario dinámico con los datos variables de la plantilla seleccionada."""

from __future__ import annotations

import calendar
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
from PIL import ImageTk

from ..services.signature_image import SignatureError, prepare_signature, thumbnail
from ..services.variables import (DATE_FORMATS, DURATION_UNITS, KIND_CHOICE, KIND_DATE, KIND_DATE_RANGE,
                                  KIND_DURATION, KIND_IMAGE, VarSpec, clean_value, format_date,
                                  format_date_range, format_duration, validate_value)
from .widgets import PAD

ERROR_BORDER = "#C62828"
MONTH_NAMES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
               "Septiembre", "Octubre", "Noviembre", "Diciembre"]

TEMPLATE_HELP = """Cómo agregar datos variables a una plantilla

En Moodle, edite la plantilla del sitio y, en un elemento «Texto», escriba los
marcadores entre llaves dobles donde deba ir cada dato:

    Otorgado en {{ciudad}}, el {{fecha}}, por {{institucion}}.
    Curso de {{duracion}}, modalidad {{modalidad|minus}}.
    Instructor: {{profesor|mayus}}

Variables reconocidas (con su control especial en la app):
    {{curso}}  {{ciudad}}  {{fecha}}  {{fecha_emision}}  {{institucion}}  {{duracion}}
    {{modalidad}}  {{profesor}}  {{cargo_profesor}}  {{representante}}  {{cargo_representante}}
    Sinónimos aceptados: {{docente}}, {{instructor}}, {{teacher}}, {{horas}}, {{empresa}}…

Firmas manuscritas: agregue un elemento «Imagen» y llámelo firma_profesor o
firma_representante (en «Nombre del elemento»). La app mostrará un botón para elegir
la imagen de la firma, le quitará el fondo blanco y la subirá al aplicar.

Cualquier otro nombre, por ejemplo {{horario}} o {{lugar}}, aparece como campo de
texto libre. Si empieza por «fecha» ({{fecha_inicio}}), se muestra como fecha.

Filtros opcionales:  {{profesor|mayus}}  {{modalidad|minus}}  {{ciudad|titulo}}  {{x|oracion}}

Recomendaciones de diseño:
  • Use elementos «Texto» con punto de referencia «Centro» para textos centrados.
  • Dé a los párrafos largos un «Ancho» en mm para que se repartan en líneas.
  • Deje espacio debajo de los textos con variables: la app reduce la letra si hace
    falta, pero nunca por debajo del 60 % del tamaño original.

La plantilla del sitio no se modifica: la app la copia al curso y allí coloca los datos.
"""


class _Field:
    def __init__(self, spec: VarSpec, frame, widgets: list, getter, setter, error_label):
        self.spec, self.frame, self.widgets = spec, frame, widgets
        self.getter, self.setter, self.error_label = getter, setter, error_label

    def mark(self, message: str | None) -> None:
        self.error_label.configure(text=message or "")
        for w in self.widgets:
            if isinstance(w, (ctk.CTkEntry, ctk.CTkComboBox)):
                w.configure(border_color=ERROR_BORDER if message else ("#979DA2", "#565B5E"))


class VariablesForm(ctk.CTkFrame):
    """
    Construye un campo por variable detectada. `values()` devuelve los textos ya
    formateados para la plantilla; `inputs()` lo que el usuario escribió (para guardar).
    """

    def __init__(self, master, on_change=None, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.grid_columnconfigure(0, weight=1)
        self.fields: dict[str, _Field] = {}
        self.on_change = on_change
        self.empty = ctk.CTkLabel(self, text="Seleccione una plantilla para ver sus datos variables.",
                                  text_color=("gray40", "gray65"), justify="left", wraplength=320, anchor="w")
        self.empty.grid(row=0, column=0, sticky="ew")

    # ─── Construcción ─────────────────────────────────────────────────────────
    def build(self, specs: list[VarSpec], inputs: dict, defaults: dict | None = None) -> None:
        for child in self.winfo_children():
            if child is not self.empty:
                child.destroy()
        self.fields = {}
        if not specs:
            self.empty.configure(text="Esta plantilla no tiene datos variables ({{ciudad}}, {{fecha}}…). "
                                      "Pulse «¿Cómo agregar variables?» para ver cómo crearlos.")
            self.empty.grid()
            return
        self.empty.grid_remove()
        for row, spec in enumerate(specs, start=1):
            frame = ctk.CTkFrame(self, fg_color="transparent")
            frame.grid(row=row, column=0, sticky="ew", pady=(0, 6))
            frame.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(frame, text=f"{spec.label}  ·  {{{{{spec.key}}}}}", anchor="w",
                         font=("Segoe UI", 12, "bold")).grid(row=0, column=0, sticky="ew")
            body = ctk.CTkFrame(frame, fg_color="transparent")
            body.grid(row=1, column=0, sticky="ew")
            error = ctk.CTkLabel(frame, text="", text_color=ERROR_BORDER, anchor="w", justify="left",
                                 wraplength=320, font=("Segoe UI", 11))
            error.grid(row=2, column=0, sticky="ew")
            builder = {KIND_DATE: self._date, KIND_DURATION: self._duration,
                       KIND_CHOICE: self._choice, KIND_IMAGE: self._image,
                       KIND_DATE_RANGE: self._date_range}.get(spec.kind, self._text)
            widgets, getter, setter = builder(body, spec)
            field = _Field(spec, frame, widgets, getter, setter, error)
            initial = inputs.get(spec.key) or (defaults or {}).get(spec.key) or spec.default
            if initial:
                try:
                    setter(initial)
                except Exception:  # dato guardado con otro formato: se ignora
                    pass
            self.fields[spec.key] = field

    def _changed(self, *_):
        if self.on_change:
            self.on_change()

    def _text(self, body, spec: VarSpec):
        body.grid_columnconfigure(0, weight=1)
        entry = ctk.CTkEntry(body, placeholder_text=spec.hint)
        entry.grid(row=0, column=0, sticky="ew")
        entry.bind("<KeyRelease>", self._changed)

        def set_value(v):
            entry.delete(0, "end")
            entry.insert(0, str(v))
        return [entry], (lambda: entry.get()), set_value

    def _choice(self, body, spec: VarSpec):
        body.grid_columnconfigure(0, weight=1)
        combo = ctk.CTkComboBox(body, values=list(spec.choices), command=self._changed)
        combo.set(spec.choices[0] if spec.choices else "")
        combo.grid(row=0, column=0, sticky="ew")
        combo.bind("<KeyRelease>", self._changed)
        return [combo], (lambda: combo.get()), (lambda v: combo.set(str(v)))

    def _duration(self, body, spec: VarSpec):
        amount = ctk.CTkEntry(body, width=80, placeholder_text="40")
        amount.grid(row=0, column=0)
        unit = ctk.CTkOptionMenu(body, values=list(DURATION_UNITS), width=110, command=self._changed)
        unit.grid(row=0, column=1, padx=6)
        amount.bind("<KeyRelease>", self._changed)

        def get():
            return {"cantidad": amount.get(), "unidad": unit.get()}

        def set_value(v):
            if isinstance(v, dict):
                amount.delete(0, "end")
                amount.insert(0, str(v.get("cantidad", "")))
                if v.get("unidad") in DURATION_UNITS:
                    unit.set(v["unidad"])
        return [amount, unit], get, set_value

    def _image(self, body, spec: VarSpec):
        """Imagen de firma: archivo del equipo, miniatura y opción de quitar el fondo."""
        state = {"archivo": ""}
        body.grid_columnconfigure(1, weight=1)
        thumb = tk.Label(body, text="(sin imagen)", bg="white", fg="gray40", width=26, height=4,
                         relief="solid", bd=1)
        thumb.grid(row=0, column=0, rowspan=3, sticky="w")
        name = ctk.CTkLabel(body, text="", anchor="w", wraplength=150, font=("Segoe UI", 11))
        name.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        clean = ctk.CTkCheckBox(body, text="Quitar fondo blanco", command=self._changed)
        clean.select()
        clean.grid(row=2, column=1, sticky="w", padx=(8, 0))
        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=2)

        def show(path: str):
            state["archivo"] = path
            img = thumbnail(path) if path else None
            if img:
                photo = ImageTk.PhotoImage(img)
                thumb.configure(image=photo, text="", width=img.width, height=img.height)
                thumb.image = photo
            else:
                thumb.configure(image="", text="(sin imagen)", width=26, height=4)
                thumb.image = None
            name.configure(text=Path(path).name if path else "Si no elige una, se mantiene la de la plantilla.")

        def choose():
            path = filedialog.askopenfilename(
                title=f"Imagen para «{spec.label}»", parent=self,
                filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff"), ("Todos", "*.*")])
            if path:
                show(path)
                self._changed()

        ctk.CTkButton(buttons, text="Elegir imagen…", width=110, height=26, command=choose).pack(side="left")
        ctk.CTkButton(buttons, text="Quitar", width=60, height=26, fg_color="gray50",
                      command=lambda: (show(""), self._changed())).pack(side="left", padx=4)

        def get():
            return {"archivo": state["archivo"], "limpiar": bool(clean.get())}

        def set_value(v):
            if isinstance(v, dict):
                if v.get("limpiar") is False:
                    clean.deselect()
                path = v.get("archivo", "")
                show(path if path and Path(path).is_file() else "")
        return [], get, set_value

    def _day_picker(self, parent, row: int, label: str):
        """Día / mes / año en una fila. Devuelve (widgets, get, set)."""
        today = date.today()
        ctk.CTkLabel(parent, text=label, width=48, anchor="w").grid(row=row, column=0, sticky="w")
        day = ctk.CTkOptionMenu(parent, values=[str(d) for d in range(1, 32)], width=60, command=self._changed)
        month = ctk.CTkOptionMenu(parent, values=MONTH_NAMES, width=120, command=self._changed)
        year = ctk.CTkOptionMenu(parent, values=[str(y) for y in range(today.year - 5, today.year + 3)], width=80,
                                 command=self._changed)
        day.grid(row=row, column=1, pady=2)
        month.grid(row=row, column=2, padx=4, pady=2)
        year.grid(row=row, column=3, pady=2)

        def get() -> date:
            y, m, d = int(year.get()), MONTH_NAMES.index(month.get()) + 1, int(day.get())
            if d > calendar.monthrange(y, m)[1]:
                raise ValueError(f"{MONTH_NAMES[m - 1]} de {y} no tiene {d} días.")
            return date(y, m, d)

        def set_value(d: date):
            if str(d.year) not in year.cget("values"):
                year.configure(values=sorted(set(year.cget("values")) | {str(d.year)}))
            day.set(str(d.day))
            month.set(MONTH_NAMES[d.month - 1])
            year.set(str(d.year))

        set_value(today)
        return [day, month, year], get, set_value

    def _date_range(self, body, spec: VarSpec):
        """Desde – hasta. Si ambas fechas son iguales se escribe «el 11 de julio de 2026»."""
        _, get_from, set_from = self._day_picker(body, 0, "Desde")
        _, get_to, set_to = self._day_picker(body, 1, "Hasta")
        hint = ctk.CTkLabel(body, text="", anchor="w", text_color=("gray35", "gray70"), font=("Segoe UI", 11))
        hint.grid(row=2, column=0, columnspan=4, sticky="w")

        def get():
            return {"desde": get_from(), "hasta": get_to()}

        def set_value(v):
            if isinstance(v, dict) and v.get("desde") and v.get("hasta"):
                set_from(date.fromisoformat(v["desde"]))
                set_to(date.fromisoformat(v["hasta"]))
                self._changed()

        def preview(*_):
            try:
                hint.configure(text="Se escribirá: «" + format_date_range(get_from(), get_to()) + "»")
            except ValueError as e:
                hint.configure(text=str(e))

        for widget in body.grid_slaves():
            if isinstance(widget, ctk.CTkOptionMenu):
                widget.configure(command=lambda *_: (preview(), self._changed()))
        preview()
        return [], get, set_value

    def _date(self, body, spec: VarSpec):
        today = date.today()
        day = ctk.CTkOptionMenu(body, values=[str(d) for d in range(1, 32)], width=60, command=self._changed)
        month = ctk.CTkOptionMenu(body, values=MONTH_NAMES, width=120, command=self._changed)
        year = ctk.CTkOptionMenu(body, values=[str(y) for y in range(today.year - 5, today.year + 3)],
                                 width=80, command=self._changed)
        fmt = ctk.CTkOptionMenu(body, values=list(DATE_FORMATS), width=210, command=self._changed)
        day.set(str(today.day))
        month.set(MONTH_NAMES[today.month - 1])
        year.set(str(today.year))
        fmt.set(next(iter(DATE_FORMATS)))
        day.grid(row=0, column=0)
        month.grid(row=0, column=1, padx=4)
        year.grid(row=0, column=2)
        ctk.CTkButton(body, text="Hoy", width=44, fg_color="transparent", border_width=1,
                      text_color=("gray10", "gray90"),
                      command=lambda: set_value({"fecha": date.today().isoformat(), "formato": fmt.get()})
                      ).grid(row=0, column=3, padx=4)
        fmt.grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 0))

        def get():
            return {"dia": day.get(), "mes": MONTH_NAMES.index(month.get()) + 1,
                    "anio": year.get(), "formato": fmt.get()}

        def set_value(v):
            if isinstance(v, dict) and v.get("fecha"):
                d = date.fromisoformat(v["fecha"])
                if str(d.year) not in year.cget("values"):
                    year.configure(values=sorted(set(year.cget("values")) | {str(d.year)}))
                day.set(str(d.day))
                month.set(MONTH_NAMES[d.month - 1])
                year.set(str(d.year))
                if v.get("formato") in DATE_FORMATS:
                    fmt.set(v["formato"])
                self._changed()
        return [day, month, year, fmt], get, set_value

    # ─── Lectura y validación ─────────────────────────────────────────────────
    def collect(self) -> tuple[dict[str, str], dict, list[str]]:
        """
        Devuelve (valores formateados, entradas para guardar, errores).
        Las firmas quedan en `self.images` (clave → (archivo, quitar fondo)), no en los valores.
        """
        values, inputs, errors = {}, {}, []
        self.images: dict[str, tuple[str, bool]] = {}
        for key, field in self.fields.items():
            try:
                raw = field.getter()
            except ValueError as e:       # fecha imposible en un selector de rango
                message = f"«{field.spec.label}»: {e}"
                field.mark(message)
                errors.append(message)
                continue
            message = None
            if field.spec.kind == KIND_IMAGE:
                inputs[key] = raw
                if raw["archivo"]:
                    try:
                        prepare_signature(raw["archivo"], key, remove_background=raw["limpiar"])
                        self.images[key] = (raw["archivo"], raw["limpiar"])
                    except SignatureError as e:
                        message = f"«{field.spec.label}»: {e}"
                field.mark(message)
                if message:
                    errors.append(message)
                continue
            try:
                if field.spec.kind == KIND_DATE_RANGE:
                    period = raw    # puede lanzar ValueError con fechas imposibles
                    value = format_date_range(period["desde"], period["hasta"])
                    inputs[key] = {"desde": period["desde"].isoformat(), "hasta": period["hasta"].isoformat()}
                elif field.spec.kind == KIND_DATE:
                    y, m, d = int(raw["anio"]), int(raw["mes"]), int(raw["dia"])
                    if d > calendar.monthrange(y, m)[1]:
                        raise ValueError(f"{MONTH_NAMES[m - 1]} de {y} no tiene {d} días.")
                    chosen = date(y, m, d)
                    value = format_date(chosen, raw["formato"])
                    inputs[key] = {"fecha": chosen.isoformat(), "formato": raw["formato"]}
                elif field.spec.kind == KIND_DURATION:
                    if not clean_value(raw["cantidad"]):
                        raise ValueError(f"«{field.spec.label}» es obligatorio.")
                    value = format_duration(raw["cantidad"], raw["unidad"])
                    inputs[key] = raw
                else:
                    value = clean_value(raw)
                    inputs[key] = value
                message = validate_value(field.spec, value)
            except ValueError as e:
                value, message = "", str(e)
            field.mark(message)
            if message:
                errors.append(message)
            else:
                values[key] = value
        return values, inputs, errors

    def image_summary(self) -> list[str]:
        return [f"{self.fields[k].spec.label}: {Path(v[0]).name}" for k, v in getattr(self, "images", {}).items()]

    def preview_lines(self) -> str:
        values, _, _ = self.collect()
        return "\n".join(f"{self.fields[k].spec.label}: {v}" for k, v in values.items())
