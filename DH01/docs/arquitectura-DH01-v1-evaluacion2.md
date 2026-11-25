# DH-01 — Arquitectura y Diseño del Sistema de Gestión de Casos de Asesoría Académica

**Evaluación 2 · Revisión de Arquitectura y Diseño** · Software Design II · Universidad Horizonte

| Campo | Valor |
|---|---|
| Proyecto | DH-01 — Sistema de Gestión de Casos de Asesoría Académica |
| Equipo / versión revisada | [Donald Pimienta Perez, Orlando Palma Meriño y Julian Porto Rangel] |
| Estilo arquitectónico | Monolito modular + worker de segundo plano + una base de datos relacional |
| Estado de la evidencia | Diseño documentado. Toda prueba figura como **NOT EXECUTED** salvo que se indique lo contrario (ver "Estado del paquete") |

**Pregunta central de la evaluación:** ¿podemos justificar cómo debe estructurarse el sistema?
**Cadena que seguimos:** requisitos y restricciones → escenarios de calidad y drivers → alternativas y ADRs → vistas y contratos → plan de validación.

**Contenido**

- **Parte A — Insumos y decisiones:** 1 Propósito y alcance · 2 Decisiones que cierran inconsistencias de la Evaluación 1 · 3 Reglas de negocio · 4 Drivers y tensiones · 5 Escenarios de calidad · 6 Alternativas · 7 ADRs
- **Parte B — Vistas:** V-CTX · V-CONT · Módulos · V-COMP (+ zoom de Notas y Recomendaciones) · V-PROC · V-STATE · V-DATA · V-DEP
- **Parte C — Diseño detallado y validación:** 8 Patrones · 9 Fallos · 10 Interfaces · 11 Trazabilidad · 12 Vertical slice, criterios y DoD · 13 Plan de pruebas · 14 Riesgos y supuestos · 15 Estado del paquete

## Nombres canónicos (idénticos en todas las vistas y textos)

| Código | Elemento |
|---|---|
| DH-01 | Sistema completo |
| C-WEB | Aplicación web (navegador) |
| C-API | Backend API (monolito modular) |
| C-WORKER | Worker: entrega de correos y refresco del caché SIS |
| C-DB | Base de datos relacional (casos, notas cifradas, auditoría, bandeja interna, outbox, caché SIS) |
| X-ID | Identidad institucional (simulada) |
| X-SIS | Sistema de Información Estudiantil (simulado, solo lectura) |
| X-MAIL | Servicio de correo institucional (simulado) |

---

# Parte A — Insumos y decisiones

## 1. Propósito y alcance acordado

**Problema.** La Oficina de Éxito Estudiantil y Asesoría Académica recibe solicitudes por correo, mensajes directos a asesores, remisiones de coordinadores, conversaciones informales y formularios de cada unidad. No existe un proceso único con el que el estudiante sepa quién es responsable de su caso, el coordinador vea los casos retrasados, las notas sensibles estén protegidas y cada asignación o transferencia quede registrada.

**Resultado deseado.** Un ciclo de vida único del caso, una responsabilidad asignada en todo momento, notas sensibles separadas de las recomendaciones visibles al estudiante y un historial auditable. No es "un portal más bonito".

| Capa de alcance | Contenido |
|---|---|
| Diseño del producto (dentro de alcance) | Envío y clasificación de casos; asignación y distribución de carga; seguimiento del estado; notas privadas del asesor; recomendaciones visibles al estudiante; reasignación y remisión; seguimiento (fecha, hora y modalidad); notificaciones; paneles e informes; historial de auditoría; identidad y SIS simulados |
| Prueba de concepto de la Evaluación 2 | El vertical slice de la sección 12: un caso desde el envío hasta la recomendación visible, con un acceso no autorizado denegado y una asignación concurrente |
| Fuera de alcance | Reemplazar el SIS; matrícula; cálculo de situación académica; notas o certificados oficiales; asesoría psicológica o médica; plataforma de calendario; integración productiva; correo o SMS reales; reserva de salas; modelos predictivos |

Restricciones del RFP que condicionan la estructura: solo datos sintéticos, acceso por rol y relación con el caso, independencia de otros proyectos, SIS simulado, poco personal técnico en la universidad (se prefiere mantenibilidad), acceso remoto, factible en un semestre, trazabilidad de cambios de estado y asignaciones, y diseño que admita cambios de política.

Volumen de referencia (preliminar): 12.000 estudiantes, 20 a 30 asesores, 8 a 12 coordinadores de programa, un coordinador de asesoría, y picos en registro, retiros y exámenes.

## 2. Decisiones que cierran inconsistencias de la Evaluación 1

Al preparar el diseño encontramos contradicciones entre nuestros propios entregables. Esta tabla fija la versión única con la que trabajan todas las vistas. La columna "Estado" distingue lo que el cliente ya cerró de lo que es propuesta del equipo.

| # | Tema | Fuentes en conflicto | Decisión de diseño | Estado |
|---|---|---|---|---|
| 1 | Estados del caso | Visión (Borrador → Enviado → Asignado → En revisión → Resuelto) frente a CL-002 | Se adopta CL-002: Draft → Submitted → Triage → Assigned → In Progress → More Info → Resolved → Closed, más Cancelled y Reassigned. "En revisión" de la Visión equivale a In Progress | CL-002 cerrada; equivalencia por confirmar |
| 2 | Reapertura | RFP §9 pide cerrar y reabrir; CL-002 no lo incluye | Transición Resolved → In Progress | **Propuesta**; validar con el coordinador |
| 3 | Cancelación por el estudiante | CL-005 | Permitida antes de In Progress; modificar solo en Draft | **CL-005 sigue abierta** |
| 4 | Citas | Visión (en alcance) frente a CL-007 (solo fecha, hora y modalidad) | Entidad de seguimiento con fecha propuesta, modalidad y estado; sin reserva de calendario | Alineado con CL-007 |
| 5 | Visibilidad de notas | CL-003 frente a US-009 ("asesores autorizados") | Solo el asesor asignado actualmente y el coordinador de asesoría. Nunca el estudiante ni el coordinador de programa. Al reasignar, el asesor saliente pierde acceso y el entrante ve las notas previas | CL-003 cerrada; regla de reasignación **propuesta** |
| 6 | Notificaciones | ASM-04 ("tiempo real"); US-013 (correo); correo real fuera de alcance | Bandeja interna en C-DB más correo vía outbox hacia X-MAIL simulado. "Tiempo real" significa visible en la siguiente consulta, sin push | Propuesta |
| 7 | Cifrado de notas | ASM-03 (AES-256 "a nivel de registro de base de datos") | AES-256-GCM aplicado en C-API antes de persistir; la base solo guarda texto cifrado; la llave se inyecta como secreto | **Modifica ASM-03**; confirmar con TI |
| 8 | Roles | US-007 menciona "administrador del sistema"; la Visión lista cuatro roles simulados | Cinco roles: estudiante, asesor, coordinador de programa, coordinador de asesoría y Servicios de TI. La disponibilidad de asesores la gestiona la coordinación; TI opera integraciones | Propuesta |
| 9 | Auditoría | US-017 está en el Sprint 3; la atomicidad exige auditar cada mutación desde la primera | La escritura de auditoría entra con la primera mutación (Sprint 1); las consultas de historial quedan en el Sprint 3 | Propuesta; ajustar el backlog |

## 3. Reglas de negocio e invariantes

| ID | Regla o invariante |
|---|---|
| RN-01 | Solo el estudiante dueño crea y edita su borrador; una vez enviado no se edita (CL-005). |
| RN-02 | Un caso tiene como máximo **una asignación activa**. |
| RN-03 | No se asigna un caso a un asesor marcado como no disponible (US-007). |
| RN-04 | Solo existen las transiciones definidas en V-STATE; el servidor las valida, no la interfaz. |
| RN-05 | La nota privada solo la leen el asesor asignado actualmente y el coordinador de asesoría (CL-003). |
| RN-06 | La recomendación es visible para el estudiante dueño del caso, el asesor asignado y la coordinación. Es una entidad distinta de la nota. |
| RN-07 | Reasignar o remitir exige una nota de transferencia (US-008). |
| RN-08 | Toda mutación aceptada escribe un evento de auditoría **en la misma transacción**. La aplicación no edita ni borra la auditoría. |
| RN-09 | Una falla de X-MAIL o de X-SIS no deshace una operación ya confirmada. |
| RN-10 | La autorización se verifica en el servidor en cada operación protegida; el rol o el dueño que declare el navegador no se confía. |
| RN-11 | Resolver un caso exige una categoría de resolución (US-012). |
| RN-12 | Solo se usan datos sintéticos de estudiantes. |

## 4. Drivers de arquitectura y tensiones

Un driver es un requisito o restricción que cambia la estructura. No todo lo del backlog lo es.

