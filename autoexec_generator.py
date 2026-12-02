"""Safe generation and explicit saving of Dota 2 autoexec.cfg files."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path


ROLE_LABELS = {
    "carry": "Carry / позиция 1",
    "mid": "Mid / позиция 2",
    "offlane": "Offlane / позиция 3",
    "soft_support": "Поддержка / позиция 4",
    "hard_support": "Полная поддержка / позиция 5",
}

ABILITY_SLOTS = (
    ("Способность 1", 0),
    ("Способность 2", 1),
    ("Способность 3", 2),
    ("Способность 4", 3),
    ("Способность 5", 4),
    ("Ультимейт", 5),
)

ITEM_SLOTS = (
    ("Предмет 1", 0),
    ("Предмет 2", 1),
    ("Предмет 3", 2),
    ("Предмет 4", 3),
    ("Предмет 5", 4),
    ("Предмет 6", 5),
)

_VALID_KEYS = (
    set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    | set("0123456789")
    | {f"F{number}" for number in range(1, 13)}
    | {
        "SPACE", "TAB", "CAPSLOCK", "SHIFT", "CTRL", "ALT", "ENTER",
        "BACKSPACE", "INSERT", "DELETE", "HOME", "END", "PGUP", "PGDN",
        "UPARROW", "DOWNARROW", "LEFTARROW", "RIGHTARROW",
        "MINUS", "EQUALS", "LEFTBRACKET", "RIGHTBRACKET", "BACKSLASH",
        "SEMICOLON", "APOSTROPHE", "GRAVE", "COMMA", "PERIOD", "SLASH",
        "MOUSE1", "MOUSE2", "MOUSE3", "MOUSE4", "MOUSE5",
        "MWHEELUP", "MWHEELDOWN",
    }
)


def normalize_key(value):
    """Return a known Dota key name, or raise instead of accepting cfg syntax."""
    key = str(value or "").strip().upper()
    if not key:
        return ""
    if key not in _VALID_KEYS:
        raise ValueError(f"Неизвестная клавиша: {key}")
    return key


def _comment_text(value):
    text = str(value or "").replace("\r", " ").replace("\n", " ")
    return re.sub(r"[^\w .()/-]", "", text, flags=re.UNICODE).strip()


def _append_binding(bindings, key, command):
    key = normalize_key(key)
    if not key:
        return
    if key in bindings:
        raise ValueError(
            f"Клавиша {key} назначена нескольким действиям. "
            "Выбери разные клавиши."
        )
    bindings[key] = command


def generate_autoexec(profile):
    """Generate only allowlisted Dota bind commands from explicit preferences."""
    if not isinstance(profile, dict):
        raise ValueError("Не удалось прочитать профиль настроек.")

    role = profile.get("role")
    if role not in ROLE_LABELS:
        raise ValueError("Выбери одну из пяти ролей.")
    hero = _comment_text(profile.get("hero"))
    if not hero:
        raise ValueError("Выбери героя.")

    bindings = {}
    ability_keys = profile.get("ability_keys") or ()
    item_keys = profile.get("item_keys") or ()
    if profile.get("quickcast_abilities"):
        if len(ability_keys) != len(ABILITY_SLOTS):
            raise ValueError("Для quickcast способностей укажи все 6 клавиш.")
        if not any(str(key or "").strip() for key in ability_keys):
            raise ValueError("Укажи клавиши для quickcast способностей.")
        for key, (_label, slot) in zip(ability_keys, ABILITY_SLOTS):
            if key:
                _append_binding(
                    bindings, key, f"dota_ability_quickcast {slot}"
                )

    if profile.get("quickcast_items"):
        if len(item_keys) != len(ITEM_SLOTS):
            raise ValueError("Для quickcast предметов укажи все 6 клавиш.")
        if not any(str(key or "").strip() for key in item_keys):
            raise ValueError("Укажи клавиши для quickcast предметов.")
        for key, (_label, slot) in zip(item_keys, ITEM_SLOTS):
            if key:
                _append_binding(
                    bindings, key, f"dota_item_quick_cast {slot}"
                )

    if profile.get("bind_neutral"):
        neutral_key = normalize_key(profile.get("neutral_key"))
        if not neutral_key:
            raise ValueError("Укажи клавишу для нейтрального предмета.")
        if neutral_key in bindings:
            raise ValueError(
                f"Клавиша {neutral_key} назначена нескольким действиям. "
                "Выбери разные клавиши."
            )
        if profile.get("neutral_quickcast", True):
            command = "dota_item_quick_cast 16"
        else:
            alias = "dota_coach_neutral_item"
            command = f"+{alias}"
        bindings[neutral_key] = command

    if profile.get("camera_grip"):
        _append_binding(bindings, profile.get("camera_grip_key"), "+cameragrip")

    lines = [
        "// Dota Coach autoexec.cfg — previewed profile, not installed by Dota Coach.",
        f"// Role: {ROLE_LABELS[role]}",
        f"// Hero: {hero}",
        "// Command names and key-action forms checked against these public snapshots:",
        "// https://github.com/SteamTracking/GameTracking-Dota2/blob/894488b02beb5c67f694c1530befc4ff1722ed75/DumpSource2/commands.txt",
        "// https://github.com/DotaFlow/dota2_client_dump/blob/45022d5fd0e56b974b0b82778461fc9351945d2e/game/dota/pak01_dir/cfg/dotakeys.lst",
        "// The public command dump marks some actions development-only; retail execution",
        "// could not be verified here. Patch updates can also change availability.",
        "// Test binds in a lobby before relying on them.",
        "// No game files are modified unless you explicitly save this file there.",
        "",
    ]

    if profile.get("bind_neutral") and not profile.get("neutral_quickcast", True):
        lines.extend(
            (
                'alias "+dota_coach_neutral_item" "dota_item_execute 16 1"',
                'alias "-dota_coach_neutral_item" "dota_item_execute 16 0"',
            )
        )

    if not bindings:
        lines.append("// No binds selected. Enable an option to add commands.")
    else:
        for key, command in bindings.items():
            lines.append(f'bind "{key}" "{command}"')
    return "\n".join(lines) + "\n"


def save_autoexec(path, content, confirm_overwrite=None):
    """Save only to the caller-selected path and require confirmation to replace."""
    target = Path(path)
    if target.exists():
        if confirm_overwrite is None or not confirm_overwrite(target):
            return False
        descriptor, temporary_path = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, target)
        finally:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)
        return True

    try:
        descriptor = os.open(
            str(target),
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o666,
        )
    except FileExistsError:
        return False
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return True
