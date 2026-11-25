# Registro de decisiones de arquitectura

**DH-01 · Estado a la Evaluación 3**

Los seis primeros ADR vienen de la Evaluación 2, donde estaban en estado
*propuesto*. Tras construir el incremento, cada uno pasó a *aceptada* o a
*aceptada con modificación*; ninguno fue reemplazado. ADR-007 es nuevo: recoge
una decisión que no existía en el diseño y que apareció al implementar.

| ID | Decisión | Estado | Verificada por |
|---|---|---|---|
| [ADR-001](ADR-001-monolito-modular.md) | Monolito modular con worker y base relacional | Aceptada, refinada | T-ARCH-01, T-AUD-01, T-CON-01 |
| [ADR-002](ADR-002-notas-separadas-y-cifradas.md) | Nota y recomendación separadas; cifrado en la aplicación | Aceptada (modifica ASM-03) | T-SEC-01, T-SEC-02 |
| [ADR-003](ADR-003-autorizacion-en-servidor.md) | Autorización en servidor por rol y relación con el caso | Aceptada, alcance acotado | T-SEC-01, T-SEC-03 |
| [ADR-004](ADR-004-politica-de-ruteo-versionada.md) | Política de ruteo configurable y versionada | Aceptada | T-POL-01 |
| [ADR-005](ADR-005-bandeja-interna-y-outbox.md) | Bandeja interna y outbox transaccional para el correo | Aceptada | T-INT-02 |
| [ADR-006](ADR-006-adaptador-sis-con-cache.md) | Adaptador del SIS con caché local | Aceptada | T-INT-01, T-CONTRACT-01 |
| [ADR-007](ADR-007-concurrencia-con-version-de-caso.md) | Control de concurrencia con versión de caso en el contrato HTTP | **Nueva** | T-CON-01 |

Los cambios respecto de lo que decía la Evaluación 2 están explicados en
[../divergencias.md](../divergencias.md).
