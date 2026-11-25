"""Entidades del modulo Casos.

Son objetos de dominio puros: no heredan de SQLAlchemy ni de Pydantic. El
mapeo a tablas vive en infrastructure/db/models.py. Esta separacion es la que
verifica T-ARCH-01.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from dh01.domain.case.states import CaseAction, CaseState, find_transition
from dh01.domain.shared.errors import ValidationFailed, VersionConflict
from dh01.domain.shared.roles import CaseRelation, Role

TITLE_MAX = 160
DESCRIPTION_MAX = 4000
RESOLUTION_CATEGORIES = (
    "ORIENTACION_ENTREGADA",
    "DERIVADO_A_OTRA_UNIDAD",
    "SIN_RESPUESTA_DEL_ESTUDIANTE",
    "FUERA_DE_ALCANCE",
)


@dataclass(slots=True)
class Case:
    case_id: str
    student_id: str
    opened_by: str
    title: str
    description: str
    topic_id: str | None
    state: CaseState
    row_version: int
    policy_version: str | None = None
    resolution_category: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    # ---- invariantes de contenido -------------------------------------

    def validate_draft_content(self) -> None:
        """RN-01: un borrador solo se envia si tiene titulo y descripcion."""
        if not self.title or not self.title.strip():
            raise ValidationFailed("El titulo de la solicitud es obligatorio.")
        if len(self.title) > TITLE_MAX:
            raise ValidationFailed(
                f"El titulo supera {TITLE_MAX} caracteres."
            )
        if not self.description or not self.description.strip():
            raise ValidationFailed(
                "La descripcion de la inquietud academica es obligatoria."
            )
        if len(self.description) > DESCRIPTION_MAX:
            raise ValidationFailed(
                f"La descripcion supera {DESCRIPTION_MAX} caracteres."
            )

    def ensure_version(self, expected: int | None) -> None:
        """Bloqueo optimista (QS-03).

        Si el cliente no envia version se deja pasar: solo las operaciones que
        compiten por el mismo recurso la exigen, y eso lo decide el servicio.
        """
        if expected is not None and expected != self.row_version:
            raise VersionConflict(
                "El caso fue modificado por otra operacion. Recargue y reintente.",
                detail={"expected": expected, "current": self.row_version},
            )

    def ensure_editable(self) -> None:
        """RN-01: una vez enviado el caso no se edita."""
        if self.state is not CaseState.DRAFT:
            raise ValidationFailed(
                "Solo se puede editar una solicitud en estado DRAFT.",
                detail={"state": str(self.state)},
            )

    # ---- transiciones ---------------------------------------------------

    def apply(
        self,
        action: CaseAction,
        *,
        actor_role: Role,
        relation: CaseRelation,
    ) -> CaseState:
        """Valida y aplica una transicion de V-STATE.

        Devuelve el estado anterior para que el servicio pueda registrarlo en
        la auditoria (RN-08).
        """
        transition = find_transition(action, self.state)
        _ensure_actor_allowed(transition, actor_role, relation)

        if action is CaseAction.SUBMIT:
            self.validate_draft_content()
        if action is CaseAction.RESOLVE and not self.resolution_category:
            # RN-11: resolver exige categoria de resolucion.
            raise ValidationFailed(
                "Debe indicar una categoria de resolucion para cerrar el caso."
            )

        previous = self.state
        self.state = transition.target
        self.row_version += 1
        return previous

    def set_resolution_category(self, category: str) -> None:
        if category not in RESOLUTION_CATEGORIES:
            raise ValidationFailed(
                "Categoria de resolucion no reconocida.",
                detail={"allowed": list(RESOLUTION_CATEGORIES)},
            )
        self.resolution_category = category

    @property
    def accepts_notes(self) -> bool:
        """Estados en los que tiene sentido documentar la atencion."""
        return self.state in {
            CaseState.ASSIGNED,
            CaseState.IN_PROGRESS,
            CaseState.MORE_INFO,
            CaseState.RESOLVED,
        }


def _ensure_actor_allowed(transition, actor_role: Role, relation: CaseRelation) -> None:
    from dh01.domain.shared.errors import AccessDenied

    if actor_role not in transition.allowed_roles:
        raise AccessDenied(
            "El rol del actor no puede ejecutar esta transicion.",
            detail={"action": str(transition.action), "role": str(actor_role)},
        )
    if transition.required_relations and relation not in transition.required_relations:
        raise AccessDenied(
            "El actor no tiene la relacion requerida con el caso.",
            detail={"action": str(transition.action), "relation": str(relation)},
        )


@dataclass(slots=True)
class Topic:
    topic_id: str
    name: str
    default_unit: str


@dataclass(slots=True)
class AuditEvent:
    """RN-08. Guarda metadatos, nunca el texto de una nota."""

    audit_id: str
    case_id: str
    actor_id: str
    actor_role: Role
    action: str
    occurred_at: datetime
    before_after: dict = field(default_factory=dict)
    correlation_id: str | None = None
