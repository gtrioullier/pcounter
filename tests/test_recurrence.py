import unittest
from datetime import date

from pcounter.domain.errors import ValidationError
from pcounter.domain.recurrence import (
    EveryNDaysRule, EveryNMonthsRule, OnceRule, RecurrenceFactory, RecurrenceKind,
    SpecificDatesRule, add_months,
)


class AddMonthsTest(unittest.TestCase):
    def test_clamps_to_last_day(self):
        self.assertEqual(add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(add_months(date(2028, 1, 31), 1), date(2028, 2, 29))  # bisiesto

    def test_crosses_years_both_ways(self):
        self.assertEqual(add_months(date(2026, 11, 15), 3), date(2027, 2, 15))
        self.assertEqual(add_months(date(2026, 2, 15), -3), date(2025, 11, 15))


class OnceRuleTest(unittest.TestCase):
    def test_future_today_and_past(self):
        rule = OnceRule(date(2026, 11, 25))
        self.assertEqual(rule.next_occurrence(date(2026, 11, 21)), date(2026, 11, 25))
        self.assertEqual(rule.next_occurrence(date(2026, 11, 25)), date(2026, 11, 25))
        self.assertIsNone(rule.next_occurrence(date(2026, 11, 26)))


class EveryNDaysRuleTest(unittest.TestCase):
    def test_start_in_future(self):
        self.assertEqual(EveryNDaysRule(date(2027, 1, 1), 10).next_occurrence(date(2026, 11, 21)), date(2027, 1, 1))

    def test_projects_forward(self):
        rule = EveryNDaysRule(date(2026, 1, 1), 30)
        self.assertEqual(rule.next_occurrence(date(2026, 11, 20)), date(2026, 11, 27))

    def test_lands_exactly_on_today(self):
        rule = EveryNDaysRule(date(2026, 11, 1), 19)
        self.assertEqual(rule.next_occurrence(date(2026, 11, 20)), date(2026, 11, 20))


class EveryNMonthsRuleTest(unittest.TestCase):
    def test_month_end_does_not_drift(self):
        rule = EveryNMonthsRule(date(2026, 1, 31), 1)
        self.assertEqual(rule.next_occurrence(date(2026, 2, 1)), date(2026, 2, 28))
        self.assertEqual(rule.next_occurrence(date(2026, 3, 1)), date(2026, 3, 31))  # vuelve al 31
        self.assertEqual(rule.next_occurrence(date(2026, 3, 31)), date(2026, 3, 31))

    def test_every_two_months(self):
        self.assertEqual(EveryNMonthsRule(date(2026, 1, 15), 2).next_occurrence(date(2026, 11, 20)), date(2027, 1, 15))

    def test_yearly(self):
        rule = EveryNMonthsRule(date(2000, 3, 5), 12)
        self.assertEqual(rule.next_occurrence(date(2026, 11, 21)), date(2027, 3, 5))
        self.assertEqual(rule.next_occurrence(date(2026, 3, 5)), date(2026, 3, 5))

    def test_very_old_start_is_fast(self):
        self.assertEqual(EveryNMonthsRule(date(1900, 1, 1), 1).next_occurrence(date(2026, 11, 21)), date(2026, 12, 1))


class SpecificDatesRuleTest(unittest.TestCase):
    def test_normalizes_and_finds_next(self):
        rule = SpecificDatesRule((date(2026, 12, 25), date(2026, 12, 8), date(2026, 12, 8)))
        self.assertEqual(rule.dates, (date(2026, 12, 8), date(2026, 12, 25)))
        self.assertEqual(rule.next_occurrence(date(2026, 12, 9)), date(2026, 12, 25))
        self.assertEqual(rule.next_occurrence(date(2026, 12, 25)), date(2026, 12, 25))
        self.assertIsNone(rule.next_occurrence(date(2026, 12, 26)))


class ValidationTest(unittest.TestCase):
    def test_invalid_inputs(self):
        for build in (
            lambda: EveryNDaysRule(date(2026, 1, 1), 0),
            lambda: EveryNDaysRule(date(2026, 1, 1), 3651),
            lambda: EveryNMonthsRule(date(2026, 1, 1), True),
            lambda: OnceRule(date(1800, 1, 1)),
            lambda: SpecificDatesRule(()),
        ):
            with self.assertRaises(ValidationError):
                build()

    def test_factory_errors(self):
        with self.assertRaises(ValidationError):
            RecurrenceFactory.create(RecurrenceKind.ONCE)  # falta fecha
        with self.assertRaises(ValidationError):
            RecurrenceFactory.create("nope", start=date(2026, 1, 1))

    def test_parts_roundtrip(self):
        rules = [
            OnceRule(date(2027, 1, 1)),
            EveryNDaysRule(date(2026, 1, 1), 7),
            EveryNMonthsRule(date(2026, 1, 31), 3),
            SpecificDatesRule((date(2026, 5, 1), date(2026, 6, 1))),
        ]
        for rule in rules:
            self.assertEqual(RecurrenceFactory.from_parts(rule.parts()), rule)


if __name__ == "__main__":
    unittest.main()
