# Diseño previsto frente a diseño real

**DH-01 · Evaluación 3** · Equipo: Donald Pimienta Perez, Orlando Palma Merino, Julian Porto Rangel

Este documento registra lo que cambió entre el diseño entregado en la Evaluación 2
y el software que existe hoy. Está escrito antes que el resto de la documentación
porque es el que decide qué hay que corregir en las vistas y en los ADRs.

Cada entrada dice qué se había decidido, qué apareció al construirlo, qué se hizo
y dónde se puede comprobar. Las que no se resolvieron están marcadas como abiertas;
no se cierran por conveniencia.

---

## Resumen

| ID | Tema | Tipo | Efecto sobre el diseño |
|---|---|---|---|
| D-01 | `row_version` pasó de detalle a pieza central | Hallazgo al implementar | Refina ADR-001 |
| D-02 | SQLite en lugar de PostgreSQL | Decisión de entorno | Limita el alcance de T-CON-01 |
| D-03 | La auditoría necesita el estado anterior, no solo el nuevo | Hallazgo al implementar | Refina RN-08 |
| D-04 | El asesor saliente conserva el caso pero pierde las notas | Regla que faltaba precisar | Nueva relación `PREVIOUS_ADVISOR` |
| D-05 | El `INSERT` del outbox exige orden explícito | Defecto encontrado y corregido | Sin efecto en el diseño |
| D-06 | Identidad por cabecera, sin inicio de sesión | Recorte declarado de alcance | Limita lo que prueba ADR-003 |
| D-07 | La auditoría se escribe desde el Sprint 1 | Confirmación de la decisión 9 | Ajusta el backlog |
| D-08 | Modo WAL de SQLite y la evidencia de cifrado | Hallazgo al validar | Corrige la prueba T-SEC-02 |
| D-09 | `GET /cases/{id}` no entrega notas ni al asesor asignado | Refuerzo de ADR-002 | Añade una regla de contrato |
| D-10 | Reapertura y CL-005 siguen sin confirmar | Pendiente heredado | Abierto |
| D-11 | El coordinador de programa quedó incompleto y con lectura demasiado amplia | **Defecto conocido** + recorte de alcance | Abierto |

---

## D-01 · `row_version` pasó de ser un detalle a sostener el caso de uso

**Lo previsto.** La Evaluación 2 mencionaba el bloqueo optimista con `row_version`
dentro de ADR-001 y de QS-03, como un atributo más del modelo de datos.

**Lo que apareció.** Al implementar la asignación quedó claro que `row_version` no
es un atributo: es parte del contrato de la API. Sin un encabezado que transporte la
versión que el cliente leyó, el servidor no puede distinguir entre "el coordinador
decidió reasignar" y "el coordinador está trabajando sobre una pantalla vieja". Ese
encabezado tuvo que diseñarse, no solo implementarse.

**Lo que se hizo.** Las operaciones que compiten por el mismo caso exigen
`If-Match: <row_version>`. El `UPDATE` lleva la versión en el `WHERE`, de modo que
el perdedor de una carrera afecta cero filas y recibe `412`. La versión viaja de
vuelta en el encabezado `ETag` de cada lectura.

**Consecuencia.** La decisión es más fuerte de lo que el documento original dejaba
ver: el control de concurrencia atraviesa las tres capas, no vive solo en la base.
Queda recogido en la sección 10 del documento de arquitectura v2.

**Evidencia.** `evidence/T-CON-01-asignacion-concurrente.txt`;
`tests/integration/test_asignacion.py`; `tests/security/test_peticiones_forjadas.py`.

---

## D-02 · SQLite en lugar de PostgreSQL

**Lo previsto.** "Una base de datos relacional", con un índice único parcial sobre
la asignación activa y `SELECT ... FOR UPDATE` implícito en la frase "bajo bloqueo
de fila".

**Lo que apareció.** Para que la entrega se pueda ejecutar sin instalar un servidor
de base de datos se eligió SQLite en archivo. El índice único parcial existe en
SQLite y funciona igual, de modo que RN-02 se cumple. Pero SQLite **serializa las
escrituras** y no ofrece `SELECT ... FOR UPDATE`.

**Lo que se hizo.** `get_for_update` existe en el repositorio como punto de
extensión pero hoy es una lectura normal; la protección efectiva es el bloqueo
optimista de D-01 más la restricción de la base. Se activaron `PRAGMA foreign_keys`
y `journal_mode=WAL` para acercar el comportamiento al del motor previsto.

