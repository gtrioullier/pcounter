"""Paleta y estilos ttk."""
from __future__ import annotations

from tkinter import ttk

from pcounter.domain.status import RagStatus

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
FONT = "Segoe UI"

RAG_COLORS = {
    RagStatus.RED: "#DC2626",
    RagStatus.AMBER: "#F59E0B",
    RagStatus.GREEN: "#16A34A",
    RagStatus.NONE: "#9CA3AF",
}


def apply_style(root) -> None:
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure("Side.TFrame", background=SIDE_BG)
    s.configure("Side.TLabel", background=SIDE_BG, foreground=LIGHT, font=(FONT, 10))
    s.configure("Title.TLabel", background=SIDE_BG, foreground=LIGHT, font=(FONT, 16, "bold"))
    s.configure("Mode.TLabel", background=SIDE_BG, foreground=LIGHT, font=(FONT, 11, "bold"))
    s.configure("Err.TLabel", background=SIDE_BG, foreground=ERROR, font=(FONT, 9))

    # Controles de repetición: mismo color de acento que los botones
    for w in ("TEntry", "TCombobox", "TSpinbox"):
        s.configure(w, padding=6, fieldbackground="#FFFFFF", foreground=TEXT,
                    bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT)
        s.map(w, bordercolor=[("focus", LIGHT)], lightcolor=[("focus", LIGHT)], darkcolor=[("focus", LIGHT)])
    for w in ("TCombobox", "TSpinbox"):
        s.configure(w, background=ACCENT, arrowcolor="#FFFFFF", arrowsize=16)
        s.map(w, background=[("active", ACCENT_HOVER)])
    for w in ("TEntry", "TSpinbox"):
        s.map(w, fieldbackground=[("readonly", "#FFFFFF")], foreground=[("readonly", TEXT)])
    s.map("TCombobox", fieldbackground=[("readonly", "#FFFFFF")], foreground=[("readonly", TEXT)],
          selectbackground=[("readonly", "#FFFFFF")], selectforeground=[("readonly", TEXT)])
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

    s.configure("Vertical.TScrollbar", background=ACCENT, troughcolor=SIDE_BG, bordercolor=SIDE_BG,
                arrowcolor="#FFFFFF", lightcolor=ACCENT, darkcolor=ACCENT)
    s.map("Vertical.TScrollbar", background=[("active", ACCENT_HOVER)])

    # Todos los botones comparten estilo
    s.configure("TButton", background=ACCENT, foreground="#FFFFFF", font=(FONT, 10, "bold"),
                padding=8, borderwidth=0, focuscolor=ACCENT)
    s.map("TButton", background=[("disabled", ACCENT_OFF), ("active", ACCENT_HOVER)],
          foreground=[("disabled", SOFT)])
