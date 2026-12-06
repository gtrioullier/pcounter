"""Ubicación de los datos según el sistema operativo (Linux, Windows, macOS)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Mapping


def data_dir(
    environ: Mapping[str, str] | None = None,
    platform: str | None = None,
    home: Path | None = None,
) -> Path:
    env = os.environ if environ is None else environ
    plat = sys.platform if platform is None else platform
    override = env.get("PCOUNTER_HOME")
    if override:
        return Path(override).expanduser()
    home = Path(home) if home else Path.home()
    if plat.startswith("win"):
        base = Path(env.get("APPDATA") or home / "AppData" / "Roaming")
    elif plat == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = Path(env.get("XDG_DATA_HOME") or home / ".local" / "share")
    return base / "pcounter"


def default_db_path(**kwargs) -> Path:
    return data_dir(**kwargs) / "pcounter.db"
