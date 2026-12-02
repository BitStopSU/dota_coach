"""Offline Dota 2 event reminders; spawn schedules are patch-sensitive."""

import math


_RECURRING_EVENTS = (
    ("bounty", "Руна богатства", 0, 180, True),
    ("power", "Силовая руна", 360, 120, False),
    ("shrine", "Святилище мудрости", 420, 420, False),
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
    """Track Roshan state without inventing a respawn time when GSI omits it."""

    def __init__(self):
        self._last_clock = None
        self._last_state = None

    def reset(self):
        self._last_clock = None
        self._last_state = None

    def observe(self, state, clock):
        map_data = state.get("map") if isinstance(state, dict) else None
        if not isinstance(map_data, dict):
            return None

        if self._last_clock is not None and clock < self._last_clock - 30:
            self.reset()

        current_state = _roshan_state(map_data.get("roshan_state"))
        if current_state == "alive":
            self._last_state = "alive"
            self._last_clock = clock
            return {
                "key": "roshan",
                "seconds_until": 0,
                "text": "Рошан: жив по данным GSI.",
            }

        if current_state != "dead":
            self._last_clock = clock
            return None

        observed_death = self._last_state == "alive"
        self._last_state = "dead"
        self._last_clock = clock
        return {
            "key": "roshan",
            "seconds_until": 0,
            "text": (
                "Рошан убит; точный таймер GSI недоступен, "
                "время возрождения не оцениваю."
                if observed_death
                else "Рошан мёртв; точный таймер GSI недоступен."
            ),
        }


def get_event_timers(state, roshan_tracker=None, limit=7):
    """Return upcoming reminders from the match clock and available GSI fields."""
    now = _clock_seconds(state)
    if now is None:
        return []

    pregame = now < 0
    schedule_now = max(0, now)
    events = []
    for key, label, first, interval, approximate in _RECURRING_EVENTS:
        if pregame and first == 0:
            event_time = 0
            event_now = now
        else:
            event_time = _next_recurring_time(schedule_now, first, interval)
            event_now = schedule_now
        events.append(
            _event(
                key,
                label,
                event_time,
                event_now,
                approximate=approximate,
                note=(
                    "примерно, расписание может меняться с патчем"
                    if key == "bounty" else ""
                ),
            )
        )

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
