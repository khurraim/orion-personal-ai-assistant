"""ORION entry point.

Boots the tool registry, the SQLite store and the assistant threads, then
serves the tactical HUD and a Server-Sent-Events stream that pushes live state
(transcripts, tool runs, telemetry) to the browser.

    python orion.py
"""
import json
import queue
import sys
import threading
import time
import webbrowser

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.serving import make_server

import config
from core import assistant, db
from core.bus import bus
from core.loader import load_tools
from core.tool import tool_specs

app = Flask(__name__, static_folder=str(config.WEB_DIR), static_url_path="/static")


# --- HUD pages -------------------------------------------------------------
@app.route("/")
def index():
    return send_from_directory(str(config.WEB_DIR), "index.html")


# --- read APIs -------------------------------------------------------------
@app.route("/api/state")
def api_state():
    return jsonify(assistant.get_state())


@app.route("/api/tools")
def api_tools():
    return jsonify(tool_specs())


@app.route("/api/history")
def api_history():
    return jsonify({
        "messages": db.recent_messages(40),
        "tool_runs": db.recent_tool_runs(20),
    })


# --- write APIs ------------------------------------------------------------
@app.route("/api/command", methods=["POST"])
def api_command():
    text = (request.get_json(silent=True) or {}).get("text", "")
    assistant.submit_command(text, source="hud")
    return jsonify({"ok": True})


@app.route("/api/voice", methods=["POST"])
def api_voice():
    enabled = bool((request.get_json(silent=True) or {}).get("enabled", True))
    assistant.set_listening(enabled)
    return jsonify({"ok": True, "listening": assistant.get_state()["listening"]})


# --- live event stream (SSE) ----------------------------------------------
def _snapshot() -> dict:
    return {
        "state": assistant.get_state(),
        "tools": tool_specs(),
        "messages": db.recent_messages(40),
        "tool_runs": db.recent_tool_runs(20),
    }


@app.route("/events")
def events():
    def stream():
        q = bus.subscribe()
        try:
            yield f"data: {json.dumps({'type': 'snapshot', 'data': _snapshot()})}\n\n"
            while True:
                try:
                    msg = q.get(timeout=15)
                    yield f"data: {json.dumps(msg)}\n\n"
                except queue.Empty:
                    yield ": keepalive\n\n"   # comment line keeps the socket open
        finally:
            bus.unsubscribe(q)

    return Response(stream(), mimetype="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    })


def _banner(tool_count: int, mode: str) -> None:
    online = "ONLINE" if config.OPENROUTER_API_KEY else "OFFLINE (keyword fallback)"
    print("=" * 60, flush=True)
    print(f"  {config.ASSISTANT_NAME} // Operational Responsive Intelligence", flush=True)
    print(f"  Reasoning core : {config.OPENROUTER_MODEL}  [{online}]", flush=True)
    print(f"  Tools loaded   : {tool_count}", flush=True)
    print(f"  Interface      : {mode}", flush=True)
    print(f"  HUD            : http://{config.HOST}:{config.PORT}", flush=True)
    print("=" * 60, flush=True)


def main() -> None:
    # CLI overrides: --browser forces a browser tab, --minimized starts in tray.
    mode = "browser" if "--browser" in sys.argv else config.UI_MODE
    start_minimized = config.START_MINIMIZED or "--minimized" in sys.argv

    db.init_db()
    count = load_tools()
    assistant.start()
    _banner(count, mode)

    url = f"http://{config.HOST}:{config.PORT}"

    # Serve Flask in a background thread so the main thread is free for the
    # native window (pywebview requires the GUI loop to own the main thread).
    server = make_server(config.HOST, config.PORT, app, threaded=True)
    threading.Thread(target=server.serve_forever, name="orion-http", daemon=True).start()

    if mode == "window":
        try:
            from core import desktop
            desktop.run(url, start_minimized=start_minimized)   # blocks until closed
        except Exception as exc:  # noqa: BLE001
            bus.log(f"Desktop window unavailable ({exc}); falling back to browser.", level="warn")
            mode = "browser"

    if mode == "browser":
        if config.AUTO_OPEN_HUD:
            threading.Timer(1.0, lambda: webbrowser.open(url)).start()
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass

    server.shutdown()


if __name__ == "__main__":
    main()
