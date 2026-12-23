"""One solve under a caller's control (time limit, cancel, pointing, bytes), black photos, and ASTAP on odd paths."""
from __future__ import annotations

import inspect
import io
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from astro_id import core
from astro_id import solve as app
from astro_id.core import solve
from astro_id.core.solve import Limits

EXAMPLE = Path(__file__).parents[1] / "examples" / "01-cassiopeia-perseus.jpg"
W, H = 1800, 1200
FRAME = SimpleNamespace(width=W, height=H, focal_mm=20.0, focal35_mm=None)


def star_field(amp=(40, 200), n=600, sky=30.0, noise=2.0) -> np.ndarray:
    rng = np.random.default_rng(3)
    img = rng.normal(sky, noise, (H, W))
    yy, xx = np.mgrid[-3:4, -3:4]
    for x, y, a in zip(rng.uniform(5, W - 5, n), rng.uniform(5, H - 5, n), rng.uniform(*amp, n)):
        x0, y0 = int(x), int(y)
        img[y0 - 3:y0 + 4, x0 - 3:x0 + 4] += a * np.exp(-((xx + x0 - x) ** 2 + (yy + y0 - y) ** 2) / 2.0)
    return img.clip(0, 255).round().astype(np.uint8)


@pytest.fixture
def fake_astap(tmp_path, monkeypatch):
    """ASTAP replaced by a python script (run by the interpreter itself, so that stopping it leaves nothing behind)."""
    real, exe = subprocess.Popen, Path(getattr(sys, "_base_executable", None) or sys.executable)
    seen = SimpleNamespace(runs=[], commands=[])
    monkeypatch.setattr(solve, "FOV_LADDER", (30.0,))        # fewer runs, the same paths

    def use(code: str):
        script = tmp_path / "fake_astap.py"
        script.write_text(code)

        def popen(cmd, **kw):
            seen.commands.append(cmd)
            seen.runs.append(real([cmd[0], "-I", str(script), *cmd[1:]], **kw))
            return seen.runs[-1]
        monkeypatch.setattr(solve.subprocess, "Popen", popen)
        monkeypatch.setattr(solve, "find_astap", lambda: (exe, None))
        return seen
    return use


SLEEP = "import time; time.sleep(60)"


def _assert_stopped(sol, seen, why):
    assert not sol.solved and sol.error == f"stopped: {why}" and (sol.width, sol.height) == (W, H)
    assert len(seen.runs) == 1 and seen.runs[0].poll() is not None      # it ran, and it is gone


# ---------------------------------------------------------------- limits
def test_time_limit_ends_a_running_astap(fake_astap):
    """The limit must fall while ASTAP runs. The time to get there is one sample and varies with load (2-21 s on
    one busy PC, issue #26), so a limit that ran out before ASTAP started is doubled and tried again."""
    seen = fake_astap(SLEEP)
    gray = star_field().astype(np.float32)
    limit = _time_to_astap(gray, seen) * 1.5 + 1.0
    for _ in range(4):
        seen.runs.clear()
        t0 = time.monotonic()
        sol = solve.solve_gray(gray, FRAME, 1, time_limit_s=limit)
        took = time.monotonic() - t0
        if seen.runs:
            break
        limit *= 2                                       # the computer got slower: ASTAP never started
    _assert_stopped(sol, seen, "time limit reached")
    assert took < limit + 2.0                            # ended by the limit, not by the fake ASTAP's 60 s


def _time_to_astap(gray, seen) -> float:
    cancel, t0 = threading.Event(), time.monotonic()
    started = []

    def watch():
        while not seen.runs:
            time.sleep(0.01)
        started.append(time.monotonic() - t0)
        cancel.set()
    t = threading.Thread(target=watch, daemon=True)
    t.start()
    solve.solve_gray(gray, FRAME, 1, cancel=cancel)
    t.join(5)
    return started[0]


