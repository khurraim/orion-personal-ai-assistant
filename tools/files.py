"""Read-only filesystem tools.

Two capabilities:
  * list_folder(folder) — say what is inside a folder.
  * find_file(name)     — say where a file/folder is located on the computer.

SAFETY: these tools are STRICTLY READ-ONLY. They only read directory listings
and file metadata (name, path, size, type). They never open file contents and
never create, rename, move, edit, or delete anything. There is no code path
here that mutates the filesystem.
"""
import os
import time
from pathlib import Path

from core.bus import bus
from core.tool import tool

HOME = Path.home()

# Friendly names the user might speak -> real folders.
_COMMON = {
    "desktop": "Desktop", "documents": "Documents", "docs": "Documents",
    "downloads": "Downloads", "download": "Downloads", "pictures": "Pictures",
    "photos": "Pictures", "videos": "Videos", "movies": "Videos",
    "music": "Music", "home": "", "user": "", "profile": "",
}

# Directories skipped while scanning (noise, system, or huge).
_SKIP_DIRS = {
    "appdata", "$recycle.bin", "windows", "program files", "program files (x86)",
    "programdata", "node_modules", ".git", ".venv", "venv", "__pycache__",
    "system volume information", ".cache",
}


def _human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def _resolve_folder(folder: str) -> "Path | None":
    folder = (folder or "").strip().strip('"').strip("'")
    if not folder:
        return HOME

    # An explicit existing path wins.
    p = Path(folder)
    if p.is_dir():
        return p

    low = folder.lower()
    # Friendly name?
    sub = _COMMON.get(low)
    candidates = []
    if sub is not None:
        candidates += [HOME / sub if sub else HOME, HOME / "OneDrive" / sub if sub else HOME]
    # Treat it as a folder name under the home / OneDrive.
    candidates += [HOME / folder, HOME / "OneDrive" / folder]
    for c in candidates:
        if c.is_dir():
            return c
    return None


@tool(
    name="list_folder",
    description="List the files and subfolders inside a folder (READ-ONLY). Use when "
                "the user asks what is inside a folder or directory, e.g. 'what's in my "
                "downloads folder' or 'show me the documents folder'.",
    parameters={"folder": "Folder to look inside: a full path, or a common name like "
                          "Desktop, Documents, Downloads, Pictures, Videos, Music"},
    examples=[
        "what's in my downloads folder",
        "show me what's on my desktop",
        "list the documents folder",
    ],
)
def list_folder(folder: str = "") -> str:
    path = _resolve_folder(folder)
    if path is None:
        return (f"I couldn't find a folder called '{folder}'. Try a full path, or a name "
                f"like Desktop, Documents, or Downloads.")

    dirs, files = [], []
    try:
        with os.scandir(path) as it:
            for entry in it:
                try:
                    if entry.is_dir():
                        dirs.append(entry.name)
                    else:
                        files.append((entry.name, entry.stat().st_size))
                except OSError:
                    continue
                if len(dirs) + len(files) >= 1000:  # safety cap on huge folders
                    break
    except PermissionError:
        return f"I don't have permission to read {path}."
    except OSError as exc:
        return f"I couldn't read {path}: {exc}"

    dirs.sort(key=str.lower)
    files.sort(key=lambda f: f[0].lower())

    # Full structured listing for the HUD FILE SYSTEM panel.
    items = [{"name": d, "type": "folder", "size": "", "path": str(path / d)} for d in dirs]
    items += [{"name": n, "type": "file", "size": _human_size(s), "path": str(path / n)}
              for n, s in files]
    bus.publish("files", {"mode": "list", "title": str(path),
                          "count": len(items), "items": items})

    if not items:
        return f"The folder {path.name or path} is empty."

    # Concise spoken summary (the full list is shown on the HUD).
    parts = [f"{path.name or path} contains {len(items)} items: "
             f"{len(dirs)} folders and {len(files)} files."]
    if dirs:
        head = ", ".join(dirs[:5])
        parts.append(f"Folders include {head}{', and more' if len(dirs) > 5 else ''}.")
    if files:
        head = ", ".join(n for n, _ in files[:5])
        parts.append(f"Files include {head}{', and more' if len(files) > 5 else ''}.")
    parts.append("The full list is on the file system panel.")
    return " ".join(parts)


# --------------------------------------------------------------------------
# find_file
# --------------------------------------------------------------------------
def _index_search(name: str, limit: int) -> "list[str] | None":
    """Fast lookup via the Windows Search index. None if it's unavailable."""
    try:
        import pythoncom
        import win32com.client
    except Exception:  # noqa: BLE001
        return None

    safe = name.replace("'", "''")
    sql = (
        f"SELECT TOP {limit} System.ItemPathDisplay "
        "FROM SystemIndex "
        f"WHERE System.FileName LIKE '%{safe}%' "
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
    except Exception:  # noqa: BLE001 — service off / query failed -> fall back
        return None
    finally:
        try:
            if conn is not None:
                conn.Close()
        except Exception:  # noqa: BLE001
            pass
        pythoncom.CoUninitialize()


def _walk_search(name: str, limit: int, time_budget: float = 8.0) -> "list[str]":
    """Fallback: bounded walk of the user's common folders + home for a match.

    Likely locations (Desktop, Documents, Downloads, ...) are scanned first so
    results come back quickly within the time budget; home is the catch-all.
    """
    needle = name.lower()
    deadline = time.time() + time_budget
    matches: "list[str]" = []
    seen: "set[str]" = set()

    roots: "list[Path]" = []
    for sub in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music"):
        for base in (HOME, HOME / "OneDrive"):
            p = base / sub
            if p.is_dir():
                roots.append(p)
    roots.append(HOME)  # catch-all, scanned last

    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            if time.time() > deadline or len(matches) >= limit:
                return matches
            dirnames[:] = [d for d in dirnames
                           if d.lower() not in _SKIP_DIRS and not d.startswith(".")]
            for n in filenames + dirnames:
                if needle in n.lower():
                    full = os.path.join(dirpath, n)
                    if full not in seen:
                        seen.add(full)
                        matches.append(full)
                        if len(matches) >= limit:
                            return matches
    return matches


@tool(
    name="find_file",
    description="Find WHERE a file or folder is located on this computer by its name "
                "(READ-ONLY search). Use when the user asks where something is, or to "
                "locate/find a file or folder.",
    parameters={"name": "The file or folder name, or part of it, to search for"},
    examples=[
        "where is my resume",
        "find the file called budget.xlsx",
        "locate the screenshots folder",
    ],
)
def find_file(name: str = "") -> str:
    name = (name or "").strip().strip('"').strip("'")
    if not name:
        return "Tell me the name of the file or folder you'd like me to find."

    limit = 25
    results = _index_search(name, limit)
    if not results:                           # index off OR returned nothing -> walk
        results = _walk_search(name, limit)
    results = results or []

    items = []
    for p in results:
        try:
            is_dir = os.path.isdir(p)
            size = "" if is_dir else _human_size(os.path.getsize(p))
        except OSError:
            is_dir, size = False, ""
        items.append({"name": os.path.basename(p), "type": "folder" if is_dir else "file",
                      "size": size, "path": p})
    bus.publish("files", {"mode": "find", "title": name,
                          "count": len(items), "items": items})

    if not items:
        return (f"I couldn't find anything matching '{name}'. It may be outside the indexed "
                f"locations like Documents, Desktop, and Downloads.")

    if len(items) == 1:
        return f"I found {name} at {items[0]['path']}."
    top = items[0]["path"]
    return (f"I found {len(items)} matches for {name}. The most recent is {top}. "
            f"The rest are on the file system panel.")
