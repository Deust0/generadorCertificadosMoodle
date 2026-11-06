# -*- mode: python ; coding: utf-8 -*-
# Receta de PyInstaller para generar dist/GeneradorCertificados.exe
# Uso:  python -m PyInstaller --noconfirm --clean GeneradorCertificados.spec

from PyInstaller.utils.hooks import collect_all

datas = [("assets/icon.ico", "assets")]
binaries = []
hiddenimports = ["keyring.backends.Windows", "qrcode", "qrcode.image.pil"]

for package in ("customtkinter", "pymupdf", "pyhanko", "pyhanko_certvalidator"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["matplotlib", "numpy", "pandas", "scipy", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="GeneradorCertificados",
    icon="assets/icon.ico",
    version="version_info.txt",
    console=False,
    upx=False,
    debug=False,
    strip=False,
    runtime_tmpdir=None,
)
