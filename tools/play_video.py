"""Find a LOCAL video file on the computer by keywords and play it.

Searches the drive (Windows Search index first, bounded folder walk as a
fallback), picks the video whose filename best matches the spoken keywords, and
opens it in the system's default video player via os.startfile.

This is the offline/local counterpart to the open_youtube tool: use it when the
user wants to watch a video they already have saved.
"""
import os
import re
import time
from pathlib import Path

from core.bus import bus
from core.tool import tool

HOME = Path.home()

VIDEO_EXTS = {
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm",
    ".m4v", ".mpg", ".mpeg", ".3gp", ".m2ts",
    # NOTE: ".ts" is intentionally excluded — it collides with TypeScript files.
}

_SKIP_DIRS = {
    "appdata", "$recycle.bin", "windows", "program files", "program files (x86)",
    "programdata", "node_modules", ".git", ".venv", "venv", "__pycache__",
    "system volume information", ".cache",
}


def _keywords(query: str) -> "list[str]":
    return [w for w in re.split(r"\s+", query.lower().strip()) if w]


def _index_videos(keywords: "list[str]", limit: int) -> "list[str] | None":
    """Query the Windows Search index for video files matching any keyword."""
    try:
        import pythoncom
        import win32com.client
    except Exception:  # noqa: BLE001
        return None

    name_clause = " OR ".join(
        f"System.FileName LIKE '%{k.replace(chr(39), chr(39) * 2)}%'" for k in keywords
    ) or "System.FileName LIKE '%'"
    ext_clause = " OR ".join(f"System.FileExtension = '{e}'" for e in VIDEO_EXTS)
    sql = (
        f"SELECT TOP {limit} System.ItemPathDisplay "
        "FROM SystemIndex "
        f"WHERE ({name_clause}) AND ({ext_clause}) "
        "ORDER BY System.DateModified DESC"
    )

    pythoncom.CoInitialize()
    conn = None
    try:
        conn = win32com.client.Dispatch("ADODB.Connection")
        conn.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
        rs = conn.Execute(sql)[0]
        out = []
        while not rs.EOF:
            val = rs.Fields.Item("System.ItemPathDisplay").Value
            if val:
                out.append(str(val))
            rs.MoveNext()
        return out
    except Exception:  # noqa: BLE001
        return None
    finally:
        try:
            if conn is not None:
                conn.Close()
        except Exception:  # noqa: BLE001
            pass
        pythoncom.CoUninitialize()


def _walk_videos(keywords: "list[str]", limit: int, time_budget: float = 8.0) -> "list[str]":
    """Fallback: scan likely media folders for matching video files."""
    deadline = time.time() + time_budget
    found: "list[str]" = []

    roots: "list[Path]" = []
    for sub in ("Videos", "Downloads", "Desktop", "Movies", "Pictures"):
        for base in (HOME, HOME / "OneDrive"):
            p = base / sub
            if p.is_dir():
                roots.append(p)
    roots.append(HOME)

    seen = set()
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            if time.time() > deadline or len(found) >= limit:
                return found
            dirnames[:] = [d for d in dirnames
                           if d.lower() not in _SKIP_DIRS and not d.startswith(".")]
            for name in filenames:
                if os.path.splitext(name)[1].lower() not in VIDEO_EXTS:
                    continue
                low = name.lower()
                if any(k in low for k in keywords):
                    full = os.path.join(dirpath, name)
                    if full not in seen:
                        seen.add(full)
                        found.append(full)
                        if len(found) >= limit:
                            return found
    return found


def _rank(paths: "list[str]", keywords: "list[str]") -> "list[str]":
    """Best match first: more keywords present in the filename = higher score."""
    scored = []
    for p in paths:
        name = os.path.basename(p).lower()
        score = sum(1 for k in keywords if k in name)
        if score:
            scored.append((score, len(name), p))
    # Highest keyword coverage, then shortest name (tighter match).
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [p for _, _, p in scored]


@tool(
    name="play_video",
    description="Find and play a LOCAL video file saved on this computer / drive, by "
                "keywords from its name. Use when the user wants to watch a video they "
                "already have (NOT YouTube), e.g. 'play my video about the trip', 'open "
                "the saved video called interview', 'find and play the lecture video'.",
    parameters={"query": "Keywords from the video's file name to search the drive for"},
    examples=[
        "play my video about the wedding",
        "open the saved video called final fight",
        "find and play the python tutorial video on my drive",
    ],
)
def play_video(query: str = "") -> str:
    keywords = _keywords(query)
    if not keywords:
        return "Tell me some keywords from the video's name and I'll find it on your drive."

    candidates = _index_videos(keywords, 200)
    if not candidates:
        candidates = _walk_videos(keywords, 50)
    ranked = _rank(candidates or [], keywords)

    # HUD: surface what was found in the FILE SYSTEM panel.
    items = [{"name": os.path.basename(p), "type": "file", "size": "", "path": p}
             for p in ranked[:25]]
    bus.publish("files", {"mode": "find", "title": f"video: {query}",
                          "count": len(items), "items": items})

    if not ranked:
        return (f"I couldn't find a video matching '{query}' on your drive. "
                f"It may be outside the indexed locations.")

    target = ranked[0]
    try:
        os.startfile(target)  # opens in the default player (read-only: launch only)
    except Exception as exc:  # noqa: BLE001
        return f"I found {os.path.basename(target)} but couldn't open it: {exc}"

    extra = f" I found {len(ranked)} matches; opening the best one." if len(ranked) > 1 else ""
    return f"Playing {os.path.basename(target)}.{extra}"
