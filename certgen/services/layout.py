"""
Revisión del diseño de un certificado ya renderizado (PDF).

Detecta textos que se salen de la hoja o del margen de impresión, textos que se
montan unos sobre otros y páginas de más. Trabaja sobre el PDF real que genera
Moodle, así que vale para cualquier plantilla, fuente o tamaño de hoja.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf

MM = 72 / 25.4            # puntos por milímetro
PRINT_MARGIN = 3 * MM     # zona que muchas impresoras no imprimen
TOLERANCE = 0.5           # pt
MIN_TEXT_SIZE = 4         # pt
RULE_RE = re.compile(r"[_\-–—.·•\s]+")


@dataclass
class TextLine:
    page: int
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    size: float
    block: int
    spans: list[tuple[float, float, str]] = field(default_factory=list)   # (x0, x1, texto)

    @property
    def is_rule(self) -> bool:
        """Línea decorativa (____ , ----, ……): se superpone a propósito con otros textos."""
        return bool(RULE_RE.fullmatch(self.text))

    @property
    def content_spans(self) -> list[tuple[float, float, str]]:
        """Trozos con texto real (sin las rayas decorativas que acompañan al texto en el renglón)."""
        return [sp for sp in self.spans if sp[2].strip() and not RULE_RE.fullmatch(sp[2])]

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass
class Issue:
    kind: str                 # fuera | margen | superpuesto | paginas
    message: str
    lines: list[TextLine] = field(default_factory=list)
    scale: float = 1.0        # factor de reducción sugerido para que quepa (<1)


@dataclass
class PageInfo:
    width: float
    height: float
    lines: list[TextLine]


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def read_pdf(data: bytes) -> list[PageInfo]:
    pages = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for number, page in enumerate(doc):
            lines = []
            # Sin recortar a la hoja: justamente se buscan los textos que se salen
            flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_MEDIABOX_CLIP
            for block in page.get_text("dict", flags=flags, clip=pymupdf.INFINITE_RECT())["blocks"]:
                if block.get("type") != 0:
                    continue
                for line in block["lines"]:
                    # Se ignoran textos diminutos, como la marca «Powered by TCPDF» de 1 pt
                    spans = [s for s in line["spans"] if s["text"].strip() and s["size"] >= MIN_TEXT_SIZE]
                    if not spans:
                        continue
                    text = "".join(s["text"] for s in spans).strip()
                    x0 = min(s["bbox"][0] for s in spans)
                    y0 = min(s["bbox"][1] for s in spans)
                    x1 = max(s["bbox"][2] for s in spans)
                    y1 = max(s["bbox"][3] for s in spans)
                    lines.append(TextLine(number, text, x0, y0, x1, y1,
                                          max(s["size"] for s in spans), block["number"],
                                          [(s["bbox"][0], s["bbox"][2], s["text"]) for s in spans]))
            pages.append(PageInfo(page.rect.width, page.rect.height, lines))
    return pages


def analyze(data: bytes, expected_pages: int | None = None) -> tuple[list[Issue], list[PageInfo]]:
    pages = read_pdf(data)
    issues: list[Issue] = []
    if expected_pages and len(pages) > expected_pages:
        extra = [l for p in pages[expected_pages:] for l in p.lines]
        issues.append(Issue("paginas", f"El texto desbordó a {len(pages) - expected_pages} página(s) extra.",
                            extra, 0.85))

    for page in pages:
        usable = page.width - 2 * PRINT_MARGIN
        for line in page.lines:
            # Factor para que la línea quepa centrada en su posición actual
            half_room = min(line.center_x, page.width - line.center_x) - PRINT_MARGIN
            scale = min(1.0, max(half_room, 1) * 2 / line.width, usable / line.width) if line.width else 1.0
            if line.x0 < -TOLERANCE or line.x1 > page.width + TOLERANCE or line.y1 > page.height + TOLERANCE:
                issues.append(Issue("fuera", f"«{line.text[:60]}» se sale de la hoja.", [line], scale))
            elif line.x0 < PRINT_MARGIN or line.x1 > page.width - PRINT_MARGIN:
                issues.append(Issue("margen", f"«{line.text[:60]}» queda pegado al borde de la hoja.",
                                    [line], scale))

        for line in page.lines:
            # Dos elementos en el mismo renglón que se pisan (PyMuPDF los une en una línea)
            ordered = sorted(line.content_spans)
            for prev, cur in zip(ordered, ordered[1:]):
                if cur[0] < prev[1] - 2:
                    issues.append(Issue("superpuesto", f"«{prev[2].strip()[:40]}» se superpone con "
                                                       f"«{cur[2].strip()[:40]}».", [line], 0.9))
                    break

        for i, a in enumerate(page.lines):
            for b in page.lines[i + 1:]:
                # Las líneas de un mismo párrafo están en el mismo bloque pero apiladas (no se cruzan en
                # vertical); dos textos de un mismo bloque que se cruzan sí son una superposición real.
                if a.is_rule or b.is_rule:
                    continue
                dy = min(a.y1, b.y1) - max(a.y0, b.y0)
                dx = max((min(sa[1], sb[1]) - max(sa[0], sb[0])
                          for sa in a.content_spans for sb in b.content_spans), default=0)
                if dx > 2 and dy > 0.3 * min(a.height, b.height):
                    issues.append(Issue("superpuesto",
                                        f"«{a.text[:40]}» se superpone con «{b.text[:40]}».", [a, b], 0.9))
    return issues, pages


def find_line(pages: list[PageInfo], text: str) -> TextLine | None:
    """Primera línea cuyo contenido coincide con `text` (sin mayúsculas ni espacios)."""
    target = norm(text)
    for page in pages:
        for line in page.lines:
            if norm(line.text) == target:
                return line
    return None


@dataclass
class Segment:
    """Trozo de texto de un solo elemento (un «span»), con la línea a la que pertenece."""
    x0: float
    x1: float
    text: str
    line: TextLine

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2


def find_segment(pages: list[PageInfo], text: str) -> tuple[PageInfo, Segment] | None:
    """El span cuyo texto es `text` (aunque PyMuPDF lo haya unido en una línea con otros elementos)."""
    target = norm(text)
    if not target:
        return None
    for page in pages:
        for line in page.lines:
            for x0, x1, span in line.spans:
                if norm(span) == target:
                    return page, Segment(x0, x1, span, line)
    line = find_line(pages, text)
    return (pages[line.page], Segment(line.x0, line.x1, line.text, line)) if line else None


def row_bounds(page: PageInfo, seg: Segment, gap: float = 2 * MM) -> tuple[float, float]:
    """Límites izquierdo y derecho libres para `seg` en su renglón (otros textos o el margen)."""
    left, right = PRINT_MARGIN, page.width - PRINT_MARGIN
    for line in page.lines:
        if line.is_rule:
            continue
        dy = min(line.y1, seg.line.y1) - max(line.y0, seg.line.y0)
        if dy <= 0.3 * min(line.height, seg.line.height):
            continue
        for x0, x1, span in line.spans:
            if not span.strip() or RULE_RE.fullmatch(span) or (x0, x1) == (seg.x0, seg.x1):
                continue
            if (x0 + x1) / 2 < seg.center_x:
                left = max(left, x1 + gap)
            else:
                right = min(right, x0 - gap)
    return left, right


def text_width(text: str, size: float) -> float:
    """Ancho aproximado en puntos (métrica Helvetica; sirve para comparar proporciones)."""
    return pymupdf.get_text_length(text, fontname="helv", fontsize=size)
