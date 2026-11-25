# Trazabilidad

**DH-01 · Evaluación 3**

La cadena que exige la evaluación es *requisito → decisión → componente →
implementación → prueba*, y debe poder recorrerse en los dos sentidos. Este
documento la recorre entera para los cinco ejes del sistema y después la resume en
una matriz por historia de usuario.

La columna **Estado** usa cuatro valores y solo cuatro:

| Valor | Significado |
|---|---|
| **Implementado** | Existe código que lo hace y una prueba ejecutada que lo demuestra |
| **Simulado** | Funciona, pero contra un adaptador sintético, no contra el sistema real |
| **Diseñado** | Hay decisión y vista, no hay código en este incremento |
| **Pendiente** | Ni código ni decisión cerrada |

---

## 1. Cadenas completas

### Cadena A · Que no se filtre una nota privada

```
US-009 nota privada  ·  SC-02 protección de registros sensibles  ·  CL-003
        ↓
AD-01 confidencialidad por rol y relación con el caso
        ↓
QS-01 acceso no autorizado a una nota: 100 % de la matriz negativa denegada
        ↓
ADR-002 entidades separadas + cifrado en la aplicación
ADR-003 autorización en servidor, denegación por defecto
        ↓
domain/notes/entities.py        AdvisorNote y Recommendation, sin campo de visibilidad
application/authz/policy.py     _RELATION_MATRIX[(NOTE_READ, ADVISOR)] = {ASSIGNED_ADVISOR}
application/notes/service.py    autoriza → cifra → guarda → audita
infrastructure/crypto/aes_gcm.py  AES-256-GCM, nonce || ciphertext, key_id aparte
infrastructure/db/models.py     advisor_note.ciphertext: LargeBinary; sin columna en claro
        ↓
T-SEC-01  siete actores: cinco denegados, dos permitidos        APROBADA
T-SEC-02  la frase centinela no está en .db, -wal ni -shm       APROBADA
T-SEC-03  rol, dueño y estado declarados por el cliente se ignoran  APROBADA
```

**Vuelta atrás.** `advisor_note.ciphertext` es binaria porque ADR-002 decidió cifrar
en la aplicación; ADR-002 existe porque AD-01 exige confidencialidad por relación
con el caso; AD-01 viene de US-009, SC-02 y CL-003. Si alguien propusiera añadir una
columna con el texto en claro, rompería T-SEC-02 antes que la revisión de código.

---

### Cadena B · Que dos coordinadores no asignen el mismo caso

```
US-006 asignación  ·  US-008 remisión  ·  SC-03 flujos y transiciones válidas
        ↓
AD-02 integridad del ciclo de vida y de la asignación
        ↓
QS-02 transición inválida rechazada  ·  QS-03 asignación concurrente
        ↓
ADR-001 una transacción cubre caso, asignación, auditoría y outbox
ADR-007 versión del caso en el contrato HTTP + índice único parcial   ← NUEVA
        ↓
domain/case/states.py                TRANSITIONS como tabla de datos
domain/case/entities.py              ensure_version, apply devuelve el estado previo
application/assignment/service.py    cierra la activa y abre la nueva en una transacción
infrastructure/db/models.py          ux_case_assignment_active WHERE ended_at IS NULL
infrastructure/db/repositories.py    UPDATE ... WHERE row_version = previa
        ↓
T-LIFE-01  matriz completa acción × estado                       APROBADA
T-CON-01   diez carreras con dos hilos: 10/10 una sola ganadora  APROBADA
T-ASG-01   asesor no disponible: 409 y el caso no cambia         APROBADA
```

---

### Cadena C · Que un cambio de política no reescriba el pasado

```
R-001 cambian las políticas  ·  restricción del RFP: admitir cambios de política
        ↓
AD-04 políticas cambiantes
        ↓
QS-05 cambio de política de ruteo
        ↓
ADR-004 política versionada con evaluador intercambiable
        ↓
domain/assignment/routing.py      Strategy: ProgramThenTopic y ManualOnly
infrastructure/db/models.py       routing_policy: validated_rules, content_hash, is_current
application/assignment/service.py el caso guarda policy_version al asignarse
        ↓
T-POL-01  cambiar la regla cambia el destino sin tocar el evaluador   APROBADA
```

---

### Cadena D · Que la caída del SIS no detenga la atención

