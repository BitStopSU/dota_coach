"""Local draft recommendations based only on picks confirmed by GSI."""

import data_files
import hero_builds


_POSITION_LABELS = {
    "carry": "керри (примерно позиция 1)",
    "mid": "мид (примерно позиция 2)",
    "offlane": "оффлейн (примерно позиция 3)",
    "support": "саппорт (примерно позиция 4)",
    "hard_support": "хард-саппорт (примерно позиция 5)",
}

_CAPABILITY_LABELS = {
    "Initiator": "инициацию",
    "Disabler": "контроль",
    "Durable": "прочность",
    "Nuker": "магический урон",
    "Pusher": "снос строений",
    "Escape": "мобильность",
}

# Explicit ability interactions only; unmatched heroes are not described as counters.
_COUNTER_REASONS = {
    ("npc_dota_hero_ancient_apparition", "npc_dota_hero_alchemist"):
        "Ice Blast не дает лечению и восстановлению здоровья Alchemist спасать его.",
    ("npc_dota_hero_ancient_apparition", "npc_dota_hero_huskar"):
        "Ice Blast блокирует лечение и регенерацию, на которые сильно полагается Huskar.",
    ("npc_dota_hero_ancient_apparition", "npc_dota_hero_omniknight"):
        "Ice Blast мешает Omniknight лечить союзников и защищать их восстановлением здоровья.",
    ("npc_dota_hero_ancient_apparition", "npc_dota_hero_necrolyte"):
        "Ice Blast мешает Necrophos и его команде восстанавливать здоровье.",
    ("npc_dota_hero_axe", "npc_dota_hero_phantom_lancer"):
        "Axe задевает иллюзии массовыми способностями и может быстро очистить их.",
    ("npc_dota_hero_axe", "npc_dota_hero_naga_siren"):
        "Axe задевает иллюзии массовыми способностями и может быстро очистить их.",
    ("npc_dota_hero_axe", "npc_dota_hero_terrorblade"):
        "Axe задевает иллюзии массовыми способностями и может быстро очистить их.",
    ("npc_dota_hero_disruptor", "npc_dota_hero_storm_spirit"):
        "Glimpse может вернуть Storm Spirit после его перемещения.",
    ("npc_dota_hero_disruptor", "npc_dota_hero_queenofpain"):
        "Glimpse может вернуть Queen of Pain после Blink.",
    ("npc_dota_hero_disruptor", "npc_dota_hero_ember_spirit"):
        "Glimpse может вернуть Ember Spirit после перемещения.",
    ("npc_dota_hero_disruptor", "npc_dota_hero_puck"):
        "Glimpse может вернуть Puck после перемещения, если тот не успел уклониться.",
    ("npc_dota_hero_bloodseeker", "npc_dota_hero_storm_spirit"):
        "Rupture наказывает Storm Spirit за перемещение на большой дистанции.",
    ("npc_dota_hero_bloodseeker", "npc_dota_hero_queenofpain"):
        "Rupture наказывает Queen of Pain за перемещение на большой дистанции.",
    ("npc_dota_hero_bloodseeker", "npc_dota_hero_ember_spirit"):
        "Rupture наказывает Ember Spirit за перемещение на большой дистанции.",
    ("npc_dota_hero_silencer", "npc_dota_hero_enigma"):
        "Global Silence может прервать Black Hole, если Enigma не защищен от сайленса.",
    ("npc_dota_hero_silencer", "npc_dota_hero_crystal_maiden"):
        "Global Silence может прервать канал Freezing Field, если Crystal Maiden не защищена от сайленса.",
    ("npc_dota_hero_silencer", "npc_dota_hero_witch_doctor"):
        "Global Silence может прервать канал Death Ward, если Witch Doctor не защищен от сайленса.",
    ("npc_dota_hero_viper", "npc_dota_hero_bristleback"):
        "Break от Nethertoxin отключает пассивные способности Bristleback.",
    ("npc_dota_hero_viper", "npc_dota_hero_huskar"):
        "Break от Nethertoxin отключает пассивные способности Huskar.",
}

