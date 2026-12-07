"""The system folder window helper (``astro_id.sources.native_pick``): busy, timeout, failure and utf-8 paths. Tk is
never opened here: ``subprocess.run`` is faked, and the utf-8 round trip runs a tiny child with the same flags."""
from __future__ import annotations

import subprocess
import sys

import pytest

from astro_id.sources import native_pick

NON_ASCII = "C:/Fotos/Nuit étoilée/星空"


def _fake(result=None, exc=None):
    def run(argv, **kw):
        _fake.argv = argv
        if exc:
            raise exc
        return result
    return run


def test_choice_is_decoded_as_utf8(monkeypatch):
    done = subprocess.CompletedProcess([], 0, NON_ASCII.encode("utf-8"), b"")
    monkeypatch.setattr(native_pick.subprocess, "run", _fake(done))
    assert native_pick.choose_folder("t", "C:/start") == NON_ASCII
    assert _fake.argv[1:4] == ["-I", "-X", "utf8"] and _fake.argv[-2:] == ["t", "C:/start"]


def test_cancel_and_timeout_are_none(monkeypatch):
    monkeypatch.setattr(native_pick.subprocess, "run", _fake(subprocess.CompletedProcess([], 0, b"", b"")))
    assert native_pick.choose_folder() is None
    monkeypatch.setattr(native_pick.subprocess, "run", _fake(exc=subprocess.TimeoutExpired("x", 1)))
    assert native_pick.choose_folder() is None
    assert native_pick._LOCK.acquire(blocking=False)   # released after a timeout
    native_pick._LOCK.release()


def test_failure_raises_runtime_error(monkeypatch):
    bad = subprocess.CompletedProcess([], 1, b"", "Traceback\nTclError: no display name".encode("utf-8"))
    monkeypatch.setattr(native_pick.subprocess, "run", _fake(bad))
    with pytest.raises(RuntimeError, match="no display name"):
        native_pick.choose_folder()


def test_second_window_is_busy():
    assert native_pick._LOCK.acquire(blocking=False)
    try:
        with pytest.raises(native_pick.PickerBusy):
            native_pick.choose_folder()
    finally:
        native_pick._LOCK.release()


def test_child_flags_carry_non_ascii_through_a_pipe():
    """The same flags and byte write as the real child: a non-ASCII path survives the Windows pipe."""
    code = "import sys; sys.stdout.buffer.write(sys.argv[1].encode('utf-8'))"
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", code, NON_ASCII], capture_output=True, timeout=60)
    assert r.returncode == 0 and r.stdout.decode("utf-8") == NON_ASCII
