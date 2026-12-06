"""Interfaz de línea de comandos.

El nombre del contador va SIEMPRE primero; después, las opciones.

    pcounter                         abre la ventana
    pcounter <contador>              muestra cuántos días faltan (nombre exacto o prefijo único)
    pcounter --list                  lista todos los contadores
    pcounter <contador> --add ...    crea un contador
    pcounter <contador> --edit ...   modifica un contador (nombre exacto)
    pcounter <contador> --delete     elimina un contador (nombre exacto; pide confirmación)
    pcounter <contador> --full       muestra también todas sus fechas (contadores de fechas específicas)
    pcounter --list --full           lista todos los contadores, con todas las fechas de los de fechas específicas
    pcounter <contador> --edit --adddate FECHA | --deldate FECHA    agrega o quita UNA fecha
    pcounter --demo                  prueba con datos de ejemplo en una base temporal (no toca tus datos)

Las acciones son flags sobre el nombre del contador (y no subcomandos) para no reservar palabras:
un contador llamado «add» o «delete» se sigue pudiendo consultar con su nombre.

Códigos de salida: 0 ok · 1 no encontrado / datos inválidos / operación cancelada · 2 uso incorrecto
· 3 error de almacenamiento · 4 sin entorno gráfico
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Sequence, TextIO

from pcounter import __version__
from pcounter.application.countdown import Countdown
from pcounter.application.demo import seed_demo
from pcounter.application.service import EventService
from pcounter.bootstrap import Container, build_container
from pcounter.domain.errors import PCounterError, StorageError, ValidationError
from pcounter.domain.models import Event
from pcounter.domain.recurrence import RecurrenceFactory, RecurrenceKind, RecurrenceRule
from pcounter.domain.status import RagStatus
from pcounter.presentation.formatting import (
    database_label, describe_rule, format_date, format_dates, format_days, parse_date,
)

EXIT_OK, EXIT_ERROR, EXIT_STORAGE, EXIT_NO_GUI = 0, 1, 3, 4

_ANSI = {RagStatus.RED: "31", RagStatus.AMBER: "33", RagStatus.GREEN: "32", RagStatus.NONE: "90"}

_EPILOG = """\
ejemplos:
  pcounter "Vacaciones" --add --once 10/01/2027
  pcounter "Pago de tarjeta" --add --every-months 1 --start 15/12/2026
  pcounter "Service del auto" --add --every-days 180 --start hoy
  pcounter "Feriados puente" --add --dates 08/12/2026,25/12/2026,01/01/2027
  pcounter "Vacaciones" --edit --rename "Vacaciones de verano" --once 20/01/2027
  pcounter "Vacaciones" --edit --start 30/11/2026    (solo cambia la fecha; conserva tipo e intervalo)
  pcounter "Feriados puente" --full                  (muestra todas sus fechas)
  pcounter "Feriados puente" --edit --adddate 05/01/2027
  pcounter "Feriados puente" --edit --deldate 25/12/2026
  pcounter "Vacaciones" --delete