| Driver | Evidencia | Consecuencia en el diseño |
|---|---|---|
| **AD-01 Confidencialidad por rol y relación con el caso** | US-009, US-010, CL-003, ASM-03, SC-02 | Nota y recomendación en entidades separadas; autorización en servidor con una única política; cifrado de notas; auditoría y notificaciones sin texto de nota |
| **AD-02 Integridad del ciclo de vida y de la asignación** | US-005, US-006, US-007, US-008, CL-002, SC-03 | Máquina de estados validada en servidor; una asignación activa por caso garantizada por la base; control de concurrencia con `row_version` |
| **AD-03 Historial auditable** | US-017, SC-05 | Auditoría escrita en la misma transacción que la mutación; permisos de solo inserción para la aplicación |
| **AD-04 Políticas cambiantes** | R-001; RFP: "el diseño debe admitir cambios de política" | Política de ruteo y derivación como datos versionados y evaluador intercambiable (Strategy) |
| **AD-05 Dependencias externas simuladas** | US-013, US-018, US-019, SC-06, R-002 | Puertos y adaptadores para identidad, SIS y correo; caché local del SIS; entrega de correo asíncrona con outbox |
| **AD-06 Factibilidad semestral y mantenibilidad** | RFP §7, R-004, R-005 | Pocas piezas en ejecución; un solo despliegue; entorno reproducible; vertical slice primero |

La visibilidad operativa (US-015, US-016) se cubre con un módulo de Reportes sobre consultas de solo lectura; no cambia la estructura por sí sola.

**Tensiones y costo aceptado**

| Tensión | Resolución | Lo que empeora |
|---|---|---|
| Confidencialidad frente a funcionalidad de búsqueda | Notas cifradas en la aplicación | No se puede buscar texto dentro de las notas |
| Auditoría rica frente a privacidad | La auditoría guarda metadatos, nunca el contenido de la nota | Depurar una nota exige acceder a la nota, no al registro |
| Simplicidad frente a disponibilidad | Un host, una base de datos | Una falla del host o la base interrumpe el servicio |
| Políticas flexibles frente a implementación sencilla | Vocabulario pequeño de reglas (programa, tema, disponibilidad), no scripts | Un flujo muy distinto exige rediseño |
| Tiempo real frente a simplicidad | Bandeja que se consulta, sin WebSocket | La notificación aparece al refrescar |
| Alcance frente a semestre | Se prueba el flujo crítico y se documenta lo demás | No todo el producto está implementado en la Evaluación 2 |

## 5. Escenarios de calidad

Todos los valores son **propuestos** y están **NOT EXECUTED**.

### QS-01 — Acceso no autorizado a una nota

| Campo | Valor |
|---|---|
| Fuente | Estudiante, asesor sin relación con el caso, coordinador de programa o usuario sin sesión |
| Estímulo | Leer o modificar una nota privada llamando directamente a la API, sin pasar por la interfaz |
| Entorno | Sistema en operación normal; casos y roles sintéticos que cubren rol, relación con el caso y estado |
| Artefacto | Módulo Notas y Recomendaciones y módulo de Autorización |
| Respuesta | Denegar sin revelar datos y sin escribir; permitir al asesor asignado y al coordinador de asesoría |
| Medida | 100 % de la matriz negativa denegada; cero campos de nota en las respuestas denegadas; el control positivo (asesor asignado) funciona; ninguna escritura protegida tras una denegación |

### QS-02 — Transición de estado inválida

| Campo | Valor |
|---|---|
| Fuente | Cualquier usuario autenticado, incluido un cliente que forja la petición |
| Estímulo | Solicitar una transición no definida (por ejemplo Submitted → Resolved) o ejecutar una definida sin ser el actor autorizado |
| Entorno | Casos en cada estado de V-STATE |
| Artefacto | Servicio de Casos y máquina de estados |
| Respuesta | Rechazar con error de validación o de permisos; el caso conserva su estado |
| Medida | 0 transiciones inválidas aceptadas en la matriz completa de estado × acción; ningún evento de auditoría de éxito para una petición rechazada |

### QS-03 — Asignación concurrente

| Campo | Valor |
|---|---|
| Fuente | Dos coordinadores (o un coordinador y la regla de ruteo automático) |
| Estímulo | Asignar o reasignar el mismo caso a la vez, con la misma versión leída |
| Entorno | Base de datos sana; caso en Triage o Assigned; asesores disponibles |
| Artefacto | Servicio de Asignación y Derivación; índice único parcial sobre la asignación activa; `row_version` |
| Respuesta | Una operación confirma; la otra recibe conflicto de versión y no cambia nada |
| Medida | En cada prueba coordinada de dos peticiones: una exitosa y otra rechazada (412); nunca dos asignaciones activas para el mismo caso |

### QS-04 — SIS no disponible

| Campo | Valor |
|---|---|
| Fuente | Falla de X-SIS (mock con fallo inyectable) |
| Estímulo | X-SIS deja de responder mientras un asesor abre un caso y el worker intenta refrescar |
| Entorno | Caché local con un perfil sintético previo |
| Artefacto | Puerto SIS, adaptador y caché en C-DB |
| Respuesta | Mostrar el último perfil conocido marcado como desactualizado; el caso sigue operable; el worker reintenta |
| Medida | 0 casos bloqueados por la caída; el perfil muestra su fecha de obtención; tras restaurar X-SIS el caché se actualiza en el siguiente ciclo |

### QS-05 — Cambio de política de ruteo

| Campo | Valor |
|---|---|
| Fuente | Responsable de la política (coordinación con apoyo de TI) |
| Estímulo | Cambiar la regla de ruteo (por ejemplo, un programa pasa a otra unidad) |
| Entorno | Casos existentes bajo la política vigente y casos nuevos |
| Artefacto | Política versionada, evaluador de ruteo y referencia de versión en el caso |
| Respuesta | Los casos nuevos se evalúan con la política nueva; los casos existentes conservan la versión con la que se enrutaron |
| Medida | El ruteo cambia sin modificar el evaluador ni el esquema; la política anterior sigue explicando los casos antiguos |

### Calidades de apoyo

| ID | Escenario | Medida propuesta |
|---|---|---|
| QS-06 | Reconstruir el historial de un caso: envío, asignación, reasignación, resolución | Cada mutación aceptada tiene actor, fecha, acción, antes y después y correlación; el texto de las notas no aparece |
| QS-07 | Pico de demanda en bandeja del asesor y panel del coordinador con 12.000 estudiantes y 30 asesores sintéticos | p95 de respuesta del servidor inferior a 800 ms con carga y recursos declarados (valor propuesto, no medido) |
| QS-08 | Un estudiante interpreta el estado de su caso | Al menos 4 de 5 participantes identifican quién gestiona su caso, qué falta y que las notas privadas no les son visibles |

Una demostración en un solo host no establece alta disponibilidad, capacidad productiva ni certificación de accesibilidad.

## 6. Alternativas arquitectónicas

Comparación cualitativa frente a los drivers, sin pruebas de rendimiento inventadas.

| Opción | Ajuste a DH-01 | Costo o riesgo | Conclusión |
|---|---|---|---|
| **A. Monolito en capas sin módulos claros** | Despliegue simple | Las reglas de asignación, estados y acceso terminan mezcladas; difícil de mantener | Se rechaza la falta de modularidad, no el despliegue único |
| **B. Monolito modular + worker** | Una transacción cubre caso, asignación, auditoría y outbox; una sola autorización y un solo punto de cifrado; despliegue y operación simples | Los límites entre módulos se erosionan sin disciplina; no se escala ni despliega cada módulo por separado; API y worker comparten código y esquema | **Seleccionada** |
| **C. Microservicios** (Casos, Asignación, Notas, Notificaciones, Reportes) | Despliegue y escalado independientes | Consistencia distribuida (asignar + auditar + notificar), autenticación entre servicios, trazas, pruebas de contrato, más infraestructura; la confidencialidad exigiría replicar permisos en cada servicio | No se justifica: un semestre, equipo pequeño, escala modesta y TI con poco personal |
| **D. Backend como servicio o funciones sin servidor** | Menos infraestructura propia | Las reglas de acceso por relación con el caso y las transacciones atómicas son difíciles de controlar y probar; dependencia de la plataforma | No seleccionada para el núcleo |

## 7. Registro de decisiones de arquitectura (ADR)

| ID | Decisión | Drivers |
|---|---|---|
| ADR-001 | Monolito modular con worker y base relacional | AD-02, AD-03, AD-06 |
| ADR-002 | Nota privada y recomendación en entidades separadas; cifrado de notas en la aplicación | AD-01 |
| ADR-003 | Autorización en el servidor por rol y relación con el caso, con denegación por defecto | AD-01 |
| ADR-004 | Política de ruteo y derivación configurable y versionada | AD-04 |
| ADR-005 | Notificaciones con bandeja interna y outbox para el correo | AD-05, AD-02 |
| ADR-006 | Adaptador del SIS con caché local | AD-05 |

Estado de todos: **propuestos para la Evaluación 2**. En el repositorio, cada ADR debe registrar fecha y responsable.

### ADR-001 — Monolito modular con worker

- **Contexto.** Un semestre, un equipo pequeño, escala modesta y una oficina con poco personal técnico. Asignar, cambiar el estado, auditar y encolar la notificación deben ocurrir juntos o no ocurrir.
- **Decisión.** Un backend modular (Casos, Asignación y Derivación, Notas y Recomendaciones, Seguimiento, Notificaciones, Reportes) con módulos transversales de Autorización y Auditoría y puertos de integración; una base de datos relacional; un worker de la misma versión para correo y refresco del SIS.
- **Alternativas.** Monolito sin módulos, microservicios, servicios sin servidor (sección 6).
- **Consecuencias.** Transacciones locales y pruebas de integración sencillas; despliegue único. No hay escalado independiente y los límites entre módulos deben protegerse con una prueba de dependencias. Una falla del host o de la base interrumpe el servicio.
- **Verificación.** T-ARCH-01 (sin dependencias prohibidas), T-CON-01 y T-LIFE-01.
- **Reconsiderar cuando.** Aparezcan equipos independientes por dominio, necesidades de escala distintas (por ejemplo reportes pesados) o integración productiva con el SIS. Los primeros candidatos a extraer serían Notificaciones y Reportes, que ya están desacoplados por el outbox y por lecturas.
- **Enlaces.** AD-02, AD-03, AD-06; RN-02, RN-08; V-CONT, V-COMP, V-DEP.

