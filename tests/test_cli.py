import contextlib
import io
import json
import os
import tempfile
from unittest import mock
import unittest
from datetime import date, timedelta
from pathlib import Path

from pcounter.bootstrap import build_container
from pcounter.domain.recurrence import EveryNDaysRule, OnceRule
from pcounter.infrastructure.paths import data_dir, default_db_path
from pcounter.presentation.formatting import format_date
from pcounter.presentation.cli import main


def run(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    code = main(list(argv), out=out, err=err, stdin=stdin)
    return code, out.getvalue(), err.getvalue()


class FakeTTY(io.StringIO):
    """Entrada que se comporta como una terminal interactiva."""

    def isatty(self):
        return True


def fdate(days):
    return format_date(date.today() + timedelta(days=days))


class CliTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name) / "t.db")
        service = build_container(self.db).service
        today = date.today()
        service.create_event("Vacaciones", OnceRule(today + timedelta(days=10)))
        service.create_event("Vencimiento", OnceRule(today + timedelta(days=1)))
        service.create_event("Hoy mismo", OnceRule(today))

    def test_show_by_exact_name(self):
        code, out, err = run("--db", self.db, "vacaciones")
        self.assertEqual(code, 0)
        self.assertIn("Vacaciones: 10 días", out)
        self.assertEqual(err, "")

    def test_singular_and_today(self):
        self.assertIn("1 día ·", run("--db", self.db, "Vencimiento")[1])
        self.assertIn("Hoy mismo: hoy", run("--db", self.db, "Hoy mismo")[1])

    def test_prefix(self):
        self.assertIn("Vacaciones", run("--db", self.db, "vac")[1])

    def test_not_found_with_suggestion_exits_1(self):
        code, out, err = run("--db", self.db, "vacacions")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Vacaciones", err)

    def test_ambiguous_exits_1(self):
        code, _, err = run("--db", self.db, "v")
        self.assertEqual(code, 1)
        self.assertIn("varios", err)

    def test_json(self):
        data = json.loads(run("--db", self.db, "vacaciones", "--json")[1])
        self.assertEqual((data["name"], data["days_left"], data["status"]), ("Vacaciones", 10, "amber"))

    def test_list_sorted(self):
        code, out, _ = run("--db", self.db, "--list")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 3)
        self.assertLess(out.index("Hoy mismo"), out.index("Vencimiento"))
        self.assertLess(out.index("Vencimiento"), out.index("Vacaciones"))

    def test_list_json(self):
        data = json.loads(run("--db", self.db, "-l", "-j")[1])
        self.assertEqual([d["name"] for d in data], ["Hoy mismo", "Vencimiento", "Vacaciones"])

    def test_empty_list_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = run("--db", str(Path(tmp) / "vacia.db"), "--list")
        self.assertEqual(code, 0)
        self.assertIn("No hay contadores", out)

    def test_demo_is_a_fresh_sandbox_every_time(self):
        for _ in range(2):
            self.assertEqual(len(json.loads(run("--demo", "-l", "-j")[1])), 6)  # nunca se acumula

    def test_demo_never_touches_the_real_database(self):
        with tempfile.TemporaryDirectory() as home:
            with mock.patch.dict(os.environ, {"PCOUNTER_HOME": home}):
                self.assertEqual(run("--demo", "-l")[0], 0)
                self.assertFalse((Path(home) / "pcounter.db").exists())
                # y la base real sigue vacía aunque se haya usado --demo antes
                self.assertIn("No hay contadores", run("--list")[1])

    def test_demo_cannot_be_combined_with_db(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                run("--demo", "--db", self.db)
        self.assertEqual(ctx.exception.code, 2)

    def test_storage_error_exits_3(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = run("--db", tmp, "x")  # una carpeta no es una base
        self.assertEqual(code, 3)
        self.assertIn("base de datos", err)


class ListFormatTest(unittest.TestCase):
    """Formato de --list: <contador> <tipo> <cuánto resta> <próxima ejecución>."""

    def make(self, *events):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = str(Path(tmp.name) / "f.db")
        service = build_container(db).service
        for name, rule in events:
            service.create_event(name, rule)
        return db

    def test_single_counter_matches_the_requested_example(self):
        target = date.today() + timedelta(days=2)
        db = self.make(("test", OnceRule(target)))
        code, out, _ = run("--db", db, "--list")
        self.assertEqual((code, out), (0, f"test fecha única 2 días {format_date(target)}\n"))

    def test_columns_are_aligned_and_have_no_trailing_spaces(self):
        today = date.today()
        db = self.make(("a", OnceRule(today + timedelta(days=1))),
                       ("Un nombre largo", EveryNDaysRule(today + timedelta(days=30), 5)))
        lines = run("--db", db, "--list")[1].splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0].index("fecha única"), lines[1].index("cada 5 días"))  # misma columna
        self.assertEqual(lines[0].index("1 día"), lines[1].index("30 días"))
        self.assertTrue(all(line == line.rstrip() for line in lines))

    def test_counter_without_upcoming_dates_shows_dashes(self):
        db = self.make(("viejo", OnceRule(date.today() - timedelta(days=3))))
        line = run("--db", db, "--list")[1].strip()
        self.assertEqual(line, "viejo fecha única — —")

    def test_single_counter_command_is_unchanged(self):
        db = self.make(("test", OnceRule(date.today() + timedelta(days=2))))
        self.assertIn("test: 2 días · próxima:", run("--db", db, "test")[1])


