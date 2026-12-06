"""Dobles de prueba: repositorio en memoria, reloj fijo y vista falsa para el presenter."""
from __future__ import annotations

from dataclasses import replace
from datetime import date

from pcounter.domain.errors import DuplicateNameError, EventNotFoundError
from pcounter.domain.models import Event, name_key
from pcounter.domain.repository import EventRepository
from pcounter.presentation.gui.presenter import FormData


class FixedClock:
    def __init__(self, today: date) -> None:
        self._today = today

    def today(self) -> date:
        return self._today

    def advance(self, days: int) -> None:
        self._today = date.fromordinal(self._today.toordinal() + days)


class InMemoryEventRepository(EventRepository):
    def __init__(self) -> None:
        self._items: dict[int, Event] = {}
        self._next_id = 1

    def _check_unique(self, event: Event) -> None:
        for other in self._items.values():
            if other.key == event.key and other.id != event.id:
                raise DuplicateNameError(event.name)

    def add(self, event: Event) -> Event:
        self._check_unique(event)
        saved = replace(event, id=self._next_id)
        self._items[saved.id] = saved
        self._next_id += 1
        return saved

    def update(self, event: Event) -> None:
        if event.id not in self._items:
            raise EventNotFoundError(event.id)
        self._check_unique(event)
        self._items[event.id] = event

    def delete(self, event_id: int) -> None:
        if event_id not in self._items:
            raise EventNotFoundError(event_id)
        del self._items[event_id]

    def get(self, event_id: int) -> Event:
        try:
            return self._items[event_id]
        except KeyError:
            raise EventNotFoundError(event_id) from None

    def find_by_name(self, name: str) -> Event | None:
        key = name_key(name)
        return next((e for e in self._items.values() if e.key == key), None)

    def list_all(self) -> list[Event]:
        return [self._items[i] for i in sorted(self._items)]


class FakeView:
    """Vista falsa: guarda lo que el presenter le ordena mostrar."""

    def __init__(self) -> None:
        self.form = FormData()
        self.countdowns = []
        self.selected_id = None
        self.mode = None
        self.error = ""
        self.confirm = True
        self.cleared = 0
        self.renders = 0

    def read_form(self) -> FormData:
        return self.form

    def fill_form(self, data: FormData) -> None:
        self.form = data

    def clear_form(self) -> None:
        self.form = FormData()
        self.cleared += 1

    def show_countdowns(self, items, selected_id) -> None:
        self.renders += 1
        self.countdowns = list(items)
        self.selected_id = selected_id

    def highlight(self, selected_id) -> None:
        self.selected_id = selected_id

    def show_mode(self, editing_name) -> None:
        self.mode = editing_name

    def show_error(self, message: str) -> None:
        self.error = message

    def confirm_delete(self, name: str) -> bool:
        return self.confirm

    @property
    def names(self) -> list[str]:
        return [c.event.name for c in self.countdowns]