### ADR-002 — Separar nota y recomendación; cifrar la nota en la aplicación

- **Contexto.** La nota privada es lo más sensible del sistema; la recomendación debe ser visible al estudiante. Un campo de "visibilidad" en una misma tabla se rompe con un filtro olvidado.
- **Decisión.** Dos entidades y dos tablas. El estudiante solo consulta recomendaciones; no existe en su ruta de lectura nada que toque la tabla de notas. La nota se cifra con AES-256-GCM en la aplicación antes de guardarla (texto cifrado y `key_id` en la base). La llave viene de un secreto inyectado. Auditoría, logs y notificaciones registran metadatos, nunca el texto.
- **Alternativas.** Un campo de visibilidad en una tabla única; cifrado solo de disco o de columna en el motor; sin cifrado.
- **Consecuencias.** Menor superficie de fuga y evidencia verificable. Se pierde la búsqueda de texto en las notas y se asume la gestión de llaves (rotación mediante `key_id`; una llave perdida significa notas ilegibles). Esta decisión **cambia ASM-03**.
- **Verificación.** T-SEC-01 (matriz de acceso), T-SEC-02 (la base no contiene texto legible; logs y auditoría sin texto), T-SEC-03 (peticiones forjadas).
- **Reconsiderar cuando.** TI exija un servicio de gestión de llaves institucional o se necesite buscar en las notas.
- **Enlaces.** AD-01; RN-05, RN-06; US-009, US-010; SC-02; R-005; V-DATA, V-COMP (zoom).

### ADR-003 — Autorización en el servidor por rol y relación con el caso

- **Contexto.** El RFP exige que el acceso dependa del rol y de la relación con el caso. Un asesor puede leer notas de un caso solo mientras sea el asignado.
- **Decisión.** La identidad la entrega X-ID; el rol y la relación se resuelven localmente en el servidor. Cada operación protegida pasa por el módulo de Autorización, que decide con rol, relación (dueño, asesor asignado, coordinador) y estado del caso. Se deniega por defecto. El navegador nunca decide.
- **Regla base (CL-003).** Notas: asesor asignado actual y coordinador de asesoría. Recomendaciones: además, el estudiante dueño. Un botón oculto no es una frontera de seguridad.
- **Alternativas.** Confiar en el rol que envía el cliente; comprobar solo que haya sesión; dispersar verificaciones en cada pantalla.
- **Consecuencias.** Reglas revisables y probables; hay que mantener la asignación activa como fuente de verdad del acceso y cubrir CSRF y sesión. Una identidad simulada solo prueba el contrato simulado.
- **Verificación.** T-SEC-01, T-SEC-03; QS-01.
- **Reconsiderar cuando.** Se federe la identidad institucional real o los permisos pasen a gestionarse centralmente.
- **Enlaces.** AD-01; RN-05, RN-10; US-019; SC-02.

### ADR-004 — Política de ruteo y derivación versionada

- **Contexto.** Las reglas de asignación por programa, tema y unidad pueden cambiar durante el semestre (R-001) y el cliente pide admitir cambios de política.
- **Decisión.** Un evaluador por estrategias (por programa, por tema, manual) lee reglas validadas desde datos versionados. El caso guarda la versión de política con la que se enrutó. Las reglas usan un vocabulario pequeño (programa, tema, disponibilidad); no se aceptan scripts.
- **Alternativas.** Condicionales fijos en el código; un motor de flujos genérico; reglas como código ejecutable.
- **Consecuencias.** Cambiar un umbral o un destino no requiere tocar el evaluador; se requieren validación de reglas, retención de versiones y pruebas de regresión. "Configurable" no promete editor gráfico ni cambio sin reinicio.
- **Verificación.** T-POL-01; QS-05.
- **Reconsiderar cuando.** Los flujos requieran compensaciones complejas o gobierno institucional de procesos.
- **Enlaces.** AD-04; US-006; R-001; V-COMP (Evaluador de Política de Ruteo), V-DATA (`ROUTING_POLICY`).

### ADR-005 — Bandeja interna y outbox para el correo

- **Contexto.** Avisar al asesor al asignarle un caso es "Must" (US-014); el correo al estudiante es "Should" (US-013) y el correo real está fuera de alcance. Llamar a un servicio externo dentro de la transacción puede perder la asignación o duplicar el aviso.
- **Decisión.** La notificación interna se guarda en C-DB en la misma transacción que la asignación. El correo se registra en una tabla outbox en esa misma transacción; C-WORKER la reclama, llama a X-MAIL y registra el resultado con reintentos acotados.
- **Alternativas.** Llamada síncrona a correo; cola en memoria; un broker de mensajes (sin necesidad demostrada).
- **Consecuencias.** La asignación vale aunque X-MAIL esté caído; el correo es eventualmente consistente y puede repetirse, por lo que requiere clave de entrega estable. No hay "exactamente una vez" garantizado.
- **Verificación.** T-INT-02.
- **Reconsiderar cuando.** El volumen o la integración real justifiquen un broker.
- **Enlaces.** AD-05, AD-02; RN-09; US-013, US-014; ASM-04; V-CONT, V-PROC.

### ADR-006 — Adaptador del SIS con caché local

- **Contexto.** El SIS es simulado y de solo lectura (CL-004) y puede fallar (R-002). El contexto académico ayuda a clasificar y asignar, pero no debe bloquear la atención.
- **Decisión.** Un puerto SIS con adaptador que valida esquema y versión de origen; un caché de perfiles en C-DB con fecha de obtención; refresco programado en C-WORKER. Una respuesta inválida o más antigua que la guardada se descarta.
- **Alternativas.** Consultar el SIS en cada pantalla; copiar datos del SIS sin control de versión.
- **Consecuencias.** La operación continúa con datos marcados como desactualizados. El caché es una proyección, no la fuente oficial; se evita guardar más datos del estudiante de los necesarios.
- **Verificación.** T-INT-01 (caída del SIS), contrato del mock (T-CONTRACT-01); SC-06.
- **Reconsiderar cuando.** Exista un SIS real con garantías de frescura distintas.
- **Enlaces.** AD-05; US-018; R-002; V-COMP (Puerto SIS), V-DATA (`STUDENT_PROFILE_CACHE`).

---

# Parte B — Vistas de arquitectura

## V-CTX — Contexto del sistema

![V-CTX](V-CTX.png)

*Figura V-CTX. Los cinco grupos de interesados usan DH-01; DH-01 depende de tres sistemas externos simulados.*

DH-01 es dueño de casos, asignaciones, notas, recomendaciones, seguimientos, notificaciones internas y auditoría. No es dueño de credenciales, del registro académico oficial ni del proveedor de correo. Las notificaciones como funcionalidad son internas; solo la salida por correo atraviesa la frontera.

---

## V-CONT — Contenedores

![V-CONT](V-CONT.png)

*Figura V-CONT. Frontera de DH-01 con aplicación web, API, worker y una capa de datos independiente (subfrontera verde). Los externos son simulados.*

| Contenedor | Es responsable de | No es responsable de |
|---|---|---|
| C-WEB | Presentación, navegación, estados legibles | Decisiones de acceso; acceso directo a la base de datos |
| C-API | Reglas de negocio, transiciones, autorización por rol y relación con el caso, cifrado de notas, auditoría, bandeja interna | Trabajo en segundo plano tras responder |
| C-WORKER | Entregar correos con reintentos y refrescar el caché de SIS | Asignar casos o decidir acceso |
| C-DB | Persistencia, restricciones de integridad, auditoría, outbox | Decidir política; enviar correos |

---

## Módulos de C-API y su responsabilidad

Los módulos son paquetes de un mismo proceso, no servicios desplegables. Compartir una base de datos no autoriza a un módulo a escribir las tablas de otro: cada uno expone operaciones y los demás las usan.

| Módulo (carril de V-PROC) | Es dueño de | No es dueño de | Tablas que escribe |
|---|---|---|---|
| **Casos** | Datos de la solicitud, clasificación por tema, máquina de estados (V-STATE), cancelación | Asesores, notas, recomendaciones; la identidad | `CASE`, `TOPIC` (lectura) |
| **Asignación y Derivación** | Asignación activa única, disponibilidad del asesor, reasignación y remisión con nota de transferencia, evaluación de la política de ruteo | El estado del caso (lo cambia mediante Casos); el contenido de las notas | `CASE_ASSIGNMENT`, `REFERRAL`, `ROUTING_POLICY` (lectura) |
| **Notas y Recomendaciones** | Nota privada cifrada, recomendación visible al estudiante, su separación | Quién puede leer (lo decide Autorización); el estado del caso | `ADVISOR_NOTE`, `RECOMMENDATION` |
| **Seguimiento** | Compromisos y citas (fecha propuesta, modalidad, estado) | Reserva de salas o de calendario (fuera de alcance, CL-007) | `FOLLOW_UP` |
| **Notificaciones** | Bandeja interna, intención de correo (outbox), estado de entrega | El proveedor de correo; la decisión de negocio que origina el aviso | `NOTIFICATION`, `OUTBOX_EVENT`, `DELIVERY` |
| **Reportes** | Consultas autorizadas y acotadas: carga por asesor, demanda por tema, tiempo de resolución, vencidos | Escribir datos de negocio | Ninguna (solo lectura) |

