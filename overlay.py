from html import escape

from PyQt5.QtWidgets import (
    QLabel, QWidget, QVBoxLayout, QHBoxLayout, QFrame
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QPixmap

import gsi_server
import event_timers
import remote_client
import rules
import dota_images
import settings


class Overlay(QWidget):
    def __init__(self):
        super().__init__()

        cfg = settings.load()
        ov = cfg["overlay"]

        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setGeometry(ov["x"], ov["y"], ov["width"], ov["height"])

        self._opacity = ov["opacity"]
        self._font_size = ov["font_size"]

        # Колбэк для открытия меню (заполняется из main.py)
        self.open_settings_callback = None

        # Контейнер
        self.container = QFrame()
        self.container.setStyleSheet(
            f"background: rgba(0,0,0,{int(self._opacity * 210)}); "
            "border-radius: 10px;"
        )

        outer = QVBoxLayout(self.container)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(6)

        # Заголовок
        self.header = QLabel("Ожидание Dota 2...")
        self.header.setFont(QFont("Consolas", self._font_size + 2, QFont.Bold))
        self.header.setStyleSheet("color: #FFD700;")
        self.header.setTextFormat(Qt.RichText)
        outer.addWidget(self.header)

        self.draft_label = QLabel("")
        self.draft_label.setFont(QFont("Consolas", self._font_size))
        self.draft_label.setStyleSheet("color: #D7BDE2;")
        self.draft_label.setWordWrap(True)
        self.draft_label.setTextFormat(Qt.RichText)
        outer.addWidget(self.draft_label)

        # Заголовок блока таймингов
        self.timings_title = QLabel("")
        self.timings_title.setStyleSheet(
            "color: #5DADE2; font-weight: bold;"
        )
        self.timings_title.setTextFormat(Qt.RichText)
        outer.addWidget(self.timings_title)

        # Контейнер строк таймингов
        self.timings_box = QVBoxLayout()
        self.timings_box.setSpacing(2)
        outer.addLayout(self.timings_box)

        # Угрозы
        self.threats_label = QLabel("")
        self.threats_label.setFont(QFont("Consolas", self._font_size))
        self.threats_label.setStyleSheet("color: #F5B7B1;")
        self.threats_label.setWordWrap(True)
        self.threats_label.setTextFormat(Qt.RichText)
        outer.addWidget(self.threats_label)

        # Общие советы
        self.general_label = QLabel("")
        self.general_label.setFont(QFont("Consolas", self._font_size))
        self.general_label.setStyleSheet("color: #D5F5E3;")
        self.general_label.setWordWrap(True)
        self.general_label.setTextFormat(Qt.RichText)
        outer.addWidget(self.general_label)

        self.events_label = QLabel("")
        self.events_label.setFont(QFont("Consolas", self._font_size))
        self.events_label.setStyleSheet("color: #F9E79F;")
        self.events_label.setWordWrap(True)
        self.events_label.setTextFormat(Qt.RichText)
        outer.addWidget(self.events_label)

        outer.addStretch()

        # Корневой layout
        root = QVBoxLayout()
        root.addWidget(self.container)
        root.setContentsMargins(0, 0, 0, 0)
        self.setLayout(root)

        # Список виджетов-строк таймингов для очистки
        self._timing_widgets = []

        # Перетаскивание окна
        self.drag_pos = None

        # Таймер обновления
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_tips)
        self.timer.start(1000)
        self._roshan_tracker = event_timers.RoshanTimerTracker()

    # ─────────────────────────────────────────────────
    #  Перетаскивание окна
    # ─────────────────────────────────────────────────
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self.drag_pos:
            self.move(event.globalPos() - self.drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self.drag_pos = None
        # Сохранить позицию окна в config.json
        try:
            cfg = settings.load()
            cfg["overlay"]["x"] = self.x()
            cfg["overlay"]["y"] = self.y()
            settings.save(cfg)
        except Exception as e:
            print(f"[overlay] ошибка сохранения позиции: {e}")

    def mouseDoubleClickEvent(self, event):
        """Двойной клик — открыть меню."""
        if event.button() == Qt.LeftButton:
            if self.open_settings_callback:
                self.open_settings_callback()
            event.accept()

    # ─────────────────────────────────────────────────
    #  Применение настроек на лету
    # ─────────────────────────────────────────────────
    def refresh_settings(self):
        """Перечитать настройки и применить к внешнему виду."""
        cfg = settings.load()
        ov = cfg["overlay"]

        self._opacity = ov["opacity"]
        self._font_size = ov["font_size"]

        # Фон контейнера
        self.container.setStyleSheet(
            f"background: rgba(0,0,0,{int(self._opacity * 210)}); "
            "border-radius: 10px;"
        )

        # Шрифты
        self.header.setFont(
            QFont("Consolas", self._font_size + 2, QFont.Bold)
        )
        self.draft_label.setFont(QFont("Consolas", self._font_size))
        self.threats_label.setFont(QFont("Consolas", self._font_size))
        self.general_label.setFont(QFont("Consolas", self._font_size))
        self.events_label.setFont(QFont("Consolas", self._font_size))

        # Размер окна
        self.resize(ov["width"], ov["height"])

    # ─────────────────────────────────────────────────
    #  Тайминги: строки с иконками
    # ─────────────────────────────────────────────────
    def _clear_timings(self):
        for w in self._timing_widgets:
            w.setParent(None)
            w.deleteLater()
        self._timing_widgets.clear()

    def _add_timing_row(self, tip):
        """Строка тайминга: иконка предмета + текст."""
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(6)

        icon_path = dota_images.item_image_path(tip.get("icon", ""))
        if icon_path:
            icon = QLabel()
            pix = QPixmap(icon_path).scaled(
                24, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            icon.setPixmap(pix)
            icon.setFixedWidth(26)
            layout.addWidget(icon)

        text = QLabel()
        text.setTextFormat(Qt.RichText)
        text.setText(tip.get("html", ""))
        text.setFont(QFont("Consolas", self._font_size))
        layout.addWidget(text)
        layout.addStretch()

        self.timings_box.addWidget(row)
        self._timing_widgets.append(row)

    # ─────────────────────────────────────────────────
    #  Обновление подсказок (тик раз в секунду)
    # ─────────────────────────────────────────────────
    def update_tips(self):
        if not self.isVisible():
            return
        state = gsi_server.get_state(max_age=10)
        cfg = settings.load()
        blk = cfg["blocks"]

        # Нет данных от Dota 2
        if not state:
            self.header.setText("Ожидание Dota 2...")
            self._clear_timings()
            self.timings_title.setText("")
            self.threats_label.setText("")
            self.general_label.setText("")
            self.draft_label.setText("")
            self.events_label.setText("")
            self._roshan_tracker.reset()
            return

        clock = state.get("map", {}).get("clock_time", 0) or 0
        minutes = clock // 60
        seconds = clock % 60

        # Анализ: сервер (если включён) или локальные правила как fallback.
        result = None
        response = None
        self._server_active = False
        if remote_client.is_remote_enabled():
            try:
                response = remote_client.analyze(state)
                if response.get("ok"):
                    result = response.get("advice") or {}
                    self._server_active = True
            except Exception as e:
                print(f"[overlay] сервер анализа недоступен: {e}")
                if not cfg.get("server", {}).get("fallback_local", True):
                    result = {}

        if result is None:
            result = rules.analyze_grouped(state)
        draft_advice = result.get("draft")
        if not isinstance(draft_advice, dict) or not draft_advice.get("available"):
            draft_advice = rules.get_draft_recommendations(state)
        self._render_draft(draft_advice)
        if blk.get("general"):
            self._render_event_timers(
                event_timers.get_event_timers(state, self._roshan_tracker)
            )
        else:
            self.events_label.setText("")

        match_info = None
        if self._server_active and response:
            match_info = response.get("match") or {}

        # Заголовок
        src = " · Pi" if self._server_active else ""
        if clock < 0:
            self.header.setText("🛒 ПРЕ-ГЕЙМ" + src)
        else:
            self.header.setText(f"COACH  {minutes:02d}:{seconds:02d}" + src)

        if match_info and match_info.get("available"):
            self.header.setToolTip(match_info.get("summary", "")[:1000])
        else:
            self.header.setToolTip("")

        # ── Тайминги ──
        self._clear_timings()
        if blk.get("timings"):
            timings = result.get("timings", [])
            if timings:
                self.timings_title.setText("⏱ Тайминги")
                for tip in timings:
                    if isinstance(tip, dict):
                        self._add_timing_row(tip)
            else:
                self.timings_title.setText("")
        else:
            self.timings_title.setText("")

        # ── Угрозы ──
        if blk.get("threats"):
            threats = result.get("threats", [])
            if threats:
                html = (
                    '<span style="color: #E74C3C; font-weight: bold;">'
                    '⚔ Угрозы врага</span><br>'
                )
                html += "<br>".join(f"  {t}" for t in threats)
                self.threats_label.setText(html)
            else:
                self.threats_label.setText("")
        else:
            self.threats_label.setText("")

        # ── Общие советы / пре-гейм ──
        if blk.get("general"):
            general = result.get("general", [])
            pre = result.get("pre_game", [])

            if pre:
                html = (
                    '<span style="color: #27AE60; font-weight: bold;">'
                    '🛒 Закуп</span><br>'
                )
                html += "<br>".join(f"  {t}" for t in pre)
                self.general_label.setText(html)
            elif general:
                html = (
                    '<span style="color: #27AE60; font-weight: bold;">'
                    '💡 Советы</span><br>'
                )
                html += "<br>".join(f"  {t}" for t in general)
                self.general_label.setText(html)
            else:
                self.general_label.setText("")
        else:
            self.general_label.setText("")

    def _render_draft(self, advice):
        if not isinstance(advice, dict) or not advice.get("available"):
            self.draft_label.setText("")
            return

        parts = [
            '<span style="color: #D7BDE2; font-weight: bold;">'
            "🧠 Рекомендации драфта</span>"
        ]
        allies = advice.get("allies") or []
        enemies = advice.get("enemies") or []
        if allies or enemies:
            parts.append(
                "Союзники: " + (", ".join(escape(str(name)) for name in allies) or "—")
                + " | Соперники: "
                + (", ".join(escape(str(name)) for name in enemies) or "—")
            )
        message = advice.get("message")
        if message:
            parts.append(escape(str(message)))

        for recommendation in advice.get("recommendations", []):
            name = escape(str(recommendation.get("name") or "Герой"))
            position = recommendation.get("position_label")
            role_text = f" — {escape(str(position))}" if position else ""
            explanation = escape(str(recommendation.get("explanation") or ""))
            parts.append(f"<b>{name}</b>{role_text}: {explanation}")

        self.draft_label.setText("<br>".join(parts))

    def _render_event_timers(self, timers):
        if not timers:
            self.events_label.setText("")
            return
        lines = [
            '<span style="color: #F9E79F; font-weight: bold;">'
            "⏱ Таймеры карты</span>"
        ]
        lines.extend(escape(str(timer.get("text") or "")) for timer in timers)
        self.events_label.setText("<br>".join(lines))


def create_overlay():
    return Overlay()