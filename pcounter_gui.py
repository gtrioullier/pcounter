#!/usr/bin/env python3
"""pcounter - interfaz (paso 2).

Solo librería estándar (tkinter). Izquierda: panel ABM. Derecha: chips RAG.
Los datos viven en memoria; la persistencia y el comando `pcounter <contador>`
vienen en un paso posterior.
"""
import calendar
import tkinter as tk
from datetime import date, timedelta
from tkinter import messagebox, ttk

# ---------- Paleta ----------
MAIN_BG = "#4A7AB5"      # azul medio (área de chips)
SIDE_BG = "#3A68A0"      # azul medio, un poco más profundo (panel ABM)
ACCENT = "#1B365D"       # azul marino: botones y controles de repetición
ACCENT_HOVER = "#2A4D82"
ACCENT_OFF = "#7F9BBE"
CARD = "#FFFFFF"
TEXT = "#111827"
MUTED = "#6B7280"
LIGHT = "#FFFFFF"
SOFT = "#DCE6F2"
ERROR = "#FFD2D2"

RED, AMBER, GREEN, GREY = "#DC2626", "#F59E0B", "#16A34A", "#9CA3AF"

FONT = "Segoe UI"
DATE_FMT = "%d/%m/%Y"

KINDS = ["Fecha única", "Cada X días", "Cada X meses", "Fechas específicas"]
MONTHS = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
          "Septiembre", "Octubre", "Noviembre", "Diciembre"]
WEEKDAYS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]


# ---------- Modelo mínimo (provisorio, solo para que la maqueta responda) ----------
def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def next_date(ev: dict, today: date):
    kind, n = ev["kind"], ev["interval"]
    if kind == "Fecha única":
        return ev["date"] if ev["date"] >= today else None
    if kind == "Cada X días":
        start = ev["date"]
        if start >= today:
            return start
        k = -(-(today - start).days // n)
        return start + timedelta(days=k * n)
    if kind == "Cada X meses":
        start, m = ev["date"], 0
        while m < 1200:
            d = add_months(start, m * n)
            if d >= today:
                return d
            m += 1
        return None
    future = [d for d in ev["dates"] if d >= today]
    return min(future) if future else None


def rule_text(ev: dict) -> str:
    kind, n = ev["kind"], ev["interval"]
    if kind == "Cada X días":
        return f"Cada {n} días" if n != 1 else "Cada día"
    if kind == "Cada X meses":
        return f"Cada {n} meses" if n != 1 else "Cada mes"
    if kind == "Fechas específicas":
        k = len(ev["dates"])
        return f"{k} fecha{'s' if k != 1 else ''} específica{'s' if k != 1 else ''}"
    return "Fecha única"


def rag_color(days) -> str:
    if days is None:
        return GREY
    if days <= 7:
        return RED
    if days <= 30:
        return AMBER
    return GREEN


def sample_events():
    t = date.today()
    d = timedelta
    return [
        dict(name="Cumpleaños de Sofi", kind="Cada X meses", interval=12, date=t + d(days=3), dates=[]),
        dict(name="Vencimiento ABL", kind="Cada X meses", interval=2, date=t + d(days=12), dates=[]),
        dict(name="Feriados puente", kind="Fechas específicas", interval=1, date=None,
             dates=[t + d(days=18), t + d(days=40), t + d(days=75)]),
        dict(name="Pago de tarjeta", kind="Cada X meses", interval=1, date=t + d(days=25), dates=[]),
        dict(name="Vacaciones", kind="Fecha única", interval=1, date=t + d(days=47), dates=[]),
        dict(name="Service del auto", kind="Cada X días", interval=180, date=t + d(days=90), dates=[]),
    ]


# ---------- Chip ----------
class Chip(tk.Frame):
    W, H = 210, 152

    def __init__(self, master, ev, days, nxt, on_click):
        super().__init__(master, bg=CARD, width=self.W, height=self.H,
                         highlightthickness=1, highlightbackground=SOFT)
        self.pack_propagate(False)
        self.ev = ev
        color = rag_color(days)

        tk.Frame(self, bg=color, width=7).pack(side="left", fill="y")
        body = tk.Frame(self, bg=CARD)
        body.pack(side="left", fill="both", expand=True, padx=12, pady=10)

        tk.Label(body, text=ev["name"], bg=CARD, fg=TEXT, anchor="w",
                 font=(FONT, 11, "bold")).pack(fill="x")
        row = tk.Frame(body, bg=CARD)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="—" if days is None else str(days), bg=CARD, fg=color,
                 font=(FONT, 30, "bold")).pack(side="left")
        if days is not None:
            tk.Label(row, text="día" if days == 1 else "días", bg=CARD, fg=MUTED,
                     font=(FONT, 10)).pack(side="left", padx=(6, 0), pady=(14, 0))
        tk.Label(body, text="Sin próximas fechas" if nxt is None else f"Próxima: {nxt.strftime(DATE_FMT)}",
                 bg=CARD, fg=MUTED, anchor="w", font=(FONT, 9)).pack(fill="x")
        tk.Label(body, text=rule_text(ev), bg=CARD, fg=MUTED, anchor="w",
                 font=(FONT, 9)).pack(fill="x")

        self._bind_click(self, lambda _e: on_click(self))

    def _bind_click(self, w, cb):
        w.bind("<Button-1>", cb)
        for c in w.winfo_children():
            self._bind_click(c, cb)

    def set_selected(self, on: bool):
        self.config(highlightbackground=ACCENT if on else SOFT,
                    highlightthickness=3 if on else 1)


