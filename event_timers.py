"""Offline Dota 2 event reminders; spawn schedules are patch-sensitive."""

import math


TIMING_PATCH = "7.42"

# Liquipedia's current pages list 240 seconds for Bounty and a 7.42 Roshan
# reduction of one minute per death, down to five minutes.
# Source pages are linked in README.md.
_RECURRING_EVENTS = (
    ("bounty", "Руна богатства", 0, 240),
    ("power", "Силовая руна", 360, 120),
    ("shrine", "Святилище мудрости", 420, 420),
)
_WATER_RUNES = (120, 240)


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clock_seconds(state):
    if not isinstance(state, dict):
        return None
    map_data = state.get("map")
    if not isinstance(map_data, dict):
        return None
    value = _number(map_data.get("clock_time"))
    if value is None:
        return None
    return int(value)


def _next_recurring_time(now, first, interval):
    if now <= first:
        return first
    count = math.ceil((now - first) / interval)
    return first + count * interval


def _format_clock(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def format_countdown(seconds):
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} сек"
    return f"{seconds // 60}:{seconds % 60:02d}"


def _event(key, label, clock_time, now, approximate=False, note=""):
    seconds_until = max(0, clock_time - now)
    when = "сейчас" if seconds_until == 0 else f"через {format_countdown(seconds_until)}"
    text = f"{label}: {when}"
    if note:
        text += f" — {note}"
    return {
        "key": key,
        "label": label,
        "clock_time": clock_time,
        "seconds_until": seconds_until,
        "approximate": approximate,
        "text": text,
    }


def _next_stack_window(now):
    minute = now // 60
    second = now % 60
    if 53 <= second <= 55:
        return now
    if second < 53:
        return minute * 60 + 53
    return (minute + 1) * 60 + 53


def _next_water_rune(now):
    return next((spawn for spawn in _WATER_RUNES if spawn >= now), None)


def _duration_seconds(value):
    number = _number(value)
    if number is not None:
        return max(0, int(number))
    if not isinstance(value, str):
        return None
    parts = value.strip().split(":")
    try:
        if len(parts) == 2:
            minutes, seconds = (int(part) for part in parts)
            if 0 <= seconds < 60:
                return minutes * 60 + seconds
        elif len(parts) == 3:
            hours, minutes, seconds = (int(part) for part in parts)
            if 0 <= minutes < 60 and 0 <= seconds < 60:
                return hours * 3600 + minutes * 60 + seconds
    except ValueError:
        return None
    return None


def _roshan_state(value):
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    if value in ("alive", "respawned", "1"):
        return "alive"
    if value in ("dead", "respawning", "maybe", "0"):
        return "dead"
    return None


