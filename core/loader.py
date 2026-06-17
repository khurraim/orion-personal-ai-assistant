"""Auto-discovery for the tools/ folder.

Every *.py file in `tools/` (except those starting with `_`) is imported at
startup, which triggers its @tool decorator and registers the capability.
Adding a new file is the only step required to add a new tool.
"""
import importlib
import traceback
from pathlib import Path

from config import ROOT, TOOLS_PACKAGE
from core.bus import bus


def load_tools(package: str = TOOLS_PACKAGE) -> int:
    pkg_dir = ROOT / package
    if not pkg_dir.is_dir():
        bus.log(f"Tools folder not found: {pkg_dir}", level="warn")
        return 0

    loaded = 0
    for path in sorted(pkg_dir.glob("*.py")):
        if path.stem.startswith("_"):
            continue
        module_name = f"{package}.{path.stem}"
        try:
            importlib.import_module(module_name)
            loaded += 1
        except Exception:  # noqa: BLE001 — one bad tool shouldn't kill the boot
            bus.log(f"Failed to load tool '{path.name}':\n{traceback.format_exc()}", level="error")
    return loaded
