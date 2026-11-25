# ADR-003 · Autorización en el servidor por rol y relación con el caso

| Campo | Valor |
|---|---|
| Estado | **Aceptada** · alcance acotado: no incluye gestión de sesiones |
| Fecha de la decisión | Evaluación 2 |
| Fecha de esta revisión | 2026-11-09 |
| Responsable | Arquitecto del equipo |
| Driver | AD-01 confidencialidad por rol y relación con el caso |

## Contexto

El RFP exige que el acceso dependa del rol **y** de la relación con el caso. Un
asesor puede leer las notas de un caso solo mientras sea el asignado. Un botón
oculto no es una frontera de seguridad.

## Decisión

Un único módulo de autorización decide toda operación protegida, a partir de tres
datos: rol del actor, relación con el caso y estado del caso. Deniega por defecto.
El navegador nunca decide.

## Cómo se materializó

`application/authz/policy.py` contiene dos tablas y una función:

- `_ROLE_MATRIX`: qué roles pueden intentar cada operación.
- `_RELATION_MATRIX`: qué operaciones exigen además una relación concreta.
- `authorize()`: el único punto de decisión; levanta `AccessDenied` sin revelar datos.

`application/context.py` resuelve la relación consultando la asignación activa, pero
no decide: solo aporta el dato.

La regla de CL-003 se lee directamente en la tabla:

```python
(Operation.NOTE_READ, Role.ADVISOR): frozenset({CaseRelation.ASSIGNED_ADVISOR}),
```

## Lo que cambió respecto del diseño

- **Nueva relación (D-04).** Se añadió `PREVIOUS_ADVISOR`. El asesor saliente
  conserva la lectura del caso y de las recomendaciones, y pierde las notas. Sigue
  siendo una propuesta del equipo (R-011).
- **Alcance acotado (D-06).** No hay inicio de sesión. El cliente declara un sujeto
  sintético en `X-DH01-Subject` y el servidor lee de la base el rol y el programa.
  **El rol que envíe el cliente se ignora.** No hay cookies, CSRF ni expiración de
  sesión: eso queda fuera del incremento y se declara como limitación.

## Consecuencias observadas

**A favor.** Las reglas son legibles como una tabla y se prueban sin levantar el
servidor, lo que permitió cubrir la matriz completa barata y rápidamente. Cuando
alguien pregunta "¿quién puede leer una nota?", la respuesta es un archivo.

**En contra.** Hay que mantener la asignación activa como fuente de verdad del
acceso. Una identidad simulada solo prueba el contrato simulado: lo que se demuestra
es que la decisión se toma en el servidor con los datos correctos, no que la
federación con la identidad institucional real vaya a funcionar.

## Verificación

| Prueba | Qué demuestra | Resultado |
|---|---|---|
| T-SEC-01 | Matriz de siete actores sobre la lectura de notas, con controles positivos y negativos | **Aprobada** |
| T-SEC-03 | Declarar otro rol, otro dueño u otro estado en el cuerpo no cambia nada | **Aprobada** |
| Unitarias | La matriz de autorización evaluada sin levantar la aplicación | **Aprobadas** |

## Cuándo reconsiderar

Cuando se federe la identidad institucional real, o cuando los permisos pasen a
gestionarse en un servicio central fuera de DH-01.
