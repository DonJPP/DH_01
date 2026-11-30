# DH-01 · Sistema de Gestión de Casos de Asesoría Académica

**Entrega final de la Evaluación 3** · Software Design II · Universidad Horizonte

**Equipo:** Donald Pimienta Perez, Orlando Palma Merino y Julian Porto Rangel.

DH-01 reúne la atención de solicitudes de asesoría académica en una consola web. El estudiante crea, edita y envía sus borradores, consulta el estado y el asesor asignado y responde a solicitudes de información. La coordinación clasifica y asigna casos, y el asesor registra notas privadas cifradas, recomendaciones visibles y seguimientos. El ciclo incluye remisión, reasignación, resolución con categoría, reapertura de casos resueltos y cierre.

La aplicación usa una API FastAPI como monolito modular, SQLite y un worker independiente para la bandeja de salida de correo y el refresco de la caché del SIS. La identidad, el SIS y el correo son simulados. Los datos son sintéticos.

## Puesta en marcha

Se requiere Python 3.11 o superior. Desde la carpeta que contiene este README, entra a `DH01`.

### Windows con PowerShell

```powershell
Set-Location DH01
python -m pip install -r requirements.txt
$env:PYTHONPATH = 'src'
if (-not $env:DH01_NOTE_KEY) {
    $env:DH01_NOTE_KEY = python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"
}
python -m uvicorn dh01.interfaces.http.app:app --host 127.0.0.1 --port 8000
```

El comando genera una llave para la sesión de PowerShell si todavía no hay una configurada. Para volver a leer notas de una base existente, usa la misma llave con la que se cifraron.

### Bash

```bash
cd DH01
bash scripts/preparar.sh
bash scripts/iniciar.sh
```

En Bash, el script de preparación guarda la llave en el archivo local `.env`. Si se inicia la API sin llave, las operaciones sobre notas privadas devuelven `503`.

| Dirección | Uso |
| --- | --- |
| `http://127.0.0.1:8000/` | Consola de demostración |
| `http://127.0.0.1:8000/login` | Inicio de sesión |
| `http://127.0.0.1:8000/docs` | Documentación interactiva de la API |
| `http://127.0.0.1:8000/health` | Estado de la API, del cifrado y de los adaptadores simulados |

Para procesar el correo simulado y refrescar la caché del SIS, ejecuta el worker desde `DH01` en otra terminal. En Bash, usa `bash scripts/worker.sh --once` para un ciclo o `bash scripts/worker.sh --interval 10` para ejecutarlo periódicamente. En PowerShell, define `$env:PYTHONPATH = 'src'` y ejecuta `python -m dh01.worker.main --once` o `python -m dh01.worker.main --interval 10`.

## Cuentas y recorrido de demostración

La consola usa una cookie de sesión. El servidor resuelve el rol y el programa de la cuenta autenticada. Para entrar en la consola, solicita al equipo la contraseña de la cuenta sintética correspondiente. El repositorio contiene los hashes de las contraseñas y los scripts de evidencia generan credenciales efímeras para sus propias instancias.

| Usuario | Nombre y rol |
| --- | --- |
| `est.lrojas` | Laura Rojas · Estudiante de PROG-SIS |
| `est.jmendez` | Julian Mendez · Estudiante de PROG-IND |
| `est.cvargas` | Camila Vargas · Estudiante de PROG-SIS |
| `ase.pmoreno` | Patricia Moreno · Asesora disponible |
| `ase.rcastro` | Ricardo Castro · Asesor disponible |
| `ase.ngomez` | Nelson Gomez · Asesor no disponible |
| `cop.mherrera` | Marcela Herrera · Coordinadora de PROG-SIS |
| `coa.dsalas` | Diego Salas · Coordinador central de asesoría |
| `ti.soporte` | Mesa de Servicios TI |

1. Inicia sesión como **Laura Rojas**, crea un borrador, edítalo y envíalo. El caso pasa a `SUBMITTED`.
2. Cambia a **Diego Salas**. Clasifica el caso y asigna a **Patricia Moreno**. La política sugiere un asesor y la coordinación confirma la asignación. Si eliges un asesor no disponible, la API devuelve `409`.
3. Como **Patricia Moreno**, inicia la atención, guarda una nota privada, publica una recomendación y solicita información adicional. El estado pasa a `MORE_INFO`.
4. Como **Laura Rojas**, consulta el responsable y la recomendación, y responde la pregunta. El caso vuelve a `IN_PROGRESS`. La nota privada solo está disponible para el asesor asignado y la coordinación central.
5. Como **Marcela Herrera**, puedes consultar y remitir casos de PROG-SIS. La remisión deja el caso en `REASSIGNED`. Si usas esta opción, **Diego Salas** debe asignar un nuevo asesor y este debe iniciar la atención.
6. El asesor asignado resuelve el caso con una categoría. **Diego Salas** puede reabrirlo desde `RESOLVED` o cerrarlo. En **Auditoría** se registran las transiciones y en **Reportes** aparecen la carga, la demanda, el tiempo medio de resolución y los vencidos sin inicio de atención.

## Pruebas y evidencia

La última ejecución registrada obtuvo **244 pruebas aprobadas**. Los archivos de evidencia incluyen los informes, las bases SQLite de cada escenario y capturas de Chrome de ambos roles.

- [Resultado de la suite](DH01/evidence/resultado-pruebas.txt)
- [Flujo completo](DH01/evidence/T-FUN-01-transcripcion-del-flujo.txt)
- [Asignación concurrente](DH01/evidence/T-CON-01-asignacion-concurrente.txt)
- [Cifrado de notas en reposo](DH01/evidence/T-SEC-02-cifrado-en-reposo.txt)
- [Vista del estudiante](DH01/evidence/consola-vista-estudiante.png) y [vista de la asesora](DH01/evidence/consola-vista-asesor.png)

Desde `DH01`, ejecuta `python -m pytest -q` en PowerShell o `bash scripts/pruebas.sh` en Bash. El script de Bash guarda un informe fechado y devuelve el resultado de la suite.

Para regenerar los informes del flujo, la concurrencia y el cifrado, ejecuta desde `DH01`:

```text
python scripts/evidencia_flujo.py
python scripts/evidencia_concurrencia.py
python scripts/evidencia_cifrado.py
```

En Bash, usa `python3` si ese es el nombre del ejecutable. Los scripts escriben en `evidence/` por defecto. Define `DH01_EVIDENCE_DIR` para generar una copia en otra carpeta.

## Alcance y documentación

- La asignación por programa genera una sugerencia. La ejecución automática sigue pendiente (US-006).
- CL-005 sigue abierta. La regla implementada permite cancelar en `SUBMITTED`, `TRIAGE` y `ASSIGNED`.
- El panel usa un umbral provisional de 7 días calendario para los casos vencidos sin inicio de atención.
- Las sesiones de demostración se mantienen en memoria. La prueba de concurrencia corresponde a SQLite. Las evaluaciones formales T-PERF-01 y T-UX-01 siguen pendientes.

Consulta el [contexto del proyecto](DH01/docs/contexto-dh01.md), la [arquitectura](DH01/docs/arquitectura-DH01-v2.md), las [divergencias](DH01/docs/divergencias.md), la [trazabilidad](DH01/docs/trazabilidad.md) y el [plan de pruebas](DH01/docs/plan-de-pruebas.md). El [enlace a la grabación](DH01/video-link-or-video.txt) también forma parte de la entrega.
