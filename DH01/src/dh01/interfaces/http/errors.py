"""Traduccion de errores de dominio a HTTP.

El mapeo vive aqui y en ningun otro sitio. Los servicios levantan errores de
negocio; esta capa decide el codigo. Ningun mensaje revela contenido de otros
casos ni de notas (seccion 10 del documento de arquitectura).
"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from dh01.domain.shared.errors import (
    AccessDenied,
    AdvisorUnavailable,
    DependencyUnavailable,
    DomainError,
    InvalidTransition,
    NotFound,
    ValidationFailed,
    VersionConflict,
)

STATUS_BY_ERROR: dict[type[DomainError], int] = {
    ValidationFailed: 422,
    AccessDenied: 403,
    NotFound: 404,
    InvalidTransition: 409,
    AdvisorUnavailable: 409,
    VersionConflict: 412,
    DependencyUnavailable: 503,
}


def status_for(error: DomainError) -> int:
    return STATUS_BY_ERROR.get(type(error), 400)


async def domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(
        status_code=status_for(exc),
        content={
            "error": exc.code,
            "message": exc.message,
            "detail": exc.detail,
        },
    )
