"""Acceso a SQLite: conexiones de vida corta, transacciones explícitas y configuración común.

Se abre una conexión por operación (es barato en SQLite). Así no hay estado compartido entre
hilos ni conexiones colgadas, y la GUI y el CLI pueden usar el mismo archivo a la vez.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from pcounter.domain.errors import StorageError
from pcounter.infrastructure.migrations import migrate

BUSY_TIMEOUT_SECONDS = 5.0


class Database:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    @property
    def name(self) -> str:
        """Nombre lógico de la base (archivo sin carpeta ni extensión), pensado para mostrarlo al usuario."""
        return self.path.stem

    def initialize(self) -> None:
        """Crea la carpeta y el archivo si hace falta, activa WAL y aplica las migraciones pendientes."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = self._open()
            try:
                conn.execute("PRAGMA journal_mode = WAL")  # lectores y escritor no se bloquean entre sí
                migrate(conn)
            finally:
                conn.close()
        except (OSError, sqlite3.Error) as exc:
            raise StorageError(f"No se pudo abrir la base de datos en {self.path}: {exc}") from exc

    def _open(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=BUSY_TIMEOUT_SECONDS, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        conn = self._open()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """Transacción de escritura: confirma al salir bien, revierte ante cualquier excepción."""
        conn = self._open()
        try:
            conn.execute("BEGIN IMMEDIATE")  # toma el lock de escritura de entrada: sin deadlocks
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()