Las fechas se escriben DD/MM/AAAA, AAAA-MM-DD o «hoy». En --dates van separadas por comas, sin espacios.
En un contador de fechas específicas, --adddate y --deldate agregan o quitan UNA fecha (--dates las reemplaza todas).
El nombre del contador va siempre primero y solo admite letras (A-Z, Ñ, tildes, Ü) y espacios entre palabras.
"""

# Fechas parecidas a 25/12/2026 o 2026-12-25: se usa para dar un mensaje útil cuando alguien las escribe donde va el nombre.
_DATE_LIKE = re.compile(r"^\d{1,4}[/-]\d{1,2}[/-]\d{1,4}$")


def _date_arg(text: str):
    try:
        return parse_date(text)
    except ValidationError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _dates_arg(text: str) -> list[date]:
    """--dates recibe UN solo valor con las fechas separadas por comas: 08/12/2026,25/12/2026."""
    items = [part.strip() for part in text.split(",")]
    if not all(items):
        raise argparse.ArgumentTypeError("lista de fechas inválida: separalas con comas, sin elementos vacíos "
                                         "(08/12/2026,25/12/2026)")
    try:
        return [parse_date(item) for item in items]
    except ValidationError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pcounter",
        # argparse pondría [contador] al final del usage; se escribe a mano para que el nombre vaya primero.
        usage="pcounter [CONTADOR] [opciones]",
        description=(
            "Cuenta regresiva de días para tus eventos.\n"
            "\n"
            "  pcounter                       abre la ventana\n"
            "  pcounter CONTADOR              muestra cuántos días faltan\n"
            "  pcounter CONTADOR --full       ... y todas sus fechas (fechas específicas)\n"
            "  pcounter CONTADOR --add ...    crea un contador\n"
            "  pcounter CONTADOR --edit ...   modifica un contador\n"
            "  pcounter CONTADOR --delete     elimina un contador\n"
            "  pcounter --list                lista todos los contadores\n"
            "  pcounter --list --full         ... con todas las fechas de los de fechas específicas\n"
            "\n"
            "El nombre del contador va siempre primero y solo puede tener letras del alfabeto español\n"
            "(incluye Ñ, tildes y Ü) y espacios entre palabras: sin números ni símbolos."
        ),
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "contador", nargs="?", metavar="CONTADOR",
        help="nombre del contador; va siempre primero; solo letras y espacios (para consultar alcanza un prefijo "
             "único; para --edit y --delete, el nombre exacto)",
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("-l", "--list", action="store_true",
                         help="lista todos los contadores: nombre, tipo, cuánto resta y próxima fecha")
    actions.add_argument("--gui", action="store_true", help="abre la ventana aunque se indique un contador")
    actions.add_argument("-a", "--add", action="store_true", help="crea el contador (requiere una repetición)")
    actions.add_argument("-e", "--edit", action="store_true",
                         help="modifica el contador: --rename, --start, --adddate, --deldate y/o una repetición nueva")
    actions.add_argument("-d", "--delete", action="store_true", help="elimina el contador")
    parser.add_argument("-y", "--yes", action="store_true", help="con --delete: no pedir confirmación")
    parser.add_argument("--rename", metavar="NUEVO", help="con --edit: nuevo nombre")

    kinds = parser.add_mutually_exclusive_group()
    kinds.add_argument("--once", type=_date_arg, metavar="FECHA", help="repetición: fecha única")
    kinds.add_argument("--every-days", type=int, metavar="N", help="repetición: cada N días (requiere --start)")
    kinds.add_argument("--every-months", type=int, metavar="N", help="repetición: cada N meses (requiere --start)")
    kinds.add_argument("--dates", type=_dates_arg, metavar="FECHAS",
                       help="repetición: fechas específicas, separadas por comas y sin espacios (08/12/2026,25/12/2026)")
    parser.add_argument("--start", type=_date_arg, metavar="FECHA",
                        help="fecha inicial de --every-days / --every-months; con --edit sola, cambia la fecha "
                             "conservando tipo e intervalo")
    parser.add_argument("--adddate", type=_date_arg, metavar="FECHA",
                        help="con --edit: agrega UNA fecha a un contador de fechas específicas")
    parser.add_argument("--deldate", type=_date_arg, metavar="FECHA",
                        help="con --edit: quita UNA fecha de un contador de fechas específicas")

    parser.add_argument("-j", "--json", action="store_true", help="salida en JSON (consulta y --list)")
    parser.add_argument("--full", action="store_true",
                        help="con --list o con el nombre de un contador: muestra también todas sus fechas "
                             "(contadores de fechas específicas)")
    parser.add_argument("--demo", action="store_true",
                        help="prueba la app con contadores de ejemplo en una base temporal (no toca tus datos)")
    parser.add_argument("--db", metavar="RUTA", help="archivo de base de datos alternativo")
    parser.add_argument("-V", "--version", action="version", version=f"pcounter {__version__}")
    return parser


def _parse(parser: argparse.ArgumentParser, argv: Sequence[str] | None) -> argparse.Namespace:
    """parse_args, pero con mensajes que explican los dos tropiezos típicos: fechas separadas por espacios
    y una fecha escrita donde va el nombre del contador."""
    args, extra = parser.parse_known_args(argv)
    comma_hint = "las fechas de --dates se separan con comas, sin espacios: --dates 08/12/2026,25/12/2026"
    single_hint = ("--adddate y --deldate reciben UNA sola fecha; para reemplazar la lista completa usá "
                   "--dates 08/12/2026,25/12/2026")
    singles = args.adddate is not None or args.deldate is not None
    if args.contador is not None and _DATE_LIKE.match(args.contador):
        if args.dates is not None:
            parser.error(f"«{args.contador}» parece una fecha, no un nombre. El nombre del contador va primero y "
                         f"{comma_hint} (ejemplo: pcounter NOMBRE --add --dates 08/12/2026,25/12/2026)")
        if singles:
            parser.error(f"«{args.contador}» parece una fecha, no un nombre. El nombre del contador va primero. "
                         f"{single_hint}")
    if extra:
        if all(_DATE_LIKE.match(item) for item in extra):
            if args.dates is not None:
                parser.error(comma_hint)
            if singles:
                parser.error(single_hint)
        parser.error("argumentos no reconocidos: " + " ".join(extra))
    return args


def _validate(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Combinaciones inválidas de opciones: son errores de uso (código 2) y se detectan antes de tocar la base."""
    has_rule = any(v is not None for v in (args.once, args.every_days, args.every_months, args.dates))
    mutating = args.add or args.edit or args.delete
    if mutating and args.contador is None:
        parser.error("--add, --edit y --delete necesitan el nombre del contador, que va primero "
                     "(pcounter NOMBRE --add ...)")
    if args.demo and mutating:
        parser.error("--demo es solo para probar la interfaz; no se combina con --add, --edit ni --delete")
    if args.json and mutating:
        parser.error("--json solo se usa al consultar o con --list")
    adjusting = args.adddate is not None or args.deldate is not None
    if adjusting and not args.edit:
        parser.error("--adddate y --deldate solo se usan con --edit "
                     "(¿querías agregar o quitar una fecha de un contador? agregá --edit)")
    if adjusting and (has_rule or args.start is not None):
        parser.error("--adddate y --deldate modifican las fechas que el contador ya tiene; no se combinan con "
                     "--dates, --once, --every-days, --every-months ni --start")
    if adjusting and args.adddate == args.deldate:
        parser.error("--adddate y --deldate no pueden ser la misma fecha")
    if args.full and (mutating or args.gui or (not args.list and args.contador is None)):
        parser.error("--full se usa solo con --list o con el nombre de un contador (para consultarlo)")
    if (has_rule or args.start is not None) and not (args.add or args.edit):
        parser.error("las opciones de repetición y --start solo se usan con --add o --edit "
                     "(¿querías modificar el contador? agregá --edit)")
    if args.rename is not None and not args.edit:
        parser.error("--rename solo se usa con --edit")
    if args.start is not None and (args.once is not None or args.dates is not None):
        parser.error("--start no se combina con --once ni con --dates (esas opciones ya traen sus fechas)")
    every = args.every_days is not None or args.every_months is not None
    if every and args.start is None and not args.edit:  # al editar puede heredarse la fecha actual
        parser.error("--every-days y --every-months necesitan --start FECHA")
    if args.add and not has_rule:
        parser.error("--add necesita una repetición: --once, --every-days, --every-months o --dates")
    if args.edit and not has_rule and args.rename is None and args.start is None and not adjusting:
        parser.error("--edit necesita algo que cambiar: --rename, --start, --adddate, --deldate y/o una repetición")


