"""
Firma electrónica de los certificados PDF con un archivo .p12 / .pfx.

La firma se aplica en este equipo, después de descargar cada PDF de Moodle:
- el archivo de firma y su contraseña nunca se envían a Moodle ni a ningún servidor;
- se usa el estándar PAdES (el que validan Adobe Acrobat/Reader y FirmaEC);
- se pueden aplicar dos firmas al mismo PDF (por ejemplo instructor y representante legal),
  una después de otra, sin invalidar la anterior.

Compatible con los certificados de firma electrónica emitidos en Ecuador (Banco Central,
Security Data, ANF, Uanataca, etc.), que se entregan como archivo .p12.

Firma visible: si el firmante tiene asignado un espacio de firma del certificado
(firma_representante, firma_profesor), en ese recuadro se quita la imagen de la firma
manuscrita y se dibuja el sello de la firma electrónica (QR con los datos de la firma y
«Firmado electrónicamente por: NOMBRE»). Los espacios sin firma electrónica conservan
su imagen.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

MM = 72 / 25.4
VALIDATE_AT = "https://www.firmadigital.gob.ec"

ALLOWED = {".p12", ".pfx"}


class SignatureFileError(ValueError):
    pass


@dataclass
class SignerInfo:
    path: Path
    holder: str
    issuer: str
    valid_until: datetime

    @property
    def expired(self) -> bool:
        return self.valid_until < datetime.now(timezone.utc)

    def describe(self) -> str:
        state = "VENCIDO" if self.expired else "vigente"
        return f"{self.holder} · emitido por {self.issuer} · {state} hasta {self.valid_until:%d/%m/%Y}"


@dataclass
class Signer:
    """Firmante listo para usar (la contraseña solo se guarda en memoria)."""
    info: SignerInfo
    field_name: str
    reason: str
    location: str
    _signer: object
    slot: str = ""          # espacio de firma del certificado (firma_representante, firma_profesor…)

    def label(self) -> str:
        return self.info.holder


@dataclass(frozen=True)
class SignatureSlot:
    """Recuadro de un elemento de firma en el certificado (mm, origen arriba a la izquierda)."""
    page: int
    x: float
    y: float
    width: float
    height: float

    def rect(self):
        import pymupdf
        return pymupdf.Rect(self.x * MM, self.y * MM, (self.x + self.width) * MM, (self.y + self.height) * MM)


def _name_attr(name, oid_name: str) -> str:
    from cryptography.x509.oid import NameOID
    oid = getattr(NameOID, oid_name)
    values = name.get_attributes_for_oid(oid)
    return values[0].value if values else ""


def read_p12(path: str | Path, password: str) -> SignerInfo:
    """Abre el .p12 y devuelve los datos del titular. Lanza SignatureFileError con un motivo claro."""
    from cryptography.hazmat.primitives.serialization import pkcs12

    path = Path(path)
    if not path.is_file():
        raise SignatureFileError(f"No se encontró el archivo «{path.name}».")
    if path.suffix.lower() not in ALLOWED:
        raise SignatureFileError("El archivo de firma electrónica debe ser .p12 o .pfx.")
    if not password:
        raise SignatureFileError("Escriba la contraseña del archivo de firma.")
    try:
        key, cert, _ = pkcs12.load_key_and_certificates(path.read_bytes(), password.encode("utf-8"))
    except ValueError as e:
        message = str(e).lower()
        if "password" in message or "mac" in message or "decrypt" in message:
            raise SignatureFileError("Contraseña incorrecta para el archivo de firma.") from None
        raise SignatureFileError(f"El archivo de firma no es válido: {e}") from None
    if key is None or cert is None:
        raise SignatureFileError("El archivo no contiene una clave de firma y su certificado.")
    holder = _name_attr(cert.subject, "COMMON_NAME") or cert.subject.rfc4514_string()
    issuer = (_name_attr(cert.issuer, "ORGANIZATION_NAME") or _name_attr(cert.issuer, "COMMON_NAME")
              or cert.issuer.rfc4514_string())
    try:
        until = cert.not_valid_after_utc
    except AttributeError:  # versiones antiguas de cryptography
        until = cert.not_valid_after.replace(tzinfo=timezone.utc)
    return SignerInfo(path, holder, issuer, until)


def load_signer(path: str | Path, password: str, field_name: str, reason: str = "", location: str = "",
                slot: str = "") -> Signer:
    from pyhanko.sign import signers

    info = read_p12(path, password)
    if info.expired:
        raise SignatureFileError(f"El certificado de firma de {info.holder} venció el "
                                 f"{info.valid_until:%d/%m/%Y}.")
    signer = signers.SimpleSigner.load_pkcs12(pfx_file=str(path), passphrase=password.encode("utf-8"))
    if signer is None:
        raise SignatureFileError("No se pudo usar el archivo de firma (formato no compatible).")
    return Signer(info, field_name, reason or "Certificado emitido", location, signer, slot)


def sign_pdf(data: bytes, signer_list: list[Signer], slots: dict[str, SignatureSlot] | None = None,
             when: datetime | None = None) -> bytes:
    """
    Aplica las firmas en orden (cada una como revisión incremental del PDF).
    Los firmantes con espacio en `slots` quedan visibles en ese recuadro, en lugar de la imagen.
    """
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import fields, signers
    from pyhanko.stamp import NoOpStampStyle

    slots = slots or {}
    when = when or datetime.now().astimezone()
    placed = {s.field_name: slots[s.slot] for s in signer_list if s.slot in slots}
    if placed:
        data = _draw_visible(data, [(s, slots[s.slot]) for s in signer_list if s.slot in slots], when)
    page_heights = _page_heights(data) if placed else []

    for signer in signer_list:
        writer = IncrementalPdfFileWriter(io.BytesIO(data), strict=False)
        meta = signers.PdfSignatureMetadata(
            field_name=signer.field_name, reason=signer.reason, location=signer.location or None,
            md_algorithm="sha256", subfilter=fields.SigSeedSubFilter.PADES)
        slot = placed.get(signer.field_name)
        if slot:
            # El campo de firma ocupa el recuadro: al hacer clic en él, el lector muestra la firma
            h = page_heights[slot.page]
            r = slot.rect()
            spec = fields.SigFieldSpec(signer.field_name, on_page=slot.page,
                                       box=(int(r.x0), int(h - r.y1), int(r.x1), int(h - r.y0)))
            pdf_signer = signers.PdfSigner(meta, signer=signer._signer, new_field_spec=spec,
                                           stamp_style=NoOpStampStyle())
        else:
            pdf_signer = signers.PdfSigner(meta, signer=signer._signer)
        data = pdf_signer.sign_pdf(writer).getvalue()
    return data


def _page_heights(data: bytes) -> list[float]:
    import pymupdf
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return [page.rect.height for page in doc]


def stamp_qr_text(signer: Signer, when: datetime) -> str:
    return (f"FIRMADO POR: {signer.info.holder}\n"
            f"RAZON: {signer.reason}\n"
            f"LOCALIZACION: {signer.location or '-'}\n"
            f"FECHA: {when.isoformat(timespec='seconds')}\n"
            f"EMITIDO POR: {signer.info.issuer}\n"
            f"VALIDAR CON: {VALIDATE_AT}")


def _qr_png(text: str) -> bytes:
    import qrcode
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=1)
    qr.add_data(text)
    qr.make(fit=True)
    out = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(out, "PNG")
    return out.getvalue()


def _draw_visible(data: bytes, items: list[tuple[Signer, SignatureSlot]], when: datetime) -> bytes:
    """Quita la imagen de firma manuscrita de cada recuadro y dibuja el sello de la firma electrónica."""
    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        for page_index in {slot.page for _, slot in items}:
            if page_index >= len(doc):
                continue
            page = doc[page_index]
            rects = [slot.rect() for _, slot in items if slot.page == page_index]
            _remove_images(page, rects)
        for signer, slot in items:
            if slot.page >= len(doc):
                continue
            _draw_stamp(doc[slot.page], slot.rect(), signer, when)
        return doc.tobytes(garbage=3, deflate=True)
    finally:
        doc.close()


def _remove_images(page, rects) -> None:
    """Borra las imágenes que ocupan exactamente esos recuadros (no toca el fondo ni el QR)."""
    import pymupdf
    tolerance = 2 * MM
    infos = page.get_image_info(xrefs=True)

    def inside_slot(bbox) -> bool:
        b = pymupdf.Rect(bbox)
        return any(abs(b.x0 - r.x0) <= tolerance and abs(b.y0 - r.y0) <= tolerance
                   and abs(b.x1 - r.x1) <= tolerance and abs(b.y1 - r.y1) <= tolerance for r in rects)

    for xref in {i["xref"] for i in infos if i.get("xref") and inside_slot(i["bbox"])}:
        # Solo si esa imagen no se usa también fuera de los recuadros (p. ej. la misma firma en otro espacio)
        if all(inside_slot(i["bbox"]) for i in infos if i.get("xref") == xref):
            page.delete_image(xref)


def _draw_stamp(page, rect, signer: Signer, when: datetime) -> None:
    """
    Sello centrado en el recuadro de la firma: QR a la izquierda y, a la derecha,
    «Firmado electrónicamente por:», el nombre del titular en negrita y la fecha.
    """
    import pymupdf

    label, date_text = "Firmado electrónicamente por:", f"Fecha: {when:%d/%m/%Y %H:%M}"
    label_size, date_size, gap = 5.5, 5.0, 1.5 * MM
    qr_side = min(rect.height, rect.width * 0.4)
    max_text_w = rect.width - qr_side - gap
    name = signer.info.holder.upper()

    def wrap(size: float) -> list[str]:
        lines, current = [], ""
        for word in name.split():
            test = f"{current} {word}".strip()
            if current and pymupdf.get_text_length(test, "hebo", size) > max_text_w:
                lines.append(current)
                current = word
            else:
                current = test
        return lines + ([current] if current else [])

    # El mayor tamaño de nombre que quepa en 3 líneas dentro del recuadro
    for size in (9, 8.5, 8, 7.5, 7, 6.5, 6, 5.5, 5, 4.5):
        lines = wrap(size)
        block_h = label_size * 1.3 + size * 1.2 * len(lines) + date_size * 1.4
        widest = max(pymupdf.get_text_length(t, "hebo", size) for t in lines) if lines else 0
        if len(lines) <= 3 and block_h <= rect.height and widest <= max_text_w:
            break
    text_w = max(widest, pymupdf.get_text_length(label, "helv", label_size),
                 pymupdf.get_text_length(date_text, "helv", date_size))
    left = rect.x0 + max(0, (rect.width - (qr_side + gap + min(text_w, max_text_w))) / 2)

    qr_rect = pymupdf.Rect(left, rect.y0 + (rect.height - qr_side) / 2, left + qr_side,
                           rect.y0 + (rect.height + qr_side) / 2)
    page.insert_image(qr_rect, stream=_qr_png(stamp_qr_text(signer, when)))
    x = qr_rect.x1 + gap
    y = rect.y0 + (rect.height - block_h) / 2 + label_size
    page.insert_text((x, y), label, fontname="helv", fontsize=label_size, color=(0.25, 0.25, 0.25))
    y += label_size * 0.3 + size * 1.1
    for line in lines:
        page.insert_text((x, y), line, fontname="hebo", fontsize=size, color=(0, 0, 0))
        y += size * 1.2
    page.insert_text((x, y + date_size * 0.2), date_text, fontname="helv", fontsize=date_size,
                     color=(0.35, 0.35, 0.35))


def signed_by(data: bytes) -> list[str]:
    """Titulares de las firmas que contiene un PDF (para comprobar el resultado)."""
    from pyhanko.pdf_utils.reader import PdfFileReader

    reader = PdfFileReader(io.BytesIO(data), strict=False)
    names = []
    for sig in reader.embedded_signatures:
        cert = sig.signer_cert
        names.append(cert.subject.native.get("common_name", "") if cert else "")
    return names
