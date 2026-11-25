# Artefactos de la Evaluación 1, actualizados

**DH-01 · Versión 2 · 2026-11-09**

La evaluación advierte que no se debe entregar documentación antigua como si
describiera el estado actual del proyecto. Estos tres archivos son los artefactos
de la Evaluación 1 puestos al día con lo que se aprendió al construir el
incremento.

**Los originales no se modificaron.** Se conservan tal como se entregaron, para
que la comparación sea posible. Estos son copias con sufijo `_v2`.

| Archivo | Qué contiene |
|---|---|
| `DS2_Evaluacion1_Product_Vision_and_Scope_v2.docx` | Visión y alcance |
| `DS2_Evaluacion1_Requriments_ArtifactsProjectLogs_v2.xlsx` | Requisitos, backlog, riesgos y criterios de éxito |
| `DS_Evaluacion1_ArtifactDiscussions_Project2_v2.xlsx` | Stakeholders, clarificaciones y supuestos |

---

## Visión y Alcance · `_v2.docx`

| Cambio | Detalle |
|---|---|
| **Roles explícitos** | Se añade una nota en Stakeholders: los cinco grupos son también los cinco roles del sistema. Se explica que el «administrador del sistema» de US-007 y US-017 no correspondía a ningún interesado y que sus responsabilidades se repartieron entre el coordinador de asesoría y Servicios de TI |
| **Ciclo de vida corregido** | La línea de alcance decía «Borrador, Enviado, Asignado, En revisión, Resuelto». Se reemplaza por los diez estados que el cliente aprobó en CL-002 y que el sistema implementa |
| **Autenticación** | Se pasa de cuatro roles a cinco y se declara que no incluye inicio de sesión ni gestión de sesiones |
| **Sección nueva** | *Estado del alcance tras la Evaluación 3*: tabla con los doce elementos declarados dentro del alcance, cada uno etiquetado como Implementado, Simulado, Parcial o Pendiente, y la lista de las seis preguntas abiertas con el cliente |

---

## Requisitos y bitácoras · `_v2.xlsx`

### Requerimientos Funcionales

- **US-007** deja de decir «Como administrador del sistema» y pasa a «Como
  coordinador de asesoría».
- **US-017** pasa a «Como responsable de Servicios de TI».
- **Columna nueva: *Estado en la Evaluación 3***, con el estado real de cada una de
  las diecinueve historias. Tres quedan como Parcial (US-011 seguimiento, US-015
  paneles y la remisión de US-008 para el coordinador de programa) y tres como
  Simulado (US-013 correo, US-018 SIS, US-019 identidad).

### Backlog del Producto

- Pasa de **9 a 19 historias**: el backlog original solo recogía la mitad.
- **Columna nueva: *Estado (Evaluación 3)***.
- Se corrigen los sprints según lo que realmente exigió el incremento. El cambio
  más relevante es **US-017 (auditoría), que estaba en el Sprint 3 y se adelantó al
  Sprint 1**: la auditoría tiene que escribirse en la misma transacción desde la
  primera mutación, o después no se puede añadir sin reescribir los servicios.
  También se adelantaron US-006 y US-010, que el vertical slice necesitaba.

### Registro de Riesgos

- Los siete riesgos originales reciben **estado y observación**: R-001, R-002 y
  R-005 quedan mitigados o cerrados con la prueba que lo demuestra; R-004 contenido
  por CL-007; el resto sigue abierto.
- **Siete riesgos nuevos**, R-008 a R-014, surgidos al implementar: gestión de la
  llave de cifrado, alteración de la auditoría por un administrador de base de
  datos, punto único de falla, regla de reasignación sin validar, cuestiones de
  alcance sin cerrar, erosión de los límites entre módulos, y el alcance incompleto
  del coordinador de programa.

### Criterios de éxito

- **Columna nueva: *Estado de verificación***. Seis criterios quedan verificados
  con la prueba que lo respalda, SC-07 parcial y SC-08 pendiente de la aceptación
  del cliente.

---

## Stakeholders, clarificaciones y supuestos · `_v2.xlsx`

### Stakeholder Register

- **Columna nueva: *Cobertura en el incremento***, que dice para cada interesado
  qué puede hacer hoy. Dos quedan cubiertos parcialmente: el coordinador de
  programa y Servicios de TI.

### Bitácora de Clarificaciones

- **CL-005** sigue abierta, pero su entendimiento se actualiza: ahora dice «SIN
  RESPUESTA DEL CLIENTE» y describe la posición provisional que tomó el código.
- **Cinco preguntas nuevas**, todas abiertas, que salieron de construir el sistema:

| ID | Pregunta |
|---|---|
| CL-008 | ¿Puede reabrirse un caso resuelto, y quién? |
| CL-009 | Al reasignar, ¿qué conserva el asesor saliente? |
| CL-010 | ¿Qué puede hacer el coordinador de programa, y puede remitir? |
| CL-011 | ¿La cita de seguimiento debe confirmarse y cerrarse? |
| CL-012 | ¿Acepta TI el cifrado en la aplicación en vez de en la base? |

### Assumption Log

- **ASM-01** y **ASM-02** pasan a *Validado* contra los adaptadores simulados.
- **ASM-03** se marca **Modificado**: el cifrado ocurre en la aplicación y no a
  nivel de registro de base de datos. Se describe cómo se verificó.
- **ASM-04** se marca **Reinterpretado**: «tiempo real» significa visible en la
  siguiente consulta; hay bandeja interna, no notificación push.
- **Tres supuestos nuevos**: ASM-05 (no se requiere buscar texto dentro de las
  notas), ASM-06 (DH-01 es el único origen de asignaciones) y ASM-07 (SQLite es
  aceptable para la demostración).

---

## Trazabilidad con el resto del paquete

Cada cambio de estos archivos tiene su justificación técnica en el paquete:

| Artefacto actualizado | Dónde se justifica |
|---|---|
| ASM-03 modificado, CL-012 | `../adr/ADR-002-notas-separadas-y-cifradas.md`, divergencia D-02 |
| ASM-04 reinterpretado | `../adr/ADR-005-bandeja-interna-y-outbox.md` |
| US-017 adelantada al Sprint 1 | Divergencia **D-07** |
| CL-009, R-011 | Divergencia **D-04** |
| CL-010, R-014 | Divergencia **D-11** |
| CL-011 | Discusión del alcance de US-011 bajo CL-007 |
| ASM-07, prueba de concurrencia | Divergencia **D-02** |
| Roles y «administrador del sistema» | Decisión 8 de la sección 2 del documento de arquitectura v1 |
