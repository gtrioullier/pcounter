"""Pruebas de contrato: el MISMO conjunto de pruebas corre contra el repositorio en memoria y contra SQLite."""
import sqlite3
import string
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path

from pcounter.domain.errors import DuplicateNameError, EventNotFoundError, StorageError
from pcounter.domain.models import Event
from pcounter.domain.recurrence import EveryNDaysRule, EveryNMonthsRule, OnceRule, SpecificDatesRule
from pcounter.infrastructure.database import Database
from pcounter.infrastructure.migrations import LATEST_VERSION
from pcounter.infrastructure.sqlite_repository import SqliteEventRepository
from tests.fakes import InMemoryEventRepository


def sample_events():
    return [
        Event("Único", OnceRule(date(2027, 1, 17))),
        Event("Días", EveryNDaysRule(date(2026, 1, 1), 30)),
        Event("Meses", EveryNMonthsRule(date(2026, 1, 31), 2)),
        Event("Fechas", SpecificDatesRule((date(2026, 12, 25), date(2026, 12, 8)))),
    ]


class EventRepositoryContract:
    def make_repo(self):
        raise NotImplementedError

    def setUp(self):
        self.repo = self.make_repo()

    def test_roundtrip_every_kind(self):
        for event in sample_events():
            saved = self.repo.add(event)
            self.assertIsNotNone(saved.id)
            self.assertEqual(saved.rule, event.rule)
            self.assertEqual(self.repo.get(saved.id), saved)

    def test_list_all_ordered_by_id(self):
        saved = [self.repo.add(e) for e in sample_events()]
        self.assertEqual(self.repo.list_all(), saved)

    def test_duplicate_name_ignores_case_and_accents_form(self):
        self.repo.add(Event("Año Nuevo", OnceRule(date(2027, 1, 1))))
        for clone in ("AÑO NUEVO", "año   nuevo", "An\u0303o Nuevo"):
            with self.assertRaises(DuplicateNameError):
                self.repo.add(Event(clone, OnceRule(date(2027, 1, 1))))
        self.assertEqual(len(self.repo.list_all()), 1)

    def test_update_replaces_everything(self):
        saved = self.repo.add(Event("Fechas", SpecificDatesRule((date(2026, 12, 8), date(2026, 12, 25)))))
        changed = Event("Ahora una sola", OnceRule(date(2027, 5, 5)), id=saved.id)
        self.repo.update(changed)
        self.assertEqual(self.repo.get(saved.id), changed)

    def test_update_keeping_own_name_is_allowed(self):
        saved = self.repo.add(Event("Viaje", OnceRule(date(2027, 1, 1))))
        self.repo.update(Event("viaje", OnceRule(date(2027, 2, 2)), id=saved.id))
        self.assertEqual(self.repo.get(saved.id).name, "viaje")

    def test_update_to_taken_name_fails_and_changes_nothing(self):
        a = self.repo.add(Event("A", OnceRule(date(2027, 1, 1))))
        b = self.repo.add(Event("B", OnceRule(date(2027, 1, 2))))
        with self.assertRaises(DuplicateNameError):
            self.repo.update(Event("a", OnceRule(date(2030, 1, 1)), id=b.id))
        self.assertEqual(self.repo.get(b.id).name, "B")
        self.assertEqual(self.repo.get(a.id).name, "A")

    def test_missing_ids(self):
        with self.assertRaises(EventNotFoundError):
            self.repo.get(999)
        with self.assertRaises(EventNotFoundError):
            self.repo.delete(999)
        with self.assertRaises(EventNotFoundError):
            self.repo.update(Event("X", OnceRule(date(2027, 1, 1)), id=999))

    def test_find_by_name(self):
        saved = self.repo.add(Event("Vacaciones", OnceRule(date(2027, 1, 1))))
        self.assertEqual(self.repo.find_by_name("VACACIONES"), saved)
        self.assertIsNone(self.repo.find_by_name("otra"))

    def test_delete(self):
        saved = self.repo.add(Event("Fechas", SpecificDatesRule((date(2026, 12, 8),))))
        self.repo.delete(saved.id)
        self.assertEqual(self.repo.list_all(), [])
        self.repo.add(Event("Fechas", OnceRule(date(2027, 1, 1))))  # el nombre queda libre


class InMemoryRepositoryTest(EventRepositoryContract, unittest.TestCase):
    def make_repo(self):
        return InMemoryEventRepository()


class SqliteRepositoryTest(EventRepositoryContract, unittest.TestCase):
    def make_repo(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sub" / "pcounter.db"  # la carpeta no existe: se crea sola
        self.db = Database(self.path)
        self.db.initialize()
        return SqliteEventRepository(self.db)

    def test_name_is_the_file_stem(self):
        self.assertEqual(self.db.name, "pcounter")  # pcounter.db, sin carpeta ni extensión

    def test_data_survives_new_instances(self):
        saved = self.repo.add(Event("Persistente", SpecificDatesRule((date(2027, 3, 1),))))
        again = SqliteEventRepository(Database(self.path))
        self.assertEqual(again.get(saved.id), saved)

    def test_initialize_is_idempotent_and_sets_wal(self):
        self.db.initialize()
        self.db.initialize()
        with self.db.read() as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], LATEST_VERSION)
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")

    def test_cascade_removes_dates(self):
        saved = self.repo.add(Event("Fechas", SpecificDatesRule((date(2026, 12, 8), date(2026, 12, 9)))))
        self.repo.delete(saved.id)
        with self.db.read() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM event_dates").fetchone()[0], 0)

    def test_failed_write_rolls_back_completely(self):
        self.repo.add(Event("Existente", OnceRule(date(2027, 1, 1))))
        with self.assertRaises(DuplicateNameError):
            self.repo.add(Event("existente", SpecificDatesRule((date(2027, 1, 1),))))
        with self.db.read() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM event_dates").fetchone()[0], 0)

    def test_database_from_newer_version_is_refused(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "future.db"
        conn = sqlite3.connect(path)
        conn.execute("PRAGMA user_version = 99")
        conn.close()
        with self.assertRaises(StorageError):
            Database(path).initialize()

    def test_unopenable_path_raises_storage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(StorageError):
                Database(tmp).initialize()  # una carpeta no es una base de datos

    def test_corrupted_row_is_reported_not_crashed(self):
        saved = self.repo.add(Event("Rota", OnceRule(date(2027, 1, 1))))
        with self.db.write() as conn:
            conn.execute("UPDATE events SET start_date = 'no-es-fecha' WHERE id = ?", (saved.id,))
        with self.assertRaises(StorageError):
            self.repo.list_all()

    def test_concurrent_writers_do_not_lock_each_other_out(self):
        errors = []

        def worker(prefix):
            repo = SqliteEventRepository(Database(self.path))
            try:
                for i in range(15):
                    repo.add(Event(prefix + string.ascii_lowercase[i], OnceRule(date(2027, 1, 1))))
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(p,)) for p in "abc"]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(self.repo.list_all()), 45)


if __name__ == "__main__":
    unittest.main()
