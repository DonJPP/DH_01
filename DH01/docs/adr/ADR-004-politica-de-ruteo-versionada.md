# ADR-004 · Política de ruteo y derivación configurable y versionada

| Campo | Valor |
|---|---|
| Estado | **Aceptada** |
| Fecha de la decisión | Evaluación 2 |
| Fecha de esta revisión | 2026-11-09 |
| Responsable | Arquitecto del equipo |
| Driver | AD-04 políticas cambiantes (R-001 y restricción del RFP) |

## Contexto

Las reglas de asignación por programa, tema y unidad pueden cambiar durante el
semestre. El cliente pide explícitamente que el diseño admita cambios de política.

## Decisión

Un evaluador por estrategias lee reglas validadas desde datos versionados. El caso
guarda la versión de política con la que se enrutó. El vocabulario de las reglas es
pequeño a propósito (programa, tema, disponibilidad): no se aceptan scripts.

## Cómo se materializó

- `domain/assignment/routing.py`: `RoutingRule`, `RoutingPolicy` y dos estrategias
  intercambiables, `ProgramThenTopicStrategy` y `ManualOnlyStrategy`.
- `infrastructure/db/models.py`: la tabla `routing_policy` guarda
  `validated_rules`, `content_hash`, `strategy` y la marca `is_current`.
- `application/assignment/service.py`: al asignar, si el caso aún no tiene versión
  de política, se le fija la vigente.
- `GET /cases/{id}/routing-suggestion` expone la sugerencia sin aplicarla: la
  decisión sigue siendo del coordinador.

La estrategia gana especificidad: una regla que coincide en programa **y** tema pesa
más que una con comodín. Y nunca sugiere un asesor no disponible, de modo que RN-03
también aplica al ruteo automático y no solo a la asignación manual.

## Lo que cambió respecto del diseño

Nada sustancial. La única precisión es que la estrategia también se guarda en la
fila de política, de modo que pasar de ruteo automático a manual es un cambio de
dato y no de código.

## Consecuencias observadas

**A favor.** Cambiar a qué asesor va un programa es editar una fila. Los casos
antiguos conservan la versión con la que se enrutaron, así que la política anterior
sigue explicando lo que ya pasó.

**En contra.** "Configurable" no promete editor gráfico ni recarga en caliente: hoy
la política se cambia en la base. Un flujo muy distinto del previsto exigiría
ampliar el vocabulario, y eso sí es un cambio de código.

## Verificación

| Prueba | Qué demuestra | Resultado |
|---|---|---|
| T-POL-01 | Cambiar la regla cambia el destino sin tocar el evaluador; la estrategia manual lo desactiva; nunca se sugiere un asesor ausente | **Aprobada** |
| Integración | El caso conserva `policy_version` tras la asignación | **Aprobada** |

## Cuándo reconsiderar

Si los flujos requieren compensaciones complejas o si la universidad adopta un
gobierno institucional de procesos.
