<p align="center">
  <img src="assets/icon.png" width="96" alt="Ícono">
</p>

<h1 align="center">Generador de Certificados Moodle</h1>

<p align="center">
  Aplicación de escritorio para Windows que matricula participantes en bloque y genera
  los certificados del plugin <b>Custom certificate (mod_customcert)</b> de Moodle, sin usar la consola.
</p>

---

## Funcionalidades

| Módulo | Qué hace |
|---|---|
| **Usuarios y matrícula** | Lee un Excel/CSV, valida cédulas (dígito verificador y 0 inicial perdido), crea las cuentas que falten y las matricula como estudiantes en el curso elegido. |
| **Plantilla y datos** | Lista las plantillas del sitio y arma un formulario con sus datos variables (`{{curso}}`, `{{ciudad}}`, `{{fecha}}`, `{{fechas}}` (rango), `{{fecha_emision}}`, `{{duracion}}`, `{{modalidad}}`, `{{profesor}}`, `{{representante}}`, sus cargos y los que usted defina). Los coloca en el certificado del curso, revisa el diseño y ajusta el tamaño de letra para que nada se salga ni se superponga. También puede crear la actividad de certificado. |
| **Generar certificados** | Descarga los PDFs de los estudiantes marcados, con barra de progreso y cancelación. Revisa el diseño de cada PDF, puede firmarlos electrónicamente con archivos .p12 (PAdES, una o dos firmas) y deja un reporte CSV con el resultado de cada uno. |
| **7 plantillas de Clave Empresarial** | Presencial y virtual, de un día o con rango de fechas («del 11 al 15 de julio de 2026»); dos para cursos cortos (presencial y virtual) y una para curso virtual por rango de fechas, con solo la firma del representante legal. QR sin código debajo. Párrafo justificado. «CI: cédula» bajo el nombre, representante a la izquierda e instructor a la derecha. |
| **Diseñador de plantillas** | Crea en Moodle una plantilla con todo alineado al milímetro (encabezado, título, nombre sobre su línea, cédula, párrafo del curso, lugar y fecha, firmas de instructor y representante legal, QR y código de verificación), en 4 estilos (Clásico, Elegante, Moderno, Formal) y con el fondo que elija. |
| **Firmas manuscritas** | Elementos «Imagen» llamados `firma_profesor` / `firma_representante`: la app quita el fondo blanco del escaneo, ajusta la imagen a su recuadro y la sube al aplicar. |
| **Conexión** | Guarda la URL y las credenciales (las claves van al Administrador de credenciales de Windows) y prueba que todo esté bien configurado. |

## Inicio rápido

### Instalar (cliente)

1. Descargue `GeneradorCertificados-Setup-<versión>.exe` desde **Releases** e instálelo
   (vea [docs/INSTALADOR.md](docs/INSTALADOR.md)). También puede usar el `.exe` portable
   `GeneradorCertificados.exe` sin instalar.
   Guías: [plantillas y variables](docs/PLANTILLAS_VARIABLES.md) · [firma electrónica](docs/FIRMA_ELECTRONICA.md).
2. Ábralo, vaya a **⚙ Conexión**, complete los datos y pulse **Guardar y probar conexión**.

### Ejecutar desde el código fuente

```bash
git clone https://github.com/<usuario>/<repositorio>.git
cd <repositorio>
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest -q          # pruebas sin conexión (diseño, variables, firmas)
python main.py
```

Requiere **Python 3.10 o superior** en Windows 10/11.

Para generar el ejecutable y el instalador: `build_exe.bat` y `build_installer.bat`
(vea [docs/COMPILAR_EJECUTABLE.md](docs/COMPILAR_EJECUTABLE.md) y [docs/INSTALADOR.md](docs/INSTALADOR.md)).

## Documentación

| Guía | Contenido |
|---|---|
| [docs/CONFIGURACION_MOODLE.md](docs/CONFIGURACION_MOODLE.md) | Configuración única en Moodle: servicios web, funciones, token y permisos. |
| [docs/Guia_de_uso_Generador_Certificados.pdf](docs/Guia_de_uso_Generador_Certificados.pdf) (y `.docx`) | **Guía de uso ilustrada paso a paso** para el cliente (20 páginas, con capturas). |
| [docs/MANUAL_DE_USO.md](docs/MANUAL_DE_USO.md) | Paso a paso para el usuario final: conexión, carga masiva, plantilla y generación. |
| [docs/PLANTILLAS_VARIABLES.md](docs/PLANTILLAS_VARIABLES.md) | Cómo poner datos variables en una plantilla, filtros y cómo funciona el ajuste automático. |
| [docs/FIRMA_ELECTRONICA.md](docs/FIRMA_ELECTRONICA.md) | Firma electrónica .p12 de los PDF y sello visible en el recuadro de firma. |
| [docs/COMPILAR_EJECUTABLE.md](docs/COMPILAR_EJECUTABLE.md) | Cómo generar el `.exe` de forma manual o con un clic, y problemas frecuentes. |
| [docs/INSTALADOR.md](docs/INSTALADOR.md) | Instalador de Windows: uso para el cliente y cómo generarlo y publicarlo. |
| [docs/LICENCIAS.md](docs/LICENCIAS.md) | Códigos de activación: validación, uso para el cliente y cómo generarlos. |
| [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md) | Cómo publicar en GitHub, crear Releases y entregar la app al cliente. |

