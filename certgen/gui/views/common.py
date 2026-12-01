from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ..widgets import SUBTITLE_FONT, TITLE_FONT, auto_wrap


def header(master, title: str, subtitle: str) -> ctk.CTkFrame:
    frame = ctk.CTkFrame(master, fg_color="transparent")
    ctk.CTkLabel(frame, text=title, font=TITLE_FONT, anchor="w").pack(fill="x")
    auto_wrap(ctk.CTkLabel(frame, text=subtitle, font=SUBTITLE_FONT, anchor="w", justify="left",
                           text_color=("gray35", "gray70"))).pack(fill="x")
    return frame


class CourseSelector(ctk.CTkFrame):
    """Combo de cursos con filtro por texto y botón de recarga."""

    PLACEHOLDER = "— Seleccione un curso —"

    def __init__(self, master, app, on_change: Callable[[dict | None], None] | None = None, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.app = app
        self.on_change = on_change
        self._courses: list[dict] = []
        self._labels: dict[str, dict] = {}
        self.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self, text="Curso:").grid(row=0, column=0, padx=(0, 8))
        self.combo = ctk.CTkComboBox(self, values=[self.PLACEHOLDER], command=self._selected, width=480)
        self.combo.set(self.PLACEHOLDER)
        self.combo.grid(row=0, column=1, sticky="ew")
        self.combo.bind("<KeyRelease>", self._filter)
        ctk.CTkButton(self, text="↻", width=36, command=lambda: app.reload_courses()).grid(
            row=0, column=2, padx=(8, 0))
        app.on_courses(self.set_courses)
        if app.courses:
            self.set_courses(app.courses)

    @staticmethod
    def label(course: dict) -> str:
        return f"{course['fullname']}  [{course.get('shortname', '')}]"

    def set_courses(self, courses: list[dict]) -> None:
        current = self.selected()
        self._courses = courses
        self._labels = {self.label(c): c for c in courses}
        self.combo.configure(values=list(self._labels) or [self.PLACEHOLDER])
        if current and self.label(current) in self._labels:
            self.combo.set(self.label(current))
        else:
            self.combo.set(self.PLACEHOLDER)

    def _filter(self, _event=None) -> None:
        text = self.combo.get().lower().strip()
        if text in (l.lower() for l in self._labels):
            return
        matches = [l for l in self._labels if text in l.lower()] if text else list(self._labels)
        self.combo.configure(values=matches[:200] or ["(sin coincidencias)"])

    def _selected(self, label: str) -> None:
        if self.on_change:
            self.on_change(self._labels.get(label))

    def selected(self) -> dict | None:
        return self._labels.get(self.combo.get())