def _rule_from_args(args: argparse.Namespace) -> RecurrenceRule | None:
    if args.once is not None:
        return RecurrenceFactory.create(RecurrenceKind.ONCE, start=args.once)
    if args.every_days is not None:
        return RecurrenceFactory.create(RecurrenceKind.EVERY_N_DAYS, interval=args.every_days, start=args.start)
    if args.every_months is not None:
        return RecurrenceFactory.create(RecurrenceKind.EVERY_N_MONTHS, interval=args.every_months, start=args.start)
    if args.dates is not None:
        return RecurrenceFactory.create(RecurrenceKind.SPECIFIC_DATES, dates=args.dates)
    return None


def _edited_rule(event: Event, args: argparse.Namespace) -> RecurrenceRule | None:
    """Nueva regla para --edit, completando con lo que el contador ya tiene (None = no cambia la repetición)."""
    parts = event.rule.parts()
    if args.once is not None:
        return RecurrenceFactory.create(RecurrenceKind.ONCE, start=args.once)
    if args.dates is not None:
        return RecurrenceFactory.create(RecurrenceKind.SPECIFIC_DATES, dates=args.dates)
    if args.every_days is not None or args.every_months is not None:
        kind = RecurrenceKind.EVERY_N_DAYS if args.every_days is not None else RecurrenceKind.EVERY_N_MONTHS
        interval = args.every_days if args.every_days is not None else args.every_months
        start = args.start if args.start is not None else parts.start  # sin --start: conserva la fecha actual
        if start is None:
            raise ValidationError(f"«{event.name}» tiene fechas específicas y no hay una fecha inicial que conservar: "
                                  "indicá --start FECHA.")
        return RecurrenceFactory.create(kind, interval=interval, start=start)
    if args.start is not None:  # solo la fecha: se conservan el tipo y el intervalo
        if parts.start is None:
            raise ValidationError(f"«{event.name}» tiene fechas específicas, no una fecha inicial. Para cambiarlas usá "
                                  "--dates (o --once / --every-days / --every-months para cambiar de tipo).")
        return RecurrenceFactory.create(parts.kind, interval=parts.interval, start=args.start)
    return None  # solo se renombra