```
US-018 perfiles del SIS  ·  SC-06 sincronización  ·  R-002 SIS inestable
        ↓
AD-05 dependencias externas simuladas
        ↓
QS-04 SIS no disponible
        ↓
ADR-006 adaptador con caché local y validación de contrato
        ↓
infrastructure/sis/mock_client.py   valida esquema, identificador y revisión
infrastructure/db/models.py         student_profile_cache: fetched_at, stale
worker/outbox_dispatcher.py         refresh_sis_cache: refresca, marca o descarta
        ↓
T-INT-01       SIS caído: perfil marcado, caso operable, recuperación  APROBADA
T-CONTRACT-01  respuestas inválidas rechazadas, sin retroceso del caché APROBADA
```

---

### Cadena E · Que el historial permita reconstruir lo ocurrido

```
US-017 historial completo  ·  SC-05 auditabilidad
        ↓
AD-03 historial auditable
        ↓
QS-06 reconstruir el historial de un caso
        ↓
ADR-001 Unit of Work: la auditoría va en la transacción de la mutación
        ↓
application/ports.py             AuditPort solo expone record y list_for_case
infrastructure/db/repositories.py SqlAuditLog sin update ni delete
domain/case/entities.py          apply devuelve el estado previo (divergencia D-03)
interfaces/http/routers.py       GET /cases/{id}/history
        ↓
T-AUD-01  un evento por mutación; nada tras un rechazo; se revierte junto   APROBADA
```

---

## 2. Matriz por historia de usuario

| Historia | Criterio | Escenario | Driver | ADR | Vista | Código | Prueba | Estado |
|---|---|---|---|---|---|---|---|---|
| US-001 Enviar solicitud | SC-01 | QS-02 | AD-02 | 001 | V-STATE, V-PROC | `application/cases/service.py` | T-FUN-01, T-LIFE-01 | **Implementado** |
| US-002 Editar borrador | SC-01 | — | AD-02 | 001 | V-STATE | `cases/service.py::edit_draft` | T-LIFE-01 | **Implementado** |
| US-003 Cancelar solicitud | SC-01 | QS-02 | AD-02 | 001 | V-STATE | `domain/case/states.py` | T-LIFE-01 | **Implementado** (límite propuesto, CL-005 abierta) |
| US-004 Consultar estado | SC-04 | QS-08 | AD-02 | 001 | V-PROC | `cases/service.py::get_case_view` | T-FUN-01 | **Implementado** |
| US-005 Clasificar por tema | SC-03 | — | AD-02 | 001 | V-PROC | `cases/service.py::transition` | T-FUN-01 | **Implementado** |
| US-006 Asignar / rutear | SC-03 | QS-03, QS-05 | AD-02, AD-04 | 001, 004, 007 | V-COMP-IMPL | `assignment/service.py` | T-CON-01, T-POL-01 | **Implementado** |
| US-007 Bloquear asesor ausente | SC-03 | QS-03 | AD-02 | 007 | V-COMP-IMPL | `domain/assignment/entities.py` | T-ASG-01 | **Implementado** |
| US-008 Reasignar y remitir | SC-03, SC-05 | QS-03 | AD-02, AD-03 | 001, 003 | V-STATE | `assignment/service.py::refer` | Integración de remisión | **Implementado** para asesor y coord. de asesoría; **pendiente** para el coord. de programa (D-11) |
| US-009 Notas privadas | SC-02 | QS-01 | AD-01 | 002, 003 | V-SEQ-NOTA | `notes/service.py` | T-SEC-01, T-SEC-02 | **Implementado** |
| US-010 Recomendaciones | SC-02, SC-04 | QS-01 | AD-01 | 002 | V-SEQ-NOTA | `notes/service.py` | T-SEC-01, T-FUN-01 | **Implementado** |
| US-011 Seguimiento y citas | SC-03 | — | AD-02 | 001 | V-COMP-IMPL | `followup/service.py` | Cubierta por T-FUN-01 | **Implementado** (alcance de CL-007) |
| US-012 Resolver con categoría | SC-03 | QS-02 | AD-02 | 001 | V-STATE | `cases/service.py` | T-FUN-01, T-LIFE-01 | **Implementado** |
| US-013 Correo al estudiante | SC-04 | — | AD-05 | 005 | V-CONT | `worker/outbox_dispatcher.py` | T-INT-02 | **Simulado** (X-MAIL es un mock) |
| US-014 Aviso al asesor | SC-04 | — | AD-05 | 005 | V-CONT | `notifications/service.py` | T-INT-02 | **Implementado** (bandeja interna, sin push) |
| US-015 Paneles operativos | SC-07 | QS-07 | AD-06 | 001 | V-COMP-IMPL | `reports/service.py` | Matriz de acceso a reportes | **Implementado** (parcial: sin tiempos de resolución) |
| US-016 Informes de demanda | SC-07 | — | AD-06 | 001 | V-COMP-IMPL | `reports/service.py` | Matriz de acceso a reportes | **Implementado** |
| US-017 Auditoría | SC-05 | QS-06 | AD-03 | 001 | V-DATA | `SqlAuditLog`, `GET /history` | T-AUD-01 | **Implementado** |
| US-018 SIS simulado | SC-06 | QS-04 | AD-05 | 006 | V-CONT | `infrastructure/sis/` | T-INT-01, T-CONTRACT-01 | **Simulado** por decisión (CL-004) |
| US-019 Identidad simulada | SC-02 | QS-01 | AD-01, AD-05 | 003 | V-CTX | `infrastructure/identity/` | T-SEC-03 | **Simulado**, sin sesiones (D-06) |

