"""Command line: `astro-id label|solve|site|setup|check|session|cull|serve` (contract v1.1, see CONTRACT.md) and `astro-id facet ...`."""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from contextlib import contextmanager
from pathlib import Path

from .batch import _run_sequence, add_solve_parser, policy_flags, solve_files, write_results_files  # noqa: F401
from .net import ENV as OFFLINE_ENV
from .net import offline
from .vocab import ARGPARSE_EXIT, VOCAB, exit_epilog, join_minus

CONTRACT_VERSION = 1
log = logging.getLogger("astro_id")


def version_id() -> str:
    """The id the page header shows, for tickets: astro-id-X.Y.Z-commit ("+" = uncommitted changes)."""
    from .facet.serve import build_info
    b = build_info()
    return f"astro-id-{b['version']}" + (f"-{b['commit']}" if b.get("commit") else "")


class _VersionAction(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        print(version_id())
        parser.exit()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="astro-id", formatter_class=argparse.RawDescriptionHelpFormatter,
                                description="Plate-solve night-sky photos and name the objects in them.",
                                epilog=VOCAB + "\n\n" + ARGPARSE_EXIT + " Per-command codes: astro-id <command> --help.")
    p.add_argument("--version", action=_VersionAction, nargs=0,
                   help="print the version id (astro-id-X.Y.Z-commit) and exit")
    p.add_argument("--offline", action="store_true", dest="offline_run",
                   help="never use the internet in this run (the same as ASTRO_ID_OFFLINE=1): no downloads, no "
                        "nova.astrometry.net, no elevation or place lookup; goes before the command")
    sub = p.add_subparsers(dest="cmd", required=True)
    add_solve_parser(sub)
    _add_session(sub)
    from .label import add_parser as _add_label

    _add_label(sub)
    from .moon import add_parser as _add_moon

    _add_moon(sub)
    from .facet.cli import add_parser as _add_facet

    _add_facet(sub)
    sv = sub.add_parser("serve", help="the session panel in a browser on folders on disk (no Facet needed), "
                                      "127.0.0.1 only, secret URL", formatter_class=argparse.RawDescriptionHelpFormatter,
                        description="Serve the astro session panel on this computer only (127.0.0.1, a new secret "
                                    "URL every start) and open it in a browser. With --source local (the default) "
                                    "photos come from folders on disk: object tags and sky labels are saved in a "
                                    "<photo>.astro-id.json file beside each photo. Only the FOLDERs given here and "
                                    "the ones you choose in the page are read or written. --source facet is "
                                    "`astro-id facet serve` (Facet from $FACET_URL / $FACET_TOKEN).",
                        epilog=VOCAB + "\n\n" + exit_epilog("serve"))
    sv.add_argument("folders", nargs="*", metavar="FOLDER", help="folders (or single photos) to open; more can be "
                                                                 "chosen in the page")
    sv.add_argument("--source", choices=["local", "facet"], default="local",
                    help="where photos come from: local folders (default) or a Facet library")
    sv.add_argument("--port", type=int, default=0, help="port (default: a free one)")
    sv.add_argument("--no-browser", action="store_true", help="do not open the page in a browser")
    sv.add_argument("-v", "--verbose", action="store_true")
    t = sub.add_parser("site", help="pick the observing site on Google Maps -> astro-id.toml", formatter_class=argparse.RawDescriptionHelpFormatter,
                       epilog=exit_epilog("site"))
    t.add_argument("folder")
    d = sub.add_parser("setup", help="download reference data and check for ASTAP", formatter_class=argparse.RawDescriptionHelpFormatter,
                       epilog=exit_epilog("setup"))
    d.add_argument("-v", "--verbose", action="store_true")
    for name in ("check", "doctor"):
        c = sub.add_parser(name, help="check the minimum requirements (Python, uv, ASTAP + database, Facet); "
                                      "exit 0 when all required ones pass",
                           formatter_class=argparse.RawDescriptionHelpFormatter, epilog=exit_epilog("check"))
        c.add_argument("--facet", metavar="URL", help="also check this Facet (set FACET_TOKEN for an add-on token)")
        c.add_argument("--offline", action="store_true", help="skip the internet check")
        c.add_argument("--json", action="store_true", help="machine-readable result")
    return p


