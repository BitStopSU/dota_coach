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
    def test_rune_schedule_marks_bounty_cadence_approximate(self):
        at_start = timers_at(0)
        self.assertEqual(by_key(at_start, "bounty")["seconds_until"], 0)
        self.assertEqual(by_key(at_start, "power")["seconds_until"], 360)
        self.assertEqual(by_key(at_start, "water")["seconds_until"], 120)
        self.assertEqual(by_key(at_start, "shrine")["seconds_until"], 420)
        self.assertEqual(by_key(at_start, "bounty")["label"], "Руна богатства")

        at_three_minutes = timers_at(180)
        self.assertEqual(by_key(at_three_minutes, "bounty")["seconds_until"], 0)
        self.assertTrue(by_key(at_three_minutes, "bounty")["approximate"])
        self.assertIn("может меняться с патчем", by_key(at_three_minutes, "bounty")["text"])
        at_four_minutes = timers_at(240)
        self.assertEqual(by_key(at_four_minutes, "bounty")["seconds_until"], 120)

        after_bounty = timers_at(241)
        self.assertEqual(by_key(after_bounty, "bounty")["seconds_until"], 119)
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

    def test_roshan_without_gsi_timer_is_never_estimated(self):
        tracker = event_timers.RoshanTimerTracker()
        tracker.observe({"map": {"roshan_state": "alive"}}, 600)
        result = tracker.observe({"map": {"roshan_state": "dead"}}, 601)
        self.assertIn("точный таймер GSI недоступен", result["text"])
        self.assertIn("не оцениваю", result["text"])

        unobserved = event_timers.RoshanTimerTracker().observe(
            {"map": {"roshan_state": "dead"}}, 900
        )
        self.assertIn("точный таймер GSI недоступен", unobserved["text"])

    def test_roshan_kill_count_never_creates_an_unsupported_estimate(self):
        for kills in (1, 2, 5, 6):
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
                self.assertIn("не оцениваю", result["text"])
                self.assertNotIn("7:00", result["text"])


if __name__ == "__main__":
    unittest.main()
