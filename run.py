"""Запуск Dota Coach без параметров.

Можно запускать двойным кликом (``python run.py`` / ``pythonw run.py``).
Скрипт сам проверяет зависимости, при необходимости ставит их и передаёт
управление main.py.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
os.chdir(BASE)
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))


def _fatal(message: str) -> None:
    print(message)
    try:
        import tkinter
        from tkinter import messagebox

        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror("Dota Coach", message)
        root.destroy()
    except Exception:
        pass
    raise SystemExit(1)


def main() -> None:
    import deps

    if not deps.ensure():
        _fatal(
            "Не удалось установить зависимости.\n\n"
            "Проверь интернет и выполни в папке программы:\n"
            f"{sys.executable} -m pip install -r requirements.txt"
        )

    import runpy

    runpy.run_path(str(BASE / "main.py"), run_name="__main__")


if __name__ == "__main__":
    main()
