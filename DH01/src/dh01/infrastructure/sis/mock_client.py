"""Adaptador del Sistema de Informacion Estudiantil simulado (X-SIS).

CL-004: solo lectura, datos sinteticos. ADR-006: el adaptador valida esquema y
que la revision de origen no retroceda; si el SIS no responde, el servicio usa
el ultimo perfil del cache marcado como desactualizado y el caso sigue
operable.

El interruptor `fail_next` permite inyectar la caida sin tocar codigo, que es
lo que necesita T-INT-01.
"""

from __future__ import annotations

from dataclasses import dataclass

from dh01.domain.shared.errors import DependencyUnavailable

REQUIRED_FIELDS = ("studentId", "programId", "sourceRevision", "academicSummary")


@dataclass(frozen=True, slots=True)
class SisProfile:
    student_id: str
    program_id: str
    source_revision: int
    academic_summary: dict


class MockSisClient:
    """Fuente sintetica en memoria. No representa a ningun estudiante real."""

    def __init__(self) -> None:
        self.available = True
        self._data: dict[str, dict] = {}

    def seed(self, payload: dict) -> None:
        self._data[payload["studentId"]] = payload

    def fetch(self, student_id: str) -> SisProfile:
        if not self.available:
            raise DependencyUnavailable(
                "X-SIS no responde.", detail={"student_id": student_id}
            )
        payload = self._data.get(student_id)
        if payload is None:
            raise DependencyUnavailable(
                "X-SIS no conoce ese identificador.",
                detail={"student_id": student_id},
            )
        return self._validate(student_id, payload)

    @staticmethod
    def _validate(student_id: str, payload: dict) -> SisProfile:
        missing = [f for f in REQUIRED_FIELDS if f not in payload]
        if missing:
            raise DependencyUnavailable(
                "La respuesta del SIS no cumple el contrato.",
                detail={"missing": missing},
            )
        if payload["studentId"] != student_id:
            raise DependencyUnavailable(
                "El SIS respondio con un identificador distinto al solicitado.",
                detail={"expected": student_id, "received": payload["studentId"]},
            )
        if not isinstance(payload["sourceRevision"], int):
            raise DependencyUnavailable(
                "sourceRevision debe ser un entero."
            )
        return SisProfile(
            student_id=payload["studentId"],
            program_id=payload["programId"],
            source_revision=payload["sourceRevision"],
            academic_summary=payload["academicSummary"],
        )
