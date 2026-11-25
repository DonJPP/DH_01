"""Raiz de composicion.

Aqui, y solo aqui, se eligen las implementaciones concretas de cada puerto.
Es el unico punto del sistema donde se nombran a la vez FastAPI, SQLAlchemy y
los adaptadores; por eso el resto del codigo puede probarse sin levantar nada.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from fastapi import Depends, Header, Request

from dh01.application.assignment.service import AssignmentService
from dh01.application.authz.policy import Principal
from dh01.application.cases.service import CaseService
from dh01.application.followup.service import FollowUpService
from dh01.application.notes.service import NotesService
from dh01.application.notifications.service import NotificationService
from dh01.application.reports.service import ReportsService
from dh01.domain.shared.errors import AccessDenied
from dh01.infrastructure.crypto.aes_gcm import build_cipher_from_env
from dh01.infrastructure.db.engine import (
    build_engine,
    build_session_factory,
    create_schema,
)
from dh01.infrastructure.db.unit_of_work import SqlUnitOfWork
from dh01.infrastructure.identity.mock_provider import MockIdentityProvider
from dh01.infrastructure.mail.mock_gateway import MockMailGateway
from dh01.infrastructure.sis.mock_client import MockSisClient


@dataclass
class Container:
    """Agrupa los objetos de larga vida de un proceso."""

    engine: object
    session_factory: object
    cipher: object
    sis_client: MockSisClient
    mail_gateway: MockMailGateway
    cases: CaseService
    assignment: AssignmentService
    notes: NotesService
    follow_ups: FollowUpService
    notifications: NotificationService
    reports: ReportsService

    def uow(self) -> SqlUnitOfWork:
        return SqlUnitOfWork(self.session_factory)


def build_container(db_url: str | None = None) -> Container:
    engine = build_engine(db_url)
    create_schema(engine)
    session_factory = build_session_factory(engine)

    def uow_factory() -> SqlUnitOfWork:
        return SqlUnitOfWork(session_factory)

    cipher = build_cipher_from_env()
    return Container(
        engine=engine,
        session_factory=session_factory,
        cipher=cipher,
        sis_client=MockSisClient(),
        mail_gateway=MockMailGateway(),
        cases=CaseService(uow_factory),
        assignment=AssignmentService(uow_factory),
        notes=NotesService(uow_factory, cipher),
        follow_ups=FollowUpService(uow_factory),
        notifications=NotificationService(uow_factory),
        reports=ReportsService(uow_factory),
    )


def get_container(request: Request) -> Container:
    return request.app.state.container


def get_principal(
    request: Request,
    x_dh01_subject: str | None = Header(default=None, alias="X-DH01-Subject"),
) -> Principal:
    """Resuelve quien actua.

    El cliente declara un sujeto; el servidor lee de la base el rol y el
    programa. El rol que envie el navegador se ignora por completo (RN-10):
    esa es la diferencia entre identificar y autorizar.
    """
    container: Container = request.app.state.container
    from sqlalchemy import select

    from dh01.infrastructure.db import models as m

    with container.uow() as uow:
        provider = MockIdentityProvider(
            lambda subject: uow.session.scalar(
                select(m.UserAccountRow).where(m.UserAccountRow.subject == subject)
            )
        )
        claim = provider.resolve(x_dh01_subject)

    if claim is None:
        raise AccessDenied(
            "No hay una identidad valida en la peticion.",
            detail={"header": "X-DH01-Subject"},
        )
    return Principal(
        user_id=claim.user_id, role=claim.role, program_id=claim.program_id
    )


def get_correlation_id(
    x_correlation_id: str | None = Header(default=None, alias="X-Correlation-Id"),
) -> str | None:
    return x_correlation_id


def expected_version(
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> int | None:
    """Lee la version esperada del caso para el bloqueo optimista.

    Se usa If-Match porque es el encabezado estandar para eso; el valor es el
    row_version que el cliente leyo.
    """
    if if_match is None:
        return None
    cleaned = if_match.strip().strip('"')
    try:
        return int(cleaned)
    except ValueError:
        from dh01.domain.shared.errors import ValidationFailed

        raise ValidationFailed(
            "If-Match debe contener la version numerica del caso."
        ) from None


PrincipalDep = Depends(get_principal)
ContainerDep = Depends(get_container)
