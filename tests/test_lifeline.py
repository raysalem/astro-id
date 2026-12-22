"""The add-on ends with the process that launched it, whatever that was (lifeline.py, issue #14).

Unit tests for which ancestors are watched, and one real process tree on Windows: keeper and worker started without
uv, the outer process terminated, nothing may be left and the port must be free."""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from astro_id.facet import keeper as K
from astro_id.facet import lifeline as L
from fake_facet import FakeFacet

REPO = Path(__file__).resolve().parents[1]
TOKEN = "fct_addon_token_for_tests"
SECRET = "launch-secret-0123456789abcdef"

# worker(20) <- its venv launcher(19) <- keeper(10) <- venv launcher(9) <- shell(4)
BY_HAND = {20: (19, "python.exe"), 19: (10, "python.exe"), 10: (9, "python.exe"), 9: (4, "python.exe"),
           4: (0, "cmd.exe")}


# ------------------------------------------------------------ which ancestors ---

def test_a_worker_watches_up_to_and_including_its_keeper():
    assert L.ancestors_to_watch(20, BY_HAND, keeper=10) == [19, 10]
    assert L.ancestors_to_watch(10, BY_HAND) == [9]                       # the keeper itself: its launcher
    # with uv further up the keeper is still enough: the keeper watches uv and Facet
    table = {**BY_HAND, 9: (8, "python.exe"), 8: (7, "astro-id.exe"), 7: (4, "uv.exe")}
    assert L.ancestors_to_watch(20, table, keeper=10) == [19, 10]
    assert L.ancestors_to_watch(10, table) == [9, 8, 7, 4]


def test_a_keeper_that_is_no_longer_an_ancestor_gives_nothing_to_watch():
    gone = {k: v for k, v in BY_HAND.items() if k != 10}
    assert L.ancestors_to_watch(20, gone, keeper=10) == []
    assert L.ancestors_to_watch(20, BY_HAND, keeper=77) == []


def test_without_uv_the_chain_reaches_the_astro_id_trampoline():
    table = {10: (9, "python.exe"), 9: (8, "python.exe"), 8: (4, "astro-id.exe"), 4: (0, "cmd.exe")}
    assert L.ancestors_to_watch(10, table) == [9, 8]                      # not the shell it was typed in


# ------------------------------------------------------------ the watch itself ---

@pytest.mark.skipif(sys.platform != "win32", reason="Windows process handles")
def test_watch_exits_at_once_when_the_keeper_is_already_gone(monkeypatch):
    ended = []
    me = os.getpid()
    monkeypatch.setattr(L, "_win_process_table", lambda: {me: (3, "python.exe"), 3: (0, "python.exe")})
    monkeypatch.setenv(L.KEEPER_PID_ENV, "5")
    assert L.watch(ended.append) == [] and ended == [5]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process handles")
def test_no_process_table_is_not_taken_for_a_dead_keeper(monkeypatch):
    ended = []
    monkeypatch.setattr(L, "_win_process_table", dict)
    monkeypatch.setenv(L.KEEPER_PID_ENV, "5")
    assert L.watch(ended.append) == [] and ended == []


@pytest.mark.parametrize("value", ["", "x", "-4", "0"])
def test_a_senseless_keeper_pid_is_ignored(value):
    assert L.keeper_pid({L.KEEPER_PID_ENV: value}) is None


# ------------------------------------------------------------ who passes the pid ---

class _Stop(Exception):
    pass


def test_worker_and_probe_get_the_pid_of_the_process_that_starts_them():
    seen = []

    def popen(cmd, env=None, **kw):
        seen.append(env)
        raise _Stop

    env = {L.KEEPER_PID_ENV: "123456"}                                    # an inherited value never gets through
    with socket.socket() as s, pytest.raises(_Stop):
        K.spawn_worker(s, [], env, popen)
    with pytest.raises(_Stop):
        K.probe([], env, popen=popen)
    assert [e[L.KEEPER_PID_ENV] for e in seen] == [str(os.getpid())] * 2
    assert env == {L.KEEPER_PID_ENV: "123456"}                            # the caller's dict is left alone


