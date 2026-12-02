import unittest

import event_timers


def timers_at(clock, **map_fields):
    state = {"map": {"clock_time": clock, **map_fields}}
    return event_timers.get_event_timers(
        state, event_timers.RoshanTimerTracker(), limit=20
    )


def by_key(timers, key):
    return next(timer for timer in timers if timer["key"] == key)


class EventTimerTests(unittest.TestCase):
    def test_patch_742_rune_intervals(self):
        at_start = timers_at(0)
        self.assertEqual(by_key(at_start, "bounty")["seconds_until"], 0)
        self.assertEqual(by_key(at_start, "power")["seconds_until"], 360)
        self.assertEqual(by_key(at_start, "water")["seconds_until"], 120)
        self.assertEqual(by_key(at_start, "shrine")["seconds_until"], 420)
        self.assertEqual(by_key(at_start, "bounty")["label"], "Руна богатства")

        at_three_minutes = timers_at(180)
        self.assertEqual(by_key(at_three_minutes, "bounty")["seconds_until"], 60)
        at_four_minutes = timers_at(240)
        self.assertEqual(by_key(at_four_minutes, "bounty")["seconds_until"], 0)

        after_bounty = timers_at(241)
        self.assertEqual(by_key(after_bounty, "bounty")["seconds_until"], 239)
        self.assertNotIn("water", {timer["key"] for timer in after_bounty})
        self.assertNotIn("wisdom", {timer["key"] for timer in after_bounty})

    def test_power_water_and_shrine_next_spawns(self):
        at_power_spawn = timers_at(360)
        self.assertEqual(by_key(at_power_spawn, "power")["seconds_until"], 0)
        self.assertEqual(by_key(at_power_spawn, "shrine")["seconds_until"], 60)

        at_second_water = timers_at(240)
        self.assertEqual(by_key(at_second_water, "water")["seconds_until"], 0)
        after_last_water = timers_at(241)
        self.assertNotIn("water", {timer["key"] for timer in after_last_water})
        at_second_shrine = timers_at(840)
        self.assertEqual(by_key(at_second_shrine, "shrine")["seconds_until"], 0)

    def test_stack_and_pull_reminders_are_explicitly_approximate(self):
        timers = timers_at(52)
        stack = by_key(timers, "stack")
        pull = by_key(timers, "pull")

        self.assertEqual(stack["seconds_until"], 1)
        self.assertTrue(stack["approximate"])
        self.assertIn("зависит от лагеря", stack["text"])
        self.assertEqual(pull["seconds_until"], 8)
        self.assertTrue(pull["approximate"])
        self.assertIn("зависит от линии и лагеря", pull["text"])

    def test_stack_window_and_creep_wave_at_boundary(self):
        timers = timers_at(53)
        self.assertEqual(by_key(timers, "stack")["seconds_until"], 0)
        self.assertEqual(by_key(timers, "pull")["seconds_until"], 7)
        at_wave = timers_at(60)
        self.assertEqual(by_key(at_wave, "pull")["seconds_until"], 0)

    def test_bounty_start_is_counted_down_during_pregame(self):
        bounty = by_key(timers_at(-45), "bounty")
        self.assertEqual(bounty["seconds_until"], 45)
        self.assertNotIn("stack", {timer["key"] for timer in timers_at(-45)})
        self.assertNotIn("pull", {timer["key"] for timer in timers_at(-45)})

    def test_missing_clock_returns_no_guessed_timers(self):
        self.assertEqual(event_timers.get_event_timers({"map": {}}), [])
        self.assertEqual(event_timers.get_event_timers({}), [])

    def test_roshan_uses_gsi_timer_when_present(self):
        tracker = event_timers.RoshanTimerTracker()
        result = event_timers.get_event_timers(
            {"map": {
                "clock_time": 600,
                "roshan_state": "respawning",
                "roshan_state_timer": "2:30",
            }},
            tracker,
            limit=20,
        )

        roshan = by_key(result, "roshan")
        self.assertEqual(roshan["seconds_until"], 150)
        self.assertFalse(roshan["approximate"])
        self.assertIn("таймер GSI", roshan["text"])

    def test_roshan_estimate_requires_observed_alive_to_dead_transition(self):
        tracker = event_timers.RoshanTimerTracker()
        tracker.observe({"map": {"roshan_state": "alive"}}, 600)
        result = tracker.observe({"map": {"roshan_state": "dead"}}, 601)
        self.assertIn("7:00–10:00", result["text"])
        self.assertIn("оценка по патчу", result["text"])

        unobserved = event_timers.RoshanTimerTracker().observe(
            {"map": {"roshan_state": "dead"}}, 900
        )
        self.assertIn("время убийства неизвестно", unobserved["text"])

    def test_roshan_respawn_range_decreases_per_death_in_patch_742(self):
        for kills, expected in (
            (1, "7:00–10:00"),
            (2, "6:00–9:00"),
            (5, "5:00–6:00"),
            (6, "5:00–5:00"),
        ):
            with self.subTest(kills=kills):
                tracker = event_timers.RoshanTimerTracker()
                tracker.observe({"map": {"roshan_state": "alive"}}, 600)
                result = tracker.observe(
                    {"map": {
                        "roshan_state": "dead",
                        "roshan_kill": kills,
                    }},
                    601,
                )
                self.assertIn(expected, result["text"])


if __name__ == "__main__":
    unittest.main()
