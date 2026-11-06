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
    # «A:», nombre y cédula comparten la línea base (diferencia < 0,5 mm tras redondear)
    base = lambda s: s.y + float(s.values["fontsize"]) * designer.PT_MM * (
        0.96 if designer.is_serif(s.values["font"]) else 0.985)
    bases = [base(specs[n]) for n in ("destinatario", "nombre_estudiante", "cedula")]
    assert max(bases) - min(bases) < 0.5
    # Bloques de firma simétricos respecto del centro
    assert specs["nombre_profesor"].x + specs["nombre_representante"].x == pytest.approx(2 * designer.CENTER_X)


def test_validacion_de_opciones():
    errors = designer.check_options(designer.DesignOptions(paragraph="hola {ciudad} <b>x", title=""))
    assert len(errors) == 3


@pytest.mark.parametrize("style", list(designer.STYLES))
def test_disenar_y_aplicar_con_nombre_largo(style, tmp_path):
    fake = FakeMoodle()
    result = designer.build_template(fake, designer.DesignOptions(style=style), lambda m: None,
                                     name="Prueba", source_tid=11)
    kinds = sorted(e["kind"] for e in fake.elements.values())
    assert kinds.count("image") == 2 and "qrcode" in kinds and "bgimage" in kinds and "studentname" in kinds
    assert result.template.id == 50

    firma = tmp_path / "firma.jpg"
    signature_image(firma)
    report = apply_certificate(fake, 67, 50, VALUES, lambda m: None, preview_name=LONG_NAME,
                               images={"firma_profesor": (str(firma), True),
                                       "firma_representante": (str(firma), True)})
    assert report.ok, report.problems
    assert any("nombre_estudiante" in a for a in report.adjustments)   # el nombre largo se achicó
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
