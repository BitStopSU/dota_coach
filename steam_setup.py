"""Проверка и настройка Dota 2 GSI."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

APP_ID = "570"  # Dota 2
GSI_FILENAME = "gamestate_integration_coach.cfg"
REQUIRED_OPTION = "-gamestateintegration"

DOTA_FOLDER_NAMES = ("dota 2 beta", "dota 2", "Dota 2 Beta")
GSI_SUBDIR = "gamestate_integration"


# ─────────────────────────────────────────────────────────
#  Поиск Steam и Dota 2
# ─────────────────────────────────────────────────────────
def _existing_unique(paths):
    seen = set()
    result = []
    for path in paths:
        if not path:
            continue
        try:
            resolved = Path(path).expanduser()
        except Exception:
            continue
        key = os.path.normcase(str(resolved))
        if key in seen:
            continue
        seen.add(key)
        if resolved.exists():
            result.append(resolved)
    return result


def steam_roots():
    """Вернуть список существующих каталогов Steam."""
    roots = []

    if os.name == "nt":
        try:
            import winreg

            candidates = (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
                (
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\WOW6432Node\Valve\Steam",
                    "InstallPath",
                ),
            )
            for hive, subkey, value_name in candidates:
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        value, _ = winreg.QueryValueEx(key, value_name)
                        roots.append(Path(value))
                except OSError:
                    continue
        except ImportError:
            pass

        for env_name in ("ProgramFiles(x86)", "ProgramFiles"):
            base = os.environ.get(env_name)
            if base:
                roots.append(Path(base) / "Steam")

    elif sys.platform == "darwin":
        roots.append(Path.home() / "Library" / "Application Support" / "Steam")

    else:
        roots.extend(
            [
                Path.home() / ".steam" / "steam",
                Path.home() / ".local" / "share" / "Steam",
                Path.home() / ".var" / "app" / "com.valve.Steam" / "data" / "Steam",
            ]
        )

    return _existing_unique(roots)


def _parse_library_folders(vdf_path: Path):
    try:
        text = vdf_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return []

    libraries = []
    for raw in re.findall(r'"path"\s+"([^"]+)"', text):
        libraries.append(Path(raw.replace("\\\\", "\\")))
    return libraries


def library_roots():
    """Каталоги библиотек Steam (включая дополнительные диски)."""
    result = []
    for root in steam_roots():
        result.append(root)
        vdf = root / "steamapps" / "libraryfolders.vdf"
        result.extend(_parse_library_folders(vdf))
    return _existing_unique(result)


def dota_cfg_dirs():
    """Все найденные папки ``.../dota/cfg``."""
    candidates = []
    for library in library_roots():
        common = library / "steamapps" / "common"
        for folder in DOTA_FOLDER_NAMES:
            game = common / folder
            candidates.append(game / "game" / "dota" / "cfg")
            candidates.append(game / "dota" / "cfg")
    return _existing_unique(candidates)


def find_steam_userdata():
    """Самый свежий каталог ``userdata/<id>/config``."""
    found = []
    for root in steam_roots():
        userdata = root / "userdata"
        if not userdata.is_dir():
            continue
        for account in userdata.iterdir():
            config = account / "config"
            if (config / "localconfig.vdf").exists():
                found.append(config)
    if not found:
        return None
    return max(found, key=lambda p: (p / "localconfig.vdf").stat().st_mtime)


# ─────────────────────────────────────────────────────────
#  Генерация GSI-конфига
# ─────────────────────────────────────────────────────────
def gsi_content(port=3000, token=""):
    token_block = ""
    if token:
        token_block = (
            '\n\t"auth"\n\t{\n'
            f'\t\t"token"\t\t"{token}"\n'
            '\t}\n'
        )

    return (
        '"Dota 2 Integration Configuration"\n'
        "{\n"
        f'\t"uri"\t\t"http://127.0.0.1:{int(port)}/"\n'
        '\t"timeout"\t"5.0"\n'
        '\t"buffer"\t"0.1"\n'
        '\t"throttle"\t"0.5"\n'
        '\t"heartbeat"\t"30.0"\n'
        f"{token_block}"
        '\t"data"\n'
        "\t{\n"
        '\t\t"provider"\t\t"1"\n'
        '\t\t"map"\t\t\t"1"\n'
        '\t\t"player"\t\t"1"\n'
        '\t\t"hero"\t\t\t"1"\n'
        '\t\t"abilities"\t\t"1"\n'
        '\t\t"items"\t\t\t"1"\n'
        '\t\t"draft"\t\t\t"1"\n'
        '\t\t"allplayers"\t\t"1"\n'
        '\t\t"wearables"\t\t"0"\n'
        "\t}\n"
        "}\n"
    )


def _parse_keyvalues(text):
    """Parse the quoted and unquoted KeyValues used by GSI configuration."""
    pattern = re.compile(r'\s+|//[^\r\n]*|"(?:\\.|[^"\\])*"|[{}]|[^\s{}"]+')
    tokens = []
    pos = 0
    for match in pattern.finditer(text):
        if match.start() != pos:
            raise ValueError("некорректный синтаксис")
        pos = match.end()
        token = match.group()
        if token.isspace() or token.startswith("//"):
            continue
        if token.startswith('"'):
            token = re.sub(r'\\(["\\])', r'\1', token[1:-1])
        tokens.append(token)
    if pos != len(text):
        raise ValueError("некорректный синтаксис")

    def parse_block(index, nested=False):
        result = {}
        while index < len(tokens):
            if tokens[index] == "}":
                if not nested:
                    raise ValueError("лишняя закрывающая скобка")
                return result, index + 1
            key = tokens[index]
            if key == "{" or index + 1 >= len(tokens) or key in result:
                raise ValueError("некорректное поле")
            value = tokens[index + 1]
            if value == "{":
                value, index = parse_block(index + 2, nested=True)
            elif value == "}":
                raise ValueError("отсутствует значение")
            else:
                index += 2
            result[key] = value
        if nested:
            raise ValueError("незакрытый блок")
        return result, index

    return parse_block(0)[0]


def inspect_gsi(port, token):
    """Check game configuration and Steam options without changing either."""
    issues = []
    dirs = dota_cfg_dirs()
    if not dirs:
        issues.append("Папка Dota 2 не найдена. Проверь установку игры в Steam.")

    for cfg_dir in dirs:
        target = cfg_dir / GSI_SUBDIR / GSI_FILENAME
        if not target.is_file():
            issues.append(f"Нет файла GSI: {target}")
            continue
        try:
            parsed = _parse_keyvalues(target.read_text(encoding="utf-8-sig"))
            root = next(iter(parsed.values())) if len(parsed) == 1 else None
            if not isinstance(root, dict):
                raise ValueError("отсутствует блок конфигурации")
            uri = urlsplit(root.get("uri", ""))
            if (uri.scheme != "http" or uri.hostname not in ("127.0.0.1", "localhost")
                    or uri.port != int(port) or uri.path not in ("", "/")
                    or uri.username or uri.password or uri.query or uri.fragment):
                issues.append(f"Неверный адрес или порт GSI: {target}")
            auth = root.get("auth")
            if token and (not isinstance(auth, dict) or auth.get("token") != token):
                issues.append(f"Токен GSI не совпадает с настройками приложения: {target}")
            data = root.get("data")
            if not isinstance(data, dict) or any(
                data.get(name) != "1"
                for name in ("provider", "map", "player", "hero", "abilities", "items")
            ):
                issues.append(f"Не включены необходимые данные GSI: {target}")
        except (OSError, UnicodeError, ValueError, TypeError):
            issues.append(f"Не удалось прочитать или разобрать файл GSI: {target}")

    userdata = find_steam_userdata()
    launch_option = (
        has_gsi_launch_option(userdata / "localconfig.vdf") if userdata else None
    )
    return {"issues": issues, "launch_option": launch_option, "cfg_dirs": dirs}


def write_gsi_config(cfg_dir: Path, port=3000, token="", force=False):
    cfg_dir = Path(cfg_dir)
    cfg_dir.mkdir(parents=True, exist_ok=True)
    target = cfg_dir / GSI_FILENAME
    content = gsi_content(port, token)

    if not force and target.exists():
        try:
            if target.read_text(encoding="utf-8", errors="ignore") == content:
                return target, False
        except Exception:
            pass

    target.write_text(content, encoding="utf-8")
    return target, True


# ─────────────────────────────────────────────────────────
#  Параметры запуска Dota 2
# ─────────────────────────────────────────────────────────
def _block_bounds(text: str, open_brace: int):
    """Вернуть (start, end) содержимого блока по индексу его '{'."""
    depth = 0
    i = open_brace
    start = open_brace + 1
    while i < len(text):
        ch = text[i]
        if ch == '"':
            # Пропускаем строку целиком, чтобы не считать скобки в ней.
            i += 1
            while i < len(text):
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == '"':
                    break
                i += 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return start, i
        i += 1
    return start, len(text)


def _app_block_bounds(text: str):
    """Найти блок приложения 570 внутри localconfig.vdf."""
    apps = re.search(r'"apps"\s*\{', text)
    if not apps:
        return None

    apps_open = apps.end() - 1
    apps_start, apps_end = _block_bounds(text, apps_open)
    apps_text = text[apps_start:apps_end]

    match = re.search(r'"' + APP_ID + r'"\s*\{', apps_text)
    if not match:
        return None

    open_rel = match.end() - 1
    start, end = _block_bounds(apps_text, open_rel)
    return apps_start + start, apps_start + end


def has_gsi_launch_option(localconfig: Path):
    try:
        text = localconfig.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return None
    bounds = _app_block_bounds(text)
    if bounds is None:
        return False
    block = text[bounds[0]:bounds[1]]
    match = re.search(r'"LaunchOptions"\s*"([^"]*)"', block)
    if not match:
        return False
    return REQUIRED_OPTION in match.group(1).split()


# ─────────────────────────────────────────────────────────
#  Общий запуск настройки
# ─────────────────────────────────────────────────────────
def setup(port=3000, token="", force=False):
    report = {
        "ok": False,
        "cfg_dirs": [],
        "written": [],
        "launch_option": "unknown",
        "backup": None,
        "message": "",
    }

    dirs = dota_cfg_dirs()
    report["cfg_dirs"] = [str(d) for d in dirs]

    if not dirs:
        report["message"] = (
            "Dota 2 не найдена автоматически. Установи игру через Steam — "
            "программа настроит GSI при следующем запуске."
        )
        report["launch_option"] = "not_found"
        return report

    for cfg_dir in dirs:
        try:
            target, changed = write_gsi_config(
                cfg_dir / GSI_SUBDIR, port=port, token=token, force=force
            )
            report["written"].append(str(target))
            if changed:
                print(f"[gsi-setup] записан {target}")
        except Exception as e:
            print(f"[gsi-setup] ошибка записи в {cfg_dir}: {e}")

    report["ok"] = len(report["written"]) == len(dirs)
    if report["ok"]:
        report["message"] = "GSI-конфиг установлен. Перезапусти Dota 2, чтобы игра прочитала его."
    else:
        report["message"] = (
            f"Удалось установить GSI только в {len(report['written'])} из {len(dirs)} папок. "
            "Проверь права доступа и папку активной игры."
        )
    return report
