"""Servicio de Notas y Recomendaciones (ADR-002, ADR-003).

Es el modulo que concentra el driver de confidencialidad AD-01. Dos reglas lo
gobiernan:

1. Nota y recomendacion son entidades distintas. La lectura del estudiante
   pasa por `list_recommendations` y no tiene ninguna ruta hacia el
   repositorio de notas.
2. La nota se cifra en la aplicacion antes de persistir. Ni la base, ni la
   auditoria, ni las notificaciones ven el texto.
"""

from __future__ import annotations

from datetime import datetime, timezone

from dh01.application.authz.policy import Operation, Principal, authorize
from dh01.application.context import build_context
from dh01.domain.notes.entities import AdvisorNote, Recommendation
from dh01.domain.shared.errors import NotFound, ValidationFailed
from dh01.infrastructure.db.repositories import new_id


def _now() -> datetime:
    return datetime.now(timezone.utc)


class NotesService:
    def __init__(self, uow_factory, cipher) -> None:
        self._uow_factory = uow_factory
        self._cipher = cipher

    # ---- notas privadas -------------------------------------------------

    def write_note(
        self,
        principal: Principal,
        case_id: str,
        content: str,
        *,
        correlation_id: str | None = None,
    ) -> dict:
        with self._uow_factory() as uow:
            case = self._load(uow, case_id)
            authorize(
                principal, Operation.NOTE_WRITE, build_context(uow, principal, case)
            )
            if not case.accepts_notes:
                raise ValidationFailed(
                    "El caso no admite notas en su estado actual.",
                    detail={"state": str(case.state)},
                )

            note = AdvisorNote(
                note_id=new_id("NOT"),
                case_id=case_id,
                author_id=principal.user_id,
                content=content,
                created_at=_now(),
            )
            note.validate()

            # El cifrado ocurre antes de tocar el repositorio. Si la llave no
            # esta disponible esto levanta DependencyUnavailable y no se
            # escribe nada, ni siquiera el evento de auditoria.
            ciphertext, key_id = self._cipher.encrypt(note.content)
            uow.notes.add(note, ciphertext=ciphertext, key_id=key_id)

            uow.audit.record(
                case_id=case_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="NOTE_CREATED",
                # Solo metadatos. El texto de la nota nunca entra aqui.
                before_after={"after": {"note_id": note.note_id, "length": len(content)}},
                correlation_id=correlation_id,
            )
            uow.commit()
            return {
                "note_id": note.note_id,
                "case_id": case_id,
                "created_at": note.created_at.isoformat(),
            }

    def list_notes(self, principal: Principal, case_id: str) -> list[dict]:
        """CL-003: solo el asesor asignado actual y el coordinador de asesoria.

        Si el actor no pasa la autorizacion, la respuesta no contiene ningun
        campo de la nota, ni siquiera cuantas hay.
        """
        with self._uow_factory() as uow:
            case = self._load(uow, case_id)
            authorize(
                principal, Operation.NOTE_READ, build_context(uow, principal, case)
            )
            rows = uow.notes.list_for_case(case_id)
            return [
                {
                    "note_id": note_id,
                    "author_id": author_id,
                    "content": self._cipher.decrypt(ciphertext, key_id),
                    "created_at": created_at.isoformat(),
                }
                for note_id, author_id, ciphertext, key_id, created_at in rows
            ]

    # ---- recomendaciones -------------------------------------------------

    def publish_recommendation(
        self,
        principal: Principal,
        case_id: str,
        content: str,
        *,
        correlation_id: str | None = None,
    ) -> dict:
        with self._uow_factory() as uow:
            case = self._load(uow, case_id)
            authorize(
                principal,
                Operation.RECOMMENDATION_WRITE,
                build_context(uow, principal, case),
            )
            if not case.accepts_notes:
                raise ValidationFailed(
                    "El caso no admite recomendaciones en su estado actual.",
                    detail={"state": str(case.state)},
                )

            rec = Recommendation(
                rec_id=new_id("REC"),
                case_id=case_id,
                author_id=principal.user_id,
                content=content,
                created_at=_now(),
            )
            rec.validate()
            uow.recommendations.add(rec)
            uow.audit.record(
                case_id=case_id,
                actor_id=principal.user_id,
                actor_role=principal.role,
                action="RECOMMENDATION_PUBLISHED",
                before_after={"after": {"rec_id": rec.rec_id}},
                correlation_id=correlation_id,
            )
            uow.notifications.push_inbox(
                recipient_id=case.opened_by,
                case_id=case_id,
                type_="RECOMMENDATION_PUBLISHED",
                summary="Hay una nueva recomendacion en su caso.",
            )
            uow.commit()
            return {
                "rec_id": rec.rec_id,
                "case_id": case_id,
                "created_at": rec.created_at.isoformat(),
            }

    def list_recommendations(self, principal: Principal, case_id: str) -> list[dict]:
        with self._uow_factory() as uow:
            case = self._load(uow, case_id)
            authorize(
                principal,
                Operation.RECOMMENDATION_READ,
                build_context(uow, principal, case),
            )
            return [
                {
                    "rec_id": r.rec_id,
                    "author_id": r.author_id,
                    "content": r.content,
                    "created_at": r.created_at.isoformat(),
                }
                for r in uow.recommendations.list_for_case(case_id)
            ]

    @staticmethod
    def _load(uow, case_id: str):
        case = uow.cases.get(case_id)
        if case is None:
            raise NotFound("El caso no existe.", detail={"case_id": case_id})
        return case
