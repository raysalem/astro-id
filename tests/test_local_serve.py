"""`astro-id serve --source local`: the standalone server over LocalSource (no Facet), its local routes (folder
lister, albums, recent loads) and the security model (secret URL, loopback Host, JSON writes, no foreign Origin,
roots granted only by the command line or an explicit "use this folder" / load action). Tiny generated images in
tmp folders only."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, cast

import pytest
from PIL import Image

from astro_id.sources.local import LocalSource
from astro_id.sources.localstore import sidecar_path
from astro_id.sources.serve_local import build_local
from conftest import read_cfg

SECRET = "l0cal-s3cret"
FACET_ENV = ("FACET_URL", "FACET_TOKEN", "FACET_EDITION_PASSWORD", "FACET_USERNAME", "FACET_PASSWORD",
             "FACET_ADDON_ID", "FACET_LAUNCH_SECRET", "FACET_PORT")


def _img(p: Path) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 48), (20, 20, 40)).save(p)
    return p


@pytest.fixture()
def tree(tmp_path, monkeypatch):
    """``lib`` (granted on the command line: a.jpg, sub/b.jpg, a hidden folder), ``other`` (not granted: c.jpg) and
    the state files in tmp; no Facet variable set."""
    for k in FACET_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ASTRO_ID_LOCAL_DB", str(tmp_path / "state" / "local-library.sqlite"))
    monkeypatch.setenv("ASTRO_ID_LOCAL_LEDGER", str(tmp_path / "state" / "local-ledger.sqlite"))
    lib, other = tmp_path / "lib", tmp_path / "other"
    a, b = _img(lib / "a.jpg"), _img(lib / "sub" / "b.jpg")
    (lib / ".hidden").mkdir()
    c = _img(other / "c.jpg")
    (other / "notes.txt").write_text("not a photo", encoding="utf-8")
    return lib, other, a, b, c


def _start(folders):
    args = type("A", (), {"port": 0, "folders": [str(f) for f in folders]})()
    server, url, app = build_local(args, secret=SECRET)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, url, app


@pytest.fixture()
def srv(tree):
    lib = tree[0]
    server, url, app = _start([lib])
    yield url, app, tree
    server.shutdown()
    server.server_close()
    app.ctx.close()
    app.ledger.close()
    src(app).store.close()


def src(app) -> LocalSource:
    return cast(LocalSource, app.client)


COOKIE = {"Cookie": f"astro_id={SECRET}"}   # what the browser holds after the first typed visit


def _req(url, body=None, headers=None, raw=False):
    data = None if body is None else json.dumps(body).encode()
    h = {"Content-Type": "application/json"} if body is not None else {}
    h.update(COOKIE)
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h)) as r:
        ct = r.headers.get("Content-Type")
        out = r.read()
    return out if raw else (json.loads(out) if "json" in ct else out.decode())


def _err(url, body=None, headers=None) -> tuple[int, Any]:
    with pytest.raises(urllib.error.HTTPError) as ei:
        _req(url, body, headers)
    raw = ei.value.read()
    try:
        return ei.value.code, json.loads(raw)
    except ValueError:
        return ei.value.code, raw.decode()


def key(p: Path) -> str:
    return p.resolve().as_posix()


# -------------------------------------------------------------- start-up ---

def test_state_exposes_the_source_with_no_facet(srv):
    url, app, (lib, *_rest) = srv
    st = _req(url + "api/state")
    assert st["source"]["kind"] == "local" and st["source"]["name"] == "Local folders"
    assert st["source"]["features"]["standalone"] is True and st["source"]["features"]["albums"] is True
    assert st["source"]["roots"] == [key(lib)]
    assert st["facet"] == "" and st["can_write"] is True and st["annotations"] == "api"
    assert not any("Facet" in w for w in st["warnings"])
    assert app.source is app.client and app.grants
    assert "Astro session" in _req(url)


def test_rows_have_no_page_link_and_folder_site(srv):
    url, _app, (lib, _o, a, b, _c) = srv
    (lib / "astro-id.json").write_text(json.dumps({"site": {"lat": 32.5, "lon": -116.25}}), encoding="utf-8")
    d = _req(url + "api/photos", {"path_prefix": str(lib)})
    rows = {r["filename"]: r for r in d["photos"]}
    assert set(rows) == {"a.jpg"}                                       # sub/b.jpg: subfolders are not loaded
    assert all(r["facet_link"] is None for r in rows.values())
    assert rows["a.jpg"]["gps_source"] == "folder-config" and rows["a.jpg"]["gps"] == [32.5, -116.25]
    assert _req(url + f"api/thumb?path={key(a)}&size=32", raw=True)[:2] == b"\xff\xd8"
    rb = _req(url + "api/photos", {"path_prefix": str(lib / "sub")})["photos"][0]
    assert rb["filename"] == "b.jpg" and rb["gps_source"] == "none"     # the parent's file never applies


# -------------------------------------------------------------- security ---

def test_cookie_host_origin_and_json_are_required(srv):
    url, _app, _tree = srv
    assert url.endswith("/") and SECRET not in url            # Ray 2026-12-05: the address is just the port
    assert _err(url + "api/state", headers={"Cookie": ""})[0] == 403
    assert _err(url + "api/state", headers={"Cookie": "astro_id=wrong"})[0] == 403
    assert _err(url + "api/state", headers={"Host": "evil.example"})[0] == 403
    assert _err(url + "api/pick", {}, headers={"Host": "evil.example:80"})[0] == 403
    for route in ("api/pick", "api/pick/use", "api/recent/load", "api/photos"):
        assert _err(url + route, {}, headers={"Origin": "http://evil.example"})[0] == 403, route
    req = urllib.request.Request(url + "api/pick/use", data=b'{"path": "x"}',
                                 headers={"Content-Type": "text/plain", **COOKIE})
    with pytest.raises(urllib.error.HTTPError) as ei:
        urllib.request.urlopen(req)
    assert ei.value.code == 415
    port = urllib.parse.urlparse(url).port
    for host in ("127.0.0.1", "localhost"):                     # the page itself, by either loopback name
        assert _req(url + "api/pick", {}, headers={"Origin": f"http://{host}:{port}"})["path"] is None
    # another app on this computer (another localhost port) is the same *site* for the cookie: refused by port
    assert _err(url + "api/pick", {}, headers={"Origin": f"http://localhost:{port + 1}"})[0] == 403
    assert _err(url + "api/pick", {}, headers={"Origin": "http://localhost"})[0] == 403


def test_listing_and_path_prefix_never_grant(srv):
    url, app, (lib, other, _a, _b, c) = srv
    code, body = _err(url + "api/photos", {"path_prefix": str(other)})
    assert code == 403 and body["status"] == 403
    p = _req(url + "api/pick", {"path": str(other)})
    assert p["path"] == key(other) and p["dirs"] == [] and p["images"] == 1 and p["granted"] is False
    assert "c.jpg" not in json.dumps(p) and "notes.txt" not in json.dumps(p)       # names of folders only
    assert src(app).root_keys() == [key(lib)]
    assert _err(url + "api/photos", {"path_prefix": str(other)})[0] == 403        # still not granted
    assert _err(url + f"api/thumb?path={key(c)}")[0] == 404
    assert _err(url + "api/photos", {"path_prefix": str(lib / ".." / "other")})[0] == 403
    assert _err(url + "api/local/albums", {"action": "create", "name": "x", "paths": [str(c)]})[0] == 403
    assert src(app).root_keys() == [key(lib)]


def test_pick_lists_folders_only(srv):
    url, _app, (lib, *_r) = srv
    top = _req(url + "api/pick", {})
    assert top["path"] is None and top["dirs"] and all({"name", "path"} <= set(d) for d in top["dirs"])
    p = _req(url + "api/pick", {"path": str(lib)})
    assert [d["name"] for d in p["dirs"]] == ["sub"] and p["images"] == 1 and p["granted"] is True
    assert p["parent"] == key(lib.parent)
    assert _err(url + "api/pick", {"path": str(lib / "a.jpg")})[0] == 400
    assert _err(url + "api/pick", {"path": str(lib / "missing")})[0] == 400


def test_use_this_folder_grants_and_loads(srv):
    url, app, (lib, other, _a, _b, c) = srv
    assert _err(url + "api/pick/use", {"path": str(other / "notes.txt")})[0] == 400
    assert _err(url + "api/pick/use", {"path": str(other / "gone")})[0] == 404
    u = _req(url + "api/pick/use", {"path": str(other)})
    assert u["root"] == key(other) and set(u["roots"]) == {key(lib), key(other)} and "photos" not in u
    d = _req(url + "api/photos", {"path_prefix": str(other)})
    assert [r["path"] for r in d["photos"]] == [key(c)]
    u2 = _req(url + "api/pick/use", {"path": str(lib / "sub"), "load": True})
    assert [r["filename"] for r in u2["photos"]] == ["b.jpg"] and u2["loaded"]["label"] == "sub"
    assert src(app).root_keys().count(key(lib)) == 1        # a folder inside a granted one adds nothing


def test_19_a_relative_typed_path_asks_for_the_full_path(srv, monkeypatch):
    """#19 (R2-14 rest): a relative path was looked up in the folder astro-id runs from and that path was printed."""
    url, app, (lib, *_r) = srv
    monkeypatch.chdir(lib.parent)                        # a folder of that name exists where the program runs
    roots = list(src(app).root_keys())
    for typed in (lib.name, "./" + lib.name, lib.name + "/sub"):
        code, doc = _err(url + "api/pick/use", {"path": typed, "load": True})
        assert code == 400, typed
        assert "full path" in json.dumps(doc) and "/ on Linux" in json.dumps(doc), doc
        assert key(lib.parent) not in json.dumps(doc)     # the program's own folder is never shown
    assert src(app).root_keys() == roots                  # nothing granted
    assert _req(url + "api/pick/use", {"path": str(lib), "load": True})["loaded"]["label"] == lib.name


