"""Servicio de Casos.

Orquesta los casos de uso del ciclo de vida. Cada metodo abre la transaccion,
autoriza, aplica la regla de dominio, audita y confirma. Si algo falla no se
confirma nada, incluida la auditoria (RN-08).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from dh01.application.authz.policy import Operation, Principal, authorize
from dh01.application.context import build_context
from dh01.domain.case.entities import Case
from dh01.domain.case.states import CaseAction, CaseState
from dh01.domain.shared.errors import NotFound, ValidationFailed
from dh01.domain.shared.roles import CaseRelation
from dh01.infrastructure.db.repositories import new_id


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class DraftInput:
    title: str
    description: str
    topic_id: str | None = None


class CaseService:
    def __init__(self, uow_factory) -> None:
        self._uow_factory = uow_factory

    # ---- creacion y edicion --------------------------------------------

    def create_draft(
        self, principal: Principal, data: DraftInput, *, correlation_id: str | None = None
    ) -> Case:
        authorize(principal, Operation.CASE_CREATE)
        with self._uow_factory() as uow:
            case = Case(
                case_id=new_id("C"),
                student_id=principal.user_id,
                opened_by=principal.user_id,
                title=data.title,
                description=data.description,
                topic_id=data.topic_id,
                state=CaseState.DRAFT,
                row_version=0,
            )
            case.validate_draft_content()
            uow.cases.add(case)
            uow.audit.record(
                case_id=case.case_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="CASE_DRAFT_CREATED",
                before_after={"after": {"state": str(case.state)}},
                correlation_id=correlation_id,
            )
            uow.commit()
            return case

    def edit_draft(
        self,
        principal: Principal,
        case_id: str,
        data: DraftInput,
        *,
        expected_version: int | None,
        correlation_id: str | None = None,
        clear_topic: bool = False,
    ) -> Case:
        with self._uow_factory() as uow:
            case = self._load(uow, case_id)
            authorize(
                principal,
                Operation.CASE_EDIT_DRAFT,
                build_context(uow, principal, case),
            )
            case.ensure_editable()
            case.ensure_version(expected_version)

            before = {"title": case.title, "topic_id": case.topic_id}
            case.title = data.title
            case.description = data.description
            case.topic_id = None if clear_topic else (data.topic_id or case.topic_id)
            case.validate_draft_content()
            case.row_version += 1
            uow.cases.save(case)
            uow.audit.record(
                case_id=case.case_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="CASE_DRAFT_EDITED",
                before_after={
                    "before": before,
                    "after": {"title": case.title, "topic_id": case.topic_id},
                },
                correlation_id=correlation_id,
            )
            uow.commit()
            return case

    # ---- transiciones ---------------------------------------------------

    def transition(
        self,
        principal: Principal,
        case_id: str,
        action: CaseAction,
        *,
        expected_version: int | None = None,
        topic_id: str | None = None,
        resolution_category: str | None = None,
        info_message: str | None = None,
        correlation_id: str | None = None,
    ) -> Case:
        """Punto unico para las transiciones que no mueven asignaciones.

        Asignar y remitir viven en el servicio de Asignacion porque ademas
        tocan la asignacion activa.
        """
        with self._uow_factory() as uow:
            case = self._load(uow, case_id, for_update=True)
            context = build_context(uow, principal, case)
            operation = (
                Operation.CASE_TRIAGE
                if action is CaseAction.TRIAGE
                else Operation.CASE_TRANSITION
            )
            authorize(principal, operation, context)
            case.ensure_version(expected_version)

            if action is CaseAction.TRIAGE:
                if not topic_id:
                    raise ValidationFailed(
                        "Clasificar el caso exige indicar un tema."
                    )
                case.topic_id = topic_id
            if action is CaseAction.RESOLVE:
                if not resolution_category:
                    raise ValidationFailed(
                        "Debe indicar una categoria de resolucion para cerrar el caso."
                    )
                case.set_resolution_category(resolution_category)

            previous = case.apply(
                action, actor_role=principal.role, relation=context.relation
            )
            uow.cases.save(case)

            if action in {CaseAction.REQUEST_INFO, CaseAction.PROVIDE_INFO}:
                content = (info_message or "").strip()
                if not 1 <= len(content) <= 4000:
                    raise ValidationFailed("Ingrese un mensaje de entre 1 y 4000 caracteres.")
                uow.cases.add_info_message(
                    case_id=case.case_id,
                    case_version=case.row_version,
                    action=str(action),
                    author_id=principal.user_id,
                    content=content,
                )

            if action in {CaseAction.CANCEL, CaseAction.DISCARD}:
                uow.assignments.close_active(case.case_id, at=_now())

            uow.audit.record(
                case_id=case.case_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action=f"CASE_{action}",
                before_after={
                    "before": {"state": str(previous)},
                    "after": {"state": str(case.state)},
                },
                correlation_id=correlation_id,
            )
            self._notify_transition(uow, case, action, previous, correlation_id)
            uow.commit()
            return case

    @staticmethod
    def _notify_transition(uow, case: Case, action, previous, correlation_id) -> None:
        """Avisos derivados de una transicion.

        El correo no se envia aqui: se registra en el outbox dentro de la misma
        transaccion y lo entrega el worker (ADR-005). Por eso una caida de
        X-MAIL no deshace la resolucion del caso (RN-09).
        """
        if action is CaseAction.SUBMIT:
            uow.notifications.enqueue_mail(
                case_id=case.case_id,
                event_type="CaseSubmitted",
                payload={"newState": str(case.state)},
                destination=f"student-ref-{case.student_id}",
                correlation_id=correlation_id,
            )
        if action is CaseAction.REQUEST_INFO:
            uow.notifications.push_inbox(
                recipient_id=case.opened_by,
                case_id=case.case_id,
                type_="CASE_INFO_REQUESTED",
                summary="Su asesor solicito informacion adicional.",
            )
        if action is CaseAction.PROVIDE_INFO:
            active = uow.assignments.active_for_case(case.case_id)
            if active:
                uow.notifications.push_inbox(
                    recipient_id=active.advisor_id,
                    case_id=case.case_id,
                    type_="CASE_INFO_PROVIDED",
                    summary="El estudiante respondio a la solicitud de informacion.",
                )
        if action is CaseAction.RESOLVE:
            uow.notifications.push_inbox(
                recipient_id=case.opened_by,
                case_id=case.case_id,
                type_="CASE_RESOLVED",
                summary="Su caso fue resuelto. Revise las recomendaciones.",
            )
            uow.notifications.enqueue_mail(
                case_id=case.case_id,
                event_type="CaseResolved",
                payload={
                    "newState": str(case.state),
                    "resolutionCategory": case.resolution_category,
                },
                destination=f"student-ref-{case.student_id}",
                correlation_id=correlation_id,
            )

    # ---- lecturas --------------------------------------------------------

    def get_case_view(self, principal: Principal, case_id: str) -> dict:
        """Vista del caso.

        Nunca incluye notas privadas, ni siquiera para el asesor asignado: las
        notas se piden por su propio endpoint, que vuelve a autorizar.
        """
        with self._uow_factory() as uow:
            case = self._load(uow, case_id)
            context = build_context(uow, principal, case)
            authorize(principal, Operation.CASE_READ, context)

            active = uow.assignments.active_for_case(case_id)
            recommendations = uow.recommendations.list_for_case(case_id)
            follow_ups = uow.follow_ups.list_for_case(case_id)
            profile = uow.sis.profile_for(case.student_id)

            return {
                "case_id": case.case_id,
                "title": case.title,
                "description": case.description,
                "state": str(case.state),
                "topic_id": case.topic_id,
                "student_id": case.student_id,
                "row_version": case.row_version,
                "resolution_category": case.resolution_category,
                "policy_version": case.policy_version,
                "created_at": case.created_at.isoformat() if case.created_at else None,
                "assigned_advisor_id": active.advisor_id if active else None,
                "relation": str(context.relation),
                "info_messages": (
                    uow.cases.list_info_messages(case_id)
                    if context.relation in {CaseRelation.OWNER, CaseRelation.ASSIGNED_ADVISOR}
                    else []
                ),
                "recommendations": [
                    {
                        "rec_id": r.rec_id,
                        "author_id": r.author_id,
                        "content": r.content,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in recommendations
                ],
                "follow_ups": [
                    {
                        "followup_id": f.followup_id,
                        "proposed_at": f.proposed_at.isoformat(),
                        "modality": str(f.modality),
                        "status": str(f.status),
                        "note": f.note,
                    }
                    for f in follow_ups
                ],
                "student_profile": profile,
            }

    def list_cases(self, principal: Principal, *, state: str | None = None) -> list[dict]:
        authorize(principal, Operation.CASE_LIST)
        with self._uow_factory() as uow:
            cases = uow.cases.list_for_actor(
                actor_id=principal.user_id,
                role=principal.role,
                state=state,
                program_id=principal.program_id,
            )
            out = []
            for case in cases:
                active = uow.assignments.active_for_case(case.case_id)
                out.append(
                    {
                        "case_id": case.case_id,
                        "title": case.title,
                        "state": str(case.state),
                        "topic_id": case.topic_id,
                        "student_id": case.student_id,
                        "row_version": case.row_version,
                        "assigned_advisor_id": active.advisor_id if active else None,
                        "created_at": case.created_at.isoformat()
                        if case.created_at
                        else None,
                    }
                )
            return out

    def history(self, principal: Principal, case_id: str) -> list[dict]:
        """US-017. El historial no contiene texto de notas: solo metadatos."""
        with self._uow_factory() as uow:
            case = self._load(uow, case_id)
            authorize(
                principal,
                Operation.HISTORY_READ,
                build_context(uow, principal, case),
            )
            return uow.audit.list_for_case(case_id)

    @staticmethod
    def _load(uow, case_id: str, *, for_update: bool = False) -> Case:
        case = (
            uow.cases.get_for_update(case_id) if for_update else uow.cases.get(case_id)
        )
        if case is None:
            raise NotFound("El caso no existe.", detail={"case_id": case_id})
        return case
