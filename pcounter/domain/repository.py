"""Puerto de persistencia (patrón Repository).

El dominio y la aplicación dependen de esta interfaz; SQLite es solo un adaptador.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from .models import Event


class EventRepository(ABC):
    @abstractmethod
    def add(self, event: Event) -> Event:
        """Guarda un evento nuevo y lo devuelve con su id. Lanza DuplicateNameError."""

    @abstractmethod
    def update(self, event: Event) -> None:
        """Reemplaza el evento con ese id. Lanza EventNotFoundError o DuplicateNameError."""

    @abstractmethod
    def delete(self, event_id: int) -> None:
        """Lanza EventNotFoundError si no existe."""

    @abstractmethod
    def get(self, event_id: int) -> Event:
        """Lanza EventNotFoundError si no existe."""

    @abstractmethod
    def find_by_name(self, name: str) -> Event | None:
        """Búsqueda exacta, sin distinguir mayúsculas. None si no existe."""

    @abstractmethod
    def list_all(self) -> list[Event]:
        """Todos los eventos, ordenados por id."""
