"""Reglas de repetición (patrón Strategy) y su fábrica (patrón Factory).

Cada regla sabe calcular su próxima ocurrencia. Agregar un tipo nuevo de repetición
es crear una clase y registrarla en _BUILDERS; nada más cambia.
"""
from __future__ import annotations

import calendar
from abc import ABC, abstractmethod
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from typing import Callable, ClassVar, Iterable

from .errors import ValidationError

MIN_YEAR, MAX_YEAR = 1900, 2200
MAX_INTERVAL = 3650


class RecurrenceKind(str, Enum):
    """Identificadores estables: son los valores que se guardan en la base de datos."""

    ONCE = "once"
    EVERY_N_DAYS = "every_n_days"
    EVERY_N_MONTHS = "every_n_months"
    SPECIFIC_DATES = "specific_dates"


def add_months(d: date, months: int) -> date:
    """Suma meses calendario; si el día no existe en el mes destino, usa el último (31/01 + 1 mes = 28/02)."""
    index = d.month - 1 + months
    year, month = d.year + index // 12, index % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def _check_date(value: date) -> date:
    if not isinstance(value, date):
        raise ValidationError("Fecha inválida.")
    if not MIN_YEAR <= value.year <= MAX_YEAR:
        raise ValidationError(f"La fecha debe estar entre los años {MIN_YEAR} y {MAX_YEAR}.")
    return value


def _check_interval(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_INTERVAL:
        raise ValidationError(f"El intervalo debe ser un entero entre 1 y {MAX_INTERVAL}.")
    return value


@dataclass(frozen=True)
class RuleParts:
    """Representación neutra de una regla, pensada para persistirla sin que la infraestructura conozca las clases."""

    kind: RecurrenceKind
    interval: int = 1
    start: date | None = None
    dates: tuple[date, ...] = ()


class RecurrenceRule(ABC):
    """Estrategia: calcula cuándo ocurre el evento."""

    kind: ClassVar[RecurrenceKind]

    @abstractmethod
    def next_occurrence(self, on_or_after: date) -> date | None:
        """Primera ocurrencia en o después de `on_or_after`, o None si no quedan."""

    @abstractmethod
    def parts(self) -> RuleParts:
        """Desarma la regla en datos primitivos."""


@dataclass(frozen=True)
class OnceRule(RecurrenceRule):
    on: date
    kind: ClassVar[RecurrenceKind] = RecurrenceKind.ONCE

    def __post_init__(self) -> None:
        _check_date(self.on)

    def next_occurrence(self, on_or_after: date) -> date | None:
        return self.on if self.on >= on_or_after else None

    def parts(self) -> RuleParts:
        return RuleParts(self.kind, 1, self.on)


@dataclass(frozen=True)
class EveryNDaysRule(RecurrenceRule):
    start: date
    interval: int
    kind: ClassVar[RecurrenceKind] = RecurrenceKind.EVERY_N_DAYS

    def __post_init__(self) -> None:
        _check_date(self.start)
        _check_interval(self.interval)

    def next_occurrence(self, on_or_after: date) -> date | None:
        if self.start >= on_or_after:
            return self.start
        elapsed = (on_or_after - self.start).days
        steps = -(-elapsed // self.interval)  # división hacia arriba
        return self.start + timedelta(days=steps * self.interval)

    def parts(self) -> RuleParts:
        return RuleParts(self.kind, self.interval, self.start)


@dataclass(frozen=True)
class EveryNMonthsRule(RecurrenceRule):
    start: date
    interval: int
    kind: ClassVar[RecurrenceKind] = RecurrenceKind.EVERY_N_MONTHS

    def __post_init__(self) -> None:
        _check_date(self.start)
        _check_interval(self.interval)

    def next_occurrence(self, on_or_after: date) -> date | None:
        if self.start >= on_or_after:
            return self.start
        months = (on_or_after.year - self.start.year) * 12 + on_or_after.month - self.start.month
        steps = max(0, months // self.interval - 1)  # salto directo; el bucle solo ajusta 1-2 pasos
        while True:
            # Siempre se calcula desde la fecha inicial (no encadenado) para que el recorte
            # de fin de mes no se acumule: 31/01, 28/02, 31/03...
            candidate = add_months(self.start, steps * self.interval)
            if candidate >= on_or_after:
                return candidate
            steps += 1

    def parts(self) -> RuleParts:
        return RuleParts(self.kind, self.interval, self.start)


@dataclass(frozen=True)
class SpecificDatesRule(RecurrenceRule):
    dates: tuple[date, ...]
    kind: ClassVar[RecurrenceKind] = RecurrenceKind.SPECIFIC_DATES

    def __post_init__(self) -> None:
        unique = sorted({_check_date(d) for d in self.dates})
        if not unique:
            raise ValidationError("Agregá al menos una fecha.")
        object.__setattr__(self, "dates", tuple(unique))

    def next_occurrence(self, on_or_after: date) -> date | None:
        index = bisect_left(self.dates, on_or_after)
        return self.dates[index] if index < len(self.dates) else None

    def parts(self) -> RuleParts:
        return RuleParts(self.kind, 1, None, self.dates)


_BUILDERS: dict[RecurrenceKind, Callable[[int, "date | None", tuple], RecurrenceRule]] = {
    RecurrenceKind.ONCE: lambda interval, start, dates: OnceRule(start),
    RecurrenceKind.EVERY_N_DAYS: lambda interval, start, dates: EveryNDaysRule(start, interval),
    RecurrenceKind.EVERY_N_MONTHS: lambda interval, start, dates: EveryNMonthsRule(start, interval),
    RecurrenceKind.SPECIFIC_DATES: lambda interval, start, dates: SpecificDatesRule(dates),
}
_REQUIRES_START = {RecurrenceKind.ONCE, RecurrenceKind.EVERY_N_DAYS, RecurrenceKind.EVERY_N_MONTHS}


class RecurrenceFactory:
    """Único punto donde se construyen reglas a partir de datos sueltos (formularios, base de datos)."""

    @staticmethod
    def create(
        kind: RecurrenceKind | str,
        *,
        interval: int = 1,
        start: date | None = None,
        dates: Iterable[date] = (),
    ) -> RecurrenceRule:
        try:
            kind = RecurrenceKind(kind)
        except ValueError:
            raise ValidationError(f"Tipo de repetición desconocido: {kind!r}.") from None
        if kind in _REQUIRES_START and start is None:
            raise ValidationError("Elegí una fecha en el calendario.")
        return _BUILDERS[kind](interval, start, tuple(dates))

    @classmethod
    def from_parts(cls, parts: RuleParts) -> RecurrenceRule:
        return cls.create(parts.kind, interval=parts.interval, start=parts.start, dates=parts.dates)
