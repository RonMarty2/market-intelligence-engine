"""Envoltura estándar de toda respuesta de MIE: result + trace + evidence.

Regla del contrato (docs/05-contratos-api.md): ningún endpoint devuelve
cifras sin su depuración paso a paso (trace) y sus fuentes (evidence).
"""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class TraceStep(BaseModel):
    paso: int
    accion: str
    entrada: int | str | None = None
    salida: int | str | None = None
    fuente: str | None = None


class Evidence(BaseModel):
    fuente: str
    metodo: str
    confianza: int = Field(ge=0, le=100)
    limitaciones: str | None = None


class Meta(BaseModel):
    request_id: str = Field(default_factory=lambda: str(uuid4()))
    dataset_version: str
    computed_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class Envelope(BaseModel):
    result: dict[str, Any]
    trace: list[TraceStep]
    evidence: list[Evidence]
    meta: Meta