class CliManageTest(unittest.TestCase):
    """--add / --edit / --delete."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name) / "m.db")

    def cli(self, *argv, stdin=None):
        return run("--db", self.db, *argv, stdin=stdin)

    def usage_error(self, *argv):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                self.cli(*argv)
        return ctx.exception.code

    def names(self):
        return [d["name"] for d in json.loads(self.cli("--list", "--json")[1])]

    def seed(self):
        self.assertEqual(self.cli("Vacaciones", "--add", "--once", fdate(60))[0], 0)

    # --- add ---
    def test_add_once_then_query(self):
        code, out, err = self.cli("Nuevo", "--add", "--once", fdate(10))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Agregado «Nuevo»: fecha única · 10 días", out)
        self.assertIn(f"próxima {fdate(10)}", out)
        self.assertIn("Nuevo: 10 días", self.cli("Nuevo")[1])

    def test_add_accepts_iso_dates(self):
        target = date.today() + timedelta(days=5)
        self.assertIn(format_date(target), self.cli("Iso", "--add", "--once", target.isoformat())[1])

    def test_add_every_days_starting_today(self):
        out = self.cli("Diario", "--add", "--every-days", "30", "--start", "hoy")[1]
        self.assertIn("cada 30 días · hoy", out)

    def test_add_every_months(self):
        out = self.cli("Mensual", "--add", "--every-months", "2", "--start", fdate(20))[1]
        self.assertIn("cada 2 meses · 20 días", out)

    def test_add_specific_dates(self):
        out = self.cli("Feriados", "--add", "--dates", f"{fdate(100)},{fdate(50)}")[1]
        self.assertIn("2 fechas específicas · 50 días", out)  # la próxima es la más cercana

    def test_add_duplicate_name_is_rejected_case_insensitively(self):
        self.seed()
        code, _, err = self.cli("vacaciones", "--add", "--once", fdate(5))
        self.assertEqual(code, 1)
        self.assertIn("Ya existe", err)
        self.assertEqual(self.names(), ["Vacaciones"])

    def test_add_with_invalid_values_exits_1(self):
        code, _, err = self.cli("X", "--add", "--every-days", "0", "--start", "hoy")
        self.assertEqual(code, 1)
        self.assertIn("intervalo", err)
        self.assertEqual(self.cli("X", "--add", "--once", "01/01/1800")[0], 1)
        self.assertEqual(self.cli("   ", "--add", "--once", fdate(1))[0], 1)
        self.assertEqual(self.names(), [])

    # --- nombres: solo letras del alfabeto español ---
    def test_spanish_letters_are_accepted(self):
        for good in ("Ñandú", "Pingüino", "Cumpleaños de Sofi", "ÁNGEL ñu"):
            self.assertEqual(self.cli(good, "--add", "--once", fdate(5))[0], 0, good)

    def test_digits_and_symbols_are_rejected_naming_the_offending_characters(self):
        code, _, err = self.cli("Cumple2027", "--add", "--once", fdate(5))
        self.assertEqual(code, 1)
        self.assertIn("alfabeto español", err)
        self.assertIn("«2»", err)
        self.assertEqual(self.names(), [])

    def test_rename_must_follow_the_rule_too(self):
        self.seed()
        code, _, err = self.cli("Vacaciones", "--edit", "--rename", "Vacaciones 2027")
        self.assertEqual(code, 1)
        self.assertIn("«2»", err)
        self.assertEqual(self.names(), ["Vacaciones"])

    # --- uso incorrecto: código 2, sin tocar nada ---
    def test_invalid_option_combinations_are_usage_errors(self):
        cases = {
            "add sin repetición": ["X", "--add"],
            "add sin nombre": ["--add", "--once", "01/01/2027"],
            "cada N sin --start": ["X", "--add", "--every-days", "5"],
            "--start sin cada N": ["X", "--add", "--once", "01/01/2027", "--start", "01/01/2027"],
            "dos repeticiones": ["X", "--add", "--once", "01/01/2027", "--dates", "01/01/2027"],
            "fecha ilegible": ["X", "--add", "--once", "no-es-fecha"],
            "rename sin edit": ["X", "--rename", "Y"],
            "repetición sin acción": ["X", "--once", "01/01/2027"],
            "edit sin cambios": ["X", "--edit"],
            "dos acciones": ["X", "--add", "--delete"],
            "json con add": ["X", "--add", "--once", "01/01/2027", "--json"],
            "demo con add": ["--demo", "X", "--add", "--once", "01/01/2027"],
            "start con once": ["X", "--edit", "--once", "01/01/2027", "--start", "01/01/2027"],
            "start con dates": ["X", "--edit", "--dates", "01/01/2027", "--start", "01/01/2027"],
        }
        for label, argv in cases.items():
            with self.subTest(label):
                self.assertEqual(self.usage_error(*argv), 2)
        self.assertEqual(self.names(), [])

    def test_help_lists_examples(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            run("--help")
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("--add", out.getvalue())
        self.assertIn("--every-months", out.getvalue())

    # --- edit ---
    def test_edit_rename_keeps_the_rule(self):
        self.seed()
        code, out, _ = self.cli("vacaciones", "--edit", "--rename", "Vacaciones de verano")  # nombre exacto sin mayúsculas
        self.assertEqual(code, 0)
        self.assertIn("Modificado «Vacaciones de verano» (antes «Vacaciones»): fecha única · 60 días", out)
        self.assertEqual(self.names(), ["Vacaciones de verano"])

    def test_edit_replaces_the_whole_rule(self):
        self.seed()
        out = self.cli("Vacaciones", "--edit", "--every-days", "7", "--start", fdate(3))[1]
        self.assertIn("«Vacaciones»: cada 7 días · 3 días", out)
        self.assertNotIn("(antes", out)  # sin renombrar no se menciona el nombre anterior
        self.assertEqual(json.loads(self.cli("Vacaciones", "--json")[1])["repeat"], "Cada 7 días")

    def test_edit_rename_and_rule_together(self):
        self.seed()
        self.cli("Vacaciones", "--edit", "--rename", "Viaje", "--once", fdate(15))
        data = json.loads(self.cli("Viaje", "--json")[1])
        self.assertEqual((data["name"], data["days_left"]), ("Viaje", 15))

    def test_edit_requires_the_exact_name_and_suggests(self):
        self.seed()
        code, _, err = self.cli("Vac", "--edit", "--rename", "Otro")  # un prefijo NO alcanza para modificar
        self.assertEqual(code, 1)
        self.assertIn("No existe", err)
        self.assertIn("Vacaciones", err)
        self.assertEqual(self.names(), ["Vacaciones"])

    def test_edit_unknown_and_conflicting_names(self):
        self.seed()
        self.cli("Otro", "--add", "--once", fdate(9))
        self.assertEqual(self.cli("Fantasma", "--edit", "--rename", "X")[0], 1)
        code, _, err = self.cli("Otro", "--edit", "--rename", "vacaciones")  # nombre ya tomado
        self.assertEqual((code, "Ya existe" in err), (1, True))
        self.assertEqual(sorted(self.names()), ["Otro", "Vacaciones"])

    # --- edit parcial: --start y heredar lo que el contador ya tiene ---
    def test_edit_start_changes_only_the_date_of_a_one_off_counter(self):  # regresión del bug reportado
        self.seed()  # Vacaciones: fecha única a 60 días
        code, out, _ = self.cli("Vacaciones", "--edit", "--start", fdate(9))
        self.assertEqual(code, 0)
        self.assertIn("«Vacaciones»: fecha única · 9 días", out)
        self.assertIn(f"próxima {fdate(9)}", out)

    def test_edit_start_keeps_type_and_interval_of_recurring_counters(self):
        self.cli("Cada", "--add", "--every-days", "7", "--start", fdate(30))
        self.assertIn("cada 7 días · 2 días", self.cli("Cada", "--edit", "--start", fdate(2))[1])
        self.cli("Mensual", "--add", "--every-months", "3", "--start", fdate(30))
        self.assertIn("cada 3 meses · 4 días", self.cli("Mensual", "--edit", "--start", fdate(4))[1])

    def test_edit_interval_alone_keeps_the_current_start_date(self):
        self.cli("Cada", "--add", "--every-days", "7", "--start", fdate(10))
        self.assertIn("cada 15 días · 10 días", self.cli("Cada", "--edit", "--every-days", "15")[1])

    def test_edit_can_turn_a_one_off_into_recurring_keeping_its_date(self):
        self.seed()
        self.assertIn("cada 6 meses · 60 días", self.cli("Vacaciones", "--edit", "--every-months", "6")[1])

    def test_edit_start_and_rename_together(self):
        self.seed()
        out = self.cli("Vacaciones", "--edit", "--rename", "Viaje", "--start", fdate(7))[1]
        self.assertIn("Modificado «Viaje» (antes «Vacaciones»): fecha única · 7 días", out)

    def test_edit_start_on_specific_dates_explains_what_to_do(self):
        self.cli("Feriados", "--add", "--dates", f"{fdate(5)},{fdate(9)}")
        code, _, err = self.cli("Feriados", "--edit", "--start", fdate(1))
        self.assertEqual(code, 1)
        self.assertIn("--dates", err)
        code, _, err = self.cli("Feriados", "--edit", "--every-days", "5")  # no hay fecha inicial que heredar
        self.assertEqual(code, 1)
        self.assertIn("--start", err)
        self.assertIn("2 fechas específicas", self.cli("Feriados")[1])  # nada cambió

    def test_start_without_an_action_hints_at_edit(self):  # el comando exacto del reporte
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as ctx:
            self.cli("prueba", "--start", fdate(3))
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("--edit", err.getvalue())

    # --- delete ---
    def test_delete_with_yes(self):
        self.seed()
        code, out, _ = self.cli("Vacaciones", "--delete", "--yes")
        self.assertEqual((code, out), (0, "Eliminado «Vacaciones».\n"))
        self.assertEqual(self.names(), [])

    def test_delete_requires_the_exact_name(self):
        self.seed()
        self.assertEqual(self.cli("Vac", "--delete", "--yes")[0], 1)  # nunca por prefijo
        self.assertEqual(self.cli("Fantasma", "--delete", "--yes")[0], 1)
        self.assertEqual(self.names(), ["Vacaciones"])

    def test_delete_without_terminal_and_without_yes_refuses(self):
        self.seed()
        code, _, err = self.cli("Vacaciones", "--delete", stdin=io.StringIO("s\n"))  # no es una terminal
        self.assertEqual(code, 1)
        self.assertIn("--yes", err)
        self.assertEqual(self.names(), ["Vacaciones"])

    def test_delete_interactive_confirmation(self):
        self.seed()
        code, out, err = self.cli("Vacaciones", "--delete", stdin=FakeTTY("s\n"))
        self.assertEqual(code, 0)
        self.assertIn("¿Eliminar «Vacaciones»? [s/N]", err)
        self.assertIn("Eliminado", out)
        self.assertEqual(self.names(), [])

    def test_delete_interactive_decline_keeps_the_counter(self):
        for answer in ("\n", "n\n", "no\n", "cualquier cosa\n"):
            with self.subTest(answer=answer):
                self.seed() if "Vacaciones" not in self.names() else None
                code, _, err = self.cli("Vacaciones", "--delete", stdin=FakeTTY(answer))
                self.assertEqual(code, 1)
                self.assertIn("Cancelado", err)
                self.assertEqual(self.names(), ["Vacaciones"])


class CliNameFirstAndDatesTest(unittest.TestCase):
    """El nombre va primero y --dates usa comas (para no confundir a quien sigue el help)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name) / "n.db")

    def cli(self, *argv):
        return run("--db", self.db, *argv)

    def usage_error(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as ctx:
            self.cli(*argv)
        self.assertEqual(ctx.exception.code, 2)
        return buf.getvalue()

    def help_text(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            run("--help")
        return buf.getvalue()

    # --- --dates con comas ---
    def test_dates_are_comma_separated(self):
        out = self.cli("Feriados", "--add", "--dates", f"{fdate(100)},{fdate(50)},{fdate(75)}")[1]
        self.assertIn("3 fechas específicas · 50 días", out)

    def test_single_date_and_spaces_inside_a_quoted_list(self):
        self.assertIn("1 fecha específica · 9 días", self.cli("Una", "--add", "--dates", fdate(9))[1])
        self.assertIn("2 fechas específicas · 5 días", self.cli("Dos", "--add", "--dates", f"{fdate(9)}, {fdate(5)}")[1])

    def test_dates_accepts_mixed_formats_and_today(self):
        iso = (date.today() + timedelta(days=4)).isoformat()
        self.assertIn("2 fechas específicas · hoy", self.cli("Mixto", "--add", "--dates", f"hoy,{iso}")[1])

    def test_old_space_separated_style_gets_a_helpful_hint(self):
        text = self.usage_error("Feriados", "--add", "--dates", fdate(5), fdate(9))  # nombre primero
        self.assertIn("comas", text)
        self.assertEqual(self.cli("--list")[1].strip(), "No hay contadores. Creá uno ejecutando «pcounter» (abre la ventana).")

    def test_the_name_can_no_longer_be_swallowed_by_dates(self):  # el bug reportado
        text = self.usage_error("--add", "--dates", fdate(5), fdate(9), "Feriados puente")  # nombre al final, con espacios
        self.assertIn("parece una fecha", text)
        self.assertIn("comas", text)
        # y con comas, aun poniendo el nombre al final, funciona sin ambigüedad
        code, out, _ = self.cli("--add", "--dates", f"{fdate(5)},{fdate(9)}", "Feriados puente")
        self.assertEqual(code, 0)
        self.assertIn("Agregado «Feriados puente»", out)

    def test_a_date_written_as_the_name_is_explained(self):
        self.assertIn("parece una fecha", self.usage_error(fdate(5), "--add", "--dates", fdate(9)))

    def test_counter_named_like_a_keyword_is_not_mistaken_for_a_date(self):
        self.assertEqual(self.cli("hoy", "--add", "--dates", fdate(9))[0], 0)  # «hoy» es un nombre válido

    def test_invalid_lists_are_usage_errors(self):
        for bad in (f"{fdate(1)},,{fdate(2)}", f"{fdate(1)},basura", ",", "", "31/02/2027"):
            with self.subTest(bad=bad):
                self.usage_error("X", "--add", "--dates", bad)
        self.assertEqual(self.cli("--list", "--json")[1].strip(), "[]")

    def test_stray_arguments_are_reported(self):
        self.assertIn("no reconocidos: sobrante", self.usage_error("X", "--add", "--once", fdate(3), "sobrante"))

    # --- el nombre va primero en el help ---
    def test_usage_line_and_synopsis_put_the_name_first(self):
        text = self.help_text()
        self.assertIn("usage: pcounter [CONTADOR] [opciones]", text)
        self.assertIn("pcounter CONTADOR --add ...", text)
        self.assertIn("El nombre del contador va siempre primero", text)
        self.assertLess(text.index("usage: pcounter [CONTADOR]"), text.index("--add"))

    def test_usage_errors_also_show_the_name_first(self):
        self.assertIn("usage: pcounter [CONTADOR] [opciones]", self.usage_error("X", "--add"))

    def test_help_documents_the_dates_format(self):
        text = self.help_text()
        self.assertIn("--dates FECHAS", text)
        self.assertIn("comas", text)
        self.assertIn("--dates 08/12/2026,25/12/2026,01/01/2027", text)  # el ejemplo ya usa comas
        self.assertNotIn("08/12/2026 25/12/2026", text)

    def test_every_example_in_the_help_starts_with_the_name(self):
        examples = [line.strip() for line in self.help_text().splitlines() if line.strip().startswith('pcounter "')]
        self.assertGreaterEqual(len(examples), 6)
        for line in examples:
            self.assertRegex(line, r'^pcounter "[^"]+" --(add|edit|delete|full)\b')

    # --- nombres que se confundirían con opciones o fechas: no se pueden crear ---
    def test_names_that_look_like_options_or_dates_cannot_be_created(self):
        for bad in ("-raro", "--add", "25/12/2026", "2026-12-25", "a-b", "x1"):
            with self.subTest(bad=bad):
                code, _, err = self.cli("--add", "--once", fdate(3), "--", bad)  # «--»: argparse no lo toma por opción
                self.assertEqual(code, 1)
                self.assertIn("alfabeto español", err)
        self.assertEqual(self.cli("--list", "--json")[1].strip(), "[]")


class CliSpecificDatesTest(unittest.TestCase):
    """--full, --adddate y --deldate: lo mismo que el «+» y «Quitar seleccionada» de la ventana."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = str(Path(tmp.name) / "f.db")
        self.cli("Feriados", "--add", "--dates", f"{fdate(50)},{fdate(100)},{fdate(75)}")  # se guardan ordenadas

    def cli(self, *argv):
        return run("--db", self.db, *argv)

    def usage_error(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as ctx:
            self.cli(*argv)
        self.assertEqual(ctx.exception.code, 2)
        return buf.getvalue()

    def stored(self, name="Feriados"):
        return json.loads(self.cli(name, "--json", "--full")[1])["dates"]

    @staticmethod
    def iso(days):
        return (date.today() + timedelta(days=days)).isoformat()

    def original(self):
        return [self.iso(50), self.iso(75), self.iso(100)]

    # --- --full ---
    def test_full_lists_every_date_ready_to_paste_into_dates(self):
        self.cli("Cumple", "--add", "--once", fdate(9))
        code, out, _ = self.cli("--list", "--full")
        lines = out.splitlines()
        feriados = next(line for line in lines if line.startswith("Feriados"))
        cumple = next(line for line in lines if line.startswith("Cumple"))
        self.assertEqual(code, 0)
        self.assertTrue(feriados.endswith(f"{fdate(50)},{fdate(75)},{fdate(100)}"))  # ordenadas, sin espacios
        self.assertEqual(cumple.split()[-1], fdate(9))  # los demás tipos quedan como estaban
        self.assertTrue(all(line == line.rstrip() for line in lines))

    def test_list_without_full_does_not_show_every_date(self):
        line = self.cli("--list")[1].strip()
        self.assertNotIn(",", line)
        self.assertTrue(line.endswith(fdate(50)))

    def test_full_columns_are_aligned(self):
        self.cli("Otro feriado", "--add", "--dates", f"{fdate(5)},{fdate(6)}")
        lines = self.cli("--list", "--full")[1].splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(len({len(line) - len(line.split(" ")[-1]) for line in lines}), 1)  # misma columna

    def test_full_on_a_single_counter(self):
        out = self.cli("Feriados", "--full")[1]
        self.assertIn(f"3 fechas específicas: {fdate(50)},{fdate(75)},{fdate(100)}", out)

    def test_full_in_json(self):
        self.cli("Cumple", "--add", "--once", fdate(9))
        data = {d["name"]: d for d in json.loads(self.cli("--list", "--json", "--full")[1])}
        self.assertEqual(data["Feriados"]["dates"], self.original())
        self.assertIsNone(data["Cumple"]["dates"])
        self.assertNotIn("dates", json.loads(self.cli("Feriados", "--json")[1]))  # sin --full no cambia el JSON

    def test_full_misuse_is_a_usage_error(self):
        cases = (["--full"], ["Feriados", "--edit", "--rename", "Otro", "--full"],
                 ["Nuevo", "--add", "--once", fdate(3), "--full"], ["Feriados", "--delete", "--full"],
                 ["--gui", "--full"])
        for argv in cases:
            with self.subTest(argv=argv):
                self.usage_error(*argv)

    # --- --adddate ---
    def test_adddate_adds_one_date_and_keeps_them_sorted(self):
        code, out, _ = self.cli("Feriados", "--edit", "--adddate", fdate(60))
        self.assertEqual(code, 0)
        self.assertIn(f"Modificado «Feriados» (agregada {fdate(60)}): 4 fechas específicas · 50 días", out)
        self.assertEqual(self.stored(), [self.iso(50), self.iso(60), self.iso(75), self.iso(100)])

    def test_adddate_earlier_than_all_changes_the_next_date(self):
        self.assertIn("4 fechas específicas · 5 días", self.cli("Feriados", "--edit", "--adddate", fdate(5))[1])

    def test_adddate_of_an_existing_date_is_a_harmless_no_op(self):  # igual que en la ventana
        code, out, _ = self.cli("Feriados", "--edit", "--adddate", fdate(75))
        self.assertEqual(code, 0)
        self.assertIn(f"Sin cambios en «Feriados» (ya tenía {fdate(75)}).", out)
        self.assertEqual(self.stored(), self.original())

    # --- --deldate ---
    def test_deldate_removes_one_date(self):
        code, out, _ = self.cli("Feriados", "--edit", "--deldate", fdate(50))
        self.assertEqual(code, 0)
        self.assertIn(f"(quitada {fdate(50)}): 2 fechas específicas · 75 días", out)
        self.assertEqual(self.stored(), [self.iso(75), self.iso(100)])

    def test_deldate_of_a_missing_date_fails_and_lists_the_existing_ones(self):
        code, _, err = self.cli("Feriados", "--edit", "--deldate", fdate(60))
        self.assertEqual(code, 1)
        self.assertIn("no tiene la fecha", err)
        self.assertIn(fdate(50), err)  # muestra cuáles tiene
        self.assertEqual(self.stored(), self.original())

    def test_deldate_of_the_last_date_is_refused_like_in_the_window(self):
        self.cli("Feriados", "--edit", "--deldate", fdate(50))
        self.cli("Feriados", "--edit", "--deldate", fdate(75))
        code, _, err = self.cli("Feriados", "--edit", "--deldate", fdate(100))
        self.assertEqual(code, 1)
        self.assertIn("sin fechas", err)
        self.assertIn("--delete", err)
        self.assertEqual(self.stored(), [self.iso(100)])

    # --- combinaciones ---
    def test_moving_a_date_with_deldate_and_adddate_together(self):
        out = self.cli("Feriados", "--edit", "--deldate", fdate(75), "--adddate", fdate(80))[1]
        self.assertIn(f"(quitada {fdate(75)}; agregada {fdate(80)})", out)
        self.assertEqual(self.stored(), [self.iso(50), self.iso(80), self.iso(100)])

    def test_moving_the_only_date_is_allowed(self):
        self.cli("Una", "--add", "--dates", fdate(10))
        self.cli("Una", "--edit", "--deldate", fdate(10), "--adddate", fdate(20))
        self.assertEqual(self.stored("Una"), [self.iso(20)])

    def test_combined_with_rename(self):
        out = self.cli("Feriados", "--edit", "--rename", "Feriados largos", "--adddate", fdate(60))[1]
        self.assertIn(f"Modificado «Feriados largos» (antes «Feriados»; agregada {fdate(60)})", out)
        self.assertEqual(len(self.stored("Feriados largos")), 4)

    def test_dates_still_replaces_the_whole_list(self):
        self.cli("Feriados", "--edit", "--dates", f"{fdate(9)},{fdate(3)}")
        self.assertEqual(self.stored(), [self.iso(3), self.iso(9)])

    # --- solo para fechas específicas ---
    def test_other_types_are_refused_with_guidance(self):
        self.cli("Cumple", "--add", "--once", fdate(9))
        self.cli("Cada", "--add", "--every-days", "7", "--start", fdate(3))
        for name in ("Cumple", "Cada"):
            for flag in ("--adddate", "--deldate"):
                with self.subTest(name=name, flag=flag):
                    code, _, err = self.cli(name, "--edit", flag, fdate(3))
                    self.assertEqual(code, 1)
                    self.assertIn("no es de fechas específicas", err)
                    self.assertIn("--dates", err)

    # --- uso incorrecto ---
    def test_invalid_combinations_are_usage_errors(self):
        cases = {
            "sin --edit": ["Feriados", "--adddate", fdate(60)],
            "con --add": ["Nuevo", "--add", "--once", fdate(3), "--adddate", fdate(60)],
            "con --dates": ["Feriados", "--edit", "--adddate", fdate(60), "--dates", f"{fdate(1)},{fdate(2)}"],
            "con --once": ["Feriados", "--edit", "--deldate", fdate(50), "--once", fdate(2)],
            "con --start": ["Feriados", "--edit", "--adddate", fdate(60), "--start", fdate(2)],
            "con --every-days": ["Feriados", "--edit", "--adddate", fdate(60), "--every-days", "5"],
            "misma fecha": ["Feriados", "--edit", "--adddate", fdate(60), "--deldate", fdate(60)],
            "fecha ilegible": ["Feriados", "--edit", "--adddate", "no-es-fecha"],
        }
        for label, argv in cases.items():
            with self.subTest(label):
                self.usage_error(*argv)
        self.assertEqual(self.stored(), self.original())  # nada cambió

    def test_several_dates_after_adddate_get_a_helpful_hint(self):
        text = self.usage_error("Feriados", "--edit", "--adddate", fdate(60), fdate(61))
        self.assertIn("UNA sola fecha", text)
        self.assertIn("--dates", text)
        text = self.usage_error("--edit", "--adddate", fdate(60), fdate(61), "Feriados")  # con el nombre al final
        self.assertIn("parece una fecha", text)

    def test_help_documents_the_new_flags(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            run("--help")
        for flag in ("--full", "--adddate", "--deldate"):
            self.assertIn(flag, buf.getvalue())


class BrokenPipeTest(unittest.TestCase):
    def test_closed_pipe_is_not_an_error(self):
        class ClosedPipe(io.StringIO):
            def write(self, _text):
                raise BrokenPipeError(32, "Broken pipe")

        err = io.StringIO()
        code = main(["--demo", "--list"], out=ClosedPipe(), err=err)
        self.assertEqual((code, err.getvalue()), (0, ""))


class PathsTest(unittest.TestCase):
    def test_per_platform(self):
        home = Path("/home/u")
        self.assertEqual(data_dir({}, "linux", home), home / ".local/share/pcounter")
        self.assertEqual(data_dir({"XDG_DATA_HOME": "/x"}, "linux", home), Path("/x/pcounter"))
        self.assertEqual(data_dir({"APPDATA": "/appdata"}, "win32", home), Path("/appdata/pcounter"))
        self.assertEqual(data_dir({}, "darwin", home), home / "Library/Application Support/pcounter")

    def test_override_and_db_name(self):
        self.assertEqual(data_dir({"PCOUNTER_HOME": "/datos"}, "win32"), Path("/datos"))
        self.assertEqual(default_db_path(environ={"PCOUNTER_HOME": "/datos"}), Path("/datos/pcounter.db"))


if __name__ == "__main__":
    unittest.main()