def test_cancel_ends_a_running_astap(fake_astap):
    seen = fake_astap(SLEEP)
    cancel, stopped_at = threading.Event(), []

    def watch():
        while not seen.runs:
            time.sleep(0.01)
        time.sleep(0.3)
        stopped_at.append(time.monotonic())
        cancel.set()
    threading.Thread(target=watch, daemon=True).start()
    sol = solve.solve_gray(star_field().astype(np.float32), FRAME, 1, cancel=cancel)
    assert time.monotonic() - stopped_at[0] < 0.6
    _assert_stopped(sol, seen, "cancelled")


def test_a_cancelled_or_late_solve_never_starts_astap(fake_astap):
    seen = fake_astap(SLEEP)
    cancel = threading.Event()
    cancel.set()
    img = star_field()
    assert core.plate_solve(img, focal_mm=20, cancel=cancel).error == "stopped: cancelled"
    assert core.plate_solve(img, focal_mm=20, time_limit_s=0).error == "stopped: time limit reached"
    assert app.solve_image(_png(img), time_limit_s=0).error == "stopped: time limit reached"
    assert not seen.runs


@pytest.mark.parametrize("mode", solve.SOLVE_MODES)
def test_limits_hold_in_every_mode(fake_astap, monkeypatch, mode):
    monkeypatch.setattr(solve, "CF_MIN_EDGE", 500)
    seen = fake_astap(SLEEP)
    cancel = threading.Event()

    def watch():
        while not seen.runs:
            time.sleep(0.01)
        cancel.set()
    threading.Thread(target=watch, daemon=True).start()
    sol = core.plate_solve(star_field(), focal_mm=20, mode=mode, cancel=cancel)
    _assert_stopped(sol, seen, "cancelled")


def test_the_fallback_gets_the_limits(monkeypatch):
    from astro_id import nova

    cancel, seen = threading.Event(), []
    monkeypatch.setattr(solve, "solve_with_astap", lambda *a: None)

    def upload(gray, w, h, attempts, scale, limits=None):
        seen.append(limits)
        cancel.set()
        limits.check()
    monkeypatch.setattr(nova, "fallback", upload)
    sol = app.solve_image(_png(star_field()), use_fallback=True, cancel=cancel, time_limit_s=60)
    assert sol.error == "stopped: cancelled" and seen[0].cancel is cancel and seen[0].end > time.monotonic()


def test_plate_solve_and_solve_image_take_the_same_limits():
    for fn in (core.plate_solve, app.solve_image, solve.solve_gray):
        p = inspect.signature(fn).parameters
        assert all(p[n].kind is p[n].KEYWORD_ONLY and p[n].default is None for n in ("time_limit_s", "cancel", "near")), fn


# ---------------------------------------------------------------- pointing
def test_near_goes_to_astap_in_its_units(fake_astap):
    seen = fake_astap("raise SystemExit(1)")
    sol = core.plate_solve(star_field(), focal_mm=20, near=(-15.0, -30.5))
    assert not sol.solved and sol.error == "no plate solution"
    for cmd in seen.commands:
        assert float(cmd[cmd.index("-ra") + 1]) == 23.0         # hours
        assert float(cmd[cmd.index("-spd") + 1]) == 59.5        # degrees from the south pole
        assert cmd[cmd.index("-r") + 1] == "180"                # a hint, not a fence
    seen.commands.clear()
    core.plate_solve(star_field(), focal_mm=20)
    assert seen.commands and not any("-ra" in c or "-spd" in c for c in seen.commands)


def test_a_replaced_run_astap_with_the_old_arguments_still_works(monkeypatch):
    calls = []

    def run_astap(fits_path, fov, exe, db, timeout=None, downsample=None, tolerance=None):
        assert Path(fits_path).is_file()
        calls.append(fov)
    monkeypatch.setattr(solve, "find_astap", lambda: (Path("astap_cli"), None))
    monkeypatch.setattr(solve, "run_astap", run_astap)
    sol = core.plate_solve(star_field(), focal_mm=20)
    assert calls and sol.error == "no plate solution" and len(sol.trail) == len(calls)
    assert all("exit_code" not in r for r in sol.trail)


