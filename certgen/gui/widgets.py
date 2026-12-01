"""Componentes reutilizables de la interfaz."""

from __future__ import annotations

import os
import tempfile
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import customtkinter as ctk
from PIL import Image, ImageTk

try:
    import pymupdf
except ImportError:  # pragma: no cover
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None

PAD = 12
TITLE_FONT = ("Segoe UI", 22, "bold")
SUBTITLE_FONT = ("Segoe UI", 13)
SECTION_FONT = ("Segoe UI", 14, "bold")


# ─── Pantallas pequeñas o con escala alta (125 %, 150 %…) ─────────────────────
def work_area(win) -> tuple[int, int, int, int]:
    """Área útil de la pantalla en píxeles reales (sin la barra de tareas): x, y, ancho, alto."""
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):   # SPI_GETWORKAREA
            return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
    except Exception:
        pass
    return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight() - 48


def fit_to_screen(win, width: int, height: int, min_width: int = 0, min_height: int = 0,
                  maximize_if_small: bool = False) -> None:
    """
    Tamaño de ventana en unidades de la app (CustomTkinter las multiplica por la escala de
    Windows) recortado para que quepa en la pantalla, y centrado. Con escala 150 % una pantalla
    de 1920×1080 ofrece solo 1280×690 unidades: sin esto la ventana se sale por abajo.
    """
    scale = ctk.ScalingTracker.get_window_scaling(win) or 1.0
    x0, y0, aw, ah = work_area(win)
    avail_w, avail_h = int(aw / scale) - 16, int(ah / scale) - 40   # bordes y barra de título
    w, h = min(width, avail_w), min(height, avail_h)
    win.minsize(min(min_width, w), min(min_height, h))
    left = x0 + max(0, (aw - int(w * scale)) // 2)
    top = y0 + max(0, (ah - int((h + 32) * scale)) // 2)
    win.geometry(f"{w}x{h}+{left}+{top}")
    if maximize_if_small and (w < width or h < height):
        try:
            win.after(0, lambda: win.state("zoomed"))
        except Exception:
            pass


def auto_wrap(label: ctk.CTkLabel, start: int = 280) -> ctk.CTkLabel:
    """El texto del label se reparte según el ancho que tenga en cada momento."""
    label.configure(wraplength=start)

    def resize(_event) -> None:
        # Se mide el ancho que el diseño le asigna al label (no el del texto, que depende del
        # propio ajuste de línea y haría un ciclo sin fin).
        width = label.winfo_width()
        if width <= 1:
            return
        scale = ctk.ScalingTracker.get_widget_scaling(label) or 1.0
        wrap = max(120, int(width / scale) - 12)
        if abs(wrap - int(label.cget("wraplength"))) > 4:
            label.configure(wraplength=wrap)

    label.bind("<Configure>", resize, add="+")
    return label


class FitScroll(ctk.CTkFrame):
    """
    Contenedor que se comporta como un marco normal mientras el contenido cabe (las filas y
    columnas con peso se estiran) y muestra barras de desplazamiento cuando no cabe.
    Lo que va dentro se coloca en `.inner`.
    """

    def __init__(self, master, min_width: int = 820, **kw):
        kw.setdefault("fg_color", "transparent")
        super().__init__(master, **kw)
        self.min_width = min_width   # por debajo de este ancho aparece la barra horizontal
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vbar = ctk.CTkScrollbar(self, orientation="vertical", command=self.canvas.yview)
        self.hbar = ctk.CTkScrollbar(self, orientation="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)
        self.inner = ctk.CTkFrame(self.canvas, fg_color="transparent", corner_radius=0)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda _e: self._fit())
        self.inner.bind("<Configure>", lambda _e: self._fit())
        self.canvas.bind_all("<MouseWheel>", self._wheel, add="+")
        self._paint()
        self._last_req = (0, 0)
        self.after(200, self._watch)

    def _watch(self) -> None:
        # Tk no avisa cuando el contenido pide más (o menos) espacio: se revisa cada poco.
        try:
            req = (self.inner.winfo_reqwidth(), self.inner.winfo_reqheight())
            if req != self._last_req:
                self._last_req = req
                self._fit()
            self.after(250, self._watch)
        except tk.TclError:
            pass   # ventana cerrada

    def _paint(self) -> None:
        color = self._apply_appearance_mode(ctk.ThemeManager.theme["CTk"]["fg_color"])
        self.canvas.configure(bg=color)

    def _set_appearance_mode(self, mode_string):   # cambio de tema claro/oscuro
        super()._set_appearance_mode(mode_string)
        self._paint()

    def _fit(self) -> None:
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        if cw <= 1 or ch <= 1:
            return
        # El ancho no sigue al pedido por el contenido: los textos que se ajustan al ancho lo
        # agrandarían y nunca volverían a angostarse. Se usa el visible, con un mínimo fijo.
        rw = int(self.min_width * (ctk.ScalingTracker.get_widget_scaling(self) or 1.0))
        rh = self.inner.winfo_reqheight()
        w, h = max(cw, rw), max(ch, rh)
        self.canvas.itemconfigure(self._win, width=w, height=h)
        self.canvas.configure(scrollregion=(0, 0, w, h))
        for bar, needed, opts in ((self.vbar, rh > ch, {"row": 0, "column": 1, "sticky": "ns"}),
                                  (self.hbar, rw > cw, {"row": 1, "column": 0, "sticky": "ew"})):
            if needed and not bar.winfo_ismapped():
                bar.grid(**opts)
            elif not needed and bar.winfo_ismapped():
                bar.grid_forget()
        if rh <= ch:
            self.canvas.yview_moveto(0)
        if rw <= cw:
            self.canvas.xview_moveto(0)

    def _wheel(self, event) -> None:
        if not self.winfo_ismapped() or self.canvas.yview() == (0.0, 1.0):
            return
        widget = event.widget
        if not isinstance(widget, tk.Misc) or not str(widget).startswith(str(self.canvas)):
            return
        # Si el puntero está sobre algo que se desplaza solo (tabla, registro, lista), lo dejamos.
        while widget is not None and widget is not self.inner:
            if isinstance(widget, ctk.CTkScrollableFrame):
                if widget._parent_canvas.yview() != (0.0, 1.0):
                    return
            elif isinstance(widget, (tk.Text, ttk.Treeview, tk.Listbox)):
                if widget.yview() != (0.0, 1.0):
                    return
            widget = getattr(widget, "master", None)
        self.canvas.yview_scroll(-int(event.delta / 40) or (-1 if event.delta > 0 else 1), "units")


def add_reveal(entry: ctk.CTkEntry, mask: str = "•") -> ctk.CTkButton:
    """Ojito dentro de un campo de contraseña para mostrar u ocultar lo escrito."""
    def toggle() -> None:
        hidden = entry.cget("show") == mask
        entry.configure(show="" if hidden else mask)
        button.configure(text="🙈" if hidden else "👁")

    button = ctk.CTkButton(entry, text="👁", width=26, height=22, fg_color="transparent",
                           hover_color=("gray80", "gray30"), text_color=("gray20", "gray85"),
                           font=("Segoe UI Emoji", 12), command=toggle)
    button.place(relx=1.0, x=-3, rely=0.5, anchor="e")
    return button


class Section(ctk.CTkFrame):
    """Tarjeta con título para agrupar controles."""

    def __init__(self, master, title: str, subtitle: str = "", **kw):
        super().__init__(master, corner_radius=10, **kw)
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self, text=title, font=SECTION_FONT, anchor="w").grid(
            row=0, column=0, sticky="ew", padx=PAD, pady=(PAD, 0))
        if subtitle:
            auto_wrap(ctk.CTkLabel(self, text=subtitle, anchor="w", justify="left",
                                   text_color=("gray35", "gray70"))).grid(row=1, column=0, sticky="ew", padx=PAD)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=2, column=0, sticky="nsew", padx=PAD, pady=PAD)
        self.grid_rowconfigure(2, weight=1)


