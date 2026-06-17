"""The ORION orchestrator.

Threads
-------
- brain     : consumes one command at a time and runs route -> tool -> speak.
              Single-threaded by design, which keeps the whole pipeline
              synchronous and ordered (the user asked for synchronous).
- listener  : microphone -> STT -> wake-word detection -> enqueues commands.
- telemetry : pushes RAM/CPU to the HUD a couple of times a second.

Commands can also be injected from the HUD (typed) via submit_command().
"""
import queue
import random
import threading
import time

import config
from core import db, llm, stt, tts
from core.bus import bus
from core.tool import get_tool

# ---- shared runtime state -------------------------------------------------
_command_queue: "queue.Queue[tuple[str, str]]" = queue.Queue()
_busy = threading.Event()             # set while the brain is processing/speaking
_listen_enabled = threading.Event()   # mic actively listening for the wake word
_state = {
    "status": "BOOTING",
    "voice": False,
    "listening": False,
    "model": config.OPENROUTER_MODEL,
    "online": bool(config.OPENROUTER_API_KEY),
}


def get_state() -> dict:
    return dict(_state)


def set_status(status: str) -> None:
    _state["status"] = status
    _state["listening"] = _listen_enabled.is_set()
    bus.publish("state", get_state())


def set_listening(enabled: bool) -> None:
    if enabled and stt.AUDIO_AVAILABLE:
        _listen_enabled.set()
    else:
        _listen_enabled.clear()
    set_status(_state["status"])


def submit_command(text: str, source: str = "hud") -> None:
    text = (text or "").strip()
    if text:
        _command_queue.put((text, source))


# Callbacks invoked when a wake word is heard (e.g. the desktop window uses this
# to pop itself to the foreground). Registered by core.desktop.
_wake_callbacks: list = []


def on_wake(callback) -> None:
    _wake_callbacks.append(callback)


def _fire_wake(text: str) -> None:
    bus.publish("wake", {"text": text})
    for cb in list(_wake_callbacks):
        try:
            cb()
        except Exception as exc:  # noqa: BLE001
            bus.log(f"wake callback error: {exc}", level="warn")


# ---- wake-word helpers ----------------------------------------------------
def _match_wake(text: str) -> "tuple[str, str] | None":
    """Return (wake_phrase, command_remainder) if a wake word is present."""
    low = text.lower()
    for phrase in config.WAKE_WORDS:
        idx = low.find(phrase)
        if idx != -1:
            remainder = text[idx + len(phrase):]
            remainder = remainder.lstrip(" ,.;:!?-").strip()
            return phrase, remainder
    return None


def _chirp() -> None:
    """Short acknowledgement beep (Windows). Silent no-op elsewhere."""
    try:
        import winsound

        winsound.Beep(880, 90)
    except Exception:  # noqa: BLE001
        pass


# ---- the brain ------------------------------------------------------------
def process_command(text: str, source: str = "voice") -> None:
    text = text.strip()
    if not text:
        return

    db.log_message("user", text, source)
    bus.publish("transcript", {"role": "user", "text": text, "source": source})

    # Immediate spoken acknowledgement so the user knows the command landed,
    # before the (slower) reasoning step runs.
    if config.ACK_ENABLED and config.ACK_PHRASES:
        ack = random.choice(config.ACK_PHRASES)
        bus.publish("state", {**get_state(), "status": "ACK"})
        tts.speak(ack)

    set_status("THINKING")
    decision = llm.route(text)
    tool_name = decision.get("tool")
    say = decision.get("say", "")
    args = decision.get("args") or {}

    spoken = ""
    if tool_name:
        tool = get_tool(tool_name)
        if tool is None:
            spoken = say or f"I don't have a tool called {tool_name}."
        else:
            filtered = {k: v for k, v in args.items() if k in tool.parameters}
            bus.publish("tool_run", {"tool": tool_name, "args": filtered, "status": "start"})
            set_status("EXECUTING")
            start = time.time()
            try:
                result = tool.run(**filtered)
                ok = True
            except Exception as exc:  # noqa: BLE001
                result = f"The {tool_name} tool failed: {exc}"
                ok = False
            duration_ms = int((time.time() - start) * 1000)
            db.log_tool_run(tool_name, filtered, result, duration_ms, ok)
            bus.publish("tool_run", {
                "tool": tool_name, "args": filtered, "status": "done",
                "result": result, "ok": ok, "ms": duration_ms,
            })
            spoken = result or say
    else:
        spoken = say or "I'm not sure how to help with that yet."

    db.log_message("orion", spoken, source)
    bus.publish("transcript", {"role": "orion", "text": spoken})

    set_status("SPEAKING")
    tts.speak(spoken)
    set_status("IDLE")


