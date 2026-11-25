# Plan de pruebas y resultados

**DH-01 · Evaluación 3** · Última ejecución: **2026-11-09 (UTC)**

En la Evaluación 2 las dieciséis pruebas figuraban como `NOT EXECUTED`. Esta tabla
registra cuáles se ejecutaron, con qué resultado, y cuáles siguen sin ejecutarse.
Una prueba especificada no es una prueba aprobada, y una prueba no ejecutada se
declara como tal.

## Cómo reproducir

```bash
./scripts/pruebas.sh          # suite completa, guarda la salida fechada en evidence/
PYTHONPATH=src python3 -m pytest tests -v
PYTHONPATH=src python3 -m pytest tests/security -v        # solo seguridad
```

**Entorno de la ejecución registrada:** Python 3.13.18 · Linux x86-64 ·
dependencias en `requirements-lock.txt` · base de datos SQLite en archivo
temporal, una por prueba.

## Resultado global

```
233 passed in 5.46s
```

Salida completa en [`../evidence/resultado-pruebas.txt`](../evidence/resultado-pruebas.txt).

## Estado por prueba del plan original

| ID | Qué prueba | Archivo | Estado | Resultado |
|---|---|---|---|---|
| **T-FUN-01** | Flujo del vertical slice de extremo a extremo | `tests/integration/test_flujo_vertical.py` | Ejecutada | **Aprobada** |
| **T-LIFE-01** | Matriz acción × estado; transiciones no definidas | `tests/unit/test_maquina_estados.py`, `tests/integration/test_flujo_vertical.py` | Ejecutada | **Aprobada** (144 combinaciones) |
| **T-CON-01** | Asignación concurrente | `tests/integration/test_asignacion.py` + `scripts/evidencia_concurrencia.py` | Ejecutada | **Aprobada** (10/10 carreras) |
| **T-ASG-01** | Asesor no disponible | `tests/integration/test_asignacion.py` | Ejecutada | **Aprobada** |
| **T-SEC-01** | Matriz de acceso a notas | `tests/security/test_matriz_acceso.py` | Ejecutada | **Aprobada** (5 negativos, 2 positivos) |
| **T-SEC-02** | Cifrado en reposo | `tests/security/test_cifrado_en_reposo.py` + `scripts/evidencia_cifrado.py` | Ejecutada | **Aprobada** |
| **T-SEC-03** | Peticiones forjadas | `tests/security/test_peticiones_forjadas.py` | Ejecutada | **Aprobada** |
| **T-AUD-01** | Auditoría atómica y completa | `tests/integration/test_auditoria.py` | Ejecutada | **Aprobada** |
| **T-INT-01** | SIS caído y recuperación | `tests/integration/test_integraciones_simuladas.py` | Ejecutada | **Aprobada** |
| **T-INT-02** | Correo caído, worker y reintentos | `tests/integration/test_integraciones_simuladas.py` | Ejecutada | **Aprobada** |
| **T-CONTRACT-01** | Contrato del SIS simulado | `tests/integration/test_integraciones_simuladas.py` | Ejecutada | **Aprobada** |
| **T-POL-01** | Política de ruteo versionada | `tests/unit/test_politica_ruteo.py` | Ejecutada | **Aprobada** |
| **T-ARCH-01** | Reglas de dependencia entre capas | `tests/unit/test_arquitectura.py` | Ejecutada | **Aprobada** |
| **T-FUN-03** | Informes operativos | `tests/security/test_matriz_acceso.py` (acceso) | **Parcial** | Se prueba la autorización de los reportes, no la exactitud de los valores con un conjunto de datos amplio |
| **T-PERF-01** | Rendimiento con la carga de QS-07 | — | **NO EJECUTADA** | No se midió. No se afirma ningún valor de p95 |
| **T-UX-01** | Interpretación del estado por el estudiante | — | **NO EJECUTADA** | Requiere cinco participantes; no se realizó el estudio |

