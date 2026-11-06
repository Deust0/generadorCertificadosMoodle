"""
Licencias por código de activación, sin servidor.

Cada código está firmado digitalmente (Ed25519) con una clave privada que solo tiene el
desarrollador; la app trae únicamente la clave pública, así que no se pueden fabricar
códigos ni modificarlos (cambiar fechas, duración o equipo).

Tipos de código:
- PERIODO: se genera por adelantado. Solo se puede activar dentro de su ventana (un semestre)
  y da 6 meses de uso desde la activación (nunca más allá de 6 meses después del fin de la ventana).
- EQUIPO: se genera para el «código de equipo» que muestra la app. Solo funciona en ese equipo
  y vence en una fecha fija. Es el que impide de verdad que un código se use en otra máquina.

Protecciones locales (cada inicio de la app):
- la activación queda ligada al equipo (MachineGuid de Windows) y cifrada con DPAPI, así que
  copiar el archivo a otro equipo o usuario no sirve;
- se guarda en dos lugares (archivo en %APPDATA% y registro de Windows);
- cada código es de un solo uso en el equipo: no se puede volver a activar para ganar tiempo;
- se detecta si se atrasó el reloj del sistema para alargar la vigencia.

Límite sin servidor: un código de PERIODO podría activarse en otro equipo distinto, porque la
app no puede consultar dónde se usó. Para evitarlo, use códigos de EQUIPO.
"""

from __future__ import annotations

import base64
import calendar
import ctypes
import hashlib
import json
import struct
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .config import config_dir

# Clave pública con la que se verifican los códigos (la privada NO está en el programa)
PUBLIC_KEY_B64 = "IfeLGsyE/erMxWDqHFJgcIIwvtVxDdzj/SwUtcY1TiI="

VERSION = 1
KIND_PERIOD, KIND_MACHINE = 1, 2
EPOCH = date(2024, 1, 1)
PAYLOAD = struct.Struct(">BBIHHB8s")          # versión, tipo, serie, inicio, fin, meses, equipo
SIGNATURE_LEN = 64
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"   # base32 de Crockford (sin I, L, O, U)
PREFIX = "GC"
CLOCK_TOLERANCE = timedelta(days=2)
WARN_DAYS = 15
REG_PATH = r"Software\GeneradorCertificados"
REG_VALUE = "Licencia"
STORE_ENTROPY = b"GeneradorCertificados/licencia/v1"


class LicenseError(ValueError):
    pass


# ─── Códigos ──────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Code:
    kind: int
    serial: int
    start: date          # PERIODO: desde cuándo se puede activar · EQUIPO: emisión
    end: date            # PERIODO: último día para activar · EQUIPO: vencimiento
    months: int
    machine: bytes       # 8 bytes del equipo (EQUIPO) o ceros (PERIODO)
    text: str            # código normalizado

    @property
    def label(self) -> str:
        return "periodo" if self.kind == KIND_PERIOD else "equipo"


def _b32encode(data: bytes) -> str:
    number, bits = int.from_bytes(data, "big"), len(data) * 8
    chars = (bits + 4) // 5
    number <<= chars * 5 - bits
    return "".join(ALPHABET[(number >> (5 * i)) & 31] for i in reversed(range(chars)))


def _b32decode(text: str, length: int) -> bytes:
    bits = length * 8
    chars = (bits + 4) // 5
    if len(text) != chars:
        raise LicenseError("El código está incompleto o tiene caracteres de más.")
    number = 0
    for ch in text:
        if ch not in ALPHABET:
            raise LicenseError(f"El código tiene un carácter no válido: «{ch}».")
        number = number * 32 + ALPHABET.index(ch)
    return (number >> (chars * 5 - bits)).to_bytes(length, "big")


def normalize(text: str) -> str:
    """Quita espacios, guiones y el prefijo; acepta minúsculas y O/I/L confundidas con 0/1."""
    clean = "".join(text.split()).upper().replace("-", "")
    if clean.startswith(PREFIX):
        clean = clean[len(PREFIX):]
    return clean.translate(str.maketrans({"O": "0", "I": "1", "L": "1"}))


def format_code(raw: str) -> str:
    groups = [raw[i:i + 5] for i in range(0, len(raw), 5)]
    return PREFIX + "-" + "-".join(groups)


def encode_code(payload: bytes, signature: bytes) -> str:
    return format_code(_b32encode(payload + signature))


