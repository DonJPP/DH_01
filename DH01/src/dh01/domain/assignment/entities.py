"""Entidades del modulo Asignacion y Derivacion."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from dh01.domain.shared.errors import AdvisorUnavailable, ValidationFailed

TRANSFER_NOTE_MIN = 10


@dataclass(slots=True)
class Advisor:
    user_id: str
    full_name: str
    program_id: str | None
    available: bool

    def ensure_available(self) -> None:
        """RN-03 / US-007."""
        if not self.available:
            raise AdvisorUnavailable(
                f"El asesor {self.full_name} esta marcado como no disponible.",
                detail={"advisor_id": self.user_id},
            )


@dataclass(slots=True)
class CaseAssignment:
    assignment_id: str
    case_id: str
    advisor_id: str
    assigned_by: str
    assigned_at: datetime
    ended_at: datetime | None = None

    @property
    def is_active(self) -> bool:
        return self.ended_at is None


@dataclass(slots=True)
class Referral:
    referral_id: str
    case_id: str
    from_user: str
    to_target: str
    transfer_note: str
    created_at: datetime

    @staticmethod
    def validate_note(note: str) -> None:
        """RN-07 / US-008: remitir exige nota de transferencia."""
        if not note or len(note.strip()) < TRANSFER_NOTE_MIN:
            raise ValidationFailed(
                "La remision exige una nota de transferencia de al menos "
                f"{TRANSFER_NOTE_MIN} caracteres.",
            )