## ¿Cómo funciona?

```
            ┌────────────────────────────┐
            │  Interfaz (CustomTkinter)  │
            └─────────────┬──────────────┘
                          │
        ┌─────────────────┴─────────────────┐
        ▼                                   ▼
 Web Services REST (token)          Sesión web (administrador)
 cursos · usuarios · matrícula      plantillas · vista previa ·
 estudiantes · emitidos             aplicar plantilla · descargar PDFs
```

El plugin `mod_customcert` no ofrece por Web Services la vista previa, la carga de plantillas
ni la descarga de PDFs, por eso esas acciones usan una sesión web del administrador, igual que
un navegador.

### Modos de descarga

- **Automático (recomendado):** descarga como administrador los certificados ya emitidos; para
  los demás inicia sesión como el estudiante, y eso emite el certificado.
- **Solo ya emitidos:** no necesita las contraseñas de los estudiantes.
- **Como cada estudiante:** el comportamiento del script original (v2).

## Estructura del proyecto

```
├── main.py                      Punto de entrada
├── certgen/
│   ├── config.py                Configuración (%APPDATA%) y claves (keyring)
│   ├── licensing.py             Códigos de activación (firma Ed25519, DPAPI, un solo uso)
│   ├── context.py               Conexiones compartidas a Moodle
│   ├── moodle/
│   │   ├── ws.py                Cliente REST de Web Services
│   │   ├── web.py               Sesión web: login, sesskey, formularios
│   │   └── customcert.py        Plantillas, vista previa, carga y descargas
│   ├── services/
│   │   ├── importer.py          Lectura y validación de Excel/CSV
│   │   ├── enrolment.py         Alta masiva y matriculación
│   │   ├── variables.py         Marcadores {{…}}: detección, validación y reemplazo
│   │   ├── layout.py            Revisión del diseño del PDF (desbordes, superposiciones)
│   │   ├── certificate_setup.py Aplicar plantilla + datos + firmas + ajuste automático
│   │   ├── designer.py          Diseñador de plantillas alineadas (estilos, firmas, QR)
│   │   ├── signature_image.py   Limpieza y ajuste de imágenes de firma manuscrita
│   │   ├── esign.py             Firma electrónica .p12 (PAdES) y sello visible
│   │   ├── course_store.py      Datos del certificado guardados por curso
│   │   └── certificates.py      Generación masiva, firma y reporte CSV
│   └── gui/
│       ├── app.py               Ventana principal y tareas en segundo plano
│       ├── widgets.py           Tabla, registro, visor PDF…
│       ├── variables_form.py    Formulario dinámico de datos variables y firmas
│       ├── designer_dialog.py   Ventana del diseñador de plantillas
│       ├── license_dialog.py    Ventana de activación
│       └── views/               Conexión · Usuarios · Certificados
├── tests/                       Pruebas sin conexión (Moodle simulado) — python -m pytest
├── tools/
│   └── licencias.py             Generador de códigos de activación (solo desarrollador)
├── installer/
│   └── GeneradorCertificados.iss  Script del instalador (Inno Setup 6)
├── assets/                      Ícono de la aplicación
├── docs/                        Guías
├── .github/workflows/build.yml  CI: pruebas, .exe, instalador y Release
├── GeneradorCertificados.spec   Receta de PyInstaller
├── version_info.txt             Metadatos del .exe
├── build_exe.bat                Compilación del .exe con un clic
├── build_installer.bat          .exe + instalador con un clic
├── requirements.txt             Dependencias de ejecución
└── requirements-dev.txt         + PyInstaller y pytest
```

`generador_certificados_v2_parte6..py` es el script de consola original. Se conserva como
referencia y no lo usa la aplicación.

## Privacidad

- El repositorio es **privado** y contiene todo el proyecto (incluidos `.venv`, el `.exe` y el
  instalador, estos dos con Git LFS). No lo haga público: incluye datos y configuración de desarrollo.
- La configuración se guarda en `%APPDATA%\GeneradorCertificados\config.json`. El token y la
  contraseña se guardan en el **Administrador de credenciales de Windows**, nunca en archivos.

## Versiones

Vea [CHANGELOG.md](CHANGELOG.md).