def pack_payload(kind: int, serial: int, start: date, end: date, months: int, machine: bytes = b"") -> bytes:
    return PAYLOAD.pack(VERSION, kind, serial, (start - EPOCH).days, (end - EPOCH).days, months,
                        (machine or b"\0" * 8)[:8].ljust(8, b"\0"))


def _public_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        return Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIC_KEY_B64))
    except Exception:  # noqa: BLE001
        raise LicenseError("Este programa no tiene configurada la clave de licencias.") from None


def parse_code(text: str, public_key=None) -> Code:
    """Decodifica y verifica la firma del código. Lanza LicenseError si no es auténtico."""
    from cryptography.exceptions import InvalidSignature

    raw = normalize(text)
    if not raw:
        raise LicenseError("Escriba o pegue el código de activación.")
    data = _b32decode(raw, PAYLOAD.size + SIGNATURE_LEN)
    payload, signature = data[:PAYLOAD.size], data[PAYLOAD.size:]
    try:
        (public_key or _public_key()).verify(signature, payload)
    except InvalidSignature:
        raise LicenseError("El código de activación no es válido (revise que esté completo y sin errores).") \
            from None
    version, kind, serial, start, end, months, machine = PAYLOAD.unpack(payload)
    if version != VERSION or kind not in (KIND_PERIOD, KIND_MACHINE):
        raise LicenseError("Este código es de otra versión del programa.")
    return Code(kind, serial, EPOCH + timedelta(days=start), EPOCH + timedelta(days=end), months, machine,
                format_code(raw))


def add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


# ─── Equipo ───────────────────────────────────────────────────────────────────
def machine_guid() -> str:
    if sys.platform == "win32":
        import winreg
        flags = winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, flags) as key:
                return str(winreg.QueryValueEx(key, "MachineGuid")[0])
        except OSError:
            pass
    import uuid
    return f"node-{uuid.getnode():x}"


def machine_hash(guid: str | None = None) -> bytes:
    return hashlib.sha256(b"GC-EQUIPO|" + (guid or machine_guid()).encode()).digest()[:8]


def machine_code(guid: str | None = None) -> str:
    """Código de equipo que el cliente envía para pedir un código de EQUIPO (13 caracteres)."""
    raw = _b32encode(machine_hash(guid))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def parse_machine_code(text: str) -> bytes:
    return _b32decode(normalize(text), 8)


# ─── Almacenamiento protegido (DPAPI + archivo + registro) ────────────────────
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    if sys.platform != "win32":  # la app es para Windows; en otros sistemas solo se codifica
        return data
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    src = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    ent = _Blob(len(STORE_ENTROPY), ctypes.cast(ctypes.create_string_buffer(STORE_ENTROPY, len(STORE_ENTROPY)),
                                                ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    func = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    # 0x1 = CRYPTPROTECT_UI_FORBIDDEN; sin LOCAL_MACHINE: solo este usuario de Windows puede leerlo
    if not func(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out)):
        raise LicenseError("No se pudo leer la licencia guardada en este equipo.")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def store_path() -> Path:
    return config_dir() / "licencia.dat"


def _read_registry() -> bytes | None:
    if sys.platform != "win32":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH) as key:
            return bytes(winreg.QueryValueEx(key, REG_VALUE)[0])
    except OSError:
        return None


def _write_registry(blob: bytes) -> None:
    if sys.platform != "win32":
        return
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_PATH) as key:
            winreg.SetValueEx(key, REG_VALUE, 0, winreg.REG_BINARY, blob)
    except OSError:
        pass


def _decode_store(blob: bytes | None) -> dict | None:
    if not blob:
        return None
    try:
        return json.loads(_dpapi(base64.b64decode(blob), protect=False).decode("utf-8"))
    except Exception:  # noqa: BLE001 - dañado, de otro usuario/equipo o manipulado
        return None


def load_state() -> dict:
    """Une lo guardado en el archivo y en el registro (si uno se borró, se recupera del otro)."""
    try:
        file_blob = store_path().read_bytes()
    except OSError:
        file_blob = None
    states = [s for s in (_decode_store(file_blob), _decode_store(_read_registry())) if s]
    state = {"used": [], "last_seen": "", "active": None, "machine": ""}
    for s in states:
        state["used"] = sorted(set(state["used"]) | set(s.get("used", [])))
        state["last_seen"] = max(state["last_seen"], s.get("last_seen", ""))
        current = s.get("active")
        if current and (not state["active"] or current.get("expires", "") > state["active"].get("expires", "")):
            state["active"] = current
        state["machine"] = state["machine"] or s.get("machine", "")
    return state