_SYNERGY_REASONS = {
    frozenset(("npc_dota_hero_magnataur", "npc_dota_hero_juggernaut")):
        "Empower усиливает урон и дает Juggernaut дополнительный cleave.",
    frozenset(("npc_dota_hero_magnataur", "npc_dota_hero_phantom_assassin")):
        "Empower усиливает урон и дает Phantom Assassin дополнительный cleave.",
    frozenset(("npc_dota_hero_magnataur", "npc_dota_hero_sven")):
        "Empower усиливает урон Sven и дополняет его собственный cleave.",
    frozenset(("npc_dota_hero_magnataur", "npc_dota_hero_ursa")):
        "Empower усиливает урон Ursa и дает ему cleave для командных боев.",
    frozenset(("npc_dota_hero_dark_seer", "npc_dota_hero_axe")):
        "Vacuum Dark Seer может собрать врагов под Berserker's Call Axe.",
    frozenset(("npc_dota_hero_dark_seer", "npc_dota_hero_magnataur")):
        "Vacuum может собрать врагов под массовые способности Magnus.",
    frozenset(("npc_dota_hero_faceless_void", "npc_dota_hero_jakiro")):
        "Chronosphere удерживает врагов в зоне Macropyre Jakiro.",
    frozenset(("npc_dota_hero_faceless_void", "npc_dota_hero_lich")):
        "Chronosphere удерживает врагов для последующих способностей Lich.",
    frozenset(("npc_dota_hero_wisp", "npc_dota_hero_sven")):
        "Io поддерживает Sven через Tether и помогает ему быстрее вступать в бой.",
    frozenset(("npc_dota_hero_wisp", "npc_dota_hero_tiny")):
        "Io может поддержать Tiny через Tether и перемещаться с ним через Relocate.",
}


def _as_int(value):
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_team(value):
    if isinstance(value, str):
        value = value.strip().lower()
        if value in ("radiant", "team2", "2"):
            return "radiant"
        if value in ("dire", "team3", "3"):
            return "dire"
        return None

    team = _as_int(value)
    if team == 2:
        return "radiant"
    if team == 3:
        return "dire"
    return None


def _team_from_slot(value):
    slot = _as_int(value)
    if slot is None or slot < 0:
        return None
    return "radiant" if slot < 128 else "dire"


def _player_team(state):
    player = state.get("player")
    if not isinstance(player, dict):
        player = {}

    team = _normalize_team(player.get("team"))
    if team:
        return team
    return _team_from_slot(player.get("player_slot"))


def _hero_index(heroes):
    by_id = {}
    for hero in (heroes or {}).values():
        if not isinstance(hero, dict):
            continue
        hero_id = _as_int(hero.get("id"))
        if hero_id is not None and hero.get("name"):
            by_id[hero_id] = hero
    return by_id


def _hero_name(hero):
    name = str(hero.get("name") or "")
    if name and not name.startswith("npc_dota_hero_"):
        name = "npc_dota_hero_" + name
    return name


def _display_name(hero):
    return str(hero.get("localized_name") or _hero_name(hero).replace(
        "npc_dota_hero_", ""
    ).replace("_", " ").title())


def _position(hero_name):
    build = hero_builds.HERO_BUILDS.get(hero_name)
    role = build.get("role") if isinstance(build, dict) else None
    if role in _POSITION_LABELS:
        return role
    return None


def _roles(hero):
    roles = hero.get("roles")
    if not isinstance(roles, list):
        return set()
    return {str(role).strip().lower() for role in roles if role}


def parse_draft_state(state, heroes=None):
    """Parse only confirmed GSI picks/bans; never infer from the active picker."""
    if not isinstance(state, dict):
        return {"available": False, "team": None, "allies": [], "enemies": [],
                "picked_ids": set(), "banned_ids": set()}

    draft = state.get("draft")
    if not isinstance(draft, dict):
        return {"available": False, "team": None, "allies": [], "enemies": [],
                "picked_ids": set(), "banned_ids": set()}

    hero_by_id = _hero_index(heroes if heroes is not None else data_files.heroes())
    own_team = _player_team(state)
    picks = []
    picked_ids = set()

    raw_picks = draft.get("pick")
    if isinstance(raw_picks, list):
        for pick in raw_picks:
            if not isinstance(pick, dict):
                continue
            hero_id = _as_int(pick.get("hero_id"))
            team = _normalize_team(pick.get("team"))
            hero = hero_by_id.get(hero_id)
            if hero_id is None or not team or not hero:
                continue
            hero_name = _hero_name(hero)
            if not hero_name:
                continue
            picks.append({
                "team": team,
                "hero_id": hero_id,
                "hero": hero_name,
                "name": _display_name(hero),
                "roles": _roles(hero),
            })
            picked_ids.add(hero_id)

    banned_ids = set()
    for key in ("banned", "ban", "bans"):
        raw_bans = draft.get(key)
        if not isinstance(raw_bans, list):
            continue
        for ban in raw_bans:
            hero_id = _as_int(ban.get("hero_id") if isinstance(ban, dict) else ban)
            if hero_id is not None:
                banned_ids.add(hero_id)

    allies = [pick for pick in picks if pick["team"] == own_team]
    enemies = [
        pick for pick in picks
        if own_team and pick["team"] != own_team
    ]
    return {
        "available": True,
        "team": own_team,
        "allies": allies,
        "enemies": enemies,
        "picks": picks,
        "picked_ids": picked_ids,
        "banned_ids": banned_ids,
        "has_confirmed_picks": bool(picks),
    }