def test_pixels_of_another_shape_are_refused():
    with pytest.raises(ValueError, match="rotated or cropped"):
        solve.solve_gray(np.zeros((W, H), np.float32), FRAME, 1)


# ---------------------------------------------------------------- bytes
def _png(a: np.ndarray) -> bytes:
    b = io.BytesIO()
    Image.fromarray(a).save(b, "PNG")
    return b.getvalue()


def test_bytes_and_file_give_the_same_pixels_and_lens(monkeypatch):
    got = []
    monkeypatch.setattr(solve, "solve_gray", lambda gray, exif, reduce, **k: got.append((gray, exif, reduce)))
    raw = EXAMPLE.read_bytes()
    for photo in (EXAMPLE, str(EXAMPLE), raw, bytearray(raw), memoryview(raw)):
        app.solve_image(photo)
    for gray, exif, reduce in got[1:]:
        assert np.array_equal(gray, got[0][0]) and reduce == got[0][2]
        assert (exif.width, exif.height, exif.focal_mm, exif.focal35_mm) == tuple(
            getattr(got[0][1], n) for n in ("width", "height", "focal_mm", "focal35_mm"))


# ---------------------------------------------------------------- black photos
def _black(kind: str) -> np.ndarray:
    rng = np.random.default_rng(0)
    if kind == "zeros":
        return np.zeros((H, W), np.uint8)
    if kind.startswith("noise"):
        return rng.normal(0, float(kind[5:]), (H, W)).round().clip(0, 255).astype(np.uint8)
    b = io.BytesIO()
    Image.fromarray(rng.normal(0, 1, (H, W)).clip(0, 255).astype(np.uint8)).save(b, "JPEG", quality=75)
    return np.asarray(Image.open(b))


@pytest.mark.parametrize("kind", ["zeros", "noise0.3", "noise1", "jpeg"])
def test_a_black_photo_never_reaches_astap(fake_astap, kind):
    seen = fake_astap("raise SystemExit(1)")
    img = _black(kind)
    for sol in (core.plate_solve(img, focal_mm=20), core.plate_solve(img)):
        assert not sol.solved and sol.error.startswith("too few stars"), sol.error
        assert "black" in sol.error
    assert not seen.runs


@pytest.mark.parametrize("mode", ["full", "fast", "coarse_fine"])
@pytest.mark.parametrize("sigma", [2, 5])
def test_a_noisy_black_frame_of_camera_size_never_reaches_astap(fake_astap, sigma, mode):
    seen = fake_astap("raise SystemExit(1)")
    img = np.random.default_rng(1).normal(2, sigma, (2168, 3252)).round().clip(0, 255).astype(np.uint8)
    sol = core.plate_solve(img, focal_mm=20, mode=mode)
    assert not sol.solved and "black" in sol.error and not seen.runs, (sol.error, len(seen.runs))


def test_a_dark_photo_full_of_stars_is_not_taken_for_noise(fake_astap):
    """Wide stars that fill much of a dark frame must not count as its noise."""
    seen = fake_astap("raise SystemExit(1)")
    core.plate_solve(star_field((8, 18), 1500, 2.0, 0.7), focal_mm=20)
    assert seen.runs


def test_a_time_limit_bounds_the_upload_too(monkeypatch):
    import requests

    from astro_id import nova

    asked = []

    def slow(url, timeout=None, **kw):
        asked.append(timeout)
        time.sleep(timeout)
        raise requests.Timeout("too slow")

    monkeypatch.setattr(requests, "post", slow)
    with pytest.raises(solve.SolveStopped):
        nova.solve_with_astrometry_net(np.zeros((20, 30)), 30, 20, "key", [], limits=solve.Limits(time.monotonic() + 0.3))
    assert len(asked) == 1 and asked[0] <= 0.36


