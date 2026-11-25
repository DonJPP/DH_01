"""Maquina de estados del caso (vista V-STATE).

Fuente: CL-002, cerrada con el coordinador de asesoria. La reapertura
RESOLVED -> IN_PROGRESS sigue siendo una propuesta del equipo (el RFP pide
cerrar y reabrir pero CL-002 no la incluye); queda implementada y marcada
como tal en docs/divergencias.md.

La tabla de transiciones es dato, no codigo ramificado: agregar una
transicion no obliga a tocar el servicio de casos.
"""

from dataclasses import dataclass
from enum import StrEnum

from dh01.domain.shared.errors import InvalidTransition
from dh01.domain.shared.roles import CaseRelation, Role


class CaseState(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    TRIAGE = "TRIAGE"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    MORE_INFO = "MORE_INFO"
    REASSIGNED = "REASSIGNED"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


TERMINAL_STATES = frozenset({CaseState.CLOSED, CaseState.CANCELLED})


class CaseAction(StrEnum):
    SUBMIT = "SUBMIT"
    TRIAGE = "TRIAGE"
    ASSIGN = "ASSIGN"
    START_WORK = "START_WORK"
    REQUEST_INFO = "REQUEST_INFO"
    PROVIDE_INFO = "PROVIDE_INFO"
    REFER = "REFER"
    RESOLVE = "RESOLVE"
    CLOSE = "CLOSE"
    REOPEN = "REOPEN"
    CANCEL = "CANCEL"
    DISCARD = "DISCARD"


@dataclass(frozen=True, slots=True)
class Transition:
    action: CaseAction
    source: CaseState
    target: CaseState
    # Quien puede dispararla. Se evalua junto con la relacion con el caso.
    allowed_roles: frozenset[Role]
    # Relaciones aceptadas. Vacio significa que basta con el rol.
    required_relations: frozenset[CaseRelation]
    proposed: bool = False


_R = Role
_REL = CaseRelation

TRANSITIONS: tuple[Transition, ...] = (
    Transition(
        CaseAction.SUBMIT, CaseState.DRAFT, CaseState.SUBMITTED,
        frozenset({_R.STUDENT}), frozenset({_REL.OWNER}),
    ),
    Transition(
        CaseAction.DISCARD, CaseState.DRAFT, CaseState.CANCELLED,
        frozenset({_R.STUDENT}), frozenset({_REL.OWNER}),
    ),
    Transition(
        CaseAction.TRIAGE, CaseState.SUBMITTED, CaseState.TRIAGE,
        frozenset({_R.ADVISING_COORDINATOR}), frozenset(),
    ),
    Transition(
        CaseAction.ASSIGN, CaseState.TRIAGE, CaseState.ASSIGNED,
        frozenset({_R.ADVISING_COORDINATOR}), frozenset(),
    ),
    Transition(
        CaseAction.ASSIGN, CaseState.REASSIGNED, CaseState.ASSIGNED,
        frozenset({_R.ADVISING_COORDINATOR}), frozenset(),
    ),
    Transition(
        CaseAction.START_WORK, CaseState.ASSIGNED, CaseState.IN_PROGRESS,
        frozenset({_R.ADVISOR}), frozenset({_REL.ASSIGNED_ADVISOR}),
    ),
    Transition(
        CaseAction.REQUEST_INFO, CaseState.IN_PROGRESS, CaseState.MORE_INFO,
        frozenset({_R.ADVISOR}), frozenset({_REL.ASSIGNED_ADVISOR}),
    ),
    Transition(
        CaseAction.PROVIDE_INFO, CaseState.MORE_INFO, CaseState.IN_PROGRESS,
        frozenset({_R.STUDENT}), frozenset({_REL.OWNER}),
    ),
    Transition(
        CaseAction.REFER, CaseState.ASSIGNED, CaseState.REASSIGNED,
        frozenset({_R.ADVISOR, _R.ADVISING_COORDINATOR}),
        frozenset({_REL.ASSIGNED_ADVISOR, _REL.NONE}),
    ),
    Transition(
        CaseAction.REFER, CaseState.IN_PROGRESS, CaseState.REASSIGNED,
        frozenset({_R.ADVISOR, _R.ADVISING_COORDINATOR}),
        frozenset({_REL.ASSIGNED_ADVISOR, _REL.NONE}),
    ),
    Transition(
        CaseAction.RESOLVE, CaseState.IN_PROGRESS, CaseState.RESOLVED,
        frozenset({_R.ADVISOR}), frozenset({_REL.ASSIGNED_ADVISOR}),
    ),
    Transition(
        CaseAction.CLOSE, CaseState.RESOLVED, CaseState.CLOSED,
        frozenset({_R.ADVISING_COORDINATOR}), frozenset(),
    ),
    Transition(
        CaseAction.REOPEN, CaseState.RESOLVED, CaseState.IN_PROGRESS,
        frozenset({_R.ADVISING_COORDINATOR}), frozenset(), proposed=True,
    ),
    # CL-005 sigue abierta: el estudiante puede cancelar mientras el caso no
    # haya pasado a IN_PROGRESS. Si el cliente responde distinto, se quitan o
    # agregan filas aqui y nada mas.
    Transition(
        CaseAction.CANCEL, CaseState.SUBMITTED, CaseState.CANCELLED,
        frozenset({_R.STUDENT}), frozenset({_REL.OWNER}),
    ),
    Transition(
        CaseAction.CANCEL, CaseState.TRIAGE, CaseState.CANCELLED,
        frozenset({_R.STUDENT}), frozenset({_REL.OWNER}),
    ),
    Transition(
        CaseAction.CANCEL, CaseState.ASSIGNED, CaseState.CANCELLED,
        frozenset({_R.STUDENT}), frozenset({_REL.OWNER}),
    ),
)

_INDEX: dict[tuple[CaseAction, CaseState], Transition] = {
    (t.action, t.source): t for t in TRANSITIONS
}


def find_transition(action: CaseAction, source: CaseState) -> Transition:
    """Devuelve la transicion o levanta InvalidTransition.

    No recibe al actor: la comprobacion de permisos la hace la capa de
    aplicacion con el modulo de autorizacion (ADR-003). Aqui solo se responde
    si la transicion existe en V-STATE.
    """
    transition = _INDEX.get((action, source))
    if transition is None:
        raise InvalidTransition(
            f"La accion {action} no esta definida desde el estado {source}.",
            detail={"action": str(action), "state": str(source)},
        )
    return transition


def actions_available_from(source: CaseState) -> tuple[CaseAction, ...]:
    return tuple(t.action for t in TRANSITIONS if t.source == source)
