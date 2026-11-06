import io

import pytest
from PIL import Image

from certgen.services.signature_image import SignatureError, prepare_signature
from fake_moodle import signature_image


def test_quita_fondo_y_ajusta_al_recuadro(tmp_path):
    src = tmp_path / "firma.jpg"
    signature_image(src)
    result = prepare_signature(src, "firma_profesor", (50, 20))
    img = Image.open(io.BytesIO(result.png))
    assert img.mode == "RGBA"
    assert abs(img.width / img.height - 2.5) < 0.02          # proporción del recuadro 50 × 20
    assert img.getpixel((2, 2))[3] == 0                      # esquina transparente (sin papel)
    assert result.filename.startswith("firma_profesor_") and result.path.is_file()


def test_errores(tmp_path):
    blank = tmp_path / "blanco.png"
    Image.new("RGB", (200, 100), "white").save(blank)
    with pytest.raises(SignatureError, match="en blanco"):
        prepare_signature(blank, "firma_x")
    with pytest.raises(SignatureError, match="Formato"):
        (tmp_path / "a.pdf").write_bytes(b"%PDF")
        prepare_signature(tmp_path / "a.pdf", "firma_x")
    with pytest.raises(SignatureError, match="No se encontró"):
        prepare_signature(tmp_path / "no.png", "firma_x")
