"""Repositorios SQL.

Traducen entre filas y entidades de dominio. Ningun servicio de aplicacion
escribe SQL; ninguna entidad de dominio conoce una tabla.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from dh01.domain.assignment.entities import Advisor, CaseAssignment, Referral
from dh01.domain.assignment.routing import RoutingPolicy, RoutingRule
from dh01.domain.case.entities import Case
from dh01.domain.case.states import CaseState
from dh01.domain.followup.entities import FollowUp, FollowUpStatus, Modality
from dh01.domain.notes.entities import AdvisorNote, Recommendation
from dh01.domain.shared.roles import Role
from dh01.infrastructure.db import models as m


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SqlCaseRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    @staticmethod
    def _to_domain(row: m.CaseRow) -> Case:
        return Case(
            case_id=row.case_id,
            student_id=row.student_id,
            opened_by=row.opened_by,
            title=row.title,
            description=row.description,
            topic_id=row.topic_id,
            state=CaseState(row.state),
            row_version=row.row_version,
            policy_version=row.policy_version,
            resolution_category=row.resolution_category,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def add(self, case: Case) -> None:
        self._s.add(
            m.CaseRow(
                case_id=case.case_id,
                student_id=case.student_id,
                opened_by=case.opened_by,
                title=case.title,
                description=case.description,
                topic_id=case.topic_id,
                state=str(case.state),
                row_version=case.row_version,
                policy_version=case.policy_version,
                resolution_category=case.resolution_category,
            )
        )

    def get(self, case_id: str) -> Case | None:
        row = self._s.get(m.CaseRow, case_id)
        return self._to_domain(row) if row else None

    def get_for_update(self, case_id: str) -> Case | None:
        # En SQLite no hay SELECT ... FOR UPDATE; la proteccion efectiva es el
        # bloqueo optimista con row_version mas el indice unico parcial. Esta
        # divergencia esta documentada en docs/divergencias.md (D-02).
        return self.get(case_id)

    def save(self, case: Case) -> None:
        """Escritura condicionada por version (bloqueo optimista, QS-03).

        El UPDATE lleva row_version en el WHERE, asi que si otra transaccion
        avanzo la version primero, afecta cero filas y el servicio lo traduce
        en conflicto 412.
        """
        previous = case.row_version - 1
        result = self._s.execute(
            update(m.CaseRow)
            .where(
                m.CaseRow.case_id == case.case_id,
                m.CaseRow.row_version == previous,
            )
            .values(
                title=case.title,
                description=case.description,
                topic_id=case.topic_id,
                state=str(case.state),
                policy_version=case.policy_version,
                resolution_category=case.resolution_category,
                row_version=case.row_version,
                updated_at=_utcnow(),
            )
        )
        if result.rowcount == 0:
            from dh01.domain.shared.errors import VersionConflict

            raise VersionConflict(
                "El caso fue modificado por otra operacion. Recargue y reintente.",
                detail={"case_id": case.case_id},
            )

    def add_info_message(
        self, *, case_id: str, case_version: int, action: str, author_id: str, content: str
    ) -> None:
        self._s.add(
            m.CaseInfoMessageRow(
                case_id=case_id, case_version=case_version, action=action,
                author_id=author_id, content=content,
            )
        )

    def list_info_messages(self, case_id: str) -> list[dict]:
        rows = self._s.scalars(
            select(m.CaseInfoMessageRow)
            .where(m.CaseInfoMessageRow.case_id == case_id)
            .order_by(m.CaseInfoMessageRow.case_version)
        )
        return [
            {
                "action": row.action,
                "author_id": row.author_id,
                "content": row.content,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]

    def list_for_actor(
        self, *, actor_id: str, role: Role, state: str | None = None,
        program_id: str | None = None,
    ) -> list[Case]:
        stmt = select(m.CaseRow)
        if role is Role.STUDENT:
            stmt = stmt.where(m.CaseRow.opened_by == actor_id)
        elif role is Role.ADVISOR:
            active = select(m.CaseAssignmentRow.case_id).where(
                m.CaseAssignmentRow.advisor_id == actor_id,
                m.CaseAssignmentRow.ended_at.is_(None),
            )
            stmt = stmt.where(m.CaseRow.case_id.in_(active))
        elif role is Role.PROGRAM_COORDINATOR:
            if not program_id:
                return []
            stmt = stmt.join(
                m.StudentProfileCacheRow,
                m.StudentProfileCacheRow.student_id == m.CaseRow.student_id,
            ).where(m.StudentProfileCacheRow.program_id == program_id)
        if state:
            stmt = stmt.where(m.CaseRow.state == state)
        stmt = stmt.order_by(m.CaseRow.created_at.desc())
        return [self._to_domain(r) for r in self._s.scalars(stmt)]


class SqlAssignmentRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def active_for_case(self, case_id: str) -> CaseAssignment | None:
        row = self._s.scalar(
            select(m.CaseAssignmentRow).where(
                m.CaseAssignmentRow.case_id == case_id,
                m.CaseAssignmentRow.ended_at.is_(None),
            )
        )
        return self._to_domain(row) if row else None

    def history_for_case(self, case_id: str) -> list[CaseAssignment]:
        rows = self._s.scalars(
            select(m.CaseAssignmentRow)
            .where(m.CaseAssignmentRow.case_id == case_id)
            .order_by(m.CaseAssignmentRow.assigned_at)
        )
        return [self._to_domain(r) for r in rows]

    @staticmethod
    def _to_domain(row: m.CaseAssignmentRow) -> CaseAssignment:
        return CaseAssignment(
            assignment_id=row.assignment_id,
            case_id=row.case_id,
            advisor_id=row.advisor_id,
            assigned_by=row.assigned_by,
            assigned_at=row.assigned_at,
            ended_at=row.ended_at,
        )

    def open_assignment(self, assignment: CaseAssignment) -> None:
        self._s.add(
            m.CaseAssignmentRow(
                assignment_id=assignment.assignment_id,
                case_id=assignment.case_id,
                advisor_id=assignment.advisor_id,
                assigned_by=assignment.assigned_by,
                assigned_at=assignment.assigned_at,
                ended_at=None,
            )
        )
        # Fuerza la verificacion del indice unico parcial dentro de la misma
        # transaccion en lugar de esperar al commit.
        self._s.flush()

    def close_active(self, case_id: str, *, at: datetime) -> None:
        self._s.execute(
            update(m.CaseAssignmentRow)
            .where(
                m.CaseAssignmentRow.case_id == case_id,
                m.CaseAssignmentRow.ended_at.is_(None),
            )
            .values(ended_at=at)
        )
        self._s.flush()

    def add_referral(self, referral: Referral) -> None:
        self._s.add(
            m.ReferralRow(
                referral_id=referral.referral_id,
                case_id=referral.case_id,
                from_user=referral.from_user,
                to_target=referral.to_target,
                transfer_note=referral.transfer_note,
                created_at=referral.created_at,
            )
        )

    def advisor(self, advisor_id: str) -> Advisor | None:
        row = self._s.get(m.UserAccountRow, advisor_id)
        if row is None or row.role != Role.ADVISOR:
            return None
        return Advisor(
            user_id=row.user_id,
            full_name=row.full_name,
            program_id=row.program_id,
            available=row.available,
        )

    def available_advisors(self) -> list[Advisor]:
        rows = self._s.scalars(
            select(m.UserAccountRow).where(
                m.UserAccountRow.role == Role.ADVISOR,
                m.UserAccountRow.available.is_(True),
            )
        )
        return [
            Advisor(
                user_id=r.user_id,
                full_name=r.full_name,
                program_id=r.program_id,
                available=r.available,
            )
            for r in rows
        ]

    def was_advisor_of(self, case_id: str, advisor_id: str) -> bool:
        row = self._s.scalar(
            select(m.CaseAssignmentRow).where(
                m.CaseAssignmentRow.case_id == case_id,
                m.CaseAssignmentRow.advisor_id == advisor_id,
            )
        )
        return row is not None


class SqlNoteRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, note: AdvisorNote, *, ciphertext: bytes, key_id: str) -> None:
        self._s.add(
            m.AdvisorNoteRow(
                note_id=note.note_id,
                case_id=note.case_id,
                author_id=note.author_id,
                ciphertext=ciphertext,
                key_id=key_id,
                created_at=note.created_at,
            )
        )

    def list_for_case(self, case_id: str):
        rows = self._s.scalars(
            select(m.AdvisorNoteRow)
            .where(m.AdvisorNoteRow.case_id == case_id)
            .order_by(m.AdvisorNoteRow.created_at)
        )
        return [
            (r.note_id, r.author_id, r.ciphertext, r.key_id, r.created_at)
            for r in rows
        ]


class SqlRecommendationRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, recommendation: Recommendation) -> None:
        self._s.add(
            m.RecommendationRow(
                rec_id=recommendation.rec_id,
                case_id=recommendation.case_id,
                author_id=recommendation.author_id,
                content=recommendation.content,
                created_at=recommendation.created_at,
            )
        )

    def list_for_case(self, case_id: str) -> list[Recommendation]:
        rows = self._s.scalars(
            select(m.RecommendationRow)
            .where(m.RecommendationRow.case_id == case_id)
            .order_by(m.RecommendationRow.created_at)
        )
        return [
            Recommendation(
                rec_id=r.rec_id,
                case_id=r.case_id,
                author_id=r.author_id,
                content=r.content,
                created_at=r.created_at,
            )
            for r in rows
        ]


class SqlFollowUpRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def add(self, follow_up: FollowUp) -> None:
        self._s.add(
            m.FollowUpRow(
                followup_id=follow_up.followup_id,
                case_id=follow_up.case_id,
                proposed_at=follow_up.proposed_at,
                modality=str(follow_up.modality),
                status=str(follow_up.status),
                note=follow_up.note,
            )
        )

    def list_for_case(self, case_id: str) -> list[FollowUp]:
        rows = self._s.scalars(
            select(m.FollowUpRow)
            .where(m.FollowUpRow.case_id == case_id)
            .order_by(m.FollowUpRow.proposed_at)
        )
        return [
            FollowUp(
                followup_id=r.followup_id,
                case_id=r.case_id,
                proposed_at=r.proposed_at,
                modality=Modality(r.modality),
                status=FollowUpStatus(r.status),
                note=r.note,
            )
            for r in rows
        ]


class SqlAuditLog:
    """RN-08. Deliberadamente no expone update ni delete."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def record(
        self,
        *,
        case_id: str,
        actor_id: str,
        actor_role: Role,
        action: str,
        before_after: dict,
        correlation_id: str | None,
    ) -> None:
        self._s.add(
            m.AuditEventRow(
                audit_id=new_id("AUD"),
                case_id=case_id,
                actor_id=actor_id,
                actor_role=str(actor_role),
                action=action,
                occurred_at=_utcnow(),
                before_after=before_after,
                correlation_id=correlation_id,
            )
        )

    def list_for_case(self, case_id: str) -> list[dict]:
        rows = self._s.scalars(
            select(m.AuditEventRow)
            .where(m.AuditEventRow.case_id == case_id)
            .order_by(m.AuditEventRow.occurred_at, m.AuditEventRow.audit_id)
        )
        return [
            {
                "audit_id": r.audit_id,
                "actor_id": r.actor_id,
                "actor_role": r.actor_role,
                "action": r.action,
                "occurred_at": r.occurred_at.isoformat(),
                "before_after": r.before_after,
                "correlation_id": r.correlation_id,
            }
            for r in rows
        ]


