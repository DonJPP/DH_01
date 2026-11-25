"""Consultas de Reportes (US-015, US-016).

Solo lectura y acotadas. No escriben datos de negocio, por eso no abren
transaccion de escritura ni pasan por la Unit of Work para mutar nada.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from dh01.application.authz.policy import Operation, Principal, authorize
from dh01.domain.case.states import CaseState
from dh01.infrastructure.db import models as m

OPEN_STATES = (
    str(CaseState.SUBMITTED),
    str(CaseState.TRIAGE),
    str(CaseState.ASSIGNED),
    str(CaseState.IN_PROGRESS),
    str(CaseState.MORE_INFO),
    str(CaseState.REASSIGNED),
)


class ReportsService:
    def __init__(self, uow_factory) -> None:
        self._uow_factory = uow_factory

    def workload(self, principal: Principal) -> list[dict]:
        """Carga por asesor: casos abiertos con asignacion activa."""
        authorize(principal, Operation.REPORTS_READ)
        with self._uow_factory() as uow:
            stmt = (
                select(
                    m.UserAccountRow.user_id,
                    m.UserAccountRow.full_name,
                    m.UserAccountRow.available,
                    func.count(m.CaseRow.case_id),
                )
                .select_from(m.UserAccountRow)
                .outerjoin(
                    m.CaseAssignmentRow,
                    (m.CaseAssignmentRow.advisor_id == m.UserAccountRow.user_id)
                    & (m.CaseAssignmentRow.ended_at.is_(None)),
                )
                .outerjoin(
                    m.CaseRow,
                    (m.CaseRow.case_id == m.CaseAssignmentRow.case_id)
                    & m.CaseRow.state.in_(OPEN_STATES),
                )
                .where(m.UserAccountRow.role == "ADVISOR")
                .group_by(m.UserAccountRow.user_id)
                .order_by(m.UserAccountRow.full_name)
            )
            return [
                {
                    "advisor_id": uid,
                    "full_name": name,
                    "available": bool(available),
                    "open_cases": count,
                }
                for uid, name, available, count in uow.session.execute(stmt)
            ]

    def demand_by_topic(self, principal: Principal) -> list[dict]:
        authorize(principal, Operation.REPORTS_READ)
        with self._uow_factory() as uow:
            stmt = (
                select(
                    m.TopicRow.topic_id,
                    m.TopicRow.name,
                    func.count(m.CaseRow.case_id),
                )
                .select_from(m.TopicRow)
                .outerjoin(m.CaseRow, m.CaseRow.topic_id == m.TopicRow.topic_id)
                .group_by(m.TopicRow.topic_id)
                .order_by(func.count(m.CaseRow.case_id).desc())
            )
            return [
                {"topic_id": tid, "name": name, "cases": count}
                for tid, name, count in uow.session.execute(stmt)
            ]

    def state_distribution(self, principal: Principal) -> list[dict]:
        authorize(principal, Operation.REPORTS_READ)
        with self._uow_factory() as uow:
            stmt = (
                select(m.CaseRow.state, func.count(m.CaseRow.case_id))
                .group_by(m.CaseRow.state)
                .order_by(m.CaseRow.state)
            )
            return [
                {"state": state, "cases": count}
                for state, count in uow.session.execute(stmt)
            ]

    def operational_metrics(self, principal: Principal, *, overdue_days: int) -> dict:
        authorize(principal, Operation.REPORTS_READ)
        # La base guarda las fechas sin zona horaria, en UTC.
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        cutoff = now - timedelta(days=overdue_days)
        audit = m.AuditEventRow
        submitted = (
            select(audit.case_id, func.min(audit.occurred_at).label("at"))
            .where(audit.action == "CASE_SUBMIT")
            .group_by(audit.case_id)
            .subquery()
        )
        resolved = (
            select(audit.case_id, func.max(audit.occurred_at).label("at"))
            .where(audit.action == "CASE_RESOLVE")
            .group_by(audit.case_id)
            .subquery()
        )
        case = m.CaseRow
        resolution_times = (
            select(submitted.c.at, resolved.c.at)
            .select_from(case)
            .join(submitted, submitted.c.case_id == case.case_id)
            .join(resolved, resolved.c.case_id == case.case_id)
            .where(case.state.in_((CaseState.RESOLVED, CaseState.CLOSED)))
            .where(resolved.c.at >= submitted.c.at)
        )
        overdue_cases = (
            select(case.case_id, case.state, submitted.c.at)
            .join(submitted, submitted.c.case_id == case.case_id)
            .where(case.state.in_(OPEN_STATES), submitted.c.at <= cutoff)
            .where(
                ~select(audit.audit_id)
                .where(audit.case_id == case.case_id, audit.action == "CASE_START_WORK")
                .exists()
            )
            .order_by(submitted.c.at, case.case_id)
        )
        with self._uow_factory() as uow:
            active_count = uow.session.scalar(
                select(func.count()).select_from(case).where(case.state.in_(OPEN_STATES))
            )
            total_seconds = 0.0
            resolved_count = 0
            for start, end in uow.session.execute(resolution_times):
                total_seconds += (end - start).total_seconds()
                resolved_count += 1
            overdue = [
                {
                    "case_id": case_id,
                    "state": state,
                    "submitted_at": start.replace(tzinfo=timezone.utc).isoformat(),
                    "elapsed_days": (now - start).days,
                }
                for case_id, state, start in uow.session.execute(overdue_cases)
            ]
        return {
            "active_count": active_count,
            "resolved_count": resolved_count,
            "average_resolution_hours": (
                round(total_seconds / (3600 * resolved_count), 2)
                if resolved_count else None
            ),
            "overdue_after_days": overdue_days,
            "overdue_count": len(overdue),
            "overdue_cases": overdue,
        }
