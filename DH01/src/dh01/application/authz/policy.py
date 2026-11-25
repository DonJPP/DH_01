"""Autorizacion por rol y relacion con el caso (ADR-003).

Una sola politica para todo el sistema. Deniega por defecto: lo que no esta
listado como permitido, no se permite. Ninguna decision de acceso se toma en
el navegador ni en los routers.

La regla que mas importa es la de notas (CL-003): solo el asesor asignado en
este momento y el coordinador de asesoria. El estudiante nunca, y el
coordinador de programa tampoco.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from dh01.domain.case.states import CaseState
from dh01.domain.shared.errors import AccessDenied
from dh01.domain.shared.roles import CaseRelation, Role


class Operation(StrEnum):
    CASE_CREATE = "CASE_CREATE"
    CASE_EDIT_DRAFT = "CASE_EDIT_DRAFT"
    CASE_READ = "CASE_READ"
    CASE_LIST = "CASE_LIST"
    CASE_TRIAGE = "CASE_TRIAGE"
    CASE_ASSIGN = "CASE_ASSIGN"
    CASE_REFER = "CASE_REFER"
    CASE_TRANSITION = "CASE_TRANSITION"
    NOTE_WRITE = "NOTE_WRITE"
    NOTE_READ = "NOTE_READ"
    RECOMMENDATION_WRITE = "RECOMMENDATION_WRITE"
    RECOMMENDATION_READ = "RECOMMENDATION_READ"
    FOLLOWUP_WRITE = "FOLLOWUP_WRITE"
    HISTORY_READ = "HISTORY_READ"
    REPORTS_READ = "REPORTS_READ"


@dataclass(frozen=True, slots=True)
class Principal:
    """Quien actua. El rol viene de la base, nunca del cliente."""

    user_id: str
    role: Role
    program_id: str | None = None


@dataclass(frozen=True, slots=True)
class CaseContext:
    """Como se relaciona el principal con este caso concreto."""

    case_id: str
    state: CaseState
    relation: CaseRelation


_A = Role.ADVISOR
_S = Role.STUDENT
_PC = Role.PROGRAM_COORDINATOR
_AC = Role.ADVISING_COORDINATOR
_IT = Role.IT_SERVICES

# Operacion -> roles que la pueden intentar. Es el primer filtro; el segundo
# es la relacion con el caso, mas abajo.
_ROLE_MATRIX: dict[Operation, frozenset[Role]] = {
    Operation.CASE_CREATE: frozenset({_S}),
    Operation.CASE_EDIT_DRAFT: frozenset({_S}),
    Operation.CASE_READ: frozenset({_S, _A, _PC, _AC, _IT}),
    Operation.CASE_LIST: frozenset({_S, _A, _PC, _AC, _IT}),
    Operation.CASE_TRIAGE: frozenset({_AC}),
    Operation.CASE_ASSIGN: frozenset({_AC}),
    Operation.CASE_REFER: frozenset({_A, _AC}),
    Operation.CASE_TRANSITION: frozenset({_S, _A, _AC}),
    Operation.NOTE_WRITE: frozenset({_A}),
    Operation.NOTE_READ: frozenset({_A, _AC}),
    Operation.RECOMMENDATION_WRITE: frozenset({_A}),
    Operation.RECOMMENDATION_READ: frozenset({_S, _A, _AC}),
    Operation.FOLLOWUP_WRITE: frozenset({_A}),
    Operation.HISTORY_READ: frozenset({_A, _AC, _IT}),
    Operation.REPORTS_READ: frozenset({_AC, _IT}),
}

# Operaciones que ademas exigen una relacion concreta con el caso.
#
# LIMITACION CONOCIDA (divergencia D-11, riesgo R-014).
# No hay entrada para (CASE_READ, PROGRAM_COORDINATOR) ni para
# (CASE_LIST, PROGRAM_COORDINATOR), asi que el coordinador de programa lee
# cualquier caso y no solo los de su propio programa, que es lo que pide la
# Vision y Alcance. El dato para acotarlo ya existe (Principal.program_id y
# student_profile_cache.program_id); falta usarlo.
# El alcance del defecto es visibilidad: las notas privadas le siguen vedadas
# porque NOTE_READ no lo incluye, y no tiene ninguna operacion de escritura.
# Se documenta y no se corrige en este incremento; ver docs/divergencias.md.
_RELATION_MATRIX: dict[tuple[Operation, Role], frozenset[CaseRelation]] = {
    (Operation.CASE_EDIT_DRAFT, _S): frozenset({CaseRelation.OWNER}),
    (Operation.CASE_READ, _S): frozenset({CaseRelation.OWNER}),
    (Operation.CASE_READ, _A): frozenset(
        {CaseRelation.ASSIGNED_ADVISOR, CaseRelation.PREVIOUS_ADVISOR}
    ),
    (Operation.RECOMMENDATION_READ, _S): frozenset({CaseRelation.OWNER}),
    (Operation.RECOMMENDATION_READ, _A): frozenset(
        {CaseRelation.ASSIGNED_ADVISOR, CaseRelation.PREVIOUS_ADVISOR}
    ),
    (Operation.RECOMMENDATION_WRITE, _A): frozenset({CaseRelation.ASSIGNED_ADVISOR}),
    # CL-003 en su forma mas estricta: el asesor saliente pierde el acceso.
    (Operation.NOTE_READ, _A): frozenset({CaseRelation.ASSIGNED_ADVISOR}),
    (Operation.NOTE_WRITE, _A): frozenset({CaseRelation.ASSIGNED_ADVISOR}),
    (Operation.FOLLOWUP_WRITE, _A): frozenset({CaseRelation.ASSIGNED_ADVISOR}),
    (Operation.CASE_REFER, _A): frozenset({CaseRelation.ASSIGNED_ADVISOR}),
    (Operation.HISTORY_READ, _A): frozenset({CaseRelation.ASSIGNED_ADVISOR}),
}


def is_allowed(
    principal: Principal,
    operation: Operation,
    context: CaseContext | None = None,
) -> bool:
    allowed_roles = _ROLE_MATRIX.get(operation)
    if not allowed_roles or principal.role not in allowed_roles:
        return False

    required = _RELATION_MATRIX.get((operation, principal.role))
    if required is None:
        return True
    if context is None:
        return False
    return context.relation in required


def authorize(
    principal: Principal,
    operation: Operation,
    context: CaseContext | None = None,
) -> None:
    """Punto unico de decision. Levanta AccessDenied sin revelar datos."""
    if not is_allowed(principal, operation, context):
        raise AccessDenied(
            "El actor no tiene permiso para realizar esta operacion.",
            detail={"operation": str(operation), "role": str(principal.role)},
        )