**Lo que esto limita.** T-CON-01 demuestra que dos peticiones simultáneas no
producen dos asignaciones activas y que una recibe `412`, pero **no** demuestra el
comportamiento de DH-01 bajo concurrencia real de PostgreSQL. Afirmar lo contrario
sería deshonesto. La migración a PostgreSQL no debería requerir cambios de código
fuera de `infrastructure/db/engine.py`, porque el resto usa SQLAlchemy sin
construcciones específicas del motor; eso tampoco está demostrado todavía.

**Evidencia.** `evidence/T-CON-01-asignacion-concurrente.txt`, que declara esta
misma limitación al pie.

---

## D-03 · La auditoría necesita el estado anterior, no solo el nuevo

**Lo previsto.** RN-08 pedía "un evento de auditoría por cada mutación aceptada,
con antes y después".

**Lo que apareció.** La entidad aplica la transición y se queda con el estado nuevo;
el anterior se pierde si nadie lo captura. Una auditoría que solo registra el estado
resultante no permite reconstruir el historial de QS-06: dos eventos consecutivos
`ASSIGNED` no distinguen una primera asignación de una reasignación.

**Lo que se hizo.** `Case.apply()` **devuelve** el estado previo. No es un detalle
de implementación: es lo que hace posible la traza. El servicio lo usa para componer
`before_after`.

**Evidencia.** `tests/integration/test_auditoria.py::test_cada_evento_lleva_actor_fecha_y_estado_antes_y_despues`.

---

## D-04 · El asesor saliente conserva el caso pero pierde las notas

**Lo previsto.** La decisión 5 de la sección 2 decía: "al reasignar, el asesor
saliente pierde acceso y el entrante ve las notas previas". Estaba marcada como
propuesta del equipo.

**Lo que apareció.** "Pierde acceso" admite dos lecturas: pierde acceso a las notas,
o pierde acceso al caso completo. La segunda hace imposible que un asesor explique
después por qué actuó como actuó, lo que choca con el propósito de auditabilidad.

**Lo que se hizo.** Se introdujo una tercera relación con el caso,
`PREVIOUS_ADVISOR`, distinta de `ASSIGNED_ADVISOR` y de `NONE`. El asesor saliente
conserva la lectura del caso y de las recomendaciones, y pierde la lectura de las
notas privadas y toda capacidad de escritura.

**Estado.** Sigue siendo una **propuesta del equipo**. R-011 continúa abierto:
debe validarse con el coordinador de asesoría.

**Evidencia.** `tests/integration/test_asignacion.py::test_al_remitir_el_asesor_saliente_pierde_acceso_a_las_notas`;
`tests/unit/test_politica_autorizacion.py::test_el_asesor_saliente_pierde_el_acceso_a_las_notas`.

---

## D-05 · El `INSERT` del outbox exige orden explícito

**Lo previsto.** ADR-005: el evento de outbox y su entrega se escriben en la misma
transacción que la mutación de negocio.

**Lo que apareció.** Un defecto real durante la primera ejecución del flujo: al
enviar el caso, el `COMMIT` fallaba con `FOREIGN KEY constraint failed`. Los modelos
no declaran `relationship()` entre `outbox_event` y `delivery`, así que SQLAlchemy
no conocía la dependencia y podía emitir el `INSERT` de la entrega antes que el del
evento.

**Lo que se hizo.** Un `flush()` explícito entre ambos `INSERT`, con el comentario
que explica por qué está ahí. Se prefirió eso a declarar la relación ORM para no
introducir navegación entre filas que ningún caso de uso necesita.

**Lectura.** Es exactamente el tipo de problema que solo aparece al ejecutar: el
diseño era correcto y la transacción es atómica, pero el orden dentro de ella no
estaba determinado.

---

## D-06 · Identidad por cabecera, sin inicio de sesión

**Lo previsto.** ADR-003: la identidad la entrega X-ID; el rol y la relación se
resuelven en el servidor.

**Lo que se hizo.** El cliente declara un sujeto sintético en la cabecera
`X-DH01-Subject`. El servidor busca ese sujeto en `user_account` y lee de ahí el rol
y el programa. **El rol que envíe el cliente se ignora por completo.**

**Lo que esto limita.** No hay sesión, ni cookies, ni protección CSRF, ni expiración.
La parte de ADR-003 que se demuestra es la que importa para el driver AD-01 —que la
decisión de acceso se tome en el servidor a partir del rol y de la relación con el
caso— y no la gestión de sesiones, que queda fuera del incremento.

