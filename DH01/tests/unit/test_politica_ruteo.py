"""T-POL-01 (nivel unitario) - evaluador de ruteo (ADR-004)."""

from __future__ import annotations

from dh01.domain.assignment.entities import Advisor
from dh01.domain.assignment.routing import (
    ManualOnlyStrategy,
    ProgramThenTopicStrategy,
    RoutingPolicy,
    RoutingRequest,
    RoutingRule,
)

CANDIDATOS = [
    Advisor("U-ASE-001", "Patricia Moreno", "PROG-SIS", True),
    Advisor("U-ASE-002", "Ricardo Castro", "PROG-IND", True),
    Advisor("U-ASE-003", "Nelson Gomez", "PROG-SIS", False),
]


def politica(reglas) -> RoutingPolicy:
    return RoutingPolicy(policy_version="POL-TEST", rules=tuple(reglas))


def test_la_regla_por_programa_sugiere_al_asesor_correcto():
    estrategia = ProgramThenTopicStrategy()
    p = politica([RoutingRule("PROG-IND", None, "U-ASE-002")])
    elegido = estrategia.suggest(p, RoutingRequest("PROG-IND", "T-CURSOS"), CANDIDATOS)
    assert elegido.user_id == "U-ASE-002"


def test_gana_la_regla_mas_especifica():
    estrategia = ProgramThenTopicStrategy()
    p = politica(
        [
            RoutingRule("PROG-SIS", None, "U-ASE-001"),
            RoutingRule("PROG-SIS", "T-ORIENT", "U-ASE-002"),
        ]
    )
    elegido = estrategia.suggest(p, RoutingRequest("PROG-SIS", "T-ORIENT"), CANDIDATOS)
    assert elegido.user_id == "U-ASE-002"


def test_nunca_sugiere_un_asesor_no_disponible():
    """RN-03 tambien aplica al ruteo automatico, no solo a la asignacion."""
    estrategia = ProgramThenTopicStrategy()
    p = politica([RoutingRule("PROG-SIS", None, "U-ASE-003")])
    assert estrategia.suggest(p, RoutingRequest("PROG-SIS", None), CANDIDATOS) is None


def test_sin_regla_aplicable_no_hay_sugerencia():
    estrategia = ProgramThenTopicStrategy()
    p = politica([RoutingRule("PROG-XYZ", None, "U-ASE-001")])
    assert estrategia.suggest(p, RoutingRequest("PROG-SIS", None), CANDIDATOS) is None


def test_cambiar_la_regla_cambia_el_destino_sin_tocar_el_evaluador():
    """QS-05: la politica es dato; el evaluador no se modifica."""
    estrategia = ProgramThenTopicStrategy()
    peticion = RoutingRequest("PROG-SIS", "T-CURSOS")

    antes = estrategia.suggest(
        politica([RoutingRule("PROG-SIS", None, "U-ASE-001")]), peticion, CANDIDATOS
    )
    despues = estrategia.suggest(
        politica([RoutingRule("PROG-SIS", None, "U-ASE-002")]), peticion, CANDIDATOS
    )

    assert antes.user_id == "U-ASE-001"
    assert despues.user_id == "U-ASE-002"


def test_la_estrategia_manual_desactiva_el_ruteo_automatico():
    p = politica([RoutingRule("PROG-SIS", None, "U-ASE-001")])
    assert ManualOnlyStrategy().suggest(p, RoutingRequest("PROG-SIS", None), CANDIDATOS) is None
