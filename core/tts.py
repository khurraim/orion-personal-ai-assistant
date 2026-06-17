"""Offline text-to-speech via pyttsx3 (Windows SAPI5).

The engine is created lazily inside whichever thread first calls speak(), and
only ever used from that one thread — pyttsx3 + SAPI5 do not like being driven
across threads. ORION drives all speech from its single 'brain' thread.
"""
import config
from core.bus import bus

_engine = None
_failed = False


def _ensure_engine():
    global _engine, _failed
    if _engine is not None or _failed:
        return _engine
    try:
        import pyttsx3

        eng = pyttsx3.init()
        eng.setProperty("rate", config.TTS_RATE)
        if config.TTS_VOICE:
            for voice in eng.getProperty("voices"):
                if config.TTS_VOICE.lower() in (voice.name or "").lower():
                    eng.setProperty("voice", voice.id)
                    break
        _engine = eng
    except Exception as exc:  # noqa: BLE001
        _failed = True
        bus.log(f"Text-to-speech unavailable ({exc}). Replies will be text-only.", level="warn")
    return _engine


def speak(text: str) -> None:
    text = (text or "").strip()
    if not text:
        return
    engine = _ensure_engine()
    if engine is None:
        return
    try:
        engine.say(text)
        engine.runAndWait()
    except Exception as exc:  # noqa: BLE001
        bus.log(f"TTS error: {exc}", level="warn")
