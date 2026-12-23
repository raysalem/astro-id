"""The shared core (astro_id/core/): it stands alone, does nothing at import, never uses the network, and the old import
paths act on the real modules (docs/archive/plans/2026-12-21-shared-core.md)."""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import numpy as np
import pytest
from PIL import Image

import astro_id
from astro_id import core

PKG = Path(astro_id.__file__).parent
CORE = PKG / "core"
MODULES = sorted(p.stem for p in CORE.glob("*.py") if p.stem != "__init__")
THIRD_PARTY = {"numpy", "scipy", "astropy", "PIL", "skyfield"}
NETWORK = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "asyncio", "webbrowser", "socketserver"}


def _imports(path: Path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from ((0, a.name) for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield node.level, node.module or ""


@pytest.mark.parametrize("name", ["__init__", *MODULES])
def test_core_imports_only_itself_the_standard_library_and_five_packages(name):
    for level, mod in _imports(CORE / f"{name}.py"):
        top = mod.split(".")[0]
        assert level <= 1, f"core/{name}.py reaches out of the package: {'.' * level}{mod}"
        if level == 0:
            assert top != "astro_id", f"core/{name}.py names astro_id: use a relative import, so the folder can move"
            assert top in THIRD_PARTY or top in sys.stdlib_module_names, f"core/{name}.py imports {mod}"
            assert top not in NETWORK, f"core/{name}.py imports {mod}: the core never uses the network"


def _python(code: str, **env) -> str:
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "PYTHONPATH": str(PKG.parent), **env})
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_importing_the_core_does_nothing_else(tmp_path):
    """No app module, no app-only package, no warnings filter, no logging setup, no file or folder made."""
    out = json.loads(_python(f"""
import json, logging, sys, warnings
import astropy.wcs, astropy.io.fits, scipy.stats, scipy.ndimage, scipy.spatial, skyfield.api, PIL.Image
from PIL import Image
filters, handlers, level, pixels = list(warnings.filters), list(logging.root.handlers), logging.root.level, Image.MAX_IMAGE_PIXELS
from astro_id import core
import importlib
for m in {MODULES!r}: importlib.import_module("astro_id.core." + m)
for n in core.__all__: getattr(core, n)
print(json.dumps({{
    "app": sorted(m for m in sys.modules if m.startswith("astro_id.") and not m.startswith("astro_id.core")),
    "extra": sorted(m for m in ("requests", "rawpy", "timezonefinder", "mcp", "httpx") if m in sys.modules),
    "same": [filters == list(warnings.filters), handlers == logging.root.handlers and not logging.getLogger("astro_id").handlers,
             level == logging.root.level, pixels == Image.MAX_IMAGE_PIXELS]}}))
""", ASTRO_ID_DATA=str(tmp_path / "data")))
    assert out == {"app": [], "extra": [], "same": [True, True, True, True]}
    assert not (tmp_path / "data").exists()


def test_a_light_core_module_does_not_load_the_solver():
    """`astro-id --help` and the page server import the tag policy: that must not cost the astropy import."""
    out = _python("import sys; from astro_id.core import tagpolicy, view, labels; print('astropy' in sys.modules)")
    assert out.strip() == "False"


def test_a_missing_catalogue_is_an_error_not_a_download(tmp_path):
    out = _python("""
import socket
def no(*a, **k): raise AssertionError("network")
socket.socket.connect = no
from astro_id import core
from astro_id.core import data
print(len(core.missing_catalogs()))
for fn in (data.hipparcos, data.ephemeris, data.star_names, data.constellation_lines, data.deep_sky):
    try: fn()
    except core.CatalogMissing: print("missing")
""", ASTRO_ID_DATA=str(tmp_path))
    assert out.split() == ["6"] + ["missing"] * 5


def test_the_app_still_downloads_on_first_use(tmp_path, monkeypatch):
    """Importing any engine module of the app sets the fetcher; it asks the mirrors in turn."""
    import requests
    from astro_id import catalogs, data

    assert data._fetcher is catalogs.fetch
    asked = []

    class Answer:
        def raise_for_status(self):
            pass

        def iter_content(self, _n):
            return [b"abc"]

    def get(url, **_kw):
        asked.append(url)
        if len(asked) == 1:
            raise requests.ConnectionError("down")
        return Answer()
    monkeypatch.setattr(requests, "get", get)
    p = data._file(["https://a.example/x", "https://b.example/x"], tmp_path / "x.dat")
    assert p.read_bytes() == b"abc" and asked == ["https://a.example/x", "https://b.example/x"]
    assert not list(tmp_path.glob("*.part"))
    data._file("https://c.example/x", tmp_path / "x.dat")       # there already: not asked for again
    assert len(asked) == 2


