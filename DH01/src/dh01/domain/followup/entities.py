"""Modulo Seguimiento.

Alcance acotado por CL-007: se registran fecha propuesta, modalidad y estado.
No hay reserva de salas ni integracion con calendario.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from dh01.domain.shared.errors import ValidationFailed


class Modality(StrEnum):
    PRESENCIAL = "PRESENCIAL"
    VIRTUAL = "VIRTUAL"


class FollowUpStatus(StrEnum):
    PROPUESTO = "PROPUESTO"
    CONFIRMADO = "CONFIRMADO"
    CUMPLIDO = "CUMPLIDO"
    CANCELADO = "CANCELADO"


@dataclass(slots=True)
class FollowUp:
    followup_id: str
    case_id: str
    proposed_at: datetime
    modality: Modality
    status: FollowUpStatus
    note: str | None = None

    def validate(self, *, now: datetime) -> None:
        if self.proposed_at <= now:
            raise ValidationFailed(
                "La fecha propuesta para el seguimiento debe ser futura."
            )
