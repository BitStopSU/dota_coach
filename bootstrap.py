"""Подготовка к первому запуску.

Создаёт каталоги, config.json и токен GSI. Установка GSI в папку игры
выполняется только по запросу.
"""

from __future__ import annotations

import secrets

import paths
import settings
import steam_setup


def ensure_token(cfg=None):
    """Вернуть/создать общий токен GSI и сохранить его в конфиг."""
    cfg = cfg or settings.load()
    token = (cfg.get("gsi", {}).get("token") or "").strip()
    if not token:
        token = secrets.token_hex(16)
        cfg.setdefault("gsi", {})["token"] = token
        settings.save(cfg)
        print("[bootstrap] создан токен GSI")
    return token


def write_template(token="", port=3000):
    """Положить копию .cfg рядом с программой (для ручной установки).

    Если данные хранятся в той же папке, что и код, файл-шаблон из
    репозитория не трогаем, чтобы не менять его токеном.
    """
    if paths.DATA_DIR == paths.APP_DIR:
        return
    try:
        target = paths.DATA_DIR / steam_setup.GSI_FILENAME
        target.write_text(steam_setup.gsi_content(port, token), encoding="utf-8")
    except Exception as e:
        print(f"[bootstrap] не удалось сохранить шаблон GSI: {e}")


def prepare(force_gsi=False, configure_gsi=True):
    """
    Выполнить всю автоматическую настройку.

    Возвращает отчёт steam_setup.setup() (или None, если автоконфиг выключен).
    """
    paths.ensure_dirs()

    cfg = settings.load()
    port = int(cfg.get("gsi", {}).get("port") or 3000)
    token = ensure_token(cfg)

    # Токен мог быть только что создан — сохраняем актуальный конфиг.
    cfg = settings.load()

    write_template(token=token, port=port)

    report = None
    if configure_gsi and (force_gsi or cfg.get("gsi", {}).get("autoconfigure", True)):
        report = steam_setup.setup(port=port, token=token, force=force_gsi)
        print("[bootstrap] GSI:", report.get("message"))
    elif not configure_gsi:
        print("[bootstrap] установка GSI не запрошена")
    else:
        print("[bootstrap] автоконфигурация GSI отключена в config.json")

    if cfg.get("app", {}).get("first_run"):
        cfg.setdefault("app", {})["first_run"] = False
        settings.save(cfg)

    return report
