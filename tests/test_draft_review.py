import unittest

from draft_review import (
    format_match_draft_review,
    load_match_draft_review,
)


def full_match():
    players = []
    for slot, hero_id in enumerate(range(1, 11)):
        players.append(
            {
                "account_id": 123 if slot == 0 else 0,
                "player_slot": slot if slot < 5 else 128 + slot - 5,
                "hero_id": hero_id,
                "kills": 4,
                "deaths": 3,
                "assists": 8,
            }
        )
    return {
        "match_id": 777,
        "remote_summary": {"player_slot": 0, "radiant_win": True},
        "remote_detail": {
            "players": players,
            "radiant_win": True,
            "patch": 42,
        },
        "local_data": {},
    }


class DraftReviewTests(unittest.TestCase):
    def test_reports_match_result_and_historical_samples_without_causal_claims(self):
        record = full_match()
        matchups = {
            hero_id: [
                {"hero_id": enemy_id, "games": 200, "wins": 120}
                for enemy_id in range(6, 11)
            ]
            for hero_id in range(1, 6)
        }

        report = format_match_draft_review(
            record,
            123,
            matchup_data=matchups,
        )

        self.assertIn("Твоя команда: Radiant", report)
        self.assertIn("победила Radiant", report)
        self.assertIn("120/200 (60.0%; 95% ДИ", report)
        self.assertIn("один исход матча", report)
        self.assertIn("не доказывают, что контрпик сработал", report)

    def test_missing_pick_or_team_side_never_gets_filled_in(self):
        record = full_match()
        record["remote_detail"]["players"].pop()

        report = format_match_draft_review(
            record,
            123,
            matchup_data={1: [{"hero_id": 6, "games": 100, "wins": 80}]},
        )

        self.assertIn("нет полного состава 5 на 5", report)
        self.assertIn("не дополняются предположениями", report)
        self.assertNotIn("80/100", report)

    def test_api_unavailable_returns_available_match_facts_and_limitation(self):
        record = full_match()
        requested = []

        def fake_get_json(url, **_kwargs):
            requested.append(url)
            return None, {"error": "API unavailable"}

        report, meta = load_match_draft_review(
            123,
            777,
            get_details=lambda *_args: (record, {"cached": True}),
            get_json=fake_get_json,
        )

        self.assertEqual(len(requested), 5)
        self.assertIn("Фактический результат", report)
        self.assertIn("OpenDota не предоставил статистику матчапов: API unavailable", report)
        self.assertEqual(meta, {"cached": True})

    def test_fetches_cached_matchup_aggregates_for_each_ally(self):
        record = full_match()
        requested = []

        def fake_get_json(url, **_kwargs):
            requested.append(url)
            hero_id = int(url.split("/heroes/")[1].split("/")[0])
            rows = (
                [{"hero_id": 6, "games": 100, "wins": 40}]
                if hero_id == 1
                else []
            )
            return rows, {"stale": True}

        report, _meta = load_match_draft_review(
            123,
            777,
            get_details=lambda *_args: (record, {}),
            get_json=fake_get_json,
        )

        self.assertEqual(len(requested), 5)
        self.assertTrue(all("/heroes/" in url and "/matchups" in url for url in requested))
        self.assertIn("40/100 (40.0%; 95% ДИ", report)
        self.assertIn("Часть статистики взята из кеша", report)


if __name__ == "__main__":
    unittest.main()