# ---------- Selector de fecha (calendario desplegable) ----------
class DatePicker(ttk.Frame):
    """Campo de solo lectura que abre un calendario. get() -> date | None."""

    def __init__(self, master, placeholder="Elegir fecha…"):
        super().__init__(master, style="Side.TFrame")
        self.value: date | None = None
        self.placeholder = placeholder
        self.popup: tk.Toplevel | None = None
        self.text = tk.StringVar(value=placeholder)

        self.entry = ttk.Entry(self, textvariable=self.text, state="readonly", cursor="hand2")
        self.entry.pack(side="left", fill="x", expand=True)
        self.btn = ttk.Button(self, text="▾", width=3, command=self.toggle)
        self.btn.pack(side="left", padx=(6, 0))
        self.entry.bind("<Button-1>", lambda _e: self.toggle())
        self.bind("<Destroy>", lambda _e: self.close())

    # --- valor ---
    def get(self):
        return self.value

    def set(self, d):
        self.value = d
        self.text.set(d.strftime(DATE_FMT) if d else self.placeholder)

    # --- popup ---
    def toggle(self):
        self.close() if self.popup else self.open()

    def open(self):
        top = self.winfo_toplevel()
        self.view = self.value or date.today()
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
        self.title = tk.Label(head, bg=ACCENT, fg="#FFFFFF", font=(FONT, 10, "bold"))
        self.title.pack(side="left", expand=True, fill="x")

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

    def _nav(self, parent, txt, delta):
        return tk.Button(parent, text=txt, relief="flat", bd=0, bg=ACCENT, fg="#FFFFFF",
                         activebackground=ACCENT_HOVER, activeforeground="#FFFFFF",
                         font=(FONT, 11, "bold"), width=2, cursor="hand2",
                         command=lambda: self._shift(delta))

    def _shift(self, months):
        self.view = add_months(self.view.replace(day=1), months)
        self._draw()

    def _draw(self):
        for w in self.grid_area.winfo_children():
            w.destroy()
        self.title.config(text=f"{MONTHS[self.view.month - 1]} {self.view.year}")
        for c, name in enumerate(WEEKDAYS):
            tk.Label(self.grid_area, text=name, bg=CARD, fg=MUTED, width=4,
                     font=(FONT, 9, "bold")).grid(row=0, column=c)
        today = date.today()
        weeks = calendar.monthcalendar(self.view.year, self.view.month)
        for r in range(6):                                  # siempre 6 filas: altura estable
            for c in range(7):
                day = weeks[r][c] if r < len(weeks) else 0
                if not day:
                    tk.Label(self.grid_area, text="", bg=CARD, width=4).grid(row=r + 1, column=c, pady=1)
                    continue
                d = date(self.view.year, self.view.month, day)
                sel, is_today = d == self.value, d == today
                lbl = tk.Label(self.grid_area, text=str(day), width=4, cursor="hand2",
                               bg=ACCENT if sel else CARD, fg="#FFFFFF" if sel else TEXT,
                               font=(FONT, 10, "bold" if is_today else "normal"),
                               highlightthickness=1,
                               highlightbackground=ACCENT if is_today else (ACCENT if sel else CARD))
                lbl.grid(row=r + 1, column=c, pady=1)
                lbl.bind("<Button-1>", lambda _e, d=d: self._pick(d))
                if not sel:
                    lbl.bind("<Enter>", lambda _e, w=lbl: w.config(bg=SOFT))
                    lbl.bind("<Leave>", lambda _e, w=lbl: w.config(bg=CARD))

    def _pick(self, d):
        self.set(d)
        self.close()

    def _on_root_click(self, event):
        if event.widget not in (self.entry, self.btn):
            self.close()

    def _on_focus_out(self, _event):
        if self.popup and self.popup.focus_displayof() is None:
            self.close()

    def close(self):
        pop, self.popup = self.popup, None
        if pop is not None:
            top = self.winfo_toplevel()
            for seq, tid in (("<Button-1>", getattr(self, "_tid_click", None)),
                             ("<Configure>", getattr(self, "_tid_conf", None))):
                if tid:
                    top.unbind(seq, tid)
            pop.destroy()


