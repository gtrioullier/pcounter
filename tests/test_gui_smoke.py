"""Prueba de humo de la ventana real. Se omite sola si no hay tkinter o entorno gráfico."""
import io
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

try:
    import tkinter as tk
    _probe = tk.Tk()
    _probe.destroy()
    HAS_DISPLAY = True
except Exception:  # noqa: BLE001 - sin tkinter o sin display
    HAS_DISPLAY = False


@unittest.skipUnless(HAS_DISPLAY, "requiere tkinter y un entorno gráfico")
class GuiSmokeTest(unittest.TestCase):
    def setUp(self):
        from pcounter.application.demo import seed_demo
        from pcounter.bootstrap import build_container
        from pcounter.presentation.gui.main_window import MainWindow

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.container = build_container(Path(tmp.name) / "gui.db")
        seed_demo(self.container.service)
        self.win = MainWindow(self.container.service)
        self.addCleanup(self.win.destroy)
        self.win.update()

    def names(self):
        return [c.event.name for c in self.container.service.list_countdowns()]

    def test_initial_state(self):
        self.assertEqual(len(self.win._chips), 6)
        self.assertTrue(self.win._btn_add.instate(["!disabled"]))
        self.assertTrue(self.win._btn_save.instate(["disabled"]))
        self.assertTrue(self.win._btn_delete.instate(["disabled"]))

    def test_add_through_widgets(self):
        self.win._name_var.set("Nuevo desde la GUI")
        self.win._date_picker.set(date(2027, 6, 1))
        self.win._btn_add.invoke()
        self.win.update()
        self.assertIn("Nuevo desde la GUI", self.names())
        self.assertEqual(len(self.win._chips), 7)
        self.assertEqual(self.win._name_var.get(), "")

    def test_name_with_digits_is_rejected_with_a_message(self):
        self.win._name_var.set("Cumple2027")
        self.win._date_picker.set(date(2027, 6, 1))
        self.win._btn_add.invoke()
        self.assertIn("alfabeto español", self.win._err_var.get())
        self.assertEqual(len(self.names()), 6)  # no se creó

    def test_validation_message_is_shown(self):
        self.win._btn_add.invoke()
        self.assertEqual(self.win._err_var.get(), "El nombre es obligatorio.")

    def test_edit_flow_and_add_disabled_while_editing(self):
        chip = next(c for c in self.win._chips if c.event_id is not None)
        chip.event_generate("<Button-1>")
        self.win.update()
        self.assertTrue(self.win._btn_add.instate(["disabled"]))
        self.assertTrue(self.win._btn_save.instate(["!disabled"]))
        self.assertTrue(self.win._mode_var.get().startswith("Editando: "))
        self.win._name_var.set("Renombrado")
        self.win._btn_save.invoke()
        self.win.update()
        self.assertIn("Renombrado", self.names())
        self.assertEqual(len(self.names()), 6)  # sin duplicados
        self.assertEqual(self.win._mode_var.get(), "Nuevo contador")  # volvió al inicio
        self.assertTrue(self.win._btn_add.instate(["!disabled"]))

    def test_specific_dates_list(self):
        self.win._kind_var.set("Fechas específicas")
        self.win._on_kind_change()
        self.win._spec_picker.set(date(2027, 1, 5))
        self.win._spec_add()
        self.win._spec_picker.set(date(2027, 1, 2))
        self.win._spec_add()
        self.assertEqual(self.win._spec_list.get(0, "end"), ("02/01/2027", "05/01/2027"))

    def test_calendar_popup_opens_and_picks(self):
        picker = self.win._date_picker
        picker.open()
        self.win.update()
        self.assertIsNotNone(picker.popup)
        day = next(w for w in picker.grid_area.winfo_children() if w.cget("text") == "15")
        day.event_generate("<Button-1>")
        self.win.update()
        self.assertIsNone(picker.popup)
        self.assertEqual(picker.get().day, 15)


