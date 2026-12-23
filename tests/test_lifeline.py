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
from proc_tree import Tree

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
            tree = Tree(p)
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
            (tree or Tree(p)).end()
            if p.poll() is None:
                p.kill()
            # a leaked child would hold the pipe open: never wait on it without a limit
            threading.Thread(target=p.stdout.close, daemon=True).start()
            p.wait(timeout=10)


# A worker that stays in its start-up for 60 s, as on a very busy PC: `sitecustomize` runs before any of astro-id.
SLOW_START = "import os, time\nif os.environ.get('ASTRO_ID_WORKER') == '1':\n    time.sleep(60)\n"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows job objects")
def test_a_worker_still_starting_ends_with_its_keeper_at_once(tmp_path):
    """Issue #14 H1: a keeper ended before its worker has started its own lifeline. The worker holds the keeper's
    stdout, so ``communicate`` used to wait until the worker got that far (19 s on a busy PC); the keeper's job ends
    it with the keeper."""
    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "sitecustomize.py").write_text(SLOW_START, encoding="utf-8")
    with FakeFacet([], addon_token=TOKEN) as fake:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACET_", "ASTRO_ID_"))}
        env.update(FACET_URL=fake.url, FACET_TOKEN=TOKEN, FACET_ADDON_ID="astro-id", FACET_LAUNCH_SECRET=SECRET,
                   ASTRO_ID_LEDGER=str(tmp_path / "l.sqlite"), PYTHONPATH=str(tmp_path / "site"))
        code = "import sys; from astro_id.cli import main; sys.exit(main(sys.argv[1:]))"
        p = subprocess.Popen([sys.executable, "-c", code, "facet", "serve", "--addon"], cwd=str(REPO), env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        tree = Tree(p)
        try:
            assert re.fullmatch(r"FACET_ADDON_PORT=\d+\n", p.stdout.readline())
            deadline = time.monotonic() + 30
            while len(tree.scan().alive()) < 3 and time.monotonic() < deadline:   # keeper, launcher, worker
                time.sleep(0.05)
            assert len(tree.alive()) >= 3, tree.h
            p.terminate()
            p.communicate(timeout=10)                 # before: 60 s, until the worker's start-up was done
            assert tree.wait_gone(10) == []
        finally:
            tree.end()
            if p.poll() is None:
                p.kill()
            threading.Thread(target=p.communicate, daemon=True).start()
            p.wait(timeout=10)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows job objects")
def test_tie_ends_a_child_and_its_children_with_the_parent():
    """A parent ties a child that starts a grandchild; both end as soon as the parent is ended."""
    sleeper = "import time; time.sleep(60)"
    child = f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', {sleeper!r}]); time.sleep(60)"
    parent = ("import subprocess, sys, time; from astro_id.facet.lifeline import tie; "
              f"p = subprocess.Popen([sys.executable, '-c', {child!r}]); print(tie(p), flush=True); time.sleep(60)")
    p = subprocess.Popen([sys.executable, "-c", parent], cwd=str(REPO), stdout=subprocess.PIPE, text=True)
    tree = Tree(p)
    try:
        assert p.stdout.readline().strip() == "True"
        deadline = time.monotonic() + 30
        while len(tree.scan().alive()) < 3 and time.monotonic() < deadline:   # base parent, child, grandchild
            time.sleep(0.05)
        n = len(tree.alive())
        assert n >= 3, tree.h
        p.terminate()
        p.wait(timeout=10)
        assert tree.wait_gone(5) == []                # before the tie: 60 s
    finally:
        tree.end()
        if p.poll() is None:
            p.kill()
        threading.Thread(target=p.communicate, daemon=True).start()   # a leaked child would hold the pipe
        p.wait(timeout=10)


def test_tie_leaves_anything_but_a_real_popen_alone():
    class StandIn:                                    # a test's fake: its pid may be someone else's process
        pid = os.getpid()
        returncode = None
        _handle = 1
    assert L.tie(StandIn()) is False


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
