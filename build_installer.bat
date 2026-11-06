@echo off
REM Genera el instalador installer\Output\GeneradorCertificados-Setup-<version>.exe
REM 1) compila el .exe con PyInstaller (build_exe.bat)  2) lo empaqueta con Inno Setup 6.
setlocal
cd /d "%~dp0"

set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
    echo No se encontro Inno Setup 6. Instalelo con:
    echo     winget install --id JRSoftware.InnoSetup -e
    echo o descarguelo de https://jrsoftware.org/isdl.php
    pause
    exit /b 1
)

if /i not "%1"=="--skip-exe" (
    call build_exe.bat --no-pause || exit /b 1
)
if not exist "dist\GeneradorCertificados.exe" (
    echo Falta dist\GeneradorCertificados.exe. Ejecute primero build_exe.bat
    pause
    exit /b 1
)

for /f "tokens=2 delims==\" " %%v in ('findstr /b "__version__" certgen\__init__.py') do set "VERSION=%%~v"
echo Version: %VERSION%
"%ISCC%" /DMyAppVersion=%VERSION% installer\GeneradorCertificados.iss || goto :error

echo.
echo Listo: installer\Output\GeneradorCertificados-Setup-%VERSION%.exe
pause
exit /b 0

:error
echo.
echo Ocurrio un error al crear el instalador. Revise los mensajes de arriba.
pause
exit /b 1
