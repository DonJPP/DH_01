"""Puertos de la capa de aplicacion.

Son contratos, no implementaciones. La infraestructura los cumple y la raiz
de composicion (interfaces/http/dependencies.py) los enlaza. Gracias a esto
los servicios se prueban con dobles y el dominio no depende de SQLAlchemy.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable

from dh01.domain.assignment.entities import Advisor, CaseAssignment, Referral
from dh01.domain.assignment.routing import RoutingPolicy
from dh01.domain.case.entities import Case
from dh01.domain.followup.entities import FollowUp
from dh01.domain.notes.entities import AdvisorNote, Recommendation
from dh01.domain.shared.roles import Role


@runtime_checkable
class CipherPort(Protocol):
    key_id: str

    def encrypt(self, plaintext: str) -> tuple[bytes, str]: ...
    def decrypt(self, payload: bytes, key_id: str) -> str: ...


class CaseRepository(Protocol):
    def add(self, case: Case) -> None: ...
    def get(self, case_id: str) -> Case | None: ...
    def get_for_update(self, case_id: str) -> Case | None: ...
    def save(self, case: Case) -> None: ...
    def add_info_message(
        self, *, case_id: str, case_version: int, action: str, author_id: str, content: str
    ) -> None: ...
    def list_info_messages(self, case_id: str) -> list[dict]: ...
    def list_for_actor(
        self, *, actor_id: str, role: Role, state: str | None = None,
        program_id: str | None = None,
    ) -> list[Case]: ...


class AssignmentRepository(Protocol):
    def active_for_case(self, case_id: str) -> CaseAssignment | None: ...
    def history_for_case(self, case_id: str) -> list[CaseAssignment]: ...
    def open_assignment(self, assignment: CaseAssignment) -> None: ...
    def close_active(self, case_id: str, *, at: datetime) -> None: ...
    def add_referral(self, referral: Referral) -> None: ...
    def advisor(self, advisor_id: str) -> Advisor | None: ...
    def available_advisors(self) -> list[Advisor]: ...
    def was_advisor_of(self, case_id: str, advisor_id: str) -> bool: ...


class NoteRepository(Protocol):
    def add(self, note: AdvisorNote, *, ciphertext: bytes, key_id: str) -> None: ...
    def list_for_case(self, case_id: str) -> list[tuple[str, str, bytes, str, datetime]]: ...


class RecommendationRepository(Protocol):
    def add(self, recommendation: Recommendation) -> None: ...
    def list_for_case(self, case_id: str) -> list[Recommendation]: ...


class FollowUpRepository(Protocol):
    def add(self, follow_up: FollowUp) -> None: ...
    def list_for_case(self, case_id: str) -> list[FollowUp]: ...


class AuditPort(Protocol):
    """RN-08: solo anexa. No expone update ni delete a proposito."""

    def record(
        self,
        *,
        case_id: str,
        actor_id: str,
        actor_role: Role,
        action: str,
        before_after: dict,
        correlation_id: str | None,
    ) -> None: ...

    def list_for_case(self, case_id: str) -> list[dict]: ...


class NotificationPort(Protocol):
    def push_inbox(
        self, *, recipient_id: str, case_id: str, type_: str, summary: str
    ) -> None: ...
    def enqueue_mail(
        self,
        *,
        case_id: str,
        event_type: str,
        payload: dict,
        destination: str,
        correlation_id: str | None,
    ) -> None: ...
    def inbox_for(self, user_id: str, *, unread_only: bool = False) -> list[dict]: ...
    def mark_read(self, notif_id: str, user_id: str) -> bool: ...


class PolicyRepository(Protocol):
    def current(self) -> RoutingPolicy | None: ...
    def strategy_name(self) -> str: ...


class SisPort(Protocol):
    def profile_for(self, student_id: str) -> dict | None: ...


class UnitOfWork(Protocol):
    """Frontera transaccional (ADR-001).

    Mutacion de negocio, evento de auditoria y escritura en el outbox se
    confirman juntos o no se confirma ninguno.
    """

    cases: CaseRepository
    assignments: AssignmentRepository
    notes: NoteRepository
    recommendations: RecommendationRepository
    follow_ups: FollowUpRepository
    audit: AuditPort
    notifications: NotificationPort
    policies: PolicyRepository
    sis: SisPort

    def __enter__(self) -> "UnitOfWork": ...
    def __exit__(self, *exc) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
