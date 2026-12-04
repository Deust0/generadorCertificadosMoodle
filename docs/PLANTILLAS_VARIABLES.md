# Plantillas con datos variables

La app puede llenar automáticamente en el certificado la **ciudad, fecha, institución,
duración, profesor y modalidad** (y cualquier otro dato que usted defina) desde la interfaz,
sin editar la plantilla en Moodle cada vez.

## 0. La forma más rápida: el diseñador

En **① Plantilla**, pulse **🎨 Diseñar plantilla alineada (estilos, firmas y QR)…**:

| Opción | Detalle |
|---|---|
| Dónde | *Crear plantilla nueva* (recomendado) o *Rediseñar la seleccionada* (borra sus elementos y conserva su fondo). |
| Estilo | **Clásico** (como el certificado actual), **Elegante** (serif azul marino, centrado), **Moderno** (sans, título rojo), **Formal** (Times, centrado). |
| Color del título | El del estilo o gris, azul marino, rojo, dorado, verde, negro. |
| Fondo | El de la plantilla seleccionada, el del certificado del curso, una imagen (A4 horizontal, PNG/JPG) o ninguno. |
| Textos | Encabezado, título, texto antes del nombre («A:»), párrafo (con `{{…}}` y `<b>negrita</b>`), lugar y fecha. |
| Modelo | Uno de los 6 modelos acordados (ver abajo) o *Personalizado*. |
| Incluir | «CI: cédula» debajo del nombre, firma del representante legal (izquierda), firma del instructor (derecha), QR y código de verificación. |

La plantilla queda así (A4 horizontal, márgenes de 30 mm):

```text
                     Otorga el presente:
              CERTIFICADO DE CAPACITACIÓN
A: ________ Nombre del estudiante ________ 1709501017
Por haber aprobado el curso presencial: "CURSO…" de 8 horas de duración, realizado
en la ciudad de Cuenca el 11 de julio de 2026, bajo el enfoque de educación continua.
Cuenca, 13 de julio de 2026
[QR]          [firma]                      [firma]
código     ____________                ____________
           Ing. María Pérez            Raúl Flores Vega
              Instructor              Representante Legal
```

Los textos se colocan por su **línea base**, así que el nombre, «A:» y la cédula quedan sobre la
misma raya aunque tengan distinto tamaño. Si un nombre largo no cabe, la app reduce la letra al
aplicar y baja el texto para que siga apoyado en la raya.

> Fuentes: Moodle solo puede usar las fuentes instaladas en el servidor (Helvetica, Times, Free Sans,
> Free Serif, Courier y sus variantes). Los estilos combinan esas fuentes con tamaños y colores.
> Para fuentes decorativas (caligráficas, Cinzel, etc.) hay que instalarlas en el servidor de Moodle.

### Las 7 plantillas de Clave Empresarial

Creadas en Moodle con el fondo de la plantilla oficial (también disponibles como **Modelo** en el
diseñador):

| Plantilla | Párrafo (fin común: «…bajo el enfoque de educación continua.») | Firmas |
|---|---|---|
| Certificado Presencial - Un día | …curso presencial: "CURSO" de 8 horas de duración, realizado en la ciudad de **{{ciudad}} el {{fecha}}**… | Representante e instructor |
| Certificado Presencial - Rango de fechas | …realizado en la ciudad de **{{ciudad}} {{fechas}}** («del 11 al 15 de julio de 2026»)… | Representante e instructor |
| Certificado Virtual - Un día | …curso virtual: …realizado **el {{fecha}}**… | Representante e instructor |
| Certificado Virtual - Rango de fechas | …curso virtual: …realizado **{{fechas}}**… | Representante e instructor |
| Certificado Curso corto Presencial - Representante legal | Igual que *Presencial - Un día* (cursos de 1, 2… horas) | Solo representante legal |
| Certificado Curso corto Virtual - Representante legal | Igual que *Virtual - Un día* (cursos de 1, 2… horas) | Solo representante legal |
| Certificado Curso virtual por rango de fechas | Igual que *Virtual - Rango de fechas* | Solo representante legal |

En todas: «A:» + nombre del estudiante (sin raya), **«CI: cédula» centrado debajo y del mismo
tamaño**, párrafo justificado, «{{ciudad}}, {{fecha_emision}}» y el QR de verificación, sin código debajo (en la
esquina inferior izquierda cuando hay dos firmas). Representante legal a la
izquierda, instructor a la derecha.

