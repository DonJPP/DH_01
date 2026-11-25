# ADR-001 · Monolito modular con worker y base de datos relacional

| Campo | Valor |
|---|---|
| Estado | **Aceptada** · refinada tras la implementación |
| Fecha de la decisión | Evaluación 2 |
| Fecha de esta revisión | 2026-11-09 |
| Responsable | Arquitecto del equipo |
| Drivers | AD-02 integridad del ciclo de vida, AD-03 historial auditable, AD-06 factibilidad semestral |

## Contexto

Un semestre, un equipo de tres personas, escala modesta y una oficina con poco
personal técnico. Asignar un caso, cambiar su estado, auditar el cambio y encolar
la notificación deben ocurrir juntos o no ocurrir.

## Decisión

Un backend modular en un solo proceso, con los módulos de negocio de la vista
V-COMP (Casos, Asignación y Derivación, Notas y Recomendaciones, Seguimiento,
Notificaciones, Reportes), servicios transversales de Autorización y Auditoría,
puertos de integración, una base de datos relacional y un worker de la misma
versión para el correo y el refresco del SIS.

## Cómo se materializó

La estructura de paquetes de `src/dh01/` reproduce la vista: un paquete por módulo,
en cuatro capas con las dependencias apuntando hacia el dominio.

```
src/dh01/
├── domain/          reglas e invariantes; no importa HTTP, SQL ni adaptadores
├── application/     casos de uso, autorización, puertos, frontera transaccional
├── infrastructure/  repositorios SQL, cifrado, adaptadores simulados
├── interfaces/      routers HTTP, traducción de errores, raíz de composición, consola web
└── worker/          proceso aparte: outbox y caché del SIS
```

La frontera transaccional es `infrastructure/db/unit_of_work.py`. Un caso de uso
abre una Unit of Work, muta, audita, encola y confirma; si algo falla, nada se
confirma.

## Lo que cambió respecto del diseño

- **Refinamiento (D-01).** El control de concurrencia resultó ser más estructural
  de lo que el ADR original dejaba ver y se extrajo a [ADR-007](ADR-007-concurrencia-con-version-de-caso.md).
- **Refinamiento (D-03).** `Case.apply()` devuelve el estado anterior porque la
  auditoría lo necesita para reconstruir el historial.
- **Entorno (D-02).** La base relacional concreta es SQLite en archivo, no
  PostgreSQL. Ver `../divergencias.md`.

## Consecuencias observadas

**A favor.** Una sola transacción cubre caso, asignación, auditoría y outbox, y eso
se prueba con una base real sin infraestructura adicional. La suite completa corre
en menos de siete segundos, lo que mantiene el ciclo de trabajo corto.

**En contra.** No hay escalado ni despliegue independiente por módulo. Un fallo del
host o de la base interrumpe el servicio (R-010, aceptado para el semestre). Los
límites entre módulos se erosionan si nadie los vigila: por eso existe T-ARCH-01.

## Verificación

| Prueba | Qué demuestra | Resultado |
|---|---|---|
| T-ARCH-01 | El dominio no importa HTTP, SQL ni adaptadores; la aplicación no importa FastAPI | **Aprobada** |
| T-AUD-01 | Mutación y auditoría se confirman o se revierten juntas | **Aprobada** |
| T-CON-01 | Dos asignaciones simultáneas dejan una sola asignación activa | **Aprobada** |

## Cuándo reconsiderar

Cuando aparezcan equipos independientes por dominio, cuando Reportes necesite una
escala distinta del resto, o ante una integración productiva con el SIS. Los
primeros candidatos a extraer siguen siendo Notificaciones y Reportes: el primero
ya está desacoplado por el outbox y el segundo solo lee.
