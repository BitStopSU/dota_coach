"""Cautious post-match draft review using OpenDota matchup aggregates."""

from __future__ import annotations

import math

import api_client
import data_files
import match_history


MATCHUPS_TTL = 24 * 60 * 60


def _integer(value):
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _hero_name(hero_id):
    for hero in data_files.heroes().values():
        if isinstance(hero, dict) and _integer(hero.get("id")) == hero_id:
            return hero.get("localized_name") or f"герой #{hero_id}"
    return f"герой #{hero_id}"


def _match_context(record, account_id):
    detail = record.get("remote_detail") or {}
    summary = record.get("remote_summary") or {}
    players = detail.get("players")
    if not isinstance(players, list):
        return None, "OpenDota не предоставил список игроков матча."

    normalized = []
    for player in players:
        if not isinstance(player, dict):
            continue
        slot = _integer(player.get("player_slot"))
        hero_id = _integer(player.get("hero_id"))
        if slot is None or hero_id is None or hero_id <= 0:
            continue
        normalized.append({**player, "player_slot": slot, "hero_id": hero_id})

    radiant = [player for player in normalized if 0 <= player["player_slot"] < 128]
    dire = [player for player in normalized if 128 <= player["player_slot"] < 256]
    if (
        len(radiant) != 5
        or len(dire) != 5
        or len({player["player_slot"] for player in radiant}) != 5
        or len({player["player_slot"] for player in dire}) != 5
    ):
        return None, (
            "В данных OpenDota нет полного состава 5 на 5; "
            "анализ матчапов пропущен."
        )

    selected_slot = _integer(summary.get("player_slot"))
    local_player = (record.get("local_data") or {}).get("player") or {}
    if selected_slot is None:
        selected_slot = _integer(local_player.get("player_slot"))
    selected_player = None
    for player in normalized:
        if (
            player.get("account_id") is not None
            and _integer(player.get("account_id")) == _integer(account_id)
        ):
            selected_player = player
            break
    if selected_player is None and selected_slot is not None:
        selected_player = next(
            (player for player in normalized if player["player_slot"] == selected_slot),
            None,
        )
    if selected_player is None:
        return None, (
            "Не удалось уверенно определить сторону твоей команды; "
            "анализ матчапов пропущен."
        )

    radiant_win = match_history.parse_boolean(detail.get("radiant_win"))
    if radiant_win is None:
        radiant_win = match_history.parse_boolean(summary.get("radiant_win"))
    return {
        "radiant": sorted(radiant, key=lambda player: player["player_slot"]),
        "dire": sorted(dire, key=lambda player: player["player_slot"]),
        "user_side": "Radiant" if selected_player["player_slot"] < 128 else "Dire",
        "radiant_win": radiant_win,
        "patch": detail.get("patch") or summary.get("patch"),
        "match_id": record.get("match_id"),
    }, ""


def _wilson_interval(wins, games):
    if games <= 0 or wins < 0 or wins > games:
        return None
    z = 1.959963984540054
    proportion = wins / games
    denominator = 1 + z * z / games
    center = (proportion + z * z / (2 * games)) / denominator
    margin = (
        z
        * math.sqrt(
            proportion * (1 - proportion) / games
            + z * z / (4 * games * games)
        )
        / denominator
    )
    return max(0.0, center - margin), min(1.0, center + margin)


def _matchup_rows(payload):
    if not isinstance(payload, list):
        return {}
    result = {}
    for row in payload:
        if not isinstance(row, dict):
            continue
        hero_id = _integer(row.get("hero_id"))
        games = _integer(row.get("games"))
        wins = _integer(row.get("wins"))
        if (
            hero_id is None
            or games is None
            or wins is None
            or games <= 0
            or wins < 0
            or wins > games
        ):
            continue
        result[hero_id] = (wins, games)
    return result


