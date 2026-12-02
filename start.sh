#!/usr/bin/env bash
# Запуск Dota Coach на Linux/macOS двойным кликом или из терминала.
set -e
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"

if [ ! -x ".venv/bin/python" ]; then
    echo "Первый запуск: создаю окружение..."
    "$PYTHON" -m venv .venv
fi

if ! .venv/bin/python -c "import flask, requests, PyQt5, pyttsx3, openai" >/dev/null 2>&1; then
    echo "Устанавливаю зависимости..."
    .venv/bin/python -m pip install --upgrade pip >/dev/null 2>&1 || true
    .venv/bin/python -m pip install -r requirements.txt
fi

exec .venv/bin/python run.py
