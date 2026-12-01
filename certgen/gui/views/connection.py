"""Vista de configuración y prueba de conexión."""

from __future__ import annotations

from tkinter import filedialog, messagebox

import customtkinter as ctk

from ...moodle.ws import OPTIONAL_FUNCTIONS, REQUIRED_FUNCTIONS
from ..widgets import PAD, LogBox, Section, add_reveal, fit_to_screen
from .common import header

TOKEN_HELP = f"""Cómo obtener el token de Web Services (lo hace una sola vez el administrador de Moodle):

1. Administración del sitio › Funcionalidades avanzadas › Activar servicios web = Sí.
2. Administración del sitio › Servidor › Servicios web › Administrar protocolos › habilitar REST.
3. Administración del sitio › Servidor › Servicios web › Servicios externos › Agregar:
      Nombre: Generador de certificados · Habilitado · Solo usuarios autorizados.
4. En ese servicio, «Funciones» › agregar:
{chr(10).join('      • ' + f for f in REQUIRED_FUNCTIONS)}
   Opcional (para saber qué certificados ya se emitieron):
{chr(10).join('      • ' + f for f in OPTIONAL_FUNCTIONS)}
5. «Usuarios autorizados» › agregar la cuenta de administrador.
6. Administración del sitio › Servidor › Servicios web › Administrar tokens › Crear token
   para ese usuario y ese servicio. Copie el token y péguelo aquí.

El usuario y la contraseña del administrador se usan para las acciones del plugin de
certificados que Moodle no ofrece por Web Services (plantillas, vista previa y descargas).
"""