def test_a_keeper_drops_an_inherited_pid_before_it_watches(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setenv(L.KEEPER_PID_ENV, "123456")
    monkeypatch.setattr(K.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(L, "watch", lambda: seen.update(watch=L.keeper_pid()) or [])

    class FakeKeeper:
        def __init__(self, sock, argv, env, handoff, popen):
            seen["env"] = env

        def run(self):
            return 0

    monkeypatch.setattr(K, "Keeper", FakeKeeper)
    with open(tmp_path / "out", "w", encoding="utf-8") as out:
        assert K.run_keeper([], out=out) == 0
    assert seen["watch"] is None and L.KEEPER_PID_ENV not in seen["env"]


# ------------------------------------------------------------ real processes ---

class _Tree:
    """The descendants of a process this test started, held by handles.

    Windows keeps the parent PID of a process after that parent has ended and reuses PIDs, so a parent PID alone may
    point at somebody else's process. A child counts only when it started after its parent did, and a handle pins its
    identity from there on: nothing else is waited for or ended."""

    def __init__(self, root: subprocess.Popen):
        import ctypes
        from ctypes import wintypes

        self.k32 = k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = wintypes.HANDLE
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        self.h: dict[int, int] = {}
        table = L._win_process_table()
        todo = [(root.pid, self._started(int(root._handle)))]
        while todo:
            up, since = todo.pop()
            for pid, (parent, _) in table.items():
                if parent != up or pid in self.h or pid == root.pid:
                    continue
                h = k.OpenProcess(0x00101001, False, pid)   # SYNCHRONIZE | QUERY_LIMITED_INFORMATION | TERMINATE
                if not h:
                    continue
                born = self._started(h)
                if born is None or born < since:            # older than its "parent": a reused PID
                    k.CloseHandle(h)
                    continue
                self.h[pid] = h
                todo.append((pid, born))

    def _started(self, handle: int) -> int | None:
        import ctypes
        from ctypes import wintypes

        t = [wintypes.FILETIME() for _ in range(4)]
        if not self.k32.GetProcessTimes(handle, *(ctypes.byref(x) for x in t)):
            return None
        return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime

    def alive(self) -> list[int]:
        return [pid for pid, h in self.h.items() if self.k32.WaitForSingleObject(h, 0) == 0x102]

    def end(self) -> None:
        for pid in self.alive():
            self.k32.TerminateProcess(self.h[pid], 1)
        for h in self.h.values():
            self.k32.CloseHandle(h)


@pytest.mark.skipif(sys.platform != "win32", reason="POSIX: Facet ends the whole process group")
def test_real_worker_and_launcher_end_with_the_outer_process(tmp_path):
    with FakeFacet([], addon_token=TOKEN) as fake:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACET_", "ASTRO_ID_"))}
        env.update(FACET_URL=fake.url, FACET_TOKEN=TOKEN, FACET_ADDON_ID="astro-id", FACET_LAUNCH_SECRET=SECRET,
                   ASTRO_ID_LEDGER=str(tmp_path / "l.sqlite"))
        code = "import sys; from astro_id.cli import main; sys.exit(main(sys.argv[1:]))"
        with open(tmp_path / "err.log", "w", encoding="utf-8") as errf:
            p = subprocess.Popen([sys.executable, "-c", code, "facet", "serve", "--addon"], cwd=str(REPO), env=env,
                                 stdout=subprocess.PIPE, stderr=errf, text=True)
        tree = None
        try:
            line = p.stdout.readline()
            assert re.fullmatch(r"FACET_ADDON_PORT=\d+\n", line), line
            port = int(line.split("=")[1])
            _wait_until_served(port)
            tree = _Tree(p)
            assert 2 <= len(tree.alive()) <= 4, tree.h                    # keeper, launcher, worker
            p.terminate()
            p.wait(timeout=10)
            deadline = time.monotonic() + 10
            while tree.alive() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert tree.alive() == [], (tmp_path / "err.log").read_text(encoding="utf-8")
            with socket.socket() as s:                                    # no SO_REUSEADDR: fails while it is held
                s.bind(("127.0.0.1", port))
        finally:
            (tree or _Tree(p)).end()
            if p.poll() is None:
                p.kill()
            # a leaked child would hold the pipe open: never wait on it without a limit
            threading.Thread(target=p.stdout.close, daemon=True).start()
            p.wait(timeout=10)


def _wait_until_served(port: int) -> None:
    """Until the worker answers: only then has it started its own lifeline."""
    import http.client

    for _ in range(600):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            c.request("GET", "/health?c=x")
            if c.getresponse().status == 200:
                return
        except OSError:
            time.sleep(0.05)
        finally:
            c.close()
    raise AssertionError("the add-on never answered")
