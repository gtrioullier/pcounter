"""Presenter (MVP): toda la lógica de la pantalla, sin una sola línea de tkinter.

La vista es pasiva: expone operaciones simples (View) y reenvía los eventos al presenter.
Esto permite probar todos los flujos (alta, edición, baja, errores) sin abrir ventanas.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol, Sequence

from pcounter.application.countdown import Countdown
from pcounter.application.service import EventService
from pcounter.domain.errors import EventNotFoundError, PCounterError
from pcounter.domain.models import check_name
from pcounter.domain.recurrence import RecurrenceFactory, RecurrenceKind


@dataclass(frozen=True)
class FormData:
    name: str = ""
    kind: RecurrenceKind = RecurrenceKind.ONCE
    interval: int = 30
    start: date | None = None
    dates: tuple[date, ...] = ()


class View(Protocol):
    def read_form(self) -> FormData: ...
    def fill_form(self, data: FormData) -> None: ...
    def clear_form(self) -> None: ...
    def show_countdowns(self, items: Sequence[Countdown], selected_id: int | None) -> None: ...
    def highlight(self, selected_id: int | None) -> None: ...
    def show_mode(self, editing_name: str | None) -> None: ...
    def show_error(self, message: str) -> None: ...
    def confirm_delete(self, name: str) -> bool: ...


class Presenter:
    def __init__(self, view: View, service: EventService) -> None:
        self._view = view
        self._service = service
        self._selected_id: int | None = None
        self._selected_name: str | None = None
        self._shown: list[Countdown] | None = None  # lo último que se dibujó: permite redibujar solo si hubo cambios

    @property
    def editing(self) -> bool:
        return self._selected_id is not None

    # --- ciclo de vida ---
    def start(self) -> None:
        self._guarded(self._reset)

    def refresh(self) -> None:
        """Sincroniza la pantalla con la base: altas, bajas y cambios hechos por la CLI u otra ventana, o cambio
        de día. Solo redibuja si algo cambió y no toca el formulario, salvo que el contador en edición haya
        sido eliminado: en ese caso se descarta la edición y se avisa."""
        try:
            items = self._service.list_countdowns()
        except PCounterError:
            return  # problema transitorio (p. ej. base ocupada): se reintenta en el próximo ciclo
        if self._selected_id is not None and all(c.event.id != self._selected_id for c in items):
            name = self._selected_name
            self._selected_id = None
            self._selected_name = None
            self._view.clear_form()
            self._view.show_mode(None)
            self._render(items)
            self._view.show_error(f"«{name}» se eliminó desde otra parte; se descartó la edición.")
        elif items != self._shown:
            self._render(items)

    # --- acciones del usuario ---
    def on_add(self) -> None:
        if self.editing:  # en edición solo se puede Guardar o Descartar: así no se duplica el contador
            return
        self._submit(lambda name, rule: self._service.create_event(name, rule))

    def on_save(self) -> None:
        if not self.editing:
            return
        event_id = self._selected_id
        self._submit(lambda name, rule: self._service.update_event(event_id, name, rule))

    def on_delete(self) -> None:
        if not self.editing:
            return

        def action() -> None:
            event = self._service.get_event(self._selected_id)
            if self._view.confirm_delete(event.name):
                self._service.delete_event(event.id)
                self._reset()

        self._guarded(action)

    def on_discard(self) -> None:
        self._guarded(self._reset)

    def on_select(self, event_id: int) -> None:
        if event_id == self._selected_id:  # segundo clic sobre el mismo chip: deselecciona
            self.on_discard()
            return

        def action() -> None:
            event = self._service.get_event(event_id)
            parts = event.rule.parts()
            self._selected_id = event_id
            self._selected_name = event.name
            self._view.fill_form(FormData(event.name, parts.kind, parts.interval, parts.start, parts.dates))
            self._view.show_error("")
            self._view.show_mode(event.name)
            self._view.highlight(event_id)

        self._guarded(action)

    # --- internos ---
    def _submit(self, operation) -> None:
        def action() -> None:
            form = self._view.read_form()
            name = check_name(form.name)  # el nombre se valida primero: es el primer campo del formulario
            rule = RecurrenceFactory.create(form.kind, interval=form.interval, start=form.start, dates=form.dates)
            operation(name, rule)
            self._reset()

        self._guarded(action)

    def _guarded(self, action) -> None:
        try:
            action()
        except PCounterError as exc:
            self._view.show_error(str(exc))
            if isinstance(exc, EventNotFoundError) and self._selected_id is not None:
                # El contador desapareció (p. ej. lo borró otro proceso): se sale de la edición.
                try:
                    self._reset()
                except PCounterError:
                    pass
                self._view.show_error(str(exc))

    def _show_list(self) -> None:
        self._render(self._service.list_countdowns())

    def _render(self, items: list[Countdown]) -> None:
        self._shown = items
        self._view.show_countdowns(items, self._selected_id)

    def _reset(self) -> None:
        """Estado inicial: sin selección, formulario vacío, modo «Nuevo contador»."""
        self._selected_id = None
        self._selected_name = None
        self._view.clear_form()
        self._view.show_error("")
        self._view.show_mode(None)
        self._show_list()
