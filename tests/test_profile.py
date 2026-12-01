"""Aviso claro cuando Moodle manda al estudiante a completar su perfil."""
from certgen.moodle.customcert import incomplete_profile_message

HTML = """
<div class="alert alert-info">La foto del perfil solo es agregada cuando todos los campos del perfil han sido guardados</div>
<form>
 <div class="form-group row fitem"><label for="a">Nombre</label><i class="icon" title="Requerido"></i>
  <input type="text" name="firstname" value="Ana"></div>
 <div class="form-group row fitem"><label for="b">Dirección de correo</label><i class="icon" title="Requerido"></i>
  <input type="text" name="email" value=""></div>
 <div class="form-group row fitem"><label for="c">Ciudad</label><input type="text" name="city" value=""></div>
</form>"""


def test_lista_campos_obligatorios_vacios():
    msg = incomplete_profile_message(HTML)
    assert msg.startswith("Perfil incompleto")
    assert "Dirección de correo" in msg
    assert "Nombre" not in msg.split("Campos vacíos:")[1]
    assert "Ciudad" not in msg            # no es obligatorio


def test_sin_formulario_reconocible():
    assert "Campos vacíos" not in incomplete_profile_message("<p>x</p>")
