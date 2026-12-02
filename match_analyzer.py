"""Сборка компактного описания матча и промпта для LLM."""

from __future__ import annotations

import time


SYSTEM_PROMPT = (
    "Ты опытный тренер по Dota 2. Даёшь короткие, конкретные советы по "
    "текущему матчу: следующие предметы, тайминги, риски и что делать в "
    "ближайшие 2 минуты. Без воды, списком, на русском языке."
)


def _hero(name):
    if not name:
        return "?"
    return name.replace("npc_dota_hero_", "").replace("_", " ").title()


def _item(name):
    if not name:
        return "?"
    return name.replace("item_", "").replace("_", " ").title()


def _items(block):
    result = []
    if not isinstance(block, dict):
        return result
    for value in block.values():
        if isinstance(value, dict):
            name = value.get("name", "")
            if name:
                result.append(_item(name))
    return result


def _mmss(seconds):
    seconds = int(seconds or 0)
    sign = "-" if seconds < 0 else ""
    seconds = abs(seconds)
    return f"{sign}{seconds // 60:02d}:{seconds % 60:02d}"


def summarize(state):
    """Человекочитаемая сводка состояния игры."""
    if not state:
        return ""

    map_data = state.get("map") or {}
    hero = state.get("hero") or {}
    player = state.get("player") or {}
    clock = map_data.get("clock_time", 0) or 0

    lines = [
        f"Время: {_mmss(clock)}",
        f"Мой герой: {_hero(hero.get('name'))}",
        f"Уровень: {hero.get('level', '?')}",
        f"HP: {hero.get('health', '?')}/{hero.get('max_health', '?')}",
        f"Мана: {hero.get('mana', '?')}/{hero.get('max_mana', '?')}",
        f"K/D/A: {player.get('kills', 0)}/{player.get('deaths', 0)}/{player.get('assists', 0)}",
        f"Золото: {player.get('gold', '?')} (net worth {player.get('net_worth', '?')})",
        f"Добивания/денаи: {player.get('last_hits', '?')}/{player.get('denies', '?')}",
        f"Мои предметы: {', '.join(_items(state.get('items')) or ['—'])}",
    ]

    players = state.get("players") or []
    if players:
        lines.append("")
        lines.append("Игроки:")
        for p in players:
            team = "Radiant" if (p.get("player_slot", 0) or 0) < 128 else "Dire"
            items = ", ".join(_items(p.get("items")) or ["—"])
            lines.append(
                f"- [{team}] {_hero(p.get('hero_name') or (p.get('hero') or {}).get('name'))}: "
                f"{p.get('kills', 0)}/{p.get('deaths', 0)}/{p.get('assists', 0)}, "
                f"NW {p.get('net_worth', '?')}, предметы: {items}"
            )

    return "\n".join(lines)


def build_prompt(state):
    summary = summarize(state)
    if not summary:
        return ""
    return (
        "Вот состояние моего матча в Dota 2:\n\n"
        f"{summary}\n\n"
        "Что мне делать в ближайшие 2 минуты? Какие следующие 1-2 предмета "
        "купить и чего опасаться? Ответь кратко и по делу."
    )


def snapshot(state):
    return {
        "taken_at": int(time.time()),
        "summary": summarize(state),
        "prompt": build_prompt(state),
    }
