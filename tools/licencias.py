"""
Herramienta del desarrollador para crear códigos de activación del Generador de Certificados.

La CLAVE PRIVADA está en la carpeta licencias_privadas/ de este repositorio PRIVADO (si no
existe, se usa %USERPROFILE%\\Documents\\GeneradorCertificados-Licencias). Quien la tenga
puede crear códigos válidos: nunca haga público el repositorio ni comparta esa carpeta.

Uso:
    python tools/licencias.py crear-clave
        Crea el par de claves y muestra la clave pública para pegarla en certgen/licensing.py.

    python tools/licencias.py periodos --hasta 2030 --por-semestre 5
        Códigos de PERIODO por semestre (desde el semestre actual hasta 2030). Cada uno se activa
        dentro de su semestre y da 6 meses de uso. Se guardan en codigos_periodo.csv.

    python tools/licencias.py equipo --codigo-equipo ABCD-EFGH-IJKLM --hasta 2027-06-30
        Código de EQUIPO: solo funciona en el equipo que mostró ese «código de equipo».

    python tools/licencias.py verificar GC-XXXXX-...
        Muestra los datos de un código.
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from certgen import licensing as lic  # noqa: E402

REPO_DIR = Path(__file__).resolve().parents[1] / "licencias_privadas"
HOME_DIR = Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "GeneradorCertificados-Licencias"
# Se usa la carpeta del repositorio (privado) si existe; si no, la de Documentos
DEFAULT_DIR = REPO_DIR if REPO_DIR.exists() else HOME_DIR
KEY_FILE = "clave_privada_licencias.pem"
SERIALS_FILE = "series.json"


def folder(args) -> Path:
    path = Path(args.carpeta or DEFAULT_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_key(base: Path) -> Ed25519PrivateKey:
    path = base / KEY_FILE
    if not path.exists():
        sys.exit(f"No existe {path}. Ejecute primero: python tools/licencias.py crear-clave")
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


def public_b64(key: Ed25519PrivateKey) -> str:
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def next_serials(base: Path, count: int) -> list[int]:
    path = base / SERIALS_FILE
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"ultimo": 1000}
    start = data["ultimo"] + 1
    data["ultimo"] += count
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return list(range(start, start + count))


def sign(key: Ed25519PrivateKey, payload: bytes) -> str:
    return lic.encode_code(payload, key.sign(payload))


def semesters(first: date, last_year: int):
    year, half = first.year, 1 if first.month <= 6 else 2
    while year <= last_year:
        start = date(year, 1, 1) if half == 1 else date(year, 7, 1)
        end = date(year, 6, 30) if half == 1 else date(year, 12, 31)
        yield f"{year}-S{half}", start, end
        year, half = (year, 2) if half == 1 else (year + 1, 1)


def append_csv(path: Path, rows: list[dict]) -> None:
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
        if new:
            writer.writeheader()
        writer.writerows(rows)


# ─── Comandos ─────────────────────────────────────────────────────────────────
def cmd_crear_clave(args) -> None:
    base = folder(args)
    path = base / KEY_FILE
    if path.exists() and not args.forzar:
        sys.exit(f"Ya existe {path}. Si la reemplaza, los códigos anteriores dejarán de valer "
                 "en las versiones nuevas del programa. Use --forzar solo si está seguro.")
    key = Ed25519PrivateKey.generate()
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    (base / "clave_publica.txt").write_text(public_b64(key) + "\n", encoding="utf-8")
    print(f"Clave privada: {path}  (¡haga copia de seguridad y no la comparta!)")
    print(f'Clave pública (pegar en certgen/licensing.py → PUBLIC_KEY_B64):\n{public_b64(key)}')


def cmd_periodos(args) -> None:
    base = folder(args)
    key = load_key(base)
    first = date.fromisoformat(args.desde) if args.desde else date.today()
    rows = []
    for name, start, end in semesters(first, args.hasta):
        for serial in next_serials(base, args.por_semestre):
            code = sign(key, lic.pack_payload(lic.KIND_PERIOD, serial, start, end, args.meses))
            rows.append({"serie": serial, "semestre": name, "activar_desde": start.isoformat(),
                         "activar_hasta": end.isoformat(), "meses": args.meses,
                         "vence_como_maximo": lic.add_months(end, args.meses).isoformat(),
                         "codigo": code, "cliente": "", "entregado": ""})
    out = base / "codigos_periodo.csv"
    append_csv(out, rows)
    print(f"{len(rows)} códigos de periodo agregados a {out}")


def cmd_equipo(args) -> None:
    base = folder(args)
    key = load_key(base)
    machine = lic.parse_machine_code(args.codigo_equipo)
    until = date.fromisoformat(args.hasta) if args.hasta else lic.add_months(date.today(), args.meses)
    serial = next_serials(base, 1)[0]
    code = sign(key, lic.pack_payload(lic.KIND_MACHINE, serial, date.today(), until, args.meses, machine))
    append_csv(base / "codigos_equipo.csv", [{
        "serie": serial, "codigo_equipo": args.codigo_equipo.upper(), "vence": until.isoformat(),
        "cliente": args.cliente or "", "emitido": datetime.now().isoformat(timespec="seconds"), "codigo": code}])
    print(f"Código de EQUIPO (vence {until:%d/%m/%Y}):\n{code}")


def cmd_verificar(args) -> None:
    base = folder(args)
    pub = load_key(base).public_key() if (base / KEY_FILE).exists() else None
    code = lic.parse_code(args.codigo, pub)
    print(f"Tipo: {code.label} · serie {code.serial} · meses {code.months}")
    if code.kind == lic.KIND_PERIOD:
        print(f"Activable del {code.start:%d/%m/%Y} al {code.end:%d/%m/%Y}")
    else:
        print(f"Equipo {lic._b32encode(code.machine)} · vence {code.end:%d/%m/%Y}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Códigos de activación del Generador de Certificados")
    parser.add_argument("--carpeta", help=f"Carpeta privada de licencias (por defecto {DEFAULT_DIR})")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("crear-clave")
    p.add_argument("--forzar", action="store_true")
    p.set_defaults(func=cmd_crear_clave)
    p = sub.add_parser("periodos")
    p.add_argument("--desde", help="AAAA-MM-DD (por defecto hoy: empieza en el semestre actual)")
    p.add_argument("--hasta", type=int, default=2030, help="Último año (incluido)")
    p.add_argument("--por-semestre", type=int, default=5)
    p.add_argument("--meses", type=int, default=6)
    p.set_defaults(func=cmd_periodos)
    p = sub.add_parser("equipo")
    p.add_argument("--codigo-equipo", required=True)
    p.add_argument("--hasta", help="AAAA-MM-DD (por defecto hoy + meses)")
    p.add_argument("--meses", type=int, default=6)
    p.add_argument("--cliente")
    p.set_defaults(func=cmd_equipo)
    p = sub.add_parser("verificar")
    p.add_argument("codigo")
    p.set_defaults(func=cmd_verificar)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