def _adjusted_dates(event: Event, args: argparse.Namespace) -> tuple[RecurrenceRule, list[str]]:
    """--deldate / --adddate: quita y/o agrega UNA fecha de un contador de fechas específicas (lo mismo que
    «Quitar seleccionada» y «+» de la ventana). Devuelve la regla resultante y las notas para el mensaje."""
    parts = event.rule.parts()
    if parts.kind is not RecurrenceKind.SPECIFIC_DATES:
        raise ValidationError(
            f"«{event.name}» no es de fechas específicas (es: {describe_rule(event.rule).lower()}). --adddate y "
            "--deldate solo sirven con ese tipo; para cambiar de tipo usá --dates con la lista completa.")
    dates = list(parts.dates)
    notes: list[str] = []
    if args.deldate is not None:
        if args.deldate not in dates:
            raise ValidationError(f"«{event.name}» no tiene la fecha {format_date(args.deldate)}. "
                                  f"Sus fechas: {format_dates(dates, ', ')}.")
        dates.remove(args.deldate)
        notes.append(f"quitada {format_date(args.deldate)}")
    if args.adddate is not None:
        if args.adddate in dates:
            notes.append(f"ya tenía {format_date(args.adddate)}")  # como en la ventana: agregar una repetida no hace nada
        else:
            dates.append(args.adddate)
            notes.append(f"agregada {format_date(args.adddate)}")
    if not dates:  # igual que la ventana: un contador de fechas específicas necesita al menos una
        raise ValidationError(f"«{event.name}» se quedaría sin fechas. Para eliminar el contador usá --delete.")
    return RecurrenceFactory.create(RecurrenceKind.SPECIFIC_DATES, dates=dates), notes


def main(
    argv: Sequence[str] | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
    stdin: TextIO | None = None,
) -> int:
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    stdin = stdin if stdin is not None else sys.stdin
    for stream in (out, err):  # consolas con codificación limitada: reemplazar en lugar de fallar
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(errors="replace")
            except (ValueError, OSError):
                pass

    parser = build_parser()
    args = _parse(parser, argv)
    if args.demo and args.db:
        parser.error("--demo usa una base temporal; no se puede combinar con --db")
    _validate(parser, args)
    try:
        rule = _rule_from_args(args) if args.add else None  # se valida antes de abrir la base
        if args.demo:
            # Sandbox: base descartable, así los ejemplos nunca se mezclan con los datos reales.
            with tempfile.TemporaryDirectory(prefix="pcounter-demo-", ignore_cleanup_errors=True) as tmp:
                container = build_container(Path(tmp) / "demo.db")
                seed_demo(container.service)
                return _dispatch(args, container, rule, out, err, stdin)
        return _dispatch(args, build_container(args.db), rule, out, err, stdin)
    except PCounterError as exc:
        print(f"pcounter: {exc}", file=err)
        return EXIT_STORAGE if isinstance(exc, StorageError) else EXIT_ERROR
    except BrokenPipeError:  # `pcounter --list | head`: quien lee cerró la tubería; no es un error
        _silence_broken_pipe(out)
        return EXIT_OK


