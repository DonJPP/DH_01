# DH-01 · Arquitectura y diseño, versión 2

**Evaluación 3 · Diseño actualizado y primer incremento ejecutable**
Software Design II · Universidad Horizonte

| Campo | Valor |
|---|---|
| Proyecto | DH-01 — Sistema de Gestión de Casos de Asesoría Académica |
| Equipo | Donald Pimienta Perez, Orlando Palma Merino, Julian Porto Rangel |
| Versión del documento | 2.0 · 2026-11-09 |
| Estilo arquitectónico | Monolito modular + worker de segundo plano + base de datos relacional |
| Estado de la evidencia | **233 pruebas ejecutadas y aprobadas.** T-PERF-01 y T-UX-01 siguen **NO EJECUTADAS** |

**Pregunta de la evaluación:** ¿la arquitectura propuesta se convirtió en un
incremento de software real y verificable?

Este documento sustituye al de la Evaluación 2 como descripción vigente del
sistema. El documento anterior se conserva íntegro en
[`arquitectura-DH01-v1-evaluacion2.md`](arquitectura-DH01-v1-evaluacion2.md): sus
secciones de drivers, escenarios de calidad, alternativas y reglas de negocio
siguen siendo válidas y no se repiten aquí. Lo que sí se actualiza es todo lo que
el código cambió.

## Cómo está organizada la documentación

| Documento | Para qué sirve |
|---|---|
| Este archivo | Qué existe hoy, cómo está construido y qué garantiza |
| [`divergencias.md`](divergencias.md) | **Diseño previsto frente a diseño real.** Diez entradas, incluidas las que siguen abiertas |
| [`adr/`](adr/) | Las siete decisiones con su estado tras implementar |
| [`trazabilidad.md`](trazabilidad.md) | Requisito → decisión → componente → implementación → prueba, en los dos sentidos |
| [`plan-de-pruebas.md`](plan-de-pruebas.md) | Qué se ejecutó, con qué resultado y qué no se ejecutó |
| [`vistas/README.md`](vistas/README.md) | Qué vista sigue siendo válida y cuál fue reemplazada |
| [`arquitectura-DH01-v1-evaluacion2.md`](arquitectura-DH01-v1-evaluacion2.md) | El documento de la Evaluación 2, sin modificar |
| [`artefactos-evaluacion1-v2/`](artefactos-evaluacion1-v2/) | Visión, requisitos, backlog, riesgos, clarificaciones y supuestos de la Evaluación 1, puestos al día |
| [`artefactos-evaluacion1-originales/`](artefactos-evaluacion1-originales/) | Los mismos artefactos sin modificar, para comparar |

---

## 1. Qué funciona hoy

El incremento implementa el vertical slice que la sección 12 del documento anterior
prometió, más el historial de auditoría y la bandeja interna de notificaciones.

```
estudiante crea borrador
   └─ envía                                    DRAFT      → SUBMITTED
coordinador de asesoría clasifica por tema     SUBMITTED  → TRIAGE
   └─ consulta la sugerencia de la política versionada
   └─ asigna a un asesor disponible            TRIAGE     → ASSIGNED
        · un asesor ausente se rechaza con 409
        · una segunda asignación simultánea recibe 412
asesor inicia la atención                      ASSIGNED   → IN_PROGRESS
   └─ registra una nota privada (cifrada)
   └─ publica una recomendación (visible al estudiante)
   └─ propone una cita de seguimiento
   └─ resuelve con categoría                   IN_PROGRESS → RESOLVED
coordinador cierra                             RESOLVED   → CLOSED

en paralelo, y en la misma transacción de cada paso:
   · un evento de auditoría con actor, acción, fecha y estado antes y después
   · la notificación interna al destinatario
   · la intención de correo en el outbox, que entrega el worker aparte
```

**Las reglas de dominio que se ejercitan, no solo se declaran:**

| Regla | Dónde se comprueba |
|---|---|
| RN-02 · una sola asignación activa por caso | Índice único parcial + bloqueo optimista |
| RN-03 · no se asigna a un asesor ausente | Entidad `Advisor.ensure_available` |
| RN-04 · solo las transiciones de V-STATE | Tabla de transiciones en el dominio |
| RN-05 · solo el asesor asignado y la coordinación leen notas | Matriz de autorización |
| RN-07 · remitir exige nota de transferencia | `Referral.validate_note` |
| RN-08 · auditoría en la misma transacción | Unit of Work |
| RN-09 · un fallo externo no deshace lo confirmado | Outbox y caché del SIS |
| RN-10 · el cliente no se autoriza a sí mismo | Rol leído de la base, no de la petición |
| *(excepción declarada)* | La lectura del coordinador de programa no está acotada por programa: ver D-11 |
| RN-11 · resolver exige categoría | Catálogo cerrado en la entidad |
| RN-12 · solo datos sintéticos | Conjunto de carga inicial |