@pytest.mark.parametrize("sky, noise, amp", [(3.0, 1.0, (10, 25)), (30.0, 1.0, (9, 14)), (0.0, 0.3, (9, 30))])
def test_a_faint_star_field_still_reaches_astap(fake_astap, sky, noise, amp):
    seen = fake_astap("raise SystemExit(1)")
    sol = core.plate_solve(star_field(amp, 60, sky, noise), focal_mm=20)
    assert seen.runs and "black" not in sol.error


# ---------------------------------------------------------------- ASTAP's own trouble, odd paths
@pytest.mark.parametrize("code, text", solve.ASTAP_BROKEN.items())
def test_an_astap_failure_is_not_called_no_solution(fake_astap, code, text):
    fake_astap(f"raise SystemExit({code})")
    sol = core.plate_solve(star_field(), focal_mm=20)
    assert not sol.solved and text in sol.error and f"exit code {code}" in sol.error
    assert "no plate solution" not in sol.error
    assert all(r["exit_code"] == code for r in sol.trail)
    assert any(f"exit code {code}" in a for a in sol.attempts)


def _real_astap() -> bool:
    exe, db = solve.find_astap()
    return exe is not None and "w08" in solve.available_databases(db)


@pytest.fixture
def odd_temp(tmp_path, monkeypatch):
    odd = tmp_path / "Zoë Müller 星空"
    odd.mkdir()
    for v in ("TEMP", "TMP", "TMPDIR"):
        monkeypatch.setenv(v, str(odd))
    monkeypatch.setattr(solve.tempfile, "tempdir", None)
    return odd


@pytest.mark.skipif(not _real_astap(), reason="ASTAP with the W08 database is not installed")
@pytest.mark.parametrize("short_names", [True, False])
def test_astap_solves_with_a_temporary_folder_it_cannot_spell(odd_temp, tmp_path, monkeypatch, short_names):
    used = []
    if not short_names:         # a drive without 8.3 names: the work folder goes elsewhere
        if sys.platform != "win32":
            pytest.skip("Windows only")
        public = tmp_path / "public"
        public.mkdir()
        monkeypatch.setenv("PROGRAMDATA", str(public))
        monkeypatch.setattr(solve, "plain_path", lambda p: p)
    real = solve.run_astap
    monkeypatch.setattr(solve, "run_astap", lambda fp, *a, **k: used.append(fp) or real(fp, *a, **k))
    sol = app.solve_image(EXAMPLE)
    assert sol.solved and sol.grade in "AB", (sol.error, sol.attempts[:3])
    if sys.platform == "win32":
        assert str(used[0]).isascii()
    assert not [p for d in (odd_temp, tmp_path / "public") if d.is_dir() for p in d.iterdir()]


@pytest.mark.skipif(not _real_astap() or sys.platform != "win32", reason="needs ASTAP with the W08 database, Windows")
def test_astap_installed_in_a_folder_it_cannot_spell_solves(tmp_path, monkeypatch):
    """The usual place is under the user's name; with a plain path for the photo only, every solve failed."""
    import shutil

    exe, db = solve.find_astap()
    odd = tmp_path / "Zoë 星" / "astap"
    odd.mkdir(parents=True)
    for p in (exe, *db.glob("w08*")):
        shutil.copy2(p, odd)
    held = sorted(p.name for p in odd.iterdir())
    monkeypatch.setenv("ASTAP_PATH", str(odd))
    monkeypatch.delenv("ASTAP_DB", raising=False)
    monkeypatch.setattr(solve, "plain_path", lambda p: p)       # a drive without 8.3 names
    sol = app.solve_image(EXAMPLE)
    assert sol.solved, sol.attempts
    assert sorted(p.name for p in odd.iterdir()) == held        # the second name is gone, the folder is not


def test_a_plain_database_folder_gets_no_second_name(tmp_path):
    assert solve._plain_db(tmp_path, tmp_path) == tmp_path and solve._plain_db(None, tmp_path) is None
    assert not list(tmp_path.iterdir())


def test_plain_path_leaves_ordinary_paths_alone(tmp_path):
    assert solve.plain_path(tmp_path) == tmp_path
    gone = Path("Q:/no-such-ä")
    assert solve.plain_path(gone) == gone
