"""La fecha de nacimiento obligatoria se completa solo a quien no la tiene."""
from certgen.services.profile import DEFAULT_BIRTHDATE, complete_profiles


class WS:
    def __init__(self, users):
        self.users, self.updates = users, []

    def get_users_by_username(self, names):
        return {u["username"]: u for u in self.users if u["username"] in names}

    def update_users(self, users):
        self.updates.extend(users)


def test_solo_completa_vacias():
    ws = WS([
        {"id": 1, "username": "a", "customfields": [{"shortname": "fechanacimiento", "value": "13/07/1971"}]},
        {"id": 2, "username": "b", "customfields": [{"shortname": "fechanacimiento", "value": " "}]},
        {"id": 3, "username": "c"},
    ])
    assert complete_profiles(ws, ["a", "b", "c"], lambda m: None) == 2
    assert [u["id"] for u in ws.updates] == [2, 3]
    assert ws.updates[0]["customfields"] == [{"type": "fechanacimiento", "value": DEFAULT_BIRTHDATE}]