@unittest.skipUnless(HAS_DISPLAY, "requiere tkinter y un entorno gráfico")
class GuiLiveSyncTest(unittest.TestCase):
    """La ventana refleja sola lo que otro proceso (la CLI) hace en la misma base, sin tocar nada."""

    def setUp(self):
        from pcounter.bootstrap import build_container
        from pcounter.presentation.gui.main_window import MainWindow

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "sync.db"
        self.win = MainWindow(build_container(self.db).service)
        self.addCleanup(self.win.destroy)
        self.win.update()

    def cli(self, *argv):
        from pcounter.presentation.cli import main

        err = io.StringIO()
        code = main(["--db", str(self.db), *argv], out=io.StringIO(), err=err)
        self.assertEqual(code, 0, err.getvalue())

    def wait_for(self, condition, timeout=4.0):
        end = time.time() + timeout
        while time.time() < end:
            self.win.update()
            if condition():
                return True
            time.sleep(0.05)
        return condition()

    def test_counter_created_from_cli_appears_by_itself(self):
        self.assertEqual(self.win._empty.winfo_manager(), "place")
        self.cli("Desde la CLI", "--add", "--once", "2030-01-01")
        self.assertTrue(self.wait_for(lambda: len(self.win._chips) == 1))
        self.assertEqual(self.win._empty.winfo_manager(), "")

    def test_counter_deleted_from_cli_disappears_by_itself(self):  # el bug reportado
        self.cli("Uno", "--add", "--once", "2030-01-01")
        self.cli("Dos", "--add", "--once", "2030-02-01")
        self.assertTrue(self.wait_for(lambda: len(self.win._chips) == 2))
        self.cli("Uno", "--delete", "--yes")
        self.assertTrue(self.wait_for(lambda: len(self.win._chips) == 1))
        self.cli("Dos", "--delete", "--yes")
        self.assertTrue(self.wait_for(lambda: len(self.win._chips) == 0))
        self.assertEqual(self.win._empty.winfo_manager(), "place")  # vuelve el mensaje de «No hay contadores»

    def test_counter_edited_from_cli_is_updated_by_itself(self):
        self.cli("Fecha", "--add", "--once", "2030-01-01")
        self.assertTrue(self.wait_for(lambda: len(self.win._chips) == 1))
        self.cli("Fecha", "--edit", "--start", "2031-05-05")
        self.assertTrue(self.wait_for(lambda: self.win._chips[0].winfo_children() and
                                      self._chip_has_text("05/05/2031")))

    def _chip_has_text(self, text):
        def walk(widget):
            yield widget
            for child in widget.winfo_children():
                yield from walk(child)
        return any(text in str(w.cget("text")) for w in walk(self.win._chips[0]) if "text" in w.keys())

    def test_specific_dates_edited_from_cli_show_up_in_the_form(self):
        self.cli("Feriados", "--add", "--dates", "2030-01-10,2030-03-05")
        self.assertTrue(self.wait_for(lambda: len(self.win._chips) == 1))
        self.cli("Feriados", "--edit", "--adddate", "2030-02-01", "--deldate", "2030-01-10")
        self.assertTrue(self.wait_for(lambda: self._chip_has_text("01/02/2030")))  # la próxima fecha cambió
        self.win._chips[0].event_generate("<Button-1>")
        self.win.update()
        self.assertEqual(self.win._spec_list.get(0, "end"), ("01/02/2030", "05/03/2030"))  # la lista de la ventana

    def test_deleting_from_cli_the_counter_being_edited_leaves_edit_mode(self):
        self.cli("Uno", "--add", "--once", "2030-01-01")
        self.assertTrue(self.wait_for(lambda: len(self.win._chips) == 1))
        self.win._chips[0].event_generate("<Button-1>")
        self.win.update()
        self.assertEqual(self.win._mode_var.get(), "Editando: Uno")
        self.cli("Uno", "--delete", "--yes")
        self.assertTrue(self.wait_for(lambda: self.win._mode_var.get() == "Nuevo contador"))
        self.assertEqual(self.win._name_var.get(), "")
        self.assertIn("se eliminó desde otra parte", self.win._err_var.get())
        self.assertTrue(self.win._btn_add.instate(["!disabled"]))


@unittest.skipUnless(HAS_DISPLAY, "requiere tkinter y un entorno gráfico")
class GuiHeaderTest(unittest.TestCase):
    def window(self, **kwargs):
        from pcounter.bootstrap import build_container
        from pcounter.presentation.gui.main_window import MainWindow

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        container = build_container(Path(tmp.name) / "mi-base.db")
        win = MainWindow(container.service, **kwargs)
        self.addCleanup(win.destroy)
        win.update()
        return win, container

    def test_shows_database_name_next_to_title(self):
        _, container = self.window()
        win, container = self.window(db_label=container.database.name)
        self.assertEqual(win._db_label.cget("text"), "- mi-base")

    def test_shows_default_for_the_default_database(self):
        win, _ = self.window(db_label="default")
        self.assertEqual(win._db_label.cget("text"), "- default")

    def test_no_label_without_name(self):
        win, _ = self.window()
        self.assertIsNone(win._db_label)

    def test_long_names_are_shortened(self):
        win, _ = self.window(db_label="una-base-con-un-nombre-larguisimo")
        self.assertTrue(win._db_label.cget("text").endswith("…"))


@unittest.skipUnless(HAS_DISPLAY, "requiere tkinter y un entorno gráfico")
class GuiEmptyStateTest(unittest.TestCase):
    """Primer uso: base vacía → mensaje con instrucciones, sin chips."""

    def setUp(self):
        from pcounter.bootstrap import build_container
        from pcounter.presentation.gui.main_window import MainWindow

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.container = build_container(Path(tmp.name) / "vacia.db")
        self.win = MainWindow(self.container.service)
        self.addCleanup(self.win.destroy)
        self.win.update()

    def texts(self):
        return [w.cget("text") for w in self.win._empty.winfo_children()]

    def test_empty_state_is_shown_with_instructions(self):
        from pcounter.presentation.formatting import EMPTY_HINT, EMPTY_TITLE

        self.assertEqual(self.win._chips, [])
        self.assertEqual(self.win._empty.winfo_manager(), "place")
        self.assertEqual(self.texts()[:2], [EMPTY_TITLE, EMPTY_HINT])
        self.assertIn("Agregar", self.texts()[2])
        self.assertEqual(self.win._count_label.cget("text"), "")

    def test_empty_state_disappears_after_creating_the_first_counter(self):
        self.win._name_var.set("Primero")
        self.win._date_picker.set(date(2027, 6, 1))
        self.win._btn_add.invoke()
        self.win.update()
        self.assertEqual(len(self.win._chips), 1)
        self.assertEqual(self.win._empty.winfo_manager(), "")  # oculto
        self.assertEqual(self.win._count_label.cget("text"), "1 evento")

    def test_empty_state_returns_after_deleting_the_last_counter(self):
        self.test_empty_state_disappears_after_creating_the_first_counter()
        self.win._chips[0].event_generate("<Button-1>")
        with mock.patch("pcounter.presentation.gui.main_window.messagebox.askyesno", return_value=True):
            self.win._btn_delete.invoke()
        self.win.update()
        self.assertEqual(self.win._empty.winfo_manager(), "place")


if __name__ == "__main__":
    unittest.main()
