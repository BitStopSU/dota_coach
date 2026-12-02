"""Local-first match history with optional OpenDota enrichment."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import api_client
import data_files
import paths

OPEN_DOTA_API = "https://api.opendota.com/api"
STEAM_ID64_BASE = 76561197960265728
HISTORY_TTL = 60 * 60
DETAIL_TTL = 60 * 60

_capture_lock = threading.Lock()
_last_capture = {}


def normalize_account_id(value):
    """Convert a Steam account ID or SteamID64 to OpenDota's account_id."""
    if isinstance(value, bool) or value is None:
        return None
    text = str(value).strip()
    if not text.isdecimal():
        return None

    account_id = int(text)
    if account_id >= STEAM_ID64_BASE:
        account_id -= STEAM_ID64_BASE
    if 0 < account_id <= 0xFFFFFFFF:
        return account_id
    return None


def _match_id(value):
    if isinstance(value, bool) or value is None:
        return None
    text = str(value).strip()
    return text if text.isdecimal() and int(text) > 0 else None


def _json_object(value):
    if not value:
        return {}
    try:
        result = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return result if isinstance(result, dict) else {}


def parse_boolean(value):
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("true", "yes", "1"):
            return True
        if normalized in ("false", "no", "0"):
            return False
    return None


def _merge_present(existing, update):
    merged = dict(existing)
    merged.update({
        key: value
        for key, value in update.items()
        if value is not None
    })
    return merged


