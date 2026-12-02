"""Проверка зависимостей и их автоматическая установка.

Используется лаунчерами (``start.bat`` / ``start.sh``) и ``run.py``:
если чего-то не хватает, программа сама вызывает pip — пользователю не
нужно ничего вводить вручную.
"""

from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

#: Имя пакета на PyPI → модуль для импорта.
REQUIRED = {
    "flask": "flask",
    "requests": "requests",
    "PyQt5": "PyQt5",
    "pyttsx3": "pyttsx3",
    "openai": "openai",
}

#: keyboard требует прав администратора на Linux/macOS, поэтому не критичен.
OPTIONAL = {"keyboard": "keyboard"}


def app_dir() -> Path:
    return Path(__file__).resolve().parent


def missing(packages=None):
    packages = REQUIRED if packages is None else packages
    result = []
    for package, module in packages.items():
        try:
            importlib.import_module(module)
        except Exception:
            result.append(package)
    return result


def install(packages=None):
    packages = missing() if packages is None else packages
    if not packages:
        return True

    req = app_dir() / "requirements.txt"
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    if req.exists() and set(packages) >= set(REQUIRED):
        cmd += ["-r", str(req)]
    else:
        cmd += packages

    print("[deps] устанавливаю:", " ".join(packages))
    try:
        subprocess.check_call(cmd)
    except Exception as e:
        print(f"[deps] не удалось установить зависимости: {e}")
        return False
    return not missing()


def ensure(allow_install=True):
    absent = missing()
    if not absent:
        return True
    print("[deps] отсутствуют:", ", ".join(absent))
    if not allow_install:
        return False
    installed = install(absent)
    if installed:
        print("[deps] всё установлено")
    return installed


if __name__ == "__main__":
    ok = ensure()
    print("OK" if ok else "НЕ УДАЛОСЬ")
    raise SystemExit(0 if ok else 1)