def format_match_draft_review(record, account_id, matchup_data=None, matchup_meta=None):
    """Render the actual match and historical pairs without causal claims."""
    context, error = _match_context(record, account_id)
    if context is None:
        return (
            f"Анализ драфта матча #{record.get('match_id')}\n"
            f"{error}\n"
            "Неполные пики не дополняются предположениями."
        )

    matchup_data = matchup_data or {}
    matchup_meta = matchup_meta or {}
    radiant, dire = context["radiant"], context["dire"]
    own_team = radiant if context["user_side"] == "Radiant" else dire
    enemy_team = dire if context["user_side"] == "Radiant" else radiant
    lines = [
        f"Анализ драфта матча #{context['match_id']}",
        f"Твоя команда: {context['user_side']}; патч OpenDota: "
        f"{context['patch'] if context['patch'] is not None else 'не указан'}.",
        "Состав Radiant: " + ", ".join(_hero_name(p["hero_id"]) for p in radiant),
        "Состав Dire: " + ", ".join(_hero_name(p["hero_id"]) for p in dire),
    ]

    if context["radiant_win"] is not None:
        winner = "Radiant" if context["radiant_win"] else "Dire"
        lines.append(
            f"Фактический результат: победила {winner}; "
            f"твоя команда {'выиграла' if winner == context['user_side'] else 'проиграла'}."
        )
    else:
        lines.append("Фактический результат: OpenDota не указал победителя.")

    lines.append("")
    lines.append(
        "Реальные показатели матча (K/D/A; описывают только эту игру):"
    )
    for player in own_team:
        kda = [
            _integer(player.get(field))
            for field in ("kills", "deaths", "assists")
        ]
        if all(value is not None for value in kda):
            lines.append(
                f"- {_hero_name(player['hero_id'])}: "
                f"{kda[0]}/{kda[1]}/{kda[2]}"
            )
        else:
            lines.append(f"- {_hero_name(player['hero_id'])}: K/D/A нет в ответе API")

    lines.extend(
        (
            "",
            "Исторические матчапы OpenDota для выбранных союзных героев:",
            "Показаны победы/игры и 95% интервал Уилсона; это агрегат прошлых матчей, "
            "не оценка причинности для одной игры.",
        )
    )
    any_matchup = False
    for ally in own_team:
        own_data = _matchup_rows(matchup_data.get(ally["hero_id"]))
        for enemy in enemy_team:
            sample = own_data.get(enemy["hero_id"])
            if sample is None:
                lines.append(
                    f"- {_hero_name(ally['hero_id'])} vs "
                    f"{_hero_name(enemy['hero_id'])}: статистика недоступна."
                )
                continue
            wins, games = sample
            interval = _wilson_interval(wins, games)
            rate = 100 * wins / games
            low, high = (100 * value for value in interval)
            if low > 50:
                interpretation = "исторически выше 50%"
            elif high < 50:
                interpretation = "исторически ниже 50%"
            else:
                interpretation = "неопределённо относительно 50%"
            lines.append(
                f"- {_hero_name(ally['hero_id'])} vs {_hero_name(enemy['hero_id'])}: "
                f"{wins}/{games} ({rate:.1f}%; 95% ДИ "
                f"{low:.1f}–{high:.1f}%; {interpretation})."
            )
            any_matchup = True

    if not any_matchup:
        errors = [
            value.get("error") or ("офлайн-кеш пуст" if value.get("offline") else "")
            for value in matchup_meta.values()
            if isinstance(value, dict)
        ]
        reason = next((error for error in errors if error), "данные матчапов не вернулись")
        lines.append(f"OpenDota не предоставил статистику матчапов: {reason}.")
    elif any(
        isinstance(meta, dict) and meta.get("stale")
        for meta in matchup_meta.values()
    ):
        lines.append(
            "Часть статистики взята из кеша; её актуальность не подтверждена."
        )

    lines.extend(
        (
            "",
            "Вывод: один исход матча и индивидуальный K/D/A не доказывают, что "
            "контрпик сработал или не сработал. Матчап-агрегаты могут смешивать "
            "разные патчи и уровни игры; они описывают тенденцию, а не гарантируют "
            "результат. Интервалы не скорректированы для множественных сравнений. "
            "Для надёжной причинной оценки нужна большая сопоставимая выборка.",
        )
    )
    return "\n".join(lines)


def load_match_draft_review(account_id, match_id, get_details=None, get_json=None):
    """Load one match and cached OpenDota matchup aggregates for its own team."""
    get_details = get_details or match_history.get_match_details
    get_json = get_json or api_client.get_json
    record, detail_meta = get_details(account_id, match_id)
    context, error = _match_context(record, account_id)
    if context is None:
        return format_match_draft_review(record, account_id), detail_meta

    own_team = (
        context["radiant"]
        if context["user_side"] == "Radiant"
        else context["dire"]
    )
    matchup_data = {}
    matchup_meta = {}
    for player in own_team:
        hero_id = player["hero_id"]
        url = f"{match_history.OPEN_DOTA_API}/heroes/{hero_id}/matchups"
        payload, meta = get_json(
            url,
            ttl=MATCHUPS_TTL,
            timeout=10,
            retries=0,
        )
        matchup_data[hero_id] = payload
        matchup_meta[hero_id] = meta if isinstance(meta, dict) else {}

    return (
        format_match_draft_review(
            record,
            account_id,
            matchup_data=matchup_data,
            matchup_meta=matchup_meta,
        ),
        detail_meta,
    )
