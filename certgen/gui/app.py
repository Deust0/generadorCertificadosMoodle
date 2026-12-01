"""Ventana principal: navegación lateral, ejecución de tareas en segundo plano."""

from __future__ import annotations

import queue
import sys
import threading
import traceback
from pathlib import Path
from tkinter import messagebox
from typing import Any, Callable

import customtkinter as ctk

from .. import __version__, licensing
from ..config import Settings
from ..context import AppContext
from ..moodle import MoodleError
from .widgets import FitScroll, apply_table_style, fit_to_screen


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        self.ctx = AppContext(self.settings)
        self.courses: list[dict] = []
        self._course_listeners: list[Callable[[list[dict]], None]] = []
        self._ui_queue: queue.Queue = queue.Queue()
        self._pending: list[tuple] = []
        self.busy = False
        self.license: licensing.LicenseStatus | None = None

        self.title(f"Generador de Certificados Moodle  ·  v{__version__}")
        # Cabe en la pantalla también con escala de Windows 125 %/150 % (si no, se maximiza)
        fit_to_screen(self, 1280, 800, min_width=900, min_height=560, maximize_if_small=True)
        self._set_icon()
        apply_table_style(ctk.get_appearance_mode())

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        # Si la vista no cabe (pantalla pequeña o letra grande), aparecen barras de desplazamiento
        self.scroller = FitScroll(self)
        self.scroller.grid(row=0, column=1, sticky="nsew", padx=(16, 4), pady=(16, 4))
        self.content = self.scroller.inner
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        from .views.certificates import CertificatesView
        from .views.connection import ConnectionView
        from .views.users import UsersView
        self.views = {
            "conexion": ConnectionView(self.content, self),
            "usuarios": UsersView(self.content, self),
            "certificados": CertificatesView(self.content, self),
        }
        self.after(50, self._drain_ui_queue)

        if self.settings.ws_token and self.settings.admin_user:
            self.show("certificados")
        else:
            self.show("conexion")
        # Nada se conecta a Moodle hasta validar la licencia
        self.after(150, self._license_gate)

    # ─── Licencia ─────────────────────────────────────────────────────────────
    def _license_gate(self) -> None:
        status = licensing.check()
        if status.valid:
            self._license_ready(status)
        else:
            self._open_license(status, required=True)

    def _license_ready(self, status: licensing.LicenseStatus) -> None:
        self.license = status
        self._show_license_label()
        if status.expiring_soon:
            messagebox.showwarning("Licencia por vencer", f"{status.message}\nQuedan {status.days_left} días: "
                                                          "solicite su código de renovación.")
        if self.settings.ws_token and self.settings.admin_user and not self.courses:
            self.reload_courses(silent=True)
        self.show(getattr(self, "current_view", "certificados"))

    def _show_license_label(self) -> None:
        status = self.license
        if not status:
            return
        warn = status.expiring_soon
        self.license_btn.configure(text=f"🔑  Licencia hasta {status.expires:%d/%m/%Y}" if status.valid
                                   else "🔑  Licencia vencida",
                                   text_color=("#B26A00" if warn else ("gray20", "gray80")) if status.valid
                                   else "#C62828")

    def _open_license(self, status: licensing.LicenseStatus | None = None, required: bool = False) -> None:
        from .license_dialog import LicenseDialog

        def closed(final: licensing.LicenseStatus) -> None:
            if final.valid:
                self._license_ready(final)
            elif required:
                self.destroy()
        LicenseDialog(self, status or licensing.check(), closed, required=required)

    def require_license(self) -> bool:
        """Revalida antes de una tarea importante (por si venció con la app abierta)."""
        status = licensing.check()
        self.license = status
        self._show_license_label()
        if not status.valid:
            messagebox.showwarning("Licencia", status.message)
            self._open_license(status)
        return status.valid

    def _set_icon(self) -> None:
        # En el .exe los recursos viven en la carpeta temporal de PyInstaller (_MEIPASS)
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
        icon = base / "assets" / "icon.ico"
        if icon.exists():
            try:
                self.iconbitmap(str(icon))
            except Exception:
                pass

    # ─── Navegación ───────────────────────────────────────────────────────────
    def _build_sidebar(self) -> None:
        bar = ctk.CTkFrame(self, width=230, corner_radius=0)
        bar.grid(row=0, column=0, sticky="nsw")
        bar.grid_rowconfigure(6, weight=1)
        ctk.CTkLabel(bar, text="🎓 Certificados", font=("Segoe UI", 20, "bold")).grid(
            row=0, column=0, padx=20, pady=(24, 4), sticky="w")
        ctk.CTkLabel(bar, text="Moodle · customcert", text_color=("gray40", "gray65")).grid(
            row=1, column=0, padx=20, pady=(0, 20), sticky="w")

        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        items = [("certificados", "📄  Generar certificados"),
                 ("usuarios", "👥  Usuarios y matrícula"),
                 ("conexion", "⚙  Conexión")]
        for i, (key, label) in enumerate(items, start=2):
            btn = ctk.CTkButton(bar, text=label, anchor="w", height=40, corner_radius=8,
                                fg_color="transparent", text_color=("gray10", "gray90"),
                                hover_color=("gray80", "gray25"), command=lambda k=key: self.show(k))
            btn.grid(row=i, column=0, padx=12, pady=3, sticky="ew")
            self.nav_buttons[key] = btn

        self.license_btn = ctk.CTkButton(bar, text="🔑  Licencia", anchor="w", height=30, corner_radius=8,
                                         fg_color="transparent", text_color=("gray20", "gray80"),
                                         hover_color=("gray80", "gray25"), command=self._open_license)
        self.license_btn.grid(row=6, column=0, padx=12, pady=(0, 4), sticky="sew")
        self.status = ctk.CTkLabel(bar, text="Sin conectar", wraplength=200, justify="left",
                                   text_color=("gray35", "gray70"))
        self.status.grid(row=7, column=0, padx=20, pady=(0, 8), sticky="w")
        theme = ctk.CTkOptionMenu(bar, values=["Claro", "Oscuro", "Sistema"], width=190,
                                  command=self._change_theme)
        theme.set("Sistema")
        theme.grid(row=8, column=0, padx=20, pady=(0, 20))

    def show(self, key: str) -> None:
        self.current_view = key
        for name, view in self.views.items():
            if name == key:
                view.grid(row=0, column=0, sticky="nsew")
                if hasattr(view, "on_show"):
                    view.on_show()
            else:
                view.grid_forget()
        for name, btn in self.nav_buttons.items():
            btn.configure(fg_color=("gray75", "gray30") if name == key else "transparent")

    def _change_theme(self, choice: str) -> None:
        mode = {"Claro": "light", "Oscuro": "dark", "Sistema": "system"}[choice]
        ctk.set_appearance_mode(mode)
        apply_table_style(ctk.get_appearance_mode())

    def set_status(self, text: str) -> None:
        self.status.configure(text=text)

    # ─── Tareas en segundo plano ──────────────────────────────────────────────
    def ui(self, func: Callable, *args) -> None:
        """Programa `func` en el hilo de la interfaz (seguro desde cualquier hilo)."""
        self._ui_queue.put((func, args))

    def _drain_ui_queue(self) -> None:
        try:
            while True:
                func, args = self._ui_queue.get_nowait()
                try:
                    func(*args)
                except Exception:
                    traceback.print_exc()
        except queue.Empty:
            pass
        self.after(50, self._drain_ui_queue)

    def run_task(self, func: Callable[[], Any], on_success: Callable[[Any], None] | None = None,
                 on_error: Callable[[Exception], None] | None = None,
                 on_finally: Callable[[], None] | None = None, quiet: bool = False) -> bool:
        """
        Ejecuta `func` en un hilo. Si ya hay otra tarea en curso, las tareas `quiet`
        quedan en cola y las demás se rechazan (devuelve False).
        """
        if self.busy:
            if quiet:
                self._pending.append((func, on_success, on_error, on_finally))
                return True
            messagebox.showinfo("Espere", "Hay una tarea en curso. Espere a que termine.")
            return False
        self.busy = True
        self.configure(cursor="watch")

        def worker():
            try:
                result = func()
            except Exception as exc:  # noqa: BLE001 - se muestra al usuario
                if not isinstance(exc, MoodleError):
                    traceback.print_exc()
                self.ui(on_error or self.show_error, exc)
            else:
                if on_success:
                    self.ui(on_success, result)
            finally:
                self.ui(self._task_done, on_finally)

        threading.Thread(target=worker, daemon=True).start()
        return True

    def _task_done(self, on_finally) -> None:
        self.busy = False
        self.configure(cursor="")
        if on_finally:
            on_finally()
        if self._pending and not self.busy:
            func, on_success, on_error, then = self._pending.pop(0)
            self.run_task(func, on_success, on_error, then, quiet=True)

    def show_error(self, exc: Exception) -> None:
        messagebox.showerror("Error", str(exc) or exc.__class__.__name__)

    # ─── Cursos (compartidos entre vistas) ────────────────────────────────────
    def on_courses(self, listener: Callable[[list[dict]], None]) -> None:
        self._course_listeners.append(listener)

    def reload_courses(self, silent: bool = False) -> None:
        def done(courses):
            self.courses = courses
            info = getattr(self, "_site_name", "")
            self.set_status(f"Conectado{f' a {info}' if info else ''}\n{len(courses)} cursos")
            for listener in self._course_listeners:
                listener(courses)

        def failed(exc):
            self.set_status("Sin conexión con Moodle")
            if not silent:
                self.show_error(exc)

        self.run_task(lambda: self.ctx.ws().get_courses(), done, failed, quiet=silent)