**Servicios transversales** (no son un carril de V-PROC, pero sí componentes de V-COMP):

| Componente | Responsabilidad | Quién lo usa |
|---|---|---|
| **Autorización** | Decidir por rol, relación con el caso y estado; denegar por defecto | Todos los módulos, antes de cualquier operación protegida |
| **Auditoría** (mediante Unit of Work) | Escribir un evento por cada mutación aceptada, en la misma transacción | Todos los módulos que mutan |
| **Puertos de integración** (Identidad, SIS, Cifrado) y adaptadores | Aislar contratos externos o criptográficos del dominio | Autorización, Casos, Notas y Recomendaciones |

**Reglas de dependencia.** El dominio no importa nada de HTTP, SQL ni adaptadores. Los módulos solo se llaman mediante sus servicios de aplicación. Notas y Recomendaciones no es llamado desde Reportes ni desde la ruta de lectura del estudiante para notas. Estas reglas se verifican con T-ARCH-01.

**Nota sobre el ejemplo del profesor.** En DH-00, Auditoría e Integraciones son módulos. Aquí se tratan como componentes transversales porque cada módulo de negocio los necesita dentro de su propia transacción; el efecto es el mismo y V-COMP y V-PROC los muestran de forma coherente.

---

## V-COMP — Componentes de C-API

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#DCEBFF','primaryBorderColor':'#2F7DE1','primaryTextColor':'#0B2A5B','lineColor':'#334155','secondaryColor':'#FFE0E6','tertiaryColor':'#F5F9FF','clusterBkg':'#F5F9FF','clusterBorder':'#5B8DEF','edgeLabelBackground':'#ffffff','noteBkgColor':'#FFF1CC','noteBorderColor':'#F59E0B','background':'#ffffff'}}}%%
flowchart TD
    subgraph API["C-API: Backend API (monolito modular)"]
        HTTP["Handlers HTTP<br/>validación y mapeo de respuestas"]
        AUTH["Autorización<br/>rol, relación con el caso y estado"]
        CASES["Servicio de Casos<br/>envío, estados, cancelación"]
        ASSIGN["Servicio de Asignación y Derivación<br/>asignar, reasignar, remitir"]
        POL["Evaluador de Política de Ruteo<br/>reglas versionadas"]
        NOTES["Servicio de Notas y Recomendaciones<br/>separación y cifrado"]
        FUP["Servicio de Seguimiento<br/>citas y compromisos"]
        NOTIF["Servicio de Notificaciones<br/>bandeja interna y outbox"]
        REP["Consultas de Reportes<br/>lecturas autorizadas y acotadas"]
        UOW["Unit of Work y puertos de persistencia<br/>transacción, auditoría, outbox"]
        PSIS["Puerto SIS<br/>adaptador con caché"]
        PID["Puerto Identidad<br/>adaptador"]
        PCR["Puerto Cifrado<br/>proveedor de llaves"]
        HTTP --> AUTH
        HTTP --> CASES
        HTTP --> ASSIGN
        HTTP --> NOTES
        HTTP --> FUP
        HTTP --> REP
        AUTH --> PID
        CASES --> PSIS
        CASES --> NOTIF
        ASSIGN --> POL
        ASSIGN --> NOTIF
        NOTES --> PCR
        CASES --> UOW
        ASSIGN --> UOW
        NOTES --> UOW
        FUP --> UOW
        NOTIF --> UOW
        REP --> UOW
    end
    UOW --> DB[("C-DB")]
    PID --> ID["X-ID"]
    PSIS --> SIS["X-SIS"]
    classDef svc fill:#DCEBFF,stroke:#2F7DE1,color:#0B2A5B,stroke-width:2px
    classDef sec fill:#FFE0E6,stroke:#E5365A,color:#5A0F25,stroke-width:2px
    classDef port fill:#EBDDFF,stroke:#7C4DFF,color:#2E1473,stroke-width:2px
    classDef data fill:#CFF5EE,stroke:#14A58F,color:#06453B,stroke-width:2px
    classDef ext fill:#FFF1CC,stroke:#F59E0B,color:#5C3A00,stroke-width:2px,stroke-dasharray:6 4
    class HTTP,CASES,ASSIGN,POL,NOTES,FUP,NOTIF,REP svc
    class AUTH sec
    class PSIS,PID,PCR port
    class UOW,DB data
    class ID,SIS ext
    style API fill:#F5F9FF,stroke:#5B8DEF,stroke-width:2px,stroke-dasharray:8 5
```

Toda operación protegida pasa por **Autorización** (solo se dibuja el arco principal para no saturar). El dominio no importa nada de HTTP, SQL ni de los adaptadores; los puertos se enlazan en la raíz de composición. Una caja es un módulo, no un servicio desplegable.

---

## V-COMP-NOTAS — Zoom al módulo Notas y Recomendaciones

Se hace zoom en este módulo porque concentra el driver AD-01 (confidencialidad). Muestra responsabilidades y dependencias, no todas las clases.

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#DCEBFF','primaryBorderColor':'#2F7DE1','primaryTextColor':'#0B2A5B','lineColor':'#334155','clusterBkg':'#F5F9FF','clusterBorder':'#5B8DEF','edgeLabelBackground':'#ffffff','background':'#ffffff'}}}%%
flowchart TD
    subgraph NR["Módulo Notas y Recomendaciones"]
        H["Controlador de notas<br/>transporte y mapeo"]
        Q["Consulta de recomendaciones<br/>lectura para el estudiante"]
        S["Servicio de aplicación de notas<br/>coordina el caso de uso"]
        D1["Nota del asesor<br/>dominio: nota privada"]
        D2["Recomendación<br/>dominio: visible al estudiante"]
        P["Política de acceso a notas<br/>asesor asignado o coordinador"]
        C["Puerto de cifrado<br/>cifrar y descifrar"]
        R1["Repositorio de notas"]
        R2["Repositorio de recomendaciones"]
        A["Registro de auditoría<br/>solo metadatos"]
        H --> S
        H --> Q
        S --> D1
        S --> D2
        S --> P
        S --> C
        S --> R1
        S --> R2
        S --> A
        Q --> R2
    end
    P -. "consulta la asignación activa" .-> AUTHM["Módulo Autorización"]
    C --> AES["Adaptador AES-256-GCM<br/>llave inyectada como secreto"]
    R1 --> SQL["Repositorios SQL"]
    R2 --> SQL
    A --> SQL
    SQL --> DB[("C-DB")]
    classDef svc fill:#DCEBFF,stroke:#2F7DE1,color:#0B2A5B,stroke-width:2px
    classDef dom fill:#CFF5EE,stroke:#14A58F,color:#06453B,stroke-width:2px
    classDef sec fill:#FFE0E6,stroke:#E5365A,color:#5A0F25,stroke-width:2px
    classDef port fill:#EBDDFF,stroke:#7C4DFF,color:#2E1473,stroke-width:2px
    classDef ext fill:#FFF1CC,stroke:#F59E0B,color:#5C3A00,stroke-width:2px
    class H,S,Q svc
    class D1,D2 dom
    class P,AUTHM sec
    class C,R1,R2,A port
    class AES,SQL,DB ext
    style NR fill:#F5F9FF,stroke:#5B8DEF,stroke-width:2px,stroke-dasharray:8 5
```

*Figura V-COMP-NOTAS. La ruta del estudiante (consulta de recomendaciones) llega solo al repositorio de recomendaciones: no existe un camino desde ella hacia las notas.*

| Elemento | Responsabilidad | Lo que no hace |
|---|---|---|
| Controlador de notas | Validar la entrada y mapear la respuesta | Decidir acceso o tocar la base de datos |
| Servicio de aplicación de notas | Orquestar el caso de uso: autorizar, cifrar, guardar, auditar, en una transacción | Conocer el algoritmo de cifrado o el SQL |
| Nota del asesor / Recomendación | Conceptos e invariantes del dominio (longitud, autor, caso) | Importar HTTP, SQL o la librería de cifrado |
| Política de acceso a notas | Aplicar la regla de CL-003 con la asignación activa | Guardar roles propios; consulta a Autorización |
| Puerto de cifrado | Contrato `cifrar(texto) → (texto cifrado, key_id)` y `descifrar` | Implementar el algoritmo |
| Adaptador AES-256-GCM | Implementar el contrato con una llave secreta externa | Guardar la llave en la base de datos |
| Registro de auditoría | Anexar actor, acción, fecha y metadatos | Copiar el texto de la nota |

**Contrato del servicio (resumen).** `registrar_nota(caso, texto)` → autoriza al asesor asignado, cifra, guarda, audita. `leer_nota(nota)` → autoriza al asesor asignado o a la coordinación, descifra. Fallos definidos: acceso denegado, caso en un estado que no admite notas, llave no disponible, falla temporal de infraestructura. Ante cualquier fallo no se guarda nada ni se escribe auditoría de éxito.

---

## V-PROC — Modelado del proceso (BPMN con carriles por módulo)

![V-PROC](V-PROC.png)

