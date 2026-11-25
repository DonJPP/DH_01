"""C-WORKER: despacho del outbox y refresco del cache del SIS (ADR-005, ADR-006).

El worker vive fuera de la transaccion de negocio. Reclama entregas
pendientes, llama a X-MAIL y registra el resultado. Si X-MAIL esta caido, la
entrega queda en reintento y el caso no se ve afectado (RN-09).

No hay garantia de "exactamente una vez": el destino puede recibir un aviso
repetido si el worker cae despues de enviar y antes de marcar. Eso esta
declarado en las limitaciones del README.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from dh01.domain.shared.errors import DependencyUnavailable
from dh01.infrastructure.db import models as m

MAX_ATTEMPTS = 5
BACKOFF_SECONDS = (5, 15, 60, 300)


@dataclass(frozen=True, slots=True)
class DispatchReport:
    claimed: int
    delivered: int
    retried: int
    exhausted: int


def _backoff(attempt: int) -> timedelta:
    index = min(attempt, len(BACKOFF_SECONDS) - 1)
    return timedelta(seconds=BACKOFF_SECONDS[index])


def dispatch_pending(container, *, limit: int = 50, now: datetime | None = None) -> DispatchReport:
    now = now or datetime.now(timezone.utc)
    delivered = retried = exhausted = 0

    with container.uow() as uow:
        session = uow.session
        pending = list(
            session.scalars(
                select(m.DeliveryRow)
                .where(
                    m.DeliveryRow.state.in_(("PENDING", "RETRY")),
                    m.DeliveryRow.next_attempt_at <= now,
                )
                .order_by(m.DeliveryRow.next_attempt_at)
                .limit(limit)
            )
        )
        claimed = len(pending)

        for delivery in pending:
            event = session.get(m.OutboxEventRow, delivery.event_id)
            if event is None:
                delivery.state = "FAILED"
                delivery.last_error = "El evento de origen no existe."
                exhausted += 1
                continue

            delivery.attempt_count += 1
            try:
                container.mail_gateway.send(
                    delivery.destination, event.event_type, event.case_id
                )
            except DependencyUnavailable as exc:
                if delivery.attempt_count >= MAX_ATTEMPTS:
                    delivery.state = "FAILED_HELD"
                    delivery.last_error = exc.message[:200]
                    exhausted += 1
                else:
                    delivery.state = "RETRY"
                    delivery.last_error = exc.message[:200]
                    delivery.next_attempt_at = now + _backoff(delivery.attempt_count)
                    retried += 1
            else:
                delivery.state = "SENT"
                delivery.last_error = None
                delivered += 1

        uow.commit()

    return DispatchReport(
        claimed=claimed, delivered=delivered, retried=retried, exhausted=exhausted
    )


def refresh_sis_cache(container, *, student_ids: list[str] | None = None) -> dict:
    """Refresco programado del cache de perfiles.

    Si el SIS no responde, el perfil guardado se marca como desactualizado
    pero no se borra: el caso sigue operable con el ultimo dato conocido.
    """
    refreshed, stale, skipped = 0, 0, 0

    with container.uow() as uow:
        session = uow.session
        rows = list(session.scalars(select(m.StudentProfileCacheRow)))
        targets = [r for r in rows if not student_ids or r.student_id in student_ids]

        for row in targets:
            try:
                profile = container.sis_client.fetch(row.student_id)
            except DependencyUnavailable:
                row.stale = True
                stale += 1
                continue

            if profile.source_revision < row.source_revision:
                # ADR-006: una revision mas vieja que la guardada se descarta.
                skipped += 1
                continue

            row.program_id = profile.program_id
            row.academic_summary = profile.academic_summary
            row.source_revision = profile.source_revision
            row.fetched_at = datetime.now(timezone.utc)
            row.stale = False
            refreshed += 1

        uow.commit()

    return {"refreshed": refreshed, "marked_stale": stale, "skipped_older": skipped}
