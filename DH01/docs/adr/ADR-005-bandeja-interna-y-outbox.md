# ADR-005 · Bandeja interna y outbox transaccional para el correo

| Campo | Valor |
|---|---|
| Estado | **Aceptada** |
| Fecha de la decisión | Evaluación 2 |
| Fecha de esta revisión | 2026-11-09 |
| Responsable | Líder técnico |
| Drivers | AD-05 dependencias externas simuladas, AD-02 integridad de la asignación |

## Contexto

Avisar al asesor cuando se le asigna un caso es obligatorio (US-014). El correo al
estudiante es deseable (US-013) y el correo real está fuera de alcance. Llamar a un
servicio externo dentro de la transacción puede perder la asignación o duplicar el
aviso.

## Decisión

La notificación interna se guarda en la base en la misma transacción que la
operación que la origina. El correo se registra como intención en una tabla de
outbox, también en esa transacción. El worker reclama las entregas pendientes, llama
a X-MAIL y registra el resultado con reintentos acotados.

## Cómo se materializó

- `notification` (bandeja), `outbox_event` (intención) y `delivery` (estado por
  destino, con `attempt_count` y `next_attempt_at`).
- `worker/outbox_dispatcher.py`: cinco intentos con espera creciente
  (5 s, 15 s, 60 s, 300 s); al agotarlos la entrega queda en `FAILED_HELD` para que
  Servicios de TI intervenga.
- El evento de correo transporta identificadores y el nuevo estado. **Nunca texto de
  notas ni de recomendaciones**, y eso se prueba.

## Lo que cambió respecto del diseño

- **Defecto corregido (D-05).** El `INSERT` de la entrega podía emitirse antes que
  el del evento, porque no hay `relationship()` declarada entre ambas tablas. Se
  añadió un `flush()` explícito. El diseño era correcto; el orden dentro de la
  transacción no estaba determinado.
- **Interpretación de ASM-04.** "Tiempo real" significa visible en la siguiente
  consulta. Hay bandeja, no hay push ni WebSocket. Es una limitación declarada.

## Consecuencias observadas

**A favor.** El caso se resuelve aunque X-MAIL esté caído, y eso está demostrado.
La bandeja interna no depende del proveedor externo en absoluto.

**En contra.** El correo es eventualmente consistente y puede repetirse: no hay
garantía de "exactamente una vez". Si el worker cae después de enviar y antes de
marcar, el destino recibe el aviso dos veces. La `UniqueConstraint(event_id,
destination)` evita entregas duplicadas en la tabla, no en el destino.

## Verificación

| Prueba | Qué demuestra | Resultado |
|---|---|---|
| T-INT-02 | Con X-MAIL caído el caso se resuelve igual, la bandeja interna funciona y la entrega queda en reintento; al volver el proveedor se recupera; agotados los intentos queda retenida | **Aprobada** |
| Integración | El evento del outbox no contiene texto de notas | **Aprobada** |

## Cuándo reconsiderar

Cuando el volumen o una integración real con el correo institucional justifiquen un
broker de mensajes.
