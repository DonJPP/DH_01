"""Servicio de Notificaciones: bandeja interna del usuario.

ASM-04 hablaba de alertas "en tiempo real". La decision 6 de la seccion 2
reinterpreto eso como "visible en la siguiente consulta": hay bandeja, no hay
push. Es una limitacion declarada, no un descuido.
"""

from __future__ import annotations

from dh01.application.authz.policy import Principal
from dh01.domain.shared.errors import NotFound


class NotificationService:
    def __init__(self, uow_factory) -> None:
        self._uow_factory = uow_factory

    def inbox(self, principal: Principal, *, unread_only: bool = False) -> list[dict]:
        # Cada quien ve solo su bandeja: el filtro es el propio user_id del
        # principal, que viene del servidor y no del cliente.
        with self._uow_factory() as uow:
            return uow.notifications.inbox_for(
                principal.user_id, unread_only=unread_only
            )

    def mark_read(self, principal: Principal, notif_id: str) -> dict:
        with self._uow_factory() as uow:
            changed = uow.notifications.mark_read(notif_id, principal.user_id)
            if not changed:
                raise NotFound(
                    "La notificacion no existe o ya fue leida.",
                    detail={"notif_id": notif_id},
                )
            uow.commit()
            return {"notif_id": notif_id, "read": True}