def test_local_routes_are_404_for_a_facet_source(tmp_path):
    from astro_id.facet import serve as SV
    from astro_id.facet.client import FacetClient
    from astro_id.facet.ledger import Ledger
    from fake_facet import FakeFacet  # pyright: ignore[reportMissingImports]
    from test_facet_sidecar import photos  # pyright: ignore[reportMissingImports]

    with FakeFacet(photos()) as fake, Ledger(tmp_path / "l.sqlite") as led:
        server, url, app = SV.build(type("A", (), {"port": 0})(), client=FacetClient(fake.url, edition_password="pw"),
                                    ledger=led, secret=SECRET)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            assert not app.grants
            st = _req(url + "api/state")
            assert st["source"]["kind"] == "facet" and st["source"]["name"] == "Facet" and "roots" not in st["source"]
            for route, body in (("api/pick", {}), ("api/pick/use", {"path": str(tmp_path)}),
                                ("api/local/albums", {}), ("api/recent/load", {"id": 1})):
                assert _err(url + route, body)[0] == 404, route
            assert _err(url + "api/recent")[0] == 404
            row = _req(url + "api/photos", {"path_prefix": "//nas/Photos/night"})["photos"][0]
            assert row["facet_link"].startswith(fake.url) and row["gps_source"] == "facet-exif"
        finally:
            server.shutdown()
            server.server_close()


# ------------------------------------------------------- recents, albums ---

