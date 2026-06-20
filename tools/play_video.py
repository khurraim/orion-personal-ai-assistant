"""Find a LOCAL video file on the computer by keywords and play it.

Searches every drive (Windows Search index first, then a prioritised folder
walk) for the video whose filename best matches the keywords, prefers the
largest match (a full movie, not a short clip), and opens it in the system's
default player via os.startfile.

This is the offline/local counterpart to open_youtube: use it when the user
wants to watch a video they already have saved.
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

# Filler words the user adds that are unlikely to appear in a filename.
_STOPWORDS = {
    "the", "a", "an", "my", "play", "open", "watch", "find", "show", "me",
    "video", "videos", "movie", "movies", "film", "films", "please",
    "on", "drive", "of", "to", "from", "saved", "called", "named",
}


def _keywords(query: str) -> "list[str]":
    words = [w for w in re.split(r"\s+", query.lower().strip()) if w]
    meaningful = [w for w in words if w not in _STOPWORDS]
    return meaningful or words  # if filtering removed everything, keep originals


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
        "ORDER BY System.Size DESC"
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


def _drives() -> "list[Path]":
    """Drive roots, secondary drives (D:, E: ...) first, the system drive last."""
    import string

    found = [Path(f"{L}:\\") for L in string.ascii_uppercase if os.path.isdir(f"{L}:\\")]
    found.sort(key=lambda d: str(d).upper().startswith("C:"))  # C: sorts last
    return found


# Folder names that commonly hold movies/videos.
_MEDIA_DIRS = ("Movies", "Movie", "Films", "Film", "Videos", "Video", "Media",
               "Downloads", "TV", "Shows", "Series")


def _has_full_match(paths: "list[str]", keywords: "list[str]") -> bool:
    return any(all(k in os.path.basename(p).lower() for k in keywords) for p in paths)


def _walk_videos(keywords: "list[str]", limit: int, time_budget: float = 14.0) -> "list[str]":
    """Scan all drives for matching videos, likely locations first.

    Returns as soon as a folder that already yielded a full-keyword match has
    been fully scanned — so a movie in E:\\Movies opens promptly without waiting
    on a full system scan.
    """
    deadline = time.time() + time_budget
    found: "list[str]" = []
    seen: "set[str]" = set()

    drives = _drives()
    non_c = [d for d in drives if not str(d).upper().startswith("C:")]
    c_drives = [d for d in drives if str(d).upper().startswith("C:")]

    roots: "list[Path]" = []
    # 1. Secondary drives first (movies usually live on D:/E:) — media folders…
    for d in non_c:
        for m in _MEDIA_DIRS:
            p = d / m
            if p.is_dir():
                roots.append(p)
    # 2. …then a full scan of each secondary drive.
    for d in non_c:
        roots.append(d)
    # 3. The user's home media folders (also the fallback when the index is off).
    for sub in ("Videos", "Downloads", "Desktop", "Movies", "Documents", "Pictures"):
        for base in (HOME, HOME / "OneDrive"):
            p = base / sub
            if p.is_dir():
                roots.append(p)
    # 4. System drive media folders, then the whole system drive, last.
    for d in c_drives:
        for m in _MEDIA_DIRS:
            p = d / m
            if p.is_dir():
                roots.append(p)
    for d in c_drives:
        roots.append(d)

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
                if not any(k in low for k in keywords):
                    continue
                full = os.path.join(dirpath, name)
                if full not in seen:
                    seen.add(full)
                    found.append(full)
        # Finished this root: if we already have a perfect match, stop here
        # rather than grinding through slower roots (e.g. the whole C: drive).
        if _has_full_match(found, keywords):
            return found
    return found


def _rank(paths: "list[str]", keywords: "list[str]") -> "list[str]":
    """Best first: most keywords matched, then largest file (full movie > clip)."""
    scored = []
    seen = set()
    for p in paths:
        if p in seen:
            continue
        seen.add(p)
        name = os.path.basename(p).lower()
        score = sum(1 for k in keywords if k in name)
        if not score:
            continue
        try:
            size = os.path.getsize(p)
        except OSError:
            size = 0
        scored.append((score, size, p))
    scored.sort(key=lambda t: (-t[0], -t[1]))  # coverage desc, then size desc
    return [p for _, _, p in scored]


@tool(
    name="play_video",
    description="Find and play a LOCAL video file saved on this computer / any drive, by "
                "keywords from its name. Use when the user wants to watch a video they "
                "already have (NOT YouTube), e.g. 'open deadpool film', 'play my video "
                "about the trip', 'open the saved movie called interview'.",
    parameters={"query": "Keywords from the video's file name to search the drives for"},
    examples=[
        "open deadpool film",
        "play my video about the wedding",
        "find and play the python tutorial video on my drive",
    ],
)
def play_video(query: str = "") -> str:
    keywords = _keywords(query)
    if not keywords:
        return "Tell me some keywords from the video's name and I'll find it on your drives."

    # Index (fast, indexed locations) + drive walk (covers external drives like E:),
    # then rank so the largest full match wins.
    candidates = list(_index_videos(keywords, 200) or [])
    candidates += _walk_videos(keywords, 80)
    ranked = _rank(candidates, keywords)

    # HUD: surface what was found in the FILE SYSTEM panel.
    items = [{"name": os.path.basename(p), "type": "file", "size": "", "path": p}
             for p in ranked[:25]]
    bus.publish("files", {"mode": "find", "title": f"video: {query}",
                          "count": len(items), "items": items})

    if not ranked:
        return (f"I couldn't find a video matching '{query}' on any drive. "
                f"Try different keywords from the file name.")

    target = ranked[0]
    try:
        os.startfile(target)  # launch in default player (read-only: opens, never edits)
    except Exception as exc:  # noqa: BLE001
        return f"I found {os.path.basename(target)} but couldn't open it: {exc}"

    extra = f" I found {len(ranked)} matches and opened the best one." if len(ranked) > 1 else ""
    return f"Playing {os.path.basename(target)}.{extra}"
