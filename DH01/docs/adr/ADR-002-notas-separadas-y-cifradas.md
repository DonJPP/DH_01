# ADR-002 · Nota y recomendación como entidades separadas; cifrado en la aplicación

| Campo | Valor |
|---|---|
| Estado | **Aceptada** · modifica ASM-03, pendiente de confirmar con Servicios de TI |
| Fecha de la decisión | Evaluación 2 |
| Fecha de esta revisión | 2026-11-09 |
| Responsable | Arquitecto del equipo · Líder de Calidad |
| Driver | AD-01 confidencialidad por rol y relación con el caso |

## Contexto

La nota privada del asesor es el dato más sensible del sistema (CL-003). La
recomendación debe ser visible para el estudiante (US-010). Resolver esa diferencia
con un campo de visibilidad en una misma tabla significa que un filtro olvidado en
cualquier consulta expone el contenido.

## Decisión

Dos entidades y dos tablas. El estudiante solo consulta recomendaciones; en su ruta
de lectura no existe ningún camino hacia la tabla de notas. La nota se cifra con
AES-256-GCM **en la aplicación** antes de persistir; la base solo recibe el texto
cifrado y el `key_id`. La llave se inyecta como secreto. Auditoría, registros y
notificaciones guardan metadatos, nunca el texto.

## Cómo se materializó

- `domain/notes/entities.py`: `AdvisorNote` y `Recommendation`, sin campo de visibilidad.
- `infrastructure/db/models.py`: `advisor_note.ciphertext` es `LargeBinary`; **no
  existe ninguna columna con el texto en claro**. `recommendation.content` es texto.
- `infrastructure/crypto/aes_gcm.py`: el formato persistido es `nonce || ciphertext`.
  Si no hay llave configurada se instala `UnavailableCipher`, que rechaza toda
  operación en lugar de degradar a texto plano.
- `application/notes/service.py`: autoriza, cifra, guarda y audita en ese orden.
- **D-09.** `GET /cases/{id}` no consulta el repositorio de notas para ningún actor,
  ni siquiera para el asesor asignado.

## Lo que cambió respecto del diseño

- **Confirmado.** ASM-03 decía "cifrado a nivel de registro de base de datos". Se
  implementó en la aplicación, como anticipaba el ADR. El supuesto queda modificado
  y **pendiente de confirmar con Servicios de TI** (R-008 abierto).
- **Corrección en la validación (D-08).** La primera versión de la evidencia leía
  solo el archivo `.db` y, con el modo WAL activo, habría pasado aunque el cifrado
  no existiera. Ahora se fuerza un checkpoint y se barren los tres archivos.

## Consecuencias observadas

**A favor.** La evidencia es directa: se abre el archivo con `sqlite3` y el texto no
está. La separación de entidades hace que una fuga por la ruta del estudiante exija
un error mucho más grosero que olvidar un `WHERE`.

**En contra.** No se puede buscar texto dentro de las notas (ASM-05, por validar con
los asesores). La gestión de la llave queda a cargo del operador: perderla significa
notas ilegibles (R-008). El `key_id` permite rotación, pero el procedimiento de
rotación no está implementado.

## Verificación

| Prueba | Qué demuestra | Resultado |
|---|---|---|
| T-SEC-01 | Siete actores: cinco denegados, dos permitidos | **Aprobada** |
| T-SEC-02 | La frase centinela no aparece en `.db`, `-wal` ni `-shm`; sí la recupera el asesor asignado; sin llave se responde 503 y el resto opera | **Aprobada** |
| Integración | La vista del estudiante no contiene ningún campo de la nota | **Aprobada** |

Evidencia narrada en `evidence/T-SEC-02-cifrado-en-reposo.txt`.

## Cuándo reconsiderar

Si Servicios de TI exige un servicio institucional de gestión de llaves, o si los
asesores necesitan buscar dentro de las notas.
