"""Solve many photos with the ``solve`` options: the options themselves, the run, and its report files. Used by
``astro-id solve`` (cli.py) and by the astro session (session.py), so every flag means the same in both."""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .vocab import VOCAB, exit_epilog, join_minus

log = logging.getLogger("astro_id")


def add_solve_parser(sub) -> None:
    s = sub.add_parser("solve", help="solve a photo or every photo in a folder", formatter_class=argparse.RawDescriptionHelpFormatter,
                       description="Solve a photo or every photo in a folder. Writes labeled JPGs (sky labels), "
                                   "astro-id-report.csv and astro-id-results.json (every object, per frame) to "
                                   "<folder>-annotated, or --overlay-dir.\n\nSun, Moon and planets: without a clock "
                                   "offset (or --time) they are computed from the raw EXIF time and held (shown, "
                                   "not tagged) unless the photo shows them on their own source; without a site "
                                   "they are computed without a horizon check and without parallax (the Moon up to "
                                   "about 1 deg off, in its position error). No default site is ever assumed. Both "
                                   "cases add a 'warnings' entry to the frame result. Confidence = how visible an "
                                   "object is in this photo; the solve check = how accurate the plate is.",
                       epilog=VOCAB + "\n\n" + exit_epilog("solve"))
    s.add_argument("target", help="image file or folder")
    s.add_argument("--min-confidence", type=int, default=65,
                   help="report cut used by consumers (default 65); JSON always lists every object")
    s.add_argument("--offset", help="camera clock offset added to EXIF time, e.g. +2559d11h08m")
    s.add_argument("--time-tolerance", help="time uncertainty, e.g. 15m (default 15m or astro-id.toml)")
    s.add_argument("--site", help="lat,lon[,elev_m] (no elevation = unknown, computed at 0 m; never looked up online)")
    s.add_argument("--time", help="true local time of a single photo, ISO-8601 (overrides EXIF + offset; "
                                  "time_source becomes 'facet')")
    s.add_argument("--timezone", help="IANA zone of the camera-local time (EXIF + offset) and of a naive --time "
                                      "(default: astro-id.toml timezone, else inferred from the site, else system)")
    # 0.13.0: what a photo library holds for this photo (Facet's corrected date, its GPS): ranked below the photo's own
    # astro-id.toml and the folder file's [photos], above XMP and EXIF (config.resolve); set by `astro-id session`
    s.add_argument("--hint-time", help=argparse.SUPPRESS)
    s.add_argument("--hint-site", help=argparse.SUPPRESS)
    s.add_argument("--overlay-dir", help="where labeled JPGs, the CSV report and astro-id-results.json go (default: <folder>-annotated)")
    s.add_argument("--no-overlay-lines", action="store_true",
                   help="labeled JPG without constellation/asterism lines (sky labels only)")
    s.add_argument("--overlay-scores", action="store_true",
                   help="print the confidence after each sky label on the labeled JPG (default: names only)")
    s.add_argument("--solve-source", choices=["jpg", "raw", "auto"],
                   help="pixels the solver reads: jpg (default), raw (the same-stem RAW, cropped to the JPG frame), "
                        "auto (raw when a RAW twin exists, else jpg); results stay in JPG pixel space")
    s.add_argument("--solve-mode", choices=["full", "fast", "coarse_fine", "coarse-fine"],
                   help="speed method for photos of 3000 px or more: full (default: full-resolution detection, the "
                        "most accurate), fast (detect and solve on a 2x2 binned copy: faster but loses accuracy; "
                        "measured, 3 of 6 large test photos no longer solved), coarse_fine (solve a binned copy, "
                        "then measure the best stars at full resolution in small windows; falls back to full when "
                        "the fit is not grade A or B). Default: astro-id.toml solve_mode, else full")
    s.add_argument("--json", action="store_true", help="print the contract JSON to stdout")
    s.add_argument("--no-results-file", action="store_true",
                   help="do not write astro-id-results.json (the per-frame results, same shape as --json) next to "
                        "the report")
    s.add_argument("--no-overlay", action="store_true", help="no labeled JPGs (sky labels drawn over the photo)")
    s.add_argument("--no-fallback", action="store_true", help="never use nova.astrometry.net")
    s.add_argument("--no-quality", action="store_true", help="skip the per-frame quality metrics (focus, trailing...)")
    g = s.add_argument_group("tag policy (default: astro-id.toml tag_policy, else levels 1-4, stars off)")
    g.add_argument("--tag-levels", help="levels that become object tags, e.g. 1,2,3,4 (1 constellation, 2 Sun/Moon/planet, "
                                        "3 Messier/NGC/IC, 4 asterism, 5 named star)")
    g.add_argument("--star-mag-limit", type=float,
                   help="give named stars at least this bright an object tag (e.g. 1.5 = the ~20 brightest); turns level 5 on")
    g.add_argument("--max-catalog-mag", type=float, help="faintest catalog object (level 3) that gets an object tag (default 6.0)")
    g.add_argument("--tag-style", choices=["plain", "kind"],
                   help="plain: 'orion'; kind: 'constellation/orion', 'planet/jupiter' (default plain)")
    k = s.add_argument_group("stacking sequences (folder runs)")
    k.add_argument("--stack-mode", choices=["representative", "all"],
                   help="all: solve every frame on its own (default); representative: solve the middle frame of a "
                        "sequence and reuse it for frames that point the same way")
    k.add_argument("--stack-gap", type=float, help="max seconds between frames of one sequence (default 120)")
    s.add_argument("-v", "--verbose", action="store_true")


