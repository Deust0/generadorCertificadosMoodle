"""Diseñador de plantillas + «Aplicar al curso» con un Moodle simulado."""

import pytest

from certgen.moodle import MoodleError
from certgen.services import designer, layout
from certgen.services.certificate_setup import apply_certificate, signature_slots
from fake_moodle import LONG_NAME, FakeMoodle, signature_image

VALUES = {"curso": "Capacitación en habilidades blandas para el liderazgo y trabajo en equipo",
          "modalidad": "Presencial", "duracion": "8 horas", "ciudad": "Cuenca", "fecha": "11 de julio de 2026",
          "fecha_emision": "13 de julio de 2026", "profesor": "Ing. María Pérez Andrade",
          "cargo_profesor": "Instructor", "representante": "Raúl Flores Vega",
          "cargo_representante": "Representante Legal"}


def test_plan_dentro_de_margenes_y_alineado():
    specs = {s.name: s for s in designer.plan_layout(designer.DesignOptions())}
    for spec in specs.values():
        assert 0 <= spec.x <= designer.PAGE_W and 0 <= spec.y <= designer.PAGE_H
    name, ci, number = specs["nombre_estudiante"], specs["ci_etiqueta"], specs["cedula"]
    # «CI: cédula» debajo del nombre, con la misma letra y tamaño, centrado bajo el nombre
    assert ci.y > name.y and number.y == pytest.approx(ci.y, abs=0.01)
    assert ci.values["fontsize"] == name.values["fontsize"] == number.values["fontsize"]
    assert ci.values["font"] == name.values["font"] == number.values["font"]
    size = name.values["fontsize"]
    total = number.x + designer.text_width_mm("1712345675", name.values["font"], size) - ci.x
    assert ci.x + total / 2 == pytest.approx(name.x, abs=1.0)
    # Representante legal a la izquierda, instructor a la derecha, simétricos
    assert specs["nombre_representante"].x < specs["nombre_profesor"].x
    assert specs["nombre_profesor"].x + specs["nombre_representante"].x == pytest.approx(2 * designer.CENTER_X)


def test_modelos_del_cliente():
    assert len(designer.PRESETS) == 7
    for modality in ("presencial", "virtual"):
        options = designer.preset_options(f"Curso corto {modality} · solo representante legal")
        assert options.paragraph == designer.PARAGRAPHS[f"{modality}_dia"]
        short = {s.name: s for s in designer.plan_layout(options)}
        assert "firma_profesor" not in short and short["nombre_representante"].x == designer.CENTER_X
        assert (short["qr_verificacion"].x, short["qr_verificacion"].y) == designer.QR_BESIDE[:2]
    full = {s.name: s for s in designer.plan_layout(designer.preset_options("Virtual · un día"))}
    # Sin raya bajo el nombre; se mantiene «A:»
    assert "linea_nombre" not in full and full["destinatario"].values["text"] == "A:"
    # Con dos firmas, el QR va a la esquina inferior izquierda, separado de la firma del representante
    qr = full["qr_verificacion"]
    assert (qr.x, qr.y) == designer.QR_CORNER[:2]
    left_rule = full["linea_representante"].x - designer.text_width_mm(
        full["linea_representante"].values["text"], "times", 12) / 2
    assert left_rule - (qr.x + qr.values["width"]) >= 15
    assert qr.y + qr.values["height"] <= designer.PAGE_H - 15
    # Párrafo justificado
    assert 'text-align: justify' in full["parrafo"].values["text"]
    for key, text in designer.PARAGRAPHS.items():
        assert text.endswith("bajo el enfoque de educación continua.")
        assert ("{{fechas}}" in text) == key.endswith("rango")
        assert ("{{ciudad}}" in text) == key.startswith("presencial")


def test_validacion_de_opciones():
    errors = designer.check_options(designer.DesignOptions(paragraph="hola {ciudad} <b>x", title=""))
    assert len(errors) == 3


@pytest.mark.parametrize("style", list(designer.STYLES))
def test_disenar_y_aplicar_con_nombre_largo(style, tmp_path):
    very_long = LONG_NAME + " de la Torre Montalvo Benalcázar"
    fake = FakeMoodle(student_name=very_long)
    result = designer.build_template(fake, designer.DesignOptions(style=style), lambda m: None,
                                     name="Prueba", source_tid=11)
    kinds = sorted(e["kind"] for e in fake.elements.values())
    assert kinds.count("image") == 2 and "qrcode" in kinds and "bgimage" in kinds and "studentname" in kinds
    assert result.template.id == 50

    firma = tmp_path / "firma.jpg"
    signature_image(firma)
    report = apply_certificate(fake, 67, 50, VALUES, lambda m: None, preview_name=very_long,
                               images={"firma_profesor": (str(firma), True),
                                       "firma_representante": (str(firma), True)})
    assert report.ok, report.problems
    assert any("nombre_estudiante" in a for a in report.adjustments)   # el nombre larguísimo se achicó
    # «CI: cédula» se achicó con el nombre: misma letra y tamaño
    by_name = {e["fields"]["name"]: e["fields"] for e in fake.elements.values()}
    sizes = {by_name[n]["fontsize"] for n in ("nombre_estudiante", "ci_etiqueta", "cedula")}
    assert len({float(x) for x in sizes}) == 1
    issues, _ = layout.analyze(report.pdf, 1)
    assert not [i for i in issues if i.kind != "margen"]
    # Las dos firmas quedaron cargadas
    assert sum(1 for e in fake.elements.values() if e.get("image")) == 2
    # Los recuadros de firma se leen para el sello de la firma electrónica
    assert set(signature_slots(fake, 67)) == {"firma_profesor", "firma_representante"}


def test_faltan_datos():
    fake = FakeMoodle()
    designer.build_template(fake, designer.DesignOptions(), lambda m: None, name="P")
    with pytest.raises(MoodleError, match="Faltan datos"):
        apply_certificate(fake, 1, 50, {"ciudad": "Quito"}, lambda m: None)


def test_sin_codigo_bajo_el_qr_y_plantilla_virtual_por_rango():
    specs = designer.plan_layout(designer.preset_options("Curso virtual por rango de fechas · solo representante legal"))
    kinds = {s.kind for s in specs}
    names = {s.name for s in specs}
    assert "qrcode" in kinds and "code" not in kinds
    assert "firma_representante" in names and "firma_profesor" not in names
    assert "{{fechas}}" in next(s for s in specs if s.name == "parrafo").values["text"]
