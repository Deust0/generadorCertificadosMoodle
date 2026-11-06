"""Firma electrónica con certificados .p12 de prueba generados al vuelo (no reales)."""

import datetime as dt
import io

import pymupdf
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

from certgen.services import esign
from certgen.services.signature_image import prepare_signature
from fake_moodle import sample_pdf_with_signature, signature_image

PASSWORD = "solo-para-pruebas"


def make_p12(path, cn, days=365):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "CA de prueba")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=2))
            .not_valid_after(now + dt.timedelta(days=days)).sign(key, hashes.SHA256()))
    path.write_bytes(pkcs12.serialize_key_and_certificates(
        cn.encode(), key, cert, None, serialization.BestAvailableEncryption(PASSWORD.encode())))
    return path


@pytest.fixture
def p12s(tmp_path):
    return (make_p12(tmp_path / "rep.p12", "RAÚL PRUEBA VEGA"), make_p12(tmp_path / "ins.p12", "MARÍA PRUEBA"),
            make_p12(tmp_path / "old.p12", "VENCIDO", days=-1))


def test_errores_claros(p12s, tmp_path):
    rep, _, old = p12s
    with pytest.raises(esign.SignatureFileError, match="Contraseña incorrecta"):
        esign.load_signer(rep, "mala", "F")
    with pytest.raises(esign.SignatureFileError, match="venció"):
        esign.load_signer(old, PASSWORD, "F")
    (tmp_path / "x.pdf").write_bytes(b"%PDF")
    with pytest.raises(esign.SignatureFileError, match="debe ser .p12"):
        esign.load_signer(tmp_path / "x.pdf", PASSWORD, "F")
    assert esign.read_p12(rep, PASSWORD).holder == "RAÚL PRUEBA VEGA"


def test_sello_visible_reemplaza_la_imagen(p12s, tmp_path):
    rep, ins, _ = p12s
    firma = tmp_path / "firma.jpg"
    signature_image(firma)
    png = prepare_signature(firma, "firma_representante").png
    pdf = sample_pdf_with_signature(png)
    slots = {"firma_representante": esign.SignatureSlot(0, 174, 145, 50, 20),
             "firma_profesor": esign.SignatureSlot(0, 74, 145, 50, 20)}
    signers = [esign.load_signer(rep, PASSWORD, "Firma1", "Certificado", "Cuenca", slot="firma_representante"),
               esign.load_signer(ins, PASSWORD, "Firma2", "Certificado", "Cuenca", slot="firma_profesor")]
    signed = esign.sign_pdf(pdf, signers, slots)

    assert esign.signed_by(signed) == ["RAÚL PRUEBA VEGA", "MARÍA PRUEBA"]
    page = pymupdf.open(stream=signed)[0]
    text = page.get_text()
    assert text.count("Firmado electrónicamente por:") == 2
    assert "RAÚL PRUEBA" in text and "MARÍA PRUEBA" in text
    assert {w.field_name for w in page.widgets()} == {"Firma1", "Firma2"}

    # La imagen de la firma manuscrita quedó vacía (se reemplazó por el sello)
    original = pymupdf.open(stream=pdf)[0]
    xref = next(i["xref"] for i in original.get_image_info(xrefs=True) if i["bbox"][0] > 400)
    assert pymupdf.open(stream=signed).extract_image(xref)["width"] <= 2

    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext
    for sig in PdfFileReader(io.BytesIO(signed)).embedded_signatures:
        status = validate_pdf_signature(sig, ValidationContext(trust_roots=[sig.signer_cert],
                                                               allow_fetching=False))
        assert status.intact and status.valid


def test_sin_recuadro_la_firma_es_invisible(p12s):
    rep, _, _ = p12s
    doc = pymupdf.open()
    doc.new_page()
    signer = esign.load_signer(rep, PASSWORD, "Firma1", slot="firma_representante")
    signed = esign.sign_pdf(doc.tobytes(), [signer], {})
    assert esign.signed_by(signed) == ["RAÚL PRUEBA VEGA"]
    assert "Firmado electrónicamente" not in pymupdf.open(stream=signed)[0].get_text()
