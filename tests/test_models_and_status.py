import unittest
from datetime import date

from pcounter.domain.errors import ValidationError
from pcounter.domain.models import Event, check_name, name_key
from pcounter.domain.recurrence import OnceRule
from pcounter.domain.status import RagPolicy, RagStatus


class NameTest(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(check_name("  Año   Nuevo  "), "Año Nuevo")
        self.assertEqual(check_name("Cafe\u0301"), "Café")  # NFC
        self.assertEqual(name_key("AÑO  nuevo"), name_key("año nuevo"))

    def test_rejections(self):
        for bad in ("", "   ", "x" * 61, "a\x00b", "a\u200bb"):
            with self.assertRaises(ValidationError, msg=repr(bad)):
                check_name(bad)

    def test_event_normalizes_name(self):
        self.assertEqual(Event("  Hola  ", OnceRule(date(2027, 1, 1))).name, "Hola")

    def test_spanish_alphabet_names_are_accepted(self):
        for good in ("Vacaciones", "Cumpleaños de Sofi", "Ñandú", "Pingüino", "ÁÉÍÓÚÜ áéíóúü", "a"):
            self.assertEqual(check_name(good), good)
        self.assertEqual(check_name("Nin\u0303o"), "Niño")  # «ñ» descompuesta: se normaliza y se acepta

    def test_digits_symbols_and_foreign_letters_are_rejected(self):
        for bad in ("Cumple2027", "Pago-tarjeta", "25/12/2026", "2026-12-25", "-x", "--add", "O'Brien", "a,b", "a.b",
                    "x_y", "Zoë", "Ça va", "Straße", "Ωmega", "日本", "Hola!", "¿Qué?"):
            with self.assertRaises(ValidationError, msg=bad):
                check_name(bad)

    def test_error_lists_the_offending_characters_without_repeating_them(self):
        with self.assertRaises(ValidationError) as ctx:
            check_name("Cumple 2027-a-2")
        message = str(ctx.exception)
        self.assertEqual(message.count("«2»"), 1)
        for ch in ("0", "7", "-"):
            self.assertIn(f"«{ch}»", message)

    def test_error_lists_at_most_five_characters(self):
        with self.assertRaises(ValidationError) as ctx:
            check_name("a1234567")
        self.assertIn(" …", str(ctx.exception))
        self.assertNotIn("«6»", str(ctx.exception))

    def test_invisible_characters_are_shown_by_code(self):
        with self.assertRaises(ValidationError) as ctx:
            check_name("a\u200bb")
        self.assertIn("U+200B", str(ctx.exception))

    def test_event_enforces_the_rule(self):
        with self.assertRaises(ValidationError):
            Event("Cumple2027", OnceRule(date(2027, 1, 1)))


class RagPolicyTest(unittest.TestCase):
    def test_boundaries(self):
        p = RagPolicy()
        cases = {0: RagStatus.RED, 7: RagStatus.RED, 8: RagStatus.AMBER, 30: RagStatus.AMBER,
                 31: RagStatus.GREEN, None: RagStatus.NONE}
        for days, expected in cases.items():
            self.assertEqual(p.classify(days), expected, days)

    def test_invalid_policy(self):
        with self.assertRaises(ValueError):
            RagPolicy(red_max_days=10, amber_max_days=5)


if __name__ == "__main__":
    unittest.main()