---

## 2. Cómo la arquitectura se refleja en el código

![V-COMP-IMPL](vistas/V-COMP-IMPL.png)

La estructura de paquetes reproduce la vista de componentes. No es una coincidencia
que se mantenga: hay una prueba que falla si deja de ser cierta.

```
src/dh01/
├── domain/              reglas e invariantes. No importa HTTP, SQL ni adaptadores
│   ├── case/            máquina de estados (V-STATE) y entidad Caso
│   ├── assignment/      asesor, asignación activa, remisión, política de ruteo
│   ├── notes/           nota privada y recomendación, entidades separadas
│   ├── followup/        cita propuesta (alcance de CL-007)
│   └── shared/          errores de dominio, roles y relaciones
├── application/         casos de uso y frontera transaccional
│   ├── authz/           política única de autorización
│   ├── cases/ assignment/ notes/ followup/ notifications/ reports/
│   ├── ports.py         contratos que la infraestructura implementa
│   └── context.py       resuelve la relación del actor con el caso
├── infrastructure/      adaptadores
│   ├── db/              modelos, repositorios, Unit of Work, carga inicial
│   ├── crypto/          AES-256-GCM
│   └── identity/ sis/ mail/   los tres externos simulados
├── interfaces/
│   ├── http/            routers, errores, raíz de composición
│   └── web/             consola mínima de demostración
└── worker/              C-WORKER: outbox y refresco del caché del SIS
```

**La regla de dependencia.** El dominio no importa SQLAlchemy, FastAPI, Pydantic ni
ninguna otra capa; la aplicación no importa FastAPI. `tests/unit/test_arquitectura.py`
recorre las importaciones de cada archivo con el analizador sintáctico de Python y
falla si la regla se rompe. Esa prueba es la razón por la que la vista sigue
describiendo el código tres semanas después de dibujarla.

**Dónde vive cada cosa.** Una pregunta frecuente en la revisión es "¿dónde está la
regla X?". La respuesta corta: las invariantes están en `domain/`, la orquestación y
la transacción en `application/`, el SQL en `infrastructure/db/`, y el mapeo a
códigos HTTP en `interfaces/http/errors.py`. Un router que contenga una regla está
en la capa equivocada.

---

## 3. El caso de uso crítico, en detalle

![V-SEQ-NOTA](vistas/V-SEQ-NOTA.png)

Registrar una nota privada es el caso de uso que concentra el driver AD-01. El orden
de los pasos importa y es deliberado:

1. **Autorizar antes de cifrar.** Si el actor no puede, no se gasta una operación
   criptográfica ni se abre transacción.
2. **Cifrar antes de abrir la transacción.** Si la llave no está disponible, la
   base de datos nunca llega a recibir nada.
3. **Escribir la nota y la auditoría en la misma transacción.** O quedan las dos o
   no queda ninguna.
4. **Auditar metadatos, nunca contenido.** El evento guarda `note_id` y la longitud
   del texto; eso basta para reconstruir el historial y no filtra nada.

Las cuatro rutas de error están en el pie del diagrama, cada una con su código HTTP
y la prueba que la cubre.

---

## 4. Contrato de la API, tal como está implementado

Prefijo `/api/v1`. La identidad viaja en `X-DH01-Subject`; el rol se lee siempre del
servidor. Las operaciones que compiten por el mismo caso aceptan `If-Match` con la
versión leída, y toda lectura de un caso devuelve esa versión en `ETag`.

