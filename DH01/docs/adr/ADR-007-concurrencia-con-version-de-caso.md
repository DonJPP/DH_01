# ADR-007 · Control de concurrencia con la versión del caso en el contrato HTTP

| Campo | Valor |
|---|---|
| Estado | **Aceptada** |
| Fecha de la decisión | **Evaluación 3** · no existía en el diseño anterior |
| Responsable | Arquitecto del equipo · Backend |
| Drivers | AD-02 integridad del ciclo de vida y de la asignación |
| Origen | Divergencia D-01 |

## Contexto

La Evaluación 2 mencionaba `row_version` como un atributo del modelo de datos dentro
de ADR-001 y del escenario QS-03. Al implementar la asignación apareció un problema
que el diseño no resolvía: el servidor no puede distinguir entre un coordinador que
decide reasignar a conciencia y un coordinador que actúa sobre una pantalla
desactualizada. Ambos envían la misma petición.

Esto convierte el control de concurrencia en parte del **contrato** de la API, no en
un detalle de persistencia. Por eso se separa de ADR-001 y se registra aparte.

## Decisión

Las operaciones que compiten por el mismo caso exigen que el cliente declare la
versión sobre la que trabaja, mediante el encabezado `If-Match`. La protección se
aplica en dos niveles independientes:

1. **Bloqueo optimista en la aplicación.** El `UPDATE` del caso lleva `row_version`
   en el `WHERE`. Si otra transacción avanzó la versión primero, la actualización
   afecta cero filas y se traduce en `412 VERSION_CONFLICT`.
2. **Restricción en la base de datos.** El índice único parcial
   `ux_case_assignment_active` sobre `case_assignment(case_id)` donde
   `ended_at IS NULL` impide una segunda asignación activa aunque la aplicación
   fallara. La violación de integridad también se traduce en `412`.

El segundo nivel no es redundante: es el que hace que RN-02 sea una invariante de
los datos y no una promesa del código.

## Cómo se materializó

- `domain/case/entities.py::ensure_version` compara la versión esperada.
- `infrastructure/db/repositories.py::SqlCaseRepository.save` escribe condicionado
  por versión.
- `infrastructure/db/models.py::CaseAssignmentRow` declara el índice único parcial
  con `sqlite_where` y `postgresql_where`.
- `interfaces/http/dependencies.py::expected_version` lee `If-Match`; cada lectura
  devuelve la versión en `ETag`.

## Consecuencias observadas

**A favor.** El perdedor de una carrera recibe una respuesta accionable —recargar y
reintentar— en lugar de sobrescribir en silencio. La invariante está garantizada por
la base.

**En contra.** El contrato es más exigente: un cliente que no envíe `If-Match` en
una operación en disputa trabaja sin protección. Hoy el encabezado es opcional y la
decisión de exigirlo la toma cada servicio; convertirlo en obligatorio para todas las
mutaciones es trabajo derivado.

**Limitación del entorno (D-02).** SQLite serializa las escrituras, por lo que el
ejercicio de concurrencia no reproduce el comportamiento de PostgreSQL bajo carga
real.

## Verificación

| Prueba | Qué demuestra | Resultado |
|---|---|---|
| T-CON-01 | Diez repeticiones con dos hilos sincronizados por barrera: en todas, una asignación confirma, la otra recibe `412` y queda exactamente una asignación activa | **Aprobada, 10/10** |
| T-SEC-03 | Una versión obsoleta se rechaza con `412`; un `If-Match` no numérico con `422` | **Aprobada** |

Evidencia en `evidence/T-CON-01-asignacion-concurrente.txt`.

## Cuándo reconsiderar

Si se migra a PostgreSQL y se decide usar bloqueo pesimista (`SELECT ... FOR UPDATE`)
para las operaciones en disputa, o si el encabezado pasa a ser obligatorio en todas
las mutaciones.
