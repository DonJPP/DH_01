"""Errores del dominio.

Estos errores no conocen HTTP. La capa de interfaces los traduce a codigos de
estado (ver interfaces/http/errors.py). Mantenerlos aqui es lo que permite que
el dominio se pruebe sin levantar el servidor.
"""


class DomainError(Exception):
    """Raiz de todos los errores de negocio."""

    code = "DOMAIN_ERROR"

    def __init__(self, message: str, *, detail: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail or {}


class InvalidTransition(DomainError):
    """RN-04: se pidio una transicion que no existe en V-STATE."""

    code = "INVALID_TRANSITION"


class AdvisorUnavailable(DomainError):
    """RN-03 / US-007: el asesor esta marcado como no disponible."""

    code = "ADVISOR_UNAVAILABLE"


class ValidationFailed(DomainError):
    """Datos obligatorios ausentes o fuera de rango."""

    code = "VALIDATION_FAILED"


class AccessDenied(DomainError):
    """RN-10: el actor no puede ejecutar la operacion sobre este caso."""

    code = "ACCESS_DENIED"


class VersionConflict(DomainError):
    """QS-03: otra operacion modifico el caso primero (bloqueo optimista)."""

    code = "VERSION_CONFLICT"


class NotFound(DomainError):
    """El recurso no existe, o existe pero el actor no puede saberlo."""

    code = "NOT_FOUND"


class DependencyUnavailable(DomainError):
    """Falla una dependencia externa o la llave de cifrado no esta disponible."""

    code = "DEPENDENCY_UNAVAILABLE"
