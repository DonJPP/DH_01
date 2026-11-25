"""Adaptador de correo institucional simulado (X-MAIL).

El correo real esta fuera de alcance. Este adaptador registra los envios en
memoria para que el worker y las pruebas puedan comprobarlos, y permite
simular la caida del proveedor (T-INT-02).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from dh01.domain.shared.errors import DependencyUnavailable


@dataclass(slots=True)
class SentMail:
    destination: str
    event_type: str
    case_id: str
    sent_at: datetime


class MockMailGateway:
    def __init__(self) -> None:
        self.available = True
        self.sent: list[SentMail] = field(default_factory=list)  # type: ignore[assignment]
        self.sent = []

    def send(self, destination: str, event_type: str, case_id: str) -> None:
        if not self.available:
            raise DependencyUnavailable(
                "X-MAIL no responde.", detail={"destination": destination}
            )
        self.sent.append(
            SentMail(
                destination=destination,
                event_type=event_type,
                case_id=case_id,
                sent_at=datetime.now(timezone.utc),
            )
        )
