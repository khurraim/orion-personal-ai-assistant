"""Central configuration for ORION. All values are overridable via .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# --- OpenRouter / DeepSeek -------------------------------------------------
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-r1-0528").strip()
OPENROUTER_VISION_MODEL = os.getenv("OPENROUTER_VISION_MODEL", "deepseek/deepseek-r1-0528").strip()
OPENROUTER_APP_TITLE = os.getenv("OPENROUTER_APP_TITLE", "ORION")
OPENROUTER_APP_URL = os.getenv("OPENROUTER_APP_URL", "http://localhost")

REASONING_EFFORT = os.getenv("REASONING_EFFORT", "low").strip().lower()
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.3"))
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "800"))
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "60"))

# --- Identity / voice ------------------------------------------------------
ASSISTANT_NAME = os.getenv("ASSISTANT_NAME", "ORION")
WAKE_WORDS = [w.strip().lower() for w in os.getenv("WAKE_WORDS", "orion,hey orion,okay orion").split(",") if w.strip()]
VOICE_ENABLED = _bool("VOICE_ENABLED", True)

STT_LANGUAGE = os.getenv("STT_LANGUAGE", "en-US")
ENERGY_THRESHOLD = int(os.getenv("ENERGY_THRESHOLD", "300"))
PAUSE_THRESHOLD = float(os.getenv("PAUSE_THRESHOLD", "0.8"))
PHRASE_TIME_LIMIT = int(os.getenv("PHRASE_TIME_LIMIT", "8"))

TTS_RATE = int(os.getenv("TTS_RATE", "178"))
TTS_VOICE = os.getenv("TTS_VOICE", "").strip()

# Spoken acknowledgement said the instant a command is received (before the
# slower reasoning step), so you know ORION heard you.
ACK_ENABLED = _bool("ACK_ENABLED", True)
ACK_PHRASES = [p.strip() for p in os.getenv(
    "ACK_PHRASES",
    "Yes sir,Yes my lord,Yes Sire,Right away sir,At once sir,As you wish sir",
).split(",") if p.strip()]

# --- Server / UI -----------------------------------------------------------
HOST = os.getenv("ORION_HOST", "127.0.0.1")
PORT = int(os.getenv("ORION_PORT", "5000"))
AUTO_OPEN_HUD = _bool("AUTO_OPEN_HUD", True)

# UI_MODE: "window" = native desktop window (pywebview) | "browser" = open in browser
UI_MODE = os.getenv("UI_MODE", "window").strip().lower()
# Start hidden/minimised to the system tray (used for boot auto-start).
START_MINIMIZED = _bool("START_MINIMIZED", False)
# Keep a system-tray icon so ORION can run in the background.
ENABLE_TRAY = _bool("ENABLE_TRAY", True)

# --- Paths -----------------------------------------------------------------
DB_PATH = ROOT / "orion.db"
WEB_DIR = ROOT / "web"
TOOLS_PACKAGE = "tools"
