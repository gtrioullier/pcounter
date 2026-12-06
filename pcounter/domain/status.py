"""Semáforo RAG (rojo / ámbar / verde) según los días que faltan."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class RagStatus(str, Enum):
    RED = "red"
    AMBER = "amber"
    GREEN = "green"
    NONE = "none"  # sin próximas fechas


@dataclass(frozen=True)
class RagPolicy:
    """Umbrales configurables: rojo hasta `red_max_days`, ámbar hasta `amber_max_days`, verde después."""

    red_max_days: int = 7
    amber_max_days: int = 30

    def __post_init__(self) -> None:
        if not 0 <= self.red_max_days < self.amber_max_days:
            raise ValueError("Se requiere 0 <= red_max_days < amber_max_days.")

    def classify(self, days_left: int | None) -> RagStatus:
        if days_left is None:
            return RagStatus.NONE
        if days_left <= self.red_max_days:
            return RagStatus.RED
        if days_left <= self.amber_max_days:
            return RagStatus.AMBER
        return RagStatus.GREEN
