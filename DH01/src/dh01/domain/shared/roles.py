"""Roles y relaciones con el caso.

Los cinco roles salen de la decision 8 de la seccion 2 del documento de
arquitectura: la Vision listaba cuatro y US-007 mencionaba un administrador
del sistema; se unificaron en estos cinco.
"""

from enum import StrEnum


class Role(StrEnum):
    STUDENT = "STUDENT"
    ADVISOR = "ADVISOR"
    PROGRAM_COORDINATOR = "PROGRAM_COORDINATOR"
    ADVISING_COORDINATOR = "ADVISING_COORDINATOR"
    IT_SERVICES = "IT_SERVICES"


class CaseRelation(StrEnum):
    """Relacion del actor con un caso concreto.

    La autorizacion de DH-01 no depende solo del rol: un asesor puede leer las
    notas de un caso unicamente mientras sea el asignado (CL-003).
    """

    OWNER = "OWNER"
    ASSIGNED_ADVISOR = "ASSIGNED_ADVISOR"
    PREVIOUS_ADVISOR = "PREVIOUS_ADVISOR"
    SAME_PROGRAM = "SAME_PROGRAM"
    NONE = "NONE"