class SqlNotificationCenter:
    """Bandeja interna + outbox, ambos en la transaccion del caso de uso."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def push_inbox(
        self, *, recipient_id: str, case_id: str, type_: str, summary: str
    ) -> None:
        self._s.add(
            m.NotificationRow(
                notif_id=new_id("NTF"),
                recipient_id=recipient_id,
                case_id=case_id,
                type=type_,
                summary=summary,
            )
        )

    def enqueue_mail(
        self,
        *,
        case_id: str,
        event_type: str,
        payload: dict,
        destination: str,
        correlation_id: str | None,
    ) -> None:
        event_id = new_id("EV")
        self._s.add(
            m.OutboxEventRow(
                event_id=event_id,
                case_id=case_id,
                event_type=event_type,
                schema_version=1,
                payload=payload,
                correlation_id=correlation_id,
            )
        )
        # El evento debe existir antes que su entrega: no hay relationship()
        # declarada, asi que el orden de insercion se fuerza aqui.
        self._s.flush()
        self._s.add(
            m.DeliveryRow(
                delivery_id=new_id("DLV"),
                event_id=event_id,
                destination=destination,
                state="PENDING",
                attempt_count=0,
            )
        )

    def inbox_for(self, user_id: str, *, unread_only: bool = False) -> list[dict]:
        stmt = select(m.NotificationRow).where(
            m.NotificationRow.recipient_id == user_id
        )
        if unread_only:
            stmt = stmt.where(m.NotificationRow.read_at.is_(None))
        stmt = stmt.order_by(m.NotificationRow.created_at.desc())
        return [
            {
                "notif_id": r.notif_id,
                "case_id": r.case_id,
                "type": r.type,
                "summary": r.summary,
                "created_at": r.created_at.isoformat(),
                "read_at": r.read_at.isoformat() if r.read_at else None,
            }
            for r in self._s.scalars(stmt)
        ]

    def mark_read(self, notif_id: str, user_id: str) -> bool:
        result = self._s.execute(
            update(m.NotificationRow)
            .where(
                m.NotificationRow.notif_id == notif_id,
                m.NotificationRow.recipient_id == user_id,
                m.NotificationRow.read_at.is_(None),
            )
            .values(read_at=_utcnow())
        )
        return result.rowcount > 0


class SqlPolicyRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def _current_row(self) -> m.RoutingPolicyRow | None:
        return self._s.scalar(
            select(m.RoutingPolicyRow).where(m.RoutingPolicyRow.is_current.is_(True))
        )

    def current(self) -> RoutingPolicy | None:
        row = self._current_row()
        if row is None:
            return None
        rules = tuple(
            RoutingRule(
                match_program=r.get("match_program"),
                match_topic=r.get("match_topic"),
                target_advisor_id=r["target_advisor_id"],
                order=r.get("order", 0),
            )
            for r in row.validated_rules
        )
        return RoutingPolicy(policy_version=row.policy_version, rules=rules)

    def strategy_name(self) -> str:
        row = self._current_row()
        return row.strategy if row else "MANUAL_ONLY"


class SqlSisReader:
    """Lectura del cache del SIS. El refresco lo hace el worker."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def profile_for(self, student_id: str) -> dict | None:
        row = self._s.get(m.StudentProfileCacheRow, student_id)
        if row is None:
            return None
        return {
            "student_id": row.student_id,
            "program_id": row.program_id,
            "academic_summary": row.academic_summary,
            "source_revision": row.source_revision,
            "fetched_at": row.fetched_at.isoformat(),
            "stale": row.stale,
        }
