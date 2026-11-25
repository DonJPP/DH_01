"""Evaluador de politica de ruteo (ADR-004).

La politica es dato versionado, no codigo. El vocabulario es pequeno a
proposito: programa, tema y disponibilidad. No se aceptan scripts, por lo que
cambiar una regla no puede introducir codigo arbitrario en el servidor.

El patron es Strategy: el servicio de asignacion pide una sugerencia y no sabe
con que criterio se produjo.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from dh01.domain.assignment.entities import Advisor


@dataclass(frozen=True, slots=True)
class RoutingRule:
    """Una regla declarativa.

    match_program / match_topic en None significan comodin.
    """

    match_program: str | None
    match_topic: str | None
    target_advisor_id: str
    order: int = 0


@dataclass(frozen=True, slots=True)
class RoutingPolicy:
    policy_version: str
    rules: tuple[RoutingRule, ...]


@dataclass(frozen=True, slots=True)
class RoutingRequest:
    program_id: str | None
    topic_id: str | None


class RoutingStrategy(Protocol):
    name: str

    def suggest(
        self,
        policy: RoutingPolicy,
        request: RoutingRequest,
        candidates: list[Advisor],
    ) -> Advisor | None: ...


class ProgramThenTopicStrategy:
    """Estrategia por defecto.

    Elige la regla mas especifica que coincida (programa y tema pesan mas que
    un comodin) y verifica que el asesor destino este disponible. Si no hay
    regla aplicable devuelve None y el coordinador asigna manualmente.
    """

    name = "PROGRAM_THEN_TOPIC"

    def suggest(
        self,
        policy: RoutingPolicy,
        request: RoutingRequest,
        candidates: list[Advisor],
    ) -> Advisor | None:
        by_id = {a.user_id: a for a in candidates if a.available}
        best: tuple[int, int, RoutingRule] | None = None

        for rule in policy.rules:
            if rule.match_program is not None and rule.match_program != request.program_id:
                continue
            if rule.match_topic is not None and rule.match_topic != request.topic_id:
                continue
            if rule.target_advisor_id not in by_id:
                continue
            specificity = (rule.match_program is not None) + (rule.match_topic is not None)
            key = (specificity, -rule.order)
            if best is None or key > (best[0], best[1]):
                best = (specificity, -rule.order, rule)

        if best is None:
            return None
        return by_id[best[2].target_advisor_id]


class ManualOnlyStrategy:
    """Desactiva el ruteo automatico sin tocar el servicio de asignacion.

    Existe para demostrar QS-05: cambiar de estrategia no obliga a modificar
    el evaluador ni el esquema de datos.
    """

    name = "MANUAL_ONLY"

    def suggest(self, policy, request, candidates) -> Advisor | None:
        return None
