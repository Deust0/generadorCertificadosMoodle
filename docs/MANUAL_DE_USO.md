# Manual de uso

> Versión ilustrada paso a paso: [Guia_de_uso_Generador_Certificados.pdf](Guia_de_uso_Generador_Certificados.pdf).

## 1. Primera vez: conexión

1. Abra **GeneradorCertificados.exe**.
2. Vaya a **⚙ Conexión** y complete:
   - **URL del sitio Moodle**, por ejemplo `https://www.misitio.com`
   - **Token de Web Services** (se lo entrega el administrador; vea
     [CONFIGURACION_MOODLE.md](CONFIGURACION_MOODLE.md))
   - **Usuario** y **contraseña** de administrador
   - **Carpeta de certificados**: dónde se guardarán los PDFs
3. Pulse **Guardar y probar conexión**. Todas las líneas deben tener ✔.

Con **Recordar token y contraseña** marcado, la próxima vez la app abre directamente en
*Generar certificados*.

## 2. Cargar y matricular participantes

1. Vaya a **👥 Usuarios y matrícula**.
2. Pulse **Descargar plantilla Excel** y llénela:

| cedula | nombres | apellidos | email | password |
|---|---|---|---|---|
| 1712345678 | Juan Carlos | Pérez López | juan@correo.com | |
| 0912345678 | María José | Andrade Ruiz | | |

   - `email` y `password` son opcionales.
   - En lugar de `nombres` y `apellidos` puede usar una sola columna `nombre_completo`, y
     elegir en la app si el orden es *Nombres Apellidos* o *Apellidos Nombres*.
   - También acepta el archivo `.txt` del script anterior (`cedula,Nombre Completo`).
3. Pulse **Seleccionar archivo** y revise la tabla:
   - **Rojo** = error, la fila se omite (falta la cédula, duplicada…).
   - **Naranja** = advertencia, la fila se procesa (cédula con dígito verificador inválido,
     correo inválido…).
4. Elija el **curso**, la regla de contraseña y pulse **Crear usuarios y matricular**.

Los usuarios que ya existen no se duplican: solo se matriculan. Marque *Restablecer también la
contraseña…* si luego descargará sus certificados iniciando sesión como ellos.

Los nombres se guardan con **mayúscula inicial** («María José de los Ángeles»), que es como saldrán
en el certificado. Con *Escribir los nombres con mayúscula inicial también en las cuentas que ya
existían* (marcada por defecto) se corrigen también las cuentas antiguas escritas EN MAYÚSCULAS.

## 3. Plantilla y datos del certificado

1. Vaya a **📄 Generar certificados** y elija el **curso**.
2. En **Certificado** elija la actividad. Si el curso no tiene, pulse
   **＋ Crear actividad de certificado**.
3. En la pestaña **1 · Plantilla y datos**:
   - **① Plantilla:** seleccione la que corresponda al curso:

     | Plantilla | Cuándo |
     |---|---|
     | Certificado Presencial - Un día | Presencial, una sola fecha |
     | Certificado Presencial - Rango de fechas | Presencial, varios días |
     | Certificado Virtual - Un día | Virtual, una sola fecha |
     | Certificado Virtual - Rango de fechas | Virtual, varios días |
     | Certificado Curso corto Presencial - Representante legal | Curso presencial de pocas horas, solo la firma del representante |
     | Certificado Curso corto Virtual - Representante legal | Curso virtual de pocas horas, solo la firma del representante |

     **👁 Ver plantilla original** muestra el diseño sin datos.
     **🎨 Diseñar plantilla alineada** crea (o rediseña) una plantilla con todo alineado, en el
     estilo que elija, con firmas y QR (menú **Modelo** con las 7 plantillas anteriores).
   - **② Datos del certificado:** aparecen los campos que usa esa plantilla (ciudad, fecha,
     institución, duración, profesor, modalidad, representante u otros). El nombre del curso se
     propone solo. En las plantillas de rango, **Fechas del curso** pide *Desde* y *Hasta* y muestra
     cómo quedará el texto («del 11 al 15 de julio de 2026»). En las **firmas**, pulse *Elegir imagen…* y seleccione el escaneo de la firma:
     la app le quita el fondo blanco. Los campos con un problema se marcan en rojo con el motivo.
   - **③ Aplicar al curso y revisar diseño:** coloca los datos en el certificado del curso,
     revisa que nada se salga ni se superponga, ajusta el tamaño de letra si hace falta y
     muestra la vista previa con el informe de ajustes.
   - Para revisar lo que el curso ya tiene, use **📄 Ver certificado actual del curso**.

