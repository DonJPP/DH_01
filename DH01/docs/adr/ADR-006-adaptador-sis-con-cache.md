# ADR-006 · Adaptador del SIS con caché local

| Campo | Valor |
|---|---|
| Estado | **Aceptada** |
| Fecha de la decisión | Evaluación 2 |
| Fecha de esta revisión | 2026-11-09 |
| Responsable | Arquitecto del equipo |
| Driver | AD-05 dependencias externas simuladas |

## Contexto

El SIS es simulado y de solo lectura (CL-004) y puede fallar (R-002). El contexto
académico ayuda a clasificar y asignar, pero no debe bloquear la atención del
estudiante.

## Decisión

Un puerto del SIS con un adaptador que valida esquema e identificador y rechaza
revisiones más antiguas que la guardada. Un caché de perfiles en la base con su
propia fecha de obtención. Refresco programado en el worker. Si el SIS no responde,
el perfil guardado se marca como desactualizado pero no se borra.

## Cómo se materializó

- `infrastructure/sis/mock_client.py`: valida los campos del contrato, que el
  identificador devuelto coincida con el solicitado y que `sourceRevision` sea
  entero. El interruptor `available` permite inyectar la caída sin tocar código.
- `student_profile_cache`: guarda `source_revision`, `fetched_at` y la marca `stale`.
- `worker/outbox_dispatcher.py::refresh_sis_cache`: refresca, marca como
  desactualizado o descarta por revisión antigua.
- La vista del caso entrega el perfil con su fecha y su marca; la consola lo muestra
  con la advertencia correspondiente.

## Lo que cambió respecto del diseño

Nada sustancial.

## Consecuencias observadas

**A favor.** La caída del SIS no bloquea ningún caso, y eso se demuestra escribiendo
una nota con el mock caído. El dato desactualizado se muestra como tal en lugar de
desaparecer.

**En contra.** El caché es una proyección, no la fuente oficial. Un perfil marcado
como desactualizado puede inducir una clasificación equivocada si el coordinador no
repara en la advertencia; esa es una limitación de interfaz, no de arquitectura.

## Verificación

| Prueba | Qué demuestra | Resultado |
|---|---|---|
| T-INT-01 | Con el SIS caído el perfil queda marcado, el caso sigue operable y al restablecerse el caché se actualiza | **Aprobada** |
| T-CONTRACT-01 | Se rechazan respuestas sin campos, con identificador distinto o con tipo inválido; una revisión más antigua se descarta sin tocar el caché | **Aprobada** |

## Cuándo reconsiderar

Cuando exista un SIS real con garantías de frescura distintas o con notificación de
cambios.
