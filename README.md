# DH-01 · Sistema de Gestión de Casos de Asesoría Académica

**Evaluación 3 — Diseño actualizado y primer incremento ejecutable**
Software Design II · Universidad Horizonte · Versión 0.3.0 · 2026-11-09

| | |
|---|---|
| **Equipo** | Donald Pimienta Perez · Orlando Palma Merino · Julian Porto Rangel |
| **Proyecto** | DH-01 — Gestión de casos de asesoría académica |
| **Caso de uso implementado** | Ciclo completo del caso: envío → clasificación → asignación → nota privada y recomendación → resolución → cierre, con historial auditable |
| **Estado de la validación** | **233 pruebas ejecutadas, 233 aprobadas** (2026-11-09). T-PERF-01 y T-UX-01 **NO EJECUTADAS** |
| **Datos** | Exclusivamente sintéticos. Identidad, SIS y correo son adaptadores simulados |

---

## 1. Puesta en marcha

Requisitos: **Python 3.11 o superior**. Nada más: la base de datos es un archivo
SQLite que se crea sola y no hace falta Docker.

```bash
cd evaluacion-3
./scripts/preparar.sh     # instala dependencias y genera la llave de cifrado en .env
./scripts/iniciar.sh      # levanta C-API en http://127.0.0.1:8000
```

En Windows, o si prefiere hacerlo a mano:

```bash
python3 -m pip install -r requirements.txt
export DH01_NOTE_KEY=$(python3 -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())")
export PYTHONPATH=src
python3 -m uvicorn dh01.interfaces.http.app:app --port 8000
```

| Dirección | Qué es |
|---|---|
| `http://127.0.0.1:8000/` | Consola de demostración |
| `http://127.0.0.1:8000/docs` | API navegable, generada a partir del código |
| `http://127.0.0.1:8000/health` | Estado del cifrado y de los externos simulados |

**El worker** (entrega de correo y refresco del caché del SIS) es un proceso aparte,
como en la vista de despliegue. No hace falta para recorrer el flujo:

```bash
./scripts/worker.sh --once        # un ciclo
./scripts/worker.sh --interval 10 # en bucle
```

### Sobre la llave de cifrado

`scripts/preparar.sh` genera una llave AES-256 y la guarda en `.env`, que **no está
versionado**. Si levanta el servidor sin llave, el sistema arranca igual pero las
operaciones sobre notas responden `503`: es el comportamiento previsto, no un fallo,
y está probado.

---

## 2. Recorrido de la demostración

No hay inicio de sesión. En la esquina superior derecha se elige con qué sujeto
sintético actuar; el servidor resuelve el rol a partir de ese sujeto y **ignora
cualquier rol que declare el navegador**.

| Paso | Actuar como | Qué hacer | Qué observar |
|---|---|---|---|
| 1 | **Laura Rojas** (estudiante) | Escribir asunto y descripción → *Guardar borrador* → *Enviar solicitud* | El caso pasa a `SUBMITTED` |
| 2 | **Diego Salas** (coord. de asesoría) | Abrir el caso → *Clasificar* | Aparece la sugerencia de la política `POL-2026-2.1` |
| 3 | **Diego Salas** | Elegir *Nelson Gomez* (ausente) → *Asignar* | **409 ADVISOR_UNAVAILABLE**, el caso no cambia |
| 4 | **Diego Salas** | Elegir *Patricia Moreno* → *Asignar* | Pasa a `ASSIGNED` y se crea la asignación activa |
| 5 | **Patricia Moreno** (asesora) | *Iniciar atención* → registrar una nota → publicar una recomendación | La nota se cifra antes de guardarse |
| 6 | **Ricardo Castro** (otro asesor) | Intentar abrir el caso | No aparece en su bandeja; por API devuelve `403` |
| 7 | **Laura Rojas** | Abrir su solicitud | **Ve la recomendación y ninguna traza de la nota** |
| 8 | **Patricia Moreno** | *Marcar resuelto* con categoría | Pasa a `RESOLVED` |
| 9 | **Diego Salas** | Pestaña *Auditoría* → consultar el caso | Un evento por cada paso, sin texto de notas |
| 10 | **Diego Salas** | Pestaña *Reportes* | Carga por asesor, demanda por tema y distribución por estado |

**El momento que conviene mostrar en el video** es el paso 7 junto al 5: el mismo
caso, dos actores, y la nota que existe para uno y no para el otro.

### Sujetos disponibles

| Sujeto | Nombre | Rol |
|---|---|---|
| `est.lrojas` | Laura Rojas | Estudiante (PROG-SIS) |
| `est.jmendez` | Julian Mendez | Estudiante (PROG-IND) |
| `est.cvargas` | Camila Vargas | Estudiante (PROG-SIS) |
| `ase.pmoreno` | Patricia Moreno | Asesora, disponible |
| `ase.rcastro` | Ricardo Castro | Asesor, disponible |
| `ase.ngomez` | Nelson Gomez | Asesor, **no disponible** |
| `cop.mherrera` | Marcela Herrera | Coordinadora de programa |
| `coa.dsalas` | Diego Salas | Coordinador de asesoría |
| `ti.soporte` | Mesa de Servicios TI | Servicios de TI |

Para probar por consola en lugar de por la interfaz:

```bash
curl -s localhost:8000/api/v1/cases -H 'X-DH01-Subject: est.lrojas' \
     -H 'Content-Type: application/json' \
     -d '{"title":"Choque de horarios","description":"Dos cursos coinciden el martes."}'
```

---

## 3. Verificación

```bash
./scripts/pruebas.sh     # suite completa; guarda la salida fechada en evidence/
```

Resultado de la última ejecución registrada:

```
233 passed in 5.46s
```

| Nivel | Qué cubre | Casos |
|---|---|---|
| Unidad | Máquina de estados, matriz de autorización, política de ruteo, reglas de dependencia entre capas | 198 |
| Integración | Flujo completo, asignación y concurrencia, auditoría, externos caídos | 24 |
| Seguridad | Matriz de acceso a notas, cifrado en reposo, peticiones forjadas | 24 |

### Comprobar el cifrado sin ejecutar nada

Se incluyen las bases de datos generadas durante la validación:

```bash
sqlite3 evidence/demo-cifrado.db \
  "SELECT note_id, key_id, length(ciphertext) FROM advisor_note;"

strings evidence/demo-cifrado.db | grep -i centinela    # no devuelve nada
```

### Regenerar la evidencia

```bash
PYTHONPATH=src python3 scripts/evidencia_flujo.py         # transcripción del slice
PYTHONPATH=src python3 scripts/evidencia_cifrado.py       # T-SEC-02
PYTHONPATH=src python3 scripts/evidencia_concurrencia.py  # T-CON-01, diez carreras
```

---

## 4. Contenido del paquete

```
evaluacion-3/
├── README.md                     este archivo
├── docs/
│   ├── arquitectura-DH01-v2.md       documento vigente del sistema
│   ├── divergencias.md               diseño previsto frente a diseño real
│   ├── trazabilidad.md               requisito → decisión → componente → código → prueba
│   ├── plan-de-pruebas.md            qué se ejecutó y qué no
│   ├── adr/                          las siete decisiones, con su estado actual
│   ├── vistas/                       diagramas, con su estado de vigencia
│   ├── artefactos-evaluacion1-v2/        visión, requisitos, riesgos y bitácoras al día
│   ├── artefactos-evaluacion1-originales/  los mismos, sin modificar, para comparar
│   └── arquitectura-DH01-v1-evaluacion2.md   el documento anterior, sin modificar
├── src/dh01/                     el incremento (dominio, aplicación, infraestructura, interfaces, worker)
├── tests/                        unidad, integración y seguridad
├── evidence/                     salidas fechadas y bases de datos de verificación
├── scripts/                      preparar, iniciar, worker, pruebas y generación de evidencia
└── video-link-or-video.txt       enlace a la grabación
```

**Por dónde empezar a leer:** `docs/divergencias.md` si interesa qué cambió al
construir; `docs/arquitectura-DH01-v2.md` si interesa cómo está hecho;
`evidence/T-FUN-01-transcripcion-del-flujo.txt` si interesa ver el sistema
funcionando sin levantarlo.

---

## 5. Limitaciones conocidas

Se declaran porque forman parte de la entrega, no como descargo.

| Área | Limitación |
|---|---|
| **Identidad** | No hay inicio de sesión, cookies, CSRF ni expiración. El sujeto viaja en una cabecera; el rol lo resuelve el servidor |
| **Base de datos** | SQLite en archivo. El índice único parcial funciona igual, pero SQLite serializa las escrituras: la prueba de concurrencia no reproduce PostgreSQL |
| **Correo** | X-MAIL es un adaptador en memoria. Ningún correo sale del proceso |
| **SIS** | Datos sintéticos estáticos. Se prueba el contrato simulado, no el real |
| **Notificaciones** | Bandeja que se consulta. No hay push: "tiempo real" significa visible al refrescar |
| **Reportes** | Están carga por asesor, demanda por tema y distribución por estado. Faltan tiempo medio de resolución y casos vencidos |
| **Rendimiento** | **No medido.** T-PERF-01 no se ejecutó y no se afirma ningún valor |
| **Usabilidad** | **No evaluada.** T-UX-01 no se ejecutó |
| **Despliegue** | Todo corre en un proceso. La vista V-DEP describe el despliegue previsto, no el de la demostración |
| **Entrega de correo** | Sin garantía de "exactamente una vez": un reinicio del worker en el momento justo puede repetir un aviso |
| **Coordinador de programa** | **Defecto conocido (D-11).** Lee todos los casos y no solo los de su programa, y su remisión (US-008) no está habilitada. Las notas privadas sí le siguen vedadas y no puede escribir nada |

Cuestiones de alcance todavía abiertas con el cliente: **CL-005** (hasta cuándo
puede cancelar el estudiante), la **reapertura** de un caso resuelto, **ASM-03**
(cifrado en la aplicación en lugar de en la base) y la **visibilidad del asesor
saliente** al reasignar. El código toma una posición en las cuatro y la marca como
propuesta; el detalle está en `docs/divergencias.md`, entrada D-10.

---

## 6. Qué cambió respecto de la Evaluación 2

| | Evaluación 2 | Evaluación 3 |
|---|---|---|
| Software | Ninguno | Incremento ejecutable del vertical slice |
| Pruebas | 16 especificadas, todas `NOT EXECUTED` | 14 ejecutadas y aprobadas, 2 declaradas no ejecutadas; 233 casos en total |
| ADR | 6, todos *propuestos* | 7, seis aceptados y uno nuevo surgido al implementar |
| Vistas | 8 diagramas de diseño | 2 nuevas que reflejan el código; el resto revisado y rotulado |
| Evidencia | Ninguna | Transcripción del flujo, cifrado en reposo y diez carreras de concurrencia |

Las diez divergencias entre lo diseñado y lo construido están en
[`docs/divergencias.md`](docs/divergencias.md). Tres de ellas cambiaron el diseño:
el control de concurrencia pasó a ser parte del contrato (D-01), hizo falta una
tercera relación con el caso para el asesor saliente (D-04), y la evidencia de
cifrado estuvo a punto de ser decorativa por el modo WAL de SQLite (D-08).