def _counter_reason(candidate, enemy):
    return _COUNTER_REASONS.get((candidate, enemy))


def _profile(candidate, hero):
    return {
        "position": _position(candidate),
        "roles": _roles(hero),
    }


def get_recommendations(state, limit=3, heroes=None):
    """Return a short list with reasons grounded in confirmed picks and metadata."""
    snapshot = parse_draft_state(state, heroes=heroes)
    if not snapshot["available"]:
        return {
            "available": False, "message": "", "allies": [], "enemies": [],
            "recommendations": [],
        }
    if not snapshot["team"]:
        return {
            "available": True,
            "message": "Не удалось определить вашу сторону по данным GSI.",
            "allies": [],
            "enemies": [],
            "recommendations": [],
        }
    if not snapshot.get("has_confirmed_picks"):
        return {
            "available": True,
            "message": "Жду подтвержденные пики союзников или соперников из GSI.",
            "allies": [],
            "enemies": [],
            "recommendations": [],
        }

    catalog = heroes if heroes is not None else data_files.heroes()
    allies = snapshot["allies"]
    enemies = snapshot["enemies"]
    ally_positions = {
        _position(ally["hero"]) for ally in allies if _position(ally["hero"])
    }
    ally_roles = set().union(*(ally["roles"] for ally in allies)) if allies else set()
    candidate_rows = []
    for key, hero in (catalog or {}).items():
        if not isinstance(hero, dict):
            continue
        hero_id = _as_int(hero.get("id", key))
        if hero_id is None or hero_id in snapshot["picked_ids"] | snapshot["banned_ids"]:
            continue
        if hero.get("cm_enabled") is not None and not bool(hero.get("cm_enabled")):
            continue
        name = _hero_name(hero)
        if not name:
            continue

        reasons = []
        score = 0.0
        counters = []
        for enemy in enemies:
            reason = _counter_reason(name, enemy["hero"])
            if reason:
                counters.append(enemy["name"])
                score += 4.0
                reasons.append(f"Контрит {enemy['name']}: {reason}")

        synergies = []
        for ally in allies:
            reason = _SYNERGY_REASONS.get(frozenset((name, ally["hero"])))
            if reason:
                synergies.append(ally["name"])
                score += 3.0
                reasons.append(f"Сочетается с {ally['name']}: {reason}")

        profile = _profile(name, hero)
        position = profile["position"]
        if position:
            if position not in ally_positions:
                score += 1.5
                reasons.append(
                    f"Закрывает примерную роль: {_POSITION_LABELS[position]}."
                )
            else:
                score -= 0.5

        role_labels = []
        for role, label in _CAPABILITY_LABELS.items():
            role_key = role.lower()
            if role_key in profile["roles"] and role_key not in ally_roles:
                score += 0.35
                role_labels.append(label)
        if role_labels:
            reasons.append("Добавляет команде: " + ", ".join(role_labels) + ".")

        if not enemies:
            reasons.append("Вражеские пики пока не подтверждены — контр-пик не оценивается.")
        if not allies:
            reasons.append("Союзные пики пока не подтверждены — синергия не оценивается.")
        if not reasons:
            reasons.append(
                "Подтвержденных контр-пиков и связок нет; оценка ограничена доступными ролями."
            )

        candidate_rows.append({
            "hero": name,
            "name": _display_name(hero),
            "position": position,
            "position_label": _POSITION_LABELS.get(position, ""),
            "score": score,
            "explanation": " ".join(reasons[:4]),
            "counters": counters,
            "synergies": synergies,
        })

    candidate_rows.sort(key=lambda row: (-row["score"], row["name"].casefold()))
    return {
        "available": True,
        "message": "",
        "allies": [hero["name"] for hero in allies],
        "enemies": [hero["name"] for hero in enemies],
        "recommendations": candidate_rows[:max(0, int(limit))],
    }
