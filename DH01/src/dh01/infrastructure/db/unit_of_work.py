"""Implementacion de la Unit of Work (ADR-001).

Una instancia por caso de uso. Al entrar abre la sesion y arma los
repositorios; al salir, si no hubo commit explicito, revierte. Esto es lo que
garantiza RN-08: la mutacion de negocio, el evento de auditoria y la escritura
en el outbox comparten transaccion.
"""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from dh01.infrastructure.db.repositories import (
    SqlAssignmentRepository,
    SqlAuditLog,
    SqlCaseRepository,
    SqlFollowUpRepository,
    SqlNotificationCenter,
    SqlNoteRepository,
    SqlPolicyRepository,
    SqlRecommendationRepository,
    SqlSisReader,
)


class SqlUnitOfWork:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self.session: Session | None = None
        self._committed = False

    def __enter__(self) -> "SqlUnitOfWork":
        self.session = self._session_factory()
        self._committed = False
        self.cases = SqlCaseRepository(self.session)
        self.assignments = SqlAssignmentRepository(self.session)
        self.notes = SqlNoteRepository(self.session)
        self.recommendations = SqlRecommendationRepository(self.session)
        self.follow_ups = SqlFollowUpRepository(self.session)
        self.audit = SqlAuditLog(self.session)
        self.notifications = SqlNotificationCenter(self.session)
        self.policies = SqlPolicyRepository(self.session)
        self.sis = SqlSisReader(self.session)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        assert self.session is not None
        if not self._committed:
            self.session.rollback()
        self.session.close()
        self.session = None

    def commit(self) -> None:
        assert self.session is not None
        self.session.commit()
        self._committed = True

    def rollback(self) -> None:
        assert self.session is not None
        self.session.rollback()