def _brain_loop() -> None:
    while True:
        text, source = _command_queue.get()
        _busy.set()
        try:
            process_command(text, source)
        except Exception as exc:  # noqa: BLE001
            bus.log(f"Brain error: {exc}", level="error")
        finally:
            _busy.clear()
            set_status("IDLE")


# ---- the listener ---------------------------------------------------------
def _capture(recognizer, mic, timeout=None) -> "str | None":
    try:
        with mic as source:
            audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=config.PHRASE_TIME_LIMIT)
    except stt.WaitTimeoutError:
        return None
    except Exception:  # noqa: BLE001
        return None
    try:
        return stt.recognize(recognizer, audio)
    except stt.UnknownValueError:
        return None
    except stt.RequestError as exc:
        bus.log(f"Speech recognition error: {exc}", level="warn")
        return None


def _listener_loop() -> None:
    if not stt.AUDIO_AVAILABLE:
        return

    recognizer = None
    mic = None
    while True:
        if _busy.is_set() or not _listen_enabled.is_set():
            time.sleep(0.05)
            continue

        # Lazily open + calibrate the microphone the first time listening is
        # actually enabled, so booting with voice off never grabs the device.
        if recognizer is None:
            try:
                recognizer = stt.make_recognizer()
                mic = stt.make_microphone()
                with mic as source:
                    recognizer.adjust_for_ambient_noise(source, duration=1.0)
                bus.log("Microphone calibrated. Wake words: " + ", ".join(config.WAKE_WORDS))
            except Exception as exc:  # noqa: BLE001
                bus.log(f"Microphone init failed ({exc}). Voice disabled; use the HUD.", level="error")
                _listen_enabled.clear()
                set_listening(False)
                recognizer = None
                continue

        set_status("LISTENING")
        text = _capture(recognizer, mic)
        if not text or _busy.is_set():
            continue

        match = _match_wake(text)
        if match is None:
            continue
        _phrase, command = match
        _fire_wake(text)

        if not command:
            # Heard only the wake word — chirp and grab the follow-up command.
            _chirp()
            set_status("LISTENING")
            command = _capture(recognizer, mic, timeout=5) or ""

        if command.strip():
            _command_queue.put((command.strip(), "voice"))


def _telemetry_loop() -> None:
    try:
        import psutil
    except Exception as exc:  # noqa: BLE001
        bus.log(f"psutil unavailable ({exc}); telemetry disabled.", level="warn")
        return
    psutil.cpu_percent(interval=None)  # prime the meter
    while True:
        vm = psutil.virtual_memory()
        bus.publish("telemetry", {
            "ram_percent": round(vm.percent, 1),
            "ram_used_gb": round(vm.used / (1024 ** 3), 2),
            "ram_total_gb": round(vm.total / (1024 ** 3), 2),
            "cpu_percent": round(psutil.cpu_percent(interval=None), 1),
        })
        time.sleep(2.0)


# ---- startup --------------------------------------------------------------
def start() -> None:
    """Spin up brain, listener and telemetry threads (daemon)."""
    _state["voice"] = stt.AUDIO_AVAILABLE
    if stt.AUDIO_AVAILABLE and config.VOICE_ENABLED:
        _listen_enabled.set()

    threading.Thread(target=_brain_loop, name="orion-brain", daemon=True).start()
    threading.Thread(target=_telemetry_loop, name="orion-telemetry", daemon=True).start()
    if stt.AUDIO_AVAILABLE:
        threading.Thread(target=_listener_loop, name="orion-listener", daemon=True).start()

    set_status("IDLE")
