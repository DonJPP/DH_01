"""Datos sinteticos de demostracion.

Ningun dato corresponde a una persona real (RN-12). Los identificadores de
estudiante siguen el formato S-000x que usa el contrato del SIS simulado.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select

from dh01.infrastructure.db import models as m

TOPICS = [
    ("T-CURSOS", "Seleccion de cursos", "Asesoria Central"),
    ("T-PLAN", "Planificacion academica", "Asesoria Central"),
    ("T-PROGRESO", "Requisitos de progreso", "Facultad"),
    ("T-RETIRO", "Retiro y cancelacion de materias", "Registro"),
    ("T-ORIENT", "Orientacion profesional", "Asesoria Central"),
]

USERS = [
    # subject, user_id, nombre, rol, programa, disponible
    ("est.lrojas", "U-EST-001", "Laura Rojas", "STUDENT", "PROG-SIS", True),
    ("est.jmendez", "U-EST-002", "Julian Mendez", "STUDENT", "PROG-IND", True),
    ("est.cvargas", "U-EST-003", "Camila Vargas", "STUDENT", "PROG-SIS", True),
    ("ase.pmoreno", "U-ASE-001", "Patricia Moreno", "ADVISOR", "PROG-SIS", True),
    ("ase.rcastro", "U-ASE-002", "Ricardo Castro", "ADVISOR", "PROG-IND", True),
    ("ase.ngomez", "U-ASE-003", "Nelson Gomez", "ADVISOR", "PROG-SIS", False),
    ("cop.mherrera", "U-COP-001", "Marcela Herrera", "PROGRAM_COORDINATOR", "PROG-SIS", True),
    ("coa.dsalas", "U-COA-001", "Diego Salas", "ADVISING_COORDINATOR", None, True),
    ("ti.soporte", "U-TI-001", "Mesa de Servicios TI", "IT_SERVICES", None, True),
]

SIS_PROFILES = [
    {
        "studentId": "U-EST-001",
        "programId": "PROG-SIS",
        "sourceRevision": 17,
        "academicSummary": {"creditsApproved": 96, "currentTerm": "2026-2", "gpaBand": "B", "grades": [{"subject": "Matemáticas", "grade": 3.2}, {"subject": "Programación", "grade": 3.8}, {"subject": "Estadística", "grade": 3.5}]},
        "sourceUpdatedAt": "2026-10-01T12:00:00Z",
    },
    {
        "studentId": "U-EST-002",
        "programId": "PROG-IND",
        "sourceRevision": 11,
        "academicSummary": {"creditsApproved": 54, "currentTerm": "2026-2", "gpaBand": "C", "grades": [{"subject": "Matemáticas", "grade": 2.7}, {"subject": "Programación", "grade": 3.1}, {"subject": "Estadística", "grade": 2.9}]},
        "sourceUpdatedAt": "2026-10-01T12:00:00Z",
    },
    {
        "studentId": "U-EST-003",
        "programId": "PROG-SIS",
        "sourceRevision": 9,
        "academicSummary": {"creditsApproved": 132, "currentTerm": "2026-2", "gpaBand": "A", "grades": [{"subject": "Matemáticas", "grade": 4.5}, {"subject": "Programación", "grade": 4.2}, {"subject": "Estadística", "grade": 4.7}]},
        "sourceUpdatedAt": "2026-10-01T12:00:00Z",
    },
]

ROUTING_RULES = [
    {"match_program": "PROG-SIS", "match_topic": None, "target_advisor_id": "U-ASE-001", "order": 10},
    {"match_program": "PROG-IND", "match_topic": None, "target_advisor_id": "U-ASE-002", "order": 10},
    {"match_program": None, "match_topic": "T-ORIENT", "target_advisor_id": "U-ASE-002", "order": 20},
]


def _hash(rules: list[dict]) -> str:
    return hashlib.sha256(
        json.dumps(rules, sort_keys=True).encode("utf-8")
    ).hexdigest()


def seed_if_empty(container) -> bool:
    """Carga el conjunto sintetico si la base esta vacia. Es idempotente."""
    with container.uow() as uow:
        session = uow.session
        if session.scalar(select(m.UserAccountRow).limit(1)) is not None:
            _seed_sis_client(container)
            return False

        for topic_id, name, unit in TOPICS:
            session.add(
                m.TopicRow(topic_id=topic_id, name=name, default_unit=unit)
            )

        for subject, user_id, name, role, program, available in USERS:
            session.add(
                m.UserAccountRow(
                    user_id=user_id,
                    subject=subject,
                    full_name=name,
                    role=role,
                    program_id=program,
                    available=available,
                )
            )

        for profile in SIS_PROFILES:
            session.add(
                m.StudentProfileCacheRow(
                    student_id=profile["studentId"],
                    program_id=profile["programId"],
                    academic_summary=profile["academicSummary"],
                    source_revision=profile["sourceRevision"],
                    fetched_at=datetime.now(timezone.utc),
                    stale=False,
                )
            )

        session.add(
            m.RoutingPolicyRow(
                policy_version="POL-2026-2.1",
                strategy="PROGRAM_THEN_TOPIC",
                validated_rules=ROUTING_RULES,
                content_hash=_hash(ROUTING_RULES),
                is_current=True,
            )
        )
        uow.commit()

    _seed_sis_client(container)
    return True


def _seed_sis_client(container) -> None:
    for profile in SIS_PROFILES:
        container.sis_client.seed(profile)