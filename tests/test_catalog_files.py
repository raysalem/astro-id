"""Catalogue downloads: only a whole, right file is kept, whatever the network answers, and a damaged one is replaced."""
from __future__ import annotations

import http.server
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from astro_id import catalogs, net
from astro_id.core import data

N = 60      # stars in the stand-in catalogue


def _hip(n=N) -> bytes:
    rows = [f"H|{i:12d}| |00 00 01.00|+10 00 00.0| {5 + i / 100:.2f}| | |{i * 6.0:.4f}|{i - 30.0:.4f}| | |1.0|2.0| "
            for i in range(1, n + 1)]
    return ("\n".join(rows) + "\n").encode()


GOOD = _hip()
HTML = b"<!DOCTYPE html><html><body>Sign in to the hotel network</body></html>" * 100


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    """An own data folder, small size limits, and fresh caches: the user's catalogues are never read or written."""
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setenv("ASTRO_ID_DATA", str(d))
    monkeypatch.delenv(net.ENV, raising=False)
    monkeypatch.setitem(data._MIN_BYTES, "hip_main.dat", len(GOOD) - 10)
    monkeypatch.setattr(data, "HIP_MIN_STARS", N - 5)
    data.hipparcos.cache_clear()
    yield d
    data.hipparcos.cache_clear()


@pytest.fixture
def server(monkeypatch):
    """A web server on this computer: ``pages[path]`` = (status, body, Content-Length or None). ``asked``: the paths."""
    pages, asked = {}, []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            status, body, length = pages.get(self.path, (404, b"gone", None))
            self.send_response(status)
            self.send_header("Content-Length", str(len(body) if length is None else length))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    monkeypatch.setattr(data, "HIP_URLS", [f"{base}/first", f"{base}/second"])
    yield pages, asked
    srv.shutdown()
    srv.server_close()


def _names(d):
    return sorted(p.name for p in d.iterdir())


BAD = {"html": (200, HTML, None), "cut": (200, GOOD[:-300], len(GOOD)), "short": (200, GOOD[:200], None),
       "empty": (200, b"", None), "404": (404, HTML, None), "500": (500, b"", None)}


@pytest.mark.parametrize("bad", BAD)
def test_a_bad_answer_is_never_kept_and_the_next_mirror_is_asked(folder, server, bad):
    pages, asked = server
    pages["/first"] = BAD[bad]
    pages["/second"] = (200, GOOD, None)
    assert len(data.hipparcos().hip) == N
    assert asked == ["/first", "/second"]
    assert (folder / "hip_main.dat").read_bytes() == GOOD and _names(folder) == ["hip_main.dat", "hipparcos.npz"]


@pytest.mark.parametrize("bad", BAD)
def test_when_no_mirror_has_it_nothing_is_left(folder, server, bad):
    pages, _ = server
    pages["/first"] = pages["/second"] = BAD[bad]
    with pytest.raises(RuntimeError, match="could not download hip_main.dat"):
        data.hipparcos()
    assert _names(folder) == []
    pages["/second"] = (200, GOOD, None)        # and the next try works
    assert len(data.hipparcos().hip) == N


def test_a_cut_answer_is_noticed_for_a_file_of_unknown_size(folder, server):
    pages, _ = server
    pages["/first"] = (200, b"x" * 50, 900)
    with pytest.raises(RuntimeError):
        catalogs.fetch(data.HIP_URLS[:1], folder / "other.dat")
    assert _names(folder) == []


@pytest.mark.parametrize("poison", [HTML * 3, GOOD[:300]], ids=["html", "cut"])
def test_a_damaged_cached_catalogue_is_downloaded_again(folder, server, poison):
    pages, asked = server
    pages["/first"] = (200, GOOD, None)
    (folder / "hip_main.dat").write_bytes(poison)
    assert len(data.hipparcos().hip) == N and asked == ["/first"]
    assert (folder / "hip_main.dat").read_bytes() == GOOD


def test_a_damaged_cached_catalogue_offline_says_so(folder, server, monkeypatch):
    (folder / "hip_main.dat").write_bytes(HTML * 3)
    monkeypatch.setenv(net.ENV, "1")
    with pytest.raises(data.CatalogMissing, match="offline"):
        data.hipparcos()
    monkeypatch.setattr(data, "_fetcher", None)
    with pytest.raises(data.CatalogMissing, match="damaged"):
        data.hipparcos()
    assert server[1] == [] and _names(folder) == ["hip_main.dat"]


@pytest.mark.parametrize("damage", ["cut", "tiny", "text", "empty"])
def test_a_damaged_star_table_is_built_again(folder, server, damage):
    (folder / "hip_main.dat").write_bytes(GOOD)
    data.hipparcos()
    npz = folder / "hipparcos.npz"
    whole = npz.read_bytes()
    if damage == "tiny":
        np.savez_compressed(npz, **{k: np.zeros(3) for k in ("hip", "ra", "dec", "vmag", "pmra", "pmdec")})
    else:
        npz.write_bytes({"cut": whole[:len(whole) // 2], "text": HTML, "empty": b""}[damage])
    data.hipparcos.cache_clear()
    assert len(data.hipparcos().hip) == N
    with np.load(npz) as z:
        assert len(z["hip"]) == N
    assert server[1] == [] and _names(folder) == ["hip_main.dat", "hipparcos.npz"]


def test_a_catalogue_with_too_few_stars_is_not_used(folder, server, monkeypatch):
    monkeypatch.setattr(data, "HIP_MIN_STARS", N + 1)
    (folder / "hip_main.dat").write_bytes(GOOD)
    with pytest.raises(data.CatalogMissing, match="60 stars"):
        data.hipparcos()
    assert _names(folder) == ["hip_main.dat"]


def test_parallel_first_runs_do_not_mix(folder, server):
    pages, asked = server
    pages["/first"] = (200, GOOD, None)
    build = data.hipparcos.__wrapped__
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda _: build(), range(16)))
    assert all(np.array_equal(c.hip, got[0].hip) and len(c.hip) == N for c in got)
    assert (folder / "hip_main.dat").read_bytes() == GOOD and _names(folder) == ["hip_main.dat", "hipparcos.npz"]


def test_a_whole_file_from_another_first_run_is_left_alone(folder, server, monkeypatch):
    """Windows refuses to replace an open file, and a reader may be at it: the other run's file is as good."""
    pages, _ = server
    pages["/first"] = (200, GOOD, None)
    dest, get = folder / "hip_main.dat", catalogs._get

    def slow(*a):
        get(*a)
        dest.write_bytes(GOOD + b"H|\n")        # the other run finishes first
    monkeypatch.setattr(catalogs, "_get", slow)
    assert catalogs.fetch(data.HIP_URLS, dest) == dest
    assert dest.read_bytes() == GOOD + b"H|\n" and _names(folder) == ["hip_main.dat"]


def test_every_downloaded_file_has_a_check():
    names = {"hip_main.dat", data.EPHEMERIS, "IAU-CSN.txt", "constellationship.fab", *data.OPENNGC_URLS}
    assert set(data._MIN_BYTES) == set(data._HEAD) == names


@pytest.mark.parametrize("name", ["de421.bsp", "IAU-CSN.txt", "constellationship.fab", "NGC.csv", "addendum.csv"])
def test_a_web_page_is_no_catalogue(tmp_path, name, monkeypatch):
    p = tmp_path / name
    p.write_bytes(HTML)
    monkeypatch.setitem(data._MIN_BYTES, name, 10)      # long enough, wrong kind
    with pytest.raises(ValueError, match="not the expected kind"):
        data.check_file(p)