*Figura V-PROC. Proceso de atención de un caso de asesoría académica (simplificado). Los tres carriles superiores son actores; los seis inferiores son los módulos de C-API (monolito modular). Los estados entre paréntesis son los de V-STATE. La marca **A** indica que la tarea escribe un evento de auditoría.*

| Carril | Tipo | Componente de V-COMP | Tareas en el flujo |
|---|---|---|---|
| Estudiante | Actor | — | Crear y enviar solicitud; responder información; consultar estado y recomendaciones |
| Coordinador de asesoría | Actor | — | Revisar y clasificar por tema; consultar paneles operativos |
| Asesor académico | Actor | — | Iniciar atención; registrar nota, recomendación y seguimiento; decidir si requiere más información o remisión; resolver |
| Casos | Módulo | Servicio de Casos | Validar y registrar el caso (SUBMITTED); marcar RESOLVED y cerrar (CLOSED) |
| Asignación y Derivación | Módulo | Servicio de Asignación y Derivación (+ Evaluador de Política de Ruteo) | Verificar disponibilidad; registrar asignación (ASSIGNED); reasignar o remitir (REASSIGNED) |
| Notas y Recomendaciones | Módulo | Servicio de Notas y Recomendaciones (+ Puerto Cifrado) | Cifrar la nota y publicar la recomendación |
| Seguimiento | Módulo | Servicio de Seguimiento | Registrar cita o compromiso de seguimiento |
| Notificaciones | Módulo | Servicio de Notificaciones | Notificar al asesor (bandeja interna); enviar correo al estudiante (outbox → X-MAIL) |
| Reportes | Módulo | Consultas de Reportes | Consolidar métricas (carga, demanda, retrasos) |

Servicios transversales (no son un carril): **Autorización** por rol y relación con el caso en cada operación protegida, **Auditoría** y persistencia mediante Unit of Work sobre C-DB.

**Cómo leerlo.** La decisión "¿Asesor disponible?" implementa US-007 y se apoya en la política de ruteo (US-006). El ciclo "¿Requiere más información?" corresponde a MORE_INFO ↔ IN_PROGRESS. La remisión corresponde a REASSIGNED → ASSIGNED (US-008). El correo sale por el outbox, así que el cierre del caso no depende de X-MAIL.

---

## V-STATE — Ciclo de vida del caso

Basada en CL-002 (cerrada). Estados de excepción de CL-002: Cancelado y Reasignado. La reapertura `RESOLVED → IN_PROGRESS` es una **propuesta** (el RFP §9 pide "cerrar y reabrir"; no está en CL-002).

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#DCEBFF','primaryBorderColor':'#2F7DE1','primaryTextColor':'#0B2A5B','lineColor':'#334155','secondaryColor':'#FFE0E6','tertiaryColor':'#F5F9FF','clusterBkg':'#F5F9FF','clusterBorder':'#5B8DEF','edgeLabelBackground':'#ffffff','noteBkgColor':'#FFF1CC','noteBorderColor':'#F59E0B','background':'#ffffff'}}}%%
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> SUBMITTED : estudiante envía
    DRAFT --> CANCELLED : estudiante descarta
    SUBMITTED --> TRIAGE : coordinador toma el caso
    SUBMITTED --> CANCELLED : estudiante cancela
    TRIAGE --> ASSIGNED : coordinador asigna asesor disponible
    TRIAGE --> CANCELLED : estudiante cancela
    ASSIGNED --> IN_PROGRESS : asesor acepta e inicia
    ASSIGNED --> CANCELLED : estudiante cancela
    ASSIGNED --> REASSIGNED : reasignación o remisión
    IN_PROGRESS --> REASSIGNED : reasignación o remisión
    REASSIGNED --> ASSIGNED : nuevo asesor asignado
    IN_PROGRESS --> MORE_INFO : asesor solicita información
    MORE_INFO --> IN_PROGRESS : estudiante responde
    IN_PROGRESS --> RESOLVED : asesor resuelve con categoría
    RESOLVED --> CLOSED : cierre del caso
    RESOLVED --> IN_PROGRESS : reapertura (propuesta)
    CLOSED --> [*]
    CANCELLED --> [*]
    classDef inicio fill:#DCEBFF,stroke:#2F7DE1,color:#0B2A5B
    classDef gestion fill:#EBDDFF,stroke:#7C4DFF,color:#2E1473
    classDef atencion fill:#CFF5EE,stroke:#14A58F,color:#06453B
    classDef espera fill:#FFF1CC,stroke:#F59E0B,color:#5C3A00
    classDef fin fill:#D9F7E1,stroke:#22A559,color:#0B4A22
    classDef excepcion fill:#FFE0E6,stroke:#E5365A,color:#5A0F25
    class DRAFT,SUBMITTED inicio
    class TRIAGE,ASSIGNED gestion
    class IN_PROGRESS atencion
    class MORE_INFO espera
    class RESOLVED,CLOSED fin
    class CANCELLED,REASSIGNED excepcion
```

| Transición | Actor y guarda | Efectos confirmados en la misma transacción |
|---|---|---|
| DRAFT → SUBMITTED | Estudiante dueño; campos válidos | Congela datos; auditoría; aviso interno a coordinación |
| SUBMITTED → TRIAGE | Coordinador de asesoría | Auditoría |
| TRIAGE → ASSIGNED | Coordinador; asesor disponible (US-007); `row_version` coincide | Asignación activa única; auditoría; notificación interna al asesor; outbox |
| ASSIGNED/IN_PROGRESS → REASSIGNED | Coordinador o asesor asignado; nota de transferencia obligatoria | Cierra asignación activa; registro de derivación; auditoría |
| REASSIGNED → ASSIGNED | Coordinador | Nueva asignación; notificación al nuevo asesor |
| → CANCELLED (estudiante) | Solo antes de IN_PROGRESS (**CL-005 sigue abierta**) | Auditoría; cierra asignación activa si existe |
| IN_PROGRESS → RESOLVED | Asesor asignado; categoría de resolución | Auditoría; correo al estudiante vía outbox |
| RESOLVED → CLOSED | Coordinador o regla de cierre | Auditoría |

---

## V-DATA — Modelo lógico de datos

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#DCEBFF','primaryBorderColor':'#2F7DE1','primaryTextColor':'#0B2A5B','lineColor':'#334155','secondaryColor':'#FFE0E6','tertiaryColor':'#F5F9FF','clusterBkg':'#F5F9FF','clusterBorder':'#5B8DEF','edgeLabelBackground':'#ffffff','noteBkgColor':'#FFF1CC','noteBorderColor':'#F59E0B','background':'#ffffff'}}}%%
erDiagram
    USER_ACCOUNT ||--o{ CASE : "abre (opened_by)"
    USER_ACCOUNT ||--o{ CASE_ASSIGNMENT : "atiende (asesor)"
    STUDENT_PROFILE_CACHE ||--o{ CASE : "contexto académico"
    TOPIC ||--o{ CASE : clasifica
    ROUTING_POLICY ||--o{ CASE : "rige ruteo"
    CASE ||--o{ CASE_ASSIGNMENT : tiene
    CASE ||--o{ ADVISOR_NOTE : "notas privadas"
    CASE ||--o{ RECOMMENDATION : "visibles al estudiante"
    CASE ||--o{ FOLLOW_UP : seguimiento
    CASE ||--o{ REFERRAL : remisiones
    CASE ||--o{ AUDIT_EVENT : historial
    CASE ||--o{ OUTBOX_EVENT : "intención de correo"
    OUTBOX_EVENT ||--|{ DELIVERY : destinos
    USER_ACCOUNT ||--o{ NOTIFICATION : recibe
    USER_ACCOUNT {
        uuid user_id PK
        text subject UK
        text role
        text program_id
        boolean available
    }
    STUDENT_PROFILE_CACHE {
        text student_id PK
        text program_id
        jsonb academic_summary
        text source_version
        timestamptz fetched_at
    }
    TOPIC {
        uuid topic_id PK
        text name
        text default_unit
    }
    ROUTING_POLICY {
        text policy_version PK
        jsonb validated_rules
        text content_hash
    }
    CASE {
        uuid case_id PK
        uuid opened_by FK
        text student_id FK
        uuid topic_id FK
        text state
        text policy_version FK
        int row_version
        timestamptz due_at
    }
    CASE_ASSIGNMENT {
        uuid assignment_id PK
        uuid case_id FK
        uuid advisor_id FK
        uuid assigned_by FK
        timestamptz assigned_at
        timestamptz ended_at
    }
    ADVISOR_NOTE {
        uuid note_id PK
        uuid case_id FK
        uuid author_id FK
        bytea ciphertext
        text key_id
        timestamptz created_at
    }
    RECOMMENDATION {
        uuid rec_id PK
        uuid case_id FK
        uuid author_id FK
        text content
        timestamptz created_at
    }
    FOLLOW_UP {
        uuid followup_id PK
        uuid case_id FK
        timestamptz proposed_at
        text modality
        text status
    }
    REFERRAL {
        uuid referral_id PK
        uuid case_id FK
        uuid from_user FK
        text to_target
        text transfer_note
    }
    AUDIT_EVENT {
        uuid audit_id PK
        uuid case_id FK
        uuid actor_id FK
        text action
        timestamptz occurred_at
        jsonb before_after
        text correlation_id
    }
    NOTIFICATION {
        uuid notif_id PK
        uuid recipient_id FK
        uuid case_id FK
        text type
        timestamptz read_at
    }
    OUTBOX_EVENT {
        uuid event_id PK
        uuid case_id FK
        text event_type
        jsonb payload
    }
    DELIVERY {
        uuid delivery_id PK
        uuid event_id FK
        text destination
        text state
        int attempt_count
        timestamptz next_attempt_at
    }
```