def _silence_broken_pipe(out: TextIO) -> None:
    """Evita el segundo traceback que Python imprimiría al vaciar stdout durante el cierre."""
    if out is sys.stdout:
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass


def _dispatch(
    args: argparse.Namespace, container: Container, rule: RecurrenceRule | None,
    out: TextIO, err: TextIO, stdin: TextIO,
) -> int:
    service = container.service
    if args.list:
        return _cmd_list(service, args.json, args.full, out)
    if args.add:
        return _cmd_add(service, args.contador, rule, out)
    if args.edit:
        return _cmd_edit(service, args.contador, args, out)
    if args.delete:
        return _cmd_delete(service, args.contador, args.yes, stdin, out, err)
    if args.contador is not None and not args.gui:
        return _cmd_show(service, args.contador, args.json, args.full, out)
    return _launch_gui(container, err, demo=args.demo)


# --- comandos ---
def _cmd_show(service: EventService, query: str, as_json: bool, full: bool, out: TextIO) -> int:
    countdown = service.find_countdown(query)
    if as_json:
        print(json.dumps(_as_dict(countdown, full), ensure_ascii=False, indent=2), file=out)
    else:
        print(_line(countdown, _use_color(out), full), file=out)
    return EXIT_OK


def _cmd_list(service: EventService, as_json: bool, full: bool, out: TextIO) -> int:
    items = service.list_countdowns()
    if as_json:
        print(json.dumps([_as_dict(c, full) for c in items], ensure_ascii=False, indent=2), file=out)
        return EXIT_OK
    if not items:
        print("No hay contadores. Creá uno ejecutando «pcounter» (abre la ventana).", file=out)
        return EXIT_OK
    # <contador> <tipo> <cuánto resta> <próxima ejecución>, una fila por contador. Las columnas se rellenan para
    # alinearse (separadas por un espacio); la última de cada fila no, así no quedan espacios al final.
    # Con --full, los contadores de fechas específicas suman una quinta columna con todas sus fechas
    # (separadas por comas, listas para pegar en --dates).
    color = _use_color(out)
    rows = [
        (c.event.name, describe_rule(c.event.rule).lower(), format_days(c.days_left),
         format_date(c.next_date) if c.next_date else "—", c.rag, _all_dates(c) if full else "")
        for c in items
    ]
    name_w, kind_w, left_w = (max(len(row[i]) for row in rows) for i in range(3))
    next_w = max((len(row[3]) for row in rows if row[5]), default=0)  # solo hace falta si hay quinta columna
    for name, kind, left, nxt, rag, dates in rows:
        cells = [name.ljust(name_w), kind.ljust(kind_w), _paint(left.ljust(left_w), rag, color),
                 nxt.ljust(next_w) if dates else nxt]
        if dates:
            cells.append(dates)
        print(" ".join(cells), file=out)
    return EXIT_OK


def _cmd_add(service: EventService, name: str, rule: RecurrenceRule, out: TextIO) -> int:
    countdown = service.create_event(name, rule)
    print(f"Agregado «{countdown.event.name}»: {_summary(countdown)}", file=out)
    return EXIT_OK


def _cmd_edit(service: EventService, name: str, args: argparse.Namespace, out: TextIO) -> int:
    event = service.find_event(name)  # exacto: nunca se modifica un contador «por aproximación»
    notes: list[str] = []
    if args.adddate is not None or args.deldate is not None:
        rule, notes = _adjusted_dates(event, args)
    else:
        rule = _edited_rule(event, args) or event.rule
    new_name = args.rename if args.rename is not None else event.name
    if notes and rule == event.rule and new_name == event.name:  # p. ej. --adddate de una fecha que ya estaba
        print(f"Sin cambios en «{event.name}» ({'; '.join(notes)}).", file=out)
        return EXIT_OK
    countdown = service.update_event(event.id, new_name, rule)
    if countdown.event.name != event.name:
        notes.insert(0, f"antes «{event.name}»")
    detail = f" ({'; '.join(notes)})" if notes else ""
    print(f"Modificado «{countdown.event.name}»{detail}: {_summary(countdown)}", file=out)
    return EXIT_OK


