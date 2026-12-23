"""Exit when the process that launched the add-on goes away (spec §5: "the add-on owns its own children").

Facet stops a supervised add-on with terminate -> wait -> kill on the process it spawned, which is ``uv.exe``. On
Windows that does not reach uv's children: the chain is ``uv.exe -> astro-id.exe (trampoline) -> venv python.exe
(launcher) -> python.exe (this server)``, and killing uv leaves the other three running with the port and the
log pipe open (seen 2026-11-11). So at start-up the add-on opens a SYNCHRONIZE handle on each ancestor up to and
including uv's parent (Facet) and exits as soon as any of them ends. Handles pin the process identity, so a reused
PID cannot fool it.

The keeper starts the server as a worker through the venv launcher again, so the worker's own parent is only that
second launcher, which lives as long as the worker does. Without uv above it (started by hand, by a test, by another
supervisor) nothing told the worker that its keeper had ended (issue #14). So a process the keeper starts gets the
keeper's PID in :data:`KEEPER_PID_ENV` and watches its ancestors up to and including the keeper; when the keeper is
no longer among them it is already gone. The keeper itself watches uv and Facet, or without uv the ``astro-id.exe``
trampoline when there is one, else its parent.

On POSIX Facet kills the whole session group (``killpg``); this only polls ``getppid``.

The watch starts only once the worker has imported astro-id and built its server: 2 s on an idle PC, about 19 s
on a busy one. A keeper ended before then left the worker running that long, holding the keeper's stdout and
stderr (issue #14, H1). So on Windows the keeper also puts every process it starts into a job object that ends
them (and what they start) the moment the keeper ends, however it ends (:func:`tie`). The kernel does that; the
watch above stays as the second line, and is the only one on POSIX.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time

log = logging.getLogger("astro_id.facet")
KEEPER_PID_ENV = "ASTRO_ID_KEEPER_PID"   # the process that started this worker or probe (set by keeper.py)
LAUNCHERS = {"uv.exe", "uv"}
TRAMPOLINES = {"astro-id.exe"}
MAX_DEPTH = 8


def _win_process_table() -> dict[int, tuple[int, str]]:
    """{pid: (parent pid, exe name)} from a Toolhelp snapshot."""
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)   # TH32CS_SNAPPROCESS
    if snap in (None, wintypes.HANDLE(-1).value):
        return {}
    out: dict[int, tuple[int, str]] = {}
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out[int(e.th32ProcessID)] = (int(e.th32ParentProcessID), e.szExeFile.lower())
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return out


def keeper_pid(env=None) -> int | None:
    """The PID in :data:`KEEPER_PID_ENV`, or None."""
    v = ((os.environ if env is None else env).get(KEEPER_PID_ENV) or "").strip()
    return int(v) if v.isascii() and v.isdigit() and int(v) else None


def ancestors_to_watch(pid: int, table: dict[int, tuple[int, str]], keeper: int | None = None) -> list[int]:
    """With ``keeper``: the parent chain up to and including it, empty when it is not an ancestor (any more).
    Without: the chain up to and including the launcher's (uv's) parent; with no uv, up to and including the
    ``astro-id.exe`` trampoline; with neither, just the parent."""
    chain: list[tuple[int, str]] = []
    cur = pid
    for _ in range(MAX_DEPTH):
        parent = table.get(cur, (0, ""))[0]
        if not parent or parent == cur or parent not in table:
            break
        chain.append((parent, table[parent][1]))
        cur = parent
    if keeper is not None:
        pids = [p for p, _ in chain]
        return pids[:pids.index(keeper) + 1] if keeper in pids else []
    for i, (_, name) in enumerate(chain):
        if name in LAUNCHERS:
            return [p for p, _ in chain[:i + 2]]
    for i, (_, name) in enumerate(chain):
        if name in TRAMPOLINES:
            return [p for p, _ in chain[:i + 1]]
    return [p for p, _ in chain[:1]]


def _watch_windows(on_exit) -> list[int]:
    import ctypes
    from ctypes import wintypes

    table = _win_process_table()
    keeper = keeper_pid() if table else None      # no snapshot says nothing about the keeper
    pids = ancestors_to_watch(os.getpid(), table, keeper)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    handles, watched = [], []
    for pid in pids:
        h = k32.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE
        if h:
            handles.append(h)
            watched.append(pid)
    if keeper is not None and keeper not in watched:   # it ended before this process got here
        for h in handles:
            k32.CloseHandle(wintypes.HANDLE(h))
        on_exit(keeper)
        return []
    if not handles:
        return []
    arr = (wintypes.HANDLE * len(handles))(*handles)

    def wait():
        r = k32.WaitForMultipleObjects(len(handles), arr, False, 0xFFFFFFFF)
        if 0 <= r < len(handles):
            on_exit(watched[r])

    threading.Thread(target=wait, name="astro-lifeline", daemon=True).start()
    return watched


def _watch_posix(on_exit) -> list[int]:
    start = os.getppid()

    def poll():
        while True:
            time.sleep(1.0)
            if os.getppid() != start:
                on_exit(start)
                return

    threading.Thread(target=poll, name="astro-lifeline", daemon=True).start()
    return [start]


JOB_KILL_ON_CLOSE = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
_job: int | None = None
_job_lock = threading.Lock()


def _kill_on_close_job() -> int:
    """This process's job object (created once, never closed): when this process ends, its handle closes and
    Windows ends every process in the job. Not inheritable, so no child keeps it open."""
    global _job
    with _job_lock:
        if _job is not None:
            return _job
        import ctypes
        from ctypes import wintypes

        class BASIC(ctypes.Structure):        # JOBOBJECT_BASIC_LIMIT_INFORMATION
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class EXTENDED(ctypes.Structure):     # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
            _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", ctypes.c_uint64 * 6),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        h = k32.CreateJobObjectW(None, None)
        if not h:
            raise ctypes.WinError(ctypes.get_last_error())
        info = EXTENDED()
        info.BasicLimitInformation.LimitFlags = JOB_KILL_ON_CLOSE
        if not k32.SetInformationJobObject(wintypes.HANDLE(h), 9, ctypes.byref(info), ctypes.sizeof(info)):
            err = ctypes.get_last_error()
            k32.CloseHandle(wintypes.HANDLE(h))
            raise ctypes.WinError(err)
        _job = h
        return h


def tie(p) -> bool:
    """Windows: put ``p``, a :class:`subprocess.Popen` this process started, into this process's kill-on-close job,
    so that it and everything it starts end the moment this process ends (issue #14). True when tied. Anything that
    is not a real Popen (a test's stand-in) is left alone: its ``pid`` may name someone else's process. On POSIX,
    or when Windows refuses, False; the lifeline watch still ends the child."""
    if sys.platform != "win32" or not isinstance(p, subprocess.Popen) or p.returncode is not None:
        return False
    handle = getattr(p, "_handle", None)       # the process handle Popen holds: pins the identity, no PID lookup
    if handle is None:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        job = _kill_on_close_job()
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        if not k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(int(handle))):
            raise ctypes.WinError(ctypes.get_last_error())
        return True
    except Exception as exc:   # never stop the add-on from starting
        log.warning("lifeline: could not tie process %s to this one: %s", p.pid, exc)
        return False


def _default_exit(pid: int) -> None:
    log.warning("launcher process %d ended: astro-id add-on exits", pid)
    logging.shutdown()
    os._exit(0)


def watch(on_exit=_default_exit) -> list[int]:
    """Start watching; returns the PIDs watched (empty when nothing could be watched)."""
    try:
        return _watch_windows(on_exit) if sys.platform == "win32" else _watch_posix(on_exit)
    except Exception as exc:   # never stop the add-on from starting
        log.warning("lifeline not started: %s", exc)
        return []
