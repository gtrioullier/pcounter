"""Vista principal (tkinter). Es pasiva: no contiene reglas, delega en el Presenter."""
from __future__ import annotations

import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk
from typing import Sequence

from pcounter.application.countdown import Countdown
from pcounter.application.service import EventService
from pcounter.bootstrap import build_container
from pcounter.domain.errors import PCounterError
from pcounter.domain.recurrence import RecurrenceKind
from pcounter.presentation.formatting import (
    EMPTY_HINT, EMPTY_STEPS, EMPTY_TITLE, KIND_LABELS, LABEL_TO_KIND, database_label, shorten,
)
from pcounter.presentation.gui.presenter import FormData, Presenter
from pcounter.presentation.gui.theme import FONT, LIGHT, MAIN_BG, SIDE_BG, SOFT, ACCENT, apply_style
from pcounter.presentation.gui.widgets import Chip, DatePicker

REFRESH_MS = 1_000  # sincroniza con la base cada segundo: refleja al instante lo hecho desde la CLI y el cambio de día
                    # (el presenter solo redibuja si hubo cambios, así que una lectura por segundo es barata)


class MainWindow(tk.Tk):
    def __init__(self, service: EventService, title: str = "pcounter", db_label: str | None = None) -> None:
        super().__init__()
        self.title(title)
        self._db_text = db_label  # solo un texto para mostrar: la vista no conoce la infraestructura
        self.geometry("1060x720")
        self.minsize(880, 660)
        self.configure(bg=MAIN_BG)
        apply_style(self)

        self._chips: list[Chip] = []
        self._spec_dates: list[date] = []
        self.presenter = Presenter(self, service)

        self._build_sidebar()
        self._build_main()
        self.presenter.start()
        self._tick_id = self.after(REFRESH_MS, self._tick)

    def _tick(self) -> None:
        self.presenter.refresh()
        self._tick_id = self.after(REFRESH_MS, self._tick)

    def destroy(self) -> None:
        # Cancelar el temporizador pendiente: si no, dispara después de destruida la ventana ("invalid command name").
        tick_id = getattr(self, "_tick_id", None)
        if tick_id is not None:
            try:
                self.after_cancel(tick_id)
            except tk.TclError:
                pass
        super().destroy()

    # ===================== implementación de View =====================
    def read_form(self) -> FormData:
        try:
            interval = int(self._interval_var.get())
        except ValueError:
            interval = 0  # el dominio lo rechaza con un mensaje claro
        return FormData(
            name=self._name_var.get(),
            kind=LABEL_TO_KIND[self._kind_var.get()],
            interval=interval,
            start=self._date_picker.get(),
            dates=tuple(self._spec_dates),
        )

    def fill_form(self, data: FormData) -> None:
        self._name_var.set(data.name)
        self._kind_var.set(KIND_LABELS[data.kind])
        self._interval_var.set(str(data.interval))
        self._date_picker.set(data.start)
        self._spec_picker.set(None)
        self._spec_dates = sorted(data.dates)
        self._refresh_spec()
        self._on_kind_change()

    def clear_form(self) -> None:
        self.fill_form(FormData())

    def show_countdowns(self, items: Sequence[Countdown], selected_id: int | None) -> None:
        for chip in self._grid_frame.winfo_children():
            chip.destroy()
        self._chips = [Chip(self._grid_frame, c, lambda event_id: self.presenter.on_select(event_id)) for c in items]
        self.highlight(selected_id)
        n = len(self._chips)
        if n:
            self._empty.place_forget()
            self._count_label.config(text=f"{n} evento{'s' if n != 1 else ''}")
        else:  # primer uso: en lugar de un panel vacío, se explica cómo empezar
            self._empty.place(relx=0.5, rely=0.32, anchor="center")
            self._empty.lift()
            self._count_label.config(text="")
        self._reflow()

    def highlight(self, selected_id: int | None) -> None:
        for chip in self._chips:
            chip.set_selected(chip.event_id == selected_id)

    def show_mode(self, editing_name: str | None) -> None:
        editing = editing_name is not None
        self._mode_var.set(f"Editando: {editing_name}" if editing else "Nuevo contador")
        self._btn_add.state(["disabled"] if editing else ["!disabled"])
        self._btn_save.state(["!disabled"] if editing else ["disabled"])
        self._btn_delete.state(["!disabled"] if editing else ["disabled"])

    def show_error(self, message: str) -> None:
        self._err_var.set(message)

    def confirm_delete(self, name: str) -> bool:
        return messagebox.askyesno("Eliminar contador", f"¿Eliminar «{name}»?", parent=self)

    # ===================== panel ABM =====================
    def _build_sidebar(self) -> None:
        side = ttk.Frame(self, style="Side.TFrame", width=340)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        pad = ttk.Frame(side, style="Side.TFrame")
        pad.pack(fill="both", expand=True, padx=20, pady=20)

        # Botones y mensaje de error primero, para que nunca queden cortados
        btns = ttk.Frame(pad, style="Side.TFrame")
        btns.pack(side="bottom", fill="x")
        btns.columnconfigure((0, 1), weight=1, uniform="b")
        self._btn_add = ttk.Button(btns, text="Agregar", command=lambda: self.presenter.on_add())
        self._btn_save = ttk.Button(btns, text="Guardar", command=lambda: self.presenter.on_save())
        self._btn_delete = ttk.Button(btns, text="Eliminar", command=lambda: self.presenter.on_delete())
        self._btn_discard = ttk.Button(btns, text="Descartar", command=lambda: self.presenter.on_discard())
        self._btn_add.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 8))
        self._btn_save.grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=(0, 8))
        self._btn_delete.grid(row=1, column=0, sticky="ew", padx=(0, 4))
        self._btn_discard.grid(row=1, column=1, sticky="ew", padx=(4, 0))

        self._err_var = tk.StringVar()
        ttk.Label(pad, textvariable=self._err_var, style="Err.TLabel", wraplength=290,
                  justify="left").pack(side="bottom", fill="x", pady=(0, 8))

        ttk.Label(pad, text="pcounter", style="Title.TLabel").pack(anchor="w")
        self._mode_var = tk.StringVar()
        ttk.Label(pad, textvariable=self._mode_var, style="Mode.TLabel", wraplength=290).pack(anchor="w", pady=(2, 14))

        ttk.Label(pad, text="Nombre del evento (solo letras)", style="Side.TLabel").pack(anchor="w")
        self._name_var = tk.StringVar()
        ttk.Entry(pad, textvariable=self._name_var).pack(fill="x", pady=(2, 12))

        ttk.Label(pad, text="Repetición", style="Side.TLabel").pack(anchor="w")
        self._kind_var = tk.StringVar(value=KIND_LABELS[RecurrenceKind.ONCE])
        combo = ttk.Combobox(pad, textvariable=self._kind_var, values=list(KIND_LABELS.values()), state="readonly")
        combo.pack(fill="x", pady=(2, 12))
        combo.bind("<<ComboboxSelected>>", lambda _e: self._on_kind_change())

        self._dynamic = ttk.Frame(pad, style="Side.TFrame")
        self._dynamic.pack(fill="x")
        self._build_dynamic()
        self._on_kind_change()

    def _build_dynamic(self) -> None:
        # Fecha (única o inicial)
        self._f_date = ttk.Frame(self._dynamic, style="Side.TFrame")
        self._date_label = ttk.Label(self._f_date, text="Fecha", style="Side.TLabel")
        self._date_label.pack(anchor="w")
        self._date_picker = DatePicker(self._f_date)
        self._date_picker.pack(fill="x", pady=(2, 12))

        # Intervalo (solo flechas: nada se escribe a mano salvo el nombre)
        self._f_interval = ttk.Frame(self._dynamic, style="Side.TFrame")
        ttk.Label(self._f_interval, text="Repetir cada", style="Side.TLabel").pack(anchor="w")
        row = ttk.Frame(self._f_interval, style="Side.TFrame")
        row.pack(fill="x", pady=(2, 12))
        self._interval_var = tk.StringVar(value="30")
        ttk.Spinbox(row, from_=1, to=3650, textvariable=self._interval_var, width=8,
                    state="readonly").pack(side="left")
        self._unit_label = ttk.Label(row, text="días", style="Side.TLabel")
        self._unit_label.pack(side="left", padx=8)

        # Fechas específicas
        self._f_spec = ttk.Frame(self._dynamic, style="Side.TFrame")
        ttk.Label(self._f_spec, text="Fechas", style="Side.TLabel").pack(anchor="w")
        srow = ttk.Frame(self._f_spec, style="Side.TFrame")
        srow.pack(fill="x", pady=(2, 6))
        self._spec_picker = DatePicker(srow)
        self._spec_picker.pack(side="left", fill="x", expand=True)
        ttk.Button(srow, text="+", width=3, command=self._spec_add).pack(side="left", padx=(6, 0))
        self._spec_list = tk.Listbox(self._f_spec, height=4, relief="flat", bd=0, font=(FONT, 10),
                                     highlightthickness=2, highlightbackground=ACCENT, highlightcolor=LIGHT,
                                     selectbackground=ACCENT, selectforeground="#FFFFFF", exportselection=False)
        self._spec_list.pack(fill="x")
        ttk.Button(self._f_spec, text="Quitar seleccionada", command=self._spec_remove).pack(fill="x", pady=(6, 0))

    def _on_kind_change(self) -> None:
        for frame in (self._f_date, self._f_interval, self._f_spec):
            frame.pack_forget()
        kind = LABEL_TO_KIND[self._kind_var.get()]
        if kind is RecurrenceKind.ONCE:
            self._date_label.config(text="Fecha")
            self._f_date.pack(fill="x")
        elif kind in (RecurrenceKind.EVERY_N_DAYS, RecurrenceKind.EVERY_N_MONTHS):
            self._unit_label.config(text="días" if kind is RecurrenceKind.EVERY_N_DAYS else "meses")
            self._date_label.config(text="Fecha inicial")
            self._f_interval.pack(fill="x")
            self._f_date.pack(fill="x")
        else:
            self._f_spec.pack(fill="x")

    # --- fechas específicas: estado local del formulario (no es lógica de negocio) ---
    def _spec_add(self) -> None:
        d = self._spec_picker.get()
        if d is None:
            self.show_error("Elegí una fecha en el calendario y luego apretá «+».")
            return
        self.show_error("")
        if d not in self._spec_dates:
            self._spec_dates = sorted(self._spec_dates + [d])
            self._refresh_spec()
        self._spec_picker.set(None)

    def _spec_remove(self) -> None:
        selection = self._spec_list.curselection()
        if selection:
            del self._spec_dates[selection[0]]
            self._refresh_spec()

    def _refresh_spec(self) -> None:
        from pcounter.presentation.formatting import format_date

        self._spec_list.delete(0, "end")
        for d in self._spec_dates:
            self._spec_list.insert("end", format_date(d))

    # ===================== panel de chips =====================
    def _build_main(self) -> None:
        main = tk.Frame(self, bg=MAIN_BG)
        main.pack(side="left", fill="both", expand=True)

        header = tk.Frame(main, bg=MAIN_BG)
        header.pack(fill="x", padx=24, pady=(20, 8))
        tk.Label(header, text="Mis contadores", bg=MAIN_BG, fg=LIGHT, font=(FONT, 16, "bold")).pack(side="left")
        self._db_label: tk.Label | None = None
        if self._db_text:  # secundario: mismo tamaño pero más tenue y sin negrita
            self._db_label = tk.Label(header, text=f"- {shorten(self._db_text)}", bg=MAIN_BG, fg=SOFT,
                                      font=(FONT, 16))
            self._db_label.pack(side="left", padx=(8, 0))
        self._count_label = tk.Label(header, bg=MAIN_BG, fg=SOFT, font=(FONT, 10))
        self._count_label.pack(side="left", padx=12, pady=(5, 0))

        wrap = tk.Frame(main, bg=MAIN_BG)
        wrap.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self._canvas = tk.Canvas(wrap, bg=MAIN_BG, highlightthickness=0)
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)

        self._grid_frame = tk.Frame(self._canvas, bg=MAIN_BG)
        self._canvas.create_window((0, 0), window=self._grid_frame, anchor="nw")
        self._grid_frame.bind("<Configure>", lambda _e: self._canvas.configure(scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>", lambda _e: self._reflow())
        self._canvas.bind_all("<MouseWheel>", lambda e: self._canvas.yview_scroll(-1 * (e.delta // 120 or 1), "units"))
        self._canvas.bind_all("<Button-4>", lambda _e: self._canvas.yview_scroll(-1, "units"))
        self._canvas.bind_all("<Button-5>", lambda _e: self._canvas.yview_scroll(1, "units"))

        # Estado vacío: se superpone al área de chips cuando no hay ningún contador
        self._empty = tk.Frame(wrap, bg=MAIN_BG)
        tk.Label(self._empty, text=EMPTY_TITLE, bg=MAIN_BG, fg=LIGHT, font=(FONT, 20, "bold")).pack()
        tk.Label(self._empty, text=EMPTY_HINT, bg=MAIN_BG, fg=SOFT, font=(FONT, 12)).pack(pady=(8, 14))
        tk.Label(self._empty, text="\n".join(EMPTY_STEPS), bg=MAIN_BG, fg=LIGHT, justify="left",
                 font=(FONT, 11)).pack()

    def _reflow(self) -> None:
        gap = 14
        cols = max(1, (self._canvas.winfo_width() + gap) // (Chip.W + gap))
        for i, chip in enumerate(self._chips):
            chip.grid(row=i // cols, column=i % cols, padx=(0, gap), pady=(0, gap))


def run(service: EventService, title: str = "pcounter", db_label: str | None = None) -> None:
    MainWindow(service, title, db_label).mainloop()


def main() -> int:
    """Punto de entrada gráfico (pcounter-gui): sin consola en Windows."""
    try:
        container = build_container()
    except PCounterError as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("pcounter", str(exc))
        root.destroy()
        return 3
    run(container.service, db_label=database_label(container.database.name, container.is_default_database))
    return 0
