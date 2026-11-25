"""Matriz de autorizacion a nivel unitario (ADR-003).

Comprueba la politica sin levantar la aplicacion. La version por HTTP esta en
tests/security/test_matriz_acceso.py; esta sirve para localizar rapido que
regla se rompio.
"""

from __future__ import annotations

import pytest

from dh01.application.authz.policy import (
    CaseContext,
    Operation,
    Principal,
    is_allowed,
)
from dh01.domain.case.states import CaseState
from dh01.domain.shared.roles import CaseRelation, Role


def ctx(relacion: CaseRelation) -> CaseContext:
    return CaseContext(case_id="C-1", state=CaseState.IN_PROGRESS, relation=relacion)


@pytest.mark.parametrize(
    "rol,relacion,esperado",
    [
        (Role.ADVISOR, CaseRelation.ASSIGNED_ADVISOR, True),
        (Role.ADVISING_COORDINATOR, CaseRelation.NONE, True),
        (Role.ADVISOR, CaseRelation.PREVIOUS_ADVISOR, False),
        (Role.ADVISOR, CaseRelation.NONE, False),
        (Role.STUDENT, CaseRelation.OWNER, False),
        (Role.PROGRAM_COORDINATOR, CaseRelation.NONE, False),
        (Role.IT_SERVICES, CaseRelation.NONE, False),
    ],
)
def test_lectura_de_notas_sigue_cl_003(rol, relacion, esperado):
    principal = Principal(user_id="U-1", role=rol)
    assert is_allowed(principal, Operation.NOTE_READ, ctx(relacion)) is esperado


@pytest.mark.parametrize(
    "rol,relacion,esperado",
    [
        (Role.STUDENT, CaseRelation.OWNER, True),
        (Role.STUDENT, CaseRelation.NONE, False),
        (Role.ADVISOR, CaseRelation.ASSIGNED_ADVISOR, True),
        (Role.ADVISING_COORDINATOR, CaseRelation.NONE, True),
    ],
)
def test_lectura_de_recomendaciones(rol, relacion, esperado):
    principal = Principal(user_id="U-1", role=rol)
    assert (
        is_allowed(principal, Operation.RECOMMENDATION_READ, ctx(relacion)) is esperado
    )


def test_el_asesor_saliente_pierde_el_acceso_a_las_notas():
    """Decision 5 de la seccion 2: al reasignar, el saliente deja de leer."""
    saliente = Principal(user_id="U-ASE-001", role=Role.ADVISOR)
    assert is_allowed(saliente, Operation.NOTE_READ, ctx(CaseRelation.PREVIOUS_ADVISOR)) is False
    # Pero conserva visibilidad del caso para poder explicar su actuacion.
    assert is_allowed(saliente, Operation.CASE_READ, ctx(CaseRelation.PREVIOUS_ADVISOR)) is True


def test_se_deniega_por_defecto_cuando_falta_contexto():
    """Si la operacion exige relacion y no hay caso, no se permite."""
    asesor = Principal(user_id="U-1", role=Role.ADVISOR)
    assert is_allowed(asesor, Operation.NOTE_READ, None) is False


def test_solo_la_coordinacion_de_asesoria_asigna():
    for rol in Role:
        principal = Principal(user_id="U-1", role=rol)
        permitido = is_allowed(principal, Operation.CASE_ASSIGN, ctx(CaseRelation.NONE))
        assert permitido is (rol is Role.ADVISING_COORDINATOR)
