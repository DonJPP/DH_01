"""Construccion del motor y de la sesion.

SQLite se usa para que la demostracion arranque sin instalar un servidor de
base de datos. Las dos opciones que se activan abajo (claves foraneas y
journal WAL) acercan su comportamiento al del motor previsto en el diseno;
las diferencias que quedan estan en docs/divergencias.md.
"""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from dh01.infrastructure.db.models import Base

DEFAULT_DB_PATH = Path(os.environ.get("DH01_DB_PATH", "dh01.db")).resolve()


def build_engine(url: str | None = None) -> Engine:
    url = url or os.environ.get("DH01_DB_URL") or f"sqlite:///{DEFAULT_DB_PATH}"
    engine = create_engine(url, future=True)

    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record):  # noqa: ANN001
            cursor = dbapi_connection.cursor()
            # Sin esto SQLite ignora las claves foraneas declaradas.
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=4000")
            cursor.close()

    return engine


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


def create_schema(engine: Engine) -> None:
    Base.metadata.create_all(engine)