@contextmanager
def _offline_run(on: bool):
    """``--offline``: the environment variable for this run, so that worker processes follow it too; put back after,
    for a caller that runs ``main`` in its own process."""
    old = os.environ.get(OFFLINE_ENV)
    if on:
        os.environ[OFFLINE_ENV] = "1"
    try:
        yield
    finally:
        if on:
            if old is None:
                os.environ.pop(OFFLINE_ENV, None)
            else:
                os.environ[OFFLINE_ENV] = old


def main(argv: list[str] | None = None) -> int:
    argv = list(argv) if argv is not None else sys.argv[1:]
    args = build_parser().parse_args(join_minus(argv))
    args.argv = argv   # as typed: the add-on keeper starts its worker with these
    with _offline_run(args.offline_run):
        return _run(args)


def _run(args) -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.DEBUG if getattr(args, "verbose", False) else logging.INFO,
                        format="%(message)s")
    for noisy in ("urllib3", "PIL"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    if args.cmd == "site":
        from .site import run_site

        return run_site(Path(args.folder))
    if args.cmd == "setup":
        return cmd_setup()
    if args.cmd in ("check", "doctor"):
        return cmd_check(args)
    if args.cmd == "label":
        from .label import run as run_label

        return run_label(args)
    if args.cmd == "moon":
        from .moon import run as run_moon

        return run_moon(args)
    if args.cmd == "session":
        return cmd_session(args)
    if args.cmd == "cull":
        return cmd_cull(args)
    if args.cmd == "facet":
        from .facet.cli import run as run_facet

        return run_facet(args)
    if args.cmd == "serve":
        return cmd_serve(args)
    return cmd_solve(args)


def _add_session(sub) -> None:
    s = sub.add_parser("session", help="astro session: preview the time/site per photo, or solve a set of photos "
                                       "with the session's choices; JSON lines on stdout", formatter_class=argparse.RawDescriptionHelpFormatter,
                     epilog=VOCAB + "\n\n" + exit_epilog("session"))
    s.add_argument("paths", nargs="*", help="photo files (or use --paths-file)")
    s.add_argument("--paths-file", help='JSON: a list of paths, or {"paths": [...], "hints": {path: {"site", "time"}}}')
    s.add_argument("--hints-file", help='JSON {path: {"site": "lat,lon[,elev]", "time": ISO}}: per-photo facts '
                                        "(a position or corrected capture time the photo library holds)")
    s.add_argument("--preview", action="store_true",
                   help="do not solve: per photo EXIF time, corrected time, window, site and timezone source, RAW twin")
    s.add_argument("--offset", help="camera clock offset, e.g. +2559d11h08m (overrides astro-id.toml)")
    s.add_argument("--tolerance-min", type=float, help="time tolerance in minutes, e.g. 5 (overrides astro-id.toml)")
    s.add_argument("--source", choices=["jpg", "raw", "auto"], help="pixels the solver reads (default astro-id.toml/jpg)")
    s.add_argument("--site", help="lat,lon[,elev_m] for photos without their own position")
    s.add_argument("--tz", help="IANA timezone of the camera-local time, e.g. America/Los_Angeles")
    s.add_argument("--min-confidence", type=int, default=65)
    s.add_argument("--save-folder-config", action="store_true",
                   help="write offset/tolerance/timezone into each photo folder's astro-id.toml first")
    s.add_argument("--cull-rule", help="cull rule as JSON text or @file (default astro-id.toml \"cull\", else built-in)")
    s.add_argument("--results", action="store_true", help="include the full frame result in each photo event")
    s.add_argument("--overlay-dir")
    s.add_argument("--no-overlay", action="store_true", help="no labeled JPGs")
    s.add_argument("--no-fallback", action="store_true")
    s.add_argument("--no-quality", action="store_true")
    s.add_argument("--no-overlay-lines", action="store_true", help="labeled JPG without constellation/asterism lines")
    s.add_argument("--overlay-scores", action="store_true", help="confidence after each sky label on the labeled JPG")
    s.add_argument("--stack-mode", choices=["representative", "all"])
    s.add_argument("--stack-gap", type=float)
    s.add_argument("-v", "--verbose", action="store_true")
    c = sub.add_parser("cull", help="re-run only the culling on stored quality metrics; one JSON document on stdout",
                       formatter_class=argparse.RawDescriptionHelpFormatter, epilog=exit_epilog("cull"))
    c.add_argument("--metrics-file", required=True,
                   help='JSON {path: quality} or {"metrics": {path: quality}, "solved": {path: bool}}')
    c.add_argument("--cull-rule", help="cull rule as JSON text or @file")
    c.add_argument("-v", "--verbose", action="store_true")


def _json_arg(text: str | None):
    if text is None:
        return None
    if text.startswith("@"):
        return json.loads(Path(text[1:]).read_text(encoding="utf-8"))
    return json.loads(text)


def _emit(ev: dict) -> None:
    sys.stdout.write(json.dumps(ev, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def cmd_session(args) -> int:
    from .session import SessionOptions, run_session, save_folder_config, time_preview

    try:
        paths = list(args.paths)
        hints: dict = {}
        if args.paths_file:
            doc = json.loads(Path(args.paths_file).read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                paths += list(doc.get("paths") or [])
                hints.update(doc.get("hints") or {})
            else:
                paths += list(doc)
        if args.hints_file:
            hints.update(json.loads(Path(args.hints_file).read_text(encoding="utf-8")))
        if not paths:
            raise ValueError("no photos: give paths or --paths-file")
        opts = SessionOptions(offset=args.offset, tolerance_min=args.tolerance_min, source=args.source,
                              site=args.site, tz=args.tz, min_confidence=args.min_confidence, hints=hints,
                              cull=_json_arg(args.cull_rule), overlay_dir=args.overlay_dir, no_overlay=args.no_overlay,
                              no_fallback=args.no_fallback, no_quality=args.no_quality,
                              overlay_scores=args.overlay_scores, overlay_lines=not args.no_overlay_lines, stack_mode=args.stack_mode,
                              stack_gap=args.stack_gap, include_results=args.results)
        opts.validate()
    except (ValueError, OSError) as exc:
        log.error("%s", exc)
        _emit({"event": "error", "error": str(exc)})
        return 2
    if args.preview:
        if args.save_folder_config:
            for w in save_folder_config([str(Path(p).parent) for p in paths], opts):
                _emit({"event": "config_saved", "path": w})
        time_preview(paths, opts, _emit)
        return 0
    from . import nova
    from .requirements import RequirementError, require_astap

    try:   # the add-on solves through here: stop early with one sentence
        require_astap(fallback_ok=not args.no_fallback and nova.available())
    except RequirementError as exc:
        log.error("%s", exc)
        _emit({"event": "error", "error": str(exc)})
        return 2
    run_session(paths, opts, _emit, save_config=args.save_folder_config)
    return 0


def cmd_cull(args) -> int:
    from .cull import validate_rule
    from .session import recull

    try:
        doc = json.loads(Path(args.metrics_file).read_text(encoding="utf-8"))
        rule = _json_arg(args.cull_rule)
        errs = validate_rule(rule)
        if errs:
            raise ValueError("; ".join(errs))
    except (ValueError, OSError) as exc:
        log.error("%s", exc)
        return 2
    metrics = doc.get("metrics", doc) if isinstance(doc, dict) else {}
    solved = doc.get("solved") if isinstance(doc, dict) and "metrics" in doc else None
    sys.stdout.write(json.dumps(recull(metrics, rule, solved), indent=1) + "\n")
    return 0


def cmd_serve(args) -> int:
    """``astro-id serve``: local folders (sources/serve_local.py), or ``--source facet`` = ``astro-id facet serve``."""
    if args.source == "facet":
        if args.folders:
            log.error("FOLDER arguments are for --source local; a Facet library chooses its photos in the page")
            return 2
        from .facet.client import FacetError
        from .facet.serve import serve

        try:
            return serve(args)
        except (FacetError, ValueError) as exc:
            log.error("%s", exc)
            return 2
    from .sources.serve_local import serve_local

    return serve_local(args)


def cmd_setup() -> int:
    from . import catalogs  # noqa: F401  (sets the catalogue downloads)
    from .core import data
    from .core.solve import available_databases, find_astap

    st = data.ensure_all()
    for k, v in st.items():
        log.info("%-10s %s", k, v)
    exe, db = find_astap()
    log.info("astap      %s", exe or "NOT FOUND (set ASTAP_PATH)")
    log.info("databases  %s", ", ".join(sorted(available_databases(db))) or "none found")
    return 0 if exe and all(v == "ok" for v in st.values()) else 3


def cmd_check(args) -> int:
    from . import requirements as R

    try:   # the marks are not in every Windows console code page
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    url = args.facet
    if url is None and os.environ.get("FACET_ADDON_ID") and os.environ.get("FACET_URL"):
        url = os.environ["FACET_URL"]      # under the add-on environment: check the Facet that started us
    doc = R.summarize(R.run_checks(offline=args.offline or offline(), facet_url=url))
    if args.json:
        print(json.dumps(doc, indent=1))
    else:
        done = "All required checks passed." if doc["ok"] else "Some required checks failed (marked with x)."
        print(R.render(doc["checks"]))
        print(done)
    return 0 if doc["ok"] else 1


def cmd_solve(args) -> int:
    from . import config as cfgmod
    from .imageio import collect
    from .timeutil import parse_offset, parse_tolerance

    target = Path(args.target)
    if not target.exists():
        log.error("not found: %s", target)
        return 2
    try:  # validate flags up front: usage errors are the only non-zero exits
        if args.offset is not None:
            parse_offset(args.offset)
        if args.time_tolerance is not None:
            parse_tolerance(args.time_tolerance)
        if args.site:
            cfgmod.parse_site(args.site)
        if args.time:
            if target.is_dir():
                raise ValueError("--time applies to a single file, not a folder")
            cfgmod.parse_time_flag(args.time, args.timezone)
        from .core.tagpolicy import make_policy

        make_policy(None, **policy_flags(args))
        if args.solve_source:
            cfgmod.parse_solve_source(args.solve_source)
        if getattr(args, "solve_mode", None):
            cfgmod.parse_solve_mode(args.solve_mode)
        stack_cfg = cfgmod.stack_config(target if target.is_dir() else target.parent, args.stack_mode, args.stack_gap)
    except ValueError as exc:
        log.error("%s", exc)
        return 2
    from . import nova
    from .requirements import RequirementError, require_astap

    try:   # fail early, in one sentence; a configured astrometry.net fallback may stand in for a missing ASTAP
        st = require_astap(fallback_ok=not args.no_fallback and nova.available())
        if st.exe is None:
            log.warning("ASTAP not found (set ASTAP_PATH); only the astrometry.net fallback can solve")
    except RequirementError as exc:
        log.error("%s", exc)
        return 2
    files = collect(target)
    if not files:
        log.error("no images in %s", target)
        return 2
    results = solve_files(files, args, stack_cfg)
    if not getattr(args, "no_results_file", False):
        write_results_files(results, Path(args.overlay_dir) if args.overlay_dir else None)
    from .session import folder_clock

    clock = folder_clock(results)
    if clock is not None:
        log.info("folder clock: %s", clock["text"])
    if args.json:
        sys.stdout.write(json.dumps({"contract": CONTRACT_VERSION, "results": results}, indent=1) + "\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
