# ◈ ORION

> **O**perational **R**esponsive **I**ntelligence & **O**ptimization **N**etwork —
> a local, voice-driven personal AI assistant with a cyberpunk tactical HUD,
> packaged as a native Windows desktop app.

ORION listens for a wake word ("**hey orion**"), transcribes your command, asks a
DeepSeek reasoning model **which tool to run**, executes it, and speaks the result —
all while streaming live status to a tactical heads-up display. New capabilities are
added by **dropping a single Python file into `tools/`**; no wiring required.

---

## Table of Contents
1. [Feature summary](#1-feature-summary)
2. [Quick start](#2-quick-start)
3. [Run modes & auto-start](#3-run-modes--auto-start)
4. [How it works (runtime architecture)](#4-how-it-works-runtime-architecture)
5. [Project layout](#5-project-layout)
6. [Writing a tool](#6-writing-a-tool-the-extension-point)
7. [Configuration reference](#7-configuration-reference-env)
8. [HTTP & event API](#8-http--event-api)
9. [Data model (SQLite)](#9-data-model-sqlite)
10. [Design system](#10-design-system)
11. [Troubleshooting](#11-troubleshooting)
12. [Glossary for LLM agents](#12-glossary-for-llm-agents)

---

## 1. Feature summary

| Capability | Detail |
|---|---|
| **Wake word** | "orion", "hey orion", "okay orion" (configurable). Pops the desktop window to the foreground. |
| **Speech-to-text** | Google Web Speech via `SpeechRecognition` (online, no key). |
| **Reasoning / routing** | DeepSeek (`deepseek/deepseek-r1-0528`) over OpenRouter chooses the tool + arguments for any command. |
| **Text-to-speech** | Offline Windows SAPI5 via `pyttsx3`. |
| **Tools** | Auto-discovered from `tools/*.py`. Ships with `open_youtube`, `play_video` (local), `news`, `ram_usage`, `list_folder`, `find_file` (read-only filesystem). |
| **Acknowledgement** | Speaks "Yes sir / Right away sir" the instant a command is heard (configurable via `ACK_PHRASES`). |
| **Persistence** | SQLite (`orion.db`) stores every message and tool run. |
| **UI** | Native desktop window (`pywebview`) showing a live HUD; system-tray background presence. |
| **Resilience** | If no API key / no network, a keyword fallback router still drives the built-in tools. |
| **Pipeline** | Single-threaded "brain" processes commands one at a time — synchronous and ordered. |

---

## 2. Quick start

Requires **Python 3.10+** on **Windows** (tested on 3.13 / Windows 10).

```powershell
cd C:\Users\Khurraim\Desktop\O.R.I.O.N

python -m venv .venv            # optional but recommended
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt

copy .env.example .env          # then edit .env and set OPENROUTER_API_KEY
python orion.py
```

A native ORION window opens. Say **"Orion, what's my RAM usage?"** or type a command in
the **TRANSMIT** box. Get an API key at <https://openrouter.ai/keys>.

> Without a key, ORION still runs and uses keyword fallback routing for the built-in tools.

---

## 3. Run modes & auto-start

```powershell
python orion.py               # native desktop window (default)
python orion.py --browser     # serve the HUD and open it in your default browser
python orion.py --minimized   # start hidden in the system tray (used by auto-start)
```

**Launch automatically on login:**

```powershell
python autostart.py           # install  (adds a Startup shortcut, runs minimized to tray)
python autostart.py --status  # check
python autostart.py --remove  # uninstall
```

The shortcut runs ORION with `pythonw.exe` (no console) minimized to the tray, so it is
already listening for "hey orion" right after you log in. Saying the wake word brings the
window to the front.

---

## 4. How it works (runtime architecture)

```
                         ┌─────────────────────────────────────────────┐
   microphone ──► listener thread ──► wake word? ──► command_queue       │
                         │  (stt.py, Google STT)            │            │
   HUD "TRANSMIT" ───────┼──────── POST /api/command ───────┘            │
                         │                                  │            │
                         ▼                                  ▼            │
                   telemetry thread              brain thread (1 at a time)
                   (RAM/CPU → bus)               1. llm.route(command)  ──┼──► OpenRouter
                                                 2. run chosen tool       │    (DeepSeek R1)
                                                 3. tts.speak(result)     │
                                                 4. persist to SQLite     │
                                                 5. publish events ───────┘
                                                          │
                         event bus (bus.py) ──► SSE /events ──► HUD (browser/pywebview)
```

**Threads** (all daemon, started by `assistant.start()`):
- **brain** — consumes `command_queue` one item at a time → `llm.route` → tool → `tts.speak`.
  Single-threaded on purpose: the whole pipeline is synchronous and ordered.
- **listener** — microphone → STT → wake-word match → enqueue command. Mic opens lazily
  only when listening is enabled, and pauses while the brain is busy speaking.
- **telemetry** — pushes RAM/CPU to the HUD ~every 2 s.
- **http** — Werkzeug server (in a background thread) serving the HUD + SSE.
- **main thread** — the `pywebview` GUI loop (must own the main thread).

**Routing contract** — `llm.route(command)` returns:
```json
{ "tool": "open_youtube" | null, "args": { "...": "..." }, "say": "short spoken line" }
```
If `tool` is `null`, ORION speaks `say` directly (general chat). Tool `args` are filtered to
the tool's declared parameters before calling it. DeepSeek R1 `<think>…</think>` blocks are
stripped and the JSON object is extracted robustly; on any failure, `llm.fallback_route`
(keyword matching) is used instead.

---

## 5. Project layout

```
O.R.I.O.N/
├── orion.py            # entry point: boots DB, tools, threads; serves HUD; opens window
├── autostart.py        # install/remove Windows login auto-start
├── config.py           # all settings, read from .env
├── requirements.txt
├── .env / .env.example # configuration (.env is gitignored — holds the API key)
├── design.md           # the ORION Tactical Interface design system (source of truth for UI)
├── orion.db            # SQLite store (created on first run, gitignored)
├── core/
│   ├── assistant.py    # orchestrator: threads, command pipeline, wake callbacks
│   ├── llm.py          # OpenRouter/DeepSeek intent router + keyword fallback
│   ├── stt.py          # microphone + Google speech-to-text (degrades if no mic)
│   ├── tts.py          # offline text-to-speech (pyttsx3 / SAPI5)
│   ├── tool.py         # @tool decorator + global registry (the tool contract)
│   ├── loader.py       # imports every tools/*.py at startup (auto-registration)
│   ├── db.py           # SQLite schema + helpers
│   ├── bus.py          # thread-safe pub/sub event bus → SSE
│   └── desktop.py      # native window (pywebview) + system tray + wake-to-front
├── tools/              # ← DROP A .py FILE HERE TO ADD A CAPABILITY
│   ├── open_youtube.py # play a video on YouTube (online)
│   ├── play_video.py   # find & play a LOCAL video from the drive by keywords
│   ├── news.py
│   ├── ram_usage.py
│   └── files.py        # read-only: list_folder + find_file
└── web/                # the HUD (served at /)
    ├── index.html
    ├── hud.css         # implements design.md
    └── hud.js          # SSE client + interactions
```

---

## 6. Writing a tool (the extension point)

Create a file in `tools/`. Importing it (done automatically at startup) registers it. **That is
the only step.** The string a tool returns is what ORION speaks.

```python
# tools/weather.py
from core.tool import tool

@tool(
    name="weather",                                  # unique id the LLM selects
    description="Get the current weather for a city. Use for weather questions.",
    parameters={"city": "The city to get weather for"},   # {name: description}; LLM fills these
    examples=["what's the weather in Lahore", "is it raining in Tokyo"],
)
def weather(city: str = "") -> str:
    # ... fetch data ...
    return f"It's 24 degrees and clear in {city}."   # spoken back to the user
```

**Rules / contract**
- Exactly one `@tool(...)`-decorated function per concept; `name` must be unique.
- `parameters` is `{param_name: human_description}`. The router supplies values inferred from
  the command; only declared params are passed in.
- Return a short, **speech-friendly** string (no markdown). Return `""`/`None` to fall back to
  the router's `say` line.
- Files starting with `_` are ignored by the loader.
- To push rich data to the HUD, publish an event: `from core.bus import bus; bus.publish("news", {...})`
  (see `tools/news.py`, which renders into the INTEL FEED panel).
- A tool that raises is caught: the error is logged to ACTIVITY and spoken as a failure.

After adding a file, restart ORION. It appears in **SEC_02 // TOOL REGISTRY** and the AI can
route to it immediately.

---

## 7. Configuration reference (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | — | OpenRouter key. Empty ⇒ keyword-fallback routing. |
| `OPENROUTER_MODEL` | `deepseek/deepseek-r1-0528` | Reasoning/routing model. |
| `OPENROUTER_VISION_MODEL` | `deepseek/deepseek-r1-0528` | Reserved for image input (no current tool uses it). |
| `REASONING_EFFORT` | `low` | R1 reasoning budget: `low`/`medium`/`high`. `low` = faster. |
| `LLM_TEMPERATURE` / `LLM_MAX_TOKENS` / `REQUEST_TIMEOUT` | `0.3` / `800` / `60` | LLM call tuning. |
| `ASSISTANT_NAME` | `ORION` | Spoken/display name. |
| `WAKE_WORDS` | `orion,hey orion,okay orion` | Comma-separated activation phrases. |
| `VOICE_ENABLED` | `true` | Master switch for microphone listening. |
| `STT_LANGUAGE` | `en-US` | Speech recognition language (BCP-47). |
| `ENERGY_THRESHOLD` / `PAUSE_THRESHOLD` / `PHRASE_TIME_LIMIT` | `300` / `0.8` / `8` | Mic sensitivity & phrase bounds. |
| `TTS_RATE` | `178` | Speech rate (words/min-ish). |
| `TTS_VOICE` | — | Substring of a SAPI5 voice name to prefer (e.g. `Zira`). |
| `UI_MODE` | `window` | `window` (native app) or `browser`. |
| `START_MINIMIZED` | `false` | Start hidden in the tray. |
| `ENABLE_TRAY` | `true` | Keep a system-tray icon. |
| `ORION_HOST` / `ORION_PORT` | `127.0.0.1` / `5000` | HUD server bind address. |
| `AUTO_OPEN_HUD` | `true` | In browser mode, open the browser on launch. |

CLI flags override env: `--browser`, `--minimized`.

---

## 8. HTTP & event API

Served by Flask at `http://127.0.0.1:5000`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | The HUD page. |
| GET | `/static/*` | HUD assets (`web/`). |
| GET | `/api/state` | Current `{status, voice, listening, model, online}`. |
| GET | `/api/tools` | Registered tool specs `[{name, description, parameters, examples}]`. |
| GET | `/api/history` | `{messages, tool_runs}` from SQLite. |
| POST | `/api/command` | Body `{"text": "..."}` — inject a typed command. |
| POST | `/api/voice` | Body `{"enabled": bool}` — toggle the microphone. |
| GET | `/events` | **Server-Sent Events** stream (see below). |

**SSE event types** (`{type, data, ts}`): `snapshot` (initial state+tools+history),
`state`, `telemetry`, `transcript`, `tool_run` (`status: start|done`), `news`, `files`, `wake`, `log`.
The HUD (`web/hud.js`) is purely a consumer of these events.

---

## 9. Data model (SQLite)

`orion.db` — two tables (`core/db.py`):

```sql
messages(  id, ts, role TEXT /* user|orion */, source TEXT, content TEXT )
tool_runs( id, ts, tool TEXT, args TEXT /* JSON */, result TEXT, duration_ms INT, success INT )
```

---

## 10. Design system

The UI implements [`design.md`](design.md): **Cyberpunk Minimalist × Military-Grade HUD**.
Key tokens — obsidian background `#0a0a0b`, **Cyan Pulse** `#00f2ff` (primary), **Logic Blue**
`#0066ff` (telemetry), **Alert Amber** `#ffb800` (warnings); **Sora** headings + **JetBrains
Mono** body; 45° clipped-corner panels with 1px frames, L-brackets, scan-lines, CRT glow,
segmented gauges, and a reactor "core" that changes energy with assistant state. Treat
`design.md` as the source of truth when modifying `web/hud.css`.

---

## 11. Troubleshooting

| Symptom | Fix |
|---|---|
| No speech recognized | Set the correct default mic in Windows; lower `ENERGY_THRESHOLD`. STT needs internet. |
| `PyAudio` install fails | `pip install pipwin && pipwin install pyaudio`. App still runs without a mic (type commands). |
| No spoken replies | Another app may hold the audio device; try a different `TTS_VOICE`. |
| Window doesn't open | Ensure the **WebView2 Runtime** is installed (default on Win10/11). ORION auto-falls back to `--browser`. |
| Link badge shows "FALLBACK" | `OPENROUTER_API_KEY` is missing/invalid in `.env`. |
| Responses feel slow | DeepSeek **R1** is a reasoning model; keep `REASONING_EFFORT=low`, or set a faster `OPENROUTER_MODEL`. |

---

## 12. Glossary for LLM agents

- **Tool** — a `@tool`-decorated function in `tools/`. The unit of capability. Registry lives in
  `core/tool.py` (`all_tools()`, `get_tool()`, `tool_specs()`).
- **Router** — `core/llm.py::route(command) → {tool, args, say}`. Decides which tool runs.
  Falls back to `fallback_route` (keywords) without a key/network.
- **Brain** — the single consumer thread in `core/assistant.py` (`process_command`,
  `_brain_loop`). All command execution is serialized here.
- **Bus** — `core/bus.py::bus`, a pub/sub used to stream events to the HUD via SSE.
- **Wake callback** — `assistant.on_wake(cb)`; `core/desktop.py` registers one to raise the
  window when a wake word is heard.
- **To add behavior**: add a file in `tools/`. **To change the UI**: edit `web/` per `design.md`.
  **To change pipeline/threads**: edit `core/assistant.py`. **To change routing**: edit `core/llm.py`.
```
