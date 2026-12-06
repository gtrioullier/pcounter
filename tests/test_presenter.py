import unittest
from datetime import date

from pcounter.application.service import EventService
from pcounter.domain.errors import StorageError
from pcounter.domain.recurrence import EveryNMonthsRule, OnceRule, RecurrenceKind
from pcounter.presentation.gui.presenter import FormData, Presenter
from tests.fakes import FakeView, FixedClock, InMemoryEventRepository

TODAY = date(2026, 11, 21)


class PresenterTest(unittest.TestCase):
    def setUp(self):
        self.repo = InMemoryEventRepository()
        self.clock = FixedClock(TODAY)
        self.service = EventService(self.repo, self.clock)
        self.view = FakeView()
        self.presenter = Presenter(self.view, self.service)
        self.service.create_event("Vacaciones", OnceRule(date(2027, 1, 10)))
        self.service.create_event("ABL", EveryNMonthsRule(date(2026, 12, 2), 2))
        self.presenter.start()

    def fill(self, name="Nuevo", kind=RecurrenceKind.ONCE, start=date(2027, 2, 1), **kw):
        self.view.form = FormData(name=name, kind=kind, start=start, **kw)

    def select(self, name):
        event = self.repo.find_by_name(name)
        self.presenter.on_select(event.id)
        return event

    # --- estado inicial ---
    def test_start_shows_list_in_new_mode(self):
        self.assertEqual(self.view.names, ["ABL", "Vacaciones"])
        self.assertIsNone(self.view.mode)
        self.assertIsNone(self.view.selected_id)
        self.assertFalse(self.presenter.editing)

    # --- alta ---
    def test_add_creates_and_returns_to_initial_state(self):
        self.fill("Cumple")
        self.presenter.on_add()
        self.assertIn("Cumple", self.view.names)
        self.assertEqual(self.view.form, FormData())
        self.assertEqual((self.view.error, self.view.mode), ("", None))

    def test_add_validates_name_before_date(self):
        self.fill(name="  ", start=None)
        self.presenter.on_add()
        self.assertEqual(self.view.error, "El nombre es obligatorio.")
        self.assertEqual(len(self.view.names), 2)

    def test_add_without_date_shows_error_and_keeps_form(self):
        self.fill("Cumple", start=None)
        self.presenter.on_add()
        self.assertEqual(self.view.error, "Elegí una fecha en el calendario.")
        self.assertEqual(self.view.form.name, "Cumple")
        self.assertEqual(len(self.view.names), 2)

    def test_add_with_bad_interval(self):
        self.fill("Cada", kind=RecurrenceKind.EVERY_N_DAYS, interval=0)
        self.presenter.on_add()
        self.assertIn("intervalo", self.view.error)

    def test_add_duplicate_name_shows_error(self):
        self.fill("vacaciones")
        self.presenter.on_add()
        self.assertIn("Ya existe", self.view.error)
        self.assertEqual(len(self.view.names), 2)

    # --- edición ---
    def test_select_enters_edit_mode_and_loads_form(self):
        event = self.select("ABL")
        self.assertTrue(self.presenter.editing)
        self.assertEqual(self.view.mode, "ABL")
        self.assertEqual(self.view.selected_id, event.id)
        self.assertEqual(self.view.form, FormData("ABL", RecurrenceKind.EVERY_N_MONTHS, 2, date(2026, 12, 2), ()))

    def test_add_is_ignored_while_editing_so_nothing_gets_duplicated(self):  # regresión del bug reportado
        self.select("Vacaciones")
        self.presenter.on_add()
        self.assertEqual(self.view.names.count("Vacaciones"), 1)
        self.assertEqual(len(self.repo.list_all()), 2)

    def test_save_updates_and_returns_to_initial_state(self):  # regresión del bug reportado
        self.select("Vacaciones")
        self.view.form = FormData("Vacaciones de verano", RecurrenceKind.ONCE, 30, date(2027, 1, 20), ())
        self.presenter.on_save()
        self.assertIn("Vacaciones de verano", self.view.names)
        self.assertNotIn("Vacaciones", self.view.names)
        self.assertFalse(self.presenter.editing)
        self.assertEqual((self.view.form, self.view.mode, self.view.selected_id), (FormData(), None, None))

    def test_save_with_invalid_data_stays_in_edit_mode(self):
        self.select("Vacaciones")
        self.view.form = FormData("", RecurrenceKind.ONCE, 30, date(2027, 1, 20), ())
        self.presenter.on_save()
        self.assertTrue(self.presenter.editing)
        self.assertEqual(self.view.mode, "Vacaciones")
        self.assertEqual(self.view.error, "El nombre es obligatorio.")

    def test_save_without_selection_does_nothing(self):
        self.fill("Intruso")
        self.presenter.on_save()
        self.assertEqual(len(self.view.names), 2)

    def test_second_click_on_same_chip_discards(self):
        event = self.select("ABL")
        self.presenter.on_select(event.id)
        self.assertFalse(self.presenter.editing)
        self.assertEqual(self.view.form, FormData())

    def test_discard_resets(self):
        self.select("ABL")
        self.presenter.on_discard()
        self.assertEqual((self.presenter.editing, self.view.mode, self.view.form), (False, None, FormData()))

    # --- baja ---
    def test_delete_confirmed(self):
        self.select("ABL")
        self.presenter.on_delete()
        self.assertEqual(self.view.names, ["Vacaciones"])
        self.assertFalse(self.presenter.editing)

    def test_delete_cancelled_keeps_everything(self):
        self.select("ABL")
        self.view.confirm = False
        self.presenter.on_delete()
        self.assertEqual(len(self.view.names), 2)
        self.assertTrue(self.presenter.editing)

    # --- cambios externos ---
    def test_contador_borrado_desde_afuera_sale_de_edicion_con_aviso(self):
        event = self.select("ABL")
        self.repo.delete(event.id)  # p. ej. otra instancia
        self.view.form = FormData("ABL Dos", RecurrenceKind.ONCE, 30, date(2027, 1, 1), ())
        self.presenter.on_save()
        self.assertIn("ya no existe", self.view.error)
        self.assertFalse(self.presenter.editing)
        self.assertEqual(self.view.names, ["Vacaciones"])

    def test_refresh_picks_up_external_changes_without_touching_form(self):
        self.fill("En curso")
        self.service.create_event("Externo", OnceRule(date(2027, 3, 3)))
        self.presenter.refresh()
        self.assertIn("Externo", self.view.names)
        self.assertEqual(self.view.form.name, "En curso")

    # --- sincronización con cambios externos (CLI u otra ventana) ---
    def test_refresh_without_changes_does_not_redraw(self):
        before = self.view.renders
        self.presenter.refresh()
        self.presenter.refresh()
        self.assertEqual(self.view.renders, before)

    def test_refresh_shows_counters_added_and_removed_externally(self):  # regresión: baja hecha por la CLI
        self.service.create_event("Desde la CLI", OnceRule(date(2027, 3, 3)))
        self.presenter.refresh()
        self.assertIn("Desde la CLI", self.view.names)
        self.repo.delete(self.repo.find_by_name("ABL").id)
        self.presenter.refresh()
        self.assertEqual(self.view.names, ["Vacaciones", "Desde la CLI"])

    def test_refresh_when_the_counter_being_edited_is_deleted_externally(self):  # regresión
        event = self.select("ABL")
        self.repo.delete(event.id)
        self.presenter.refresh()
        self.assertFalse(self.presenter.editing)
        self.assertIsNone(self.view.mode)
        self.assertEqual(self.view.form, FormData())
        self.assertEqual(self.view.names, ["Vacaciones"])
        self.assertIn("«ABL» se eliminó desde otra parte", self.view.error)

    def test_refresh_keeps_the_edit_in_progress_when_other_counters_change(self):
        event = self.select("ABL")
        self.view.form = FormData("ABL editado", RecurrenceKind.ONCE, 30, date(2027, 1, 1), ())  # lo que se está tipeando
        self.service.create_event("Otro", OnceRule(date(2027, 3, 3)))
        self.presenter.refresh()
        self.assertTrue(self.presenter.editing)
        self.assertEqual(self.view.selected_id, event.id)
        self.assertEqual(self.view.form.name, "ABL editado")
        self.assertIn("Otro", self.view.names)

    def test_refresh_redraws_when_the_day_changes(self):
        before = self.view.renders
        self.clock.advance(1)
        self.presenter.refresh()
        self.assertEqual(self.view.renders, before + 1)
        self.assertEqual(next(c.days_left for c in self.view.countdowns if c.event.name == "ABL"), 10)

    def test_refresh_ignores_transient_storage_errors(self):
        def busy():
            raise StorageError("base ocupada")

        self.service.list_countdowns = busy
        self.presenter.refresh()  # no lanza ni deja un mensaje de error en pantalla
        self.assertEqual(self.view.error, "")

    # --- nombres: solo letras del alfabeto español ---
    def test_add_rejects_names_with_digits_or_symbols(self):
        for bad in ("Cumple2027", "Pago-tarjeta", "25/12/2026"):
            self.fill(bad)
            self.presenter.on_add()
            self.assertIn("alfabeto español", self.view.error, bad)
        self.assertEqual(len(self.view.names), 2)

    def test_rename_to_an_invalid_name_keeps_editing(self):
        event = self.select("ABL")
        self.view.form = FormData("ABL 2", RecurrenceKind.ONCE, 30, date(2027, 1, 1), ())
        self.presenter.on_save()
        self.assertTrue(self.presenter.editing)
        self.assertIn("«2»", self.view.error)
        self.assertEqual(self.repo.get(event.id).name, "ABL")


if __name__ == "__main__":
    unittest.main()
