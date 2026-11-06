# Configuración de Moodle (una sola vez)

Esta configuración la hace el **administrador del sitio Moodle** una vez. Después, cualquier
persona con la app y las credenciales puede trabajar sin tocar Moodle.

## Requisitos

- Moodle 3.9 o superior (probado en 4.x).
- Plugin **Custom certificate** (`mod_customcert`) instalado.
- Una cuenta con rol de **administrador** (o un gestor con permisos sobre los cursos y las
  plantillas de certificados).

## 1. Activar los servicios web

1. *Administración del sitio › General › Funcionalidades avanzadas* (en versiones antiguas:
   *Administración del sitio › Funcionalidades avanzadas*).
2. Marque **Habilitar servicios web** y guarde.

## 2. Habilitar el protocolo REST

1. *Administración del sitio › Servidor › Servicios web › Administrar protocolos*.
2. Habilite **Protocolo REST** (ícono del ojo).

## 3. Crear el servicio externo

1. *Administración del sitio › Servidor › Servicios web › Servicios externos* › **Agregar**.
2. Complete:
   - **Nombre:** `Generador de certificados`
   - **Habilitado:** ✔
   - **Solo usuarios autorizados:** ✔
3. Guarde y pulse **Funciones** › **Agregar funciones**. Agregue:

| Función | Uso en la app |
|---|---|
| `core_webservice_get_site_info` | Probar la conexión |
| `core_course_get_courses` | Lista de cursos |
| `core_course_get_contents` | Buscar la actividad de certificado del curso |
| `core_enrol_get_enrolled_users` | Lista de estudiantes del curso |
| `core_user_get_users_by_field` | Saber qué usuarios ya existen |
| `core_user_create_users` | Crear usuarios |
| `core_user_update_users` | Restablecer contraseñas (opcional en la app) |
| `enrol_manual_enrol_users` | Matricular |
| `mod_customcert_list_issues` | *Opcional:* mostrar quién ya tiene certificado emitido |

> `mod_customcert_list_issues` solo existe en versiones recientes del plugin. Si no aparece,
> la app funciona igual y simplemente no muestra la columna «Emitido / Pendiente».

## 4. Autorizar al usuario

1. En la lista de servicios externos, pulse **Usuarios autorizados** del servicio creado.
2. Agregue la cuenta de administrador que usará la app.

## 5. Crear el token

1. *Administración del sitio › Servidor › Servicios web › Administrar tokens* › **Crear token**.
2. Usuario: la cuenta autorizada · Servicio: `Generador de certificados`.
3. Copie el token. Se pega en la app, en **⚙ Conexión › Token de Web Services**.

> Trate el token como una contraseña: permite crear usuarios en el sitio.

## 6. Matriculación manual

La app matricula con el método **Matriculación manual**. Verifique que esté habilitado en
*Administración del sitio › Plugins › Matriculaciones › Gestionar plugins de matriculación*,
y que el curso tenga ese método en *Participantes › Métodos de matriculación*.

## 7. Plantillas de certificado

La app lista las plantillas guardadas a nivel de sitio:
*Administración del sitio › Plugins › Módulos de actividad › Custom certificate › Gestionar
plantillas* (o la URL `/mod/customcert/manage_templates.php`). Cree y diseñe allí las plantillas
(fondo, textos, nombre del estudiante, fecha, código, QR…).

## 8. Contraseñas de los estudiantes

Por defecto la app crea las cuentas con **contraseña = cédula**, igual que el script original.
Si en *Administración del sitio › Seguridad › Políticas del sitio* está activa la
**Política de contraseñas**, Moodle rechazará esas contraseñas. Opciones:

- Desactivar la política de contraseñas, o
- Usar en la app la opción **Contraseña fija** (que cumpla la política), o
- Llenar la columna `password` del Excel.

Además, *Forzar cambio de contraseña* no debe estar activo para estas cuentas, porque impediría
descargar el certificado iniciando sesión como el estudiante.

## Comprobación

En la app, **⚙ Conexión › Guardar y probar conexión** debe mostrar:

```
✔ Web Services OK: «Nombre del sitio» (Moodle 4.x), usuario admin
✔ Sesión de administrador iniciada como admin
✔ Plantillas de certificado del sitio: N
```

Si aparece `✖ Faltan funciones en el servicio externo: …`, vuelva al paso 3 y agréguelas.
