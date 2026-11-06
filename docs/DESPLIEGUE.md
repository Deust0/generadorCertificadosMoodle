# Despliegue: GitHub y entrega al cliente

## 1. Subir el proyecto a GitHub (primera vez)

1. En GitHub, cree un repositorio **vacío** (sin README, sin .gitignore), de preferencia
   **privado**.
2. En la carpeta del proyecto ejecute:

```bash
git init
```

```bash
git add .
```

```bash
git commit -m "Generador de certificados Moodle v3.0.0"
```

```bash
git branch -M main
```

```bash
git remote add origin https://github.com/<usuario>/<repositorio>.git
```

```bash
git push -u origin main
```

El repositorio es privado y se sube completo (no hay exclusiones en `.gitignore`). El `.exe` y
el instalador superan los 100 MB por archivo que permite GitHub, por eso se suben con **Git LFS**
(`.gitattributes`): ejecute una vez `git lfs install` antes del primer `git add`. Para clonarlo en
otra computadora también hace falta Git LFS instalado.

## 2. Publicar el ejecutable (Releases)

El `.exe` no se guarda en el repositorio; se publica como **Release**.

### Opción A: automático con GitHub Actions

El flujo `.github/workflows/build.yml` compila el `.exe` en un servidor Windows de GitHub:

- En cada `push` a `main`: queda como *artifact* descargable en la pestaña **Actions**.
- Al crear una etiqueta `v*`: se crea un **Release** con el `.exe` adjunto.

Para publicar una versión:

```bash
git tag v3.0.0
```

```bash
git push origin v3.0.0
```

En unos minutos aparece en **Releases** con `GeneradorCertificados.exe` listo para descargar.

### Opción B: manual

1. Compile el `.exe` (vea [COMPILAR_EJECUTABLE.md](COMPILAR_EJECUTABLE.md)).
2. En GitHub: **Releases › Draft a new release**.
3. Etiqueta `v3.0.0`, título y notas (copie del `CHANGELOG.md`).
4. Arrastre `dist\GeneradorCertificados.exe` a *Attach binaries* y pulse **Publish release**.

## 3. Entregar al cliente

1. Envíe `GeneradorCertificados.exe` (o el enlace del Release, si el cliente tiene acceso).
2. El cliente lo guarda donde quiera (por ejemplo, el Escritorio). No requiere instalación.
3. La primera vez:
   - Si Windows SmartScreen avisa: **Más información › Ejecutar de todas formas**.
   - En **⚙ Conexión** ingresa URL, token y credenciales, y pulsa **Guardar y probar conexión**.
4. Entréguele también [MANUAL_DE_USO.md](MANUAL_DE_USO.md) (o un PDF de él).

> Entregue el token y la contraseña por un canal distinto al del `.exe` (por ejemplo, en
> persona o por un gestor de contraseñas), no en el mismo correo.

## 4. Actualizar a una versión nueva

1. Haga los cambios, actualice la versión (vea *Cambiar la versión* en
   [COMPILAR_EJECUTABLE.md](COMPILAR_EJECUTABLE.md)) y `CHANGELOG.md`.
2. `git commit` y `git push`.
3. Cree la etiqueta nueva (`v3.3.0`) para que se publique el Release.
4. El cliente reemplaza el `.exe` anterior. Su configuración se conserva porque vive en
   `%APPDATA%\GeneradorCertificados` y en el Administrador de credenciales de Windows.

## 5. Desinstalar / limpiar en el equipo del cliente

- Borrar el `.exe`.
- Borrar la carpeta `%APPDATA%\GeneradorCertificados`.
- En *Administrador de credenciales › Credenciales de Windows*, eliminar las entradas
  `GeneradorCertificadosMoodle`.
