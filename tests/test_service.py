import unittest
from datetime import date

from pcounter.application.service import EventService
from pcounter.domain.errors import (
    AmbiguousNameError, DuplicateNameError, EventNotFoundError, ValidationError,
)
from pcounter.domain.recurrence import EveryNDaysRule, OnceRule
from pcounter.domain.status import RagStatus
from tests.fakes import FixedClock, InMemoryEventRepository

TODAY = date(2026, 11, 21)


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.service = EventService(InMemoryEventRepository(), FixedClock(TODAY))

    def once(self, days):
        return OnceRule(date.fromordinal(TODAY.toordinal() + days))

    def test_create_computes_countdown(self):
        c = self.service.create_event("Viaje", self.once(10))
        self.assertEqual((c.days_left, c.rag, c.event.id), (10, RagStatus.AMBER, 1))

    def test_rag_per_event(self):
        for name, days, rag in (("hoy", 0, RagStatus.RED), ("sem", 7, RagStatus.RED),
                                ("mes", 30, RagStatus.AMBER), ("lejos", 31, RagStatus.GREEN)):
            self.assertEqual(self.service.create_event(name, self.once(days)).rag, rag)

    def test_list_sorted_with_expired_last(self):
        self.service.create_event("c", self.once(50))
        self.service.create_event("vencido", self.once(-5))
        self.service.create_event("a", self.once(2))
        self.service.create_event("b", self.once(2))
        items = self.service.list_countdowns()
        self.assertEqual([c.event.name for c in items], ["a", "b", "c", "vencido"])
        self.assertEqual(items[-1].rag, RagStatus.NONE)
        self.assertIsNone(items[-1].days_left)

    def test_update_and_delete(self):
        c = self.service.create_event("Viaje", self.once(10))
        updated = self.service.update_event(c.event.id, "Viaje a Chile", EveryNDaysRule(TODAY, 5))
        self.assertEqual((updated.event.name, updated.days_left), ("Viaje a Chile", 0))
        self.service.delete_event(c.event.id)
        self.assertEqual(self.service.list_countdowns(), [])
        with self.assertRaises(EventNotFoundError):
            self.service.delete_event(c.event.id)

    def test_duplicate_names_are_rejected_case_insensitively(self):
        self.service.create_event("Año Nuevo", self.once(40))
        with self.assertRaises(DuplicateNameError):
            self.service.create_event("AÑO nuevo", self.once(1))

    def test_invalid_name(self):
        with self.assertRaises(ValidationError):
            self.service.create_event("  ", self.once(1))

    def test_names_with_digits_or_symbols_are_rejected_on_create_and_on_rename(self):
        created = self.service.create_event("Viaje", self.once(5))
        for bad in ("Viaje2", "Viaje-2"):
            with self.assertRaises(ValidationError):
                self.service.create_event(bad, self.once(5))
            with self.assertRaises(ValidationError):
                self.service.update_event(created.event.id, bad, self.once(5))
        self.assertEqual([c.event.name for c in self.service.list_countdowns()], ["Viaje"])


class FindCountdownTest(unittest.TestCase):
    def setUp(self):
        self.service = EventService(InMemoryEventRepository(), FixedClock(TODAY))
        for name in ("Vacaciones", "Vencimiento ABL", "Pago de tarjeta"):
            self.service.create_event(name, OnceRule(date(2027, 1, 1)))

    def test_exact_case_insensitive(self):
        self.assertEqual(self.service.find_countdown("vACAciones").event.name, "Vacaciones")

    def test_unique_prefix(self):
        self.assertEqual(self.service.find_countdown("pag").event.name, "Pago de tarjeta")

    def test_ambiguous_prefix(self):
        with self.assertRaises(AmbiguousNameError) as ctx:
            self.service.find_countdown("v")
        self.assertEqual(ctx.exception.candidates, ("Vacaciones", "Vencimiento ABL"))

    def test_not_found_suggests_close_names(self):
        with self.assertRaises(EventNotFoundError) as ctx:
            self.service.find_countdown("vacacions")
        self.assertIn("Vacaciones", ctx.exception.suggestions)

    def test_empty_query(self):
        with self.assertRaises(ValidationError):
            self.service.find_countdown("   ")

    def test_find_event_is_exact_by_default(self):
        self.assertEqual(self.service.find_event("PAGO DE TARJETA").name, "Pago de tarjeta")
        with self.assertRaises(EventNotFoundError) as ctx:  # el prefijo NO alcanza: se usa para modificar/borrar
            self.service.find_event("pag")
        self.assertEqual(ctx.exception.suggestions[0], "Pago de tarjeta")  # pero se sugiere

    def test_find_event_with_prefix_only_when_asked(self):
        self.assertEqual(self.service.find_event("pag", allow_prefix=True).name, "Pago de tarjeta")
        with self.assertRaises(AmbiguousNameError):
            self.service.find_event("v", allow_prefix=True)


if __name__ == "__main__":
    unittest.main()
