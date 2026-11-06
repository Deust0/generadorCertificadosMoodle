"""Punto de entrada: Generador de Certificados Moodle (interfaz gráfica)."""

import customtkinter as ctk

from certgen.gui.app import App


def main() -> None:
    ctk.set_appearance_mode("system")
    ctk.set_default_color_theme("blue")
    App().mainloop()


if __name__ == "__main__":
    main()
