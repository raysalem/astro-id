"""The descendants of a process a test started, held by handles (Windows; used by the add-on process tests).

Windows keeps the parent PID of a process after that parent has ended and reuses PIDs, so a parent PID alone may point
at somebody else's process. A child counts only when it started after its parent did, and a handle pins its identity
from there on: nothing else is waited for or ended (issue #14: a test must never end a process it did not start)."""
from __future__ import annotations

import subprocess
import time

from astro_id.facet import lifeline as L


class Tree:
    def __init__(self, root: subprocess.Popen):
        import ctypes
        from ctypes import wintypes

        self.k32 = k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = wintypes.HANDLE
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        self.root = root
        self.h: dict[int, int] = {}
        self.born: dict[int, int | None] = {root.pid: self._started(int(root._handle))}
        self.scan()

    def scan(self) -> "Tree":
        """Add the descendants started since the last scan."""
        table = L._win_process_table()
        todo = [(pid, self.born[pid]) for pid in self.born]
        while todo:
            up, since = todo.pop()
            if since is None:
                continue
            for pid, (parent, _) in table.items():
                if parent != up or pid in self.h or pid == self.root.pid:
                    continue
                h = self.k32.OpenProcess(0x00101001, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION | TERMINATE
                if not h:
                    continue
                born = self._started(h)
                if born is None or born < since:            # older than its "parent": a reused PID
                    self.k32.CloseHandle(h)
                    continue
                self.h[pid] = h
                self.born[pid] = born
                todo.append((pid, born))
        return self

    def _started(self, handle: int) -> int | None:
        import ctypes
        from ctypes import wintypes

        t = [wintypes.FILETIME() for _ in range(4)]
        if not self.k32.GetProcessTimes(handle, *(ctypes.byref(x) for x in t)):
            return None
        return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime

    def alive(self) -> list[int]:
        return [pid for pid, h in self.h.items() if self.k32.WaitForSingleObject(h, 0) == 0x102]

    def wait_gone(self, seconds: float) -> list[int]:
        """The descendants still running after up to ``seconds``."""
        end = time.monotonic() + seconds
        while self.alive() and time.monotonic() < end:
            time.sleep(0.05)
        return self.alive()

    def end(self) -> None:
        """End what is left (only processes held here, rescanned until no new one turns up) and let go of the
        handles."""
        for _ in range(5):
            left = self.alive()
            for pid in left:
                self.k32.TerminateProcess(self.h[pid], 1)
            n = len(self.h)
            if len(self.scan().h) == n and not left:
                break
            time.sleep(0.1)
        for h in self.h.values():
            self.k32.CloseHandle(h)
        self.h.clear()
