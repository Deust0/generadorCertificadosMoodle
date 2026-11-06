"""Ventana de activación / renovación de la licencia."""

from __future__ import annotations

import customtkinter as ctk

from .. import licensing
from .widgets import PAD


class LicenseDialog(ctk.CTkToplevel):
    """
    Modal. `on_close(status)` recibe el estado final (válido o no). Si `required` y el programa
    no queda activado, la app se cierra.
    """

    def __init__(self, master, status: licensing.LicenseStatus, on_close, required: bool = True):
        super().__init__(master)
        self.title("Activación del programa")
        self.geometry("640x470")
        self.resizable(False, False)
        self.on_close = on_close
        self.status = status
        self.required = required
        self.protocol("WM_DELETE_WINDOW", self._cancel)

        ctk.CTkLabel(self, text="🔑  Activación", font=("Segoe UI", 20, "bold")).pack(anchor="w", padx=PAD,
                                                                                    pady=(PAD, 4))
        color = "#2E7D32" if status.valid and not status.expiring_soon else (
            "#B26A00" if status.valid else "#C62828")
        text = status.message + (f"  (quedan {status.days_left} días)" if status.valid else "")
        self.state_label = ctk.CTkLabel(self, text=text, text_color=color, wraplength=600, justify="left",
                                        anchor="w")
        self.state_label.pack(fill="x", padx=PAD)

        box = ctk.CTkFrame(self, corner_radius=8)
        box.pack(fill="x", padx=PAD, pady=(12, 6))
        ctk.CTkLabel(box, text="Código de este equipo:", anchor="w").grid(row=0, column=0, padx=10, pady=8,
                                                                            sticky="w")
        machine = licensing.machine_code()
        entry = ctk.CTkEntry(box, width=200, font=("Consolas", 14))
        entry.insert(0, machine)
        entry.configure(state="readonly")
        entry.grid(row=0, column=1, pady=8)
        ctk.CTkButton(box, text="Copiar", width=70, command=lambda: self._copy(machine)).grid(row=0, column=2,
                                                                                            padx=10)
        ctk.CTkLabel(box, text="Envíelo al proveedor si necesita un código exclusivo para este equipo.",
                     text_color=("gray35", "gray70"), font=("Segoe UI", 11), anchor="w").grid(
            row=1, column=0, columnspan=3, padx=10, pady=(0, 8), sticky="w")

        ctk.CTkLabel(self, text="Código de activación (péguelo completo, empieza con «GC-»):",
                     anchor="w").pack(fill="x", padx=PAD, pady=(8, 2))
        self.code = ctk.CTkTextbox(self, height=90, font=("Consolas", 12), wrap="char")
        self.code.pack(fill="x", padx=PAD)
        self.error = ctk.CTkLabel(self, text="", text_color="#C62828", wraplength=600, justify="left", anchor="w")
        self.error.pack(fill="x", padx=PAD, pady=(6, 0))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", side="bottom", padx=PAD, pady=PAD)
        ctk.CTkButton(bar, text="Salir" if required and not status.valid else "Cerrar", width=100,
                      fg_color="gray50", command=self._cancel).pack(side="right")
        ctk.CTkButton(bar, text="Activar", width=140, fg_color="#2E7D32", hover_color="#1B5E20",
                      command=self._activate).pack(side="right", padx=8)

        self.transient(master)
        self.after(150, self._focus)

    def _focus(self) -> None:
        try:
            self.grab_set()
        except Exception:  # noqa: BLE001 - la ventana aún no es visible
            pass
        self.lift()
        self.code.focus()

    def _copy(self, text: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text)

    def _activate(self) -> None:
        try:
            status = licensing.activate(self.code.get("1.0", "end"))
        except licensing.LicenseError as e:
            self.error.configure(text=f"✖ {e}")
            return
        except Exception as e:  # noqa: BLE001
            self.error.configure(text=f"✖ No se pudo activar: {e}")
            return
        self.status = status
        self._finish()

    def _cancel(self) -> None:
        self._finish()

    def _finish(self) -> None:
        try:
            self.grab_release()
        except Exception:  # noqa: BLE001
            pass
        self.destroy()
        self.on_close(self.status)
