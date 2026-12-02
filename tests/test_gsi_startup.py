import unittest
from unittest.mock import patch

import main


class GsiStartupTests(unittest.TestCase):
    def test_explicit_consent_is_required_for_installation(self):
        cfg = {"gsi": {"port": 3000}}
        check = {"issues": ["missing"], "launch_option": False, "cfg_dirs": ["game"]}
        for answer, expected in ((main.QMessageBox.No, False), (main.QMessageBox.Yes, True)):
            with self.subTest(answer=answer), \
                 patch.object(main.bootstrap, "ensure_token", return_value="token"), \
                 patch.object(main.steam_setup, "inspect_gsi", return_value=check), \
                 patch.object(main.QMessageBox, "question", return_value=answer) as question, \
                 patch.object(main.bootstrap, "prepare", return_value=None) as prepare:
                self.assertEqual(main.prepare_gsi(cfg), 3000)
                self.assertEqual(question.call_args.args[-1], main.QMessageBox.No)
                prepare.assert_called_once_with(force_gsi=expected, configure_gsi=expected)

    def test_existing_valid_configuration_is_not_rewritten(self):
        cfg = {"gsi": {"port": 3000}}
        check = {"issues": [], "launch_option": True, "cfg_dirs": ["game"]}
        with patch.object(main.bootstrap, "ensure_token", return_value="token"), \
             patch.object(main.steam_setup, "inspect_gsi", return_value=check), \
             patch.object(main.QMessageBox, "question") as question, \
             patch.object(main.bootstrap, "prepare", return_value=None) as prepare:
            main.prepare_gsi(cfg)
            question.assert_not_called()
            prepare.assert_called_once_with(force_gsi=False, configure_gsi=False)

    def test_explicit_repair_works_with_automatic_setup_disabled(self):
        cfg = {"gsi": {"port": 3000, "autoconfigure": False}, "app": {}}
        with patch.object(main.bootstrap.paths, "ensure_dirs"), \
             patch.object(main.bootstrap.settings, "load", return_value=cfg), \
             patch.object(main.bootstrap, "ensure_token", return_value="token"), \
             patch.object(main.bootstrap, "write_template"), \
             patch.object(main.bootstrap.steam_setup, "setup", return_value={"ok": True}) as setup:
            main.bootstrap.prepare(force_gsi=True)
            setup.assert_called_once_with(port=3000, token="token", force=True)


if __name__ == "__main__":
    unittest.main()
