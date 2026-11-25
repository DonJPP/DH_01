"""Resolucion de la relacion entre un actor y un caso.

Vive en la capa de aplicacion porque necesita consultar la asignacion activa,
pero no decide nada: solo entrega el dato con el que la politica de
autorizacion toma la decision.
"""

from __future__ import annotations

from dh01.application.authz.policy import CaseContext, Principal
from dh01.domain.case.entities import Case
from dh01.domain.shared.roles import CaseRelation, Role


def resolve_relation(uow, principal: Principal, case: Case) -> CaseRelation:
    if principal.role is Role.STUDENT:
        return (
            CaseRelation.OWNER
            if case.opened_by == principal.user_id
            else CaseRelation.NONE
        )

    if principal.role is Role.ADVISOR:
        active = uow.assignments.active_for_case(case.case_id)
        if active and active.advisor_id == principal.user_id:
            return CaseRelation.ASSIGNED_ADVISOR
        if uow.assignments.was_advisor_of(case.case_id, principal.user_id):
            # Asesor saliente: conserva visibilidad del caso pero pierde el
            # acceso a las notas (decision 5 de la seccion 2).
            return CaseRelation.PREVIOUS_ADVISOR
        return CaseRelation.NONE

    if principal.role is Role.PROGRAM_COORDINATOR and principal.program_id:
        profile = uow.sis.profile_for(case.student_id)
        if profile and profile.get("program_id") == principal.program_id:
            return CaseRelation.SAME_PROGRAM

    return CaseRelation.NONE


def build_context(uow, principal: Principal, case: Case) -> CaseContext:
    return CaseContext(
        case_id=case.case_id,
        state=case.state,
        relation=resolve_relation(uow, principal, case),
    )
