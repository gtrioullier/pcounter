"""Widgets reutilizables: selector de fecha con calendario y chip de cuenta regresiva."""
from __future__ import annotations

import calendar
import tkinter as tk
from datetime import date
from tkinter import ttk
from typing import Callable

from pcounter.application.countdown import Countdown
from pcounter.domain.recurrence import add_months
from pcounter.presentation.formatting import DATE_FMT, chip_days_parts, describe_rule, format_date
from pcounter.presentation.gui.theme import (
    ACCENT, ACCENT_HOVER, CARD, FONT, MUTED, RAG_COLORS, SOFT, TEXT,
)

MONTHS = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
          "Septiembre", "Octubre", "Noviembre", "Diciembre"]
WEEKDAYS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]


class DatePicker(ttk.Frame):
    """Campo de solo lectura que abre un calendario. get() -> date | None."""

    def __init__(self, master, placeholder: str = "Elegir fecha…") -> None:
        super().__init__(master, style="Side.TFrame")
        self.value: date | None = None
        self.placeholder = placeholder
        self.popup: tk.Toplevel | None = None
        self._text = tk.StringVar(value=placeholder)

        self.entry = ttk.Entry(self, textvariable=self._text, state="readonly", cursor="hand2")
        self.entry.pack(side="left", fill="x", expand=True)
        self.btn = ttk.Button(self, text="▾", width=3, command=self.toggle)
        self.btn.pack(side="left", padx=(6, 0))
        self.entry.bind("<Button-1>", lambda _e: self.toggle())
        self.bind("<Destroy>", lambda _e: self.close())

    # --- valor ---
    def get(self) -> date | None:
        return self.value

    def set(self, d: date | None) -> None:
        self.value = d
        self._text.set(format_date(d) if d else self.placeholder)

    # --- popup ---
    def toggle(self) -> None:
        self.close() if self.popup else self.open()

    def open(self) -> None:
        top = self.winfo_toplevel()
        self._month = (self.value or date.today()).replace(day=1)
        self.popup = pop = tk.Toplevel(self)
        pop.overrideredirect(True)
        pop.configure(bg=ACCENT)
        card = tk.Frame(pop, bg=CARD)
        card.pack(padx=2, pady=2)

        head = tk.Frame(card, bg=ACCENT)
        head.pack(fill="x")
        for txt, delta in (("«", -12), ("‹", -1)):
            self._nav(head, txt, delta).pack(side="left")
        for txt, delta in (("»", 12), ("›", 1)):
            self._nav(head, txt, delta).pack(side="right")
        self._title = tk.Label(head, bg=ACCENT, fg="#FFFFFF", font=(FONT, 10, "bold"))
        self._title.pack(side="left", expand=True, fill="x")

        self.grid_area = tk.Frame(card, bg=CARD)
        self.grid_area.pack(padx=8, pady=(6, 2))
        tk.Button(card, text="Hoy", relief="flat", bd=0, bg=CARD, fg=ACCENT, activebackground=SOFT,
                  font=(FONT, 9, "bold"), cursor="hand2",
                  command=lambda: self._pick(date.today())).pack(pady=(0, 6))
        self._draw()

        pop.update_idletasks()
        x, y = self.entry.winfo_rootx(), self.entry.winfo_rooty() + self.entry.winfo_height() + 2
        if y + pop.winfo_height() > pop.winfo_screenheight():
            y = self.entry.winfo_rooty() - pop.winfo_height() - 2
        pop.geometry(f"+{x}+{y}")
        pop.bind("<Escape>", lambda _e: self.close())
        pop.bind("<FocusOut>", self._on_focus_out)
        pop.focus_force()
        # Clic fuera del calendario (en la ventana principal) o mover la ventana: cerrar
        self._tid_click = top.bind("<Button-1>", self._on_root_click, add="+")
        self._tid_conf = top.bind("<Configure>", lambda e: self.close() if e.widget is top else None, add="+")

    def _nav(self, parent, txt: str, delta: int) -> tk.Button:
        return tk.Button(parent, text=txt, relief="flat", bd=0, bg=ACCENT, fg="#FFFFFF",
                         activebackground=ACCENT_HOVER, activeforeground="#FFFFFF",
                         font=(FONT, 11, "bold"), width=2, cursor="hand2",
                         command=lambda: self._shift(delta))

    def _shift(self, months: int) -> None:
        self._month = add_months(self._month, months)
        self._draw()

    def _draw(self) -> None:
        for w in self.grid_area.winfo_children():
            w.destroy()
        self._title.config(text=f"{MONTHS[self._month.month - 1]} {self._month.year}")
        for c, name in enumerate(WEEKDAYS):
            tk.Label(self.grid_area, text=name, bg=CARD, fg=MUTED, width=4,
                     font=(FONT, 9, "bold")).grid(row=0, column=c)
        today = date.today()
        weeks = calendar.monthcalendar(self._month.year, self._month.month)
        for r in range(6):  # siempre 6 filas: la altura del calendario no salta entre meses
            for c in range(7):
                day = weeks[r][c] if r < len(weeks) else 0
                if not day:
                    tk.Label(self.grid_area, text="", bg=CARD, width=4).grid(row=r + 1, column=c, pady=1)
                    continue
                d = date(self._month.year, self._month.month, day)
                selected, is_today = d == self.value, d == today
                lbl = tk.Label(self.grid_area, text=str(day), width=4, cursor="hand2",
                               bg=ACCENT if selected else CARD, fg="#FFFFFF" if selected else TEXT,
                               font=(FONT, 10, "bold" if is_today else "normal"), highlightthickness=1,
                               highlightbackground=ACCENT if (is_today or selected) else CARD)
                lbl.grid(row=r + 1, column=c, pady=1)
                lbl.bind("<Button-1>", lambda _e, d=d: self._pick(d))
                if not selected:
                    lbl.bind("<Enter>", lambda _e, w=lbl: w.config(bg=SOFT))
                    lbl.bind("<Leave>", lambda _e, w=lbl: w.config(bg=CARD))

    def _pick(self, d: date) -> None:
        self.set(d)
        self.close()

    def _on_root_click(self, event) -> None:
        if event.widget not in (self.entry, self.btn):
            self.close()

    def _on_focus_out(self, _event) -> None:
        if self.popup and self.popup.focus_displayof() is None:
            self.close()

    def close(self) -> None:
        pop, self.popup = self.popup, None
        if pop is not None:
            top = self.winfo_toplevel()
            for seq, tid in (("<Button-1>", getattr(self, "_tid_click", None)),
                             ("<Configure>", getattr(self, "_tid_conf", None))):
                if tid:
                    top.unbind(seq, tid)
            pop.destroy()


