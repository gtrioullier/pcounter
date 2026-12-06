"""Objeto de valor que viaja del servicio a las vistas: todo lo necesario para mostrar un contador."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from pcounter.domain.models import Event
from pcounter.domain.status import RagStatus


@dataclass(frozen=True)
class Countdown:
    event: Event
    next_date: date | None
    days_left: int | None
    rag: RagStatus