def solve_args(argv: list[str]) -> argparse.Namespace:
    """``argv`` = ["solve", ...], parsed as the command line does."""
    p = argparse.ArgumentParser(prog="astro-id")
    add_solve_parser(p.add_subparsers(dest="cmd", required=True))
    return p.parse_args(join_minus(argv))


def policy_flags(args) -> dict:
    return {"levels": args.tag_levels, "star_mag_limit": args.star_mag_limit,
            "max_catalog_mag": args.max_catalog_mag, "tag_style": args.tag_style}


def write_results_files(results: list[dict], overlay_dir: Path | None) -> list[Path]:
    """One ``astro-id-results.json`` per output folder, beside ``astro-id-report.csv`` (CLI ``solve`` only: the
    session / Facet add-on callers use ``solve_files`` directly and so never get this file)."""
    from . import config as cfgmod
    from .pipeline import RESULTS_NAME, default_overlay_dir, write_results

    by_dir: dict = {}
    for fr in results:
        od = (cfgmod.report_dir(Path(fr["file"]).parent) or overlay_dir
              or default_overlay_dir(Path(fr["file"]).parent))
        by_dir.setdefault(od, []).append(fr)
    written = []
    for od, frames in by_dir.items():
        try:
            written.append(write_results(od / RESULTS_NAME, frames))
            log.info("results: %s", written[-1])
        except OSError as exc:
            log.warning("could not write results in %s: %s", od, exc)
    return written


