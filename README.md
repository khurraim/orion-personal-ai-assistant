# ◈ ORION

> **O**perational **R**esponsive **I**ntelligence & **O**ptimization **N**etwork —
> a local, voice-driven personal AI assistant with a cyberpunk tactical HUD,
> packaged as a native Windows desktop app.

ORION listens for a wake word ("**hey orion**"), transcribes your spoken command,
**acknowledges it instantly** ("Right away sir"), asks a DeepSeek reasoning model
**which tool to run**, executes it, and speaks the result — while streaming live
status to a tactical heads-up display. New capabilities are added by **dropping a
single Python file into `tools/`**; no wiring required.

> **This README is the source of truth for the project.** It is written to be read
> top-to-bottom by a human or an LLM and to fully describe the system without
> needing to re-read the code. Section 12 is a quick map for agents.

---

## Table of Contents
1. [Feature summary](#1-feature-summary)
2. [Tool inventory](#2-tool-inventory)
3. [Quick start](#3-quick-start)
4. [Run modes & auto-start](#4-run-modes--auto-start)
5. [Runtime architecture](#5-runtime-architecture)
6. [Writing a tool](#6-writing-a-tool-the-extension-point)
7. [Configuration reference](#7-configuration-reference-env)
8. [HTTP & event API](#8-http--event-api)
9. [Data model (SQLite)](#9-data-model-sqlite)
10. [Design system](#10-design-system)
11. [Troubleshooting & gotchas](#11-troubleshooting--gotchas)
12. [Map for LLM agents](#12-map-for-llm-agents)

---

## 1. Feature summary

| Capability | Detail |
|---|---|
| **Wake word** | "orion", "hey orion", "okay orion" (configurable). Brings the desktop window to the foreground. |
| **Acknowledgement** | Speaks a random phrase ("Yes sir", "Right away sir") the instant a command is heard, before the slower reasoning step. |
| **Speech-to-text** | Google Web Speech via `SpeechRecognition` (online, no key). |
| **Reasoning / routing** | DeepSeek (`deepseek/deepseek-r1-0528`) over OpenRouter picks the tool + arguments for any command. |
| **Text-to-speech** | Offline Windows SAPI5 via `pyttsx3`. |
| **Tools** | Auto-discovered from `tools/*.py`. 10 built in (see §2). |
| **Persistence** | SQLite (`orion.db`) stores every message and tool run. |
| **UI** | Native desktop window (`pywebview`) showing a live HUD; system-tray background presence. |
| **Resilience** | If no API key / no network / empty model reply, a keyword fallback router still drives common tools. |
| **Pipeline** | Single-threaded "brain" processes commands one at a time — synchronous and ordered. |

---

## 2. Tool inventory

Each tool is auto-registered from its file in `tools/`. The AI selects one tool per
command based on these descriptions. The string a tool returns is what ORION speaks.

| Tool | File | What it does | Say something like |
|---|---|---|---|
| `open_youtube` | `open_youtube.py` | Plays a video on **YouTube** (online) in the browser. | "play lofi beats on youtube" |
| `play_video` | `play_video.py` | Finds and plays a **local** video file on any drive (prefers the largest match; scans D:/E: before C:). | "open deadpool film", "play my saved video called interview" |
| `news` | `news.py` | Latest headlines for a topic via Google News RSS. Fills the INTEL FEED panel. | "news about artificial intelligence" |
| `ram_usage` | `ram_usage.py` | Current RAM + CPU usage. | "what's my ram usage" |
| `list_folder` | `files.py` | **Read-only**: lists files/subfolders in a folder (resolves Desktop/Documents/Downloads/etc.). | "what's in my downloads folder" |
| `find_file` | `files.py` | **Read-only**: finds where a file/folder is (Windows index + bounded walk). | "where is my resume" |
| `market_summary` | `psx.py` | PSX condition: KSE-100 level/change + advancers/decliners. | "how is the stock market", "condition of the market" |
| `top_gainers` | `psx.py` | PSX stocks up the most today. | "which stocks are up", "top gainers" |
| `top_losers` | `psx.py` | PSX stocks down the most today. | "which stocks are down", "top losers" |
| `stock_quote` | `psx.py` | Price/change for one PSX ticker. | "price of OGDC", "how is HBL doing" |

**Read-only guarantee** for filesystem tools (`list_folder`, `find_file`) and
`play_video`: they only read names/metadata and (for video) *launch* a file in the
default player. No tool here creates, edits, renames, moves, or deletes anything.

**PSX tools** scrape the official Data Portal (`dps.psx.com.pk/market-watch` and
`/indices`) with BeautifulSoup, cached ~60 s. Pakistan-time market hours apply; data
reflects whatever the portal currently shows.

---

## 3. Quick start

Requires **Python 3.10+** on **Windows** (tested on 3.13 / Windows 10).

```powershell
cd C:\Users\Khurraim\Desktop\O.R.I.O.N

python -m venv .venv            # optional but recommended
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt

copy .env.example .env          # then edit .env and set OPENROUTER_API_KEY
python orion.py
```

A native ORION window opens. Say **"Orion, how is the stock market?"** or type a
command in the **TRANSMIT** box. Get an API key at <https://openrouter.ai/keys>.

> **Secrets live only in `.env`** (which is gitignored). Never put the API key in
> `.env.example` or any committed file — GitHub push protection will block it.
> Without a key, ORION still runs and uses keyword fallback routing for common tools.

---

## 4. Run modes & auto-start

```powershell
python orion.py               # native desktop window (default)
python orion.py --browser     # serve the HUD and open it in your default browser
python orion.py --minimized   # start hidden in the system tray (used by auto-start)
```

**Launch automatically on login:**

```powershell
python autostart.py           # install  (Startup shortcut, runs minimized to tray)
python autostart.py --status  # check
python autostart.py --remove  # uninstall
```

The shortcut runs ORION with `pythonw.exe` (no console) minimized to the tray, so it
is already listening for "hey orion" right after you log in; the wake word brings the
window forward. The tray icon's right-click menu has **Show ORION** and **Quit**.

---

## 5. Runtime architecture

```
                         ┌─────────────────────────────────────────────┐
   microphone ──► listener thread ──► wake word? ──► command_queue       │
                         │  (stt.py, Google STT)            │            │
   HUD "TRANSMIT" ───────┼──────── POST /api/command ───────┘            │
                         │                                  │            │
                         ▼                                  ▼            │
                   telemetry thread              brain thread (1 at a time)
                   (RAM/CPU → bus)               1. speak acknowledgement │
                                                 2. llm.route(command) ───┼─► OpenRouter
                                                 3. run chosen tool        │   (DeepSeek R1)
                                                 4. tts.speak(result)      │
                                                 5. persist to SQLite      │
                                                 6. publish events ────────┘
                                                          │
   pywebview window ◄── HTTP/SSE ◄── event bus (bus.py) ◄─┘
   (wake word also raises the window to the foreground)
```

**Threads** (all daemon, started by `assistant.start()`):
- **brain** — consumes `command_queue` one item at a time → acknowledge → `llm.route`
  → tool → `tts.speak`. Single-threaded on purpose: the pipeline is synchronous/ordered.
  Owns the `pyttsx3` engine (SAPI5 dislikes cross-thread use).
- **listener** — microphone → STT → wake-word match → enqueue command. Mic opens
  lazily only when listening is enabled, and pauses while the brain is busy speaking.
  On a wake word it also fires `assistant.on_wake` callbacks (the window raises itself).
- **telemetry** — pushes RAM/CPU to the HUD ~every 2 s.
- **http** — Werkzeug server (background thread) serving the HUD + SSE.
- **main thread** — the `pywebview` GUI loop (must own the main thread). In `--browser`
  mode it just sleeps and the server runs in the background thread.

**Routing contract** — `core/llm.py::route(command)` returns:
```json
{ "tool": "top_gainers" | null, "args": { "count": 5 }, "say": "short spoken line" }
```
If `tool` is `null`, ORION speaks `say` directly (general chat). `args` are filtered to
the tool's declared parameters before the call. DeepSeek R1 quirks are handled: `<think>`
blocks are stripped, JSON is extracted robustly, and if `content` is null/empty (R1
sometimes returns only a `reasoning` field) it falls back to `reasoning` then to keyword
routing. Any request failure also drops to `fallback_route`.

---

## 6. Writing a tool (the extension point)

Create a file in `tools/`. Importing it (done automatically at startup by
`core/loader.py`) registers it. **That is the only step.**

```python
# tools/weather.py
from core.tool import tool

@tool(
    name="weather",                                  # unique id the LLM selects
    description="Get the current weather for a city. Use for weather questions.",
    parameters={"city": "The city to get weather for"},   # {name: description}
    examples=["what's the weather in Lahore", "is it raining in Tokyo"],
)
def weather(city: str = "") -> str:
    # ... fetch data ...
    return f"It's 24 degrees and clear in {city}."   # spoken back to the user
```

**Contract**
- One or more `@tool(...)`-decorated functions per file; each `name` must be unique.
  (A single file may register several tools — e.g. `files.py` and `psx.py` do.)
- `parameters` is `{param_name: human_description}`. The router supplies values inferred
  from the command; only declared params are passed in.
- Return a short, **speech-friendly** string (no markdown). Return `""`/`None` to fall
  back to the router's `say` line.
- Files starting with `_` are ignored by the loader.
- Push rich data to the HUD anytime via `from core.bus import bus; bus.publish(...)`.
  Known event types the HUD renders: `news` (INTEL FEED), `files` (FILE SYSTEM panel).
- A tool that raises is caught: the error is logged to ACTIVITY and spoken as a failure.

After adding a file, **restart ORION**. It appears in **SEC_02 // TOOL REGISTRY** and the
AI can route to it immediately.

---

## 7. Configuration reference (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | — | OpenRouter key. Empty ⇒ keyword-fallback routing. **Keep only in `.env`.** |
| `OPENROUTER_MODEL` | `deepseek/deepseek-r1-0528` | Reasoning/routing model. |
| `OPENROUTER_VISION_MODEL` | `deepseek/deepseek-r1-0528` | Reserved for image input (unused by current tools). |
| `REASONING_EFFORT` | `low` | R1 reasoning budget: `low`/`medium`/`high`. `low` = faster. |
| `LLM_TEMPERATURE` / `LLM_MAX_TOKENS` / `REQUEST_TIMEOUT` | `0.3` / `800` / `60` | LLM call tuning. |
| `ASSISTANT_NAME` | `ORION` | Spoken/display name. |
| `WAKE_WORDS` | `orion,hey orion,okay orion` | Comma-separated activation phrases. |
| `VOICE_ENABLED` | `true` | Master switch for microphone listening. |
| `STT_LANGUAGE` | `en-US` | Speech recognition language (BCP-47). |
| `ENERGY_THRESHOLD` / `PAUSE_THRESHOLD` / `PHRASE_TIME_LIMIT` | `300` / `0.8` / `8` | Mic sensitivity & phrase bounds. |
| `TTS_RATE` | `178` | Speech rate. |
| `TTS_VOICE` | — | Substring of a SAPI5 voice name to prefer (e.g. `Zira`). |
| `ACK_ENABLED` | `true` | Speak an acknowledgement the instant a command is heard. |
| `ACK_PHRASES` | `Yes sir,Yes my lord,Yes Sire,Right away sir,At once sir,As you wish sir` | Pool of acknowledgement phrases (one chosen at random). |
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
| GET | `/api/state` | `{status, voice, listening, model, online}`. |
| GET | `/api/tools` | Registered tool specs `[{name, description, parameters, examples}]`. |
| GET | `/api/history` | `{messages, tool_runs}` from SQLite. |
| POST | `/api/command` | Body `{"text": "..."}` — inject a typed command. |
| POST | `/api/voice` | Body `{"enabled": bool}` — toggle the microphone. |
| GET | `/events` | **Server-Sent Events** stream. |

**SSE event types** (`{type, data, ts}`): `snapshot` (initial state+tools+history),
`state`, `telemetry`, `transcript`, `tool_run` (`status: start|done`), `news`, `files`,
`wake`, `log`. The HUD (`web/hud.js`) is purely a consumer of these.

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
Tokens — obsidian background `#0a0a0b`, **Cyan Pulse** `#00f2ff` (primary), **Logic Blue**
`#0066ff` (telemetry), **Alert Amber** `#ffb800` (warnings); **Sora** headings + **JetBrains
Mono** body; 45° clipped-corner panels with 1px frames, L-brackets, scan-lines, CRT glow,
segmented gauges, and a reactor "core" that changes energy with assistant state. Treat
`design.md` as the source of truth when editing `web/hud.css`. Panels: SEC_00 CORE,
SEC_01 TELEMETRY, SEC_02 TOOL REGISTRY, SEC_03 COMMS LOG, SEC_04 ACTIVITY, SEC_05 INTEL
FEED, SEC_06 SYSTEM LOG, SEC_07 FILE SYSTEM.

---

## 11. Troubleshooting & gotchas

| Symptom | Fix |
|---|---|
| No speech recognized | Set the correct default mic in Windows; lower `ENERGY_THRESHOLD`. STT needs internet. |
| `PyAudio` install fails | `pip install pipwin && pipwin install pyaudio`. App still runs without a mic (type commands). |
| No spoken replies | Another app may hold the audio device; try a different `TTS_VOICE`. |
| Window doesn't open | Ensure the **WebView2 Runtime** is installed (default on Win10/11). ORION auto-falls back to `--browser`. |
| Link badge shows "FALLBACK" | `OPENROUTER_API_KEY` missing/invalid in `.env`. |
| Responses feel slow | DeepSeek **R1** is a reasoning model; keep `REASONING_EFFORT=low`, or set a faster `OPENROUTER_MODEL`. |
| `git push` blocked for secret | The key must never be in a committed file — keep it only in `.env`, and rotate any key that was committed. |

**Non-obvious decisions (so they aren't "fixed" by mistake):**
- **R1 null content** — DeepSeek R1 may return `content: null` with text in a separate
  `reasoning` field; `llm.py` handles this and guards regexes against `None`.
- **`.ts` excluded from video extensions** — it collides with TypeScript files; `.m2ts`
  is kept.
- **`play_video` scans D:/E: before C:** and **prefers the largest match**, so it opens a
  full movie on a secondary drive rather than a small clip on C:; it also strips filler
  words ("film", "movie") from the query.
- **PSX scraping** depends on the dps.psx.com.pk HTML structure; if PSX changes their
  markup, update the column indices in `tools/psx.py`.
- **TTS engine is created in the brain thread only** (SAPI5 is not thread-safe).

---

## 12. Map for LLM agents

```
orion.py            entry point: boots DB+tools+threads, serves HUD, opens window
autostart.py        install/remove Windows login auto-start
config.py           all settings, read from .env
requirements.txt    deps: flask, werkzeug, python-dotenv, requests, SpeechRecognition,
                    PyAudio, pyttsx3, psutil, feedparser, beautifulsoup4, pywebview,
                    pystray, pillow, pywin32
.env / .env.example configuration (.env is gitignored — holds the API key)
design.md           the tactical HUD design system (UI source of truth)
orion.db            SQLite store (gitignored, auto-created)
core/
  assistant.py      orchestrator: brain/listener/telemetry threads, command pipeline,
                    acknowledgement, on_wake callbacks
  llm.py            OpenRouter/DeepSeek router (+ <think>/null handling) + keyword fallback
  stt.py            microphone + Google speech-to-text (degrades if no mic)
  tts.py            offline text-to-speech (pyttsx3 / SAPI5)
  tool.py           @tool decorator + global registry  (all_tools/get_tool/tool_specs)
  loader.py         imports every tools/*.py at startup (auto-registration)
  db.py             SQLite schema + helpers
  bus.py            thread-safe pub/sub event bus -> SSE
  desktop.py        native window (pywebview) + system tray + wake-to-front
tools/              open_youtube, play_video, news, ram_usage, files (list_folder+find_file),
                    psx (market_summary+top_gainers+top_losers+stock_quote)
web/                index.html, hud.css (implements design.md), hud.js (SSE client)
```

**To add behavior** → add a file in `tools/`. **To change the UI** → edit `web/` per
`design.md`. **To change the pipeline/threads or the acknowledgement** → `core/assistant.py`.
**To change routing/LLM handling** → `core/llm.py`. **To add config** → `config.py` + `.env(.example)`.
**Key invariants**: secrets live only in `.env`; the brain is single-threaded; tools return
speech-friendly strings; filesystem tools are read-only.
```