> El certificado imprime el nombre tal como está guardado en Moodle. Para que salga con mayúscula
> inicial («María José de los Ángeles»), al matricular deje marcada *Escribir los nombres con
> mayúscula inicial…*, o use **Aa Corregir mayúsculas de los nombres** en la pestaña de generación.

## 1. Preparar la plantilla en Moodle (una vez por plantilla)

### ¿Sus certificados están diseñados dentro de cada curso?

Si el sitio no tiene plantillas del sitio y cada curso tiene su propio diseño, conviértalo en
plantilla desde la app:

1. **📄 Generar certificados** › elija un curso cuyo certificado tenga el diseño que quiere.
2. En **① Plantilla**, pulse **💾 Guardar el certificado del curso como plantilla** y ponga un
   nombre. Se crea una plantilla del sitio con una copia del fondo, las imágenes, los textos y
   las posiciones. El certificado del curso no cambia.
3. Acepte abrir el editor en el navegador y siga con el paso 2 de abajo, reemplazando los datos
   fijos por marcadores. Por ejemplo:

| Texto actual del elemento | Texto con marcadores |
|---|---|
| `de 8 horas de duración, realizado en la ciudad de Cuenca el` | `de {{duracion}} de duración, realizado en la ciudad de {{ciudad}} el` |
| `11 de julio de 2026, bajo el enfoque de educación continua.` | `{{fecha}}, bajo el enfoque de educación continua.` |
| `Cuenca, 13 de julio de 2026` | `{{ciudad}}, {{fecha_emision}}` |
| `Raúl Flores Vega` | `{{profesor}}` |
| `Por haber aprobado el curso presencial:` | `Por haber aprobado el curso {{modalidad\|minus}}:` |

4. En la app, pulse **↻** en la lista de plantillas para que aparezcan los campos.

### Editar una plantilla existente

1. *Administración del sitio › … › Custom certificate › Gestionar plantillas* › editar (o crear)
   la plantilla.
2. Agregue un elemento **Texto** (o edite uno existente) y escriba los marcadores entre
   **llaves dobles** donde deba ir cada dato:

```text
Otorgado en {{ciudad}}, el {{fecha}}, por {{institucion}}.
Curso de {{duracion}}, modalidad {{modalidad|minus}}, dictado por {{profesor|mayus}}.
```

3. Guarde. No hace falta nada más: la próxima vez que seleccione esa plantilla en la app,
   aparecerán los campos correspondientes.

### Variables reconocidas

| Marcador | Control en la app | Ejemplo del resultado |
|---|---|---|
| `{{curso}}` | Texto (se propone el nombre del curso) | CAPACITACIÓN EN HABILIDADES BLANDAS… |
| `{{ciudad}}` | Texto | Quito |
| `{{fecha}}` | Día / mes / año + formato (fecha del curso) | 11 de julio de 2026 |
| `{{fechas}}` | Desde – hasta (rango del curso) | del 11 al 15 de julio de 2026 · del 28 de julio al 2 de agosto de 2026 |
| `{{fecha_emision}}` | Día / mes / año + formato | 13 de julio de 2026 |
| `{{institucion}}` | Texto | Clave Empresarial |
| `{{duracion}}` | Número + unidad (horas, días, semanas, meses) | 40 horas |
| `{{modalidad}}` | Lista editable: Presencial, Virtual, Híbrida | Virtual |
| `{{profesor}}` / `{{cargo_profesor}}` | Texto (cargo: «Instructor») | Ing. María Pérez |
| `{{representante}}` / `{{cargo_representante}}` | Texto (cargo: «Representante Legal») | Raúl Flores Vega |

### Firmas manuscritas (imágenes)

Agregue un elemento **Imagen** y en *Nombre del elemento* escriba `firma_profesor` o
`firma_representante` (también `firma_instructor`, `firma_docente`, `firma_gerente`). Indique su
ancho y alto en mm (el diseñador usa 50 × 20). En la app aparecerá un selector de imagen:

- acepta PNG, JPG, BMP, GIF, WEBP y TIFF (escaneo o foto de la firma en papel blanco);
- con «Quitar fondo blanco» el papel queda transparente y se recortan los bordes vacíos;
- la firma se ajusta a la proporción del recuadro (sin deformarse), centrada y apoyada sobre la raya;
- si no elige imagen, se mantiene la que tenga la plantilla.

La firma del representante se recuerda para los cursos nuevos.

### QR de verificación

El elemento **QR code** de customcert genera un código distinto en cada certificado, que abre la
página de verificación de Moodle. La app avisa si la plantilla no tiene QR o si la actividad no
tiene activado «Permitir a cualquiera verificar un certificado».

