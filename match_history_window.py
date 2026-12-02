"""UI for local match history and OpenDota-enriched match analysis."""

from __future__ import annotations

from datetime import datetime

from PyQt5.QtCore import QThread, Qt, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import ai_provider
import draft_review
import gsi_server
import match_history
import weak_spot_coach
import online_mode
import settings


_REPLAY_SYSTEM_PROMPT = (
    "Ты тренер по Dota 2. Анализируй только предоставленные завершённые матчи, "
    "не выдумывай события, позиции или причины. Кратко назови сильные стороны, "
    "одну-две конкретные ошибки/улучшения и практический вывод на следующую игру."
)


class _SyncThread(QThread):
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, account_id, parent=None):
        super().__init__(parent)
        self.account_id = account_id

    def run(self):
        try:
            self.done.emit(match_history.sync_player_history(self.account_id))
        except Exception as error:
            self.failed.emit(str(error))


class _AnalyzeMatchThread(QThread):
    done = pyqtSignal(str, str)
    failed = pyqtSignal(str)

    def __init__(self, account_id, match_id, parent=None):
        super().__init__(parent)
        self.account_id = account_id
        self.match_id = match_id

    def run(self):
        try:
            record, meta = match_history.get_match_details(
                self.account_id, self.match_id
            )
            facts = match_history.format_match_facts(record, self.account_id)
            if not facts:
                self.done.emit(
                    self.match_id,
                    "Для матча пока недостаточно локальных или разобранных "
                    "OpenDota данных.",
                )
                return

            if ai_provider.is_ready() and online_mode.network_enabled():
                prompt = match_history.build_match_report(record, self.account_id)
                analysis = ai_provider.ask(
                    prompt,
                    system=_REPLAY_SYSTEM_PROMPT,
                    max_tokens=1200,
                    temperature=0.4,
                )
                if analysis.startswith("❌"):
                    analysis = (
                        f"ИИ-анализ недоступен: {analysis}\n\n"
                        f"Доступные факты:\n{facts}"
                    )
            else:
                analysis = (
                    "ИИ не настроен или включён офлайн-режим. "
                    "Ниже — доступные факты матча:\n\n"
                    f"{facts}"
                )

            if meta.get("error"):
                analysis += (
                    "\n\nOpenDota не обновил матч; показаны сохранённые "
                    f"локально данные ({meta['error']})."
                )
            elif meta.get("stale"):
                analysis += (
                    "\n\nOpenDota вернул кешированные данные; актуальное "
                    "обновление не подтверждено."
                )
            elif meta.get("offline"):
                analysis += (
                    "\n\nСеть отключена; использованы данные, сохранённые "
                    "локально ранее."
                )
            self.done.emit(self.match_id, analysis)
        except Exception as error:
            self.failed.emit(str(error))


class _DraftReviewThread(QThread):
    done = pyqtSignal(str, str)
    failed = pyqtSignal(str)

    def __init__(self, account_id, match_id, parent=None):
        super().__init__(parent)
        self.account_id = account_id
        self.match_id = match_id

    def run(self):
        try:
            report, meta = draft_review.load_match_draft_review(
                self.account_id, self.match_id
            )
            if meta.get("error"):
                report += (
                    "\n\nOpenDota не обновил подробности матча; "
                    "использованы доступные сохранённые данные."
                )
            elif meta.get("stale"):
                report += (
                    "\n\nПодробности матча взяты из кеша; актуальность "
                    "обновления не подтверждена."
                )
            elif meta.get("offline"):
                report += (
                    "\n\nСеть отключена; использованы доступные локальные "
                    "и кешированные данные."
                )
            self.done.emit(self.match_id, report)
        except Exception as error:
            self.failed.emit(str(error))


class MatchHistoryWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Dota Coach — история матчей и реплеев")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Tool)
        self.resize(760, 700)

        root = QVBoxLayout(self)
        root.setSpacing(8)

        title = QLabel("История матчей и разбор")
        title.setFont(QFont("Consolas", 14, QFont.Bold))
        title.setStyleSheet("color: #FFD700;")
        root.addWidget(title)

        self.account_input = QLineEdit()
        self.account_input.setPlaceholderText(
            "Steam account ID или 64-битный SteamID"
        )
        self.account_input.setText(
            str(settings.get("app", "steam_account_id") or "")
        )
        root.addWidget(self.account_input)

        self.info = QLabel(
            "История хранится локально. Синхронизация отправляет только account ID "
            "в OpenDota по нажатию кнопки; пароль Steam не нужен. Анализ использует "
            "разобранные данные матча, не скачивает .dem. В ИИ не передаются "
            "account ID и имена игроков."
        )
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color: #AAA; font-size: 10px;")
        root.addWidget(self.info)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: #AED6F1;")
        root.addWidget(self.status)

        buttons = QHBoxLayout()
        self.sync_button = QPushButton("Сверить с OpenDota")
        self.sync_button.clicked.connect(self.sync_history)
        buttons.addWidget(self.sync_button)

        self.analyze_button = QPushButton("Разобрать выбранный матч")
        self.analyze_button.setEnabled(False)
        self.analyze_button.clicked.connect(self.analyze_selected)
        buttons.addWidget(self.analyze_button)

        self.close_button = QPushButton("Закрыть")
        self.close_button.clicked.connect(self.hide)
        buttons.addWidget(self.close_button)
        root.addLayout(buttons)

        analysis_tools = QHBoxLayout()
        self.weak_spot_button = QPushButton("Тренер слабых мест")
        self.weak_spot_button.clicked.connect(self.review_weak_spots)
        analysis_tools.addWidget(self.weak_spot_button)

        self.draft_review_button = QPushButton("Оценить драфт матча")
        self.draft_review_button.setEnabled(False)
        self.draft_review_button.clicked.connect(self.review_selected_draft)
        analysis_tools.addWidget(self.draft_review_button)
        root.addLayout(analysis_tools)

        self.matches = QListWidget()
        self.matches.itemSelectionChanged.connect(self._selection_changed)
        self.matches.itemDoubleClicked.connect(lambda _item: self.analyze_selected())
        root.addWidget(self.matches, 1)

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setFont(QFont("Consolas", 10))
        root.addWidget(self.output, 2)

        self._sync_thread = None
        self._analysis_thread = None
        self._draft_review_thread = None
        self.refresh_matches()

    def showEvent(self, event):
        if not self.account_input.text().strip():
            saved = settings.get("app", "steam_account_id") or ""
            state = gsi_server.get_state(max_age=15)
            player = state.get("player") if isinstance(state, dict) else {}
            detected = match_history.normalize_account_id(
                (player or {}).get("steamid")
            )
            self.account_input.setText(str(saved or detected or ""))
        self.refresh_matches()
        super().showEvent(event)

    def _account_id(self):
        text = self.account_input.text().strip()
        account_id = match_history.normalize_account_id(text)
        if account_id is None:
            state = gsi_server.get_state(max_age=15)
            player = state.get("player") if isinstance(state, dict) else {}
            account_id = match_history.normalize_account_id(
                (player or {}).get("steamid")
            )
        return account_id

    def _save_account_id(self, account_id):
        config = settings.load()
        config.setdefault("app", {})["steam_account_id"] = str(account_id)
        settings.save(config)
        self.account_input.setText(str(account_id))

    def refresh_matches(self):
        account_id = self._account_id() or 0
        selected_id = (
            self.matches.currentItem().data(Qt.UserRole)
            if self.matches.currentItem() else None
        )
        self.matches.clear()
        records = match_history.list_matches(account_id, limit=200)
        for record in records:
            summary = record["remote_summary"]
            detail = record["remote_detail"]
            local = record["local_data"]
            player = summary or {}
            hero_id = player.get("hero_id")
            hero = f"герой #{hero_id}" if hero_id else ""
            local_player = local.get("player") or {}
            hero = hero or str(local_player.get("hero") or "герой неизвестен")
            kda = "/".join(
                str(player.get(field, local_player.get(field, 0)) or 0)
                for field in ("kills", "deaths", "assists")
            )
            start_time = (
                summary.get("start_time")
                or detail.get("start_time")
                or record["updated_at"]
            )
            try:
                played_at = datetime.fromtimestamp(int(start_time)).strftime(
                    "%Y-%m-%d %H:%M"
                )
            except (TypeError, ValueError, OSError, OverflowError):
                played_at = "дата неизвестна"

            outcome = ""
            slot = player.get("player_slot", local_player.get("player_slot"))
            radiant_win = detail.get("radiant_win", summary.get("radiant_win"))
            if slot is not None and radiant_win is not None:
                try:
                    radiant_win = match_history.parse_boolean(radiant_win)
                    if radiant_win is not None:
                        won = (int(slot) < 128) == radiant_win
                        outcome = "ПОБЕДА" if won else "ПОРАЖЕНИЕ"
                except (TypeError, ValueError):
                    outcome = ""
            label = (
                f"{played_at} · #{record['match_id']} · {hero} · {kda}"
                + (f" · {outcome}" if outcome else "")
            )
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, record["match_id"])
            self.matches.addItem(item)
            if record["match_id"] == selected_id:
                item.setSelected(True)

        self._selection_changed()
        if not records:
            self.status.setText(
                "Локальных матчей пока нет. Запусти игру с GSI или синхронизируй "
                "публичную историю OpenDota."
            )

    def sync_history(self):
        account_id = self._account_id()
        if account_id is None:
            self.status.setText(
                "Не удалось определить ID. Введи account ID/SteamID64 или "
                "запусти Dota 2 с включённым GSI."
            )
            return
        self._save_account_id(account_id)
        self.sync_button.setEnabled(False)
        self.status.setText("Сверяю локальную историю с OpenDota…")
        self._sync_thread = _SyncThread(account_id, self)
        self._sync_thread.done.connect(self._sync_done)
        self._sync_thread.failed.connect(self._sync_failed)
        self._sync_thread.start()

    def _sync_done(self, result):
        self.sync_button.setEnabled(True)
        self.refresh_matches()
        if result.get("error"):
            self.status.setText(
                f"{result['error']} Локальных матчей: {len(result['matches'])}."
            )
        elif result.get("stale"):
            self.status.setText(
                f"Показан кеш OpenDota без подтверждённого обновления; "
                f"синхронизировано записей: {result['updated']}."
            )
        else:
            self.status.setText(
                f"Сверка завершена: {result['updated']} записей обработано. "
                "Дубликаты объединены по ID матча."
            )

    def _sync_failed(self, error):
        self.sync_button.setEnabled(True)
        self.refresh_matches()
        self.status.setText(f"Сверка не выполнена: {error}. Локальная история сохранена.")

    def _selection_changed(self):
        busy = any(
            thread and thread.isRunning()
            for thread in (self._analysis_thread, self._draft_review_thread)
        )
        has_selection = self.matches.currentItem() is not None
        self.analyze_button.setEnabled(has_selection and not busy)
        self.draft_review_button.setEnabled(has_selection and not busy)
        self.weak_spot_button.setEnabled(not busy)

    def analyze_selected(self):
        item = self.matches.currentItem()
        account_id = self._account_id()
        if item is None or account_id is None:
            return
        self.analyze_button.setEnabled(False)
        self.sync_button.setEnabled(False)
        self.status.setText("Загружаю разобранные данные матча…")
        self.output.clear()
        self._analysis_thread = _AnalyzeMatchThread(
            account_id, item.data(Qt.UserRole), self
        )
        self._analysis_thread.done.connect(self._analysis_done)
        self._analysis_thread.failed.connect(self._analysis_failed)
        self._analysis_thread.finished.connect(self._selection_changed)
        self._analysis_thread.start()
        self._selection_changed()

    def review_selected_draft(self):
        item = self.matches.currentItem()
        account_id = self._account_id()
        if item is None or account_id is None:
            return
        self._save_account_id(account_id)
        self.analyze_button.setEnabled(False)
        self.draft_review_button.setEnabled(False)
        self.sync_button.setEnabled(False)
        self.status.setText(
            "Получаю сохранённый состав и исторические матчапы OpenDota…"
        )
        self.output.clear()
        self._draft_review_thread = _DraftReviewThread(
            account_id, item.data(Qt.UserRole), self
        )
        self._draft_review_thread.done.connect(self._draft_review_done)
        self._draft_review_thread.failed.connect(self._draft_review_failed)
        self._draft_review_thread.finished.connect(self._selection_changed)
        self._draft_review_thread.start()

    def review_weak_spots(self):
        account_id = self._account_id()
        if account_id is None:
            self.status.setText(
                "Укажи account ID/SteamID64 или запусти Dota 2 с включённым GSI."
            )
            return

        self.output.setPlainText(
            weak_spot_coach.analyze_weak_spots(
                match_history.list_matches(account_id, limit=200),
                account_id,
            )
        )
        self.status.setText(
            "Тренер использовал только локально сохранённые данные; "
            "сетевые запросы не выполнялись."
        )

    def _draft_review_done(self, match_id, text):
        self.sync_button.setEnabled(True)
        self.output.setPlainText(text)
        self.status.setText(f"Анализ драфта матча #{match_id} готов.")
        self.refresh_matches()

    def _draft_review_failed(self, error):
        self.sync_button.setEnabled(True)
        self.status.setText(f"Не удалось оценить драфт: {error}")
        self.refresh_matches()

    def _analysis_done(self, match_id, text):
        self.sync_button.setEnabled(True)
        self.output.setPlainText(text)
        self.status.setText(f"Разбор матча #{match_id} готов.")
        self.refresh_matches()

    def _analysis_failed(self, error):
        self.sync_button.setEnabled(True)
        self.status.setText(f"Не удалось разобрать матч: {error}")
        self.refresh_matches()
