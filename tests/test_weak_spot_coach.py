import unittest

from weak_spot_coach import analyze_weak_spots


def match(match_id, deaths, *, lane_role=1, hero_id=1, duration=1800):
    return {
        "match_id": match_id,
        "updated_at": 1_700_000_000 + match_id,
        "remote_summary": {
            "match_id": match_id,
            "duration": duration,
            "start_time": 1_700_000_000 + match_id,
            "player_slot": 0,
        },
        "remote_detail": {
            "duration": duration,
            "patch": 42,
            "players": [
                {
                    "account_id": 123,
                    "player_slot": 0,
                    "hero_id": hero_id,
                    "lane_role": lane_role,
                    "deaths": deaths,
                }
            ],
        },
        "local_data": {},
    }


class WeakSpotCoachTests(unittest.TestCase):
    def test_reports_repeated_same_hero_and_role_change_with_sample_and_exercise(self):
        records = [
            match(6, 8),
            match(5, 8),
            match(4, 5),
            match(3, 3),
            match(2, 4),
            match(1, 3),
        ]

        report = analyze_weak_spots(records, 123)

        self.assertIn("2/3 последних матчей", report)
        self.assertIn("база: 3 матча", report)
        self.assertIn("Упражнение на следующие 3 игры", report)
        self.assertIn("не делает выводов о смертях до 10-й минуты", report)

    def test_insufficient_matches_and_missing_role_do_not_create_a_claim(self):
        records = [match(3, 9), match(2, 8), match(1, 3)]

        report = analyze_weak_spots(records, 123)

        self.assertIn("Пока нет подтверждённого повторяющегося сигнала", report)
        self.assertIn("минимум 6", report)
        self.assertNotIn("Повторяющийся сигнал:", report)

        missing_role = [match(i, deaths, lane_role=None) for i, deaths in enumerate(range(8, 2, -1), 1)]
        report = analyze_weak_spots(missing_role, 123)
        self.assertIn("Пригодные завершённые матчи", report)
        self.assertNotIn("Повторяющийся сигнал:", report)

    def test_uses_selected_account_and_rejects_invalid_duration(self):
        record = match(1, 99)
        record["remote_detail"]["players"][0]["account_id"] = 456
        record["remote_summary"]["duration"] = 0
        record["remote_detail"]["duration"] = 0

        report = analyze_weak_spots([record], 123)

        self.assertIn("Пригодные завершённые матчи", report)
        self.assertNotIn("Повторяющийся сигнал:", report)


if __name__ == "__main__":
    unittest.main()
