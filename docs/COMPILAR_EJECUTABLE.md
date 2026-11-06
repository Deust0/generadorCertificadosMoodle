# Compilar el ejecutable (.exe)

El resultado es un único archivo `dist\GeneradorCertificados.exe` que funciona en cualquier
Windows 10/11 **sin instalar Python**.

## Opción A: con un clic

Haga doble clic en **`build_exe.bat`**. El script:

1. Crea un entorno virtual `.venv` (solo la primera vez).
2. Instala las dependencias de `requirements-dev.txt`.
3. Ejecuta PyInstaller con la receta `GeneradorCertificados.spec`.

Al final muestra `Listo: dist\GeneradorCertificados.exe`.

## Opción B: paso a paso (manual)

Abra **PowerShell** o **Símbolo del sistema** en la carpeta del proyecto.

### 1. Verificar Python

```bash
python --version
```

Debe ser 3.10 o superior. Si no lo tiene, instálelo desde <https://www.python.org/downloads/>
marcando **«Add python.exe to PATH»**.

### 2. Crear y activar un entorno virtual

```bash
python -m venv .venv
```

```bash
.venv\Scripts\activate
```

> El entorno virtual evita que PyInstaller meta en el `.exe` paquetes ajenos instalados en el
> equipo, lo que lo haría más pesado.

### 3. Instalar dependencias y PyInstaller

```bash
pip install -r requirements-dev.txt
```

### 4. (Opcional) Probar la app antes de compilar

```bash
python main.py
```

### 5. Compilar

```bash
python -m PyInstaller --noconfirm --clean GeneradorCertificados.spec
```

### 6. Resultado

```
dist\GeneradorCertificados.exe   ← el archivo que se entrega
build\                           ← temporales, se pueden borrar
```

## Compilar sin el archivo .spec

Equivalente en una sola línea, por si quiere ajustar opciones:

```bash
python -m PyInstaller --noconfirm --clean --onefile --windowed --name GeneradorCertificados --icon assets\icon.ico --add-data "assets\icon.ico;assets" --version-file version_info.txt --collect-all customtkinter --collect-all pymupdf --hidden-import keyring.backends.Windows main.py
```

| Opción | Para qué |
|---|---|
| `--onefile` | Un solo `.exe` (sin carpeta con DLLs). |
| `--windowed` | Sin ventana negra de consola. |
| `--icon` | Ícono del archivo. |
| `--add-data` | Incluye el ícono para la barra de la ventana. |
| `--version-file` | Nombre y versión en *Propiedades › Detalles*. |
| `--collect-all` | Incluye temas de CustomTkinter y librerías de PyMuPDF. |
| `--hidden-import` | Backend de keyring para guardar claves en Windows. |

## Cambiar la versión

Al publicar una versión nueva, actualice el número en:

1. `certgen/__init__.py` → `__version__`
2. `version_info.txt` → `filevers`, `prodvers`, `FileVersion`, `ProductVersion`
3. `CHANGELOG.md`

## Pruebas automáticas

Antes de compilar, conviene correr las pruebas (no necesitan conexión a Moodle):

```bash
python -m pytest -q
```

## Instalador

Para generar también el instalador de Windows (requiere Inno Setup 6), vea
[INSTALADOR.md](INSTALADOR.md) o ejecute `build_installer.bat`.

## Problemas frecuentes

| Síntoma | Solución |
|---|---|
| `python` no se reconoce | Reinstale Python marcando *Add to PATH*, o use `py` en lugar de `python`. |
| El antivirus / SmartScreen bloquea el `.exe` | Es habitual con ejecutables de PyInstaller sin firma digital. Pulse *Más información › Ejecutar de todas formas*, o firme el `.exe` con un certificado de firma de código. |
| `ModuleNotFoundError` al abrir el `.exe` | Compile dentro del `.venv` con `requirements-dev.txt` instalado y use el `.spec`. |
| El `.exe` tarda unos segundos en abrir | Normal en modo `--onefile`: se descomprime en una carpeta temporal al iniciar. |
| `PermissionError: Access is denied ... build\` | OneDrive u otro programa bloquea la carpeta `build`. Pause la sincronización o compile con `--workpath %TEMP%\pyi_build`. |
| Para ver errores del `.exe` | Compile temporalmente con `console=True` en el `.spec` (o sin `--windowed`) y ábralo desde la consola. |
