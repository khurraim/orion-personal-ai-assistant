"""Native desktop window (pywebview) + optional system-tray presence.

ORION's HUD is served over HTTP by Flask; this module wraps it in a real
desktop window instead of a browser tab, keeps a tray icon so it can live in
the background, and brings the window to the foreground whenever a wake word
("hey orion") is detected.

pywebview *must* own the main thread, so orion.py runs Flask in a background
thread and calls run() last.
"""
import threading

import config
from core import assistant
from core.bus import bus

_window = None
_tray = None


def _bring_to_front() -> None:
    """Restore + focus the window. Safe to call from any thread."""
    if _window is None:
        return
    try:
        _window.restore()       # un-minimise
        _window.show()          # un-hide (if started hidden / in tray)
        _window.on_top = True   # flash above other windows...
        _window.on_top = False  # ...then release so it isn't permanently pinned
    except Exception as exc:  # noqa: BLE001
        bus.log(f"Could not raise window: {exc}", level="warn")


def _build_tray():
    """Create a pystray icon, or return None if pystray/PIL aren't available."""
    try:
        import pystray
        from PIL import Image, ImageDraw
    except Exception:  # noqa: BLE001
        return None

    img = Image.new("RGB", (64, 64), (10, 10, 11))
    d = ImageDraw.Draw(img)
    d.ellipse((10, 10, 54, 54), outline=(0, 242, 255), width=3)
    d.ellipse((24, 24, 40, 40), fill=(0, 242, 255))

    def _show(icon, item):
        _bring_to_front()

    def _quit(icon, item):
        icon.stop()
        if _window is not None:
            try:
                _window.destroy()
            except Exception:  # noqa: BLE001
                pass

    menu = pystray.Menu(
        pystray.MenuItem("Show ORION", _show, default=True),
        pystray.MenuItem("Quit", _quit),
    )
    return pystray.Icon("orion", img, "ORION", menu)


def run(url: str, start_minimized: bool = False) -> None:
    """Open the HUD in a native window and block until it is closed."""
    global _window, _tray
    import webview

    _window = webview.create_window(
        "ORION // TACTICAL INTERFACE",
        url,
        width=1320,
        height=860,
        min_size=(960, 640),
        background_color="#0a0a0b",
    )

    # Pop to the foreground whenever a wake word is heard.
    assistant.on_wake(_bring_to_front)

    if config.ENABLE_TRAY:
        _tray = _build_tray()
        if _tray is not None:
            _tray.run_detached()
        else:
            bus.log("Tray unavailable (install pystray + pillow). Running without it.", level="warn")

    def _after_start():
        if start_minimized and _window is not None:
            try:
                _window.minimize()
            except Exception:  # noqa: BLE001
                pass

    webview.start(_after_start)   # blocks on the main thread

    if _tray is not None:
        try:
            _tray.stop()
        except Exception:  # noqa: BLE001
            pass
