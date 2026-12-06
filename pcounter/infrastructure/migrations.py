"""Migraciones de esquema versionadas con PRAGMA user_version.

Reglas: cada migración es idempotente (IF NOT EXISTS) para que dos procesos que arranquen
a la vez (GUI y CLI) no se pisen, y las ya publicadas nunca se editan: se agrega una nueva.
"""
from __future__ import annotations

import sqlite3

from pcounter.domain.errors import StorageError

_V1 = """
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    name_key    TEXT    NOT NULL UNIQUE,
    kind        TEXT    NOT NULL CHECK (kind IN ('once', 'every_n_days', 'every_n_months', 'specific_dates')),
    interval_n  INTEGER NOT NULL DEFAULT 1 CHECK (interval_n >= 1),
    start_date  TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK ((kind = 'specific_dates' AND start_date IS NULL)
        OR (kind <> 'specific_dates' AND start_date IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS event_dates (
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    on_date  TEXT    NOT NULL,
    PRIMARY KEY (event_id, on_date)
) WITHOUT ROWID;
"""

MIGRATIONS: tuple[tuple[int, str], ...] = ((1, _V1),)
LATEST_VERSION = MIGRATIONS[-1][0]


def migrate(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current > LATEST_VERSION:
        raise StorageError(
            f"La base de datos es de una versión más nueva de pcounter (esquema {current}, "
            f"esta versión entiende hasta {LATEST_VERSION}). Actualizá la aplicación."
        )
    for version, script in MIGRATIONS:
        if version <= current:
            continue
        try:
            conn.executescript(f"BEGIN IMMEDIATE;\n{script}\nPRAGMA user_version = {version};\nCOMMIT;")
        except sqlite3.Error:
            if conn.in_transaction:
                conn.rollback()
            raise
