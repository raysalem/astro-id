"""Fixture ``realshape`` for the gate 3 specs j, k and n: a photo tree shaped like a real camera-card copy, built
only from the example frames in ``examples/`` (public-safe: generic names, the example site that ships in
``examples/astro-id.json``). See docs/TESTING.md, "Gate 3".

    python tests/live/standalone-gui/fixtures/realshape.py <dest>

Shape (under ``<dest>/Photos and Videos/2026/``):

    tds-like/                     12 loose JPG (2 with an .ARW twin), Thumbs.db; no astro-id.json
      astro/                      the solved night: 18 JPG+ARW pairs, astro-id.json (site, offset +2559d11h08m),
                                  sidecars for 15 of the 18 (3 "failed"), cloned from one real solve of 01-05
      astro-annotated/            what an older Export wrote: labeled copies and a report, never a night
      phone/                      7 phone JPGs with GPS EXIF
    blood moon/                   space in the name; 5 Moon frames
    sam and alex's wedding/ apostrophe; 3 non-sky JPGs (the solve must fail politely)
    big pine -palisades glacier/  space and a leading dash
    <a 120-character folder>/     a full path over 200 characters
    empty/, only-thumbs/

The real solve of the five sky frames is cached in ``<dest>/.cache/solved`` (one ASTAP run per cache).
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import sys
import threading
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
EX = REPO / "examples"
SIDE = ".astro-id.json"
SITE = json.loads((EX / "astro-id.json").read_text(encoding="utf-8"))["site"]
LONG = "a very long folder name for the night of the meteor shower with friends at the dark site far from town 2026"


def _hide(p: Path) -> None:
    """attrib +h +s, as Windows sets it on Thumbs.db."""
    if os.name == "nt":
        ctypes.windll.kernel32.SetFileAttributesW(str(p), 0x2 | 0x4)  # type: ignore[attr-defined]


def _thumbs(folder: Path) -> None:
    t = folder / "Thumbs.db"
    t.write_bytes(b"\xd0\xcf\x11\xe0" + b"\0" * 2048)
    _hide(t)


def _daytime(dest: Path, i: int) -> None:
    """A daytime snapshot as a camera writes it (0.4.0 skip): a bright gradient, EXIF time and a 1/250 s exposure."""
    from PIL import Image

    im = Image.linear_gradient("L").resize((1200, 800)).convert("RGB")
    ex = Image.Exif()
    ex[0x010F], ex[0x0110] = "TestCam", "Model 2"
    ex[0x8769] = {36867: f"2026:08:14 1{i}:20:00", 33434: 1 / 250, 34855: 100, 37386: 24.0, 33437: 8.0}
    im.point(lambda v: 120 + v // 2).save(dest, "JPEG", quality=85, exif=ex.tobytes())


def _phone(src: Path, dest: Path, i: int) -> None:
    from PIL import Image

    def dms(v: float):
        v = abs(v); d = int(v); m = int((v - d) * 60)
        return (float(d), float(m), round(((v - d) * 60 - m) * 60, 2))
    lat, lon = 32.614 + i * 0.0001, -116.333 - i * 0.0001
    ex = Image.Exif()
    ex[0x010F], ex[0x0110] = "TestPhone", "Model 1"
    ex[0x8769] = {36867: f"2026:11:07 20:5{i}:59"}
    ex[0x8825] = {1: "N", 2: dms(lat), 3: "W", 4: dms(lon), 5: b"\x00", 6: 1100.0}
    Image.open(src).resize((1200, 800)).save(dest, "JPEG", quality=85, exif=ex.tobytes())


def _solved_cache(cache: Path) -> dict[str, Path]:
    """The five example sky frames solved once by the real engine through the standalone server (its sidecars are
    the cache). Returns {example file name: sidecar}."""
    sky = sorted(EX.glob("0*.jpg"))
    have = {p.name: cache / (p.name + SIDE) for p in sky}
    if all(s.is_file() for s in have.values()):
        return have
    shutil.rmtree(cache, ignore_errors=True)
    cache.mkdir(parents=True)
    for p in sky:
        shutil.copy2(p, cache / p.name)
    shutil.copy2(EX / "astro-id.json", cache / "astro-id.json")
    state = cache.parent / "solve-state"
    os.environ.update(ASTRO_ID_LOCAL_DB=str(state / "local-library.sqlite"),
                      ASTRO_ID_LOCAL_LEDGER=str(state / "local-ledger.sqlite"), ASTRO_ID_LEDGER=str(state / "ledger.sqlite"))
    sys.path.insert(0, str(REPO))
    from astro_id.sources.serve_local import build_local

    secret = "fixture-secret-0123456789"
    server, url, app = build_local(type("A", (), {"port": 0, "folders": [str(cache)]})(), secret=secret)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def req(route: str, body: dict | None = None) -> dict:
        r = urllib.request.Request(url + route, data=None if body is None else json.dumps(body).encode(),
                                   headers={"Content-Type": "application/json", "Cookie": f"astro_id={secret}"})
        with urllib.request.urlopen(r, timeout=600) as f:
            return json.loads(f.read())
    try:
        d = req("api/pick/use", {"path": str(cache), "load": True})
        req("api/solve", {"paths": [p["path"] for p in d["photos"]], "offset": "+2559d11h08m", "tolerance_min": 15})
        t0 = time.time()
        while req("api/job?after=0")["running"]:
            if time.time() - t0 > 1200:
                raise SystemExit("the example solve did not finish in 20 minutes")
            time.sleep(1)
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); app.client.store.close()
    missing = [n for n, s in have.items() if not s.is_file()]
    if missing:
        raise SystemExit(f"the example solve left no sky labels for {missing}")
    return have


def build(dest: Path, cache: Path | None = None) -> Path:
    """Build (or rebuild) the tree; returns its root (``<dest>/Photos and Videos/2026``). ``cache``: where the one
    real solve is kept (default ``<dest>/.cache``), shared between areas of one gate run."""
    sky = sorted(EX.glob("0*.jpg"))
    moon = sorted((EX / "moon").glob("*.jpg"))
    assert len(sky) == 5 and len(moon) == 4, "examples/ is not as expected"
    solved = _solved_cache((cache or dest / ".cache") / "solved")
    root = dest / "Photos and Videos" / "2026"
    shutil.rmtree(dest / "Photos and Videos", ignore_errors=True)

    def put(src: Path, folder: Path, name: str) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, folder / name)
        return folder / name

    tds = root / "tds-like"
    loose = [7623, 7628, 7629, *range(7631, 7640)]
    for i, n in enumerate(loose):
        put(sky[i % 5], tds, f"DSC{n:05d}.JPG")
        if n in (7623, 7628):
            (tds / f"DSC{n:05d}.ARW").write_bytes(b"II*\0" + b"\0" * 512)   # a RAW twin (stub bytes)
    _thumbs(tds)
    night = tds / "astro"
    for i, n in enumerate(range(7610, 7628)):
        src = sky[i % 5]
        put(src, night, f"DSC{n:05d}.JPG")
        (night / f"DSC{n:05d}.ARW").write_bytes(b"II*\0" + b"\0" * 512)
        if i < 15:                                                          # 3 frames "failed": no sidecar
            shutil.copy2(solved[src.name], night / f"DSC{n:05d}.JPG{SIDE}")
    (night / "astro-id.json").write_text(json.dumps({"clock_offset": "+2559d11h08m", "time_tolerance_min": 15,
                                                      "timezone": "America/Los_Angeles", "site": SITE}, indent=1),
                                         encoding="utf-8")
    _thumbs(night)
    ann = tds / "astro-annotated"
    for i, n in enumerate(range(7610, 7622)):
        put(sky[i % 5], ann, f"DSC{n:05d}_astro.jpg")
        put(sky[i % 5], ann, f"DSC{n:05d}_jpg_astro.jpg")
    (ann / "astro-id-report.csv").write_text("file,solved\n", encoding="utf-8")
    _thumbs(ann)
    (tds / "phone").mkdir()
    for i in range(7):
        _phone(sky[i % 5], tds / "phone" / f"20261107_20{5 + i // 10}{i}59.jpg", i)
    for i, m in enumerate([*moon, moon[0]]):
        put(m, root / "blood moon", f"DSC{7700 + i:05d}.JPG")
    from PIL import Image
    wed = root / "sam and alex's wedding"
    wed.mkdir(parents=True)
    for i in range(3):                                                      # not a sky: flat colour frames
        Image.new("RGB", (900, 600), (200 - 40 * i, 150, 120)).save(wed / f"IMG_{4100 + i}.JPG", quality=80)
    put(sky[1], root / "big pine -palisades glacier", "DSC07801.JPG")
    for i in range(3):                                                      # daytime shots: skipped by exposure
        _daytime(root / "big pine -palisades glacier" / f"DSC0780{2 + i}.JPG", i)
    put(sky[2], root / LONG[:120], "DSC07901.JPG")
    (root / "empty").mkdir()
    (root / "only-thumbs").mkdir()
    _thumbs(root / "only-thumbs")
    return root


if __name__ == "__main__":
    print(build(Path(sys.argv[1]).resolve()))
