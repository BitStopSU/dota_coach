"""Точка входа Dota Coach.

Запускается без параметров: сам создаёт конфиг, настраивает GSI в Dota 2,
проверяет патч и поднимает оверлеи.
"""

from __future__ import annotations

import os
import sys
import threading

# Все относительные пути считаются от папки программы, а не от места,
# откуда её запустили (двойной клик, ярлык, другой диск).
import paths

os.chdir(paths.APP_DIR)
if str(paths.APP_DIR) not in sys.path:
    sys.path.insert(0, str(paths.APP_DIR))

from PyQt5.QtCore import QLockFile, QObject, Qt, pyqtSignal
from PyQt5.QtWidgets import QApplication, QMessageBox

import bootstrap
import gsi_server
import match_logger
import patch_checker
import remote_client
import rules
import settings
import steam_setup
import tts
from analysis_window import AnalysisWindow
from autoexec_window import AutoexecWindow
from kda_window import KDAWindow
from match_history_window import MatchHistoryWindow
from menu_window import MenuWindow
from overlay import create_overlay
from purchase_window import PurchaseWindow

try:
    import keyboard

    _KEYBOARD_OK = True
except ImportError:
    keyboard = None
    _KEYBOARD_OK = False
    print("[coach] keyboard не установлен — глобальные хоткеи недоступны")


class HotkeyEmitter(QObject):
    menu_pressed = pyqtSignal()
    overlay_pressed = pyqtSignal()
    purchase_pressed = pyqtSignal()
    kda_pressed = pyqtSignal()
    analysis_pressed = pyqtSignal()


class StatusEmitter(QObject):
    patch_status = pyqtSignal(str)


def start_gsi(port):
    try:
        gsi_server.run_server()
    except Exception as e:
        print(f"[coach] ошибка GSI-сервера: {e}")
        print(f"[coach] проверь, что порт {port} свободен и установлен flask")

def clamp_to_screen(window):
    """Не дать окну оказаться за пределами монитора (например, после смены)."""
    try:
        geometry = window.frameGeometry()
        screen = QApplication.screenAt(geometry.center()) or QApplication.primaryScreen()
        if not screen:
            return
        area = screen.availableGeometry()
        x = min(max(geometry.x(), area.left()), area.right() - geometry.width() + 1)
        y = min(max(geometry.y(), area.top()), area.bottom() - geometry.height() + 1)
        window.move(x, y)
    except Exception as e:
        print(f"[coach] не удалось выровнять окно: {e}")


def prepare_gsi(cfg):
    print("[coach] проверка конфигурации GSI...")
    port = int(cfg.get("gsi", {}).get("port") or 3000)
    token = bootstrap.ensure_token(cfg)
    check = steam_setup.inspect_gsi(port, token)
    configure_gsi = False
    if check["issues"]:
        message = "\n\n".join(check["issues"])
        message += "\n\nЕсли установлено несколько копий Dota 2, проверь папку активной игры."
        if check["launch_option"] is False:
            message += "\n\nПараметр -gamestateintegration не найден; его необходимость не подтверждена."
        elif check["launch_option"] is None:
            message += "\n\nПараметры запуска Steam проверить не удалось."
        if check["cfg_dirs"]:
            message += (
                "\n\nУстановить GSI во все найденные папки Dota 2? "
                "Существующие файлы gamestate_integration_coach.cfg могут быть перезаписаны. "
                "Настройки Steam не изменяются."
            )
            configure_gsi = QMessageBox.question(
                None, "Dota Coach — проверка GSI", message,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            ) == QMessageBox.Yes
        else:
            QMessageBox.warning(None, "Dota Coach — проверка GSI", message)
    elif check["launch_option"] is not True:
        message = (
            "Параметр -gamestateintegration не найден; его необходимость не подтверждена."
            if check["launch_option"] is False
            else "Параметры запуска Steam проверить не удалось."
        )
        QMessageBox.information(None, "Dota Coach — проверка GSI", message)
    gsi_report = bootstrap.prepare(force_gsi=configure_gsi, configure_gsi=configure_gsi)
    if gsi_report:
        show = QMessageBox.information if gsi_report.get("ok") else QMessageBox.warning
        show(None, "Dota Coach — настройка GSI", gsi_report["message"])
    return port