class LogBox(ctk.CTkTextbox):
    """Registro de actividad de solo lectura."""

    def __init__(self, master, **kw):
        kw.setdefault("height", 140)
        super().__init__(master, font=("Consolas", 12), wrap="word", **kw)
        self.configure(state="disabled")

    def write(self, message: str) -> None:
        self.configure(state="normal")
        self.insert("end", f"{datetime.now():%H:%M:%S}  {message}\n")
        self.see("end")
        self.configure(state="disabled")

    def clear(self) -> None:
        self.configure(state="normal")
        self.delete("1.0", "end")
        self.configure(state="disabled")


class Table(ctk.CTkFrame):
    """ttk.Treeview con barra de desplazamiento y estilos acordes al tema."""

    def __init__(self, master, columns: list[tuple[str, str, int]], height: int = 10, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(self, columns=[c[0] for c in columns], show="headings",
                                 height=height, style="App.Treeview")
        for key, label, width in columns:
            self.tree.heading(key, text=label)
            # Anchos base algo menores: las columnas anchas se estiran hasta llenar la tabla
            self.tree.column(key, width=width if width <= 120 else int(width * 0.7), minwidth=40,
                             stretch=width > 120)
        scroll = ctk.CTkScrollbar(self, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.tag_configure("error", foreground="#C62828")
        self.tree.tag_configure("warning", foreground="#B26A00")
        self.tree.tag_configure("ok", foreground="#2E7D32")

    def clear(self) -> None:
        self.tree.delete(*self.tree.get_children())

    def add(self, values, iid=None, tags=()) -> str:
        return self.tree.insert("", "end", iid=iid, values=values, tags=tags)


def apply_table_style(mode: str) -> None:
    dark = mode.lower() == "dark"
    style = ttk.Style()
    style.theme_use("clam")
    bg, fg, head_bg, sel = (("#2b2b2b", "#e6e6e6", "#3a3a3a", "#1f6aa5") if dark
                            else ("#ffffff", "#1a1a1a", "#e8edf3", "#cfe3f7"))
    style.configure("App.Treeview", background=bg, fieldbackground=bg, foreground=fg,
                    rowheight=26, font=("Segoe UI", 10), borderwidth=0)
    style.configure("App.Treeview.Heading", background=head_bg, foreground=fg,
                    font=("Segoe UI", 10, "bold"), relief="flat")
    style.map("App.Treeview", background=[("selected", sel)],
              foreground=[("selected", "#ffffff" if dark else "#0b2540")])


class PdfPreview(ctk.CTkFrame):
    """Muestra un PDF (en memoria) como imagen, con navegación de páginas."""

    def __init__(self, master, **kw):
        super().__init__(master, corner_radius=10, **kw)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._pdf: bytes | None = None
        self._pages: list[Image.Image] = []
        self._page = 0
        self._title = ""

        # tk.Label simple: CTkImage falla al reemplazar imágenes con frecuencia
        self.canvas = tk.Label(self, text="La vista previa del certificado aparecerá aquí",
                               bg="#5f6368", fg="#f1f3f4", font=("Segoe UI", 12), bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=PAD, pady=PAD)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=PAD, pady=(0, PAD))
        bar.grid_columnconfigure(1, weight=1)
        self.prev_btn = ctk.CTkButton(bar, text="◀", width=36, command=lambda: self._go(-1))
        self.prev_btn.grid(row=0, column=0)
        self.info = ctk.CTkLabel(bar, text="")
        self.info.grid(row=0, column=1)
        self.next_btn = ctk.CTkButton(bar, text="▶", width=36, command=lambda: self._go(1))
        self.next_btn.grid(row=0, column=2, padx=(0, 8))
        self.open_btn = ctk.CTkButton(bar, text="Abrir en visor PDF", width=140,
                                      command=self.open_external, state="disabled")
        self.open_btn.grid(row=0, column=3)
        self._image = None
        self._resize_job = None
        self.canvas.bind("<Configure>", self._on_resize)

    def _on_resize(self, _event=None) -> None:
        # Re-escala con un pequeño retraso para no recalcular en cada píxel del arrastre
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(120, self._render)

    def show_pdf(self, data: bytes, title: str = "") -> None:
        self._pdf, self._title, self._page, self._pages = data, title, 0, []
        self.open_btn.configure(state="normal")
        if pymupdf is None:
            self.canvas.configure(image="", text="Vista previa no disponible: use 'Abrir en visor PDF'.")
            return
        doc = pymupdf.open(stream=data, filetype="pdf")
        for page in doc:
            pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
            self._pages.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
        doc.close()
        self._render()

    def clear(self, message: str = "La vista previa del certificado aparecerá aquí") -> None:
        self._pdf, self._pages = None, []
        self.open_btn.configure(state="disabled")
        self.info.configure(text="")
        self._image = None
        self.canvas.configure(image="", text=message)

    def _go(self, step: int) -> None:
        if self._pages:
            self._page = max(0, min(len(self._pages) - 1, self._page + step))
            self._render()

    def _render(self) -> None:
        if not self._pages:
            return
        img = self._pages[self._page]
        max_w = max(self.canvas.winfo_width() - 16, 200)
        max_h = max(self.canvas.winfo_height() - 16, 150)
        scale = min(max_w / img.width, max_h / img.height)
        size = (max(int(img.width * scale), 1), max(int(img.height * scale), 1))
        self._image = ImageTk.PhotoImage(img.resize(size, Image.LANCZOS), master=self.canvas)
        self.canvas.configure(image=self._image, text="")
        # El título se acorta para que no se monte sobre los botones de la barra
        room = max(20, (self.winfo_width() - 330) // 7)
        title = self._title if len(self._title) <= room else self._title[:room - 1].rstrip() + "…"
        self.info.configure(text=f"{title}   ·   página {self._page + 1} de {len(self._pages)}")

    def open_external(self) -> None:
        if not self._pdf:
            return
        fd, path = tempfile.mkstemp(prefix="vista_previa_", suffix=".pdf")
        with os.fdopen(fd, "wb") as f:
            f.write(self._pdf)
        os.startfile(path)  # noqa: S606 - Windows


def open_folder(path) -> None:
    os.makedirs(path, exist_ok=True)
    os.startfile(path)  # noqa: S606 - Windows


class PasswordRule(ctk.CTkFrame):
    """Selector: contraseña = cédula | contraseña fija."""

    def __init__(self, master, label: str = "Contraseña de los estudiantes:", **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.mode = tk.StringVar(value="cedula")
        ctk.CTkLabel(self, text=label).grid(row=0, column=0, padx=(0, 8))
        ctk.CTkRadioButton(self, text="Igual a la cédula", variable=self.mode, value="cedula",
                           command=self._toggle).grid(row=0, column=1, padx=4)
        ctk.CTkRadioButton(self, text="Contraseña fija:", variable=self.mode, value="fixed",
                           command=self._toggle).grid(row=0, column=2, padx=4)
        self.entry = ctk.CTkEntry(self, width=160, show="•", state="disabled")
        self.entry.grid(row=0, column=3, padx=4)
        add_reveal(self.entry)

    def _toggle(self) -> None:
        self.entry.configure(state="normal" if self.mode.get() == "fixed" else "disabled")

    def value(self) -> tuple[str, str]:
        return self.mode.get(), self.entry.get()
