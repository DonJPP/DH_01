"""Mapeo relacional (vista V-DATA).

Un modelo por tabla. Las entidades de dominio no heredan de estas clases: los
repositorios traducen en ambos sentidos. Es mas codigo, pero es lo que impide
que una anotacion de SQLAlchemy se cuele en el nucleo (T-ARCH-01).
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class UserAccountRow(Base):
    __tablename__ = "user_account"

    user_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    subject: Mapped[str] = mapped_column(String(80), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(32), index=True)
    program_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    available: Mapped[bool] = mapped_column(Boolean, default=True)


class TopicRow(Base):
    __tablename__ = "topic"

    topic_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    default_unit: Mapped[str] = mapped_column(String(80))


class RoutingPolicyRow(Base):
    """ADR-004: la politica es dato versionado.

    `validated_rules` guarda reglas ya validadas contra el vocabulario
    permitido; `content_hash` permite detectar manipulacion fuera de la app.
    """

    __tablename__ = "routing_policy"

    policy_version: Mapped[str] = mapped_column(String(40), primary_key=True)
    strategy: Mapped[str] = mapped_column(String(40), default="PROGRAM_THEN_TOPIC")
    validated_rules: Mapped[list] = mapped_column(JSON, default=list)
    content_hash: Mapped[str] = mapped_column(String(64))
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class StudentProfileCacheRow(Base):
    """ADR-006: proyeccion local del SIS, no la fuente oficial."""

    __tablename__ = "student_profile_cache"

    student_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    program_id: Mapped[str] = mapped_column(String(40))
    academic_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    source_revision: Mapped[int] = mapped_column(Integer, default=0)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    stale: Mapped[bool] = mapped_column(Boolean, default=False)


class CaseRow(Base):
    __tablename__ = "case_record"

    case_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(40), index=True)
    opened_by: Mapped[str] = mapped_column(ForeignKey("user_account.user_id"))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    topic_id: Mapped[str | None] = mapped_column(
        ForeignKey("topic.topic_id"), nullable=True
    )
    state: Mapped[str] = mapped_column(String(24), index=True)
    policy_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resolution_category: Mapped[str | None] = mapped_column(String(48), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CaseInfoMessageRow(Base):
    __tablename__ = "case_info_message"

    case_id: Mapped[str] = mapped_column(ForeignKey("case_record.case_id"), primary_key=True)
    case_version: Mapped[int] = mapped_column(primary_key=True)
    action: Mapped[str] = mapped_column(String(24))
    author_id: Mapped[str] = mapped_column(ForeignKey("user_account.user_id"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CaseAssignmentRow(Base):
    """RN-02: como maximo una asignacion activa por caso.

    La garantia no es la aplicacion sino el indice unico parcial de abajo: si
    dos transacciones logran llegar a la vez, la base rechaza la segunda.
    """

    __tablename__ = "case_assignment"

    assignment_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("case_record.case_id"), index=True)
    advisor_id: Mapped[str] = mapped_column(ForeignKey("user_account.user_id"))
    assigned_by: Mapped[str] = mapped_column(ForeignKey("user_account.user_id"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index(
            "ux_case_assignment_active",
            "case_id",
            unique=True,
            sqlite_where=ended_at.is_(None),
            postgresql_where=ended_at.is_(None),
        ),
    )


class ReferralRow(Base):
    __tablename__ = "referral"

    referral_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("case_record.case_id"), index=True)
    from_user: Mapped[str] = mapped_column(ForeignKey("user_account.user_id"))
    to_target: Mapped[str] = mapped_column(String(80))
    transfer_note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AdvisorNoteRow(Base):
    """ADR-002: la columna de contenido es binaria y solo guarda texto cifrado.

    No existe una columna con el texto en claro. T-SEC-02 abre el archivo de
    base de datos y verifica que el texto de la nota no aparece.
    """

    __tablename__ = "advisor_note"

    note_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("case_record.case_id"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("user_account.user_id"))
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    key_id: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RecommendationRow(Base):
    __tablename__ = "recommendation"

    rec_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("case_record.case_id"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("user_account.user_id"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FollowUpRow(Base):
    __tablename__ = "follow_up"

    followup_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("case_record.case_id"), index=True)
    proposed_at: Mapped[datetime] = mapped_column(DateTime)
    modality: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class AuditEventRow(Base):
    """RN-08. La aplicacion solo hace INSERT y SELECT sobre esta tabla."""

    __tablename__ = "audit_event"

    audit_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(40), index=True)
    actor_id: Mapped[str] = mapped_column(String(40))
    actor_role: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(48))
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    before_after: Mapped[dict] = mapped_column(JSON, default=dict)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class NotificationRow(Base):
    """Bandeja interna (ADR-005). No contiene texto de notas."""

    __tablename__ = "notification"

    notif_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    recipient_id: Mapped[str] = mapped_column(
        ForeignKey("user_account.user_id"), index=True
    )
    case_id: Mapped[str] = mapped_column(String(40))
    type: Mapped[str] = mapped_column(String(48))
    summary: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OutboxEventRow(Base):
    """ADR-005: intencion de correo, escrita en la misma transaccion."""

    __tablename__ = "outbox_event"

    event_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(40), index=True)
    event_type: Mapped[str] = mapped_column(String(48))
    schema_version: Mapped[int] = mapped_column(Integer, default=1)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class DeliveryRow(Base):
    __tablename__ = "delivery"

    delivery_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    event_id: Mapped[str] = mapped_column(
        ForeignKey("outbox_event.event_id"), index=True
    )
    destination: Mapped[str] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (
        UniqueConstraint("event_id", "destination", name="ux_delivery_event_dest"),
    )
