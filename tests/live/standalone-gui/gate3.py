"""Gate 3 (mechanical GUI gate) runner for the standalone panel: prepares fixture folders (copies of the example
frames only), then runs the gate specs f to i. The specs start and stop their own ``astro-id serve --source local``
servers on free ports, each on its own data folder. Never touches a real library or another running server.

    uv run python tests/live/standalone-gui/gate3.py [--spec f --spec g ...] [--out <folder for shots and results>]

Work folder: ``$ASTRO_GATE3_WORK`` or a new temp folder; one area per spec (``<work>/<f|g|h|i>/photos``, ``data``).
Output (screenshots, probe-results.json, flow-metrics.json, GIF): ``--out`` or ``<work>/out``.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SPECS = {"f": "f-ray-sheet.spec.ts", "g": "g-storyboard-probe.spec.ts", "h": "h-dirty-profile.spec.ts",
         "i": "i-main-task-video.spec.ts", "j": "j-real-shape.spec.ts", "k": "k-old-profile.spec.ts",
         "l": "l-ray-sheet.spec.ts", "n": "n-lifecycle.spec.ts", "o": "o-hunt2.spec.ts",
         "p": "p-owner-0-4.spec.ts"}
REALSHAPE = {"j", "k", "l", "n", "o", "p"}            # these specs use the real-shape tree (fixtures/realshape.py)
# spec k's profile ladder: the builds whose state the new build must take over (tools/make_profile.py); the first
# is the last build handed to the owner, the second the location-and-time build before the round-1 GUI path
PROFILE_REFS = [r for r in os.environ.get("ASTRO_GATE3_PROFILES", "afa6398 810f2bb").split() if r]
SITE = {"name": "Tierra del Sol", "lat": 32.6064, "lon": -116.3239, "elev_m": 1100}


def _dms(v: float):
    v = abs(v)
    d = int(v)
    m = int((v - d) * 60)
    s = round(((v - d) * 60 - m) * 60, 2)
    return (float(d), float(m), float(s))


def phone_copy(src: Path, dest: Path, lat: float, lon: float) -> None:
    """A small JPEG copy with GPS EXIF, as a phone writes it."""
    from PIL import Image

    im = Image.open(src)
    ex = im.getexif()
    out = Image.Exif()
    out[0x010F], out[0x0110] = "TestPhone", "Model 1"
    out[0x0132] = "2026:11:09 20:15:00"
    out[0x8769] = {36867: "2026:11:09 20:15:00", 36868: "2026:11:09 20:15:00"}
    out[0x8825] = {1: "N" if lat >= 0 else "S", 2: _dms(lat), 3: "E" if lon >= 0 else "W", 4: _dms(lon),
                   5: b"\x00", 6: 1100.0}
    del ex
    im.resize((1200, 800)).save(dest, "JPEG", quality=85, exif=out.tobytes())


def prepare(area: Path) -> None:
    ex = REPO / "examples"
    f = {n[:2]: p for p in sorted(ex.glob("0*.jpg")) for n in [p.name]}
    plan = {"nightA": ["01", "02"], "nightB": ["03", "04", "05"], "nightC": ["05"], "top": ["01", "02"],
            "top/astro": ["03", "04"]}
    for sub in ("data", "empty-outside", "photos/phone", *("photos/" + k for k in plan)):
        (area / sub).mkdir(parents=True, exist_ok=True)
    for sub, ids in plan.items():
        for i in ids:
            shutil.copy2(f[i], area / "photos" / sub / f[i].name)
    # the subfolder has its own settings; the top folder has none
    (area / "photos" / "top" / "astro" / "astro-id.json").write_text(json.dumps(
        {"clock_offset": "+2559d11h08m", "time_tolerance_min": 15, "timezone": "America/Los_Angeles", "site": SITE}),
        encoding="utf-8")
    for k, (i, dlat, dlon) in enumerate((("01", -0.0004, 0.0003), ("02", 0.0, 0.0), ("04", 0.0005, -0.0002))):
        phone_copy(f[i], area / "photos" / "phone" / f"phone-{k + 1}.jpg", 32.614 + dlat, -116.333 + dlon)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", action="append", help="run only these spec letters (f, g, h, i)")
    ap.add_argument("--out", help="folder for screenshots and result files (default <work>/out)")
    args = ap.parse_args()
    work = Path(os.environ.get("ASTRO_GATE3_WORK") or tempfile.mkdtemp(prefix="astro-gate3-"))
    out = Path(args.out) if args.out else work / "out"
    (out / "shots").mkdir(parents=True, exist_ok=True)
    letters = [s for s in SPECS if not args.spec or s in args.spec]
    # spec l walks the owner's TEST.md sheet, which lives outside this repo: its path only ever comes from the env
    sheet = os.environ.get("ASTRO_GATE3_SHEET", "")
    skipped_l = ""
    if "l" in letters and not (sheet and Path(sheet).is_file()):
        why = "ASTRO_GATE3_SHEET is not set" if not sheet else f"ASTRO_GATE3_SHEET is not a file: {sheet}"
        if args.spec:                            # asked for by name: refuse at once, in words
            print(f"gate3: spec l needs the owner's TEST.md sheet, but {why}. Set it to that file and run again.",
                  file=sys.stderr)
            return 2
        letters.remove("l")
        skipped_l = (f"\n{'=' * 78}\nSPEC l SKIPPED: {why}. Gate 3 is INCOMPLETE (exit 3 if the rest passes).\n"
                     f"Set ASTRO_GATE3_SHEET to the release's TEST.md and run again for a full gate.\n{'=' * 78}\n")
        print(skipped_l)
    for s in letters:
        area = work / s
        shutil.rmtree(area, ignore_errors=True)
        if s in REALSHAPE:
            sys.path.insert(0, str(HERE / "fixtures"))
            import realshape

            (area / "data").mkdir(parents=True, exist_ok=True)
            if s != "k":
                realshape.build(area, cache=work / ".cache")
            else:                                # one tree + one profile per ladder rung, made by that build
                sys.path.insert(0, str(REPO / "tools"))
                import make_profile

                for ref in PROFILE_REFS:
                    tree = realshape.build(area / ref, cache=work / ".cache")
                    for line in make_profile.make(ref, tree, area / ref / "data"):
                        print(line)
        else:
            prepare(area)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    env = dict(os.environ, ASTRO_GATE3_ROOT=str(work), ASTRO_GATE3_OUT=str(out), ASTRO_GATE3_PY=sys.executable,
               ASTRO_GATE3_REPO=str(REPO), ASTRO_GATE3_COMMIT=commit, ASTRO_GATE3_BRANCH=branch,
               BUILD_HASH=f"{branch}@{commit}", ASTRO_GUI_RESULTS=str(work / "pw-results"),
               ASTRO_GATE3_PROFILES=" ".join(PROFILE_REFS))
    r = subprocess.run("npx playwright test " + " ".join(SPECS[s] for s in letters), cwd=HERE, env=env, shell=True)
    # the human-review page (written by the reporter beside the specs) goes with the screenshots
    hr = HERE / "test-results"
    if (hr / "human-review.html").exists() and "g" in letters:
        shutil.copy2(hr / "human-review.html", out / "human-review.html")
        shutil.rmtree(out / "human-review", ignore_errors=True)
        if (hr / "human-review").exists():
            shutil.copytree(hr / "human-review", out / "human-review")
    frames = out / "gif-frames"
    if "i" in letters and frames.exists():
        make_gif(frames, out / "main-task.gif")
    print(f"work folder: {work}\noutput: {out}")
    if skipped_l:
        print(skipped_l)
        return r.returncode or 3
    return r.returncode


def make_gif(frames: Path, dest: Path, max_s: float = 20.0) -> None:
    """Screenshots taken through the flow -> one GIF of at most ``max_s`` seconds. Frames that repeat the one before
    (a wait) are dropped, so a long solve is shortened; the .webm beside it is the real-time recording."""
    from PIL import Image, ImageChops

    keep, last = [], None
    for p in sorted(frames.glob("*.png")):
        im = Image.open(p).convert("RGB")
        if last is not None:
            box = ImageChops.difference(im, last).getbbox()
            if box is None or (box[2] - box[0]) * (box[3] - box[1]) < 400:
                continue
        keep.append(im)
        last = im
    if not keep:
        return
    per = max(250, min(900, int(max_s * 1000 / len(keep))))
    while len(keep) * per > max_s * 1000 and len(keep) > 2:      # still too long: thin evenly
        keep = keep[::2] + ([keep[-1]] if len(keep) % 2 == 0 else [])
    pal = [im.quantize(colors=128, method=Image.Quantize.MEDIANCUT) for im in keep]
    durations = [per] * (len(pal) - 1) + [2000]
    while sum(durations) > max_s * 1000 and durations[-1] > per:
        durations[-1] -= 100
    pal[0].save(dest, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    print(f"GIF: {dest} · {len(pal)} frames · {sum(durations) / 1000:.1f} s")


if __name__ == "__main__":
    sys.exit(main())
