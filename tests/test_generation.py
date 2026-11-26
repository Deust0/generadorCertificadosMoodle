"""El administrador solo descarga certificados ya emitidos: si no, el QR saldría sin código."""
from pathlib import Path

from certgen.services import certificates
from certgen.services.certificates import MODE_ADMIN, MODE_AUTO, GenerationOptions, Student

PDF = b"%PDF-1.4 fake"


class Manager:
    def __init__(self, issued):
        self.issued, self.downloads = issued, []

    def issued_user_ids(self, _cmid):
        return set(self.issued)

    def download_issue(self, _cmid, uid):
        self.downloads.append(uid)
        return PDF   # Moodle entrega PDF aunque no esté emitido (con el QR vacío)


def run(tmp_path: Path, mode, monkeypatch, issued=(1,)):
    logged_in = []

    class Web:
        def __init__(self, *_a, **_k):
            pass

        def login(self, username, _pw):
            logged_in.append(username)

        def logout(self):
            pass

    monkeypatch.setattr(certificates, "MoodleWebSession", Web)
    monkeypatch.setattr(certificates, "download_own_certificate", lambda _w, _c: PDF)
    monkeypatch.setattr(certificates, "_save", lambda row, *_a: row)
    manager = Manager(issued)
    students = [Student(1, "0101", "Uno"), Student(2, "0202", "Dos")]
    opts = GenerationOptions(cmid=7, output_dir=tmp_path, mode=mode, delay_seconds=0)
    rows = certificates.generate_certificates("https://x", manager, students, opts, lambda m: None,
                                              lambda v: None, lambda r: None)
    return manager, logged_in, rows


def test_auto_emite_como_estudiante_los_no_emitidos(tmp_path, monkeypatch):
    manager, logged_in, rows = run(tmp_path, MODE_AUTO, monkeypatch)
    assert manager.downloads == [1]          # solo el emitido se descarga como administrador
    assert logged_in == ["0202"]             # el otro se emite con su cuenta (QR con código)
    assert [r.detail for r in rows] == ["Administrador", "Estudiante"]


def test_admin_no_descarga_certificados_sin_emitir(tmp_path, monkeypatch):
    manager, logged_in, rows = run(tmp_path, MODE_ADMIN, monkeypatch)
    assert manager.downloads == [1] and not logged_in
    assert rows[1].status == "error"


def test_rehace_pdf_existente_sin_emitir(tmp_path, monkeypatch):
    for name in ("UNO_0101.pdf", "DOS_0202.pdf"):
        (tmp_path / name).write_bytes(PDF)
    manager, logged_in, rows = run(tmp_path, MODE_AUTO, monkeypatch)
    assert rows[0].status == "omitido"       # emitido y ya descargado
    assert logged_in == ["0202"]             # su PDF anterior tenía el QR vacío: se rehace