READS_CATALOGUES = {"data", "identify", "solve"}
NO_CATALOGUE = {"requirements", "site", "stack", "quality"}   # find_astap, cache_dir, reduce_for: no star data


def test_every_app_module_that_reads_catalogues_sets_the_fetcher():
    for p in PKG.rglob("*.py"):
        if CORE in p.parents or p.stem in NO_CATALOGUE | {"catalogs", "nova"}:
            continue
        src = p.read_text(encoding="utf-8")
        used = {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom) and n.module == "core" for a in n.names}
        used |= {n.module.split(".")[1] for n in ast.walk(ast.parse(src))
                 if isinstance(n, ast.ImportFrom) and n.level and (n.module or "").startswith("core.")}
        if used & READS_CATALOGUES:
            assert "catalogs" in src, f"{p.name} uses core.{used & READS_CATALOGUES} without importing catalogs"


# ---------------------------------------------------------------- old import paths
FORWARDERS = {"stars": ["stars"], "labels": ["labels"], "confidence": ["confidence"], "tagpolicy": ["tagpolicy"],
              "data": ["data"], "identify": ["identify"], "annotations": ["annotations"], "solve": ["solve"],
              "glow": ["glow"], "overlay": ["overlay"], "export": ["render", "view"]}


@pytest.mark.parametrize("old", FORWARDERS)
def test_old_path_reads_and_patches_the_core_module(old):
    from importlib import import_module

    mod = import_module(f"astro_id.{old}")
    for target in FORWARDERS[old]:
        real = import_module(f"astro_id.core.{target}")
        names = [n for n, v in vars(real).items() if not n.startswith("__") and getattr(v, "__module__", None) == real.__name__]
        assert names
        for n in names:
            assert getattr(mod, n) is getattr(real, n)
            mp = pytest.MonkeyPatch()
            keep, stand_in = getattr(real, n), object()
            mp.setattr(mod, n, stand_in)
            assert getattr(real, n) is stand_in, f"patching astro_id.{old}.{n} did not reach the core"
            mp.undo()
            assert getattr(real, n) is keep and getattr(mod, n) is keep
            with mock.patch.object(mod, n, stand_in):
                assert getattr(real, n) is stand_in
            assert getattr(real, n) is keep
            mp.delattr(mod, n)
            assert not hasattr(real, n)
            mp.undo()
            assert getattr(real, n) is keep


def test_a_patch_through_the_old_path_changes_what_the_code_calls(monkeypatch):
    from astro_id import export, solve
    from astro_id.core.render import screen_layout
    from astro_id.core.solve import solve_with_astap

    monkeypatch.setattr(solve, "find_astap", lambda: (None, None))
    log: list[str] = []
    assert solve_with_astap(np.zeros((8, 8), np.float32), None, 8, 8, log) is None and log == ["astap: not found"]
    monkeypatch.setattr(export, "visible_items", lambda payload, s: [])     # a name two core modules hold
    payload = {"image": {"width": 100, "height": 50}, "groups": [], "items": [{"id": "a", "shape": "point", "x": 5, "y": 5}]}
    assert screen_layout(payload, None, 200)["shown"] == 0


def test_old_uploader_and_loader_names_still_patch(monkeypatch):
    from types import SimpleNamespace

    from astro_id import nova, solve

    calls = []
    monkeypatch.setenv("ASTROMETRY_API_KEY", "k")
    monkeypatch.setattr(solve, "solve_with_astrometry_net", lambda *a: calls.append("upload") or [])
    monkeypatch.setattr(solve, "NOVA", "http://invalid.example")
    assert nova.NOVA == "http://invalid.example"
    monkeypatch.setattr(solve, "find_astap", lambda: (None, None))
    rng = np.random.default_rng(1)
    gray = rng.normal(10, 1, (400, 600)).astype(np.float32)
    gray[20:380:40, 20:580:40] += 200
    monkeypatch.setattr("astro_id.imageio.load_gray", lambda *a, **k: calls.append("load") or gray)
    exif = SimpleNamespace(width=600, height=400, focal_mm=20.0, focal35_mm=None)
    assert not solve.solve_image("x.jpg", exif, use_fallback=True).solved
    assert calls == ["load", "upload"]


def test_app_code_does_not_use_the_old_paths():
    own = {"solve": {"solve_image"}, "glow": {"measure"}, "overlay": {"draw_overlay"}, "export": {"render"}}
    for p in PKG.rglob("*.py"):
        if CORE in p.parents:
            continue
        up = 1 if p.parent == PKG else 2
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.ImportFrom) and n.level == up:
                names = {a.name for a in n.names}
                if n.module is None:
                    assert not names & set(FORWARDERS), f"{p.name}: from {'.' * up} import {names & set(FORWARDERS)}"
                elif n.module in FORWARDERS:
                    assert names <= own.get(n.module, set()), f"{p.name}: {n.module} {names}"


