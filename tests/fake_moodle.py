"""
Moodle simulado para las pruebas: guarda elementos de plantilla en memoria y dibuja una
vista previa aproximada (como customcert/TCPDF) con PyMuPDF, para revisar el diseño sin red.
"""

from __future__ import annotations

import html
import io

import pymupdf
from PIL import Image, ImageDraw

from certgen.moodle.customcert import Element, ElementForm, Template
from certgen.services.variables import plain_text

MM = 72 / 25.4
FONTS = {"helvetica": "helv", "helveticab": "hebo", "helveticai": "heit", "helveticabi": "hebi",
         "times": "tiro", "timesb": "tibo", "timesi": "tiit", "timesbi": "tibi"}
LONG_NAME = "María Fernanda de los Ángeles Zambrano Villavicencio"


def base14(font: str) -> str:
    font = font.replace("freesans", "helvetica").replace("freeserif", "times")
    return FONTS.get(font, "helv")


def signature_image(path) -> None:
    """Imagen de una «firma» en papel blanco (trazo azul) para las pruebas."""
    img = Image.new("RGB", (900, 400), "white")
    draw = ImageDraw.Draw(img)
    for i in range(0, 600, 3):
        draw.line([(150 + i, 220 + 60 * ((i // 40) % 2) - i // 10), (153 + i, 230 - 50 * ((i // 30) % 2))],
                  fill=(20, 30, 120), width=6)
    img.save(path)


class FakeMoodle:
    def __init__(self, student_name: str = LONG_NAME, cedula: str = "1709501017"):
        self.next_id = 100
        self.elements: dict[int, dict] = {}
        self.student_name, self.cedula = student_name, cedula

    # ─── Plantillas ───────────────────────────────────────────────────────────
    def create_site_template(self, name, *_):
        return Template(50, name)

    def create_site_template_from(self, name, _source):
        self.elements = {
            1: {"kind": "bgimage", "fields": {"name": "Background image"}, "posx": 0, "posy": 0},
            2: {"kind": "text", "fields": {"name": "viejo", "text": "x", "fontsize": "12"}, "posx": 5, "posy": 5}}
        return self.create_site_template(name)

    def page_ids(self, _tid):
        return [14]

    def list_elements(self, tid):
        return [Element(i, tid, e["fields"].get("name", ""), e["kind"], f"u{i}") for i, e in self.elements.items()]

    def delete_element(self, _tid, eid):
        del self.elements[eid]

    def add_element(self, _tid, _page, kind, values):
        self.next_id += 1
        self.elements[self.next_id] = {"kind": kind, "fields": {k: str(v) for k, v in values.items()},
                                       "posx": None, "posy": None}

    def set_positions(self, _tid, positions):
        for eid, (x, y) in positions.items():
            self.elements[eid]["posx"], self.elements[eid]["posy"] = int(round(x)), int(round(y))

    def element_positions(self, _page):
        return {i: {"name": e["fields"].get("name", ""), "element": e["kind"], "posx": e["posx"],
                    "posy": e["posy"], "data": '{"width": %s, "height": %s}' % (
                        e["fields"].get("width", 0), e["fields"].get("height", 0))}
                for i, e in self.elements.items()}

    def load_template(self, _cmid, _tid):
        pass

    def get_activity_template_id(self, _cmid):
        return 50

    def count_pages(self, _tid):
        return 1

    def activity_settings(self, _cmid):
        return {"verifyany": "1"}

    def get_element_form(self, element, has_field="fontsize"):
        return ElementForm(element, "a", list(self.elements[element.id]["fields"].items()))

    def save_element_form(self, form):
        self.elements[form.element.id]["fields"] = dict(form.fields)

    def set_element_image(self, element, png, _filename):
        self.elements[element.id]["image"] = png

    # ─── Vista previa aproximada ─────────────────────────────────────────────
    def preview_template(self, _tid) -> bytes:
        doc = pymupdf.open()
        page = doc.new_page(width=297 * MM, height=210 * MM)
        for e in self.elements.values():
            f, kind = e["fields"], e["kind"]
            x, y = (e["posx"] or 0) * MM, (e["posy"] or 0) * MM
            if kind == "qrcode":
                side = float(f.get("width", 32) or 32) * MM
                page.draw_rect(pymupdf.Rect(x, y, x + side, y + side), color=(0, 0, 0), fill=(0.8, 0.8, 0.8))
                continue
            if kind == "image":
                if e.get("image"):
                    r = pymupdf.Rect(x, y, x + float(f["width"]) * MM, y + float(f["height"]) * MM)
                    page.insert_image(r, stream=e["image"])
                continue
            if kind == "bgimage":
                continue
            content = {"studentname": html.escape(self.student_name), "userfield": self.cedula,
                       "code": "AbC123xYz9"}.get(kind, f.get("text", ""))
            self._text(page, f, content, x, y)
        return doc.tobytes()

    @staticmethod
    def _text(page, f, content, x, y):
        size = float(f.get("fontsize", 12))
        font = base14(f.get("font", "helvetica"))
        color = tuple(int(f.get("colour", "#000000")[i:i + 2], 16) / 255 for i in (1, 3, 5))
        w = float(f.get("width", 0) or 0) * MM
        plain = plain_text(content)
        text_w = pymupdf.get_text_length(plain, font, size)
        actual = min(w, text_w) if w else text_w
        ref = f.get("refpoint", "0")
        x -= {"1": actual / 2, "2": actual}.get(ref, 0)
        box_w = w if w and ref == "0" else actual
        align = {"L": 0, "C": 1, "R": 2}[f.get("alignment", "L")]
        lines = [plain]
        if w and text_w > w:
            lines, current = [], ""
            for word in plain.split():
                test = f"{current} {word}".strip()
                if current and pymupdf.get_text_length(test, font, size) > w:
                    lines.append(current)
                    current = word
                else:
                    current = test
            lines.append(current)
        justify = "text-align: justify" in content
        for i, line in enumerate(lines):
            lw = pymupdf.get_text_length(line, font, size)
            lx = x + {0: 0, 1: (box_w - lw) / 2, 2: box_w - lw}[align]
            # Línea base ≈ posy + 0,97 × tamaño (medido en el sitio real)
            base = y + size * 0.97 + i * size * 1.25
            words = line.split()
            if justify and i < len(lines) - 1 and len(words) > 1:
                measure = pymupdf.Font(font).text_length   # mide bien las vocales con tilde
                gap = (box_w - sum(measure(w, size) for w in words)) / (len(words) - 1)
                wx = x
                for word in words:
                    page.insert_text((wx, base), word, fontname=font, fontsize=size, color=color)
                    wx += measure(word, size) + gap
                continue
            page.insert_text((lx, base), line, fontname=font, fontsize=size, color=color)


def sample_pdf_with_signature(png: bytes, box_mm=(174, 145, 50, 20)) -> bytes:
    """PDF A4 horizontal con una imagen de firma en el recuadro indicado y un «fondo»."""
    doc = pymupdf.open()
    page = doc.new_page(width=297 * MM, height=210 * MM)
    bg = io.BytesIO()
    Image.new("RGB", (60, 40), (240, 240, 250)).save(bg, "PNG")
    page.insert_image(page.rect, stream=bg.getvalue())
    x, y, w, h = box_mm
    page.insert_image(pymupdf.Rect(x * MM, y * MM, (x + w) * MM, (y + h) * MM), stream=png)
    page.insert_text((60 * MM, 60 * MM), "CERTIFICADO DE PRUEBA", fontsize=24)
    return doc.tobytes()
