@echo off
REM Genera dist\GeneradorCertificados.exe (no necesita Python en el equipo del cliente).
REM Crea un entorno virtual aislado en .venv para que el .exe no arrastre paquetes ajenos.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual .venv ...
    python -m venv .venv || goto :error
)

echo Instalando dependencias ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt || goto :error

echo Compilando ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --workpath "%TEMP%\pyi_build_gc" GeneradorCertificados.spec || goto :error

echo.
echo Listo: dist\GeneradorCertificados.exe
if /i not "%~1"=="--no-pause" pause
exit /b 0

:error
echo.
echo Ocurrio un error durante la compilacion. Revise los mensajes de arriba.
if /i not "%~1"=="--no-pause" pause
exit /b 1
