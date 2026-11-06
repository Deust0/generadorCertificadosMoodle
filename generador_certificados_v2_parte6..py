#!/usr/bin/env python3
"""
Script para descargar certificados automáticamente desde claveempresarialec.net
Uso: python descargar_certificados.py
Requiere: cedulas.txt con una cédula por línea
"""

import requests
import os
import time
import re
from pathlib import Path

# ─── CONFIGURACIÓN ────────────────────────────────────────────────────────────
BASE_URL      = "https://www.claveempresarialec.net"
LOGIN_URL     = f"{BASE_URL}/login/index.php"
CERT_URL      = f"{BASE_URL}/mod/customcert/view.php"
CERT_ID       = 67          # id= en la URL de descarga del certificado
CEDULAS_FILE  = "cedulas_parte6.txt"
OUTPUT_DIR    = "certificados_parte6"
DELAY_BETWEEN = 2           # segundos entre cada descarga (cortesía al servidor)
# ──────────────────────────────────────────────────────────────────────────────


def get_login_token(session: requests.Session) -> str:
    """Obtiene el logintoken del formulario de inicio de sesión."""
    resp = session.get(LOGIN_URL, timeout=30)
    resp.raise_for_status()

    # Buscar el logintoken en el HTML
    match = re.search(r'name="logintoken"\s+value="([^"]+)"', resp.text)
    if not match:
        raise ValueError("No se encontró el logintoken en la página de login. "
                         "Verifica que el sitio esté disponible.")
    return match.group(1)


def login(session: requests.Session, cedula: str) -> bool:
    """
    Inicia sesión con la cédula como usuario y contraseña.
    Retorna True si el login fue exitoso.
    """
    token = get_login_token(session)

    payload = {
        "anchor":     "",
        "logintoken": token,
        "username":   cedula,
        "password":   cedula,
    }
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer":      LOGIN_URL,
        "Origin":       BASE_URL,
    }

    # allow_redirects=False para capturar la cookie antes de que Moodle
    # redirija al testsession check
    resp = session.post(LOGIN_URL, data=payload, headers=headers,
                        allow_redirects=True, timeout=30)

    # Moodle indica login fallido si redirige de vuelta al login sin testsession
    # o muestra mensaje de error en el HTML
    if "testsession" in resp.url or resp.url.rstrip("/") == LOGIN_URL.rstrip("/"):
        # Seguir la redirección de testsession manualmente si quedó en la URL
        pass

    # Comprobación fiable: si la cookie MoodleSession cambió y no hay mensaje
    # de error en la página, el login fue exitoso
    if "invalidlogin" in resp.text or "loginform" in resp.text.lower() and "loggedinas" not in resp.text:
        return False
    return True


def download_certificate(session: requests.Session, cedula: str, nombre: str, output_dir: Path) -> bool:
    """
    Descarga el certificado del usuario autenticado y lo guarda en output_dir.
    Retorna True si la descarga fue exitosa.
    """
    params = {"id": CERT_ID, "downloadown": 1}
    headers = {
        "Referer": f"{BASE_URL}/mod/customcert/view.php?id={CERT_ID}",
    }

    resp = session.get(CERT_URL, params=params, headers=headers,
                       stream=True, timeout=60)

    content_type = resp.headers.get("Content-Type", "")
    if "pdf" not in content_type:
        print(f"    ⚠  Respuesta inesperada (Content-Type: {content_type}). "
              "Puede que el usuario no tenga certificado disponible.")
        return False

    # Nombre del archivo: NOMBRE COMPLETO_CEDULA.pdf
    filename = f"{nombre}_{cedula}.pdf"
    filepath = output_dir / filename

    # Guardar progresivamente (streaming)
    total = int(resp.headers.get("Content-Length", 0))
    downloaded = 0

    with open(filepath, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)
                downloaded += len(chunk)

    size_kb = downloaded / 1024
    print(f"    ✔  Guardado: {filename}  ({size_kb:.1f} KB)")
    return True


