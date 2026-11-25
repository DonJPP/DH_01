"""Servicio de Seguimiento (US-011).

CL-007 limita el alcance: se registra la cita propuesta, no se reserva nada.
"""

from __future__ import annotations

from datetime import datetime, timezone

from dh01.application.authz.policy import Operation, Principal, authorize
from dh01.application.context import build_context
from dh01.domain.followup.entities import FollowUp, FollowUpStatus, Modality
from dh01.domain.shared.errors import NotFound, ValidationFailed
from dh01.infrastructure.db.repositories import new_id


class FollowUpService:
    def __init__(self, uow_factory) -> None:
        self._uow_factory = uow_factory

    def schedule(
        self,
        principal: Principal,
        case_id: str,
        *,
        proposed_at: datetime,
        modality: str,
        note: str | None = None,
        correlation_id: str | None = None,
    ) -> dict:
        try:
            modality_value = Modality(modality)
        except ValueError as exc:
            raise ValidationFailed(
                "Modalidad no reconocida.",
                detail={"allowed": [str(m) for m in Modality]},
            ) from exc

        with self._uow_factory() as uow:
            case = uow.cases.get(case_id)
            if case is None:
                raise NotFound("El caso no existe.", detail={"case_id": case_id})
            authorize(
                principal,
                Operation.FOLLOWUP_WRITE,
                build_context(uow, principal, case),
            )

            follow_up = FollowUp(
                followup_id=new_id("FUP"),
                case_id=case_id,
                proposed_at=proposed_at,
                modality=modality_value,
                status=FollowUpStatus.PROPUESTO,
                note=note,
            )
            follow_up.validate(now=datetime.now(timezone.utc))
            uow.follow_ups.add(follow_up)
            uow.audit.record(
                case_id=case_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="FOLLOWUP_SCHEDULED",
                before_after={
                    "after": {
                        "followup_id": follow_up.followup_id,
                        "modality": str(modality_value),
                    }
                },
                correlation_id=correlation_id,
            )
            uow.notifications.push_inbox(
                recipient_id=case.opened_by,
                case_id=case_id,
                type_="FOLLOWUP_SCHEDULED",
                summary="Se propuso una cita de seguimiento para su caso.",
            )
            uow.commit()
            return {
                "followup_id": follow_up.followup_id,
                "proposed_at": proposed_at.isoformat(),
                "modality": str(modality_value),
                "status": str(follow_up.status),
            }
