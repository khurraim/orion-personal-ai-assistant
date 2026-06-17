"""Install / remove ORION from Windows start-up.

    python autostart.py            # install  (launches ORION on login)
    python autostart.py --remove   # uninstall
    python autostart.py --status   # show current state

It drops a shortcut in the user's Startup folder that runs ORION with
`pythonw.exe` (no console window), minimised to the system tray, so it is
already listening for "hey orion" right after you log in.
"""
import os
import sys
from pathlib import Path

SHORTCUT_NAME = "ORION.lnk"
PROJECT_DIR = Path(__file__).resolve().parent


def _startup_dir() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _shortcut_path() -> Path:
    return _startup_dir() / SHORTCUT_NAME


def install() -> None:
    import win32com.client  # provided by pywin32

    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable)  # fall back to python.exe

    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortcut(str(_shortcut_path()))
    shortcut.TargetPath = str(pythonw)
    shortcut.Arguments = f'"{PROJECT_DIR / "orion.py"}" --minimized'
    shortcut.WorkingDirectory = str(PROJECT_DIR)
    shortcut.WindowStyle = 7  # minimised
    shortcut.IconLocation = str(pythonw)
    shortcut.Description = "ORION — voice assistant"
    shortcut.save()
    print(f"[+] Installed. ORION will start on login:\n    {_shortcut_path()}")


def remove() -> None:
    path = _shortcut_path()
    if path.exists():
        path.unlink()
        print(f"[-] Removed start-up entry:\n    {path}")
    else:
        print("[ ] ORION is not in start-up.")


def status() -> None:
    path = _shortcut_path()
    print("[+] Installed" if path.exists() else "[ ] Not installed", f"({path})")


if __name__ == "__main__":
    if "--remove" in sys.argv or "--uninstall" in sys.argv:
        remove()
    elif "--status" in sys.argv:
        status()
    else:
        install()