def solve_files(files: list[Path], args, stack_cfg, on_frame=None) -> list[dict]:
    """Solve ``files`` with the parsed ``solve`` flags ``args``; returns the frame results in ``files`` order.

    ``on_frame(result)`` (optional) is called as each frame finishes (sequence representatives first)."""
    from . import config as cfgmod
    from .parallel import run_pool, solve_workers
    from .pipeline import CSV_NAME, default_overlay_dir, process, reset_warnings, write_csv

    reset_warnings()
    overlay_dir = Path(args.overlay_dir) if args.overlay_dir else None
    pf = policy_flags(args)
    by_file: dict = {}
    rows_by_file: dict = {}

    def proc_args(f, ctx=None):
        return (args.offset, args.time_tolerance, args.site, overlay_dir, not args.no_overlay,
                not args.no_fallback, args.time, args.timezone, pf, args.min_confidence, ctx,
                args.overlay_scores, args.solve_source, not getattr(args, "no_quality", False),
                not getattr(args, "no_overlay_lines", False), getattr(args, "solve_mode", None),
                getattr(args, "hint_time", None), getattr(args, "hint_site", None))

    def keep(f, out):
        by_file[f], rows_by_file[f] = out
        if on_frame is not None:
            on_frame(out[0])

    def run_one(f, ctx=None):
        keep(f, process(f, *proc_args(f, ctx)))

    groups = [[f] for f in files]
    exifs: dict = {}
    if stack_cfg.mode == "representative" and len(files) > 1:
        from .imageio import read_exif
        from .stack import group_frames

        for f in files:
            try:
                exifs[f] = read_exif(f)
            except Exception as exc:  # unreadable EXIF: the frame stands alone
                log.debug("%s: no EXIF for stacking (%s)", f.name, exc)
                exifs[f] = None
        groups = group_frames(files, exifs, stack_cfg.gap_s)
        for g in groups:
            if len(g) > 1:
                log.info("stacking sequence: %s", ", ".join(f.name for f in g))
    done = 0
    singles = [g[0] for g in groups if len(g) == 1]
    workers = solve_workers(len(singles))
    if workers > 1:   # several photos at once (docs/archive/plans/2026-12-15-parallel-solve.md); same results as serial
        log.info("solving %d photos, %d at a time", len(singles), workers)

        def pooled(f, out):
            nonlocal done
            done += 1
            log.info("[%d/%d] %s", done, len(files), f.name)
            keep(f, out)

        run_pool(singles, proc_args, workers, pooled, on_lost=lambda f: pooled(f, process(f, *proc_args(f))))
        groups = [g for g in groups if len(g) > 1]
    for g in groups:
        if len(g) == 1:
            done += 1
            log.info("[%d/%d] %s", done, len(files), g[0].name)
            run_one(g[0])
            continue
        _run_sequence(g, run_one, by_file, rows_by_file, args, overlay_dir, pf, stack_cfg, exifs, done, len(files),
                      on_frame)
        done += len(g)
    results, rows_by_dir = [], {}
    for f in files:
        results.append(by_file[f])
        # add-on mode (a data home): the report goes to the folder's home entry, never beside the photos
        od = cfgmod.report_dir(f.parent) or overlay_dir or default_overlay_dir(f.parent)
        rows_by_dir.setdefault(od, []).extend(rows_by_file[f])
    for od, rows in rows_by_dir.items():
        if getattr(args, "no_report", False):     # the standalone panel: no report folder until an export (W01)
            break
        try:
            p = write_csv(od / CSV_NAME, rows)
            log.info("report: %s", p)
        except OSError as exc:
            log.warning("could not write report in %s: %s", od, exc)
    solved = sum(r["solved"] for r in results)
    log.info("done: %d/%d solved", solved, len(results))
    return results


def _run_sequence(group, run_one, by_file, rows_by_file, args, overlay_dir, pf, stack_cfg, exifs, done, total,
                  on_frame=None):
    """Solve the middle frame; frames that register to it reuse its objects, the rest are solved alone."""
    from .pipeline import process_copy
    from .stack import representative, verify

    rep = representative(group)
    ctx: dict = {}
    log.info("[%d/%d] %s (sequence representative)", done + 1, total, rep.name)
    run_one(rep, ctx)
    for n, f in enumerate([f for f in group if f != rep], start=2):
        log.info("[%d/%d] %s (sequence of %s)", done + n, total, f.name, rep.name)
        m = None
        if by_file[rep]["solved"] and "sol" in ctx:
            try:
                m = verify(f, exifs[f], ctx["sol"], stack_cfg.tol)
            except Exception as exc:
                log.warning("%s: stack check failed (%s); solving it alone", f.name, exc)
        if m is None:
            if by_file[rep]["solved"]:
                log.info("%s: pointing differs from %s; solving it alone", f.name, rep.name)
            run_one(f)
            continue
        by_file[f], rows_by_file[f] = process_copy(f, by_file[rep], ctx["sol"], ctx["ident"], m, args.offset,
                                                   args.time_tolerance, args.site, overlay_dir, not args.no_overlay,
                                                   args.timezone, pf, args.overlay_scores,
                                                   not getattr(args, "no_quality", False),
                                                   overlay_lines=not getattr(args, "no_overlay_lines", False))
        if on_frame is not None:
            on_frame(by_file[f])