def test_recent_loads_and_load_again_after_restart(tree):
    lib, other, _a, _b, c = tree
    server, url, app = _start([lib])
    try:
        _req(url + "api/pick/use", {"path": str(other)})
        _req(url + "api/photos", {"path_prefix": str(lib), "loaded": {"key": "k", "label": "Night one"}})
        _req(url + "api/photos", {"path_prefix": str(other)})
        _req(url + "api/photos", {})                          # "everything granted" is not a recent load
        rec = _req(url + "api/recent")["recent"]
        assert [(r["label"], r["kind"], r["count"]) for r in rec] == [("other", "folder", 1), ("Night one", "folder", 1)]
        assert rec[0]["scope"] == {"path_prefix": key(other)}
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()
    server, url, app = _start([])                             # restart: nothing granted
    try:
        rec = _req(url + "api/recent")["recent"]
        assert len(rec) == 2 and src(app).root_keys() == []
        assert _err(url + "api/photos", {"path_prefix": str(other)})[0] == 403
        d = _req(url + "api/recent/load", {"id": rec[0]["id"]})     # the user's click re-grants that folder only
        assert [r["path"] for r in d["photos"]] == [key(c)] and d["loaded"]["label"] == "other"
        assert src(app).root_keys() == [key(other)]
        assert _req(url + "api/state")["loaded"]["count"] == 1
        assert _err(url + "api/recent/load", {"id": 999})[0] == 400
        assert _err(url + "api/recent/load", {"id": "x"})[0] == 400
        assert _req(url + "api/recent")["recent"][0]["id"] != rec[0]["id"]      # moved to the top again
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()


def test_local_albums_crud_setup_and_load(tree):
    lib, other, a, b, c = tree
    server, url, app = _start([lib, other])
    try:
        cr = _req(url + "api/local/albums", {"action": "create", "name": "M42 night", "paths": [str(lib / "sub")]})
        aid = cr["id"]
        assert [x["name"] for x in cr["albums"]] == ["M42 night"]
        assert _err(url + "api/local/albums", {"action": "create", "name": "m42 NIGHT"})[0] == 409
        assert _err(url + "api/local/albums", {"action": "create", "name": "  "})[0] == 400
        assert _req(url + "api/local/albums", {"action": "add", "id": aid, "paths": [str(c)]})["added"] == 1
        assert _req(url + "api/albums")["albums"] == [{"id": aid, "name": "M42 night", "count": 2}]
        assert _req(url + "api/count", {"album_id": aid})["count"] == 2
        d = _req(url + "api/photos", {"album_id": aid})
        assert sorted(r["filename"] for r in d["photos"]) == ["b.jpg", "c.jpg"] and d["album_config"] is None
        # album setup: api/save-config with album_id goes to the local store, read back by setup and the listing
        _req(url + "api/save-config", {"paths": [key(b)], "album_id": aid, "offset": "+1h", "min_confidence": 70})
        su = _req(url + "api/local/albums", {"action": "setup", "id": aid})["setup"]
        assert su["clock_offset"] == "+1h00m" and su["min_confidence"] == 70
        assert app.ledger.get_meta(app.ctx.library, f"album_setup:{aid}") is None
        assert _req(url + "api/photos", {"album_id": aid})["album_config"]["min_confidence"] == 70
        r = _req(url + "api/local/albums", {"action": "rename", "id": aid, "name": "Orion"})
        assert r["albums"][0]["name"] == "Orion"
        assert _req(url + "api/local/albums", {"action": "remove", "id": aid, "paths": [str(c)]})["removed"] == 1
        assert _err(url + "api/local/albums", {"action": "rename", "id": 999, "name": "x"})[0] == 404
        assert _err(url + "api/local/albums", {"action": "add", "id": "x", "paths": [str(c)]})[0] == 400
        assert _err(url + "api/local/albums", {"action": "nope", "id": aid})[0] == 400
        _req(url + "api/local/albums", {"action": "add", "id": aid, "paths": [str(c)]})
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()
    server, url, app = _start([lib])                         # restart: only lib granted
    try:
        d = _req(url + "api/photos", {"album_id": aid})       # a listing skips the item outside, grants nothing
        assert [r["filename"] for r in d["photos"]] == ["b.jpg"] and src(app).root_keys() == [key(lib)]
        ld = _req(url + "api/local/albums", {"action": "load", "id": aid})     # the user's load re-grants its items
        assert sorted(r["filename"] for r in ld["photos"]) == ["b.jpg", "c.jpg"]
        assert ld["loaded"]["album"] == {"id": aid, "name": "Orion"} and key(c) in src(app).root_keys()
        assert _req(url + "api/recent")["recent"][0]["scope"] == {"album_id": aid}
        assert _req(url + "api/local/albums", {"action": "delete", "id": aid})["albums"] == []
        assert _err(url + "api/local/albums", {"action": "delete", "id": aid})[0] == 404
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()


def test_album_load_skips_items_that_are_gone(tree):
    lib, other, _a, _b, c = tree
    server, url, app = _start([lib, other])
    try:
        aid = _req(url + "api/local/albums", {"action": "create", "name": "x", "paths": [str(c), str(lib / "sub")]})["id"]
        c.unlink()
        ld = _req(url + "api/local/albums", {"action": "load", "id": aid})
        assert [r["filename"] for r in ld["photos"]] == ["b.jpg"] and "no longer exist" in ld["note"]
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()


def test_solve_then_save_writes_sidecars(srv, monkeypatch):
    from astro_id import session

    url, _app, (lib, _o, a, b, _c) = srv
    # one folder at a time (owner 2026-12-05): the photos of the held folder (a write naming another folder's photos
    # is refused, R2-01)
    paths = [r["path"] for r in _req(url + "api/photos", {"path_prefix": str(lib)})["photos"]]
    ann = {"version": 1, "source": "astro-id", "image": {"width": 64, "height": 48},
           "items": [{"id": "orion", "label": "Orion", "group": "constellation", "score": 90, "shape": "point",
                      "x": 1, "y": 2}]}

    def fake_run(ps, opts, emit):
        done = {"event": "done", "solved": len(ps), "elapsed_s": 0.1, "time": {},
                "cull": {"reference": {}, "rule": {}, "frames": {p: {"decision": "keep", "reasons": []} for p in ps}}}
        emit(done)
        return {**done, "results": {p: {"solved": True, "objects": [{"tag": "orion", "confidence": 90, "level": 1}],
                                         "annotations": ann} for p in ps}}
    monkeypatch.setattr(session, "run_session", fake_run)
    _req(url + "api/solve", {"paths": paths})
    for _ in range(100):
        if not _req(url + "api/job?after=0")["running"]:
            break
        threading.Event().wait(0.05)
    s = _req(url + "api/save", {})
    assert s["errors"] == 0 and s["photos"] == len(paths)
    doc = json.loads(sidecar_path(a).read_text(encoding="utf-8"))
    assert "orion" in doc["tags"] and doc["annotations"]
    got = _req(url + f"api/annotations?path={key(a)}")
    assert got["payload"]["version"] == 1 and got["items"] == 1


