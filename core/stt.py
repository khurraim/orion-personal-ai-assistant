"""Speech-to-text: microphone capture + Google Web Speech recognition.

SpeechRecognition/PyAudio import is wrapped so the rest of ORION still runs
(HUD + typed commands) on machines with no microphone or no PyAudio wheel.
"""
import config
from core.bus import bus

AUDIO_AVAILABLE = False
_sr = None

try:
    import speech_recognition as _sr  # noqa: N816

    # Probe that a PyAudio backend actually exists.
    _sr.Microphone  # noqa: B018
    AUDIO_AVAILABLE = True
except Exception as exc:  # noqa: BLE001
    bus.log(f"Voice input unavailable ({exc}). HUD command line still works.", level="warn")


def make_recognizer():
    r = _sr.Recognizer()
    r.energy_threshold = config.ENERGY_THRESHOLD
    r.dynamic_energy_threshold = True
    r.pause_threshold = config.PAUSE_THRESHOLD
    return r


def make_microphone():
    return _sr.Microphone()


def recognize(recognizer, audio) -> str:
    """Transcribe captured audio. Raises sr.UnknownValueError / sr.RequestError."""
    return recognizer.recognize_google(audio, language=config.STT_LANGUAGE)


# Re-export exception types for the listener loop (guarded for no-audio case).
if AUDIO_AVAILABLE:
    UnknownValueError = _sr.UnknownValueError
    RequestError = _sr.RequestError
    WaitTimeoutError = _sr.WaitTimeoutError
else:  # placeholders so imports never fail
    class UnknownValueError(Exception):
        pass

    class RequestError(Exception):
        pass

    class WaitTimeoutError(Exception):
        pass
