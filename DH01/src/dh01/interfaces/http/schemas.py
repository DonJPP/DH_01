"""Modelos de entrada y salida de la API.

Pydantic solo vive en esta capa. Las entidades de dominio no heredan de
BaseModel a proposito: si lo hicieran, el nucleo dependeria del framework.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DraftIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=4000)
    topic_id: str | None = None


class TriageIn(BaseModel):
    topic_id: str


class AssignIn(BaseModel):
    advisor_id: str


class ReferIn(BaseModel):
    to_target: str = Field(min_length=1, max_length=80)
    transfer_note: str = Field(min_length=10, max_length=2000)


class ResolveIn(BaseModel):
    resolution_category: str


class InfoMessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class NoteIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


class RecommendationIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class FollowUpIn(BaseModel):
    proposed_at: datetime
    modality: str
    note: str | None = Field(default=None, max_length=1000)


class AvailabilityIn(BaseModel):
    available: bool
