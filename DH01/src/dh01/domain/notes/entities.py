"""Entidades del modulo Notas y Recomendaciones (ADR-002).

Nota y recomendacion son entidades distintas, no un campo de visibilidad
sobre una misma tabla. Esa separacion es la razon por la que la consulta del
estudiante no tiene ninguna ruta hacia las notas privadas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from dh01.domain.shared.errors import ValidationFailed

NOTE_MAX = 8000
RECOMMENDATION_MAX = 4000


@dataclass(slots=True)
class AdvisorNote:
    """Nota privada. El dominio nunca ve el texto en claro persistido.

    El atributo `content` existe solo mientras la nota esta en memoria; el
    repositorio guarda `ciphertext` y `key_id` (ver infrastructure/crypto).
    """

    note_id: str
    case_id: str
    author_id: str
    content: str
    created_at: datetime

    def validate(self) -> None:
        if not self.content or not self.content.strip():
            raise ValidationFailed("La nota no puede estar vacia.")
        if len(self.content) > NOTE_MAX:
            raise ValidationFailed(f"La nota supera {NOTE_MAX} caracteres.")


@dataclass(slots=True)
class Recommendation:
    """Recomendacion formal, visible para el estudiante dueno del caso."""

    rec_id: str
    case_id: str
    author_id: str
    content: str
    created_at: datetime

    def validate(self) -> None:
        if not self.content or not self.content.strip():
            raise ValidationFailed("La recomendacion no puede estar vacia.")
        if len(self.content) > RECOMMENDATION_MAX:
            raise ValidationFailed(
                f"La recomendacion supera {RECOMMENDATION_MAX} caracteres."
            )