## Pruebas añadidas en este incremento

No estaban en el plan de la Evaluación 2 y aparecieron al construir.

| Prueba | Por qué se añadió |
|---|---|
| Asesor saliente pierde las notas al remitir | Divergencia D-04: la regla necesitaba precisión y verificación |
| La auditoría se revierte junto con la mutación | Divergencia D-03: se fuerza un fallo antes del `COMMIT` |
| El `AuditPort` no expone `update` ni `delete` | RN-08 como propiedad del código, no solo de la base |
| Los paquetes de V-COMP existen en disco | Mantiene la vista y la estructura sincronizadas |
| Sin llave de cifrado solo fallan las notas | Sección 9 del documento de arquitectura |
| El evento del outbox no transporta texto de notas | Cierra una vía de fuga que la matriz de acceso no cubre |
| El `correlation_id` llega hasta el historial | Necesario para QS-06 |
| **Tres pruebas que fijan la limitación del coordinador de programa** | Divergencia D-11: documentan el comportamiento actual, no el deseado. Fallarán cuando se corrija, obligando a actualizar la documentación |

## Distribución

| Nivel | Archivos | Casos |
|---|---|---|
| Unidad (sin base de datos ni servidor) | 4 | 198 |
| Integración (base real, API completa) | 4 | 24 |
| Seguridad (API directa, inspección de disco) | 3 | 27 |

El número de casos unitarios es alto porque T-LIFE-01 y T-ARCH-01 están
parametrizadas: la primera recorre la matriz completa de doce acciones por diez
estados, y la segunda revisa archivo por archivo.

## Evidencia narrada

Además de la salida de pytest, tres guiones producen evidencia legible:

| Archivo | Contenido |
|---|---|
| `evidence/T-FUN-01-transcripcion-del-flujo.txt` | El slice completo, petición por petición, con actor, ruta, código y cuerpo |
| `evidence/T-SEC-02-cifrado-en-reposo.txt` | Lectura del `.db` con `sqlite3`, búsqueda de la frase centinela, controles positivo y negativo |
| `evidence/T-CON-01-asignacion-concurrente.txt` | Diez carreras con dos hilos sincronizados por barrera |

Los archivos `evidence/demo-*.db` se incluyen para que cualquiera pueda verificar el
cifrado sin ejecutar nada:

```bash
sqlite3 evidence/demo-cifrado.db "SELECT note_id, key_id, hex(substr(ciphertext,1,24)) FROM advisor_note;"
strings evidence/demo-cifrado.db | grep -i centinela     # no devuelve nada
```

## Defectos encontrados y corregidos durante la validación

| Defecto | Cómo apareció | Corrección |
|---|---|---|
| El `INSERT` de `delivery` podía preceder al de `outbox_event` | Primer envío de caso: `FOREIGN KEY constraint failed` | `flush()` explícito entre ambos (D-05) |
| La evidencia de cifrado leía solo el `.db` con modo WAL activo | El archivo pesaba 4096 bytes: los datos estaban en el `-wal` | Checkpoint y barrido de los tres archivos (D-08) |
| El ayudante de pruebas descartaba las cabeceras explícitas | `TypeError` al forjar un `If-Match` inválido | Fusión de cabeceras en `tests/conftest.py` |

Ninguno de los tres llegó a la versión entregada.


## Defecto conocido no corregido

| Defecto | Alcance | Estado |
|---|---|---|
| El coordinador de programa lee casos fuera de su programa, y su remisión (US-008) no está habilitada | Visibilidad de casos. **No** alcanza a las notas privadas, al historial, a los reportes ni a ninguna escritura | **Abierto.** Divergencia D-11, riesgo R-014. Documentado por decisión del equipo; la corrección queda como trabajo derivado |

Las tres pruebas al final de `tests/security/test_matriz_acceso.py` fijan ese
comportamiento y lo rotulan como limitación conocida, con el mensaje de fallo
apuntando a qué actualizar cuando se corrija.