| Método y ruta | Quién | Regla de contrato |
|---|---|---|
| `GET /me` | cualquiera con sujeto válido | Devuelve el rol resuelto por el servidor |
| `GET /directory` | abierto | Sujetos sintéticos para la demostración; no existe en producción |
| `GET /topics` | abierto | Catálogo de temas |
| `POST /cases` | estudiante | El dueño sale de la sesión, no del cuerpo |
| `PATCH /cases/{id}` | dueño | Solo en `DRAFT`; exige versión |
| `POST /cases/{id}/submissions` | dueño | `DRAFT → SUBMITTED` |
| `GET /cases` | según rol | El estudiante ve los suyos; el asesor los asignados; la coordinación la cola |
| `GET /cases/{id}` | según relación | **Nunca incluye notas, para ningún actor** (D-09) |
| `POST /cases/{id}/triage` | coord. de asesoría | Exige tema |
| `GET /cases/{id}/routing-suggestion` | coord. de asesoría | Sugiere, no aplica |
| `POST /cases/{id}/assignments` | coord. de asesoría | Asesor disponible + versión; `409` o `412` si no |
| `POST /cases/{id}/referrals` | asesor asignado o coordinación | Nota de transferencia obligatoria |
| `POST /cases/{id}/start` | asesor asignado | `ASSIGNED → IN_PROGRESS` |
| `POST /cases/{id}/info-requests` · `/info-responses` | asesor · estudiante | Ciclo `MORE_INFO` |
| `POST /cases/{id}/notes` · `GET` | asesor asignado · coord. de asesoría | CL-003 |
| `POST /cases/{id}/recommendations` · `GET` | asesor asignado · además el dueño lee | Entidad distinta de la nota |
| `POST /cases/{id}/follow-ups` | asesor asignado | Fecha futura y modalidad |
| `POST /cases/{id}/resolutions` | asesor asignado | Categoría del catálogo |
| `POST /cases/{id}/closures` · `/reopenings` | coord. de asesoría | La reapertura es **propuesta** |
| `POST /cases/{id}/cancellations` | dueño | Antes de `IN_PROGRESS`; **CL-005 abierta** |
| `GET /cases/{id}/history` | asesor asignado, coordinación, TI | Metadatos; sin texto de notas |
| `GET /notifications` · `POST /{id}/read` | cada quien la suya | Filtrado por el servidor |
| `PATCH /advisors/{id}/availability` | coordinación o TI | US-007 |
| `GET /reports/{workload,demand,states}` | coordinación o TI | Solo lectura |

**Códigos de error.** `403` acción no permitida · `404` recurso inexistente ·
`409 INVALID_TRANSITION` o `ADVISOR_UNAVAILABLE` · `412 VERSION_CONFLICT` ·
`422 VALIDATION_FAILED` · `503 DEPENDENCY_UNAVAILABLE`. Ningún mensaje revela
contenido de otros casos ni de notas, y hay una prueba que lo comprueba.

La especificación navegable se genera sola en `http://127.0.0.1:8000/docs`.

---

## 5. Decisiones: qué sobrevivió al contacto con el código

Los seis ADR de la Evaluación 2 estaban en estado *propuesto*. Ninguno fue
reemplazado. Uno se añadió.

| ADR | Estado tras implementar | Cambio |
|---|---|---|
| ADR-001 Monolito modular | Aceptada | Refinada por D-01 y D-03 |
| ADR-002 Notas separadas y cifradas | Aceptada | Confirma la modificación de ASM-03; pendiente con TI |
| ADR-003 Autorización en servidor | Aceptada | Alcance acotado: sin sesiones (D-06); nueva relación `PREVIOUS_ADVISOR` (D-04) |
| ADR-004 Política versionada | Aceptada | Sin cambios de fondo |
| ADR-005 Bandeja interna y outbox | Aceptada | Defecto de orden corregido (D-05) |
| ADR-006 Adaptador del SIS con caché | Aceptada | Sin cambios de fondo |
| **ADR-007 Versión del caso en el contrato** | **Nueva** | Extraída de ADR-001 al descubrir que el control de concurrencia es parte del contrato, no de la persistencia |

El detalle de cada cambio está en [`divergencias.md`](divergencias.md).

---

## 6. Lo que la evidencia demuestra, y lo que no

### Demuestra

| Afirmación | Evidencia |
|---|---|
| Un usuario sin permiso recibe `403` y no obtiene ningún campo de la nota | T-SEC-01: cinco actores denegados, dos permitidos |
| La nota no existe en claro en el disco | T-SEC-02: búsqueda en `.db`, `-wal` y `-shm` tras checkpoint |
| Dos asignaciones simultáneas no producen dos asignaciones activas | T-CON-01: diez carreras con hilos, 10/10 |
| Una transición no definida se rechaza y el caso no cambia | T-LIFE-01: matriz completa de 12 × 10 |
| Un fallo antes del `COMMIT` no deja auditoría huérfana | T-AUD-01: fallo inyectado en el repositorio |
| Una caída del SIS o del correo no deshace lo confirmado | T-INT-01, T-INT-02 |
| Cambiar la política no exige tocar el evaluador | T-POL-01 |
| El dominio no depende de frameworks | T-ARCH-01 |