**Decisión de diseño:** la nota privada y la recomendación son **entidades distintas**, no un campo de visibilidad. Así una consulta del estudiante nunca toca la tabla de notas.

| Invariante | Mecanismo que la garantiza | Evidencia prevista |
|---|---|---|
| Una sola asignación activa por caso | Índice único parcial sobre `case_assignment(case_id)` donde `ended_at` es nulo | Prueba de concurrencia con dos sesiones |
| Solo transiciones válidas | Guardas en la aplicación bajo bloqueo de fila y `row_version` | Pruebas de transiciones inválidas |
| Notas legibles solo por asesor asignado y coordinador | Autorización en servidor + cifrado en C-API | Matriz negativa de acceso |
| Auditoría no editable por la aplicación | El rol de BD de la app solo hace INSERT y SELECT en `audit_event` | Prueba de permisos |
| Caso + auditoría + outbox atómicos | Una sola transacción (Unit of Work) | Prueba de fallo antes del commit |
| Auditoría sin texto de notas | `before_after` registra solo metadatos, nunca contenido de nota | Revisión de payloads |

---

## V-DEP — Despliegue de la demostración

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#DCEBFF','primaryBorderColor':'#2F7DE1','primaryTextColor':'#0B2A5B','lineColor':'#334155','secondaryColor':'#FFE0E6','tertiaryColor':'#F5F9FF','clusterBkg':'#F5F9FF','clusterBorder':'#5B8DEF','edgeLabelBackground':'#ffffff','noteBkgColor':'#FFF1CC','noteBorderColor':'#F59E0B','background':'#ffffff'}}}%%
flowchart LR
    subgraph DEVICE["Dispositivo del usuario"]
        B["Navegador con C-WEB"]
    end
    subgraph WEBHOST["Host web"]
        WEB["Proxy inverso TLS<br/>archivos estáticos de C-WEB"]
    end
    subgraph APPHOST["Host de aplicación"]
        API["C-API"]
        W["C-WORKER"]
        KEY["Llave de cifrado<br/>inyectada como secreto"]
    end
    subgraph DBHOST["Host de base de datos (red privada)"]
        DB[("C-DB")]
    end
    subgraph MOCKHOST["Host de mocks"]
        MOCK["X-ID / X-SIS / X-MAIL"]
    end
    B -->|"HTTPS 443"| WEB
    WEB --> API
    API -->|"SQL con TLS"| DB
    W -->|"SQL con TLS"| DB
    API -->|"HTTPS identidad y SIS"| MOCK
    W -->|"HTTPS SIS y correo"| MOCK
    KEY -.-> API
    classDef web fill:#DCEBFF,stroke:#2F7DE1,color:#0B2A5B,stroke-width:2px
    classDef api fill:#FFE0E6,stroke:#E5365A,color:#5A0F25,stroke-width:2px
    classDef wrk fill:#EBDDFF,stroke:#7C4DFF,color:#2E1473,stroke-width:2px
    classDef data fill:#CFF5EE,stroke:#14A58F,color:#06453B,stroke-width:2px
    classDef ext fill:#FFF1CC,stroke:#F59E0B,color:#5C3A00,stroke-width:2px,stroke-dasharray:6 4
    class B,WEB web
    class API api
    class W wrk
    class KEY ext
    class DB data
    class MOCK ext
    style DEVICE fill:#F5F9FF,stroke:#5B8DEF,stroke-width:2px,stroke-dasharray:8 5
    style WEBHOST fill:#F5F9FF,stroke:#2F7DE1,stroke-width:2px,stroke-dasharray:8 5
    style APPHOST fill:#FFF5F7,stroke:#E5365A,stroke-width:2px,stroke-dasharray:8 5
    style DBHOST fill:#EEFBF8,stroke:#14A58F,stroke-width:2px,stroke-dasharray:8 5
    style MOCKHOST fill:#FFFAEB,stroke:#F59E0B,stroke-width:2px,stroke-dasharray:8 5
