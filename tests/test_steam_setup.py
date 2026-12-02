import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import steam_setup


class GsiInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cfg_dir = Path(self.temp.name) / "dota" / "cfg"
        self.cfg_dir.mkdir(parents=True)
        self.target = self.cfg_dir / steam_setup.GSI_SUBDIR / steam_setup.GSI_FILENAME

    def inspect(self):
        with patch.object(steam_setup, "dota_cfg_dirs", return_value=[self.cfg_dir]), \
             patch.object(steam_setup, "find_steam_userdata", return_value=None):
            return steam_setup.inspect_gsi(3000, "private-token")

    def write(self, text):
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.target.write_text(text, encoding="utf-8")

    def test_missing_file_is_reported_without_creating_it(self):
        result = self.inspect()
        self.assertIn("Нет файла GSI", result["issues"][0])
        self.assertFalse(self.target.exists())
        self.assertIsNone(result["launch_option"])

    def test_valid_file_is_accepted_without_changes(self):
        content = steam_setup.gsi_content(3000, "private-token")
        self.write(content)
        self.assertEqual(self.inspect()["issues"], [])
        self.assertEqual(self.target.read_text(encoding="utf-8"), content)

    def test_custom_configuration_title_is_accepted(self):
        self.write(steam_setup.gsi_content(3000, "private-token").replace(
            '"Dota 2 Integration Configuration"', '"Coach"'
        ))
        self.assertEqual(self.inspect()["issues"], [])

    def test_wrong_port_token_and_missing_data_are_reported_without_token(self):
        content = steam_setup.gsi_content(3333, "other-secret")
        self.write(content.replace('"hero"\t\t\t"1"', '"hero"\t\t\t"0"'))
        issues = self.inspect()["issues"]
        self.assertEqual(len(issues), 3)
        self.assertNotIn("other-secret", str(issues))
        self.assertNotIn("private-token", str(issues))

    def test_malformed_file_is_reported(self):
        self.write('"Dota 2 Integration Configuration" { "uri" "http://127.0.0.1:3000/"')
        self.assertIn("Не удалось прочитать или разобрать", self.inspect()["issues"][0])

    def test_setup_writes_correct_subdirectory_without_modifying_steam(self):
        with patch.object(steam_setup, "dota_cfg_dirs", return_value=[self.cfg_dir]), \
             patch.object(steam_setup, "find_steam_userdata", side_effect=AssertionError):
            report = steam_setup.setup(3000, "private-token")
        self.assertTrue(report["ok"])
        self.assertEqual(self.target.read_text(encoding="utf-8"),
                         steam_setup.gsi_content(3000, "private-token"))
        self.assertFalse((self.cfg_dir / steam_setup.GSI_FILENAME).exists())

    def test_launch_option_absence_is_informational(self):
        self.write(steam_setup.gsi_content(3000, "private-token"))
        with patch.object(steam_setup, "dota_cfg_dirs", return_value=[self.cfg_dir]), \
             patch.object(steam_setup, "find_steam_userdata", return_value=self.cfg_dir), \
             patch.object(steam_setup, "has_gsi_launch_option", return_value=False):
            result = steam_setup.inspect_gsi(3000, "private-token")
        self.assertFalse(result["launch_option"])
        self.assertEqual(result["issues"], [])


if __name__ == "__main__":
    unittest.main()
