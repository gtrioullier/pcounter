"""Casos de uso (capa de servicio). Es lo único que GUI y CLI conocen del resto del sistema."""
from __future__ import annotations

import difflib

from pcounter.application.clock import Clock, SystemClock
from pcounter.application.countdown import Countdown
from pcounter.domain.errors import AmbiguousNameError, EventNotFoundError, ValidationError
from pcounter.domain.models import Event, name_key
from pcounter.domain.recurrence import RecurrenceRule
from pcounter.domain.repository import EventRepository
from pcounter.domain.status import RagPolicy


class EventService:
    def __init__(
        self,
        repository: EventRepository,
        clock: Clock | None = None,
        rag_policy: RagPolicy | None = None,
    ) -> None:
        self._repo = repository
        self._clock = clock or SystemClock()
        self._rag = rag_policy or RagPolicy()

    # --- consultas ---
    def list_countdowns(self) -> list[Countdown]:
        """Todos los contadores, del más próximo al más lejano; los que no tienen próxima fecha van al final."""
        items = [self._countdown(e) for e in self._repo.list_all()]
        items.sort(key=lambda c: (c.days_left is None, c.days_left or 0, c.event.key))
        return items

    def get_event(self, event_id: int) -> Event:
        return self._repo.get(event_id)

    def find_countdown(self, query: str) -> Countdown:
        """Para consultar: acepta el nombre exacto o un prefijo único."""
        return self._countdown(self.find_event(query, allow_prefix=True))

    def find_event(self, name: str, *, allow_prefix: bool = False) -> Event:
        """Resuelve un nombre escrito por el usuario. Por defecto es exacto (sin distinguir mayúsculas):
        las operaciones que modifican o borran nunca deben adivinar a qué contador se refiere."""
        key = name_key(name or "")
        if not key:
            raise ValidationError("Indicá el nombre del contador.")
        exact = self._repo.find_by_name(key)
        if exact is not None:
            return exact
        events = self._repo.list_all()
        by_prefix = sorted(e.name for e in events if e.key.startswith(key))
        if allow_prefix:
            if len(by_prefix) == 1:
                return next(e for e in events if e.name == by_prefix[0])
            if len(by_prefix) > 1:
                raise AmbiguousNameError(name, by_prefix)
        # No se encontró: se sugieren los que empiezan igual y los de nombre parecido
        by_key = {e.key: e.name for e in events}
        suggestions = list(by_prefix)
        for k in difflib.get_close_matches(key, list(by_key), n=3, cutoff=0.5):
            if by_key[k] not in suggestions:
                suggestions.append(by_key[k])
        raise EventNotFoundError(name, suggestions[:3])

    # --- comandos ---
    def create_event(self, name: str, rule: RecurrenceRule) -> Countdown:
        return self._countdown(self._repo.add(Event(name=name, rule=rule)))

    def update_event(self, event_id: int, name: str, rule: RecurrenceRule) -> Countdown:
        event = Event(name=name, rule=rule, id=event_id)
        self._repo.update(event)
        return self._countdown(event)

    def delete_event(self, event_id: int) -> None:
        self._repo.delete(event_id)

    # --- internos ---
    def _countdown(self, event: Event) -> Countdown:
        today = self._clock.today()
        next_date = event.next_occurrence(today)
        days_left = None if next_date is None else (next_date - today).days
        return Countdown(event, next_date, days_left, self._rag.classify(days_left))
