# Instalador de Windows

El instalador `GeneradorCertificados-Setup-<versión>.exe` instala la app como cualquier programa de
Windows: acceso en el menú Inicio, acceso directo opcional en el escritorio, desinstalación desde
*Configuración › Aplicaciones* y actualización encima de la versión anterior.

## Para el cliente: instalar

1. Ejecute `GeneradorCertificados-Setup-3.6.1.exe`.
2. Si Windows muestra **«Windows protegió su PC»** (SmartScreen), pulse **Más información ›
   Ejecutar de todas formas**. Aparece porque el instalador no está firmado con un certificado de
   firma de código (ver más abajo).
3. Elija si instalar solo para su usuario (no pide permisos de administrador) o para todos.
4. Marque *Crear un acceso directo en el escritorio* si lo desea y pulse **Instalar**.
5. Al abrir la app por primera vez, pegue el **código de activación** que le entregó el
   proveedor (ver [LICENCIAS.md](LICENCIAS.md)).
6. Configure la conexión (**⚙ Conexión**) como indica el [Manual de uso](MANUAL_DE_USO.md).

**Actualizar:** ejecute el instalador de la versión nueva; conserva la configuración, las
credenciales guardadas y los datos por curso.

**Desinstalar:** *Configuración › Aplicaciones › Generador de Certificados Moodle › Desinstalar*.
La configuración (`%APPDATA%\GeneradorCertificados`) y las credenciales del Administrador de
credenciales de Windows se conservan; bórrelas a mano si ya no las necesita.

## Para el desarrollador: generar el instalador

Requisitos: Python 3.12+ y **Inno Setup 6**:

```bash
winget install --id JRSoftware.InnoSetup -e
```

Luego, en la carpeta del proyecto:

```bash
build_installer.bat
```

El script:

1. Compila `dist\GeneradorCertificados.exe` con PyInstaller (`build_exe.bat`, en un `.venv`).
2. Lee la versión de `certgen/__init__.py`.
3. Genera `installer\Output\GeneradorCertificados-Setup-<versión>.exe` con
   `installer\GeneradorCertificados.iss`.

Si ya tiene el `.exe` compilado: `build_installer.bat --skip-exe`.

### Publicar una versión

1. Cambie la versión en `certgen/__init__.py` y `version_info.txt`, y anote los cambios en
   `CHANGELOG.md`.
2. Haga commit y cree la etiqueta: `git tag v3.6.1` y `git push origin v3.6.1`.
3. GitHub Actions ejecuta las pruebas, compila el `.exe`, crea el instalador y los publica en
   **Releases** (ver `.github/workflows/build.yml`).

## Advertencias de Windows (SmartScreen / Control de aplicaciones)

El `.exe` y el instalador no están firmados digitalmente, así que Windows puede advertir o, en
equipos con *Smart App Control* / *Control de aplicaciones* activado, bloquearlos. Opciones:

- **Firmar el código** con un certificado de firma de código (OV/EV) de una entidad emisora
  reconocida; con el tiempo elimina las advertencias. Se firma con `signtool sign` el `.exe` y el
  instalador antes de distribuirlos.
- En equipos con bloqueo, que el administrador del equipo permita la app en *Seguridad de Windows*.
