"""Adaptador SQLite del puerto EventRepository."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date
from typing import Iterator, Sequence

from pcounter.domain.errors import (
    DuplicateNameError,
    EventNotFoundError,
    PCounterError,
    StorageError,
    ValidationError,
)
from pcounter.domain.models import Event, name_key
from pcounter.domain.recurrence import RecurrenceFactory, RecurrenceKind, RuleParts
from pcounter.domain.repository import EventRepository
from pcounter.infrastructure.database import Database


@contextmanager
def _translating(name: str = "") -> Iterator[None]:
    """Traduce errores de sqlite3 a errores del dominio: nada de SQL se filtra hacia arriba."""
    try:
        yield
    except sqlite3.IntegrityError as exc:
        if "name_key" in str(exc):  # la restricción UNIQUE es la fuente de verdad ante concurrencia
            raise DuplicateNameError(name) from exc
        raise StorageError(f"Error de integridad en la base de datos: {exc}") from exc
    except sqlite3.Error as exc:
        raise StorageError(f"Error de base de datos: {exc}") from exc


def _to_date(text: str | None) -> date | None:
    return None if text is None else date.fromisoformat(text)


class SqliteEventRepository(EventRepository):
    def __init__(self, database: Database) -> None:
        self._db = database

    # --- escritura ---
    def add(self, event: Event) -> Event:
        parts = event.rule.parts()
        with _translating(event.name), self._db.write() as conn:
            cursor = conn.execute(
                "INSERT INTO events (name, name_key, kind, interval_n, start_date) VALUES (?, ?, ?, ?, ?)",
                (event.name, event.key, parts.kind.value, parts.interval, _iso(parts.start)),
            )
            event_id = cursor.lastrowid
            self._insert_dates(conn, event_id, parts.dates)
        return event.with_id(event_id)

    def update(self, event: Event) -> None:
        if event.id is None:
            raise ValidationError("No se puede actualizar un contador que todavía no fue guardado.")
        parts = event.rule.parts()
        with _translating(event.name), self._db.write() as conn:
            cursor = conn.execute(
                "UPDATE events SET name = ?, name_key = ?, kind = ?, interval_n = ?, start_date = ?, "
                "updated_at = datetime('now') WHERE id = ?",
                (event.name, event.key, parts.kind.value, parts.interval, _iso(parts.start), event.id),
            )
            if cursor.rowcount == 0:
                raise EventNotFoundError(event.id)
            conn.execute("DELETE FROM event_dates WHERE event_id = ?", (event.id,))
            self._insert_dates(conn, event.id, parts.dates)

    def delete(self, event_id: int) -> None:
        with _translating(), self._db.write() as conn:
            cursor = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))  # event_dates: ON DELETE CASCADE
            if cursor.rowcount == 0:
                raise EventNotFoundError(event_id)

    # --- lectura ---
    def get(self, event_id: int) -> Event:
        with _translating(), self._db.read() as conn:
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if row is None:
                raise EventNotFoundError(event_id)
            return self._hydrate(row, self._dates_for(conn, row["id"]))

    def find_by_name(self, name: str) -> Event | None:
        with _translating(), self._db.read() as conn:
            row = conn.execute("SELECT * FROM events WHERE name_key = ?", (name_key(name),)).fetchone()
            if row is None:
                return None
            return self._hydrate(row, self._dates_for(conn, row["id"]))

    def list_all(self) -> list[Event]:
        with _translating(), self._db.read() as conn:
            rows = conn.execute("SELECT * FROM events ORDER BY id").fetchall()
            grouped: dict[int, list[str]] = {}
            for r in conn.execute("SELECT event_id, on_date FROM event_dates ORDER BY event_id, on_date"):
                grouped.setdefault(r["event_id"], []).append(r["on_date"])
            return [self._hydrate(row, grouped.get(row["id"], [])) for row in rows]

    # --- internos ---
    @staticmethod
    def _insert_dates(conn: sqlite3.Connection, event_id: int, dates: Sequence[date]) -> None:
        conn.executemany(
            "INSERT INTO event_dates (event_id, on_date) VALUES (?, ?)",
            [(event_id, d.isoformat()) for d in dates],
        )

    @staticmethod
    def _dates_for(conn: sqlite3.Connection, event_id: int) -> list[str]:
        cursor = conn.execute("SELECT on_date FROM event_dates WHERE event_id = ? ORDER BY on_date", (event_id,))
        return [r["on_date"] for r in cursor]

    @staticmethod
    def _hydrate(row: sqlite3.Row, date_texts: Sequence[str]) -> Event:
        try:
            parts = RuleParts(
                kind=RecurrenceKind(row["kind"]),
                interval=row["interval_n"],
                start=_to_date(row["start_date"]),
                dates=tuple(date.fromisoformat(t) for t in date_texts),
            )
            return Event(name=row["name"], rule=RecurrenceFactory.from_parts(parts), id=row["id"])
        except (ValueError, PCounterError) as exc:
            raise StorageError(f"Los datos del contador id={row['id']} están dañados: {exc}") from exc


def _iso(value: date | None) -> str | None:
    return None if value is None else value.isoformat()