class MatchHistoryStore:
    """SQLite store keyed by (account_id, match_id) to make sync idempotent."""

    def __init__(self, path=None):
        self.path = Path(path or paths.MATCH_HISTORY_DB)

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS matches (
                    account_id INTEGER NOT NULL,
                    match_id TEXT NOT NULL,
                    remote_summary_json TEXT NOT NULL DEFAULT '{}',
                    remote_detail_json TEXT NOT NULL DEFAULT '{}',
                    local_json TEXT NOT NULL DEFAULT '{}',
                    remote_fetched_at INTEGER,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    PRIMARY KEY (account_id, match_id)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS matches_by_start "
                "ON matches(account_id, updated_at)"
            )
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _record(row):
        if row is None:
            return None
        return {
            "account_id": int(row["account_id"]),
            "match_id": row["match_id"],
            "remote_summary": _json_object(row["remote_summary_json"]),
            "remote_detail": _json_object(row["remote_detail_json"]),
            "local_data": _json_object(row["local_json"]),
            "remote_fetched_at": row["remote_fetched_at"],
            "updated_at": row["updated_at"],
        }

    def get_match(self, account_id, match_id):
        match_id = _match_id(match_id)
        if not match_id:
            return None
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM matches
                WHERE account_id = ? AND match_id = ?
                """,
                (int(account_id), match_id),
            ).fetchone()
            if row is None and int(account_id) != 0:
                row = connection.execute(
                    "SELECT * FROM matches WHERE account_id = 0 AND match_id = ?",
                    (match_id,),
                ).fetchone()
        return self._record(row)

    def list_matches(self, account_id=0, limit=100):
        account_id = int(account_id or 0)
        limit = max(1, min(int(limit), 500))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM matches
                WHERE account_id = ? OR account_id = 0
                """,
                (account_id,),
            ).fetchall()
        records = [self._record(row) for row in rows]
        def sort_key(record):
            start_time = (
                record["remote_summary"].get("start_time")
                or record["remote_detail"].get("start_time")
                or record["updated_at"]
            )
            try:
                start_time = int(start_time)
            except (TypeError, ValueError):
                start_time = int(record["updated_at"])
            return start_time, int(record["updated_at"])

        records.sort(key=sort_key, reverse=True)
        return records[:limit]

    def upsert_local(self, account_id, match_id, local_data):
        match_id = _match_id(match_id)
        if not match_id or not isinstance(local_data, dict):
            return False
        account_id = int(account_id or 0)
        now = int(time.time())
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM matches
                WHERE account_id = ? AND match_id = ?
                """,
                (account_id, match_id),
            ).fetchone()
            unmatched = None
            if account_id:
                unmatched = connection.execute(
                    "SELECT * FROM matches WHERE account_id = 0 AND match_id = ?",
                    (match_id,),
                ).fetchone()
                if unmatched is not None:
                    connection.execute(
                        "DELETE FROM matches WHERE account_id = 0 AND match_id = ?",
                        (match_id,),
                    )

            existing = self._record(row)
            orphan = self._record(unmatched)
            remote_summary = existing["remote_summary"] if existing else {}
            remote_detail = existing["remote_detail"] if existing else {}
            merged_local = _merge_present(
                orphan["local_data"] if orphan else {},
                existing["local_data"] if existing else {},
            )
            merged_local = _merge_present(
                merged_local,
                local_data,
            )
            connection.execute(
                """
                INSERT INTO matches (
                    account_id, match_id, remote_summary_json,
                    remote_detail_json, local_json, remote_fetched_at,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id, match_id) DO UPDATE SET
                    local_json = excluded.local_json,
                    updated_at = excluded.updated_at
                """,
                (
                    account_id,
                    match_id,
                    json.dumps(remote_summary, ensure_ascii=False),
                    json.dumps(remote_detail, ensure_ascii=False),
                    json.dumps(merged_local, ensure_ascii=False),
                    (existing or orphan)["remote_fetched_at"]
                    if (existing or orphan) else None,
                    (existing or orphan)["updated_at"]
                    if (existing or orphan) else now,
                    now,
                ),
            )
        return True

    def merge_remote(self, account_id, match_id, payload, detail=False,
                     allow_overwrite=True):
        match_id = _match_id(match_id)
        if not match_id or not isinstance(payload, dict):
            return False
        account_id = int(account_id)
        now = int(time.time())
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM matches
                WHERE account_id = ? AND match_id = ?
                """,
                (account_id, match_id),
            ).fetchone()
            unmatched = None
            if account_id:
                unmatched = connection.execute(
                    "SELECT * FROM matches WHERE account_id = 0 AND match_id = ?",
                    (match_id,),
                ).fetchone()
                if unmatched is not None:
                    connection.execute(
                        "DELETE FROM matches WHERE account_id = 0 AND match_id = ?",
                        (match_id,),
                    )

            existing = self._record(row)
            orphan = self._record(unmatched)
            remote_summary = existing["remote_summary"] if existing else {}
            remote_detail = existing["remote_detail"] if existing else {}
            local_data = _merge_present(
                orphan["local_data"] if orphan else {},
                existing["local_data"] if existing else {},
            )
            current = remote_detail if detail else remote_summary
            if allow_overwrite or not current:
                merged = _merge_present(current, payload)
            else:
                merged = current
            if detail:
                remote_detail = merged
            else:
                remote_summary = merged
            fetched_at = now if allow_overwrite else (
                (existing or orphan)["remote_fetched_at"]
                if (existing or orphan) else None
            )
            connection.execute(
                """
                INSERT INTO matches (
                    account_id, match_id, remote_summary_json,
                    remote_detail_json, local_json, remote_fetched_at,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id, match_id) DO UPDATE SET
                    remote_summary_json = excluded.remote_summary_json,
                    remote_detail_json = excluded.remote_detail_json,
                    local_json = excluded.local_json,
                    remote_fetched_at = COALESCE(
                        excluded.remote_fetched_at,
                        matches.remote_fetched_at
                    ),
                    updated_at = excluded.updated_at
                """,
                (
                    account_id,
                    match_id,
                    json.dumps(remote_summary, ensure_ascii=False),
                    json.dumps(remote_detail, ensure_ascii=False),
                    json.dumps(local_data, ensure_ascii=False),
                    fetched_at,
                    (existing or orphan)["updated_at"]
                    if (existing or orphan) else now,
                    now,
                ),
            )
        return True


_default_store = MatchHistoryStore()


def _history_rows(account_id, limit, get_json):
    url = f"{OPEN_DOTA_API}/players/{account_id}/matches"
    return get_json(url, params={"limit": limit}, ttl=HISTORY_TTL, timeout=8)


def list_matches(account_id=0, limit=100, store=None):
    """List local and enriched matches without exposing the storage singleton."""
    account_id = normalize_account_id(account_id) if account_id else 0
    if account_id is None:
        raise ValueError("Некорректный account ID.")
    return (store or _default_store).list_matches(account_id, limit=limit)


