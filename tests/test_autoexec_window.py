import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from autoexec_window import AutoexecWindow


class AutoexecWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_profile_selection_populates_preview_and_enables_explicit_save(self):
        window = AutoexecWindow()
        self.addCleanup(window.close)

        self.assertFalse(window.save_button.isEnabled())
        window.role_combo.setCurrentIndex(
            window.role_combo.findData("hard_support")
        )
        window.hero_combo.setCurrentIndex(1)

        self.assertTrue(window.save_button.isEnabled())
        self.assertIn("Полная поддержка / позиция 5", window.preview.toPlainText())
        self.assertIn("Hero:", window.preview.toPlainText())

        window.abilities_group.setChecked(True)
        self.assertIn('bind "Q" "dota_ability_quickcast 0"', window.preview.toPlainText())

    def test_invalid_key_disables_save_and_shows_recovery_message(self):
        window = AutoexecWindow()
        self.addCleanup(window.close)
        window.role_combo.setCurrentIndex(window.role_combo.findData("mid"))
        window.hero_combo.setCurrentIndex(1)
        window.abilities_group.setChecked(True)
        window.ability_inputs[0].setText('Q";exec')

        self.assertFalse(window.save_button.isEnabled())
        self.assertIn("Неизвестная клавиша", window.status.text())


if __name__ == "__main__":
    unittest.main()
