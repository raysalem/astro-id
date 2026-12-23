"""Several photos at once (docs/archive/plans/2026-12-15-parallel-solve.md)."""
import os
import shutil
from pathlib import Path

import pytest

from astro_id import parallel


def test_workers_setting(monkeypatch):
    monkeypatch.setenv(parallel.ENV, "3")
    assert parallel.solve_workers(10) == 3
    assert parallel.solve_workers(2) == 2          # never more than the photos
    monkeypatch.setenv(parallel.ENV, "0")
    assert parallel.solve_workers(10) == 1
    monkeypatch.setenv(parallel.ENV, "many")
    assert parallel.solve_workers(10) == 1         # not a number: one at a time
    monkeypatch.delenv(parallel.ENV)
    assert 1 <= parallel.solve_workers(10) <= parallel.MAX_DEFAULT


def test_pool_delivers_every_photo_once():
    files = [f"p{i}" for i in range(7)]
    got = {}
    parallel.run_pool(files, lambda f: (f.upper(),), 3, lambda f, out: got.setdefault(f, out), fn=repr)
    assert set(got) == set(files)
    assert got["p2"] == repr(("p2", ("P2",)))


def test_stop_cancels_the_rest():
    class Stop(BaseException):
        pass
    seen = []

    def on_done(f, out):
        seen.append(f)
        raise Stop
    with pytest.raises(Stop):
        parallel.run_pool([f"p{i}" for i in range(40)], lambda f: (), 2, on_done, fn=repr)
    assert len(seen) == 1


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.real_gate
def test_pool_matches_serial(tmp_path, monkeypatch):
    """The real engine on two example frames: the pool gives the same results as one at a time."""
    from astro_id import requirements as R
    from astro_id.cli import main
    import json
    if R.astap_status().short_problem:
        pytest.skip("ASTAP not installed")
    frames = sorted(EXAMPLES.glob("*.jpg"))[:2]
    out = {}
    for n in ("1", "2"):
        d = tmp_path / n
        d.mkdir()
        for f in frames:
            shutil.copy(f, d / f.name)
        monkeypatch.setenv(parallel.ENV, n)
        cfg = EXAMPLES / "astro-id.toml"
        if cfg.exists():
            shutil.copy(cfg, d / cfg.name)
        main(["solve", str(d), "--no-overlay"])
        res = json.loads((tmp_path / f"{n}-annotated" / "astro-id-results.json").read_text(encoding="utf-8"))["results"]
        out[n] = {Path(r["file"]).name: (r["solved"], r["grade"], r["stars"], r["rms_px"], r["center_ra_deg"],
                                         sorted(o["name"] for o in r.get("objects", []))) for r in res}
    assert out["1"] == out["2"]


def test_workers_get_the_data_home(tmp_path):
    """Add-on mode keeps the folder setup under a data home (config._DATA_HOME): workers must see it (review 1)."""
    from astro_id import config as cfgmod
    cfgmod.set_data_home(tmp_path)
    try:
        got = {}
        parallel.run_pool(["a", "b"], lambda f: (), 2, got.__setitem__, fn=parallel._probe_home)
    finally:
        cfgmod.set_data_home(None)
    assert set(got.values()) == {str(tmp_path)}


def test_dead_worker_photo_is_solved_after(tmp_path):
    """A worker that dies (out of memory) does not end the run: its photos come back to the caller (review 1)."""
    lost = []
    parallel.run_pool(["a", "b", "c"], lambda f: (), 2, lambda f, out: None, fn=parallel._probe_die,
                      on_lost=lost.append)
    assert sorted(lost) == ["a", "b", "c"]
    with pytest.raises(Exception):
        parallel.run_pool(["a"], lambda f: (), 2, lambda f, out: None, fn=parallel._probe_die)