def sync_player_history(account_id, limit=50, store=None, get_json=None):
    """Sync public OpenDota history without deleting local-only matches."""
    account_id = normalize_account_id(account_id)
    if account_id is None:
        raise ValueError("Укажи Steam account ID или 64-битный SteamID.")
    limit = max(1, min(int(limit), 100))
    store = store or _default_store
    get_json = get_json or api_client.get_json

    data, meta = _history_rows(account_id, limit, get_json)
    meta = meta if isinstance(meta, dict) else {}
    if data is None:
        return {
            "updated": 0,
            "stale": bool(meta.get("stale")),
            "error": meta.get("error") or (
                "OpenDota недоступен; сохранённая локальная история оставлена."
            ),
            "matches": store.list_matches(account_id, limit=limit),
        }
    if not isinstance(data, list):
        raise ValueError("OpenDota вернул неожиданный формат истории матчей.")

    stale = bool(meta.get("stale"))
    updated = 0
    for row in data:
        if not isinstance(row, dict):
            continue
        match_id = _match_id(row.get("match_id"))
        if not match_id:
            continue
        existing = store.get_match(account_id, match_id)
        allow_overwrite = not stale or not (
            existing and existing["remote_summary"]
        )
        if store.merge_remote(
            account_id,
            match_id,
            row,
            allow_overwrite=allow_overwrite,
        ):
            updated += 1

    return {
        "updated": updated,
        "stale": stale,
        "error": "",
        "matches": store.list_matches(account_id, limit=limit),
    }


def get_match_details(account_id, match_id, store=None, get_json=None):
    """Refresh parsed match details when available; otherwise return local data."""
    account_id = normalize_account_id(account_id)
    match_id = _match_id(match_id)
    if account_id is None or match_id is None:
        raise ValueError("Некорректный account ID или ID матча.")
    store = store or _default_store
    get_json = get_json or api_client.get_json

    existing = store.get_match(account_id, match_id)
    url = f"{OPEN_DOTA_API}/matches/{match_id}"
    data, meta = get_json(url, ttl=DETAIL_TTL, timeout=10)
    meta = meta if isinstance(meta, dict) else {}
    if isinstance(data, dict) and data:
        allow_overwrite = not bool(meta.get("stale")) or not (
            existing and existing["remote_detail"]
        )
        store.merge_remote(
            account_id,
            match_id,
            data,
            detail=True,
            allow_overwrite=allow_overwrite,
        )

    record = store.get_match(account_id, match_id)
    if record is None:
        if meta.get("error"):
            raise RuntimeError(f"OpenDota недоступен: {meta['error']}")
        raise LookupError("Матч не найден ни в OpenDota, ни в локальной истории.")
    return record, meta


def _hero_name(hero_id):
    try:
        target = int(hero_id)
    except (TypeError, ValueError):
        return "неизвестный герой"
    for hero in data_files.heroes().values():
        try:
            if int(hero.get("id")) == target:
                return hero.get("localized_name") or hero.get("name") or str(target)
        except (AttributeError, TypeError, ValueError):
            continue
    return f"герой #{target}"


def _selected_player(record, account_id):
    summary = record.get("remote_summary") or {}
    detail = record.get("remote_detail") or {}
    players = detail.get("players")
    if isinstance(players, list):
        for player in players:
            if not isinstance(player, dict):
                continue
            if normalize_account_id(player.get("account_id")) == account_id:
                return player
            if (
                player.get("player_slot") is not None
                and player.get("player_slot") == summary.get("player_slot")
            ):
                return player
    return summary