- No importan las mayúsculas ni las tildes: `{{Institución}}` = `{{institucion}}`.
- `{{fecha_emision}}` ya no es sinónimo de `{{fecha}}`: son dos fechas distintas.
- Sinónimos aceptados: `{{nombre_curso}}` → curso · `{{representante_legal}}`, `{{gerente}}` → representante · `{{docente}}`, `{{instructor}}`, `{{teacher}}`, `{{teachername}}`,
  `{{tutor}}` → profesor · `{{horas}}`, `{{carga_horaria}}` → duración ·
  `{{empresa}}`, `{{organizacion}}` → institución · `{{city}}`, `{{date}}`, `{{modality}}`.
- **Variables propias:** cualquier otro nombre (`{{horario}}`, `{{lugar}}`, `{{codigo_curso}}`)
  aparece como campo de texto libre. Si empieza por `fecha` (`{{fecha_inicio}}`,
  `{{fecha_fin}}`), se muestra como selector de fecha.

### Filtros

Se agregan con `|` dentro del marcador:

| Filtro | Efecto | Ejemplo |
|---|---|---|
| `mayus` | MAYÚSCULAS | `{{profesor\|mayus}}` → MARÍA PÉREZ |
| `minus` | minúsculas | `{{modalidad\|minus}}` → virtual |
| `titulo` | Cada Palabra Con Mayúscula | `{{ciudad\|titulo}}` |
| `oracion` | Solo la primera letra en mayúscula | `{{institucion\|oracion}}` |

### Recomendaciones de diseño

- Use punto de referencia **Centro** para los textos centrados.
- Para párrafos largos, indique un **Ancho** (mm) en el elemento: así el texto se reparte en
  varias líneas dentro de ese ancho.
- Deje algo de espacio libre debajo de los textos con variables.

## 2. Llenar los datos en la app

1. **📄 Generar certificados** › elija curso y actividad.
2. Pestaña **1 · Plantilla y datos** › ① elija la plantilla. En ② aparecen sus campos.
3. Complete los datos. Los campos con error se marcan en rojo con el motivo.
4. ③ **Aplicar al curso y revisar diseño**.

Los datos se recuerdan por curso. Ciudad, institución, profesor y modalidad se proponen
también para los cursos nuevos.

## 3. Qué hace «Aplicar al curso y revisar diseño»

1. Copia la plantilla del sitio al certificado del curso (la plantilla del sitio **no se
   modifica**; sigue con sus `{{…}}` para la próxima vez).
2. Reemplaza los marcadores por los datos ingresados.
3. Genera la vista previa y la **revisa automáticamente**:
   - textos que se salen de la hoja o quedan pegados al borde,
   - textos que se montan sobre otros,
   - texto que desborda a una página extra,
   - si el **nombre más largo** de los estudiantes del curso cabría en el espacio del nombre.
4. Si encuentra un problema, **ajusta solo** los elementos afectados y vuelve a revisar
   (hasta 8 veces):
   - reduce el tamaño de letra lo justo (nunca por debajo del 60 % del original),
   - si un texto de una sola línea no cabe ni así, le asigna un ancho para que pase a dos
     líneas y recupera su tamaño original.
5. Muestra la vista previa final y el informe: **Ajustes automáticos** (verde),
   **Requiere atención** (rojo) y **Avisos de la plantilla** (naranja).

Solo se ajustan los elementos con variables y el nombre del estudiante. Si el problema está en
un texto fijo de la plantilla, el informe lo indica para corregirlo en Moodle.

## 4. Protecciones ante errores

| Situación | Qué hace la app |
|---|---|
| Falta un dato | No aplica; marca el campo en rojo. |
| Dato demasiado largo, con `{ } < >` o emojis | No aplica; explica el motivo. |
| Fecha imposible (31 de febrero) | No aplica; lo indica. |
| Duración no numérica o en cero | No aplica; lo indica. |
| Marcador mal escrito (`{ciudad}`, `{{ciudad}`) | Aviso naranja al elegir la plantilla. |
| Filtro desconocido (`{{x\|raro}}`) | Aviso; se ignora el filtro. |
| Caracteres especiales (`&`, comillas) | Se escapan para que Moodle los muestre tal cual. |
| Cambió datos y no los aplicó | Aviso en la pestaña y confirmación antes de generar. |
| Moodle rechaza un cambio | Se muestra el mensaje de Moodle; no se continúa. |
| Un PDF generado sale descuadrado | La fila queda «⚠ revisar diseño» y figura en el reporte CSV. |
