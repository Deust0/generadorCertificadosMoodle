# Cambios

## v3.6.2 — 2026-12-03

- **Sin código bajo el QR**: los diseños nuevos ya no ponen los dígitos de verificación debajo del
  QR (el QR basta para verificar). Se quitaron también de las plantillas del sitio y de los
  certificados de los cursos que los tenían.
- **Nueva plantilla «Curso virtual por rango de fechas»**, con la firma del representante legal
  solamente («Certificado Curso virtual por rango de fechas», ya creada en Moodle).

## v3.6.1 — 2026-12-01

- **Tildes en los nombres del certificado**: Moodle imprime el nombre tal como está guardado y
  muchas listas llegan sin tildes («Angelica Jimenez», «Garcia», «Ordonez»). Antes de generar, la
  aplicación pone en Moodle las tildes y la «ñ» que faltan en nombres y apellidos comunes
  («Angélica Jiménez», «García», «Ordóñez»), sin cambiar mayúsculas ni tocar los nombres que ya
  tienen tilde o que no conoce. El nombre del archivo PDF también sale con tildes.
- La carga de usuarios y el botón «Corregir mayúsculas y tildes de los nombres» también ponen las
  tildes.

## v3.6.0 — 2026-12-01

- **Pantallas con escala 125 %, 150 % o 175 %** (letra grande en Windows): la ventana se ajusta
  al espacio real de la pantalla (sin la barra de tareas) y se maximiza si hace falta; si una vista
  no cabe, aparecen barras de desplazamiento (también con la rueda del ratón) en lugar de quedar
  componentes fuera de la pantalla. Los textos largos se reparten según el ancho disponible y los
  diálogos también se ajustan a la pantalla.
- La tabla de estudiantes de *Generar certificados* conserva siempre su alto (antes podía quedar
  reducida a una franja).
- **Cortes de red**: si el servidor cierra la conexión («Se ha forzado la interrupción de una
  conexión existente por el host remoto», error 10054) o tarda demasiado, las consultas se
  reintentan solas. Si el problema persiste, el mensaje explica la causa probable (bloqueo
  temporal de la IP por el firewall del hosting, antivirus/VPN o red) y qué hacer.

## v3.5.3 — 2026-11-30

- Editor del programa: **Blackcore**. Aparece como *Editor* en *Configuración › Aplicaciones* y en
  el Panel de control al desinstalar, y como *Compañía* y *Copyright* en las propiedades del `.exe`
  y del instalador.

## v3.5.2 — 2026-11-30

- **Fecha de nacimiento automática**: Moodle exige el campo obligatorio «Fecha de nacimiento» y,
  si está vacío, no deja entrar al estudiante al curso (perfil incompleto). Ahora el programa pone
  `01/01/1996` a quien no la tenga: al crear usuarios, al matricular usuarios existentes y antes de
  generar certificados iniciando sesión como el estudiante. Las fechas ya registradas no se cambian.

## v3.5.1 — 2026-11-30

- **Ojito 👁** en los campos de contraseña (conexión, contraseña fija de estudiantes y firmas .p12)
  para ver lo escrito.
- Aviso claro cuando un estudiante tiene el **perfil incompleto** en Moodle (Moodle lo envía a
  «Editar perfil» y no le deja ver el curso): indica los campos obligatorios vacíos y cómo
  completarlos, en vez del mensaje «La foto del perfil solo es agregada…».

## v3.5.0 — 2026-11-26

- **Corrección del QR**: los certificados que el administrador descargaba de estudiantes sin
  certificado emitido en Moodle salían con el QR vacío (`verify_certificate.php?contextid&code`),
  que no abría la verificación. Ahora el programa consulta quién lo tiene emitido: a esos los
  descarga como administrador y a los demás los emite iniciando sesión como el estudiante. Los PDF
  ya guardados de estudiantes sin emitir se rehacen aunque estén en la carpeta.
- **6 plantillas**: el curso corto se separa en *Curso corto Presencial* y *Curso corto Virtual*
  (solo firma del representante legal).
- Sin raya bajo el nombre del estudiante; se mantiene «A:».
- Párrafo del curso **justificado**.
- Con dos firmas, el **QR va en la esquina inferior izquierda**, separado de la firma del
  representante legal.
- «CI: cédula» siempre con el **mismo tamaño que el nombre**, también cuando el nombre se reduce
  para que quepan nombres largos.

## v3.4.0 — 2026-11-23

Mejoras pedidas por el cliente:

- **5 plantillas** creadas en Moodle (fondo oficial): Presencial un día, Presencial rango de fechas,
  Virtual un día, Virtual rango de fechas y Curso corto con solo la firma del representante legal.
  También como **Modelo** en el diseñador. Párrafos sin huecos, terminando en «bajo el enfoque de
  educación continua».
- Variable **`{{fechas}}`** (desde – hasta) redactada sin repetir mes ni año: «del 11 al 15 de julio
  de 2026»; si ambas fechas coinciden, «el 11 de julio de 2026».
- **«CI: cédula» debajo del nombre**, centrado y con la misma letra y tamaño que el nombre.
- Firmas invertidas: **representante legal a la izquierda**, instructor a la derecha.
- «Ciudad, fecha de emisión» con el mismo formato en todas las plantillas.
- Modalidad **«Virtual»** en lugar de «Remota».
- **Nombres con mayúscula inicial** («María José de los Ángeles»): al importar, al matricular
  (cuentas existentes) y con el botón **Aa Corregir mayúsculas de los nombres** del curso.
