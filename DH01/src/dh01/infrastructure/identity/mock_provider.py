"""Adaptador de identidad institucional simulada (X-ID).

ASM-01: no hay acceso a credenciales reales de la universidad, asi que el
proveedor entrega sujetos sinteticos. El contrato que se prueba es el
simulado; eso esta dicho explicitamente en el README y en las limitaciones.

La aplicacion no implementa inicio de sesion: el cliente declara que sujeto
esta usando mediante la cabecera X-DH01-Subject y el servidor resuelve rol y
relacion localmente. Lo que NO se confia del cliente es el rol: eso se lee
siempre de la base (RN-10).
"""

from __future__ import annotations

from dataclasses import dataclass

from dh01.domain.shared.roles import Role


@dataclass(frozen=True, slots=True)
class IdentityClaim:
    subject: str
    user_id: str
    full_name: str
    role: Role
    program_id: str | None


class MockIdentityProvider:
    def __init__(self, lookup) -> None:
        # `lookup` recibe un subject y devuelve la fila de usuario o None.
        self._lookup = lookup

    def resolve(self, subject: str | None) -> IdentityClaim | None:
        if not subject:
            return None
        row = self._lookup(subject)
        if row is None:
            return None
        return IdentityClaim(
            subject=row.subject,
            user_id=row.user_id,
            full_name=row.full_name,
            role=Role(row.role),
            program_id=row.program_id,
        )