class RoshanTimerTracker:
    """Estimate a respawn window only after observing a confirmed death."""

    def __init__(self):
        self._last_clock = None
        self._last_state = None
        self._death_clock = None
        self._death_count = 0

    def reset(self):
        self._last_clock = None
        self._last_state = None
        self._death_clock = None
        self._death_count = 0

    def observe(self, state, clock):
        map_data = state.get("map") if isinstance(state, dict) else None
        if not isinstance(map_data, dict):
            return None

        if self._last_clock is not None and clock < self._last_clock - 30:
            self.reset()

        current_state = _roshan_state(map_data.get("roshan_state"))
        raw_kills = _number(map_data.get("roshan_kill"))
        kills = int(raw_kills) if raw_kills is not None and raw_kills >= 0 else None
        if current_state == "alive":
            self._last_state = "alive"
            if kills is not None:
                self._death_count = max(self._death_count, kills)
            self._death_clock = None
            self._last_clock = clock
            return {
                "key": "roshan",
                "seconds_until": 0,
                "text": "Рошан: жив по данным GSI.",
            }

        if current_state != "dead":
            self._last_clock = clock
            return None

        if self._last_state == "alive":
            self._death_clock = clock
            self._death_count = (
                kills if kills is not None and kills > 0
                else self._death_count + 1
            )
        elif kills is not None and kills > self._death_count:
            self._death_count = kills
            self._death_clock = clock

        self._last_state = "dead"
        self._last_clock = clock
        if self._death_clock is None or self._death_count <= 0:
            return {
                "key": "roshan",
                "seconds_until": 0,
                "text": "Рошан убит; время убийства неизвестно, жду таймер GSI.",
            }

        elapsed = max(0, clock - self._death_clock)
        reduction = self._death_count * 60
        earliest = max(5 * 60, 8 * 60 - reduction)
        guaranteed = max(5 * 60, 11 * 60 - reduction)
        if elapsed < earliest:
            remaining_min = earliest - elapsed
            remaining_max = guaranteed - elapsed
            seconds_until = remaining_min
            text = (
                "Рошан может возродиться через "
                f"{format_countdown(remaining_min)}–{format_countdown(remaining_max)}"
                " (оценка по патчу; GSI не передал точный таймер)."
            )
        elif elapsed < guaranteed:
            seconds_until = 0
            text = (
                "Рошан может быть уже жив; гарантированное окно "
                f"закончится через {format_countdown(guaranteed - elapsed)}."
            )
        else:
            seconds_until = 0
            text = (
                "Расчётное окно возрождения Рошана прошло; "
                "проверь фактическое состояние в игре."
            )
        return {
            "key": "roshan",
            "seconds_until": seconds_until,
            "text": text,
        }


def get_event_timers(state, roshan_tracker=None, limit=7):
    """Return upcoming reminders from the match clock and available GSI fields."""
    now = _clock_seconds(state)
    if now is None:
        return []

    pregame = now < 0
    schedule_now = max(0, now)
    events = []
    for key, label, first, interval in _RECURRING_EVENTS:
        if pregame and first == 0:
            event_time = 0
            event_now = now
        else:
            event_time = _next_recurring_time(schedule_now, first, interval)
            event_now = schedule_now
        events.append(_event(key, label, event_time, event_now))

    water_time = _next_water_rune(schedule_now)
    if water_time is not None:
        events.append(_event("water", "Водная руна", water_time, schedule_now))

    if not pregame:
        stack_time = _next_stack_window(now)
        events.append(_event(
            "stack",
            "Стак нейтрального лагеря",
            stack_time,
            now,
            approximate=True,
            note="окно примерно :53–:55, зависит от лагеря",
        ))
        wave_time = ((now + 29) // 30) * 30
        events.append(_event(
            "pull",
            "Волна крипов для pull",
            wave_time,
            now,
            approximate=True,
            note="время pull зависит от линии и лагеря",
        ))

    if not pregame and roshan_tracker:
        map_data = state.get("map") or {}
        timer = None
        for key in ("roshan_state_timer", "roshan_respawn_timer", "roshan_timer"):
            if key in map_data:
                timer = _duration_seconds(map_data.get(key))
                if timer is not None:
                    break
        current_roshan_state = _roshan_state(map_data.get("roshan_state"))
        if timer is not None and current_roshan_state != "alive":
            events.append({
                "key": "roshan",
                "label": "Рошан",
                "clock_time": now + timer,
                "seconds_until": timer,
                "approximate": False,
                "text": (
                    "Рошан: возможное возрождение "
                    f"{'сейчас' if timer == 0 else 'через ' + format_countdown(timer)} "
                    "(таймер GSI)."
                ),
            })
            if current_roshan_state == "dead":
                roshan_tracker.observe(state, now)
        else:
            roshan_event = roshan_tracker.observe(state, now)
            if roshan_event:
                seconds_until = roshan_event.get("seconds_until", 0)
                events.append({
                    "key": roshan_event["key"],
                    "label": "Рошан",
                    "clock_time": now + seconds_until,
                    "seconds_until": seconds_until,
                    "approximate": "таймер GSI" not in roshan_event["text"],
                    "text": roshan_event["text"],
                })

    events.sort(key=lambda event: (event["seconds_until"], event["key"]))
    return events[:max(0, int(limit))]
