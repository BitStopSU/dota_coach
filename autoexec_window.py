"""Dota 2 autoexec generator with preview and explicit Save As."""

from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import autoexec_generator
import data_files


class AutoexecWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Dota Coach — генератор autoexec.cfg")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Tool)
        self.resize(1080, 760)
        self.setMinimumSize(820, 560)
        self.setStyleSheet(
            """
            QWidget {
                background: #181818;
                color: #EEEEEE;
                font-family: Consolas;
                font-size: 11px;
            }
            QGroupBox {
                border: 1px solid #444;
                border-radius: 6px;
                margin-top: 12px;
                padding: 8px;
                font-weight: bold;
            }
            QGroupBox::title {
                color: #FFD700;
                left: 10px;
                padding: 0 4px;
            }
            QLineEdit, QComboBox {
                background: #252525;
                color: #EEEEEE;
                border: 1px solid #555;
                border-radius: 3px;
                padding: 5px;
            }
            QPushButton {
                background: #3498db;
                color: white;
                border: 0;
                border-radius: 4px;
                padding: 7px 14px;
                font-weight: bold;
            }
            QPushButton:hover { background: #5dade2; }
            QPushButton:disabled { background: #444; color: #888; }
            QTextEdit {
                background: #101010;
                color: #D7E5F0;
                border: 1px solid #444;
                padding: 8px;
            }
            """
        )

        root = QVBoxLayout(self)
        title = QLabel("Собери свой autoexec.cfg")
        title.setFont(QFont("Consolas", 16, QFont.Bold))
        title.setStyleSheet("color: #FFD700; padding-bottom: 4px;")
        root.addWidget(title)

        notice = QLabel(
            "Это только генератор и предпросмотр: настройки игры и существующие "
            "файлы не меняются автоматически. Выбери место сохранения сам; "
            "проверяй команды в лобби — часть публично задокументированных "
            "действий помечена development-only, их работа в розничном клиенте "
            "не подтверждена и может меняться с патчем."
        )
        notice.setWordWrap(True)
        notice.setStyleSheet("color: #F7DC6F;")
        root.addWidget(notice)

        splitter = QSplitter(Qt.Horizontal)
        root.addWidget(splitter, 1)

        settings_scroll = QScrollArea()
        settings_scroll.setWidgetResizable(True)
        settings_scroll.setFrameShape(QScrollArea.NoFrame)
        settings_content = QWidget()
        form_root = QVBoxLayout(settings_content)
        form_root.setContentsMargins(2, 4, 10, 4)
        form_root.setSpacing(8)
        settings_scroll.setWidget(settings_content)
        splitter.addWidget(settings_scroll)

        profile_group = QGroupBox("Твой профиль")
        profile_form = QFormLayout(profile_group)
        self.role_combo = QComboBox()
        self.role_combo.addItem("Выбери роль / позицию", "")
        for value, label in autoexec_generator.ROLE_LABELS.items():
            self.role_combo.addItem(label, value)
        profile_form.addRow("Роль:", self.role_combo)

        self.hero_combo = QComboBox()
        self.hero_combo.addItem("Выбери героя", "")
        hero_rows = []
        for hero in data_files.heroes().values():
            if not isinstance(hero, dict):
                continue
            hero_id = hero.get("id")
            localized_name = hero.get("localized_name")
            if hero_id is not None and localized_name:
                hero_rows.append(str(localized_name))
        for hero_name in sorted(hero_rows, key=str.casefold):
            self.hero_combo.addItem(hero_name, hero_name)
        profile_form.addRow("Герой:", self.hero_combo)

        profile_hint = QLabel(
            "Роль и герой попадут в комментарий файла. Команды создаются только "
            "по отмеченным привычкам — роли не меняют управление автоматически."
        )
        profile_hint.setWordWrap(True)
        profile_hint.setStyleSheet("color: #AAA; font-size: 10px;")
        profile_form.addRow(profile_hint)
        form_root.addWidget(profile_group)

        self.abilities_group = QGroupBox("Quickcast способностей")
        self.abilities_group.setCheckable(True)
        self.abilities_group.setChecked(False)
        abilities_layout = QGridLayout(self.abilities_group)
        self.ability_inputs = []
        default_ability_keys = ("Q", "W", "E", "D", "F", "R")
        for index, (label, _slot) in enumerate(autoexec_generator.ABILITY_SLOTS):
            row, column = divmod(index, 2)
            abilities_layout.addWidget(QLabel(label), row, column * 2)
            key_input = QLineEdit(default_ability_keys[index])
            key_input.setMaxLength(16)
            abilities_layout.addWidget(key_input, row, column * 2 + 1)
            self.ability_inputs.append(key_input)
        ability_hint = QLabel(
            "Q/W/E/D/F/R — стандартные клавиши из клиентского keymap; "
            "измени конфликтующие. Пустое поле оставляет слот без новой привязки."
        )
        ability_hint.setWordWrap(True)
        ability_hint.setStyleSheet("color: #AAA; font-size: 10px;")
        abilities_layout.addWidget(ability_hint, 3, 0, 1, 4)
        form_root.addWidget(self.abilities_group)

        self.items_group = QGroupBox("Quickcast предметов")
        self.items_group.setCheckable(True)
        self.items_group.setChecked(False)
        items_layout = QGridLayout(self.items_group)
        self.item_inputs = []
        for index, (label, _slot) in enumerate(autoexec_generator.ITEM_SLOTS):
            row, column = divmod(index, 2)
            items_layout.addWidget(QLabel(label), row, column * 2)
            key_input = QLineEdit()
            key_input.setPlaceholderText("клавиша")
            key_input.setMaxLength(16)
            items_layout.addWidget(key_input, row, column * 2 + 1)
            self.item_inputs.append(key_input)
        item_hint = QLabel(
            "Заполни только слоты, которым назначаешь новые клавиши. "
            "Программа не читает и не перезаписывает текущие бинды Dota."
        )
        item_hint.setWordWrap(True)
        item_hint.setStyleSheet("color: #AAA; font-size: 10px;")
        items_layout.addWidget(item_hint, 3, 0, 1, 4)
        form_root.addWidget(self.items_group)

        self.neutral_group = QGroupBox("Нейтральный предмет")
        self.neutral_group.setCheckable(True)
        self.neutral_group.setChecked(False)
        neutral_form = QFormLayout(self.neutral_group)
        self.neutral_key = QLineEdit()
        self.neutral_key.setPlaceholderText("например, N")
        self.neutral_key.setMaxLength(16)
        neutral_form.addRow("Отдельная клавиша:", self.neutral_key)
        self.neutral_quickcast = QCheckBox("Использовать quickcast")
        self.neutral_quickcast.setChecked(True)
        neutral_form.addRow(self.neutral_quickcast)
        form_root.addWidget(self.neutral_group)

        self.camera_group = QGroupBox("Камера")
        self.camera_group.setCheckable(True)
        self.camera_group.setChecked(False)
        camera_form = QFormLayout(self.camera_group)
        self.camera_key = QLineEdit("MOUSE3")
        self.camera_key.setMaxLength(16)
        camera_form.addRow("Удержание camera grip:", self.camera_key)
        camera_hint = QLabel(
            "Дистанцию камеры не меняем: её регулируй в настройках игры; "
            "соответствующие console variables могут быть ограничены."
        )
        camera_hint.setWordWrap(True)
        camera_hint.setStyleSheet("color: #AAA; font-size: 10px;")
        camera_form.addRow(camera_hint)
        form_root.addWidget(self.camera_group)
        form_root.addStretch(1)

        preview_panel = QWidget()
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(10, 4, 2, 4)
        preview_title = QLabel("Предпросмотр")
        preview_title.setFont(QFont("Consolas", 13, QFont.Bold))
        preview_title.setStyleSheet("color: #FFD700;")
        preview_layout.addWidget(preview_title)

        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setLineWrapMode(QTextEdit.NoWrap)
        self.preview.setFont(QFont("Consolas", 10))
        preview_layout.addWidget(self.preview, 1)

        self.status = QLabel("Выбери роль и героя, затем отметь нужные привычки.")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: #AED6F1;")
        preview_layout.addWidget(self.status)

        button_row = QHBoxLayout()
        self.save_button = QPushButton("Сохранить как…")
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save_file)
        button_row.addWidget(self.save_button)
        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.hide)
        button_row.addWidget(close_button)
        preview_layout.addLayout(button_row)
        splitter.addWidget(preview_panel)
        splitter.setSizes([440, 620])

        self.role_combo.currentIndexChanged.connect(self.refresh_preview)
        self.hero_combo.currentIndexChanged.connect(self.refresh_preview)
        self.abilities_group.toggled.connect(self.refresh_preview)
        self.items_group.toggled.connect(self.refresh_preview)
        self.neutral_group.toggled.connect(self.refresh_preview)
        self.camera_group.toggled.connect(self.refresh_preview)
        self.neutral_quickcast.toggled.connect(self.refresh_preview)
        for key_input in (
            self.ability_inputs
            + self.item_inputs
            + [self.neutral_key, self.camera_key]
        ):
            key_input.textChanged.connect(self.refresh_preview)

        self.refresh_preview()

    def _profile(self):
        return {
            "role": self.role_combo.currentData(),
            "hero": self.hero_combo.currentData(),
            "quickcast_abilities": self.abilities_group.isChecked(),
            "ability_keys": [field.text() for field in self.ability_inputs],
            "quickcast_items": self.items_group.isChecked(),
            "item_keys": [field.text() for field in self.item_inputs],
            "bind_neutral": self.neutral_group.isChecked(),
            "neutral_key": self.neutral_key.text(),
            "neutral_quickcast": self.neutral_quickcast.isChecked(),
            "camera_grip": self.camera_group.isChecked(),
            "camera_grip_key": self.camera_key.text(),
        }

    def refresh_preview(self, *_args):
        try:
            generated = autoexec_generator.generate_autoexec(self._profile())
        except ValueError as error:
            self.preview.setPlainText("")
            self.status.setText(str(error))
            self.save_button.setEnabled(False)
            return

        self.preview.setPlainText(generated)
        self.status.setText(
            "Проверь каждую клавишу и команду. Файл будет сохранён только "
            "после нажатия «Сохранить как…»."
        )
        self.save_button.setEnabled(True)

    def save_file(self):
        try:
            generated = autoexec_generator.generate_autoexec(self._profile())
        except ValueError as error:
            self.status.setText(str(error))
            self.save_button.setEnabled(False)
            return

        dialog = QFileDialog(
            self,
            "Сохранить autoexec.cfg",
            str(Path.home() / "autoexec.cfg"),
            "Dota autoexec (*.cfg)",
        )
        dialog.setAcceptMode(QFileDialog.AcceptSave)
        dialog.setDefaultSuffix("cfg")
        dialog.setOption(QFileDialog.DontConfirmOverwrite, True)
        if dialog.exec_() != QFileDialog.Accepted or not dialog.selectedFiles():
            return

        target = Path(dialog.selectedFiles()[0])
        if target.suffix.lower() != ".cfg":
            QMessageBox.warning(
                self,
                "Неверное расширение",
                "Сохрани файл с расширением .cfg, например autoexec.cfg.",
            )
            return

        def confirm_overwrite(existing_path):
            answer = QMessageBox.question(
                self,
                "Подтвердить перезапись",
                f"Файл уже существует:\n{existing_path}\n\nПерезаписать его?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            return answer == QMessageBox.Yes

        try:
            saved = autoexec_generator.save_autoexec(
                target, generated, confirm_overwrite=confirm_overwrite
            )
        except OSError as error:
            QMessageBox.warning(
                self,
                "Не удалось сохранить",
                f"Файл не сохранён:\n{error}",
            )
            return

        if not saved:
            self.status.setText(
                "Сохранение отменено или файл появился после выбора пути. "
                "Существующий файл не изменён."
            )
            return

        self.status.setText(
            f"Сохранено: {target}. Dota Coach не устанавливал файл в игру."
        )
