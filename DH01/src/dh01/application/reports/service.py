"""Consultas de Reportes (US-015, US-016).

Solo lectura y acotadas. No escriben datos de negocio, por eso no abren
transaccion de escritura ni pasan por la Unit of Work para mutar nada.
"""

from __future__ import annotations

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
                    func.count(m.CaseAssignmentRow.assignment_id),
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