### No demuestra

| Afirmación que **no** se hace | Motivo |
|---|---|
| Que el sistema aguante 12.000 estudiantes | **T-PERF-01 NO EJECUTADA.** No se midió nada |
| Que los estudiantes entiendan el estado de su caso | **T-UX-01 NO EJECUTADA.** No se hizo el estudio |
| Que funcione bajo concurrencia real de PostgreSQL | SQLite serializa las escrituras (D-02) |
| Que la identidad institucional real vaya a integrarse sin fricción | El adaptador es simulado (D-06) |
| Que el correo llegue a un buzón | X-MAIL es un adaptador en memoria |
| Que el sistema esté disponible ante fallos | Un host y una base: punto único de falla (R-010, aceptado) |
| Que el coordinador de programa vea solo los casos de su programa | **Defecto conocido D-11.** Hoy lee todos los casos; las notas privadas sí le siguen vedadas |

---

## 7. Riesgos, al día

| ID | Riesgo | Estado |
|---|---|---|
| R-001 | Cambian las políticas | **Mitigado y verificado** por ADR-004 y T-POL-01 |
| R-002 | SIS simulado inestable | **Mitigado y verificado** por ADR-006 y T-INT-01 |
| R-005 | Equipo sin experiencia en cifrado | **Cerrado.** La prueba técnica se hizo: T-SEC-02 aprobada |
| R-008 | Pérdida o exposición de la llave | **Abierto.** `key_id` permite rotación; el procedimiento no existe |
| R-009 | Un administrador de base de datos puede alterar la auditoría | **Abierto.** Riesgo residual reconocido |
| R-010 | Un host y una base son punto único de falla | **Aceptado** para el semestre |
| R-011 | La regla de acceso al reasignar no está validada | **Abierto.** Implementada como propuesta (D-04) |
| R-012 | Inconsistencias de la Evaluación 1 sin cerrar | **Abierto.** CL-005, reapertura y ASM-03 (D-10) |
| R-013 | Los límites entre módulos se erosionan | **Mitigado** por T-ARCH-01 en cada ejecución |
| **R-014** | El coordinador de programa lee casos fuera de su programa, y su remisión (US-008) no está habilitada | **Abierto.** Defecto conocido documentado en D-11; alcance limitado a visibilidad, sin exposición de notas |

## 8. Trabajo derivado

| Trabajo | Origen | Responsable |
|---|---|---|
| Cerrar CL-005, la reapertura y la visibilidad al reasignar con el cliente | D-10, R-011, R-012 | Product Manager |
| Confirmar con Servicios de TI el cifrado en la aplicación | ADR-002, R-008 | Arquitecto |
| Actualizar el backlog: la auditoría y US-017 se adelantaron al incremento | D-07 | Product Manager |
| Migrar a PostgreSQL y repetir T-CON-01 con concurrencia real | D-02 | Backend |
| Ejecutar T-PERF-01 y T-UX-01, o retirar QS-07 y QS-08 del alcance | Sección 6 | Equipo |
| Completar los reportes de tiempo de resolución y casos vencidos | Trazabilidad, sección 3 | Backend |
| Decidir si `If-Match` pasa a ser obligatorio en toda mutación | ADR-007 | Arquitecto |
| Acotar la lectura del coordinador de programa a su propio programa | D-11, R-014 | Backend |
| Habilitar la remisión (US-008) para el coordinador de programa, o retirarla de su alcance con el cliente | D-11 | Product Manager |
| Documentar el procedimiento de rotación de la llave | R-008 | Arquitecto, TI |

---

## 9. Para la defensa

Cualquier integrante debe poder recorrer estas tres cadenas sin leer:

1. **La fuga de notas.** US-009 → SC-02 → AD-01 → QS-01 → módulo de Notas y
   Autorización → ADR-002 y ADR-003 → T-SEC-01 y T-SEC-02. Y poder abrir el archivo
   de base de datos en vivo para mostrar que el texto no está.
2. **La asignación concurrente.** US-006 → SC-03 → AD-02 → QS-03 → ADR-007 →
   T-CON-01. Explicando por qué hay dos mecanismos y no uno.
3. **Monolito modular frente a microservicios.** Sección 6 del documento v1 y
   ADR-001, incluyendo cuándo se reconsideraría y qué se extraería primero.

Y una cuarta, propia de esta entrega: **qué cambió al implementar**. Las diez
entradas de `divergencias.md`, con énfasis en D-01, D-04 y D-08, que son las que
modificaron el diseño en vez de solo confirmarlo.
