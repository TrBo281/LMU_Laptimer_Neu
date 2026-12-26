"""Native folder chooser on the PC.

The bridge runs on the same PC as the dashboard. A small Tk process shows the
Windows folder dialog and prints the selected path. An empty result means the
user cancelled the dialog or no dialog could be opened.
"""

from __future__ import annotations

import subprocess
import sys

_SCRIPT = r"""
import sys
import tkinter as tk
from tkinter import filedialog

root = tk.Tk()
root.withdraw()
try:
    root.attributes("-topmost", True)
except tk.TclError:
    pass
root.update()
initial = sys.argv[1] if len(sys.argv) > 1 else ""
path = filedialog.askdirectory(
    parent=root,
    title="Ordner für Excel-Dateien wählen",
    initialdir=initial or None,
)
root.destroy()
if path:
    sys.stdout.write(path)
"""


def choose_folder(initial: str = "") -> str:
    """Open the folder dialog and return the chosen path, or '' on cancel."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        result = subprocess.run(
            [sys.executable, "-c", _SCRIPT, initial],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=600,
            creationflags=flags,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return (result.stdout or "").strip()


__all__ = ["choose_folder"]