# ------------------------------------------------------------- CLI entry ---

def test_cli_serve_bad_folder_and_facet_with_folders(tmp_path, monkeypatch):
    from astro_id import cli

    for k in FACET_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ASTRO_ID_LOCAL_DB", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("ASTRO_ID_LOCAL_LEDGER", str(tmp_path / "ledger.sqlite"))
    assert cli.main(["serve", "--no-browser", str(tmp_path / "missing")]) == 2
    assert cli.main(["serve", "--source", "facet", "--no-browser", str(tmp_path)]) == 2


def test_serve_source_local_starts_without_facet(tree, tmp_path):
    """Smoke: the real command in a child process, Facet variables removed, answers api/state."""
    lib = tree[0]
    env = {k: v for k, v in os.environ.items() if k not in FACET_ENV}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    proc = subprocess.Popen([sys.executable, "-c", "import sys; from astro_id.cli import main; sys.exit(main())",
                             "serve", "--source", "local", "--no-browser", str(lib)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True)
    try:
        line = proc.stdout.readline() if proc.stdout else ""
        assert line.startswith("astro-id session UI: http://127.0.0.1:"), line
        url = line.split(": ", 1)[1].strip()
        assert url.endswith("/") and url.count("/") == 3                   # the bare port (Ray 2026-12-05)
        kept = (Path(os.environ["ASTRO_ID_LOCAL_LEDGER"]).parent / "panel-secret").read_text(encoding="utf-8").strip()
        st = _req(url + "api/state", headers={"Cookie": f"astro_id={kept}"})
        assert st["source"]["kind"] == "local" and st["source"]["roots"] == [key(lib)]
    finally:
        proc.terminate()
        proc.wait(timeout=20)
        for s in (proc.stdout, proc.stderr):
            if s:
                s.close()


# ---------------------------------------------- GUI-check fixes (subtask 5, attempt 2) ---

def test_pick_roots_are_folders_never_photo_files(tree):
    lib, other, a, _b, c = tree
    server, url, app = _start([lib, c])                      # a single photo given on the command line
    try:
        assert key(c) in src(app).root_keys()                # granted as a file root ...
        top = _req(url + "api/pick", {})
        assert top["roots"] == [key(lib)]                    # ... but never listed by the folder picker
        assert not any(r.lower().endswith((".jpg", ".png")) for r in top["roots"])
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()


def test_an_empty_load_is_not_a_recent_entry(tree, tmp_path):
    lib, *_ = tree
    empty = tmp_path / "empty"
    empty.mkdir()
    server, url, app = _start([lib, empty])
    try:
        assert _req(url + "api/photos", {"path_prefix": str(empty)})["photos"] == []
        assert _req(url + "api/recent")["recent"] == []
        _req(url + "api/photos", {"path_prefix": str(lib)})
        assert [r["count"] for r in _req(url + "api/recent")["recent"]] == [1]
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()


def test_first_command_line_folder_is_the_start_folder(tree):
    lib, other, *_ = tree
    server, url, app = _start([lib, other])
    try:
        st = _req(url + "api/state")["source"]
        assert st["start"] == key(lib) and set(st["roots"]) == {key(lib), key(other)}
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()
    server, url, app = _start([])
    try:
        assert "start" not in _req(url + "api/state")["source"]
    finally:
        server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()


def test_favicon_is_answered_without_a_404(srv):
    url, _app, _t = srv
    root = url.split("/", 3)[0] + "//" + url.split("/", 3)[2]
    with urllib.request.urlopen(root + "/favicon.ico") as r:
        assert r.status == 204 and r.read() == b""
    assert _err(root + "/other")[0] == 404                   # anything else outside the secret path stays 404


def test_a_damaged_sidecar_is_flagged_on_the_row_and_described_in_plain_words(srv):
    url, _app, (lib, _o, a, b, _c) = srv
    sidecar_path(a).write_text("{ not json", encoding="utf-8")
    rows = {r["filename"]: r for r in _req(url + "api/photos", {"path_prefix": str(lib)})["photos"]}
    assert "damaged" in rows["a.jpg"]["sidecar_problem"] and "Error" not in rows["a.jpg"]["sidecar_problem"]
    rb = _req(url + "api/photos", {"path_prefix": str(lib / "sub")})["photos"][0]
    assert "sidecar_problem" not in rb                      # only a photo with a problem carries the key
    from astro_id.sources.base import FacetError
    with pytest.raises(FacetError) as e:
        src(_app).batch_add_tag("t", [key(a)])
    assert e.value.status == 409 and a.name in str(e.value) and "Error" not in str(e.value)


def test_native_folder_window_loads_choice_and_cancel_grants_nothing(srv, monkeypatch):
    from astro_id.sources import native_pick

    url, _app, (lib, other, _a, _b, c) = srv
    monkeypatch.setattr(native_pick, "choose_folder", lambda *_a, **_k: None)
    assert _req(url + "api/pick/native", {}) == {"cancelled": True}
    assert key(other) not in _req(url + "api/pick", {})["roots"]
    seen = {}

    def chosen(title, start=None):
        seen["start"] = start
        return str(other)

    monkeypatch.setattr(native_pick, "choose_folder", chosen)
    d = _req(url + "api/pick/native", {"start": str(lib)})
    assert seen["start"] == str(lib) and [r["path"] for r in d["photos"]] == [key(c)]
    assert key(other) in d["roots"]


def test_native_folder_window_failure_is_a_plain_400(srv, monkeypatch):
    from astro_id.sources import native_pick

    def broken(*_a, **_k):
        raise RuntimeError("the folder window could not open (no display)")

    monkeypatch.setattr(native_pick, "choose_folder", broken)
    code, body = _err(srv[0] + "api/pick/native", {})
    assert code == 400 and "type a folder path" in str(body)


class _NoFollow(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a, **_k):
        return None


def _open(url: str, headers: dict, method: str = "GET"):
    """(status, headers, body) without following redirects or sending the cookie."""
    try:
        r = urllib.request.build_opener(_NoFollow).open(urllib.request.Request(url, headers=headers, method=method),
                                                         timeout=10)
        return r.status, r.headers, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode("utf-8", "replace")


TYPED = {"Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}


@pytest.mark.parametrize("site", ["none", "same-site"])     # typed or refreshed; a link on a localhost page (dev hub)
def test_address_decision_2026_12_05_bare_port_typed_gets_the_page_and_an_httponly_strict_cookie(srv, site):
    code, h, body = _open(srv[0], dict(TYPED, **{"Sec-Fetch-Site": site}))
    assert code == 200 and "Astro session" in body
    c = h.get("Set-Cookie") or ""
    assert c.startswith(f"astro_id={SECRET};") and "HttpOnly" in c and "SameSite=Strict" in c and "Path=/" in c


@pytest.mark.parametrize("headers", [
    {},                                                                    # a script or tool without browser headers
    dict(TYPED, **{"Sec-Fetch-Site": "cross-site"}),                       # another site's link
    dict(TYPED, **{"Sec-Fetch-Dest": "iframe"}),                           # framed by a page
    dict(TYPED, **{"Sec-Fetch-Site": "same-site", "Sec-Fetch-Dest": "iframe"}),
    {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors", "Sec-Fetch-Dest": "empty"},   # fetch()
    {"Sec-Fetch-Site": "same-site", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty"},
])
def test_bare_port_never_gives_the_cookie_to_anything_else(srv, headers):
    code, h, body = _open(srv[0], headers)
    assert code == 403 and not h.get("Set-Cookie") and SECRET not in body
    code, h, body = _open(srv[0] + "api/state", headers)
    assert code == 403 and SECRET not in body


def test_bare_port_keeps_the_host_check_first(srv):
    code, h, _b = _open(srv[0], dict(TYPED, Host="evil.example:5005"))
    assert code == 403 and not h.get("Set-Cookie")                       # DNS rebinding: refused before the cookie


def test_d02_an_old_secret_address_or_a_stray_path_lands_on_the_page_never_a_bare_not_found(srv):
    url = srv[0]
    code, h, _b = _open(url + f"{SECRET}/", TYPED)                       # the address older versions printed
    assert code == 302 and h.get("Location") == "/" and (h.get("Set-Cookie") or "").startswith(f"astro_id={SECRET};")
    code, h, _b = _open(url + "old/tab/address", dict(TYPED, Cookie=f"astro_id={SECRET}"))
    assert code == 302 and h.get("Location") == "/"
    code, _h, body = _open(url + "old/tab/address", {"Sec-Fetch-Mode": "navigate"})   # no cookie yet: words, not 404
    assert code == 403 and "address bar" in body and "not found" not in body


def test_d02_refresh_after_a_restart_still_opens_the_same_secret_is_kept(tree, tmp_path):
    from astro_id.facet.serve import panel_secret

    folder = tmp_path / "state2"
    one = panel_secret(folder)
    assert panel_secret(folder) == one and (folder / "panel-secret").is_file()
    assert len(one) >= 20


def test_state_carries_astro_id_build_for_the_header_badge(srv):
    import astro_id
    from astro_id.facet.serve import build_info

    b = _req(srv[0] + "api/state")["build"]
    assert b["version"] == astro_id.__version__ and set(b) == {"version", "date", "branch", "commit"}
    assert build_info(Path("/no/such/checkout/astro_id")) == {"version": astro_id.__version__, "date": astro_id.__release__,
                                                              "branch": None, "commit": None}


def test_badge_decision_2026_12_05_version_matches_pyproject():
    import tomllib

    import astro_id

    root = Path(__file__).resolve().parent.parent
    with open(root / "pyproject.toml", "rb") as f:
        assert tomllib.load(f)["project"]["version"] == astro_id.__version__
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", astro_id.__release__)


# ------------------------------------------------- location and time setup (2026-11-20) ---
def test_save_location_keeps_a_named_site_and_an_albums_own_site(srv):
    url, app, (lib, _o, a, _b, _c) = srv
    folder = key(a).rsplit("/", 1)[0]
    assert _req(url + "api/local/sites")["sites"] == []
    _req(url + "api/photos", {"path_prefix": str(lib)})
    pre = _req(url + "api/location", {"scope": {"folder": folder}, "text": "32.6, -116.3, 1100"})
    assert pre["changed"] == 1 and not pre["confirmed"] and _req(url + "api/local/sites")["sites"] == []   # preview
    _req(url + "api/location", {"scope": {"folder": folder}, "text": "32.6, -116.3, 1100", "confirm": True,
                                "name": "Dark site"})
    assert _req(url + "api/local/sites")["sites"] == [{"name": "Dark site", "lat": 32.6, "lon": -116.3, "elev_m": 1100.0}]
    assert read_cfg(lib / "astro-id.json")["site"]["lat"] == 32.6
    aid = _req(url + "api/local/albums", {"action": "create", "name": "Night", "paths": [str(lib)]})["id"]
    _req(url + "api/local/albums", {"action": "load", "id": aid})
    _req(url + "api/location", {"scope": {"album_id": aid}, "text": "1.5, 2.5, 10", "confirm": True, "name": "Spot",
                                "overwrite": True})
    setup = _req(url + "api/local/albums", {"action": "setup", "id": aid})["setup"]
    assert setup["site"] == {"name": "Spot", "lat": 1.5, "lon": 2.5, "elev_m": 10.0}
    assert [s["name"] for s in _req(url + "api/local/sites")["sites"]] == ["Spot", "Dark site"]
    assert [s["name"] for s in _req(url + "api/local/sites", {"action": "remove", "name": "spot"})["sites"]] == ["Dark site"]
    assert _err(url + "api/local/sites", {"action": "add", "name": "x"})[0] == 400


def test_remove_site_drops_only_the_folders_site_and_keeps_the_rest(srv):
    """#21: a folder's saved site can be removed, not only replaced: ``api/location {scope: folder, remove: true}``
    drops its ``site`` from its astro-id.toml; the other settings, the saved locations list and the photos stay."""
    url, _app, (lib, _o, a, _b, _c) = srv
    folder = key(a).rsplit("/", 1)[0]
    _req(url + "api/photos", {"path_prefix": str(lib)})
    _req(url + "api/location", {"scope": {"folder": folder}, "text": "32.6, -116.3, 1100", "confirm": True, "name": "Dark"})
    _req(url + "api/save-config", {"paths": [key(a)], "notes": "kept", "offset": "+5m"})
    assert read_cfg(lib / "astro-id.toml")["site"]["lat"] == 32.6
    d = _req(url + "api/location", {"scope": {"folder": folder}, "remove": True})
    assert d["removed"] is True and d["scope"]["folder"] == folder and len(d["written"]) == 1
    cfg = read_cfg(lib / "astro-id.toml")
    assert "site" not in cfg and cfg.get("notes") == "kept", cfg
    assert [s["name"] for s in _req(url + "api/local/sites")["sites"]] == ["Dark"], "the saved locations list stays"
    rows = _req(url + "api/photos", {"path_prefix": str(lib)})
    assert not (rows["folders"][folder] or {}).get("site") and rows["photos"][0]["gps_source"] == "none"
    again = _req(url + "api/location", {"scope": {"folder": folder}, "remove": True})
    assert again["removed"] is False and again["written"] == [], "no site: nothing written"
    assert _err(url + "api/location", {"scope": {"album_id": 1}, "remove": True})[0] == 400, "a folder only"


def test_remove_site_reads_an_older_astro_id_json_and_moves_it_on(srv):
    """#21 (review): a site still in a pre-0.13 astro-id.json is removed too; the toml is written, the json moved."""
    url, _app, (lib, _o, a, _b, _c) = srv
    folder = key(a).rsplit("/", 1)[0]
    (lib / "astro-id.json").write_text(json.dumps({"site": {"lat": 10.0, "lon": 20.0}, "clock_offset": "+5m"}),
                                       encoding="utf-8")
    _req(url + "api/photos", {"path_prefix": str(lib)})
    assert _req(url + "api/location", {"scope": {"folder": folder}, "remove": True})["removed"] is True
    cfg = read_cfg(lib / "astro-id.toml")
    assert "site" not in cfg and cfg.get("clock_offset") == "+5m", cfg
    assert not (lib / "astro-id.json").exists() and (lib / "astro-id.json.bak").exists()


def test_page_rows_carry_photo_gps_only_when_the_photo_has_it(srv):
    from test_local_source import _gps_jpg
    url, _app, (lib, _o, _a, _b, _c) = srv
    _gps_jpg(lib / "phone.jpg")
    rows = {r["filename"]: r for r in _req(url + "api/photos", {"path_prefix": str(lib)})["photos"]}
    assert rows["phone.jpg"]["photo_gps"][2] == 1128.8 and "photo_gps" not in rows["a.jpg"]
    # 0.12.19 (B-E8): the photo's own GPS is its site (was: offered only, never the solve's site)
    assert rows["phone.jpg"]["gps_source"] == "photo" and rows["a.jpg"]["gps_source"] == "none"


def test_album_location_leaves_a_folder_with_its_own_site_alone(srv):
    """GUI-path round 1 #13 (gate 3, f-14): the preview said "1 of 2 photo(s) will get this location (1 keep theirs)"
    but Save location rewrote the folder that already had its own saved site. The write must match the preview."""
    url, _app, (lib, _o, a, b, _c) = srv
    own = {"name": "Own spot", "lat": 10.0, "lon": 20.0}
    (lib / "astro-id.json").write_text(json.dumps({"site": own}), encoding="utf-8")
    aid = _req(url + "api/local/albums", {"action": "create", "name": "Two", "paths": [str(a), str(b)]})["id"]
    _req(url + "api/local/albums", {"action": "load", "id": aid})
    body = {"scope": {"album_id": aid}, "text": "1.5, 2.5, 10", "name": "Album spot"}
    pre = _req(url + "api/location", body)
    assert (pre["changed"], pre["skipped"]) == (1, 1)
    _req(url + "api/location", dict(body, confirm=True))
    assert read_cfg(lib / "astro-id.json")["site"] == own     # kept, as previewed
    sub = read_cfg(lib / "sub" / "astro-id.json")["site"]
    assert (sub["lat"], sub["lon"], sub["name"]) == (1.5, 2.5, "Album spot")
    # "also replace" is the explicit way to overwrite it
    _req(url + "api/location", dict(body, confirm=True, overwrite=True))
    assert read_cfg(lib / "astro-id.json")["site"]["lat"] == 1.5


def test_standalone_page_carries_its_mode_in_the_first_byte(srv):
    """GUI-path round 1 (gate D0): body.local is in the served page, so the standalone page never paints Facet's layout
    while api/state is still on its way; the add-on page (page_html()) is unchanged."""
    from astro_id.facet.serve import page_html
    url, _app, _t = srv
    _code, _h, served = _open(url, TYPED)
    assert '<body class="local">' in served
    assert b'<body class="local">' not in page_html() and b"<body>" in page_html()


def test_two_loads_the_older_one_finishing_last_does_not_replace_the_newer(srv, monkeypatch):
    """GUI-path round 2 (I9/I16): the page numbers its loads (`seq`); the server keeps the newest, so a slow older
    load that finishes after a newer one cannot leave the server on the older folder."""
    import threading
    import time
    url, app, (lib, other, _a, _b, _c) = srv
    app._src().allow_root(str(other))
    real = app.list_photos
    started = threading.Event()

    def slow(q, b):
        if b.get("path_prefix", "").rstrip("/").endswith("lib"):
            started.set()
            time.sleep(0.6)                                  # the older load is slow on the server
        return real(q, b)
    monkeypatch.setattr(app, "list_photos", slow)
    res: dict = {}
    ta = threading.Thread(target=lambda: res.__setitem__("a", _req(url + "api/photos", {"path_prefix": str(lib), "seq": 1,
                          "loaded": {"key": "A", "label": "A", "album": None}})))
    ta.start(); assert started.wait(5)
    res["b"] = _req(url + "api/photos", {"path_prefix": str(other), "seq": 2, "loaded": {"key": "B", "label": "B", "album": None}})
    ta.join(10)
    assert "photos" in res["b"] and app.loaded["key"] == "B"
    assert _req(url + "api/loaded")["loaded"]["key"] == "B"
    # an older number arriving after the newer one is dropped, and does not touch the held set
    late = _req(url + "api/photos", {"path_prefix": str(lib), "seq": 1, "loaded": {"key": "A", "label": "A", "album": None}})
    assert late == {"stale": True} and _req(url + "api/loaded")["loaded"]["key"] == "B"
    # no seq: as before (the newest call wins by arrival)
    _req(url + "api/photos", {"path_prefix": str(lib), "loaded": {"key": "A", "label": "A", "album": None}})
    assert _req(url + "api/loaded")["loaded"]["key"] == "A"


def test_location_reports_the_folders_whose_photos_all_keep_their_site(srv):
    """The write follows the preview's rule: in an album, a folder is left alone when every photo of it is skipped
    (0.15.1, B-P22: a folder's own scope replaces its own site, see the next test)."""
    url, _app, (lib, _o, a, b, _c) = srv
    (lib / "astro-id.json").write_text(json.dumps({"site": {"name": "Own", "lat": 10.0, "lon": 20.0}}), encoding="utf-8")
    pre = _req(url + "api/photos", {"path_prefix": str(lib)})
    assert pre["photos"]
    aid = _req(url + "api/local/albums", {"action": "create", "name": "Two", "paths": [str(a), str(b)]})["id"]
    r = src(_app).set_location(1.0, 2.0, album_id=aid, dry_run=True)
    assert r["kept_folders"] and (r["changed"], r["skipped"]) == (1, 1)
    r = src(_app).set_location(1.0, 2.0, album_id=aid, overwrite=True, dry_run=True)
    assert r["kept_folders"] == [] and r["changed"] == 2


def test_bp22_a_folder_site_already_set_can_be_changed(srv, monkeypatch):
    """B-P22 (0.15.1): a folder with a saved site got "0 of 1 will get this location (1 keep theirs)" and Save location
    wrote nothing; the standalone page has no "also replace". A folder's own site is what its scope sets. B-P24: a
    typed position without an elevation keeps it unknown, never looked up."""
    import requests

    # B-P33: the save waited on the USGS lookup (up to 8 s each for Preview and Save): nothing may go online now
    monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("api/location went online"))
    url, _app, (lib, _o, a, _b, _c) = srv
    (lib / "astro-id.toml").write_text('[folder]\nsite = { name = "Old", lat = 10.0, lon = 20.0, elev_m = 5.0 }\n',
                                       encoding="utf-8")
    _req(url + "api/photos", {"path_prefix": str(lib)})
    body = {"scope": {"folder": key(a).rsplit("/", 1)[0]}, "text": "45.5, 7.25", "name": "New"}
    pre = _req(url + "api/location", body)
    assert (pre["changed"], pre["skipped"], pre["elev"]) == (1, 0, None)
    done = _req(url + "api/location", dict(body, confirm=True))
    assert done["saved"]
    site = read_cfg(lib / "astro-id.toml")["site"]
    assert (site["lat"], site["lon"], site["name"], site.get("elev_m")) == (45.5, 7.25, "New", None)


def test_owner_2026_12_14_rows_count_names_by_kind():
    """0.8.2 owner "0 object tags · 14 found means nothing; columns for stars, constellations, moon/planets":
    the row summary counts names at the cut by kind (asterisms with constellations, catalog = deep sky)."""
    from astro_id.facet.serve import sky_summary

    items = [{"group": "star", "score": 75}, {"group": "star", "score": 40}, {"group": "constellation", "score": 70},
             {"group": "asterism", "score": 66}, {"group": "planet", "score": 79}, {"group": "catalog", "score": 99},
             {"group": "catalog", "score": 10}]
    assert sky_summary({"items": items})["by_kind"] == {"stars": 1, "constellations": 2, "planets": 1, "deep_sky": 1}


def test_owner_2026_12_17_counts_say_their_cut_and_carry_no_grade():
    """0.12.7 owner "counts need to specify at what confidence. is it always 65?": the summary names its cut (the
    step 4 min_confidence, 65 only when none is set) and sends each kind's scores so the page recounts at the slider;
    "call grading cull grade and/or remove?": no grade in the list's summary (the quality grade is Culling's)."""
    from astro_id.facet.serve import DEFAULT_MIN_CONFIDENCE, _cut, sky_summary

    items = [{"group": "star", "score": 85}, {"group": "star", "score": 70}, {"group": "constellation", "score": 66},
             {"group": "catalog", "score": 90}, {"group": "label"}]
    payload = {"items": items, "quality": {"grade": "C"}, "legend": "2026-11-07 21:57 PST · ASTAP grade A"}
    s65 = sky_summary(payload, None)
    assert DEFAULT_MIN_CONFIDENCE == 65 and s65["cut"] == 65 and "grade" not in s65
    assert s65["by_kind"] == {"stars": 2, "constellations": 1, "planets": 0, "deep_sky": 1}
    assert s65["scores"] == {"stars": [85, 70], "constellations": [66], "planets": [], "deep_sky": [90]}
    s80 = sky_summary(payload, 80)
    assert s80["cut"] == 80 and s80["by_kind"] == {"stars": 1, "constellations": 0, "planets": 0, "deep_sky": 1}
    assert s80["names"] == 2
    # one reader for every cut the server takes: 0 stays 0 (it was turned into 65), junk and absent are the default
    assert _cut(0) == 0 and _cut("80") == 80 and _cut(None) == 65 and _cut("x") == 65 and _cut(150) == 100
    src = (Path(__file__).resolve().parents[1] / "astro_id" / "facet" / "serve.py").read_text(encoding="utf-8")
    assert ") or 65)" not in src


def test_owner_2026_12_17_export_info_box_has_no_solve_grade():
    """0.12.7: Export's info box and the viewer tooltip leave the solve grade out; the stored legend keeps it."""
    from astro_id.annotations import legend_no_grade

    assert legend_no_grade("2026-11-07 21:57 PST ±15 min · ASTAP grade A · 2452 stars") == \
        "2026-11-07 21:57 PST ±15 min · ASTAP · 2452 stars"
    assert legend_no_grade("stack-copy grade C") == "stack-copy"
    assert legend_no_grade(None) == "" and legend_no_grade("unsolved") == "unsolved"
    src = (Path(__file__).resolve().parents[1] / "astro_id" / "core" / "render.py").read_text(encoding="utf-8")
    assert "legend_no_grade(payload.get(\"legend\"))" in src


def test_owner_2026_12_14_a_photo_with_no_names_still_returns_its_debug_notes(tmp_path):
    """0.8.2 owner "for photo 2, needs a debug note": a solved photo whose payload has no items still gets its
    calibration (steps) from api/local/view."""
    import inspect
    from astro_id.facet import serve

    src = inspect.getsource(serve.App.local_view)
    assert '"labels": None, "calibration": cal' in src


def test_bp21_an_emptied_camera_clock_zone_is_removed(srv):
    """B-P21 (0.15.1): emptying "Camera clock zone" in 1. Folder info saved nothing, so the old zone stayed in
    astro-id.toml. A blank tz removes it (folder and album setup); a caller that sends no tz changes nothing."""
    url, app, (lib, _o, a, b, _c) = srv
    _req(url + "api/photos", {"path_prefix": str(lib)})
    _req(url + "api/save-config", {"paths": [key(a)], "tz": "Europe/Rome"})
    assert read_cfg(lib / "astro-id.toml")["timezone"] == "Europe/Rome"
    _req(url + "api/save-config", {"paths": [key(a)], "offset": "+1h"})            # no tz key: kept
    assert read_cfg(lib / "astro-id.toml")["timezone"] == "Europe/Rome"
    _req(url + "api/save-config", {"paths": [key(a)], "tz": ""})                 # what the page sends
    assert "timezone" not in read_cfg(lib / "astro-id.toml")
    assert "timezone =" not in (lib / "astro-id.toml").read_text(encoding="utf-8")
    aid = _req(url + "api/local/albums", {"action": "create", "name": "Z", "paths": [str(a), str(b)]})["id"]
    _req(url + "api/save-config", {"paths": [key(a)], "album_id": aid, "tz": "UTC"})
    assert app.album_config(aid)["timezone"] == "UTC"
    _req(url + "api/save-config", {"paths": [key(a)], "album_id": aid, "tz": ""})
    assert "timezone" not in (app.album_config(aid) or {})


def test_bp23_share_site_is_a_folder_setting_saved_from_the_page(srv):
    """B-P23 (0.15.1): Folder info's "Send the site with the labels" checkbox writes share_site under [settings]
    (default off: off removes the key) and the folder listing reports it."""
    url, _app, (lib, _o, a, _b, _c) = srv
    d = _req(url + "api/photos", {"path_prefix": str(lib)})
    assert all(c.get("share_site") is False for c in d["folders"].values() if c)
    _req(url + "api/save-config", {"paths": [key(a)], "share_site": True})
    text = (lib / "astro-id.toml").read_text(encoding="utf-8")
    assert "share_site = true" in text and text.index("[settings]") < text.index("share_site")
    assert read_cfg(lib / "astro-id.toml")["share_site"] is True
    d = _req(url + "api/photos", {"path_prefix": str(lib)})
    assert any(c and c.get("share_site") is True for c in d["folders"].values())
    _req(url + "api/save-config", {"paths": [key(a)], "share_site": False})
    assert "share_site" not in read_cfg(lib / "astro-id.toml")
    from astro_id import config as cfgmod
    assert cfgmod.resolve(lib, None, None, None).share_site is False


def test_bp32_a_photo_with_its_own_gps_is_counted_as_keeping_it(srv):
    """B-P32 (0.15.1, panel-polish GUI run): on a folder where one photo records GPS, Save location said "0 kept their
    own" while the status said "1 with their own GPS". The photo's own position outranks a folder site in the solve,
    so the preview and the save count it as kept; the folder site is still written for the others. The same site
    again changes nothing."""
    from test_local_source import _gps_jpg
    url, _app, (lib, _o, a, _b, _c) = srv
    _gps_jpg(lib / "phone.jpg", lat=(45, 30, 0), lon=(7, 15, 0), alt=900.0)
    _req(url + "api/photos", {"path_prefix": str(lib)})
    body = {"scope": {"folder": key(a).rsplit("/", 1)[0]}, "text": "46.1, 8.4", "name": "Ridge"}
    pre = _req(url + "api/location", body)
    assert (pre["changed"], pre["skipped"], pre["photos"]) == (1, 1, 2)
    done = _req(url + "api/location", dict(body, confirm=True))
    assert (done["changed"], done["skipped"]) == (1, 1) and done["saved"]
    assert read_cfg(lib / "astro-id.toml")["site"]["lat"] == 46.1
    again = _req(url + "api/location", body)
    assert (again["changed"], again["skipped"]) == (0, 1)
