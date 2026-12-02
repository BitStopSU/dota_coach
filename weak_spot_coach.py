"""Evidence-only coaching signals from completed OpenDota match records."""

from __future__ import annotations

import math
import statistics

import data_files


MIN_MATCHES = 6
BASELINE_MATCHES = 3
RECENT_MATCHES = 3
REPEAT_MATCHES = 2
DEATHS_PER_TEN_MINUTE_DELTA = 1.0
MAX_MATCHES_PER_GROUP = 12

LANE_ROLE_LABELS = {
    1: "безопасная линия",
    2: "мид",
    3: "сложная линия",
    4: "лес",
}


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _same_id(left, right):
    try:
        return int(left) == int(right)
    except (TypeError, ValueError, OverflowError):
        return str(left or "") == str(right or "")


def _selected_player(record, account_id):
    summary = record.get("remote_summary") or {}
    detail = record.get("remote_detail") or {}
    local = record.get("local_data") or {}
    players = detail.get("players")

    if isinstance(players, list):
        for player in players:
            if (
                isinstance(player, dict)
                and player.get("account_id") is not None
                and _same_id(player["account_id"], account_id)
            ):
                return player

        slot = summary.get("player_slot")
        if slot is None:
            slot = (local.get("player") or {}).get("player_slot")
        if slot is not None:
            for player in players:
                if (
                    isinstance(player, dict)
                    and player.get("player_slot") is not None
                    and _same_id(player["player_slot"], slot)
                ):
                    return player

    local_player = local.get("player")
    if isinstance(local_player, dict) and local_player:
        return local_player
    if summary:
        return summary
    return {}


def _hero_key(player):
    hero_id = player.get("hero_id")
    if hero_id is not None:
        try:
            return f"id:{int(hero_id)}"
        except (TypeError, ValueError, OverflowError):
            pass
    hero = player.get("hero_name") or player.get("hero")
    if isinstance(hero, str):
        hero = hero.strip()
        if hero.startswith("npc_dota_hero_"):
            hero = hero[len("npc_dota_hero_"):].replace("_", " ")
        if hero:
            return f"name:{hero.casefold()}"
    return None


def _hero_label(hero_key):
    if hero_key.startswith("id:"):
        hero_id = hero_key[3:]
        for hero in data_files.heroes().values():
            if isinstance(hero, dict) and str(hero.get("id")) == hero_id:
                return hero.get("localized_name") or f"герой #{hero_id}"
        return f"герой #{hero_id}"
    return hero_key[5:].title()


def _lane_role(player):
    value = player.get("lane_role")
    try:
        lane_role = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return lane_role if lane_role in LANE_ROLE_LABELS else None


def _metric_row(record, account_id):
    summary = record.get("remote_summary") or {}
    detail = record.get("remote_detail") or {}
    local = record.get("local_data") or {}
    player = _selected_player(record, account_id)

    duration = detail.get("duration") or summary.get("duration")
    if duration is None and local.get("is_final"):
        duration = local.get("duration")
    duration = _number(duration)
    deaths = _number(player.get("deaths"))
    hero_key = _hero_key(player)
    lane_role = _lane_role(player)
    patch = detail.get("patch")
    if patch is None:
        patch = summary.get("patch")
    try:
        patch = int(patch)
    except (TypeError, ValueError, OverflowError):
        patch = None
    if (
        not duration
        or deaths is None
        or not hero_key
        or lane_role is None
        or patch is None
        or patch <= 0
    ):
        return None

    match_id = record.get("match_id")
    if match_id is None:
        return None
    return {
        "match_id": str(match_id),
        "hero_key": hero_key,
        "lane_role": lane_role,
        "patch": patch,
        "deaths_per_ten": deaths * 600 / duration,
        "start_time": _number(
            summary.get("start_time")
            or detail.get("start_time")
            or record.get("updated_at")
        ) or 0,
    }


