import unittest
from datetime import date

from pcounter.domain.errors import ValidationError
from pcounter.presentation.formatting import database_label, parse_date, shorten


class DatabaseLabelTest(unittest.TestCase):
    def test_default_database_is_written_as_default(self):
        self.assertEqual(database_label("pcounter", True), "default")

    def test_other_databases_show_their_file_name(self):
        self.assertEqual(database_label("trabajo", False), "trabajo")


class ParseDateTest(unittest.TestCase):
    def test_accepted_formats(self):
        for text in ("25/11/2026", "2026-11-25", "  25/11/2026 ", "25/11/2026\n"):
            self.assertEqual(parse_date(text), date(2026, 11, 25), text)
        self.assertEqual(parse_date("5/1/2027"), date(2027, 1, 5))

    def test_today_keywords(self):
        fixed = date(2026, 11, 23)
        self.assertEqual(parse_date("hoy", today=fixed), fixed)
        self.assertEqual(parse_date("TODAY", today=fixed), fixed)
        self.assertEqual(parse_date("hoy"), date.today())

    def test_invalid_values(self):
        for text in ("31/02/2026", "abc", "", "25-11-2026", "2026/11/25", "25/11/26"):
            with self.assertRaises(ValidationError, msg=text):
                parse_date(text)


class ShortenTest(unittest.TestCase):
    def test_short_text_is_untouched(self):
        self.assertEqual(shorten("pcounter"), "pcounter")
        self.assertEqual(shorten("x" * 24), "x" * 24)  # justo en el límite

    def test_long_text_is_truncated_with_ellipsis(self):
        result = shorten("una-base-con-un-nombre-larguisimo")
        self.assertEqual(len(result), 24)
        self.assertTrue(result.endswith("…"))

    def test_custom_limit_and_empty(self):
        self.assertEqual(shorten("abcdef", 4), "abc…")
        self.assertEqual(shorten(""), "")


if __name__ == "__main__":
    unittest.main()
