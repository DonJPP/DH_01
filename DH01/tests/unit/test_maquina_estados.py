"""T-LIFE-01 (nivel unitario) - transiciones de V-STATE.

Recorre la matriz completa accion x estado y verifica que solo existan las
transiciones dibujadas en la vista. Es la prueba que respalda RN-04.
"""

from __future__ import annotations

import pytest

from dh01.domain.case.states import (
    TRANSITIONS,
    CaseAction,
    CaseState,
    find_transition,
)
from dh01.domain.shared.errors import InvalidTransition
from dh01.domain.shared.roles import Role

DEFINIDAS = {(t.action, t.source) for t in TRANSITIONS}


@pytest.mark.parametrize("accion", list(CaseAction))
@pytest.mark.parametrize("origen", list(CaseState))
def test_solo_existen_las_transiciones_de_la_vista(accion, origen):
    if (accion, origen) in DEFINIDAS:
        assert find_transition(accion, origen).source is origen
    else:
        with pytest.raises(InvalidTransition):
            find_transition(accion, origen)


def test_los_estados_terminales_no_tienen_salida():
    for terminal in (CaseState.CLOSED, CaseState.CANCELLED):
        salidas = [t for t in TRANSITIONS if t.source is terminal]
        assert salidas == [], f"{terminal} no deberia tener transiciones de salida"


def test_el_camino_principal_del_vertical_slice_esta_completo():
    camino = [
        (CaseAction.SUBMIT, CaseState.DRAFT, CaseState.SUBMITTED),
        (CaseAction.TRIAGE, CaseState.SUBMITTED, CaseState.TRIAGE),
        (CaseAction.ASSIGN, CaseState.TRIAGE, CaseState.ASSIGNED),
        (CaseAction.START_WORK, CaseState.ASSIGNED, CaseState.IN_PROGRESS),
        (CaseAction.RESOLVE, CaseState.IN_PROGRESS, CaseState.RESOLVED),
        (CaseAction.CLOSE, CaseState.RESOLVED, CaseState.CLOSED),
    ]
    for accion, origen, destino in camino:
        assert find_transition(accion, origen).target is destino


def test_el_coordinador_de_asesoria_puede_reabrir_un_caso_resuelto():
    reapertura = find_transition(CaseAction.REOPEN, CaseState.RESOLVED)
    assert reapertura.target is CaseState.IN_PROGRESS
    assert reapertura.allowed_roles == {Role.ADVISING_COORDINATOR}


def test_cancelar_no_existe_despues_de_iniciar_la_atencion():
    """CL-005: el estudiante cancela solo antes de IN_PROGRESS."""
    for estado in (CaseState.IN_PROGRESS, CaseState.MORE_INFO, CaseState.RESOLVED):
        with pytest.raises(InvalidTransition):
            find_transition(CaseAction.CANCEL, estado)
