# Firma electrónica de los certificados

La app puede firmar electrónicamente cada certificado PDF con un archivo de firma **.p12 / .pfx**,
como los que emiten en Ecuador el Banco Central, Security Data, ANF, Uanataca y otras entidades.

## Cómo funciona

1. Moodle genera el certificado (con su QR de verificación).
2. La app lo descarga y **en este equipo** le aplica la firma electrónica (estándar PAdES, el que
   validan Adobe Acrobat/Reader y FirmaEC).
3. Se guarda el PDF firmado en la carpeta de salida. El reporte CSV indica «firmado».

- Se pueden aplicar **dos firmas** (por ejemplo, instructor y representante legal). La segunda no
  invalida la primera.
- El archivo .p12 y su contraseña **no se envían a Moodle ni a ningún servidor**.
- La contraseña **no se guarda**: se escribe cada vez que se abre la app. Solo se recuerda la ruta
  del archivo.
- Si una firma falla, ese certificado **no se guarda** y queda como error, para que no circule un
  certificado sin la firma pedida.

## La firma se ve en el certificado

Cada archivo .p12 se asigna a un firmante: **Firma del representante legal** o **Firma del
instructor** (o *Sin sello visible*). En el certificado de ese firmante:

| ¿Tiene .p12? | Qué aparece en su recuadro de firma |
|---|---|
| Sí | Se **quita la imagen de la firma manuscrita** y se dibuja el **sello de firma electrónica**: un QR con los datos de la firma y el texto «Firmado electrónicamente por: NOMBRE» con la fecha. |
| No | Se conserva la **imagen de la firma** cargada en la app. |

```text
 ▄▄▄▄▄▄   Firmado electrónicamente por:
 █ QR █   RAÚL FLORES VEGA
 ▀▀▀▀▀▀   Fecha: 13/07/2026 10:15
 ___________________________
      Raúl Flores Vega
     Representante Legal
```

- El QR del sello contiene: firmado por, razón, localización (la ciudad del curso), fecha, entidad
  emisora y «VALIDAR CON: https://www.firmadigital.gob.ec».
- El recuadro del sello es además el **campo de firma** del PDF: al hacer clic en él, Adobe Reader
  muestra los detalles y la validez de la firma.
- El recuadro se toma del elemento «Imagen» `firma_representante` / `firma_profesor` de la plantilla.
  Si el certificado no tiene ese elemento, la firma se aplica igual pero sin sello visible (se ve
  solo en el panel de firmas del lector PDF).
- El nombre del sello es el titular del certificado de firma (no se puede cambiar: lo certifica la
  entidad emisora).

## Uso

1. Pestaña **2 · Generar certificados** › marque **🔏 Firmar electrónicamente los PDF**.
2. **Firma 1:** elija el archivo .p12 con «…» y escriba su contraseña. Al salir del campo se muestra
   el titular, la entidad emisora y la vigencia (✔ vigente / ✖ vencido o contraseña incorrecta).
3. A la derecha elija **a quién corresponde** (representante legal o instructor): en ese recuadro
   irá el sello.
4. **Firma 2** (opcional): igual, con el archivo del segundo firmante.
5. Pulse **Generar certificados**.

## Verificar un certificado firmado

- **Adobe Acrobat Reader:** panel *Firmas*. Muestra el firmante y que el documento no fue modificado.
  Si el certificado raíz de la entidad emisora no está en la lista de confianza de Adobe, aparecerá
  «validez desconocida»; se soluciona agregando la raíz de la entidad o validando en FirmaEC.
- **FirmaEC** (Ecuador): *Validar documento* › cargue el PDF.
- Además, el **QR** del certificado abre la página de verificación de Moodle.

## ¿Y la firma digital dentro de Moodle?

Moodle (customcert) trae un elemento «Digital signature», pero **no se recomienda**:

| | Firma en la app (recomendada) | Elemento «Digital signature» de Moodle |
|---|---|---|
| Dónde está la clave privada | Solo en su equipo | Subida al servidor de Moodle |
| Contraseña | No se guarda | Queda guardada en la base de datos de Moodle |
| Número de firmantes | Hasta 2 | 1 |
| Formato del archivo | .p12 / .pfx tal cual | Requiere convertirlo a certificado + clave PEM |
| Estándar | PAdES | Firma básica de TCPDF |

## Imagen de la firma vs. firma electrónica

- La **imagen de la firma** (elementos `firma_profesor` / `firma_representante`) es la rúbrica
  visible en el certificado. Ver [PLANTILLAS_VARIABLES.md](PLANTILLAS_VARIABLES.md).
- La **firma electrónica** (.p12) es la que da validez legal y garantiza que el PDF no fue alterado.

Se pueden usar juntas.
