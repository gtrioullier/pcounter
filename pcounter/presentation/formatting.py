"""Textos para el usuario compartidos por GUI y CLI (único lugar con español de presentación)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Iterable

from pcounter.domain.errors import ValidationError
from pcounter.domain.recurrence import RecurrenceKind, RecurrenceRule

DATE_FMT = "%d/%m/%Y"

KIND_LABELS: dict[RecurrenceKind, str] = {
    RecurrenceKind.ONCE: "Fecha única",
    RecurrenceKind.EVERY_N_DAYS: "Cada X días",
    RecurrenceKind.EVERY_N_MONTHS: "Cada X meses",
    RecurrenceKind.SPECIFIC_DATES: "Fechas específicas",
}
LABEL_TO_KIND: dict[str, RecurrenceKind] = {label: kind for kind, label in KIND_LABELS.items()}

# Estado vacío (primer uso): lo muestra la ventana y lo documenta el README.
EMPTY_TITLE = "No hay contadores"
EMPTY_HINT = "Creá el primero usando el panel de la izquierda:"
EMPTY_STEPS = (
    "1.  Escribí el nombre del evento (solo letras)",
    "2.  Elegí cómo se repite y la fecha en el calendario",
    "3.  Apretá «Agregar»",
)


DEFAULT_DB_LABEL = "default"


def database_label(name: str, is_default: bool) -> str:
    """Texto del encabezado: «default» para la base por defecto; si no, el nombre del archivo."""
    return DEFAULT_DB_LABEL if is_default else name


def shorten(text: str, limit: int = 24) -> str:
    """Recorta con «…» para que un nombre largo no desborde el encabezado."""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def parse_date(text: str, today: date | None = None) -> date:
    """Acepta DD/MM/AAAA, AAAA-MM-DD o «hoy» (para la línea de comandos, donde no hay calendario)."""
    raw = (text or "").strip()
    if raw.casefold() in ("hoy", "today"):
        return today or date.today()
    for fmt in (DATE_FMT, "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValidationError(f"Fecha inválida «{text}». Usá DD/MM/AAAA (también AAAA-MM-DD o «hoy»).")


def format_date(value: date) -> str:
    return value.strftime(DATE_FMT)


def format_dates(dates: Iterable[date], sep: str = ",") -> str:
    """Varias fechas en una línea. Con «,» (sin espacios) el resultado se puede pegar tal cual en --dates."""
    return sep.join(format_date(d) for d in dates)


def format_days(days: int | None) -> str:
    """Para frases: «hoy», «1 día», «26 días»."""
    if days is None:
        return "—"
    if days == 0:
        return "hoy"
    return "1 día" if days == 1 else f"{days} días"


def chip_days_parts(days: int | None) -> tuple[str, str]:
    """Para el chip: (texto grande, unidad)."""
    if days is None:
        return "—", ""
    if days == 0:
        return "Hoy", ""
    return str(days), "día" if days == 1 else "días"


def describe_rule(rule: RecurrenceRule) -> str:
    parts = rule.parts()
    n = parts.interval
    if parts.kind is RecurrenceKind.EVERY_N_DAYS:
        return "Cada día" if n == 1 else f"Cada {n} días"
    if parts.kind is RecurrenceKind.EVERY_N_MONTHS:
        return "Cada mes" if n == 1 else f"Cada {n} meses"
    if parts.kind is RecurrenceKind.SPECIFIC_DATES:
        k = len(parts.dates)
        return f"{k} fecha específica" if k == 1 else f"{k} fechas específicas"
    return "Fecha única"