class ConnectionView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        s = app.settings
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        header(self, "Conexión con Moodle",
               "Datos de acceso al sitio. Se guardan en este equipo; las claves, en el "
               "Administrador de credenciales de Windows.").grid(row=0, column=0, sticky="ew", pady=(0, PAD))

        site = Section(self, "Sitio y credenciales")
        site.grid(row=1, column=0, sticky="ew", pady=(0, PAD))
        f = site.body
        f.grid_columnconfigure(1, weight=1)
        self.url = self._entry(f, 0, "URL del sitio Moodle", s.base_url)
        self.token = self._entry(f, 1, "Token de Web Services", s.ws_token, secret=True)
        ctk.CTkButton(f, text="¿Cómo obtenerlo?", width=130, fg_color="transparent", border_width=1,
                      text_color=("gray10", "gray90"), command=self._show_help).grid(row=1, column=2, padx=(8, 0))
        self.admin_user = self._entry(f, 2, "Usuario administrador", s.admin_user)
        self.admin_pass = self._entry(f, 3, "Contraseña administrador", s.admin_password, secret=True)

        prefs = Section(self, "Preferencias")
        prefs.grid(row=2, column=0, sticky="ew", pady=(0, PAD))
        p = prefs.body
        p.grid_columnconfigure(1, weight=1)
        self.output = self._entry(p, 0, "Carpeta de certificados", s.output_dir)
        ctk.CTkButton(p, text="Examinar…", width=100, command=self._browse).grid(row=0, column=2, padx=(8, 0))
        self.delay = self._entry(p, 1, "Pausa entre descargas (s)", str(s.delay_seconds), width=80, stretch=False)
        self.email_domain = self._entry(p, 2, "Dominio de correo genérico", s.email_placeholder_domain,
                                        width=220, stretch=False)
        opts = ctk.CTkFrame(p, fg_color="transparent")
        opts.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.verify_ssl = ctk.CTkCheckBox(opts, text="Verificar certificado SSL del sitio")
        self.verify_ssl.grid(row=0, column=0, padx=(0, 20))
        self.remember = ctk.CTkCheckBox(opts, text="Recordar token y contraseña en este equipo")
        self.remember.grid(row=0, column=1)
        (self.verify_ssl.select if s.verify_ssl else self.verify_ssl.deselect)()
        (self.remember.select if s.remember_secrets else self.remember.deselect)()
        if not s.secrets_supported:
            self.remember.configure(state="disabled", text="Recordar claves (no disponible en este equipo)")

        result = Section(self, "Resultado de la prueba")
        result.grid(row=3, column=0, sticky="nsew")
        result.body.grid_columnconfigure(0, weight=1)
        result.body.grid_rowconfigure(1, weight=1)
        self.test_btn = ctk.CTkButton(result.body, text="Guardar y probar conexión", height=38,
                                      command=self._save_and_test)
        self.test_btn.grid(row=0, column=0, sticky="w", pady=(0, 8))
        self.log = LogBox(result.body)
        self.log.grid(row=1, column=0, sticky="nsew")

    def _entry(self, master, row, label, value, secret=False, width=420, stretch=True):
        ctk.CTkLabel(master, text=label, anchor="w").grid(row=row, column=0, sticky="w", padx=(0, 12), pady=4)
        entry = ctk.CTkEntry(master, width=width, show="•" if secret else "")
        entry.insert(0, value or "")
        entry.grid(row=row, column=1, sticky="ew" if stretch else "w", pady=4)
        if secret:
            add_reveal(entry)
        return entry

    def _browse(self) -> None:
        path = filedialog.askdirectory(initialdir=self.output.get() or None)
        if path:
            self.output.delete(0, "end")
            self.output.insert(0, path)

    def _show_help(self) -> None:
        win = ctk.CTkToplevel(self)
        win.title("Configurar Web Services en Moodle")
        fit_to_screen(win, 760, 560)
        win.transient(self.winfo_toplevel())
        box = ctk.CTkTextbox(win, font=("Segoe UI", 13), wrap="word")
        box.pack(fill="both", expand=True, padx=PAD, pady=PAD)
        box.insert("1.0", TOKEN_HELP)
        box.configure(state="disabled")
        win.after(100, win.focus)

    def _save(self) -> bool:
        s = self.app.settings
        try:
            delay = float(self.delay.get().replace(",", "."))
        except ValueError:
            messagebox.showerror("Dato inválido", "La pausa entre descargas debe ser un número.")
            return False
        url = self.url.get().strip().rstrip("/")
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        s.base_url = url
        s.ws_token = self.token.get().strip()
        s.admin_user = self.admin_user.get().strip()
        s.admin_password = self.admin_pass.get()
        s.output_dir = self.output.get().strip()
        s.delay_seconds = max(delay, 0)
        s.email_placeholder_domain = self.email_domain.get().strip() or "sincorreo.invalid"
        s.verify_ssl = bool(self.verify_ssl.get())
        s.remember_secrets = bool(self.remember.get())
        s.save()
        self.app.ctx.reset()
        return True

    def _save_and_test(self) -> None:
        if not self._save():
            return
        self.log.clear()
        self.log.write("Configuración guardada. Probando conexión…")
        ctx = self.app.ctx
        app = self.app

        def test():
            report = []
            info = ctx.ws().site_info()
            app._site_name = info.get("sitename", "")
            report.append(f"✔ Web Services OK: «{info.get('sitename')}» "
                          f"(Moodle {info.get('release', '?')}), usuario {info.get('username')}")
            missing, optional = ctx.ws().missing_functions(info)
            if missing:
                report.append("✖ Faltan funciones en el servicio externo: " + ", ".join(missing))
            if optional:
                report.append("ℹ Opcional no habilitada: " + ", ".join(optional))
            manager = ctx.manager()
            report.append(f"✔ Sesión de administrador iniciada como {s_user}")
            templates = manager.list_site_templates()
            report.append(f"✔ Plantillas de certificado del sitio: {len(templates)}")
            return report

        s_user = self.app.settings.admin_user

        succeeded = []

        def ok(report):
            for line in report:
                self.log.write(line)
            self.log.write("Listo. Ya puede usar las demás secciones.")
            succeeded.append(True)

        def finished():
            self.test_btn.configure(state="normal")
            if succeeded:
                app.reload_courses(silent=True)

        def fail(exc):
            self.log.write(f"✖ {exc}")
            app.set_status("Sin conexión con Moodle")

        self.test_btn.configure(state="disabled")
        app.run_task(test, ok, fail, on_finally=finished)
