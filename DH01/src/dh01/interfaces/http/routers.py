"""Routers HTTP.

Los handlers no contienen reglas de negocio: validan la forma de la entrada,
llaman al servicio y mapean la salida. Si una regla aparece aqui, esta en la
capa equivocada (T-ARCH-01 no lo detecta, la revision de codigo si).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response

from dh01.application.authz.policy import Principal
from dh01.domain.case.states import CaseAction
from dh01.interfaces.http.dependencies import (
    Container,
    expected_version,
    get_container,
    get_correlation_id,
    get_principal,
)
from dh01.interfaces.http.schemas import (
    AssignIn,
    AvailabilityIn,
    DraftIn,
    FollowUpIn,
    InfoMessageIn,
    NoteIn,
    RecommendationIn,
    ReferIn,
    ResolveIn,
    TriageIn,
)

router = APIRouter(prefix="/api/v1")


# --------------------------------------------------------------------------
# Identidad y catalogos
# --------------------------------------------------------------------------

@router.get("/me", tags=["identidad"])
def whoami(principal: Principal = Depends(get_principal)) -> dict:
    return {
        "user_id": principal.user_id,
        "role": str(principal.role),
        "program_id": principal.program_id,
    }


@router.get("/directory", tags=["identidad"])
def directory(container: Container = Depends(get_container), principal: Principal = Depends(get_principal)) -> list[dict]:
    """Sujetos sinteticos disponibles para la demostracion.

    No es un endpoint de produccion: existe para que el front pueda ofrecer el
    selector de rol sin inventar credenciales. Nunca devuelve secretos.
    """
    from sqlalchemy import select

    from dh01.infrastructure.db import models as m

    # El orden sigue el recorrido de la demostracion (estudiante, asesor,
    # coordinacion, TI), no el alfabetico.
    orden = {
        "STUDENT": 0,
        "ADVISOR": 1,
        "PROGRAM_COORDINATOR": 2,
        "ADVISING_COORDINATOR": 3,
        "IT_SERVICES": 4,
    }
    with container.uow() as uow:
        rows = sorted(
            uow.session.scalars(select(m.UserAccountRow)),
            key=lambda r: (orden.get(r.role, 9), r.full_name),
        )
        return [
            {
                "subject": r.subject,
                "full_name": r.full_name,
                "role": r.role,
                "program_id": r.program_id,
                "available": r.available,
            }
            for r in rows
        ]


@router.get("/topics", tags=["catalogos"])
def topics(container: Container = Depends(get_container)) -> list[dict]:
    from sqlalchemy import select

    from dh01.infrastructure.db import models as m

    with container.uow() as uow:
        rows = uow.session.scalars(select(m.TopicRow).order_by(m.TopicRow.name))
        return [
            {"topic_id": r.topic_id, "name": r.name, "default_unit": r.default_unit}
            for r in rows
        ]


# --------------------------------------------------------------------------
# Casos
# --------------------------------------------------------------------------

@router.post("/cases", status_code=201, tags=["casos"])
def create_case(
    body: DraftIn,
    response: Response,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    from dh01.application.cases.service import DraftInput

    case = container.cases.create_draft(
        principal,
        DraftInput(body.title, body.description, body.topic_id),
        correlation_id=correlation_id,
    )
    response.headers["ETag"] = str(case.row_version)
    return {
        "case_id": case.case_id,
        "state": str(case.state),
        "row_version": case.row_version,
    }


@router.get("/cases", tags=["casos"])
def list_cases(
    state: str | None = Query(default=None),
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> list[dict]:
    return container.cases.list_cases(principal, state=state)


@router.get("/cases/{case_id}", tags=["casos"])
def get_case(
    case_id: str,
    response: Response,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> dict:
    view = container.cases.get_case_view(principal, case_id)
    response.headers["ETag"] = str(view["row_version"])
    return view


@router.patch("/cases/{case_id}", tags=["casos"])
def edit_case(
    case_id: str,
    body: DraftIn,
    response: Response,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    from dh01.application.cases.service import DraftInput

    case = container.cases.edit_draft(
        principal,
        case_id,
        DraftInput(body.title, body.description, body.topic_id),
        expected_version=version,
        correlation_id=correlation_id,
        clear_topic=body.topic_id is None and "topic_id" in body.model_fields_set,
    )
    response.headers["ETag"] = str(case.row_version)
    return {
        "case_id": case.case_id,
        "state": str(case.state),
        "row_version": case.row_version,
    }


def _transition_response(case) -> dict:
    return {
        "case_id": case.case_id,
        "state": str(case.state),
        "row_version": case.row_version,
    }


@router.post("/cases/{case_id}/submissions", tags=["casos"])
def submit_case(
    case_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return _transition_response(
        container.cases.transition(
            principal,
            case_id,
            CaseAction.SUBMIT,
            expected_version=version,
            correlation_id=correlation_id,
        )
    )


@router.post("/cases/{case_id}/triage", tags=["casos"])
def triage_case(
    case_id: str,
    body: TriageIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return _transition_response(
        container.cases.transition(
            principal,
            case_id,
            CaseAction.TRIAGE,
            expected_version=version,
            topic_id=body.topic_id,
            correlation_id=correlation_id,
        )
    )


@router.post("/cases/{case_id}/start", tags=["casos"])
def start_case(
    case_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return _transition_response(
        container.cases.transition(
            principal,
            case_id,
            CaseAction.START_WORK,
            expected_version=version,
            correlation_id=correlation_id,
        )
    )


@router.post("/cases/{case_id}/info-requests", tags=["casos"])
def request_more_info(
    case_id: str,
    body: InfoMessageIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return _transition_response(
        container.cases.transition(
            principal,
            case_id,
            CaseAction.REQUEST_INFO,
            info_message=body.content,
            expected_version=version,
            correlation_id=correlation_id,
        )
    )


@router.post("/cases/{case_id}/info-responses", tags=["casos"])
def provide_more_info(
    case_id: str,
    body: InfoMessageIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return _transition_response(
        container.cases.transition(
            principal,
            case_id,
            CaseAction.PROVIDE_INFO,
            info_message=body.content,
            expected_version=version,
            correlation_id=correlation_id,
        )
    )


@router.post("/cases/{case_id}/resolutions", tags=["casos"])
def resolve_case(
    case_id: str,
    body: ResolveIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return _transition_response(
        container.cases.transition(
            principal,
            case_id,
            CaseAction.RESOLVE,
            expected_version=version,
            resolution_category=body.resolution_category,
            correlation_id=correlation_id,
        )
    )


@router.post("/cases/{case_id}/closures", tags=["casos"])
def close_case(
    case_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return _transition_response(
        container.cases.transition(
            principal,
            case_id,
            CaseAction.CLOSE,
            expected_version=version,
            correlation_id=correlation_id,
        )
    )


@router.post("/cases/{case_id}/reopenings", tags=["casos"])
def reopen_case(
    case_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    """Devuelve a atencion un caso resuelto."""
    return _transition_response(
        container.cases.transition(
            principal,
            case_id,
            CaseAction.REOPEN,
            expected_version=version,
            correlation_id=correlation_id,
        )
    )


@router.post("/cases/{case_id}/cancellations", tags=["casos"])
def cancel_case(
    case_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    """CL-005 sigue abierta: se permite cancelar antes de IN_PROGRESS."""
    return _transition_response(
        container.cases.transition(
            principal,
            case_id,
            CaseAction.CANCEL,
            expected_version=version,
            correlation_id=correlation_id,
        )
    )


@router.get("/cases/{case_id}/history", tags=["auditoria"])
def case_history(
    case_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> list[dict]:
    """US-017. Metadatos de cada mutacion; nunca el texto de una nota."""
    return container.cases.history(principal, case_id)


# --------------------------------------------------------------------------
# Asignacion y derivacion
# --------------------------------------------------------------------------

@router.get("/advisors", tags=["asignacion"])
def list_advisors(
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> list[dict]:
    return container.assignment.list_advisors(principal)


@router.patch("/advisors/{advisor_id}/availability", tags=["asignacion"])
def set_availability(
    advisor_id: str,
    body: AvailabilityIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> dict:
    return container.assignment.set_availability(principal, advisor_id, body.available)


@router.get("/cases/{case_id}/routing-suggestion", tags=["asignacion"])
def routing_suggestion(
    case_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> dict:
    suggestion = container.assignment.suggest_advisor(principal, case_id)
    return {"suggestion": suggestion}


@router.post("/cases/{case_id}/assignments", tags=["asignacion"])
def assign_case(
    case_id: str,
    body: AssignIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return container.assignment.assign(
        principal,
        case_id,
        body.advisor_id,
        expected_version=version,
        correlation_id=correlation_id,
    )


@router.post("/cases/{case_id}/referrals", tags=["asignacion"])
def refer_case(
    case_id: str,
    body: ReferIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    version: int | None = Depends(expected_version),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return container.assignment.refer(
        principal,
        case_id,
        to_target=body.to_target,
        transfer_note=body.transfer_note,
        expected_version=version,
        correlation_id=correlation_id,
    )


# --------------------------------------------------------------------------
# Notas y recomendaciones
# --------------------------------------------------------------------------

@router.post("/cases/{case_id}/notes", status_code=201, tags=["notas"])
def write_note(
    case_id: str,
    body: NoteIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return container.notes.write_note(
        principal, case_id, body.content, correlation_id=correlation_id
    )


@router.get("/cases/{case_id}/notes", tags=["notas"])
def read_notes(
    case_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> list[dict]:
    """CL-003. Cualquier otro actor recibe 403 sin ningun campo de la nota."""
    return container.notes.list_notes(principal, case_id)


@router.post("/cases/{case_id}/recommendations", status_code=201, tags=["notas"])
def publish_recommendation(
    case_id: str,
    body: RecommendationIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return container.notes.publish_recommendation(
        principal, case_id, body.content, correlation_id=correlation_id
    )


@router.get("/cases/{case_id}/recommendations", tags=["notas"])
def read_recommendations(
    case_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> list[dict]:
    return container.notes.list_recommendations(principal, case_id)


# --------------------------------------------------------------------------
# Seguimiento, notificaciones y reportes
# --------------------------------------------------------------------------

@router.post("/cases/{case_id}/follow-ups", status_code=201, tags=["seguimiento"])
def schedule_follow_up(
    case_id: str,
    body: FollowUpIn,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
    correlation_id: str | None = Depends(get_correlation_id),
) -> dict:
    return container.follow_ups.schedule(
        principal,
        case_id,
        proposed_at=body.proposed_at,
        modality=body.modality,
        note=body.note,
        correlation_id=correlation_id,
    )


@router.get("/notifications", tags=["notificaciones"])
def inbox(
    unread_only: bool = Query(default=False),
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> list[dict]:
    return container.notifications.inbox(principal, unread_only=unread_only)


@router.post("/notifications/{notif_id}/read", tags=["notificaciones"])
def mark_notification_read(
    notif_id: str,
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> dict:
    return container.notifications.mark_read(principal, notif_id)


@router.get("/reports/workload", tags=["reportes"])
def report_workload(
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> list[dict]:
    return container.reports.workload(principal)


@router.get("/reports/demand", tags=["reportes"])
def report_demand(
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> list[dict]:
    return container.reports.demand_by_topic(principal)


@router.get("/reports/states", tags=["reportes"])
def report_states(
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> list[dict]:
    return container.reports.state_distribution(principal)


@router.get("/reports/operations", tags=["reportes"])
def report_operations(
    overdue_days: int = Query(default=7, ge=1, le=365),
    principal: Principal = Depends(get_principal),
    container: Container = Depends(get_container),
) -> dict:
    return container.reports.operational_metrics(principal, overdue_days=overdue_days)