class Chip(tk.Frame):
    """Tarjeta con la cuenta regresiva de un contador, con acento de color RAG."""

    W, H = 210, 152

    def __init__(self, master, countdown: Countdown, on_click: Callable[[int], None]) -> None:
        super().__init__(master, bg=CARD, width=self.W, height=self.H,
                         highlightthickness=1, highlightbackground=SOFT)
        self.pack_propagate(False)
        self.event_id = countdown.event.id
        color = RAG_COLORS[countdown.rag]
        big, unit = chip_days_parts(countdown.days_left)

        tk.Frame(self, bg=color, width=7).pack(side="left", fill="y")
        body = tk.Frame(self, bg=CARD)
        body.pack(side="left", fill="both", expand=True, padx=12, pady=10)

        tk.Label(body, text=countdown.event.name, bg=CARD, fg=TEXT, anchor="w",
                 font=(FONT, 11, "bold")).pack(fill="x")
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text=big, bg=CARD, fg=color, font=(FONT, 30, "bold")).pack(side="left")
        if unit:
            tk.Label(row, text=unit, bg=CARD, fg=MUTED, font=(FONT, 10)).pack(side="left", padx=(6, 0), pady=(14, 0))
        nxt = "Sin próximas fechas" if countdown.next_date is None else f"Próxima: {format_date(countdown.next_date)}"
        tk.Label(body, text=nxt, bg=CARD, fg=MUTED, anchor="w", font=(FONT, 9)).pack(fill="x")
        tk.Label(body, text=describe_rule(countdown.event.rule), bg=CARD, fg=MUTED, anchor="w",
                 font=(FONT, 9)).pack(fill="x")

        self._bind_click(self, lambda _e: on_click(self.event_id))

    def _bind_click(self, widget, callback) -> None:
        widget.bind("<Button-1>", callback)
        for child in widget.winfo_children():
            self._bind_click(child, callback)

    def set_selected(self, on: bool) -> None:
        self.config(highlightbackground=ACCENT if on else SOFT, highlightthickness=3 if on else 1)
