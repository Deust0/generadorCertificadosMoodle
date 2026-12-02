"""Los nombres conservan y recuperan las tildes que les corresponden."""
from certgen.services.names import add_accents, needs_fix, proper_name
from certgen.services.profile import complete_profiles


def test_pone_tildes_sin_cambiar_mayusculas():
    assert add_accents("ANGELICA LILIANA") == "ANGÉLICA LILIANA"
    assert add_accents("Jimenez Fernandez", surname=True) == "Jiménez Fernández"
    assert add_accents("kevin andres ordoñez", surname=True) == "kevin andrés ordóñez"
    assert add_accents("Chalen Jordan", surname=True) == "Chalén Jordán"
    assert add_accents("Jordan Steven") == "Jordan Steven"          # nombre en inglés: sin tilde


def test_respeta_lo_ya_escrito_y_lo_desconocido():
    assert add_accents("MARÍA JOSÉ PÉREZ") == "MARÍA JOSÉ PÉREZ"
    assert add_accents("Luis Felipe Robayo Sigcho", surname=True) == "Luis Felipe Robayo Sigcho"
    assert add_accents("Peña Pena", surname=True) == "Peña Pena"
    assert add_accents("María-Perez", surname=True) == "María-Pérez"


def test_mayuscula_inicial_con_tildes():
    assert proper_name("MARIA JOSE DE LOS ANGELES") == "María José de los Ángeles"
    assert proper_name("GARCIA PEREZ-LOPEZ", surname=True) == "García Pérez-López"
    assert needs_fix("Maria Perez") and not needs_fix("María Pérez")


class WS:
    def __init__(self, users):
        self.users, self.updates = users, []

    def get_users_by_username(self, names):
        return {u["username"]: u for u in self.users if u["username"] in names}

    def update_users(self, users):
        self.updates.extend(users)


def test_antes_de_generar_corrige_en_moodle():
    ws = WS([{"id": 1, "username": "a", "firstname": "Ana Cristina", "lastname": "Roman Vidal",
              "customfields": [{"shortname": "fechanacimiento", "value": "01/01/1990"}]},
             {"id": 2, "username": "b", "firstname": "Luis", "lastname": "Robayo",
              "customfields": [{"shortname": "fechanacimiento", "value": "01/01/1990"}]}])
    renamed = complete_profiles(ws, ["a", "b"], lambda m: None, birthdates=False)
    assert renamed == {"a": "Ana Cristina Román Vidal"}
    assert ws.updates == [{"id": 1, "firstname": "Ana Cristina", "lastname": "Román Vidal"}]
