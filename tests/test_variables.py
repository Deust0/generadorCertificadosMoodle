from datetime import date

import pytest

from certgen.services import variables as v


def test_aliases_y_mayusculas():
    assert v.normalize_key("Docente") == "profesor"
    assert v.normalize_key("Institución") == "institucion"
    assert v.normalize_key("fecha_emision") == "fecha_emision"     # ya no es sinónimo de {{fecha}}
    assert v.normalize_key("firma_instructor") == "firma_profesor"
    assert v.normalize_key("nombre_curso") == "curso"


def test_sustitucion_con_filtros_y_escape():
    text, missing = v.substitute("{{curso|mayus}} en {{ciudad}} — {{modalidad|minus}} {{falta}}",
                                 {"curso": "Liderazgo & Equipo", "ciudad": "Cuenca", "modalidad": "Presencial"})
    assert text.startswith("LIDERAZGO &amp; EQUIPO en Cuenca — presencial")
    assert missing == {"falta"}


def test_avisos_de_marcadores_mal_escritos():
    _, warnings = v.find_placeholders("Otorgado en {ciudad} {{x|raro}}")
    assert any("{ciudad}" in w for w in warnings)
    assert any("raro" in w for w in warnings)


def test_orden_logico_de_campos_y_firmas():
    scan = v.scan_texts({1: "{{modalidad}} {{curso}} {{lugar}} {{ciudad}}"})
    scan.images = {"firma_representante": [9]}
    assert [s.key for s in scan.specs] == ["curso", "ciudad", "modalidad", "firma_representante", "lugar"]
    assert v.spec_for("firma_x").kind == v.KIND_IMAGE
    assert v.spec_for("fecha_inicio").kind == v.KIND_DATE


@pytest.mark.parametrize("value,ok", [("Quito", True), ("", False), ("<b>x</b>", False), ("x" * 151, False),
                                      ("Hola 😀", False)])
def test_validacion(value, ok):
    assert (v.validate_value(v.STANDARD["ciudad"], value) is None) is ok


def test_fechas_y_duracion():
    assert v.format_date(date(2026, 7, 11), "4 de noviembre de 2026") == "11 de julio de 2026"
    assert v.format_duration("1", "horas") == "1 hora"
    assert v.format_duration("40", "horas") == "40 horas"
    with pytest.raises(ValueError):
        v.format_duration("0", "horas")


def test_rango_de_fechas_sin_huecos():
    assert v.format_date_range(date(2026, 7, 11), date(2026, 7, 11)) == "el 11 de julio de 2026"
    assert v.format_date_range(date(2026, 7, 11), date(2026, 7, 15)) == "del 11 al 15 de julio de 2026"
    assert v.format_date_range(date(2026, 7, 28), date(2026, 8, 2)) == "del 28 de julio al 2 de agosto de 2026"
    assert v.format_date_range(date(2026, 12, 28), date(2027, 1, 2)) ==         "del 28 de diciembre de 2026 al 2 de enero de 2027"
    with pytest.raises(ValueError):
        v.format_date_range(date(2026, 7, 15), date(2026, 7, 11))
    assert "Virtual" in v.STANDARD["modalidad"].choices and "Remota" not in v.STANDARD["modalidad"].choices


def test_nombres_con_mayuscula_inicial():
    from certgen.services.names import needs_fix, proper_name
    assert proper_name("MARÍA JOSÉ DE LOS ÁNGELES PÉREZ-LÓPEZ") == "María José de los Ángeles Pérez-López"
    assert proper_name("DEL VALLE ORTIZ") == "Del Valle Ortiz"
    assert needs_fix("MARÍA PÉREZ") and not needs_fix("María Pérez")