```

Los hosts pueden ser contenedores en una misma máquina para el curso, pero eso no da dominios de falla independientes: un solo host o una sola base de datos es un único punto de falla. El navegador nunca llama directo a ningún externo.

---

# Parte C — Diseño detallado y validación

## 8. Patrones: cada uno resuelve un problema concreto

| Problema de diseño | Patrón | Dónde aparece | Qué no se afirma |
|---|---|---|---|
| Acoplar la lógica de negocio con SQL | Repository | Casos, asignación, notas, recomendaciones | Que toda función interna necesite una interfaz |
| Reglas de ruteo y derivación que cambian | Strategy (por programa, por tema, manual) con política versionada | Asignación y Derivación; `ROUTING_POLICY` | Que sea un motor de procesos general |
| Dependencias externas o criptográficas | Port + Adapter | Identidad (X-ID), SIS (X-SIS), cifrado, correo (X-MAIL) | Que el mock pruebe el comportamiento de un proveedor real |
| Estados con transiciones y guardas | Máquina de estados con tabla de transiciones | Servicio de Casos (V-STATE) | Que baste ocultar botones: el servidor valida |
| Cambiar caso, auditar y encolar a la vez | Unit of Work (una transacción) | Todas las mutaciones | Que haga atómica una llamada HTTP externa |
| Avisos fiables sin llamar a servicios dentro de la transacción | Outbox transaccional | Notificaciones y C-WORKER | Que evite por sí solo duplicados en el destino |
| Control de concurrencia entre coordinadores | Bloqueo optimista (`row_version`) más restricción única en la base | Asignación y Derivación | Que reemplace a la restricción de la base de datos |

## 9. Fallos y comportamiento esperado

Esto reemplaza a los diagramas de secuencia de fallos: cada fila debe tener una prueba o una brecha reconocida.

| Punto de falla | Resultado duradero requerido | Lo que ve el usuario u operador | Prueba |
|---|---|---|---|
| Petición inválida o no autorizada | Ninguna mutación | 4xx definido; sin datos protegidos | T-SEC-01, T-SEC-03 |
| Transición no definida | Estado sin cambios; sin auditoría de éxito | 409 `INVALID_TRANSITION` | T-LIFE-01 |
| Asesor no disponible | Sin asignación nueva | 409 `ADVISOR_UNAVAILABLE` | T-ASG-01 |
| Dos asignaciones simultáneas | Una confirma; la otra se revierte | 412 en la perdedora: recargar y reintentar | T-CON-01 |
| Base de datos falla antes del commit | Nada se confirma (caso, auditoría y outbox juntos) | 503 temporal | T-AUD-01 |
| Se confirma pero se pierde la respuesta | La operación existe | El cliente recarga el caso; la versión revela si se aplicó | T-CON-01 (variante) |
| Reasignar sin nota de transferencia | Sin cambios | 422 `VALIDATION_FAILED` | T-LIFE-01 |
| Worker cae antes de enviar | La entrega sigue pendiente | Se reintenta al reiniciar | T-INT-02 |
| X-MAIL caído | El caso y la bandeja interna siguen válidos; correo en reintento | Estado de entrega visible a TI | T-INT-02 |
| Reintentos agotados | Entrega en estado de falla retenida | Intervención de TI | T-INT-02 |
| X-SIS caído | Último perfil válido, marcado como desactualizado | El caso sigue operable | T-INT-01 |
| X-SIS devuelve datos inválidos o más viejos | Se descartan; se conserva el caché | Aviso de TI | T-CONTRACT-01 |
| Llave de cifrado no disponible | No se leen ni escriben notas; el resto opera | 503 en operaciones de notas | T-SEC-02 |

## 10. Interfaces principales

Contrato **propuesto** (no hay evidencia de endpoints implementados). Prefijo `/api/v1`. Toda operación que modifica exige sesión, protección CSRF y autorización en el servidor.

| Endpoint | Responsabilidad | Regla de contrato |
|---|---|---|
| `POST /cases` | Crear borrador | El dueño sale de la sesión, no del cuerpo |
| `PATCH /cases/{id}` | Editar borrador | Solo en Draft; exige versión (`If-Match`) |
| `POST /cases/{id}/submissions` | Enviar el caso | Valida campos; congela datos |
| `POST /cases/{id}/cancellations` | Cancelar | Solo antes de In Progress (CL-005 abierta) |
| `GET /cases/{id}` | Estado, asesor y recomendaciones | **Nunca** incluye notas privadas |
| `GET /cases` | Bandeja con filtros y paginación | Filtra por rol y relación |
| `POST /cases/{id}/triage` | Clasificar por tema | Coordinación |
| `POST /cases/{id}/assignments` | Asignar | Versión del caso; asesor disponible |
| `POST /cases/{id}/referrals` | Reasignar o remitir | Nota de transferencia obligatoria |
| `POST /cases/{id}/notes`, `GET /cases/{id}/notes` | Registrar y leer notas | Solo asesor asignado y coordinación |
| `POST /cases/{id}/recommendations` | Publicar recomendación | Asesor asignado |
| `POST /cases/{id}/follow-ups` | Fecha propuesta, modalidad | Sin reserva de calendario |
| `POST /cases/{id}/resolutions` | Resolver con categoría | Asesor asignado |
| `POST /cases/{id}/closures`, `/reopenings` | Cerrar y reabrir | Reapertura es propuesta |
| `GET /cases/{id}/history` | Historial de auditoría | Autorizado; sin texto de notas |
| `GET /notifications` | Bandeja interna | Solo del usuario |
| `GET /reports/{workload, demand, resolution-times, overdue}` | Métricas | Coordinación; bounded por fechas |

**Errores.** 400 cabecera o parámetro faltante · 401 sesión inválida · 403 acción no permitida · 404 recurso inexistente u oculto a quien no puede verlo · 409 `INVALID_TRANSITION` o `ADVISOR_UNAVAILABLE` · 412 versión obsoleta · 422 validación · 503 dependencia o llave no disponible. Los mensajes de error no revelan contenido de otros casos ni de notas.

**Contrato del SIS simulado (propuesto, datos sintéticos).**

```json
{
  "studentId": "S-0001",
  "programId": "PROG-SIS",
  "sourceRevision": 17,
  "academicSummary": { "creditsApproved": 96, "currentTerm": "2026-2" },
  "sourceUpdatedAt": "2026-10-01T12:00:00Z"
}
```

El adaptador valida esquema, identificador y que `sourceRevision` no retroceda; el caché guarda su propia `fetched_at`.

**Evento de correo en el outbox (propuesto).** Contiene identificadores y el nuevo estado; nunca texto de notas ni de recomendaciones.

```json
{
  "eventId": "EV-0001",
  "eventType": "CaseResolved",
  "schemaVersion": 1,
  "caseId": "C-0001",
  "occurredAt": "2026-10-12T15:00:00Z",
  "correlationId": "corr-demo-001",
  "payload": { "newState": "RESOLVED", "recipientRef": "student-ref-0001" }
}
```

## 11. Trazabilidad

Cada decisión importante debe poder seguirse en ambos sentidos.

**Cadenas**

1. **Fuga de notas.** US-009 → SC-02 → AD-01 → QS-01 → módulos Notas y Recomendaciones y Autorización → ADR-002 y ADR-003 (tablas separadas, cifrado, guardas en servidor) → T-SEC-01, T-SEC-02, T-SEC-03.
2. **Asignación concurrente y estados inválidos.** US-006, US-008 → SC-03 → AD-02 → QS-02, QS-03 → módulos Casos y Asignación → ADR-001 (transacción, `row_version`, índice único parcial) → T-LIFE-01, T-CON-01.
3. **Política cambiante.** R-001 y restricción del RFP → AD-04 → QS-05 → Asignación y Derivación (evaluador) → ADR-004 (Strategy y versión de política) → T-POL-01.
4. **SIS inestable.** US-018 → SC-06 → AD-05 → QS-04 → puerto SIS y caché → ADR-006 → T-INT-01, T-CONTRACT-01.
5. **Historial auditable.** US-017 → SC-05 → AD-03 → QS-06 → Unit of Work y `AUDIT_EVENT` → ADR-001 → T-AUD-01.

**Matriz**

| Historia | Criterio de éxito | Escenario | Driver | ADR | Vistas | Pruebas |
|---|---|---|---|---|---|---|
| US-001 a US-004 Envío, edición, cancelación y estado | SC-01, SC-04 | QS-02, QS-08 | AD-02, AD-06 | ADR-001 | V-PROC, V-STATE | T-FUN-01, T-LIFE-01, T-UX-01 |
| US-005 a US-007 Clasificación y asignación | SC-03 | QS-03, QS-05 | AD-02, AD-04 | ADR-001, ADR-004 | V-COMP, V-DATA | T-CON-01, T-ASG-01, T-POL-01 |
| US-008 Remisión | SC-03, SC-05 | QS-03, QS-06 | AD-02, AD-03 | ADR-001 | V-PROC, V-STATE | T-LIFE-01, T-AUD-01 |
| US-009 Notas privadas | SC-02 | QS-01 | AD-01 | ADR-002, ADR-003 | V-COMP-NOTAS, V-DATA | T-SEC-01, T-SEC-02, T-SEC-03 |
| US-010 Recomendaciones | SC-02, SC-04 | QS-01, QS-08 | AD-01 | ADR-002 | V-COMP-NOTAS | T-SEC-01, T-UX-01 |
| US-011, US-012 Seguimiento y resolución | SC-03 | QS-02 | AD-02 | ADR-001 | V-STATE, V-DATA | T-LIFE-01 |
| US-013, US-014 Notificaciones | SC-04 | Sin escenario propio | AD-05 | ADR-005 | V-CONT, V-PROC | T-INT-02 |
| US-015, US-016 Paneles e informes | SC-07 | QS-07 | AD-06 | ADR-001 | V-COMP | T-FUN-03, T-PERF-01 |
| US-017 Auditoría | SC-05 | QS-06 | AD-03 | ADR-001 | V-DATA | T-AUD-01 |
| US-018 SIS simulado | SC-06 | QS-04 | AD-05 | ADR-006 | V-CONT, V-COMP | T-INT-01, T-CONTRACT-01 |
| US-019 Identidad simulada | SC-02 | QS-01 | AD-01, AD-05 | ADR-003 | V-CTX, V-CONT | T-SEC-03 |

Brecha reconocida: notificaciones (US-013, US-014) no tienen escenario de calidad propio; quedan cubiertas por T-INT-02. SC-08 (límites de alcance) se verifica en la sección 1 y en V-CTX.

**Traza inversa.** C-WORKER existe porque el correo no debe depender de la transacción de la asignación (US-013, RN-09); ADR-005 elige outbox; aparece en V-CONT, V-DEP y V-PROC; T-INT-02 lo desafía. Un worker sin tabla de entregas ni prueba de recuperación tendría una traza rota. El índice único parcial sobre la asignación activa existe porque dos coordinadores pueden asignar a la vez (RN-02); no sustituye la autorización ni protege contra otro sistema que asigne casos.

## 12. Vertical slice, criterios de aceptación y Definition of Done

**Objetivo de la iteración.** Que un estudiante sintético envíe una solicitud, el coordinador de asesoría la clasifique y la asigne a un asesor disponible, el asesor registre una nota privada y una recomendación, y el estudiante vea la recomendación pero nunca la nota; con una asignación concurrente rechazada, un acceso no autorizado denegado y auditoría de cada paso.

```text
Estudiante → C-WEB → C-API (Casos → Asignación → Notas y Recomendaciones) → C-DB → vista del estudiante
                              ↳ Autorización en cada paso · Auditoría en la misma transacción
