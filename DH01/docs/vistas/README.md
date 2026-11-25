# Estado de las vistas de arquitectura

**DH-01 · Evaluación 3**

La evaluación advierte que no se deben entregar diagramas antiguos como si
describieran el software actual. Esta tabla dice, para cada vista, si sigue siendo
válida, qué cambió y dónde está la diferencia.

| Vista | Archivo | Estado | Qué cambió respecto de la Evaluación 2 |
|---|---|---|---|
| **V-CTX** Contexto | `V-CTX.png` | **Vigente sin cambios** | Los cinco interesados y los tres externos simulados siguen siendo los mismos |
| **V-CONT** Contenedores | `V-CONT.png` | **Vigente con una nota** | C-WEB existe como consola mínima servida por C-API, no como aplicación desplegada aparte. C-DB es SQLite en archivo (D-02) |
| **V-COMP** Componentes | `V-COMP.png` | **Reemplazada** | Sustituida por V-COMP-IMPL, que muestra los paquetes reales. Se conserva por referencia histórica |
| **V-COMP-IMPL** Componentes implementados | `V-COMP-IMPL.png` | **Nueva** | Cada caja es un paquete de `src/dh01/`, con la ruta del archivo. Incluye la regla de dependencias que verifica T-ARCH-01 |
| **V-SEQ-NOTA** Secuencia | `V-SEQ-NOTA.png`, `.svg` | **Nueva** | La Evaluación 2 no tenía diagrama de secuencia. Muestra el caso de uso implementado con sus cuatro rutas de error |
| **V-PROC** Proceso (BPMN) | `V-PROC.png` | **Vigente parcialmente** | El flujo es el implementado. Las tareas de Reportes y el envío de correo real están en la vista pero el correo es simulado |
| **V-STATE** Ciclo de vida | `V-STATE.png` | **Vigente** | Los diez estados y sus transiciones están implementados tal cual. La reapertura sigue marcada como propuesta, y ahora también en el código (`proposed=True`) |
| **V-DATA** Modelo de datos | `V-DATA.png` | **Vigente con añadidos** | Las entidades son las implementadas. En el código se añadieron: `routing_policy.strategy` e `is_current`, `student_profile_cache.stale`, `notification.summary`, `delivery.last_error` y `outbox_event.schema_version` |
| **V-DEP** Despliegue | `V-DEP.png` | **Objetivo, no actual** | La demostración corre en **un solo proceso** con la consola servida por C-API y SQLite en archivo. La vista describe el despliegue previsto, no el de la demostración |

## Cómo leer esta carpeta

- Las vistas marcadas **vigentes** describen lo que existe.
- **V-COMP** se conserva para poder comparar el diseño original con
  **V-COMP-IMPL**, que es la que corresponde al código.
- **V-DEP** es la única que describe algo que todavía no existe, y por eso está
  rotulada como objetivo. En la demostración todo corre en un proceso.

Las diferencias concretas están justificadas en [`../divergencias.md`](../divergencias.md).