def _extract_hero_lane_role(records, account_id):
    groups = {}
    seen_matches = set()
    usable = 0
    for record in records or ():
        if not isinstance(record, dict):
            continue
        metric = _metric_row(record, account_id)
        if metric is None or metric["match_id"] in seen_matches:
            continue
        seen_matches.add(metric["match_id"])
        usable += 1
        key = (metric["hero_key"], metric["lane_role"], metric["patch"])
        groups.setdefault(key, []).append(metric)

    for matches in groups.values():
        matches.sort(key=lambda row: row["start_time"], reverse=True)
        del matches[MAX_MATCHES_PER_GROUP:]
    return groups, usable


def analyze_weak_spots(records, account_id):
    """Return local, privacy-preserving coaching text with explicit evidence."""
    groups, usable = _extract_hero_lane_role(records, account_id)
    findings = []

    for (hero_key, lane_role, patch), matches in groups.items():
        if len(matches) < MIN_MATCHES:
            continue
        recent = matches[:RECENT_MATCHES]
        baseline = matches[
            RECENT_MATCHES:RECENT_MATCHES + BASELINE_MATCHES
        ]
        if len(recent) < RECENT_MATCHES or len(baseline) < BASELINE_MATCHES:
            continue
        baseline_median = statistics.median(
            match["deaths_per_ten"] for match in baseline
        )
        threshold = baseline_median + DEATHS_PER_TEN_MINUTE_DELTA
        elevated = [
            match for match in recent
            if match["deaths_per_ten"] >= threshold
        ]
        if len(elevated) < REPEAT_MATCHES:
            continue
        findings.append(
            {
                "hero_key": hero_key,
                "lane_role": lane_role,
                "patch": patch,
                "baseline_median": baseline_median,
                "threshold": threshold,
                "elevated": elevated,
                "recent": recent,
                "baseline_count": len(baseline),
            }
        )

    findings.sort(key=lambda finding: len(finding["elevated"]), reverse=True)
    lines = [
        "Тренер слабых мест — локальный разбор измеримых повторов",
        f"Пригодные завершённые матчи с длительностью, героем, ролью линии и патчем: {usable}.",
        "Сравнение выполняется только с твоими более ранними матчами на том же герое, линии и патче; "
        "это сигнал для проверки, а не оценка нормы или доказательство ошибки.",
        "",
    ]

    if not findings:
        lines.extend(
            (
                "Пока нет подтверждённого повторяющегося сигнала по смертям.",
                "Для него нужны минимум 6 завершённых матчей на одном герое и линии, "
                "с длительностью, lane_role и номером патча в данных OpenDota.",
                "По агрегированной статистике нельзя проверить смерти до 10-й минуты "
                "или время покупки BKB; сырые .dem и временные события не анализируются.",
            )
        )
        return "\n".join(lines)

    for finding in findings[:3]:
        values = ", ".join(
            f"{match['deaths_per_ten']:.1f}"
            for match in finding["recent"]
        )
        lines.extend(
            (
                f"Повторяющийся сигнал: {_hero_label(finding['hero_key'])}, "
                f"{LANE_ROLE_LABELS[finding['lane_role']]}, "
                f"патч OpenDota #{finding['patch']}",
                f"В {len(finding['elevated'])}/{len(finding['recent'])} последних матчей "
                f"смертей за 10 минут было не менее чем на "
                f"{DEATHS_PER_TEN_MINUTE_DELTA:.0f} выше твоей более ранней медианы "
                f"{finding['baseline_median']:.1f}/10 мин "
                f"(база: {finding['baseline_count']} матча).",
                f"Последние значения смертей/10 мин: {values}.",
                "Упражнение на следующие 3 игры: перед входом в реку или вражескую "
                "территорию проверь миникарту и ближайших союзников; после игры вручную "
                "отметь время каждой смерти и наличие обзора/поддержки, затем сравни "
                "фактическую причину, а не только счётчик.",
                "",
            )
        )

    lines.append(
        "Ограничение: эти данные не содержат надёжной временной шкалы смертей "
        "и покупок, поэтому тренер не делает выводов о смертях до 10-й минуты "
        "или позднем BKB."
    )
    return "\n".join(lines)