def main():
    paths.ensure_dirs()

    print("=" * 50)
    print("[coach] Dota Coach запускается...")
    print("=" * 50)

    app = QApplication(sys.argv)
    app.setApplicationName("Dota Coach")
    app.setQuitOnLastWindowClosed(True)

    # ── Защита от второго экземпляра (иначе хоткеи дублируются) ──
    lock = QLockFile(str(paths.LOCK_PATH))
    lock.setStaleLockTime(10_000)
    if not lock.tryLock(100):
        QMessageBox.information(
            None,
            "Dota Coach",
            "Программа уже запущена.\n\n"
            "Нажми Del, чтобы открыть меню, или закрой текущий экземпляр.",
        )
        return 0

    # ── Настройки, конфиг, GSI ──
    cfg = settings.load()
    tts.configure_from_settings()

    import online_mode

    print(f"[coach] режим сети: {online_mode.describe()}")
    if remote_client.is_remote_enabled():
        server_cfg = cfg.get("server") or {}
        print(
            f"[coach] сервер анализа: {server_cfg.get('url')} "
            f"(полный матч: {'да' if server_cfg.get('full_match') else 'нет'})"
        )
    else:
        print("[coach] сервер анализа: локальный режим (сервер не нужен)")

    port = prepare_gsi(cfg)

    rules.prefetch()

    match_logger.log_event("SESSION", "Запуск Dota Coach")
    print(f"[coach] лог сессии: {match_logger.get_log_path()}")

    print(f"[coach] запуск GSI-сервера на 127.0.0.1:{port}")
    threading.Thread(target=start_gsi, args=(port,)).start()

    # ── Окна ──
    overlay = create_overlay()
    purchases = PurchaseWindow()
    kda = KDAWindow()
    analysis = AnalysisWindow()
    match_history_window = MatchHistoryWindow()
    autoexec_window = AutoexecWindow()

    for window, key in (
        (overlay, "overlay"),
        (purchases, "purchase_window"),
        (kda, "kda_window"),
    ):
        if cfg[key]["enabled"]:
            clamp_to_screen(window)
            window.show()

    menu = MenuWindow()

    menu.toggle_overlay.connect(lambda v: overlay.show() if v else overlay.hide())
    menu.toggle_purchase.connect(lambda v: purchases.show() if v else purchases.hide())
    menu.toggle_kda.connect(lambda v: kda.show() if v else kda.hide())
    menu.open_match_history.connect(
        lambda: toggle_window(match_history_window)
    )
    menu.open_autoexec_generator.connect(
        lambda: toggle_window(autoexec_window)
    )

    menu.resize_overlay.connect(lambda w, h: overlay.resize(w, h))
    menu.resize_purchase.connect(lambda w, h: purchases.resize(w, h))
    menu.resize_kda.connect(lambda w, h: kda.resize(w, h))

    def on_apply_all(new_cfg):
        try:
            overlay.refresh_settings()
            purchases.refresh_settings()
            kda.refresh_settings()
            tts.configure(
                enabled=new_cfg["tts"]["enabled"],
                volume=new_cfg["tts"]["volume"],
                rate=new_cfg["tts"]["rate"],
            )
        except Exception as e:
            print(f"[coach] ошибка применения настроек: {e}")

    menu.apply_all.connect(on_apply_all)

    # ── Хоткеи ──
    emitter = HotkeyEmitter()
    registered = []

    def clear_hotkeys():
        while registered:
            handle = registered.pop()
            try:
                keyboard.remove_hotkey(handle)
            except Exception:
                pass

    def register_hotkeys(keys=None):
        keys = keys or settings.get("hotkeys") or {}
        clear_hotkeys()
        if not _KEYBOARD_OK:
            return
        mapping = (
            (keys.get("menu_key", "delete"), emitter.menu_pressed),
            (keys.get("overlay_key", "f5"), emitter.overlay_pressed),
            (keys.get("purchase_key", "f6"), emitter.purchase_pressed),
            (keys.get("kda_key", "f7"), emitter.kda_pressed),
            (keys.get("analysis_key", "f8"), emitter.analysis_pressed),
        )
        for key, signal in mapping:
            try:
                registered.append(keyboard.add_hotkey(key, signal.emit))
                print(f"[coach] хоткей '{key}' зарегистрирован")
            except Exception as e:
                print(f"[coach] не удалось зарегистрировать '{key}': {e}")

    def toggle_menu():
        if menu.isVisible():
            menu.hide()
        else:
            menu.show()
            menu.raise_()
            menu.activateWindow()
            menu._sync_spins()
            menu.refresh_status()

    def toggle_window(window):
        if window.isVisible():
            window.hide()
        else:
            clamp_to_screen(window)
            window.show()
            window.raise_()
            window.activateWindow()

    emitter.menu_pressed.connect(toggle_menu, Qt.QueuedConnection)
    emitter.overlay_pressed.connect(lambda: toggle_window(overlay), Qt.QueuedConnection)
    emitter.purchase_pressed.connect(lambda: toggle_window(purchases), Qt.QueuedConnection)
    emitter.kda_pressed.connect(lambda: toggle_window(kda), Qt.QueuedConnection)
    emitter.analysis_pressed.connect(lambda: toggle_window(analysis), Qt.QueuedConnection)

    menu.hotkeys_changed.connect(register_hotkeys)
    register_hotkeys()

    # ── Меню по двойному клику на оверлее ──
    overlay.open_settings_callback = toggle_menu

    # ── Проверка патча в фоне, чтобы не тормозить запуск ──
    status_emitter = StatusEmitter()
    status_emitter.patch_status.connect(menu.set_patch_status)

    def check_patch_bg():
        try:
            info = patch_checker.status()
            status_emitter.patch_status.emit(patch_checker.format_status(info))
        except Exception as e:
            status_emitter.patch_status.emit(f"Патч Dota 2: ошибка проверки ({e})")

    menu.set_patch_status("Патч Dota 2: проверяю…")
    threading.Thread(target=check_patch_bg, daemon=True).start()

    print("[coach] готов к работе.")
    print("[coach] Del = меню | F5 = оверлей | F6 = покупки | F7 = KDA | F8 = ИИ")
    print("[coach] Нажми Ctrl+C для выхода.")

    def shutdown():
        clear_hotkeys()
        match_logger.log_event("SESSION", "Завершение Dota Coach")
        lock.unlock()

    app.aboutToQuit.connect(shutdown)

    try:
        exit_code = app.exec_()
    except KeyboardInterrupt:
        print("\n[coach] остановка")
        exit_code = 0

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