- La firma electrónica de un solo firmante (representante legal) es suficiente; la segunda es opcional.

## v3.3.0 — 2026-11-06

- **Códigos de activación** (sin servidor): firmados con Ed25519; códigos de periodo por semestre
  (6 meses desde la activación) y códigos ligados a un equipo. Un solo uso por equipo, activación
  cifrada con DPAPI y duplicada en el registro, detección de reloj atrasado y validación en cada
  inicio y antes de cada tarea. Ver `docs/LICENCIAS.md`.
- Herramienta del desarrollador `tools/licencias.py` (la clave privada queda fuera del repositorio).
- **Instalador de Windows** (Inno Setup): `build_installer.bat`, y generado también en GitHub Actions.
- **Pruebas automáticas** sin conexión (`python -m pytest`), ejecutadas también en GitHub Actions.

## v3.2.0 — 2026-11-06

- **Diseñador de plantillas** («🎨 Diseñar plantilla alineada»): crea o rediseña una plantilla del sitio
  con todos los elementos ubicados por línea base y simétricos (encabezado, título, «A:» + nombre sobre
  su raya + cédula, párrafo con ancho fijo, lugar y fecha, dos bloques de firma, QR y código).
  Cuatro estilos con las fuentes disponibles en Moodle y color de título a elección; fondo copiado de
  una plantilla, del certificado del curso, desde un archivo o sin fondo.
- **Variables nuevas:** `{{curso}}` (se propone el nombre del curso), `{{fecha_emision}}` (separada de
  `{{fecha}}` del curso), `{{representante}}`, `{{cargo_representante}}`, `{{cargo_profesor}}`.
- **Firmas manuscritas:** elementos «Imagen» `firma_profesor` / `firma_representante` con selector de
  archivo, miniatura, quitado automático del fondo blanco y ajuste a la proporción del recuadro.
- **Firma electrónica (.p12/.pfx):** firma PAdES de cada PDF en el equipo, hasta dos firmantes;
  valida contraseña y vigencia antes de empezar. Las contraseñas no se guardan.
- **Firma electrónica visible:** el sello (QR con los datos de la firma + «Firmado electrónicamente
  por: NOMBRE» + fecha) reemplaza la imagen de la firma manuscrita en el recuadro de ese firmante;
  quien no firma electrónicamente conserva su imagen.
- Plantilla oficial del sitio: «Certificado oficial - Clave Empresarial».
- **QR de verificación:** aviso si la plantilla no tiene QR o si la actividad no permite verificar.
- Revisión de diseño más estricta: detecta textos que se pisan aunque el PDF los agrupe en un mismo
  bloque, ignora las rayas bajo el nombre y calcula el espacio del nombre según sus vecinos (cédula,
  «A:»). Al reducir la letra del nombre, se corrige su posición para que siga sobre la raya.

## v3.1.0 — 2026-11-04

- **Datos variables en las plantillas:** marcadores `{{ciudad}}`, `{{fecha}}`, `{{institucion}}`,
  `{{duracion}}`, `{{profesor}}`, `{{modalidad}}`, sinónimos y variables propias, con filtros
  (`mayus`, `minus`, `titulo`, `oracion`).
- Formulario en la interfaz que se arma solo según las variables de la plantilla elegida, con
  validación (obligatorios, largo, caracteres no permitidos, fechas imposibles, duración).
- «Aplicar al curso y revisar diseño»: copia la plantilla al curso, coloca los datos, revisa el
  PDF y reduce la letra o reparte en líneas lo necesario para que nada se salga ni se superponga.
  También comprueba que quepa el nombre más largo del curso.
- Aviso de marcadores mal escritos en la plantilla.
- «Guardar el certificado del curso como plantilla»: convierte un diseño hecho dentro de un curso
  en plantilla del sitio reutilizable.
- Compatibilidad verificada con Moodle 4.0 (formularios de elementos y botón de guardar).
- La revisión de diseño ignora la marca «Powered by TCPDF» y las líneas decorativas (`____`), y
  detecta elementos que se pisan dentro del mismo renglón.
- Los datos se guardan por curso; ciudad, institución, profesor y modalidad se proponen en los
  cursos nuevos.
- Cada PDF generado se revisa; los descuadrados quedan marcados y en la columna
  `revision_diseno` del reporte.

## v3.0.0 — 2026-10-21

Primera versión con interfaz gráfica.

- Interfaz de escritorio (CustomTkinter) con tema claro/oscuro.
- Carga masiva de usuarios desde Excel/CSV/TXT, con validación de cédulas y matriculación.
- Lista de plantillas del sitio, vista previa del PDF dentro de la app y aplicación de la
  plantilla al certificado del curso.
- Creación de la actividad de certificado desde la app.
- Generación masiva con tres modos de descarga, cancelación y reporte CSV.
- Credenciales guardadas en el Administrador de credenciales de Windows.
- Ejecutable para Windows con PyInstaller y compilación automática en GitHub Actions.

## v2 (script de consola)

- `generador_certificados_v2_parte6..py`: descarga iniciando sesión con la cédula de cada
  estudiante a partir de un archivo `cedula,Nombre Completo`.