```

| Incluido | Diferido |
|---|---|
| Identidad simulada; envío y estados Draft → Submitted → Triage → Assigned → In Progress; asignación manual con control de disponibilidad; nota cifrada y recomendación; vista del estudiante; auditoría mínima; denegaciones | Ruteo automático por política; remisión completa; seguimiento; correo vía X-MAIL; refresco del SIS; paneles e informes; reapertura |

**Ajuste al plan de la Evaluación 1.** El Sprint 1 del backlog tiene US-001, US-005 y US-009. El slice también necesita US-006 (asignación manual), US-010, identidad simulada mínima (US-019) y auditoría mínima (hoy US-017 en el Sprint 3). El plan de sprints debe reflejarlo.

**Criterios de aceptación (Given / When / Then)**

*US-001 Enviar solicitud.*
`Given` un estudiante autenticado con una solicitud en borrador y campos obligatorios completos
`When` envía la solicitud
`Then` el caso queda en Submitted, con identificador único, visible para el estudiante, sin asesor asignado, con un evento de auditoría.

*US-006 y US-007 Asignar.*
`Given` un caso en Triage y un asesor disponible
`When` el coordinador de asesoría lo asigna con la versión actual del caso
`Then` el caso pasa a Assigned, existe una única asignación activa, el asesor recibe una notificación interna y hay un evento de auditoría.
`Given` un asesor marcado como no disponible
`When` el coordinador intenta asignarle el caso
`Then` se rechaza con `ADVISOR_UNAVAILABLE` y el caso no cambia.

*US-009 Notas privadas.*
`Given` un caso asignado a un asesor
`When` el asesor registra una nota
`Then` se guarda cifrada, el asesor asignado y la coordinación pueden leerla, y la auditoría no contiene el texto.
`Given` esa misma nota
`When` el estudiante, un asesor no asignado o un coordinador de programa intenta leerla directamente por la API
`Then` la respuesta es de denegación, sin ningún campo de la nota, y no se escribe nada.

*US-010 Recomendaciones.*
`Given` un caso en In Progress con una nota privada y una recomendación
`When` el estudiante consulta su caso
`Then` ve la recomendación, el estado y el asesor, y ninguna información de la nota.

*US-008 Remisión.*
`Given` un caso asignado y un asesor destino disponible
`When` el asesor saliente remite el caso con nota de transferencia
`Then` el caso pasa por Reassigned a Assigned con el nuevo asesor, el asesor saliente pierde acceso a las notas y el entrante accede a las previas.

*US-017 Auditoría.*
`Given` un caso con envío, asignación y reasignación
`When` el coordinador consulta el historial
`Then` aparecen actor, acción, fecha, antes y después y correlación de cada cambio, en orden.

**Definition of Done**

- Criterios de aceptación cumplidos y demostrables de extremo a extremo.
- Pruebas relevantes ejecutadas y resultado registrado (no solo diseñadas).
- Revisión de código por un compañero.
- Integrado en la rama compartida.
- Documentación de arquitectura actualizada si cambió una decisión, vista o contrato.
- Sin texto de notas en logs, auditoría ni mensajes de error.

## 13. Plan de pruebas

**Estado de todas: NOT EXECUTED.** Una prueba especificada no es una prueba aprobada. El resultado real se registra con comando, entorno y salida cuando se ejecute.

| ID | Qué prueba | Procedimiento resumido | Aserciones esperadas | Nivel |
|---|---|---|---|---|
| T-FUN-01 | Flujo del slice | Enviar, clasificar, asignar, anotar, recomendar y consultar como estudiante | Cada paso en el estado correcto; el estudiante ve la recomendación y no la nota | Integración de API |
| T-LIFE-01 | Transiciones | Matriz estado × acción × actor, incluidas transiciones no definidas | Solo las definidas en V-STATE; sin auditoría de éxito en las rechazadas | Unidad y API |
| T-CON-01 | Asignación concurrente | Dos peticiones coordinadas con la misma versión y conexiones independientes, repetidas | Una exitosa y una 412; nunca dos asignaciones activas | Concurrencia con la base real |
| T-ASG-01 | Asesor no disponible | Asignar a un asesor no disponible | `ADVISOR_UNAVAILABLE`; caso sin cambio | API |
| T-SEC-01 | Matriz de acceso a notas | Estudiante, otro asesor, coordinador de programa, sin sesión, asesor asignado, coordinador de asesoría | Solo los dos últimos leen; sin fugas; control positivo incluido | API directa |
| T-SEC-02 | Cifrado | Inspeccionar la base, logs, auditoría, errores y notificaciones tras escribir una nota | Texto cifrado en la base; sin texto legible en ninguna otra parte; llave ausente produce 503 | Inspección y API |
| T-SEC-03 | Peticiones forjadas | Enviar dueño, rol o estado falsos; saltarse CSRF; sesión expirada | Se ignoran o rechazan; transiciones intactas | API |
| T-AUD-01 | Auditoría | Ejecutar cada mutación aceptada y fallos antes del commit; consultar con actores permitidos y no permitidos | Evento por mutación con campos requeridos; sin éxito falso en rollback | Integración con la base |
| T-INT-01 | SIS caído | Detener el mock; abrir un caso; restaurar | Perfil desactualizado marcado; caso operable; caché se actualiza al volver | Fallo inyectado |
| T-INT-02 | Correo y worker | X-MAIL caído, worker detenido y reiniciado, reintentos agotados | Caso intacto; entrega recuperable; estado visible | Fallo inyectado |
| T-CONTRACT-01 | Contrato del SIS | Respuestas con esquema inválido, id distinto, revisión antigua | Rechazadas o descartadas; sin retroceso del caché | Contrato |
| T-POL-01 | Política versionada | Cambiar la regla de ruteo; enrutar casos nuevos y comparar con uno antiguo | Ruteo nuevo sin tocar el evaluador; el caso antiguo conserva su versión | Unidad e integración |
| T-ARCH-01 | Dependencias | Revisar importaciones | El dominio no importa HTTP, SQL ni adaptadores | Verificación de arquitectura |
| T-FUN-03 | Informes | Consultar carga, demanda, tiempos y vencidos con datos sintéticos | Valores coherentes con los casos; sin campos no autorizados | Integración |
| T-PERF-01 | Rendimiento | Carga declarada de QS-07 | p95 y errores reportados con recursos reales | Rendimiento |
| T-UX-01 | Interpretación del estado | Cinco participantes con escenarios sintéticos | Al menos 4 de 5 aciertan antes de afirmar el objetivo | Estudio formativo pequeño |

## 14. Riesgos, supuestos y trabajo derivado

**Riesgos de la Evaluación 1 y su estado**

| ID | Riesgo | Estado frente al diseño |
|---|---|---|
| R-001 | Cambian políticas o requisitos | Mitigado en diseño por ADR-004 |
| R-002 | SIS simulado inestable | Mitigado en diseño por ADR-006 |
| R-004 | Crece el alcance de citas | Contenido por CL-007: solo registro de seguimiento |
| R-005 | Equipo sin experiencia en cifrado | Mitigado en diseño por ADR-002; falta la prueba técnica en el Sprint 1 |

**Riesgos nuevos**

| ID | Riesgo | Responsable (rol) | Acción |
|---|---|---|---|
| R-008 | Pérdida o exposición de la llave de cifrado deja notas ilegibles o expuestas | Arquitecto, Líder de Calidad | Secreto inyectado, `key_id` para rotación, procedimiento documentado; T-SEC-02 |
| R-009 | Un administrador de base de datos puede alterar la auditoría; el permiso de solo inserción de la aplicación no lo impide | Servicios de TI | Riesgo residual reconocido; evaluar controles independientes si se exige cumplimiento fuerte |
| R-010 | Un solo host y una base de datos son un punto único de falla | Líder Técnico | Aceptado para el semestre; documentar recuperación |
| R-011 | La regla de acceso a notas al reasignar no está validada | Product Manager | Validar con el coordinador de asesoría |
| R-012 | Inconsistencias de la Evaluación 1 sin cerrar (CL-005, reapertura, ASM-03) | Product Manager | Resolver con el cliente o dejar registradas como supuestos |
| R-013 | Los límites entre módulos se erosionan | Arquitecto | T-ARCH-01 y revisión de código |

**Supuestos que cambian o se agregan**

| ID | Supuesto | Estado |
|---|---|---|
| ASM-03 (modificado) | AES-256-GCM en la aplicación en lugar de cifrado a nivel de registro en la base | Pendiente de confirmar con TI |
| ASM-05 (nuevo) | No se requiere buscar texto dentro de las notas | Por validar con asesores |
| ASM-06 (nuevo) | DH-01 es el único origen de asignaciones de casos | Por validar con la coordinación |
| ASM-01, ASM-02, ASM-04 | Sin cambios de fondo; ASM-04 se interpreta como "visible al consultar" | Vigentes |

**Trabajo derivado para el backlog**

| Trabajo | Razón | Responsable (rol) | Evidencia de cierre |
|---|---|---|---|
| Ajustar el plan de sprints al vertical slice | Sección 12 | Product Manager | Backlog actualizado |
| Cerrar CL-005, reapertura y visibilidad al reasignar | Sección 2, R-011, R-012 | Product Manager | Respuesta del cliente registrada |
| Prueba técnica del cifrado | R-005, R-008, T-SEC-02 | Arquitecto | Resultado de T-SEC-02 |
| Prueba de asignación concurrente | QS-03, T-CON-01 | Backend | Resultado de T-CON-01 |
| Verificar la coherencia entre vistas y textos antes de entregar | Nombres canónicos | Todo el equipo | Revisión cruzada |

## 15. Estado del paquete: diseño, implementación y validación

Una vista o un contrato especifica un comportamiento; no demuestra que exista. El equipo debe completar la columna de implementación con su estado real antes de entregar.

| Preocupación | Diseño | Implementación | Validación |
|---|---|---|---|
| Envío, clasificación y asignación | Documentado (V-PROC, V-STATE, V-DATA, ADR-001) | [Completar en la Implementación] | T-FUN-01, T-LIFE-01, T-CON-01: NOT EXECUTED |
| Confidencialidad de notas | Documentado (ADR-002, ADR-003, V-COMP-NOTAS) | [Completar en la Implementación] | T-SEC-01, T-SEC-02, T-SEC-03: NOT EXECUTED |
| Auditoría | Documentado (RN-08, V-DATA) | [Completar en la Implementación] | T-AUD-01: NOT EXECUTED |
| Notificaciones y correo | Documentado (ADR-005) | [Completar en la Implementación] | T-INT-02: NOT EXECUTED |
| SIS simulado y caché | Documentado (ADR-006) | [Completar en la Implementación] | T-INT-01, T-CONTRACT-01: NOT EXECUTED |
| Política de ruteo | Documentado (ADR-004) | [Completar en la Implementación] | T-POL-01: NOT EXECUTED |
| Informes | Módulo definido en V-COMP | [Completar en la Implementación] | T-FUN-03, T-PERF-01: NOT EXECUTED |

**Preguntas de revisión y dónde se responden**

| Pregunta | Respuesta |
|---|---|
| ¿La arquitectura responde al problema real? | Secciones 1 y 4; V-CTX |
| ¿Se compararon alternativas importantes? | Sección 6 y ADR-001 |
| ¿Cada vista responde a su audiencia y todas describen el mismo sistema? | Nombres canónicos; Parte B |
| ¿Están diseñados los escenarios difíciles? | Secciones 5 y 9 |
| ¿La validación es relevante? | Secciones 12 y 13 |
| ¿Las afirmaciones están respaldadas con honestidad? | Sección 15: NOT EXECUTED donde corresponde |
| ¿Se puede trazar un requisito hasta su prueba y de vuelta? | Sección 11 |

**Preparación de la defensa.** Cualquier integrante debe poder explicar una de estas cadenas sin leer: la fuga de notas (US-009 → SC-02 → AD-01 → QS-01 → módulos → ADR-002/003 → T-SEC), la asignación concurrente (US-006 → SC-03 → AD-02 → QS-03 → ADR-001 → T-CON-01), y por qué se eligió un monolito modular frente a microservicios (sección 6 y ADR-001), incluyendo cuándo se reconsideraría.
