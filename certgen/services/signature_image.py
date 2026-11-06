"""
Preparación de imágenes de firma manuscrita (escaneo o foto) para el certificado.

- Quita el fondo blanco o gris claro del papel (queda transparente).
- Recorta los bordes vacíos.
- Ajusta la imagen a la proporción del recuadro del elemento «Imagen», centrada
  y apoyada sobre la línea de firma, para que nunca se deforme ni se desplace.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

from ..config import config_dir

ALLOWED = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff"}
MAX_FILE_MB = 15
INK_DARK = 150       # luminancia por debajo de la cual el trazo es 100 % opaco
PAPER_LIGHT = 225    # luminancia desde la cual el píxel se considera papel (transparente)
OUTPUT_HEIGHT = 500  # px: suficiente para imprimir nítido a 20-30 mm de alto


class SignatureError(ValueError):
    pass


@dataclass
class PreparedSignature:
    png: bytes
    filename: str      # nombre único (según el contenido) para subirlo a Moodle
    path: Path         # copia local guardada

    @property
    def size_kb(self) -> float:
        return len(self.png) / 1024


def signatures_dir() -> Path:
    path = config_dir() / "firmas"
    path.mkdir(parents=True, exist_ok=True)
    return path


def prepare_signature(source: str | Path, key: str, box_mm: tuple[float, float] = (50, 20),
                      remove_background: bool = True) -> PreparedSignature:
    source = Path(source)
    if not source.is_file():
        raise SignatureError(f"No se encontró el archivo «{source.name}».")
    if source.suffix.lower() not in ALLOWED:
        raise SignatureError("Formato no admitido. Use PNG o JPG (también BMP, GIF, WEBP o TIFF).")
    if source.stat().st_size > MAX_FILE_MB * 1024 * 1024:
        raise SignatureError(f"La imagen pesa más de {MAX_FILE_MB} MB.")
    try:
        with Image.open(source) as img:
            img = ImageOps.exif_transpose(img)
            img.load()
    except Exception as e:  # noqa: BLE001 - cualquier archivo ilegible
        raise SignatureError(f"No se pudo leer la imagen: {e}") from None

    rgba = img.convert("RGBA")
    if remove_background:
        rgba = _remove_paper(rgba)
    bbox = rgba.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
    if not bbox:
        raise SignatureError("La imagen parece estar en blanco (no se encontró el trazo de la firma).")
    rgba = rgba.crop(bbox)
    rgba = _fit_box(rgba, box_mm)

    out = io.BytesIO()
    rgba.save(out, "PNG", optimize=True)
    png = out.getvalue()
    digest = hashlib.sha1(png).hexdigest()[:10]
    filename = f"{key}_{digest}.png"
    path = signatures_dir() / filename
    path.write_bytes(png)
    return PreparedSignature(png, filename, path)


def _remove_paper(img: Image.Image) -> Image.Image:
    """Vuelve transparente el papel y conserva el trazo con bordes suaves."""
    gray = img.convert("L")
    span = PAPER_LIGHT - INK_DARK

    def to_alpha(v: int) -> int:
        if v <= INK_DARK:
            return 255
        if v >= PAPER_LIGHT:
            return 0
        return int(255 * (PAPER_LIGHT - v) / span)

    ink = gray.point(to_alpha)
    combined = ImageChops.multiply(img.getchannel("A"), ink)
    result = img.copy()
    result.putalpha(combined)
    return result


def _fit_box(img: Image.Image, box_mm: tuple[float, float]) -> Image.Image:
    """Lienzo transparente con la proporción del recuadro; firma centrada y apoyada abajo."""
    box_w, box_h = box_mm
    ratio = box_w / box_h
    w, h = img.size
    pad = 0.04
    canvas_h = max(h / (1 - 2 * pad), w / ratio / (1 - 2 * pad))
    canvas_w = canvas_h * ratio
    scale = OUTPUT_HEIGHT / canvas_h
    canvas = Image.new("RGBA", (round(canvas_w * scale), OUTPUT_HEIGHT), (0, 0, 0, 0))
    resized = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    x = (canvas.width - resized.width) // 2
    y = canvas.height - resized.height - round(canvas.height * pad)
    canvas.alpha_composite(resized, (x, max(0, y)))
    return canvas


def thumbnail(path: str | Path, size: tuple[int, int] = (180, 72)) -> Image.Image | None:
    try:
        with Image.open(path) as img:
            img = img.convert("RGBA")
            img.thumbnail(size)
            bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
            bg.alpha_composite(img)
            return bg
    except Exception:  # noqa: BLE001
        return None