**Evidencia.** `tests/security/test_peticiones_forjadas.py` prueba que declarar otro
rol, otro dueño u otro estado en el cuerpo no cambia nada.

---

## D-07 · La auditoría se escribe desde el primer sprint

**Lo previsto.** La decisión 9 de la sección 2 proponía adelantar la escritura de
auditoría al Sprint 1 aunque US-017 estuviera planificada en el Sprint 3.

**Lo que se confirmó.** No era una preferencia: es una consecuencia de RN-08. Si la
auditoría no se escribe dentro de la misma transacción desde la primera mutación,
después no se puede añadir sin reescribir todos los servicios.

**Lo que se hizo.** Toda mutación audita desde el inicio. La consulta de historial
(`GET /cases/{id}/history`) también se implementó en este incremento, por lo que
US-017 queda cubierta antes de lo planificado. **El backlog de la Evaluación 1 debe
actualizarse.**

---

## D-08 · El modo WAL casi produce una evidencia falsa de cifrado

**Lo previsto.** T-SEC-02: abrir el archivo de base de datos y comprobar que el
texto de la nota no aparece.

**Lo que apareció.** La primera versión de la evidencia leía únicamente `dh01.db` y
reportaba "frase no encontrada" con un archivo de **4096 bytes**: con `journal_mode=WAL`
las escrituras recientes viven en el archivo `-wal`, no en el principal. La prueba
habría pasado incluso sin cifrado alguno.

**Lo que se hizo.** Tanto la prueba como el script de evidencia fuerzan ahora
`PRAGMA wal_checkpoint(TRUNCATE)` y después barren los tres archivos (`.db`, `-wal`
y `-shm`). El archivo resultante pesa unos 200 KB y la búsqueda es significativa.

**Lectura.** Una prueba que pasa no es lo mismo que una prueba que demuestra algo.
Esta se quedó a un paso de ser decorativa.

---

## D-09 · La vista del caso no entrega notas a nadie

**Lo previsto.** La sección 10 decía que `GET /cases/{id}` "nunca incluye notas
privadas".

**Lo que apareció.** La tentación natural al implementar es incluir las notas en la
respuesta cuando quien consulta es el asesor asignado, para ahorrar una petición.
Eso crearía exactamente el riesgo que ADR-002 quiere eliminar: una sola condición
olvidada en una rama expondría el contenido.

**Lo que se hizo.** `GET /cases/{id}` no toca el repositorio de notas para ningún
actor, sin excepciones. Quien tiene derecho a leerlas usa `GET /cases/{id}/notes`,
que vuelve a autorizar por su cuenta. La consola web hace dos peticiones y muestra
el aviso de acceso denegado si la segunda devuelve `403`.

**Evidencia.** `tests/integration/test_flujo_vertical.py::test_la_vista_del_estudiante_muestra_la_recomendacion_y_nunca_la_nota`.

---

## D-10 · Lo que sigue abierto

Estas preguntas estaban abiertas en la Evaluación 2 y lo siguen estando. El código
tomó una posición para poder avanzar, y esa posición está marcada como propuesta
tanto aquí como en el código.

| Pendiente | Posición tomada en el código | Riesgo |
|---|---|---|
| **CL-005** · hasta cuándo puede cancelar el estudiante | Se permite cancelar en `SUBMITTED`, `TRIAGE` y `ASSIGNED`; no después | R-012 |
| **Reapertura** `RESOLVED → IN_PROGRESS` | Implementada y marcada con `proposed=True` en la tabla de transiciones | R-012 |
| **ASM-03** · cifrado en la aplicación en vez de en la base | Implementado como AES-256-GCM en C-API; pendiente de confirmar con Servicios de TI | R-008 |
| **Visibilidad al reasignar** (D-04) | `PREVIOUS_ADVISOR` conserva el caso y pierde las notas | R-011 |

La tabla de transiciones expone la marca `proposed`, de modo que una transición
propuesta se distingue de una acordada leyendo el código, no solo la documentación.


---

## D-11 · El coordinador de programa quedó incompleto y con lectura demasiado amplia

Esta entrada tiene dos partes. La primera es un recorte de alcance consciente; la
segunda es un **defecto**: el código concede más de lo que el requisito pide. Se
dejan documentadas y sin corregir en este incremento, por decisión del equipo.

