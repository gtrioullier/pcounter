"""Raíz de composición (inyección de dependencias): el único lugar que conoce las clases concretas."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pcounter.application.clock import SystemClock
from pcounter.application.service import EventService
from pcounter.domain.status import RagPolicy
from pcounter.infrastructure.database import Database
from pcounter.infrastructure.paths import default_db_path
from pcounter.infrastructure.sqlite_repository import SqliteEventRepository


@dataclass(frozen=True)
class Container:
    service: EventService
    database: Database
    is_default_database: bool  # True si es la base por defecto (no una elegida con --db)


def _same_path(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except (OSError, RuntimeError):
        return a == b


def build_container(db_path: Path | str | None = None) -> Container:
    default_path = default_db_path()
    path = Path(db_path) if db_path else default_path
    database = Database(path)
    database.initialize()
    service = EventService(SqliteEventRepository(database), SystemClock(), RagPolicy())
    return Container(service=service, database=database, is_default_database=_same_path(path, default_path))
