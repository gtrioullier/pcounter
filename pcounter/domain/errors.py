"""Errores esperables de la aplicación.

Todos heredan de PCounterError: las capas de presentación capturan esa base y muestran
el mensaje al usuario; cualquier otra excepción es un bug y debe propagarse.
"""
from __future__ import annotations

from typing import Sequence


class PCounterError(Exception):
    """Base de todos los errores controlados de pcounter."""


class ValidationError(PCounterError):
    """Datos inválidos: nombre vacío, fecha faltante, intervalo fuera de rango..."""


class DuplicateNameError(PCounterError):
    def __init__(self, name: str) -> None:
        super().__init__(f"Ya existe un contador llamado «{name}».")
        self.name = name


class EventNotFoundError(PCounterError):
    def __init__(self, ref: int | str, suggestions: Sequence[str] = ()) -> None:
        if isinstance(ref, int):
            message = "El contador ya no existe (¿lo eliminaron desde otra ventana?)."
        else:
            message = f"No existe el contador «{ref}»."
            if suggestions:
                message += " ¿Quisiste decir: " + ", ".join(suggestions) + "?"
        super().__init__(message)
        self.ref = ref
        self.suggestions = tuple(suggestions)


class AmbiguousNameError(PCounterError):
    def __init__(self, query: str, candidates: Sequence[str]) -> None:
        super().__init__(f"«{query}» coincide con varios contadores: {', '.join(candidates)}.")
        self.query = query
        self.candidates = tuple(candidates)


class StorageError(PCounterError):
    """Falla de la capa de persistencia (disco, permisos, base corrupta o de versión futura)."""
