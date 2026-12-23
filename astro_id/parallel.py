"""Solve several photos at once (docs/archive/plans/2026-12-15-parallel-solve.md).

Each photo is independent (its own image, ASTAP run and output files), so a folder is spread over a pool of worker
processes. Results are the same as one at a time; only the finish order changes. One worker = the serial path."""
from __future__ import annotations

import logging
import os
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from multiprocessing import get_context

log = logging.getLogger("astro_id")

ENV = "ASTRO_ID_WORKERS"
MAX_DEFAULT = 4   # measured: about 2x at 4 workers on a 24-thread PC, flat past that (memory bandwidth)


def solve_workers(n_files: int) -> int:
    """How many photos to solve at once: ``ASTRO_ID_WORKERS`` if set, else min(4, cores // 4); never more than the
    photos, never under 1."""
    raw = os.environ.get(ENV, "").strip()
    try:
        n = int(raw) if raw else min(MAX_DEFAULT, (os.cpu_count() or 1) // 4)
    except ValueError:
        log.warning("%s=%r is not a number; solving one photo at a time", ENV, raw)
        n = 1
    return max(1, min(n, n_files))


def _init_worker(level: int, home) -> None:
    """Carry the parent's process-wide settings into a spawned worker: log level, and the add-on's data home
    (config._DATA_HOME, where the folder setup lives in add-on mode; review attempt 1)."""
    from . import config as cfgmod
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")
    cfgmod.set_data_home(home)


def _solve_one(job):
    from .pipeline import process
    f, a = job
    return process(f, *a)


def run_pool(files, args_for, n: int, on_done, fn=_solve_one, on_lost=None) -> None:
    """Solve ``files`` on ``n`` worker processes; ``args_for(f)`` gives ``pipeline.process``'s arguments after the
    path. ``on_done(f, (fr, rows))`` runs here, in this process, as each photo finishes. If it raises (the page's
    Stop), queued photos are cancelled, the workers are ended, and the exception goes on. ``fn`` (a module-level
    function of ``(f, args)``) is the work per photo; tests swap it. A photo whose worker died (out of memory, killed)
    goes to ``on_lost(f)`` after the pool, so the caller can solve it in this process; without ``on_lost`` the
    error goes on."""
    from . import config as cfgmod
    ctx = get_context("spawn")
    ex = ProcessPoolExecutor(n, mp_context=ctx, initializer=_init_worker,
                             initargs=(logging.getLogger("astro_id").getEffectiveLevel(), cfgmod.data_home()))
    lost = []
    ok = False
    try:
        of = {ex.submit(fn, (f, args_for(f))): f for f in files}
        pending = set(of)
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for fut in done:
                try:
                    out = fut.result()
                except Exception as exc:   # the worker died (BrokenProcessPool) or fn raised
                    if on_lost is None:
                        raise
                    log.warning("%s: worker failed (%s); solving it on its own", of[fut], exc)
                    lost.append(of[fut])
                    continue
                on_done(of[fut], out)
        ok = True
    finally:
        if ok:
            ex.shutdown(wait=True)
        else:
            procs = list((getattr(ex, "_processes", None) or {}).values())
            ex.shutdown(wait=False, cancel_futures=True)
            for p in procs:       # photos already running: stop them rather than let them write after a Stop
                try:
                    p.terminate()
                except Exception:   # already gone
                    pass
    for f in lost:
        on_lost(f)


# Test probes (tests/test_parallel.py): a spawned worker can only run module-level functions it can import.
def _probe_home(job):
    from . import config as cfgmod
    return str(cfgmod.data_home())


def _probe_die(job):
    os._exit(3)