def logout(session: requests.Session):
    """Cierra la sesión en Moodle."""
    try:
        # Obtener el logouttoken de cualquier página autenticada
        resp = session.get(f"{BASE_URL}/my/", timeout=15)
        match = re.search(r'logouturl.*?sesskey=([A-Za-z0-9]+)', resp.text)
        if match:
            sesskey = match.group(1)
            session.get(f"{BASE_URL}/login/logout.php?sesskey={sesskey}", timeout=15)
    except Exception:
        pass  # El logout es un extra; no interrumpir el flujo si falla


def leer_cedulas(filepath: str) -> list[tuple[str, str]]:
    """
    Lee el archivo con formato 'cedula,nombre completo'.
    Retorna lista de tuplas (cedula, nombre_en_mayusculas).
    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el archivo '{filepath}'.\n"
                                "Formato esperado por línea: cedula,Nombre Completo")
    usuarios = []
    with open(path, encoding="utf-8") as f:
        for i, linea in enumerate(f, 1):
            linea = linea.strip()
            if not linea or linea.startswith("#"):
                continue
            partes = linea.split(",", 1)
            if len(partes) != 2:
                print(f"    ⚠  Línea {i} ignorada (formato inválido): '{linea}'")
                continue
            cedula = partes[0].strip()
            nombre = partes[1].strip().upper()
            usuarios.append((cedula, nombre))
    return usuarios


def main():
    print("=" * 60)
    print("  Descarga automática de certificados - claveempresarialec.net")
    print("=" * 60)

    # Leer cédulas
    try:
        cedulas = leer_cedulas(CEDULAS_FILE)
    except FileNotFoundError as e:
        print(f"\n❌  {e}")
        return

    if not cedulas:
        print(f"\n❌  El archivo '{CEDULAS_FILE}' está vacío.")
        return

    print(f"\n📋  Usuarios encontrados: {len(cedulas)}")

    # Crear directorio de salida
    output_dir = Path(OUTPUT_DIR)
    output_dir.mkdir(exist_ok=True)
    print(f"📁  Carpeta de destino: {output_dir.resolve()}\n")

    # Estadísticas
    exitosos  = []
    fallidos  = []
    omitidos  = []

    for i, (cedula, nombre) in enumerate(cedulas, 1):
        print(f"[{i}/{len(cedulas)}] {nombre} ({cedula})")

        # Verificar si ya fue descargado
        existentes = list(output_dir.glob(f"*_{cedula}.pdf"))
        if existentes:
            print(f"    ⏩  Ya existe: {existentes[0].name}. Omitiendo.")
            omitidos.append(cedula)
            continue

        # Crear sesión nueva por usuario (cookies limpias)
        with requests.Session() as session:
            session.headers.update({
                "User-Agent": ("Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:149.0) "
                               "Gecko/20100101 Firefox/149.0"),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Encoding": "gzip, deflate, br",
            })

            # 1. Login
            try:
                ok = login(session, cedula)
            except Exception as e:
                print(f"    ❌  Error al iniciar sesión: {e}")
                fallidos.append(cedula)
                continue

            if not ok:
                print(f"    ❌  Login fallido. Verifica que la cédula sea correcta.")
                fallidos.append(cedula)
                continue

            print(f"    ✔  Login exitoso")

            # 2. Descargar certificado
            try:
                success = download_certificate(session, cedula, nombre, output_dir)
                if success:
                    exitosos.append(cedula)
                else:
                    fallidos.append(cedula)
            except Exception as e:
                print(f"    ❌  Error al descargar certificado: {e}")
                fallidos.append(cedula)

            # 3. Logout (opcional pero recomendado)
            logout(session)

        # Pausa entre usuarios
        if i < len(cedulas):
            time.sleep(DELAY_BETWEEN)

    # ─── Resumen final ────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("  RESUMEN")
    print("=" * 60)
    print(f"  ✔  Descargados exitosamente : {len(exitosos)}")
    print(f"  ⏩  Omitidos (ya existían)  : {len(omitidos)}")
    print(f"  ❌  Fallidos                : {len(fallidos)}")

    if fallidos:
        print("\n  Cédulas con error:")
        for c in fallidos:
            print(f"    - {c}")

    print(f"\n  Los certificados están en: {output_dir.resolve()}")
    print("=" * 60)


if __name__ == "__main__":
    main()