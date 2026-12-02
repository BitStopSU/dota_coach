"""Окно ИИ-анализа матча (хоткей F8), с remote- и локальным fallback."""

from __future__ import annotations

from PyQt5.QtCore import QThread, Qt, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import ai_provider
import gsi_server
import match_analyzer
import online_mode
import remote_client
import settings


def analyze_prompt(prompt, state):
    if not remote_client.is_remote_enabled():
        return ai_provider.ask(
            prompt,
            system=match_analyzer.SYSTEM_PROMPT,
            max_tokens=1200,
            temperature=0.6,
        )

    try:
        response = remote_client.llm_analyze(
            state,
            prompt=prompt,
            max_tokens=1200,
            temperature=0.6,
        )
        if not response.get("ok"):
            raise RuntimeError(response.get("error", "ошибка сервера"))
        return response.get("text", "")
    except Exception as remote_error:
        if (
            not remote_client.local_fallback_enabled()
            or not ai_provider.is_ready()
            or not online_mode.network_enabled()
        ):
            raise

        text = ai_provider.ask(
            prompt,
            system=match_analyzer.SYSTEM_PROMPT,
            max_tokens=1200,
            temperature=0.6,
        )
        return (
            "Локальный резервный анализ: сервер недоступен "
            f"({remote_error}).\n\n{text}"
        )


class _AnalyzeThread(QThread):
    done = pyqtSignal(str)

    def __init__(self, prompt, state, parent=None):
        super().__init__(parent)
        self.prompt = prompt
        self.state = state

    def run(self):
        try:
            text = analyze_prompt(self.prompt, self.state)
        except Exception as e:  # pragma: no cover - защита от падений
            text = f"Ошибка: {e}"
        self.done.emit(text or "Пустой ответ от ИИ")


class AnalysisWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Dota Coach — ИИ-анализ (F8)")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setGeometry(700, 150, 620, 520)
        self._thread = None

        self.setStyleSheet(
            """
            QWidget { background: #181818; color: #EEEEEE;
                      font-family: Consolas; font-size: 12px; }
            QPushButton { background: #3498db; color: white;
                          border-radius: 4px; padding: 6px 14px;
                          font-weight: bold; }
            QPushButton:hover { background: #5dade2; }
            QPushButton:disabled { background: #555; }
            QTextEdit { background: #101010; border: 1px solid #444;
                        border-radius: 6px; padding: 8px; }
            """
        )

        root = QVBoxLayout(self)
        root.setSpacing(8)

        self.status = QLabel("")
        self.status.setStyleSheet("color: #FFD700;")
        root.addWidget(self.status)

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setFont(QFont("Consolas", 11))
        root.addWidget(self.output, 1)

        self.ed_question = QLineEdit()
        self.ed_question.setPlaceholderText(
            "Спроси что-то по матчу: «что купить следующим?», «кто угрожает?» …"
        )
        root.addWidget(self.ed_question)

        buttons = QHBoxLayout()
        self.btn_run = QPushButton("Анализировать")
        self.btn_run.clicked.connect(self.analyze)
        buttons.addWidget(self.btn_run)

        self.btn_close = QPushButton("Закрыть")
        self.btn_close.clicked.connect(self.hide)
        buttons.addWidget(self.btn_close)
        root.addLayout(buttons)

        self._refresh_hint()

    def _refresh_hint(self):
        server_cfg = settings.get("server") or {}
        remote_on = remote_client.is_remote_enabled()

        if remote_on and not server_cfg.get("token"):
            can_fallback = (
                remote_client.local_fallback_enabled()
                and ai_provider.is_ready()
                and online_mode.network_enabled()
            )
            if can_fallback:
                self.status.setText(
                    "Токен сервера пуст; F8 использует локальный резервный анализ."
                )
                self.btn_run.setEnabled(bool(gsi_server.get_state(max_age=15)))
            else:
                self.status.setText(
                    "Сервер анализа задан, но токен пуст. Открой Del → «Сервер анализа»."
                )
                self.btn_run.setEnabled(False)
        elif remote_on:
            if not gsi_server.get_state(max_age=15):
                self.status.setText("Нет данных от Dota 2 — запусти матч.")
                self.btn_run.setEnabled(False)
            else:
                self.status.setText("Готово к анализу через Raspberry Pi.")
                self.btn_run.setEnabled(True)
        elif online_mode.is_offline():
            self.status.setText(
                "Офлайн-режим: ИИ-анализ недоступен. Отключи офлайн в меню (Del)."
            )
            self.btn_run.setEnabled(False)
        elif not ai_provider.is_ready():
            self.status.setText(
                "ИИ не настроен: Del → блок «ИИ-анализ» → вставь ключ DeepSeek "
                "или включи сервер анализа. Остальные подсказки работают без ключа."
            )
            self.btn_run.setEnabled(False)
        elif not gsi_server.get_state(max_age=15):
            self.status.setText("Нет данных от Dota 2 — запусти матч.")
            self.btn_run.setEnabled(False)
        else:
            self.status.setText("Готово к анализу.")
            self.btn_run.setEnabled(True)

    def showEvent(self, event):
        self._refresh_hint()
        super().showEvent(event)

    def analyze(self):
        state = gsi_server.get_state(max_age=15)
        prompt = match_analyzer.build_prompt(state)
        question = self.ed_question.text().strip()
        if question:
            prompt = (prompt + "\n\n" if prompt else "") + f"Вопрос игрока: {question}"
        if not prompt:
            self._refresh_hint()
            return

        self.btn_run.setEnabled(False)
        self.status.setText("ИИ думает…")
        self.output.setPlainText("")

        self._thread = _AnalyzeThread(prompt, state, self)
        self._thread.done.connect(self._on_done)
        self._thread.start()

    def _on_done(self, text):
        self.output.setPlainText(text)
        if text.startswith("Локальный резервный анализ:"):
            self.status.setText("Готово — локальный резервный анализ.")
        else:
            self.status.setText("Готово.")
        self.btn_run.setEnabled(True)