def _cmd_delete(service: EventService, name: str, assume_yes: bool, stdin: TextIO, out: TextIO, err: TextIO) -> int:
    event = service.find_event(name)  # exacto
    if not assume_yes and not _confirm(f"¿Eliminar «{event.name}»?", stdin, err):
        print("Cancelado.", file=err)
        return EXIT_ERROR
    service.delete_event(event.id)
    print(f"Eliminado «{event.name}».", file=out)
    return EXIT_OK


def _confirm(question: str, stdin: TextIO, err: TextIO) -> bool:
    try:
        interactive = stdin.isatty()
    except (AttributeError, ValueError):
        interactive = False
    if not interactive:  # en scripts nunca se borra «por defecto»: hay que pedirlo explícitamente
        raise ValidationError("Para eliminar sin una terminal interactiva usá --yes.")
    print(f"{question} [s/N]: ", end="", file=err, flush=True)
    return stdin.readline().strip().casefold() in {"s", "si", "sí", "y", "yes"}


def _launch_gui(container: Container, err: TextIO, demo: bool = False) -> int:
    try:  # importación diferida: el CLI funciona aunque tkinter no esté instalado
        import tkinter

        from pcounter.presentation.gui.main_window import run
    except ImportError:
        print("pcounter: tkinter no está disponible. En Debian/Ubuntu: sudo apt install python3-tk", file=err)
        return EXIT_NO_GUI
    try:
        title = "pcounter — modo demo (los cambios no se guardan)" if demo else "pcounter"
        run(container.service, title, db_label=database_label(container.database.name, container.is_default_database))
    except tkinter.TclError as exc:
        print(f"pcounter: no se pudo abrir la ventana ({exc}). ¿Hay un entorno gráfico disponible?", file=err)
        return EXIT_NO_GUI
    return EXIT_OK


# --- formato ---
def _all_dates(c: Countdown) -> str:
    """Todas las fechas de un contador de fechas específicas, separadas por comas; "" para los demás tipos."""
    parts = c.event.rule.parts()
    return format_dates(parts.dates) if parts.kind is RecurrenceKind.SPECIFIC_DATES else ""


def _line(c: Countdown, color: bool, full: bool = False) -> str:
    dates = _all_dates(c) if full else ""
    rule = describe_rule(c.event.rule) + (f": {dates}" if dates else "")
    if c.next_date is None:
        return f"{c.event.name}: sin próximas fechas" + (f" · {rule}" if dates else "")
    days = _paint(format_days(c.days_left), c.rag, color)
    return f"{c.event.name}: {days} · próxima: {format_date(c.next_date)} · {rule}"


def _summary(c: Countdown) -> str:
    kind = describe_rule(c.event.rule).lower()
    if c.next_date is None:
        return f"{kind} · sin próximas fechas"
    return f"{kind} · {format_days(c.days_left)} · próxima {format_date(c.next_date)}"


def _as_dict(c: Countdown, full: bool = False) -> dict:
    data = {
        "name": c.event.name,
        "days_left": c.days_left,
        "next_date": c.next_date.isoformat() if c.next_date else None,
        "status": c.rag.value,
        "repeat": describe_rule(c.event.rule),
    }
    if full:  # con --full: todas las fechas (ISO) de los contadores de fechas específicas; null en los demás tipos
        parts = c.event.rule.parts()
        specific = parts.kind is RecurrenceKind.SPECIFIC_DATES
        data["dates"] = [d.isoformat() for d in parts.dates] if specific else None
    return data


def _paint(text: str, rag: RagStatus, enabled: bool) -> str:
    return f"\033[{_ANSI[rag]}m{text}\033[0m" if enabled else text


def _use_color(stream: TextIO) -> bool:
    env = os.environ
    if env.get("NO_COLOR") or not hasattr(stream, "isatty") or not stream.isatty():
        return False
    if os.name == "nt":  # consolas antiguas de Windows no interpretan ANSI
        return bool(env.get("WT_SESSION") or env.get("ANSICON") or env.get("TERM"))
    return env.get("TERM") != "dumb"