# ---------------------------------------------------------------- public API
def test_every_core_module_is_reachable_from_the_package():
    """``from __future__ import annotations`` in core/__init__.py once hid the module core.annotations."""
    out = _python(f"from astro_id import core\nimport importlib\nfor m in {MODULES!r}:\n"
                  "    ns = {}; exec(f'from astro_id.core import {m} as x', ns); assert ns['x'] is importlib.import_module('astro_id.core.' + m), m")
    assert out == ""


def test_public_names_and_version():
    assert set(core.__all__) <= set(dir(core)) and all(getattr(core, n) is not None for n in core.__all__)
    assert [int(x) for x in core.__version__.split(".")]
    with pytest.raises(AttributeError):
        core.no_such_name


def test_pictures_the_api_takes():
    from astro_id.core import api

    for a in (np.zeros((400, 600), np.uint8), np.zeros((400, 600), np.float64), np.zeros((400, 600, 3), np.uint8),
              Image.new("RGB", (600, 400))):
        sol = core.plate_solve(a)
        assert not sol.solved and sol.error and (sol.width, sol.height) == (600, 400)
    with pytest.raises(ValueError, match="uint8"):
        core.plate_solve(np.zeros((40, 60, 3), np.uint16))
    with pytest.raises(ValueError, match="mode"):
        core.plate_solve(np.zeros((40, 60), np.uint8), mode="turbo")
    a = np.full((4, 6), 10.25)          # a float array keeps its fractions
    assert api._gray(api._picture(a), 1)[0, 0] == pytest.approx(10.25)


def test_pictures_too_small_for_the_star_search_are_unsolved():
    for shape in ((100, 100), (100, 400), (119, 500), (400, 100)):
        sol = core.plate_solve(np.zeros(shape, np.uint8))
        assert not sol.solved and "too small" in sol.error


def test_sixteen_bit_file_and_tiff_exif(tmp_path):
    from astro_id.core import api

    a = np.arange(0, 60000, 100, dtype=np.uint16).reshape(20, 30)
    Image.fromarray(a).save(tmp_path / "a.png")
    assert np.allclose(api._gray(api._picture(tmp_path / "a.png"), 1), a / 257)
    from PIL import TiffImagePlugin

    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[34665] = {37386: 20.0}
    Image.new("L", (30, 20)).save(tmp_path / "a.tif", tiffinfo=ifd)
    with Image.open(tmp_path / "a.tif") as im:
        assert api._focal(im)[0] == api._focal(tmp_path / "a.tif")[0] == 20.0


def test_an_empty_catalogue_file_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTRO_ID_DATA", str(tmp_path))
    (tmp_path / "NGC.csv").touch()
    assert "NGC.csv" in core.missing_catalogs()


def _needs_astap():
    from astro_id.core.solve import available_databases, find_astap

    exe, db = find_astap()
    if exe is None or "w08" not in available_databases(db) or core.missing_catalogs():
        pytest.skip("needs ASTAP with W08 and the catalogues")


def test_api_gives_the_same_answer_as_the_pipeline(tmp_path):
    """The five public steps on an example photo: the pipeline's objects and payload, exactly."""
    _needs_astap()
    from astro_id import pipeline
    from astro_id.config import parse_time_flag

    photo = PKG.parent / "examples" / "05-dawn-jupiter-mars.jpg"
    fr, _rows = pipeline.process(photo, None, None, None, None, False, False, quality=False)
    when = parse_time_flag(fr["true_time"], None)
    site = core.Site(32.6064, -116.3239, 1100.0, "Tierra del Sol")
    for image in (photo, str(photo)):
        sol = core.plate_solve(image, time=when)
        assert sol.solved and (sol.grade, sol.rms_px, sol.matched) == (fr["grade"], fr["rms_px"], fr["stars"])
    found = core.identify_objects(sol, when, site=site)
    assert [o.as_dict() for o in found.objects] == fr["objects"]
    payload = core.annotation_payload(sol, found, time=when, tolerance_min=15)
    want = dict(fr["annotations"])
    assert payload["items"] == want["items"] and payload["groups"] == want["groups"]
    im = core.draw_labels(photo, payload, width=1000)
    assert im.size[0] == 1000 and im.mode == "RGB"
    with pytest.raises(ValueError, match="timezone"):
        core.identify_objects(sol, when.replace(tzinfo=None))
