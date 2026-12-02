"""Озвучка подсказок (pyttsx3).

Экземпляр создаётся лениво и берёт настройки из config.json, поэтому
громкость и скорость из меню реально применяются (раньше они
игнорировались).
"""

from __future__ import annotations

import threading
import time

try:
    import pyttsx3

    _TTS_AVAILABLE = True
except ImportError:
    pyttsx3 = None
    _TTS_AVAILABLE = False
    print("[tts] pyttsx3 не установлен — озвучка отключена")


class TTS:
    def __init__(self, enabled=True, volume=0.9, rate=180):
        self.enabled = bool(enabled) and _TTS_AVAILABLE
        self.engine = None
        self.lock = threading.Lock()
        self.last_spoken = {}
        self.volume = volume
        self.rate = rate

        if not self.enabled:
            return

        try:
            self.engine = pyttsx3.init()

            for voice in self.engine.getProperty("voices"):
                vid = (voice.id or "").lower()
                vname = (voice.name or "").lower()
                if "ru" in vid or "russian" in vname or "irina" in vname:
                    self.engine.setProperty("voice", voice.id)
                    break

            self.engine.setProperty("rate", int(rate))
            self.engine.setProperty("volume", float(volume))
        except Exception as e:
            print(f"[tts] ошибка инициализации: {e}")
            self.enabled = False

    def say(self, text, key=None, cooldown=30):
        if not self.enabled or not text:
            return

        now = time.time()
        if key:
            last = self.last_spoken.get(key, 0)
            if now - last < cooldown:
                return
            self.last_spoken[key] = now

        threading.Thread(target=self._speak, args=(text,), daemon=True).start()

    def _speak(self, text):
        try:
            with self.lock:
                self.engine.say(text)
                self.engine.runAndWait()
        except Exception as e:
            print(f"[tts] ошибка речи: {e}")


_tts = None


def configure(enabled=True, volume=0.9, rate=180):
    """Пересоздать движок с новыми настройками."""
    global _tts
    _tts = TTS(enabled=enabled, volume=volume, rate=rate)
    return _tts


def configure_from_settings():
    try:
        import settings

        tts_cfg = settings.get("tts") or {}
        return configure(
            enabled=tts_cfg.get("enabled", True),
            volume=tts_cfg.get("volume", 0.9),
            rate=tts_cfg.get("rate", 180),
        )
    except Exception as e:
        print(f"[tts] не удалось прочитать настройки: {e}")
        return configure(enabled=False)


def _instance():
    global _tts
    if _tts is None:
        configure_from_settings()
    return _tts


def say(text, key=None, cooldown=30):
    _instance().say(text, key=key, cooldown=cooldown)


def set_enabled(value):
    inst = _instance()
    inst.enabled = bool(value) and _TTS_AVAILABLE


def is_available():
    return _TTS_AVAILABLE