# ---------- Aplicación ----------
class PCounterApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("pcounter")
        self.geometry("1060x720")
        self.minsize(880, 660)
        self.configure(bg=MAIN_BG)
        self._setup_style()

        self.events: list[dict] = sample_events()
        self.selected_ev: dict | None = None
        self.chips: list[Chip] = []
        self.spec_dates: list[date] = []

        self._build_sidebar()
        self._build_main()
        self._render_chips()
        self._set_mode()

    # ----- estilo -----
    def _setup_style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("Side.TFrame", background=SIDE_BG)
        s.configure("Side.TLabel", background=SIDE_BG, foreground=LIGHT, font=(FONT, 10))
        s.configure("Hint.TLabel", background=SIDE_BG, foreground=SOFT, font=(FONT, 9))
        s.configure("Title.TLabel", background=SIDE_BG, foreground=LIGHT, font=(FONT, 16, "bold"))
        s.configure("Mode.TLabel", background=SIDE_BG, foreground=LIGHT, font=(FONT, 11, "bold"))
        s.configure("Err.TLabel", background=SIDE_BG, foreground=ERROR, font=(FONT, 9))

        # Controles de repetición: mismo color de acento que los botones
        for w in ("TEntry", "TCombobox", "TSpinbox"):
            s.configure(w, padding=6, fieldbackground="#FFFFFF", foreground=TEXT,
                        bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT)
            s.map(w, bordercolor=[("focus", LIGHT)], lightcolor=[("focus", LIGHT)],
                  darkcolor=[("focus", LIGHT)])
        for w in ("TCombobox", "TSpinbox"):
            s.configure(w, background=ACCENT, arrowcolor="#FFFFFF", arrowsize=16)
            s.map(w, background=[("active", ACCENT_HOVER)])
        for w in ("TEntry", "TSpinbox"):
            s.map(w, fieldbackground=[("readonly", "#FFFFFF")], foreground=[("readonly", TEXT)])
        s.map("TCombobox", fieldbackground=[("readonly", "#FFFFFF")],
              foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", "#FFFFFF")],
              selectforeground=[("readonly", TEXT)])
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

        s.configure("Vertical.TScrollbar", background=ACCENT, troughcolor=SIDE_BG, bordercolor=SIDE_BG,
                    arrowcolor="#FFFFFF", lightcolor=ACCENT, darkcolor=ACCENT)
        s.map("Vertical.TScrollbar", background=[("active", ACCENT_HOVER)])

        # Todos los botones comparten estilo
        s.configure("TButton", background=ACCENT, foreground="#FFFFFF", font=(FONT, 10, "bold"),
                    padding=8, borderwidth=0, focuscolor=ACCENT)
        s.map("TButton", background=[("disabled", ACCENT_OFF), ("active", ACCENT_HOVER)],
              foreground=[("disabled", SOFT)])

    # ----- panel ABM -----
    def _build_sidebar(self):
        side = ttk.Frame(self, style="Side.TFrame", width=340)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        pad = ttk.Frame(side, style="Side.TFrame")
        pad.pack(fill="both", expand=True, padx=20, pady=20)

        # Botones y mensaje de error: se empacan primero para que nunca queden cortados
        btns = ttk.Frame(pad, style="Side.TFrame")
        btns.pack(side="bottom", fill="x")
        btns.columnconfigure((0, 1), weight=1, uniform="b")
        self.btn_add = ttk.Button(btns, text="Agregar", command=self._on_add)
        self.btn_mod = ttk.Button(btns, text="Guardar", command=self._on_modify)
        self.btn_del = ttk.Button(btns, text="Eliminar", command=self._on_delete)
        self.btn_clear = ttk.Button(btns, text="Descartar", command=self._on_clear)
        self.btn_add.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 8))
        self.btn_mod.grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=(0, 8))
        self.btn_del.grid(row=1, column=0, sticky="ew", padx=(0, 4))
        self.btn_clear.grid(row=1, column=1, sticky="ew", padx=(4, 0))

        self.err_var = tk.StringVar()
        ttk.Label(pad, textvariable=self.err_var, style="Err.TLabel", wraplength=290,
                  justify="left").pack(side="bottom", fill="x", pady=(0, 8))

        ttk.Label(pad, text="pcounter", style="Title.TLabel").pack(anchor="w")
        self.mode_var = tk.StringVar()
        ttk.Label(pad, textvariable=self.mode_var, style="Mode.TLabel", wraplength=290)\
            .pack(anchor="w", pady=(2, 14))

        ttk.Label(pad, text="Nombre del evento", style="Side.TLabel").pack(anchor="w")
        self.name_var = tk.StringVar()
        ttk.Entry(pad, textvariable=self.name_var).pack(fill="x", pady=(2, 12))

        ttk.Label(pad, text="Repetición", style="Side.TLabel").pack(anchor="w")
        self.kind_var = tk.StringVar(value=KINDS[0])
        cb = ttk.Combobox(pad, textvariable=self.kind_var, values=KINDS, state="readonly")
        cb.pack(fill="x", pady=(2, 12))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._on_kind_change())

        self.dynamic = ttk.Frame(pad, style="Side.TFrame")
        self.dynamic.pack(fill="x")
        self._build_dynamic()
        self._on_kind_change()

    def _build_dynamic(self):
        # Fecha (única o inicial)
        self.f_date = ttk.Frame(self.dynamic, style="Side.TFrame")
        self.date_label = ttk.Label(self.f_date, text="Fecha", style="Side.TLabel")
        self.date_label.pack(anchor="w")
        self.date_picker = DatePicker(self.f_date)
        self.date_picker.pack(fill="x", pady=(2, 12))

        # Intervalo
        self.f_interval = ttk.Frame(self.dynamic, style="Side.TFrame")
        ttk.Label(self.f_interval, text="Repetir cada", style="Side.TLabel").pack(anchor="w")
        irow = ttk.Frame(self.f_interval, style="Side.TFrame")
        irow.pack(fill="x", pady=(2, 12))
        self.interval_var = tk.StringVar(value="30")
        ttk.Spinbox(irow, from_=1, to=3650, textvariable=self.interval_var, width=8,
                    state="readonly").pack(side="left")
        self.unit_label = ttk.Label(irow, text="días", style="Side.TLabel")
        self.unit_label.pack(side="left", padx=8)

        # Fechas específicas
        self.f_spec = ttk.Frame(self.dynamic, style="Side.TFrame")
        ttk.Label(self.f_spec, text="Fechas", style="Side.TLabel").pack(anchor="w")
        srow = ttk.Frame(self.f_spec, style="Side.TFrame")
        srow.pack(fill="x", pady=(2, 6))
        self.spec_picker = DatePicker(srow)
        self.spec_picker.pack(side="left", fill="x", expand=True)
        ttk.Button(srow, text="+", width=3, command=self._spec_add).pack(side="left", padx=(6, 0))
        self.spec_list = tk.Listbox(self.f_spec, height=4, relief="flat", bd=0, font=(FONT, 10),
                                    highlightthickness=2, highlightbackground=ACCENT,
                                    highlightcolor=LIGHT, selectbackground=ACCENT,
                                    selectforeground="#FFFFFF", exportselection=False)
        self.spec_list.pack(fill="x")
        ttk.Button(self.f_spec, text="Quitar seleccionada", command=self._spec_remove)\
            .pack(fill="x", pady=(6, 0))

    def _on_kind_change(self):
        for f in (self.f_date, self.f_interval, self.f_spec):
            f.pack_forget()
        kind = self.kind_var.get()
        if kind == "Fecha única":
            self.date_label.config(text="Fecha")
            self.f_date.pack(fill="x")
        elif kind in ("Cada X días", "Cada X meses"):
            self.unit_label.config(text="días" if "días" in kind else "meses")
            self.date_label.config(text="Fecha inicial")
            self.f_interval.pack(fill="x")
            self.f_date.pack(fill="x")
        else:
            self.f_spec.pack(fill="x")

    # ----- panel de chips -----
    def _build_main(self):
        main = tk.Frame(self, bg=MAIN_BG)
        main.pack(side="left", fill="both", expand=True)

        header = tk.Frame(main, bg=MAIN_BG)
        header.pack(fill="x", padx=24, pady=(20, 8))
        tk.Label(header, text="Mis contadores", bg=MAIN_BG, fg=LIGHT,
                 font=(FONT, 16, "bold")).pack(side="left")
        self.count_label = tk.Label(header, bg=MAIN_BG, fg=SOFT, font=(FONT, 10))
        self.count_label.pack(side="left", padx=12, pady=(5, 0))

        wrap = tk.Frame(main, bg=MAIN_BG)
        wrap.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self.canvas = tk.Canvas(wrap, bg=MAIN_BG, highlightthickness=0)
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.grid_frame = tk.Frame(self.canvas, bg=MAIN_BG)
        self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda _e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda _e: self._reflow())
        self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 * (e.delta // 120 or 1), "units"))
        self.canvas.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(1, "units"))

    def _render_chips(self):
        for c in self.grid_frame.winfo_children():
            c.destroy()
        today = date.today()
        rows = []
        for ev in self.events:
            nxt = next_date(ev, today)
            rows.append((ev, nxt, None if nxt is None else (nxt - today).days))
        rows.sort(key=lambda r: (r[2] is None, r[2] or 0))   # más próximos primero
        self.chips = [Chip(self.grid_frame, ev, days, nxt, self._on_chip_click)
                      for ev, nxt, days in rows]
        for chip in self.chips:
            chip.set_selected(chip.ev is self.selected_ev)
        n = len(self.chips)
        self.count_label.config(text=f"{n} evento{'s' if n != 1 else ''}")
        self._reflow()

    def _reflow(self):
        gap = 14
        cols = max(1, (self.canvas.winfo_width() + gap) // (Chip.W + gap))
        for i, chip in enumerate(self.chips):
            chip.grid(row=i // cols, column=i % cols, padx=(0, gap), pady=(0, gap))

    # ----- estado del formulario -----
    def _set_mode(self):
        editing = self.selected_ev is not None
        self.mode_var.set(f"Editando: {self.selected_ev['name']}" if editing else "Nuevo contador")
        self.btn_add.state(["disabled"] if editing else ["!disabled"])
        self.btn_mod.state(["!disabled"] if editing else ["disabled"])
        self.btn_del.state(["!disabled"] if editing else ["disabled"])

    def _load_form(self, ev):
        self.name_var.set(ev["name"])
        self.kind_var.set(ev["kind"])
        self.interval_var.set(str(ev["interval"]))
        self.date_picker.set(ev["date"])
        self.spec_dates = sorted(ev["dates"])
        self._refresh_spec()
        self._on_kind_change()

    def _clear_form(self):
        self.name_var.set("")
        self.kind_var.set(KINDS[0])
        self.interval_var.set("30")
        self.date_picker.set(None)
        self.spec_picker.set(None)
        self.spec_dates = []
        self._refresh_spec()
        self._on_kind_change()

    def _refresh_spec(self):
        self.spec_list.delete(0, "end")
        for d in self.spec_dates:
            self.spec_list.insert("end", d.strftime(DATE_FMT))

    # ----- fechas específicas -----
    def _spec_add(self):
        d = self.spec_picker.get()
        if d is None:
            return self.err_var.set("Elegí una fecha en el calendario y luego apretá «+».")
        self.err_var.set("")
        if d not in self.spec_dates:
            self.spec_dates = sorted(self.spec_dates + [d])
            self._refresh_spec()
        self.spec_picker.set(None)

    def _spec_remove(self):
        sel = self.spec_list.curselection()
        if sel:
            del self.spec_dates[sel[0]]
            self._refresh_spec()

    # ----- ABM -----
    def _read_form(self) -> dict:
        name = self.name_var.get().strip()
        if not name:
            raise ValueError("El nombre es obligatorio.")
        # El nombre será la clave para `pcounter <contador>`, por eso debe ser único.
        for other in self.events:
            if other is not self.selected_ev and other["name"].lower() == name.lower():
                raise ValueError(f"Ya existe un contador llamado «{other['name']}».")
        kind = self.kind_var.get()
        ev = dict(name=name, kind=kind, interval=1, date=None, dates=[])
        if kind == "Fechas específicas":
            if not self.spec_dates:
                raise ValueError("Agregá al menos una fecha.")
            ev["dates"] = list(self.spec_dates)
        else:
            ev["date"] = self.date_picker.get()
            if ev["date"] is None:
                raise ValueError("Elegí una fecha en el calendario.")
            if kind != "Fecha única":
                ev["interval"] = int(self.interval_var.get())
        return ev

    def _on_add(self):
        if self.selected_ev is not None:      # en edición solo se puede Guardar / Descartar
            return
        try:
            ev = self._read_form()
        except ValueError as e:
            return self.err_var.set(str(e))
        self.err_var.set("")
        self.events.append(ev)
        self.selected_ev = None
        self._clear_form()
        self._set_mode()
        self._render_chips()

    def _on_modify(self):
        if self.selected_ev is None:
            return
        try:
            ev = self._read_form()
        except ValueError as e:
            return self.err_var.set(str(e))
        self.err_var.set("")
        self.selected_ev.clear()
        self.selected_ev.update(ev)      # se actualiza el mismo objeto
        self.selected_ev = None          # y se vuelve al estado inicial
        self._clear_form()
        self._set_mode()
        self._render_chips()

    def _on_delete(self):
        if self.selected_ev is None:
            return
        if messagebox.askyesno("Eliminar contador",
                               f"¿Eliminar «{self.selected_ev['name']}»?", parent=self):
            self.events.remove(self.selected_ev)
            self.selected_ev = None
            self._clear_form()
            self.err_var.set("")
            self._set_mode()
            self._render_chips()

    def _on_clear(self):
        self.selected_ev = None
        self._clear_form()
        self.err_var.set("")
        self._set_mode()
        self._render_chips()

    def _on_chip_click(self, chip: Chip):
        if self.selected_ev is chip.ev:          # segundo clic: deselecciona
            return self._on_clear()
        self.selected_ev = chip.ev
        self.err_var.set("")
        self._load_form(chip.ev)
        self._set_mode()
        for c in self.chips:
            c.set_selected(c is chip)


if __name__ == "__main__":
    PCounterApp().mainloop()
