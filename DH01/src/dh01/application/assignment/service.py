"""Servicio de Asignacion y Derivacion.

Concentra las dos operaciones que compiten por el mismo recurso: asignar y
remitir. Las dos cierran la asignacion anterior y abren una nueva dentro de la
misma transaccion, y las dos dependen del indice unico parcial de la base para
que RN-02 no se pueda violar ni siquiera con dos coordinadores simultaneos.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError

from dh01.application.authz.policy import Operation, Principal, authorize
from dh01.application.context import build_context
from dh01.domain.assignment.entities import CaseAssignment, Referral
from dh01.domain.assignment.routing import (
    ManualOnlyStrategy,
    ProgramThenTopicStrategy,
    RoutingRequest,
)
from dh01.domain.case.states import CaseAction
from dh01.domain.shared.errors import (
    NotFound,
    ValidationFailed,
    VersionConflict,
)
from dh01.infrastructure.db.repositories import new_id

_STRATEGIES = {
    ProgramThenTopicStrategy.name: ProgramThenTopicStrategy(),
    ManualOnlyStrategy.name: ManualOnlyStrategy(),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AssignmentService:
    def __init__(self, uow_factory) -> None:
        self._uow_factory = uow_factory

    def suggest_advisor(self, principal: Principal, case_id: str) -> dict | None:
        """US-006: sugerencia de ruteo automatico segun la politica vigente."""
        with self._uow_factory() as uow:
            case = uow.cases.get(case_id)
            if case is None:
                raise NotFound("El caso no existe.", detail={"case_id": case_id})
            authorize(
                principal, Operation.CASE_ASSIGN, build_context(uow, principal, case)
            )
            policy = uow.policies.current()
            if policy is None:
                return None
            strategy = _STRATEGIES.get(
                uow.policies.strategy_name(), ManualOnlyStrategy()
            )
            profile = uow.sis.profile_for(case.student_id)
            advisor = strategy.suggest(
                policy,
                RoutingRequest(
                    program_id=profile["program_id"] if profile else None,
                    topic_id=case.topic_id,
                ),
                uow.assignments.available_advisors(),
            )
            if advisor is None:
                return None
            return {
                "advisor_id": advisor.user_id,
                "full_name": advisor.full_name,
                "policy_version": policy.policy_version,
                "strategy": strategy.name,
            }

    def assign(
        self,
        principal: Principal,
        case_id: str,
        advisor_id: str,
        *,
        expected_version: int | None,
        correlation_id: str | None = None,
    ) -> dict:
        """US-006 / US-007. Transicion TRIAGE|REASSIGNED -> ASSIGNED."""
        with self._uow_factory() as uow:
            case = uow.cases.get_for_update(case_id)
            if case is None:
                raise NotFound("El caso no existe.", detail={"case_id": case_id})
            authorize(
                principal, Operation.CASE_ASSIGN, build_context(uow, principal, case)
            )
            case.ensure_version(expected_version)

            advisor = uow.assignments.advisor(advisor_id)
            if advisor is None:
                raise NotFound(
                    "El asesor indicado no existe.", detail={"advisor_id": advisor_id}
                )
            advisor.ensure_available()

            previous = case.apply(
                CaseAction.ASSIGN,
                actor_role=principal.role,
                relation=build_context(uow, principal, case).relation,
            )
            policy = uow.policies.current()
            if policy is not None and case.policy_version is None:
                # El caso recuerda con que version de politica se enruto
                # (ADR-004), para que un cambio posterior no reescriba la
                # historia de los casos ya atendidos.
                case.policy_version = policy.policy_version

            uow.cases.save(case)
            uow.assignments.close_active(case_id, at=_now())
            try:
                uow.assignments.open_assignment(
                    CaseAssignment(
                        assignment_id=new_id("ASG"),
                        case_id=case_id,
                        advisor_id=advisor_id,
                        assigned_by=principal.user_id,
                        assigned_at=_now(),
                    )
                )
            except IntegrityError as exc:
                # El indice unico parcial rechazo una segunda asignacion
                # activa. Se traduce al mismo conflicto de version que ve el
                # perdedor de una carrera (QS-03).
                uow.rollback()
                raise VersionConflict(
                    "Otro coordinador asigno este caso primero.",
                    detail={"case_id": case_id},
                ) from exc

            uow.audit.record(
                case_id=case_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="CASE_ASSIGNED",
                before_after={
                    "before": {"state": str(previous)},
                    "after": {"state": str(case.state), "advisor_id": advisor_id},
                },
                correlation_id=correlation_id,
            )
            uow.notifications.push_inbox(
                recipient_id=advisor_id,
                case_id=case_id,
                type_="CASE_ASSIGNED",
                summary=f"Se le asigno el caso {case_id}.",
            )
            uow.notifications.enqueue_mail(
                case_id=case_id,
                event_type="CaseAssigned",
                payload={"newState": str(case.state)},
                destination=f"advisor-ref-{advisor_id}",
                correlation_id=correlation_id,
            )
            uow.commit()
            return {
                "case_id": case_id,
                "state": str(case.state),
                "row_version": case.row_version,
                "advisor_id": advisor_id,
                "policy_version": case.policy_version,
            }

    def refer(
        self,
        principal: Principal,
        case_id: str,
        *,
        to_target: str,
        transfer_note: str,
        expected_version: int | None,
        correlation_id: str | None = None,
    ) -> dict:
        """US-008. RN-07: sin nota de transferencia no hay remision."""
        Referral.validate_note(transfer_note)
        with self._uow_factory() as uow:
            case = uow.cases.get_for_update(case_id)
            if case is None:
                raise NotFound("El caso no existe.", detail={"case_id": case_id})
            context = build_context(uow, principal, case)
            authorize(principal, Operation.CASE_REFER, context)
            case.ensure_version(expected_version)

            previous = case.apply(
                CaseAction.REFER, actor_role=principal.role, relation=context.relation
            )
            uow.cases.save(case)
            uow.assignments.close_active(case_id, at=_now())
            uow.assignments.add_referral(
                Referral(
                    referral_id=new_id("REF"),
                    case_id=case_id,
                    from_user=principal.user_id,
                    to_target=to_target,
                    transfer_note=transfer_note,
                    created_at=_now(),
                )
            )
            uow.audit.record(
                case_id=case_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="CASE_REFERRED",
                before_after={
                    "before": {"state": str(previous)},
                    "after": {"state": str(case.state), "to_target": to_target},
                },
                correlation_id=correlation_id,
            )
            uow.commit()
            return {
                "case_id": case_id,
                "state": str(case.state),
                "row_version": case.row_version,
                "to_target": to_target,
            }

    def set_availability(
        self, principal: Principal, advisor_id: str, available: bool
    ) -> dict:
        """Disponibilidad del asesor, gestionada por la coordinacion.

        Decision 8 de la seccion 2: no existe un rol de administrador aparte.
        """
        from dh01.domain.shared.roles import Role

        if principal.role not in {Role.ADVISING_COORDINATOR, Role.IT_SERVICES}:
            from dh01.domain.shared.errors import AccessDenied

            raise AccessDenied("Solo la coordinacion gestiona la disponibilidad.")

        with self._uow_factory() as uow:
            from dh01.infrastructure.db import models as m

            row = uow.session.get(m.UserAccountRow, advisor_id)
            if row is None or row.role != Role.ADVISOR:
                raise NotFound(
                    "El asesor indicado no existe.", detail={"advisor_id": advisor_id}
                )
            row.available = available
            uow.commit()
            return {"advisor_id": advisor_id, "available": available}

    def list_advisors(self, principal: Principal) -> list[dict]:
        from dh01.domain.shared.roles import Role

        if principal.role not in {
            Role.ADVISING_COORDINATOR,
            Role.IT_SERVICES,
            Role.PROGRAM_COORDINATOR,
        }:
            from dh01.domain.shared.errors import AccessDenied

            raise AccessDenied("Solo la coordinacion consulta la lista de asesores.")

        with self._uow_factory() as uow:
            from sqlalchemy import select

            from dh01.infrastructure.db import models as m

            rows = uow.session.scalars(
                select(m.UserAccountRow)
                .where(m.UserAccountRow.role == Role.ADVISOR)
                .order_by(m.UserAccountRow.full_name)
            )
            return [
                {
                    "advisor_id": r.user_id,
                    "full_name": r.full_name,
                    "program_id": r.program_id,
                    "available": r.available,
                }
                for r in rows
            ]