def save_state(state: dict) -> None:
    blob = base64.b64encode(_dpapi(json.dumps(state, sort_keys=True).encode("utf-8"), protect=True))
    path = store_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(blob)
    tmp.replace(path)
    _write_registry(blob)


# ─── Estado de la licencia ────────────────────────────────────────────────────
@dataclass
class LicenseStatus:
    valid: bool
    message: str
    expires: date | None = None
    serial: int | None = None
    kind: str = ""

    @property
    def days_left(self) -> int:
        return (self.expires - _today()).days if self.expires else 0

    @property
    def expiring_soon(self) -> bool:
        return self.valid and self.days_left <= WARN_DAYS


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today() -> date:
    return datetime.now().date()


def _clock_check(state: dict, now: datetime) -> None:
    if state.get("last_seen"):
        last = datetime.fromisoformat(state["last_seen"])
        if now + CLOCK_TOLERANCE < last:
            raise LicenseError("La fecha del sistema está atrasada respecto del último uso del programa. "
                               "Corrija la fecha y hora de Windows.")


def check(public_key=None, now: datetime | None = None, guid: str | None = None) -> LicenseStatus:
    """Valida la activación guardada. Se llama al iniciar la app y antes de las tareas importantes."""
    now = now or _now()
    state = load_state()
    active = state.get("active")
    if not active:
        return LicenseStatus(False, "El programa no está activado. Ingrese un código de activación.")
    try:
        code = parse_code(active["code"], public_key)
        if state.get("machine") != machine_hash(guid).hex():
            raise LicenseError("La activación guardada corresponde a otro equipo. Ingrese un código nuevo.")
        if code.kind == KIND_MACHINE and code.machine != machine_hash(guid):
            raise LicenseError("Este código de activación es de otro equipo.")
        _clock_check(state, now)
    except LicenseError as e:
        return LicenseStatus(False, str(e))
    expires = date.fromisoformat(active["expires"])
    state["last_seen"] = max(state.get("last_seen", ""), now.isoformat())
    try:
        save_state(state)
    except Exception:  # noqa: BLE001 - no impedir el uso por un error al guardar la fecha
        pass
    if now.astimezone().date() > expires:
        return LicenseStatus(False, f"La licencia venció el {expires:%d/%m/%Y}. Ingrese un código nuevo.",
                             expires, code.serial, code.label)
    return LicenseStatus(True, f"Licencia vigente hasta el {expires:%d/%m/%Y}.", expires, code.serial, code.label)


def activate(text: str, public_key=None, now: datetime | None = None, guid: str | None = None) -> LicenseStatus:
    """Activa (o renueva) con un código. Un código solo puede usarse una vez en este equipo."""
    now = now or _now()
    today = now.astimezone().date()
    code = parse_code(text, public_key)
    state = load_state()
    _clock_check(state, now)
    here = machine_hash(guid)
    if code.serial in state.get("used", []):
        raise LicenseError("Este código de activación ya fue utilizado en este equipo. Solicite uno nuevo.")

    current = state.get("active")
    current_end = date.fromisoformat(current["expires"]) if current else None
    if code.kind == KIND_MACHINE:
        if code.machine != here:
            raise LicenseError("Este código de activación es para otro equipo. Envíe su código de equipo "
                               f"({machine_code(guid)}) para recibir el correcto.")
        if today > code.end:
            raise LicenseError(f"Este código venció el {code.end:%d/%m/%Y}.")
        expires = code.end
    else:
        if today < code.start:
            raise LicenseError(f"Este código se puede activar a partir del {code.start:%d/%m/%Y}.")
        if today > code.end:
            raise LicenseError(f"Este código debía activarse hasta el {code.end:%d/%m/%Y}; ya no es válido.")
        # Renovación anticipada: los meses se suman desde el vencimiento actual
        base = max(today, current_end) if current_end and state.get("machine") == here.hex() else today
        expires = min(add_months(base, code.months), add_months(code.end, code.months))

    state["used"] = sorted(set(state.get("used", [])) | {code.serial})
    state["active"] = {"code": code.text, "serial": code.serial, "expires": expires.isoformat(),
                       "activated": now.isoformat(), "kind": code.label}
    state["machine"] = here.hex()
    state["last_seen"] = max(state.get("last_seen", ""), now.isoformat())
    save_state(state)
    return LicenseStatus(True, f"Programa activado. Licencia vigente hasta el {expires:%d/%m/%Y}.", expires,
                         code.serial, code.label)
