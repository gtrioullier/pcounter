"""Datos de ejemplo para probar la interfaz (opción --demo). Solo actúa si no hay ningún contador."""
from __future__ import annotations

from datetime import date, timedelta

from pcounter.application.service import EventService
from pcounter.domain.recurrence import EveryNDaysRule, EveryNMonthsRule, OnceRule, SpecificDatesRule


def seed_demo(service: EventService, today: date | None = None) -> bool:
    if service.list_countdowns():
        return False
    t = today or date.today()
    d = lambda days: t + timedelta(days=days)  # noqa: E731
    samples = [
        ("Cumpleaños de Sofi", EveryNMonthsRule(d(3), 12)),
        ("Vencimiento ABL", EveryNMonthsRule(d(12), 2)),
        ("Feriados puente", SpecificDatesRule((d(18), d(40), d(75)))),
        ("Pago de tarjeta", EveryNMonthsRule(d(25), 1)),
        ("Vacaciones", OnceRule(d(47))),
        ("Service del auto", EveryNDaysRule(d(90), 180)),
    ]
    for name, rule in samples:
        service.create_event(name, rule)
    return True