### Lo previsto

La Visión y Alcance describe así a este interesado:

> **Coordinadores de programa:** Coordinadores que remiten estudiantes y proporcionan
> contexto académico.
> *Prioridades del sistema: Remitir estudiantes, monitorear su situación dentro de
> los programas y proporcionar contexto.*

El Stakeholder Register lo refuerza, como *Usuario de Gobernanza / Soporte*:

> Poder derivar o referir estudiantes que soliciten asesoría a asesores
> especializados de forma integrada [...] y monitorear el progreso general de los
> estudiantes **de su programa**.

El diagrama de casos de uso de la Evaluación 2 le dibuja explícitamente la acción
**"Remitir estudiante"**.

### Lo que existe

El rol está definido, resuelto por el proveedor de identidad y cubierto por la
matriz de autorización, pero solo con **dos** operaciones: listar y leer casos.

| Rol | Operaciones concedidas |
|---|---|
| Asesor académico | 10 |
| Coordinador de asesoría | 10 |
| Estudiante | 6 |
| Servicios de TI | 4 |
| **Coordinador de programa** | **2** |

### Parte A · La remisión no está implementada (recorte de alcance)

`CASE_REFER` está concedida a `ADVISOR` (con relación `ASSIGNED_ADVISOR`) y a
`ADVISING_COORDINATOR`. **No al coordinador de programa.** US-008 funciona, pero no
para el actor que la Visión señala como su origen natural.

No se implementó porque el vertical slice de la sección 12 no la incluía y el
incremento se mantuvo dentro de ese alcance. Es una omisión declarada, no un
descuido: la remisión como capacidad existe y está probada; lo que falta es
habilitarla para este rol y decidir si exige que el estudiante pertenezca a su
programa.

### Parte B · Lee todos los casos, no solo los de su programa (defecto)

En la matriz de autorización, `CASE_READ` y `CASE_LIST` para
`PROGRAM_COORDINATOR` **no exigen ninguna relación con el caso**:

```python
Operation.CASE_READ: frozenset({_S, _A, _PC, _AC, _IT}),
# _RELATION_MATRIX no tiene entrada para (CASE_READ, PROGRAM_COORDINATOR)
#  -> is_allowed devuelve True sin mirar la relación
```

En consecuencia, Marcela Herrera (coordinadora de PROG-SIS) puede abrir el caso de
un estudiante de PROG-IND. El requisito dice "de su programa".

El dato necesario para filtrar **ya existe**: `Principal.program_id` se resuelve
desde `user_account` en cada petición, y `student_profile_cache.program_id` guarda
el programa del estudiante. Simplemente no se usan para esto.

**Por qué es un defecto y no un recorte.** Un recorte deja algo sin hacer. Esto
concede un permiso que el requisito no concede, y va en contra del driver AD-01, que
pide que el acceso dependa del rol **y de la relación**. Para este rol la relación
se está ignorando.

**Qué sí sigue protegido.** El permiso amplio es solo de lectura del caso:

- Las **notas privadas siguen vedadas**: `(NOTE_READ, PROGRAM_COORDINATOR)` no está
  en la matriz, y T-SEC-01 lo verifica como control negativo explícito.
- No puede escribir nada: ni notas, ni recomendaciones, ni transiciones, ni
  asignaciones.
- No accede al historial de auditoría ni a los reportes.

Es decir, el alcance del defecto es **visibilidad de casos fuera de su programa**,
no exposición de información confidencial.

### Decisión

Se documenta y no se corrige en este incremento. Queda como trabajo derivado con
responsable asignado y como riesgo abierto **R-014**. La corrección es acotada —
una entrada en `_RELATION_MATRIX`, un filtro en
`SqlCaseRepository.list_for_actor` y la resolución de una relación nueva en
`application/context.py`— pero cambia el comportamiento observable del sistema y se
prefirió no introducirla después de congelar la evidencia.

Hay una prueba que fija el comportamiento actual y lo rotula como limitación
conocida, de modo que el día que se corrija la prueba falle y obligue a actualizar
esta entrada en lugar de que el cambio pase inadvertido.

**Dónde mirar.** `application/authz/policy.py`;
`infrastructure/db/repositories.py::SqlCaseRepository.list_for_actor`;
`tests/security/test_matriz_acceso.py::test_limitacion_conocida_el_coordinador_de_programa_ve_casos_de_otros_programas`.
