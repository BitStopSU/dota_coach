import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import match_history


class MatchHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = match_history.MatchHistoryStore(
            Path(self.temp_dir.name) / "history.sqlite3"
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_normalizes_account_id_and_steamid64(self):
        account_id = 123456
        steam_id64 = match_history.STEAM_ID64_BASE + account_id

        self.assertEqual(match_history.normalize_account_id(account_id), account_id)
        self.assertEqual(
            match_history.normalize_account_id(str(steam_id64)), account_id
        )
        self.assertIsNone(match_history.normalize_account_id("https://steamcommunity.com/id/user"))

    def test_remote_updates_are_idempotent_and_keep_local_only_fields(self):
        self.store.upsert_local(
            123,
            9001,
            {"local_note": "captured locally", "duration": 1200},
        )

        self.store.merge_remote(
            123,
            9001,
            {"match_id": 9001, "kills": 4, "duration": 1300},
        )
        self.store.merge_remote(
            123,
            9001,
            {"match_id": 9001, "kills": 6, "duration": None},
        )

        matches = self.store.list_matches(123)
        self.assertEqual(len(matches), 1)
        record = self.store.get_match(123, 9001)
        self.assertEqual(record["remote_summary"]["kills"], 6)
        self.assertEqual(record["remote_summary"]["duration"], 1300)
        self.assertEqual(record["local_data"]["local_note"], "captured locally")

    def test_remote_empty_or_unavailable_keeps_local_history(self):
        self.store.upsert_local(123, 9002, {"player": {"kills": 3}})

        result = match_history.sync_player_history(
            123,
            store=self.store,
            get_json=lambda *args, **kwargs: (
                None,
                {"offline": True},
            ),
        )

        self.assertEqual(result["updated"], 0)
        self.assertIn("локальная история оставлена", result["error"])
        self.assertEqual([row["match_id"] for row in result["matches"]], ["9002"])
        self.assertEqual(
            self.store.get_match(123, 9002)["local_data"]["player"]["kills"],
            3,
        )

        empty_result = match_history.sync_player_history(
            123,
            store=self.store,
            get_json=lambda *args, **kwargs: ([], {"cached": False}),
        )
        self.assertEqual(empty_result["updated"], 0)
        self.assertEqual([row["match_id"] for row in empty_result["matches"]], ["9002"])

    def test_sync_deduplicates_repeated_remote_rows_and_stale_data_does_not_overwrite(self):
        rows = [
            {"match_id": 9003, "kills": 5},
            {"match_id": 9003, "kills": 5},
        ]
        result = match_history.sync_player_history(
            123,
            store=self.store,
            get_json=lambda *args, **kwargs: (rows, {"stale": False}),
        )
        self.assertEqual(result["updated"], 2)
        self.assertEqual(len(self.store.list_matches(123)), 1)

        match_history.sync_player_history(
            123,
            store=self.store,
            get_json=lambda *args, **kwargs: (
                [{"match_id": 9003, "kills": 1}],
                {"stale": True},
            ),
        )
        self.assertEqual(
            self.store.get_match(123, 9003)["remote_summary"]["kills"],
            5,
        )

    def test_local_unassigned_match_merges_when_remote_identity_arrives(self):
        self.store.upsert_local(0, 9004, {"local_note": "GSI"})
        self.store.upsert_local(123, 9004, {"hero": "npc_dota_hero_axe"})

        matches = self.store.list_matches(123)
        self.assertEqual(len(matches), 1)
        record = self.store.get_match(123, 9004)
        self.assertEqual(record["local_data"]["local_note"], "GSI")
        self.assertEqual(record["local_data"]["hero"], "npc_dota_hero_axe")

    def test_local_capture_is_sparse_and_does_not_persist_auth_or_steamid(self):
        state = {
            "auth": {"token": "private-token"},
            "map": {
                "matchid": 9005,
                "clock_time": 65,
                "game_state": "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS",
                "radiant_score": 2,
                "dire_score": 1,
            },
            "player": {
                "steamid": str(match_history.STEAM_ID64_BASE + 123),
                "kills": 2,
                "deaths": 1,
                "assists": 4,
            },
            "hero": {"name": "npc_dota_hero_axe"},
        }
        with patch.dict(match_history._last_capture, {}, clear=True):
            self.assertTrue(match_history.capture_gsi_state(state, store=self.store))
            state["map"]["clock_time"] = 66
            self.assertFalse(match_history.capture_gsi_state(state, store=self.store))

        record = self.store.get_match(123, 9005)
        self.assertEqual(record["local_data"]["player"]["kills"], 2)
        self.assertNotIn("steamid", record["local_data"])
        self.assertNotIn("auth", record["local_data"])
        self.assertNotIn("private-token", str(record["local_data"]))
        facts = match_history.format_match_facts(record, 123)
        self.assertIn("матч ещё не завершён", facts)
        self.assertNotIn("Длительность:", facts)

    def test_match_report_does_not_include_account_or_player_names(self):
        record = {
            "match_id": "9006",
            "remote_summary": {
                "player_slot": 0,
                "hero_id": 1,
                "kills": 5,
                "deaths": 2,
                "assists": 8,
                "duration": 1800,
                "radiant_win": True,
            },
            "remote_detail": {
                "duration": 1800,
                "radiant_win": True,
                "players": [{
                    "account_id": 123,
                    "personaname": "Player Private Name",
                    "player_slot": 0,
                    "hero_id": 1,
                    "kills": 5,
                    "deaths": 2,
                    "assists": 8,
                }],
            },
            "local_data": {},
        }

        prompt = match_history.build_match_report(record, 123)

        self.assertIn("Результат: победа", prompt)
        self.assertIn("Убийства: 5", prompt)
        self.assertNotIn("Player Private Name", prompt)
        self.assertNotIn("123", prompt)


if __name__ == "__main__":
    unittest.main()