def format_match_facts(record, account_id):
    """Format match data without player names or account identifiers."""
    summary = record.get("remote_summary") or {}
    detail = record.get("remote_detail") or {}
    local = record.get("local_data") or {}
    player = _selected_player(record, account_id)
    if not player:
        player = local.get("player") or {}

    duration = detail.get("duration") or summary.get("duration")
    if duration is None and local.get("is_final"):
        duration = local.get("duration")
    lines = [f"Матч #{record.get('match_id')}"]
    if duration is not None:
        try:
            lines.append(f"Длительность: {int(duration) // 60} мин")
        except (TypeError, ValueError, OverflowError):
            pass
    elif local and not local.get("is_final"):
        lines.append("Локальный снимок GSI: матч ещё не завершён")

    hero_id = player.get("hero_id") or summary.get("hero_id")
    hero_name = player.get("hero_name") or player.get("hero")
    if hero_name and str(hero_name).startswith("npc_dota_hero_"):
        hero_name = str(hero_name).replace("npc_dota_hero_", "").replace("_", " ").title()
    elif not hero_name and hero_id is not None:
        hero_name = _hero_name(hero_id)
    if hero_name:
        lines.append(f"Герой: {hero_name}")

    player_slot = player.get("player_slot", summary.get("player_slot"))
    radiant_win = detail.get("radiant_win", summary.get("radiant_win"))
    if player_slot is not None and radiant_win is not None:
        try:
            radiant_win = parse_boolean(radiant_win)
            won = (
                (int(player_slot) < 128) == radiant_win
                if radiant_win is not None else None
            )
        except (TypeError, ValueError):
            won = None
        if won is not None:
            lines.append(f"Результат: {'победа' if won else 'поражение'}")

    for field, label in (
        ("kills", "Убийства"),
        ("deaths", "Смерти"),
        ("assists", "Помощь"),
        ("gold_per_min", "Золото в минуту"),
        ("xp_per_min", "Опыт в минуту"),
        ("last_hits", "Добивания"),
        ("denies", "Денаи"),
        ("hero_damage", "Урон героям"),
        ("tower_damage", "Урон строениям"),
    ):
        value = player.get(field)
        if value is None:
            value = summary.get(field)
        if value is None:
            value = (local.get("player") or {}).get(field)
        if value is not None:
            lines.append(f"{label}: {value}")

    teams = detail.get("players")
    if isinstance(teams, list):
        composition = []
        for teammate in teams:
            if not isinstance(teammate, dict):
                continue
            slot = teammate.get("player_slot")
            hero = teammate.get("hero_id")
            if hero is None:
                continue
            kda = "/".join(
                str(teammate.get(field, 0) or 0)
                for field in ("kills", "deaths", "assists")
            )
            try:
                side = "R" if int(slot) < 128 else "D"
            except (TypeError, ValueError):
                side = "?"
            composition.append(f"{side}: {_hero_name(hero)} {kda}")
        if composition:
            lines.append("Состав и K/D/A без имён игроков: " + "; ".join(composition))

    return "\n".join(lines) if len(lines) > 1 else ""


def build_match_report(record, account_id):
    """Create an evidence-only prompt, excluding names and account identifiers."""
    facts = format_match_facts(record, account_id)
    if not facts:
        return ""
    return (
        "Разбери завершённый матч Dota 2 только по подтверждённым данным ниже. "
        "Не выдумывай события, позиции или причины; отметь, если данных "
        "недостаточно. Дай сильные стороны, 1–2 улучшения и практический вывод.\n\n"
        + facts
    )


def capture_gsi_state(state, store=None):
    """Persist a sparse, identity-safe local snapshot when GSI exposes match_id."""
    if not isinstance(state, dict):
        return False
    map_data = state.get("map")
    player = state.get("player")
    hero = state.get("hero")
    if not isinstance(map_data, dict):
        return False
    match_id = _match_id(map_data.get("matchid") or map_data.get("match_id"))
    if not match_id:
        return False
    try:
        clock = int(float(map_data.get("clock_time")))
    except (TypeError, ValueError):
        return False
    if clock < 0:
        return False

    player = player if isinstance(player, dict) else {}
    hero = hero if isinstance(hero, dict) else {}
    account_id = normalize_account_id(player.get("steamid")) or 0
    game_state = str(map_data.get("game_state") or "")
    final_state = any(
        word in game_state.lower() for word in ("post", "end", "finish", "complete")
    )
    local_data = {
        "clock_time": clock,
        "game_state": game_state,
        "is_final": final_state,
        "radiant_score": map_data.get("radiant_score"),
        "dire_score": map_data.get("dire_score"),
        "duration": clock,
        "player": {
            "player_slot": player.get("player_slot"),
            "team": player.get("team"),
            "kills": player.get("kills"),
            "deaths": player.get("deaths"),
            "assists": player.get("assists"),
            "last_hits": player.get("last_hits"),
            "denies": player.get("denies"),
            "gold": player.get("gold"),
            "net_worth": player.get("net_worth"),
            "hero": hero.get("name"),
        },
    }
    signature_data = {
        key: value
        for key, value in local_data.items()
        if key not in ("clock_time", "duration")
    }
    signature = json.dumps(signature_data, sort_keys=True, ensure_ascii=False)
    bucket = clock // 60
    with _capture_lock:
        previous = _last_capture.get(match_id)
        if previous and (
            (previous["bucket"] == bucket and not final_state)
            or previous["signature"] == signature
        ):
            return False
        _last_capture[match_id] = {
            "bucket": bucket,
            "signature": signature,
        }

    store = store or _default_store
    return store.upsert_local(account_id, match_id, local_data)
