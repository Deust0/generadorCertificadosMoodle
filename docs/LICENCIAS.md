# Licencias y códigos de activación

El programa necesita un **código de activación** para funcionar. Se valida **sin servidor**: cada
código lleva una firma digital (Ed25519) que el programa comprueba con una clave pública. Solo
quien tiene la **clave privada** (el desarrollador) puede crear códigos válidos.

## Para el cliente

1. Al abrir el programa por primera vez (o cuando vence la licencia) aparece **Activación**.
2. Pegue el código completo (empieza con `GC-`) y pulse **Activar**.
3. La vigencia se ve en el menú lateral (**🔑 Licencia hasta dd/mm/aaaa**). 15 días antes del
   vencimiento, el programa avisa al iniciar.
4. Para renovar, pulse **🔑 Licencia** e ingrese el código nuevo: los meses se **suman** a los que
   quedan.

El **código de equipo** que muestra la ventana sirve para pedir un código exclusivo para esa
computadora.

## Qué se valida

| Control | Detalle |
|---|---|
| Autenticidad | Códigos inventados o alterados (fechas, meses, equipo) se rechazan. |
| Ventana de activación | Un código de periodo solo se activa dentro de su semestre. |
| Vigencia | 6 meses desde la activación (nunca más de 6 meses después del fin de su semestre). |
| Un solo uso | Un código ya usado en el equipo no se puede volver a activar, aunque se borre el archivo de licencia (hay copia en el registro de Windows). |
| Equipo | La activación queda ligada al equipo y al usuario de Windows (cifrada con DPAPI): copiarla a otra PC no funciona. |
| Reloj | Si se atrasa la fecha de Windows para alargar la licencia, el programa lo detecta y se bloquea hasta corregirla. |
| Cada inicio y antes de cada tarea | Se valida al abrir el programa, antes de matricular, de aplicar una plantilla y de generar certificados. Sin licencia válida no se conecta a Moodle. |

**Límite sin servidor:** el programa no puede saber si un código de **periodo** ya se activó en
*otra* computadora. Si eso es un riesgo, entregue **códigos de equipo** (ver abajo), que solo
funcionan en la computadora para la que se generaron.

## Para el desarrollador

La herramienta es `tools/licencias.py`. Usa la carpeta `licencias_privadas/` del repositorio
(privado); si no existe, `%USERPROFILE%\Documents\GeneradorCertificados-Licencias`. Contiene:

| Archivo | Qué es |
|---|---|
| `clave_privada_licencias.pem` | **Clave privada. Haga copia de seguridad (USB cifrado, gestor de contraseñas). Solo en este repositorio privado; nunca la envíe ni haga público el repositorio.** Si se pierde, no podrá crear más códigos para las versiones ya instaladas. |
| `clave_publica.txt` | Clave pública (la misma que está en `certgen/licensing.py`). |
| `codigos_periodo.csv` | Códigos de periodo generados (columnas `cliente` y `entregado` para llevar el control). |
| `codigos_equipo.csv` | Códigos de equipo emitidos. |
| `series.json` | Último número de serie usado (evita repetir códigos). |

### Comandos

```bash
# Códigos de periodo: 5 por semestre desde el semestre actual hasta 2030 (ya generados: series 1001-1045)
python tools/licencias.py periodos --hasta 2030 --por-semestre 5

# Código exclusivo para un equipo (el cliente le envía su «código de equipo»)
python tools/licencias.py equipo --codigo-equipo DZT4-DV7R-M2CPW --meses 6 --cliente "Clave Empresarial"

# Ver los datos de un código
python tools/licencias.py verificar GC-XXXXX-...
```

### Clonar el repositorio en otra computadora

La clave privada y los códigos están en `licencias_privadas/`, así que al clonar el repositorio
puede seguir generando códigos de inmediato. **El repositorio debe ser siempre privado**: quien
tenga esa carpeta puede crear licencias válidas. Conserve además una copia de seguridad fuera de
GitHub.

### Cambiar la clave (solo si se filtró)

`python tools/licencias.py crear-clave --forzar`, pegue la clave pública nueva en
`PUBLIC_KEY_B64` de `certgen/licensing.py`, publique una versión nueva y entregue códigos nuevos:
los anteriores dejan de valer en esa versión.

### Siguiente paso recomendado

Para un control total (un código = una instalación, bloqueo remoto, ver qué equipos están
activos), se necesita un pequeño servidor de licencias. El formato de los códigos ya incluye
número de serie y tipo, así que puede reutilizarse.
