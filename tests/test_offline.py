"""Nothing goes to the internet when astro-id is offline, and no photo is uploaded unless the caller asks. No test here
uses the network: opening a socket fails the test."""
import os
import socket
from types import SimpleNamespace

import numpy as np
import pytest

from astro_id import catalogs, cli, label, nova, site, solve
from astro_id import requirements as R
from astro_id.core import data
from astro_id.net import ENV, offline


@pytest.fixture(autouse=True)
def no_socket(monkeypatch):
    used = []

    def refuse(*a, **k):
        used.append(a)
        raise AssertionError("the network was used")

    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.delenv(ENV, raising=False)
    yield
    assert used == []       # also when the code under test swallowed the error


@pytest.fixture
def is_offline(monkeypatch):
    monkeypatch.setenv(ENV, "1")


@pytest.fixture
def uploads(monkeypatch):
    calls = []
    monkeypatch.setenv("ASTROMETRY_API_KEY", "k")
    monkeypatch.setattr(nova, "solve_with_astrometry_net", lambda *a, **k: calls.append(a) or [])
    return calls


def test_a_missing_catalogue_is_named(tmp_path, is_offline):
    with pytest.raises(data.CatalogMissing, match="NGC.csv"):
        catalogs.fetch(["https://invalid.example/NGC.csv"], tmp_path / "NGC.csv")
    assert list(tmp_path.iterdir()) == []


def test_no_upload_offline(is_offline, uploads):
    log = []
    assert nova.available() is False
    assert nova.fallback(np.zeros((4, 4)), 4, 4, log, None) == []
    assert uploads == [] and log == ["astrometry.net: skipped (offline)"]


def test_no_elevation_or_place_lookup_offline(is_offline, tmp_path):
    # 0.15.1 (B-P24): no elevation lookup exists; `astro-id site` saves with no socket opened (the fixture checks)
    assert not hasattr(site, "fetch_elevation")
    answers = iter(["10, 20", "", "x", "", "y"])
    assert site.run_site(tmp_path, ask=lambda q: next(answers), say=lambda m: None, open_browser=lambda s: None) == 0
    with pytest.raises(ValueError, match="offline"):
        site.geocode("some place")


def test_solve_image_uploads_only_when_asked(monkeypatch, uploads):
    gray = np.random.default_rng(1).normal(10, 1, (400, 600)).astype(np.float32)
    gray[20:380:40, 20:580:40] += 200
    monkeypatch.setattr(solve, "find_astap", lambda: (None, None))
    monkeypatch.setattr("astro_id.imageio.load_gray", lambda *a, **k: gray)
    exif = SimpleNamespace(width=600, height=400, focal_mm=20.0, focal35_mm=None)
    assert not solve.solve_image("x.jpg", exif).solved
    assert uploads == []
    solve.solve_image("x.jpg", exif, use_fallback=True)
    assert len(uploads) == 1
    monkeypatch.setenv(ENV, "1")
    solve.solve_image("x.jpg", exif, use_fallback=True)
    assert len(uploads) == 1


@pytest.mark.parametrize("before", [None, "0"])
def test_offline_flag_lasts_for_the_run_only(monkeypatch, before):
    if before is not None:
        monkeypatch.setenv(ENV, before)
    seen = []

    def run(args):
        seen.append((offline(), args.argv))
        raise RuntimeError("stop")

    monkeypatch.setattr(cli, "cmd_solve", run)
    with pytest.raises(RuntimeError):
        cli.main(["--offline", "solve", "a.jpg"])
    assert seen == [(True, ["--offline", "solve", "a.jpg"])]      # the keeper's worker gets the flag too
    assert os.environ.get(ENV) == before


@pytest.mark.parametrize("argv, skipped", [
    (["--offline", "check"], True), (["check", "--offline"], True), (["check"], False)])
def test_check_skips_the_internet_row(monkeypatch, capsys, argv, skipped):
    seen = []
    monkeypatch.setattr(R, "run_checks", lambda offline=False, facet_url=None: seen.append(offline) or [])
    cli.main(argv)
    assert seen == [skipped]


@pytest.mark.parametrize("argv", [["solve"], ["label"], ["session"]])
def test_the_upload_does_not_stand_in_for_astap_offline(monkeypatch, tmp_path, uploads, argv):
    photo = tmp_path / "a.jpg"
    photo.write_bytes(b"x")
    seen = []

    def gate(fallback_ok=False):
        seen.append(fallback_ok)
        raise R.RequirementError("no ASTAP")

    monkeypatch.setattr(R, "require_astap", gate)
    assert cli.main([*argv, str(photo)]) == 2
    assert cli.main(["--offline", *argv, str(photo)]) == 2
    assert seen == [True, False]


@pytest.mark.parametrize("error, hint", [
    (None, True), ("no plate solution", True), ("no plate solution (ASTAP not installed)", False),
    ("the photo is black", False)])
def test_label_gives_the_focus_hint_only_without_a_reason(monkeypatch, tmp_path, capsys, error, hint):
    (tmp_path / "a.jpg").write_bytes(b"x")
    monkeypatch.setattr(label, "process", lambda *a, **k: ({"solved": False, "error": error}, []))
    assert cli.main(["label", str(tmp_path / "a.jpg")]) == 1
    out = capsys.readouterr().out
    assert f"not solved: {error or 'no plate solution'}" in out
    assert ("check focus/exposure" in out) is hint