Cuando el certificado está revisado aparece **✔ Certificado del curso verificado**. Si cambia un
dato después, aparece un aviso hasta que vuelva a aplicar.

Para crear plantillas con datos variables, vea [PLANTILLAS_VARIABLES.md](PLANTILLAS_VARIABLES.md).

> La vista previa usa los datos de la cuenta de administrador; en los certificados reales
> aparecerá el nombre de cada estudiante.

## 4. Generar los certificados

1. Pestaña **2 · Generar certificados**.
2. Marque o desmarque estudiantes (clic en la casilla ☑, o *Marcar todos / Desmarcar todos*).
   Puede buscar por nombre o cédula. Si hay nombres EN MAYÚSCULAS, pulse **Aa Corregir mayúsculas de
   los nombres** antes de generar.
3. Elija el **Modo de descarga** (se recomienda *Automático*).
4. (Opcional) Marque **🔏 Firmar electrónicamente los PDF**, elija el archivo .p12 del
   representante legal (es suficiente; el instructor es opcional) y escriba su contraseña. Vea [FIRMA_ELECTRONICA.md](FIRMA_ELECTRONICA.md).
5. Pulse **Generar certificados (N)**.

La columna **Estado** muestra el resultado de cada estudiante. Al terminar:

- Los PDFs quedan en `Carpeta de certificados\<curso>\NOMBRE_CEDULA.pdf`.
- Se guarda un `reporte_AAAAMMDD_HHMMSS.csv` (se abre con Excel) con el detalle.
- Si vuelve a generar, los que ya existen se omiten (desmarque *Omitir…* para regenerarlos).
- Cada PDF descargado se revisa: si algún texto salió de la hoja o superpuesto, la fila dice
  **⚠ revisar diseño** y el motivo queda en la columna `revision_diseno` del reporte.

## Problemas frecuentes

| Mensaje | Causa y solución |
|---|---|
| *Token de Web Services inválido o vencido* | Pida un token nuevo al administrador. |
| *Faltan funciones en el servicio externo* | Agréguelas en Moodle (paso 3 de la guía de configuración). |
| *Inicio de sesión fallido* (administrador) | Usuario o contraseña incorrectos. |
| *Inicio de sesión fallido* (estudiante) | La contraseña del estudiante no es la cédula. Use *Contraseña fija* o restablézcalas desde *Usuarios y matrícula*. |
| *Moodle exige que el usuario cambie su contraseña* | Quite «Forzar cambio de contraseña» en la cuenta del estudiante. |
| *Faltan datos para el certificado: …* | Complete esos campos en «② Datos del certificado». |
| *Requiere atención: … se sale de la hoja* | El texto es demasiado largo incluso con la letra al mínimo: acórtelo o dé más ancho al elemento en la plantilla. |
| *… es un texto fijo de la plantilla* | El problema no está en los datos: corrija ese elemento en Moodle. |
| *Moodle rechazó los cambios del elemento …* | Revise ese elemento en el editor de la plantilla (por ejemplo, un ancho o posición inválidos). |
| *Certificado no disponible: …* | El estudiante no cumple las restricciones de la actividad (tiempo mínimo, fechas, finalización). |
| *Contraseña no cumple la política* al crear usuarios | Vea el punto 8 de la guía de configuración. |
