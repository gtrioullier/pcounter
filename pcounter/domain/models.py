"""Entidad Event y reglas del nombre."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date

from .errors import ValidationError
from .recurrence import RecurrenceRule

MAX_NAME_LENGTH = 60

# Alfabeto español: A-Z, Ñ, vocales con tilde y Ü (güe, pingüino), en mayúscula y minúscula.
_SPANISH_LETTERS = "A-Za-zÁÉÍÓÚÜáéíóúüÑñ"
_LETTER = re.compile(f"[{_SPANISH_LETTERS}]")
_NAME = re.compile(f"[{_SPANISH_LETTERS}]+(?: [{_SPANISH_LETTERS}]+)*")  # palabras de letras separadas por un espacio


def _squash(raw: str) -> str:
    return " ".join(unicodedata.normalize("NFC", raw).split())


def check_name(raw: str) -> str:
    """Devuelve el nombre normalizado (NFC, espacios colapsados) o lanza ValidationError.

    Solo se admiten letras del alfabeto español y espacios entre palabras. Así un nombre jamás se confunde con
    una opción de la CLI («-x») ni con una fecha («25/12/2026»), y puede ir siempre primero en el comando."""
    name = _squash(raw) if isinstance(raw, str) else ""
    if not name:
        raise ValidationError("El nombre es obligatorio.")
    if len(name) > MAX_NAME_LENGTH:
        raise ValidationError(f"El nombre no puede superar los {MAX_NAME_LENGTH} caracteres.")
    if _NAME.fullmatch(name):
        return name
    invalid: list[str] = []
    for ch in name:
        if ch != " " and not _LETTER.fullmatch(ch):
            shown = ch if ch.isprintable() else f"U+{ord(ch):04X}"  # los invisibles se muestran por su código
            if shown not in invalid:
                invalid.append(shown)
    listed = ", ".join(f"«{ch}»" for ch in invalid[:5]) + (" …" if len(invalid) > 5 else "")
    raise ValidationError(
        "El nombre solo admite letras del alfabeto español (incluye Ñ, tildes y Ü) y espacios entre palabras. "
        f"No se aceptan: {listed}."
    )


def name_key(name: str) -> str:
    """Clave de unicidad y de búsqueda: sin distinguir mayúsculas ni formas Unicode equivalentes."""
    return _squash(name).casefold()


@dataclass(frozen=True)
class Event:
    """Un evento con su regla de repetición. Inmutable: para modificarlo se crea uno nuevo con el mismo id."""

    name: str
    rule: RecurrenceRule
    id: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", check_name(self.name))

    @property
    def key(self) -> str:
        return name_key(self.name)

    def with_id(self, event_id: int) -> "Event":
        return replace(self, id=event_id)

    def next_occurrence(self, on_or_after: date) -> date | None:
        return self.rule.next_occurrence(on_or_after)