---

## 3. Lo que no está

Declararlo es parte de la entrega. No se presenta nada de esto como funcionando.

| Elemento | Estado | Motivo |
|---|---|---|
| Correo real a una dirección | **Simulado** | Fuera de alcance por la Visión; X-MAIL es un adaptador en memoria |
| Inicio de sesión, cookies, CSRF, expiración | **Pendiente** | Recorte declarado, divergencia D-06 |
| Tiempo medio de resolución y casos vencidos | **Diseñado** | Los reportes implementados son carga, demanda y distribución por estado |
| QS-07 rendimiento con 12.000 estudiantes | **Pendiente** | T-PERF-01 **NO EJECUTADA**: no se midió y no se afirma nada |
| QS-08 interpretación del estado por el estudiante | **Pendiente** | T-UX-01 **NO EJECUTADA**: requiere cinco participantes |
| Rotación de la llave de cifrado | **Diseñado** | `key_id` está en el modelo; el procedimiento no existe |
| Despliegue en varios hosts de V-DEP | **Diseñado** | La demostración corre en un proceso y un archivo de base de datos |
| Remisión por parte del coordinador de programa | **Pendiente** | La capacidad existe y está probada, pero no está habilitada para ese rol (D-11, parte A) |
| Lectura del coordinador de programa acotada a su programa | **Defecto conocido** | Hoy lee todos los casos. El requisito dice "de su programa". Alcance: visibilidad; las notas siguen vedadas (D-11, parte B, R-014) |
| PostgreSQL | **Diseñado** | Divergencia D-02 |

---

## 4. De la prueba al requisito

Recorrido inverso, para la defensa oral.

| Prueba | Invariante que protege | Si falla, qué decisión queda en duda |
|---|---|---|
| T-ARCH-01 | El dominio no depende de frameworks | ADR-001: el monolito dejó de ser modular |
| T-SEC-01 | CL-003: quién lee una nota | ADR-003 y el driver AD-01 |
| T-SEC-02 | La nota no existe en claro en disco | ADR-002 y el supuesto ASM-03 modificado |
| T-SEC-03 | RN-10: el cliente no se autoriza a sí mismo | ADR-003 |
| T-CON-01 | RN-02: una sola asignación activa | ADR-007 y el índice de la base |
| T-LIFE-01 | RN-04: solo las transiciones de V-STATE | ADR-001 y la vista V-STATE |
| T-AUD-01 | RN-08: auditoría atómica con la mutación | ADR-001 y el driver AD-03 |
| T-INT-01 | RN-09: una caída externa no deshace lo confirmado | ADR-006 |
| T-INT-02 | RN-09 en la salida de correo | ADR-005 |
| T-POL-01 | La política es dato, no código | ADR-004 |
| *(sin prueba que lo exija)* | Que el coordinador de programa solo vea su programa | **Hueco reconocido:** hay una prueba que fija el comportamiento actual y lo rotula como limitación (D-11) |
