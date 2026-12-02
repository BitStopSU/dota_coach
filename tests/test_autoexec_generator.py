import tempfile
import unittest
from pathlib import Path

import autoexec_generator


def base_profile():
    return {
        "role": "carry",
        "hero": "Anti-Mage",
        "quickcast_abilities": False,
        "ability_keys": ["Q", "W", "E", "D", "F", "R"],
        "quickcast_items": False,
        "item_keys": ["", "", "", "", "", ""],
        "bind_neutral": False,
        "neutral_key": "",
        "neutral_quickcast": True,
        "camera_grip": False,
        "camera_grip_key": "MOUSE3",
    }


class AutoexecGeneratorTests(unittest.TestCase):
    def test_builds_quickcast_neutral_and_camera_binds_from_selected_habits(self):
        profile = base_profile()
        profile.update(
            {
                "quickcast_abilities": True,
                "bind_neutral": True,
                "neutral_key": "N",
                "camera_grip": True,
            }
        )

        generated = autoexec_generator.generate_autoexec(profile)

        self.assertIn('bind "Q" "dota_ability_quickcast 0"', generated)
        self.assertIn('bind "R" "dota_ability_quickcast 5"', generated)
        self.assertIn('bind "N" "dota_item_quick_cast 16"', generated)
        self.assertIn('bind "MOUSE3" "+cameragrip"', generated)
        self.assertIn("Anti-Mage", generated)
        self.assertIn("Carry / позиция 1", generated)
        for forbidden in ("sv_cheats", "host_writeconfig", "exec ", "script "):
            self.assertNotIn(forbidden, generated)

    def test_non_quickcast_neutral_uses_press_and_release_aliases(self):
        profile = base_profile()
        profile.update(
            {"bind_neutral": True, "neutral_key": "N", "neutral_quickcast": False}
        )

        generated = autoexec_generator.generate_autoexec(profile)

        self.assertIn(
            'alias "+dota_coach_neutral_item" "dota_item_execute 16 1"',
            generated,
        )
        self.assertIn(
            'alias "-dota_coach_neutral_item" "dota_item_execute 16 0"',
            generated,
        )
        self.assertIn('bind "N" "+dota_coach_neutral_item"', generated)

    def test_rejects_command_injection_and_conflicting_keys(self):
        profile = base_profile()
        profile.update(
            {
                "quickcast_abilities": True,
                "ability_keys": ['Q"; sv_cheats 1', "W", "E", "D", "F", "R"],
            }
        )
        with self.assertRaisesRegex(ValueError, "Неизвестная клавиша"):
            autoexec_generator.generate_autoexec(profile)

        profile["ability_keys"] = ["Q", "Q", "E", "D", "F", "R"]
        with self.assertRaisesRegex(ValueError, "назначена нескольким действиям"):
            autoexec_generator.generate_autoexec(profile)

    def test_requires_profile_and_complete_slot_inputs_for_enabled_groups(self):
        profile = base_profile()
        profile.update({"quickcast_items": True, "item_keys": ["", "", "", "", "", ""]})
        with self.assertRaisesRegex(ValueError, "Укажи клавиши"):
            autoexec_generator.generate_autoexec(profile)

        profile["item_keys"] = ["1", "2"]
        with self.assertRaisesRegex(ValueError, "укажи все 6"):
            autoexec_generator.generate_autoexec(profile)

    def test_save_requires_confirmation_before_replacing_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "autoexec.cfg"
            target.write_text("keep me", encoding="utf-8")

            self.assertFalse(autoexec_generator.save_autoexec(target, "new"))
            self.assertEqual(target.read_text(encoding="utf-8"), "keep me")
            self.assertFalse(
                autoexec_generator.save_autoexec(
                    target, "new", confirm_overwrite=lambda _path: False
                )
            )
            self.assertEqual(target.read_text(encoding="utf-8"), "keep me")
            self.assertTrue(
                autoexec_generator.save_autoexec(
                    target, "new", confirm_overwrite=lambda _path: True
                )
            )
            self.assertEqual(target.read_text(encoding="utf-8"), "new")

    def test_saves_new_file_only_to_the_requested_path(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "autoexec.cfg"
            self.assertTrue(autoexec_generator.save_autoexec(target, "preview"))
            self.assertEqual(target.read_text(encoding="utf-8"), "preview")


if __name__ == "__main__":
    unittest.main()
