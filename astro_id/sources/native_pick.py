"""The system folder dialog (on Windows the File Explorer "Select Folder" dialog), opened by the local server when the
page asks for it (``api/pick/native``). The server runs on the same computer as the browser, so the dialog appears on
the user's desktop and hands back a real path, which a browser folder input never does.

Tk runs in a child process so no server thread ever owns a GUI; one dialog at a time."""
from __future__ import annotations

import subprocess
import sys
import threading

_LOCK = threading.Lock()
TIMEOUT_S = 900   # a dialog left open longer than this is closed and counts as cancelled

_SCRIPT = r"""
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk()
# 0.5.1 (owner: "Browse with File Explorer does not work"): the dialog opened behind the browser. A withdrawn owner
# cannot keep it on top, and Windows lets only the app in front raise a window. So the owner is a visible, invisible
# (alpha 0) topmost 1x1 window, and a tap of Alt lifts the foreground lock for this process before it comes forward.
root.overrideredirect(True)
root.attributes("-alpha", 0.0)
root.attributes("-topmost", True)
root.geometry("1x1+%d+%d" % (root.winfo_screenwidth() // 2, root.winfo_screenheight() // 3))
root.update()
try:
    import ctypes
    u = ctypes.windll.user32
    u.keybd_event(0x12, 0, 0, 0)
    u.keybd_event(0x12, 0, 2, 0)
    u.SetForegroundWindow(int(root.wm_frame(), 16))
except Exception:
    pass
root.lift()
root.focus_force()
p = filedialog.askdirectory(parent=root, title=sys.argv[1], initialdir=sys.argv[2] or None, mustexist=True)
sys.stdout.buffer.write((p or "").encode("utf-8"))
"""


class PickerBusy(ValueError):
    """A folder dialog is already open (only one at a time)."""


def choose_folder(title: str = "Choose a folder of photos", start: str | None = None) -> str | None:
    """Open the dialog and wait. The chosen folder (forward slashes), or None when the user cancels."""
    if not _LOCK.acquire(blocking=False):
        raise PickerBusy("a folder window is already open: finish or cancel it first (or type a folder path)")
    try:
        # -I ignores PYTHONIOENCODING, so the child writes utf-8 bytes itself and -X utf8 covers its argv and errors
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", _SCRIPT, title, start or ""],
                           capture_output=True, timeout=TIMEOUT_S, creationflags=flags)
    except subprocess.TimeoutExpired:
        return None
    finally:
        _LOCK.release()
    if r.returncode != 0:
        tail = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or ["no detail"]
        raise RuntimeError(f"the folder window could not open ({tail[0]})")
    return (r.stdout or b"").decode("utf-8").strip() or None
