"""Standalone round 2 (astro-id serve on folders on disk): one test per bug-hunt finding, named by its id
(docs/archive/ISSUES.md), and one acceptance test per owner decision, named by its date. The solve itself is faked: each test
drives the server's own routes with a run_session that emits what the real one emits."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from astro_id import session
from astro_id.sources.localstore import sidecar_path
from test_local_serve import COOKIE, _err, _img, _req, _start, key, src  # pyright: ignore[reportMissingImports]
from test_local_serve import tree  # noqa: F401  pyright: ignore[reportMissingImports]
from conftest import read_cfg

ANN = {"version": 1, "source": "astro-id", "image": {"width": 64, "height": 48},
       "items": [{"id": "orion", "label": "Orion", "group": "constellation", "score": 90, "shape": "point", "x": 1, "y": 2},
                 {"id": "m42", "label": "M42", "group": "deep_sky", "score": 40, "shape": "point", "x": 3, "y": 4}],
       "quality": {"grade": "A"}}


def result(ok: bool = True, below: bool = False) -> dict:
    if not ok:
        return {"solved": False, "error": "no solution", "objects": []}
    fr = {"solved": True, "objects": [{"tag": "orion", "confidence": 90, "level": 1}], "annotations": ANN, "grade": "A"}
    if below:
        fr["time_hint"] = {"code": "sky_below_horizon"}
    return fr


def fake_session(monkeypatch, outcome=lambda p: result(), gate: threading.Event | None = None, seen: list | None = None):
    """run_session as the real one behaves: one "photo" event per frame as it finishes (with the full result when
    the server asks for it), then "done"; ``gate`` holds each frame until set."""
    def run(ps, opts, emit):
        if seen is not None:
            seen.append(opts)
        res = {}
        for i, p in enumerate(ps):
            if gate is not None:
                assert gate.wait(10)
            fr = res[p] = dict(outcome(p), file=p)
            emit(session.photo_event(p, i, fr, opts))
        frames = {p: {"decision": "keep", "reasons": []} for p in ps}
        done = {"event": "done", "solved": sum(1 for r in res.values() if r.get("solved")), "elapsed_s": 0.1,
                "time": {}, "cull": {"reference": {}, "rule": {}, "frames": frames}}
        emit(done)
        return {**done, "results": res}
    monkeypatch.setattr(session, "run_session", run)


LABELS = {"version": 1, "tags": ["orion", "plate-solved"], "annotations": {"astro-id": ANN}}   # a solved photo's sidecar


def wait_idle(url: str) -> dict:
    for _ in range(200):
        d = _req(url + "api/job?after=0")
        if not d["running"]:
            return d
        time.sleep(0.05)
    raise AssertionError("the solve did not end")


@pytest.fixture()
def night(tree, tmp_path):  # noqa: F811
    """A parent folder like a camera card copy: two loose photos, its night in subfolder ``astro`` (three photos and
    its own astro-id.json), an export folder ``astro-annotated`` and an empty folder; the server granted the parent."""
    root = tmp_path / "card"
    for n in ("p1.jpg", "p2.jpg"):
        _img(root / n)
    for n in ("s1.jpg", "s2.jpg", "s3.jpg"):
        _img(root / "astro" / n)
    (root / "astro" / "astro-id.json").write_text(json.dumps({"site": {"name": "Field", "lat": 32.6, "lon": -116.3},
                                                             "clock_offset": "+00m"}), encoding="utf-8")
    _img(root / "astro-annotated" / "s1_astro.jpg")
    (root / "empty").mkdir()
    server, url, app = _start([root])
    yield url, app, root
    server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()


def load(url: str, folder: Path) -> dict:
    return _req(url + "api/pick/use", {"path": str(folder), "load": True})


def solve(url: str, d: dict, **opts) -> dict:
    _req(url + "api/solve", {"paths": [p["path"] for p in d["photos"]], **opts})
    return wait_idle(url)


# ------------------------------------------------------------------ findings ---

def test_W01_no_report_and_no_annotated_folder_before_save_or_export(night, monkeypatch):
    url, _app, root = night
    seen: list = []
    fake_session(monkeypatch, seen=seen)
    solve(url, load(url, root / "astro"))
    assert seen and seen[0].no_report is True
    assert not any(f.name.endswith(".csv") for f in (root / "astro").iterdir())


def test_R01_S01_each_photo_is_saved_as_it_finishes_and_reported_as_a_row(night, monkeypatch):
    url, _app, root = night
    gate = threading.Event()
    fake_session(monkeypatch, outcome=lambda p: result(ok=not p.endswith("s3.jpg")), gate=gate)
    d = load(url, root / "astro")
    _req(url + "api/solve", {"paths": [p["path"] for p in d["photos"]]})
    gate.set()
    j = wait_idle(url)
    rows = [e for e in j["events"] if e["event"] == "row"]
    assert [r["saved"] for r in rows] == [True, True, False]                 # a failed frame is not written
    assert sidecar_path(root / "astro" / "s1.jpg").is_file() and not sidecar_path(root / "astro" / "s3.jpg").exists()
    assert rows[0]["row"]["sky"]["found"] == 2
    assert all("result" not in e for e in j["events"])                       # the full result never goes to the page
    again = load(url, root / "astro")                                        # reopened later: the saved labels are there
    sky = {Path(p["path"]).name: p.get("sky") for p in again["photos"]}
    assert sky["s1.jpg"]["found"] == 2 and sky["s3.jpg"] is None


def test_N01_rows_count_object_tags_and_status_tags_the_same_way(night, monkeypatch):
    url, _app, root = night
    fake_session(monkeypatch)
    j = solve(url, load(url, root / "astro"))
    sky = next(e for e in j["events"] if e["event"] == "row")["row"]["sky"]
    assert sky["tags"] >= 1 and sky["status"] >= 1
    doc = json.loads(sidecar_path(root / "astro" / "s1.jpg").read_text(encoding="utf-8"))
    assert sky["tags"] + sky["status"] == len(doc["tags"])


def test_S03_stop_ends_the_run_after_the_current_photo(night, monkeypatch):
    url, _app, root = night
    gate = threading.Event()
    fake_session(monkeypatch, gate=gate)
    d = load(url, root / "astro")
    _req(url + "api/solve", {"paths": [p["path"] for p in d["photos"]]})
    _req(url + "api/stop", {})
    gate.set()
    j = wait_idle(url)
    assert j["done"]["stopped"] is True and j["done"]["total"] == 3
    assert sum(1 for e in j["events"] if e["event"] == "row") == 1
    assert any(e["event"] == "stopped" for e in j["events"])


def test_S04_a_load_while_solving_is_refused_with_the_folder_and_count(night, monkeypatch):
    url, _app, root = night
    gate = threading.Event()
    fake_session(monkeypatch, gate=gate)
    d = load(url, root / "astro")
    _req(url + "api/solve", {"paths": [p["path"] for p in d["photos"]]})
    try:
        code, doc = _err(url + "api/pick/use", {"path": str(root), "load": True})
        assert code == 409 and "astro is still solving (0 / 3)" in doc["error"] and "Stop" in doc["error"]
    finally:
        gate.set()
        wait_idle(url)
    assert "photos" in load(url, root)                                       # free again once it ends


def test_S02_the_job_names_its_photos_so_a_reloaded_page_rejoins_it(night, monkeypatch):
    url, _app, root = night
    gate = threading.Event()
    fake_session(monkeypatch, gate=gate)
    d = load(url, root / "astro")
    _req(url + "api/solve", {"paths": [p["path"] for p in d["photos"]]})
    try:
        j = _req(url + "api/job?after=0")
        assert j["running"] and j["paths"] == [p["path"] for p in d["photos"]] and j["label"] == "astro"
    finally:
        gate.set()
        wait_idle(url)


def test_H01_H02_a_parent_folder_names_its_subfolders_with_photos_or_setup(night):
    url, _app, root = night
    d = load(url, root)
    subs = {s["name"]: s for s in d["subfolders"]}
    assert set(subs) == {"astro"}                                            # no export folder, no empty folder
    assert subs["astro"]["count"] == 3 and subs["astro"]["setup"] is True and subs["astro"]["solved"] == 0
    assert len(d["photos"]) == 2                                             # one folder at a time: never recursive


def test_j4_an_export_folder_says_what_it_is(night):
    url, _app, root = night
    assert load(url, root / "astro-annotated").get("export_folder") is True


def test_H01_P01_previous_runs_recount_each_folder_and_say_its_state(night, monkeypatch):
    url, _app, root = night
    fake_session(monkeypatch, outcome=lambda p: result(ok=not p.endswith("s3.jpg")))
    solve(url, load(url, root / "astro"))
    load(url, root)
    rec = {r["label"]: r for r in _req(url + "api/recent")["recent"]}
    assert rec["astro"]["count"] == 3 and rec["astro"]["solved"] == 2 and rec["astro"]["site"] and rec["astro"]["time"]
    assert rec["card"]["count"] == 2 and rec["card"]["solved"] == 0


def test_P01_a_folder_that_is_gone_is_marked_missing(night):
    url, _app, root = night
    gone = root / "gone"
    _img(gone / "x.jpg")
    load(url, gone)
    (gone / "x.jpg").unlink(); gone.rmdir()
    rec = {r["label"]: r for r in _req(url + "api/recent")["recent"]}
    assert rec["gone"].get("missing") is True


def test_U02_export_draws_only_what_is_saved_beside_the_photo(night, monkeypatch):
    url, app, root = night
    fake_session(monkeypatch)
    solve(url, load(url, root / "astro"))
    d = load(url, root / "astro")
    p1 = next(p["path"] for p in d["photos"] if p["path"].endswith("s1.jpg"))
    sidecar_path(Path(p1)).unlink()                                          # what Undo leaves: nothing saved
    with pytest.raises(ValueError, match="no sky labels saved"):
        app._export_source(p1)


def test_E01_export_counts_the_copies_it_replaced(night, monkeypatch):
    url, _app, root = night
    fake_session(monkeypatch)
    solve(url, load(url, root / "astro"))
    d = load(url, root / "astro")
    paths = [p["path"] for p in d["photos"] if p.get("sky")]
    for want in (1, len(paths)):                                            # the fixture holds one older copy
        _req(url + "api/export", {"paths": paths, "view": {}})
        for _ in range(200):
            e = _req(url + "api/export")
            if not e["running"]:
                break
            time.sleep(0.05)
        assert e["replaced"] == want and len(e["written"]) == len(paths)


def test_T02_the_clock_warning_stays_with_the_folder_until_the_offset_changes(night, monkeypatch):
    url, _app, root = night
    fake_session(monkeypatch, outcome=lambda p: result(below=True))
    d = load(url, root / "astro")
    solve(url, d)
    cfg = read_cfg(root / "astro" / "astro-id.json")
    assert cfg["clock_warning"]["sky_below"] == 3
    again = load(url, root / "astro")
    f = next(iter(again["folders"].values()))
    assert f["clock_warning"]["sky_below"] == 3                              # a reload still shows it
    _req(url + "api/save-config", {"paths": [p["path"] for p in d["photos"]], "offset": "+1h"})
    cfg = read_cfg(root / "astro" / "astro-id.json")
    assert not cfg.get("clock_warning")


# ------------------------------------------------------------ owner decisions ---

def test_decision_2026_11_20_and_2026_12_05_offset_defaults_to_zero_and_never_carries_over(night, monkeypatch):
    """T01: a new folder solves with the camera clock as is; a folder's own clock_offset wins; nothing comes from
    the folder loaded before."""
    url, _app, root = night
    seen: list = []
    fake_session(monkeypatch, seen=seen)
    solve(url, load(url, root / "astro"), offset="+2h")
    _req(url + "api/save-config", {"paths": [p["path"] for p in load(url, root / "astro")["photos"]], "offset": "+2h"})
    new = load(url, root)                                                    # another folder, no setup of its own
    assert not any((f or {}).get("clock_offset") for f in new["folders"].values())
    solve(url, new, offset="+00m")
    assert seen[-1].offset in ("+00m", None, "")


def test_decision_2026_12_05_one_folder_at_a_time_not_an_organizer(night):
    """astro-id is not an organizer (Facet is): a load is one folder, never its subfolders, and the standalone page
    has no album control."""
    url, _app, root = night
    d = load(url, root)
    assert {Path(p["path"]).parent.name for p in d["photos"]} == {"card"}
    page = _req(url, headers={"Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"})
    assert 'id="albBox"' not in page and "api/local/albums" not in page


def test_decision_2026_12_05_address_is_the_port_and_cookie_survives_a_restart(tree, tmp_path):  # noqa: F811
    """The printed address is http://127.0.0.1:<port>/; a refresh after a restart opens with the cookie it had."""
    lib = tree[0]
    from astro_id.facet.serve import panel_secret
    from astro_id.sources.serve_local import build_local

    args = type("A", (), {"port": 0, "folders": [str(lib)]})()
    for _ in range(2):                                                       # start, stop, start again
        server, url, app = build_local(args)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            assert url.endswith("/") and url.count("/") == 3
            secret = panel_secret(Path(str(app.ledger.path)).parent)
            assert _req(url + "api/state", headers={"Cookie": f"astro_id={secret}"})["source"]["kind"] == "local"
        finally:
            server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()
    assert COOKIE  # the shared helper sends the test secret; this test uses the kept one


def test_P01_a_missing_folder_can_be_taken_off_previous_runs(night):
    url, _app, root = night
    gone = root / "gone2"
    _img(gone / "x.jpg")
    load(url, gone)
    (gone / "x.jpg").unlink(); gone.rmdir()
    rid = next(r["id"] for r in _req(url + "api/recent")["recent"] if r["label"] == "gone2")
    after = _req(url + "api/recent/remove", {"id": rid})["recent"]
    assert all(r["id"] != rid for r in after)
    assert _err(url + "api/recent/remove", {"id": rid})[0] == 400


def test_decision_2026_12_05_f5_memory_is_kept_by_the_server_not_in_the_address(tree, tmp_path):  # noqa: F811
    """The address stays the bare port, so the page's place (folder and open photo) is kept by the server
    (api/local/at, beside the ledger) and comes back in state.at after a restart."""
    lib = tree[0]
    from astro_id.facet.serve import panel_secret
    from astro_id.sources.serve_local import build_local

    args = type("A", (), {"port": 0, "folders": [str(lib)]})()
    seen = []
    for i in range(2):                                                       # start, remember, stop, start again
        server, url, app = build_local(args)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            h = {"Cookie": f"astro_id={panel_secret(Path(str(app.ledger.path)).parent)}"}
            if i == 0:
                assert _req(url + "api/local/at", {"at": "#folder=D%3A%2Fx&photo=a"}, headers=h) == {"ok": True}
                assert _err(url + "api/local/at", {"at": 5}, headers=h)[0] == 400
            seen.append(_req(url + "api/state", headers=h)["at"])
        finally:
            server.shutdown(); server.server_close(); app.ctx.close(); app.ledger.close(); src(app).store.close()
    assert seen == ["#folder=D%3A%2Fx&photo=a"] * 2


def test_R2_01_a_tab_behind_cannot_mix_its_folder_into_the_held_one(night):
    """Bug hunt 2, R2-01: tab B still shows the parent folder after tab A loaded the night; a setup save (or any write
    naming photos) from tab B must not add the parent's photos to the held set or write its setup. It is refused in
    words that say what to do."""
    url, _app, root = night
    parent = load(url, root)
    night_ = load(url, root / "astro")                                  # tab A loads the night
    code, doc = _err(url + "api/save-config", {"paths": [p["path"] for p in parent["photos"]], "offset": "+05m"})
    assert code == 409 and "Refresh this page" in doc["error"] and "astro" in doc["error"]
    held = _req(url + "api/loaded")
    assert len(held["photos"]) == len(night_["photos"]) == 3            # not 5: nothing mixed in
    assert not (root / "astro-id.json").exists()                        # the parent's setup was not written


def test_R2_04_the_clock_warning_is_kept_after_a_stopped_run_too(night, monkeypatch):
    """Bug hunt 2, R2-04 (T02 partly): Stop after the photos said "the sky was below the horizon"; the warning is
    kept with the folder as after a finished run."""
    url, _app, root = night
    gate = threading.Event()
    fake_session(monkeypatch, gate=gate, outcome=lambda p: result(below=True))
    d = load(url, root / "astro")
    _req(url + "api/solve", {"paths": [p["path"] for p in d["photos"]]})
    _req(url + "api/stop", {})
    gate.set()
    assert wait_idle(url)["done"]["stopped"] is True
    cfg = read_cfg(root / "astro" / "astro-id.json")
    assert cfg.get("clock_warning") and cfg["clock_warning"]["sky_below"] >= 1


def test_H01_R2_06_a_subfolder_counts_as_solved_from_the_label_files_beside_its_photos(night):
    """The sidecar is the truth: a subfolder whose photos have label files (copied in, or the index lost) is
    "solved", so the parent says "The solved night is in the subfolder"; a leftover label file of a deleted photo
    does not count (R2-10)."""
    url, _app, root = night
    for n in ("s1.jpg", "s2.jpg"):
        (root / "astro" / (n + ".astro-id.json")).write_text(json.dumps(LABELS), encoding="utf-8")
    (root / "astro" / "gone.jpg.astro-id.json").write_text(json.dumps(LABELS), encoding="utf-8")
    d = load(url, root)
    sub = next(x for x in d["subfolders"] if x["name"] == "astro")
    assert sub["solved"] == 2


def test_R2_10_P01_previous_runs_count_only_label_files_whose_photo_exists(night):
    """Bug hunt 2, R2-10 (P01 partly): a solved photo deleted outside astro-id leaves its label file; Previous runs
    counts it no more, the same count as the folder itself."""
    url, _app, root = night
    for n in ("s1.jpg", "s2.jpg"):
        (root / "astro" / (n + ".astro-id.json")).write_text(json.dumps(LABELS), encoding="utf-8")
    load(url, root / "astro")
    (root / "astro" / "s2.jpg").unlink()
    r = next(x for x in _req(url + "api/recent")["recent"] if x["label"] == "astro")
    assert r["count"] == 2 and r["solved"] == 1


def test_R2_16_an_export_folder_is_not_listed_in_previous_runs(night):
    url, _app, root = night
    load(url, root / "astro-annotated")
    assert all(x["label"] != "astro-annotated" for x in _req(url + "api/recent")["recent"])


def test_H02_a_subfolder_with_photos_only_further_down_is_named_too(tmp_path):
    """Bug hunt 2, H02 (partly): a folder whose photos are two or more levels down named nothing ("No photos in that
    folder"). Its subfolder that leads to them is named, with how many photos lie below it."""
    from astro_id.sources.local import LocalSource
    root = tmp_path / "deep"
    _img(root / "level one" / "level two" / "night" / "a.jpg")
    _img(root / "level one" / "level two" / "night" / "b.jpg")
    subs = LocalSource.subfolders(LocalSource.__new__(LocalSource), root)
    assert [(s["name"], s["count"], s["below"]) for s in subs] == [("level one", 0, 2)]


def test_R2_07_R2_15_a_reload_and_a_restart_keep_the_culling_and_the_row_words(night, monkeypatch, tmp_path):
    """Bug hunt 2, R2-07: after F5 or a restart, Culling was empty and Apply tag said "Plate solve first" on a folder
    that read "12 / 12 solved · saved". R2-15: the rows lost "stack" and the failed reasons. The load now hands back
    the last run of this folder (culling, review rows, row words) while its label files are still there, and Apply
    tag works on it."""
    url, app, root = night
    fake_session(monkeypatch, outcome=lambda p: result(ok=not p.endswith("s3.jpg")))
    d = load(url, root / "astro")
    solve(url, d)
    again = load(url, root / "astro")                       # F5: the same server
    lr = again["last_run"]
    assert set(lr["done"]["cull"]["frames"]) == {p["path"] for p in d["photos"]}
    assert {r["row"]["path"]: r["row"]["status"] for r in lr["rows"]}[str((root / "astro" / "s3.jpg").resolve().as_posix())] == "failed"
    assert _req(url + "api/review-tags", {"paths": []})["skipped_unsaved"] == 0
    # a restart: a new server on the same state files
    server2, url2, app2 = _start([root])
    try:
        lr2 = load(url2, root / "astro")["last_run"]
        assert lr2["done"]["cull"] == lr["done"]["cull"] and len(lr2["rows"]) == 3
        assert _req(url2 + "api/review-tags", {"paths": []})["skipped_unsaved"] == 0
        # Undo (or any label file gone) and the run is not handed back for that photo
        sidecar_path(root / "astro" / "s1.jpg").unlink()
        lr3 = load(url2, root / "astro")["last_run"]
        assert str((root / "astro" / "s1.jpg").resolve().as_posix()) not in {r["row"]["path"] for r in lr3["rows"]}
    finally:
        server2.shutdown(); server2.server_close(); app2.ctx.close(); app2.ledger.close(); src(app2).store.close()


def _tab(url: str, path: str, body: dict, tab: str):
    """POST as one browser tab (its X-Astro-Tab id): (status, doc)."""
    import urllib.error
    import urllib.request
    rq = urllib.request.Request(url + path, data=json.dumps(body).encode(), method="POST",
                                headers={"Content-Type": "application/json", "X-Astro-Tab": tab, **COOKIE,
                                         "Origin": url.rstrip("/")})
    try:
        with urllib.request.urlopen(rq, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_decision_2026_12_05_R2_02_a_second_tab_is_refused_and_points_to_the_first(night, monkeypatch):
    """Bug hunt 2, R2-02 (owner default 2026-12-05): a second tab on the same folder saved its whole old setup over
    the first tab's. Now the tab that loaded holds astro-id; a load from a second tab while the first is open is
    refused with words pointing to the first tab, and a tab that lost the hold changes nothing."""
    url, app, root = night
    folder = {"path": str(root / "astro"), "load": True}
    assert _tab(url, "api/pick/use", folder, "A")[0] == 200
    code, doc = _tab(url, "api/pick/use", folder, "B")
    assert code == 409 and doc.get("tab") and "open in another browser tab" in doc["error"] and "Use that tab" in doc["error"]
    paths = [str((root / "astro" / "s1.jpg").resolve().as_posix())]
    assert _tab(url, "api/save-config", {"paths": paths, "offset": "+1h"}, "A")[0] == 200
    # the first tab closed long ago (its hold went quiet): the second takes over, and the first can no longer write
    monkeypatch.setattr(type(app), "TAB_LIVE", 0.0)
    assert _tab(url, "api/pick/use", folder, "B")[0] == 200
    monkeypatch.setattr(type(app), "TAB_LIVE", 180.0)        # B was just seen: it holds (0.13.3: a stale hold passes)
    code, doc = _tab(url, "api/save-config", {"paths": paths, "offset": "+00m"}, "A")
    assert code == 409 and "another tab" in doc["error"]
    assert read_cfg(root / "astro" / "astro-id.json")["clock_offset"] == "+1h00m"
    assert _tab(url, "api/local/tab", {}, "B")[0] == 200


def test_0_13_3_a_tab_that_died_without_closing_lets_go_after_TAB_LIVE(night):
    """docs/archive/ISSUES.md (0.13.2 recheck): the holding tab died without its release (a crash, a killed browser); the tab
    left open got 409 "open in another tab now" on every write past the 180 s limit, until a folder load or a restart,
    and "Set for this photo" (api/photo-info) was not checked at all. A hold not seen for TAB_LIVE now passes to the
    first tab that writes; while the holder is alive the other tab still changes nothing, photo notes included."""
    url, app, root = night
    folder = {"path": str(root / "astro"), "load": True}
    paths = [str((root / "astro" / "s1.jpg").resolve().as_posix())]
    assert _tab(url, "api/pick/use", folder, "A")[0] == 200
    code, doc = _tab(url, "api/photo-info", {"path": paths[0], "notes": "from B"}, "B")
    assert code == 409 and "another tab" in doc["error"]
    assert not (root / "astro" / "s1.jpg.astro-id.toml").exists()
    assert _tab(url, "api/save-config", {"paths": paths, "offset": "+1h"}, "B")[0] == 409
    app.holder["seen"] -= app.TAB_LIVE + 1                     # A died: no heartbeat, no release, past the limit
    assert _tab(url, "api/save-config", {"paths": paths, "offset": "+1h"}, "B")[0] == 200
    assert app.holder["tab"] == "B"
    assert read_cfg(root / "astro" / "astro-id.json")["clock_offset"] == "+1h00m"
    assert _tab(url, "api/save-config", {"paths": paths, "offset": "+00m"}, "A")[0] == 409   # A is not back by itself


def test_owner_2026_12_06_a_closed_tab_lets_go_at_once(night):
    """Owner 2026-12-06 (0.3.3): after the holding tab closed, a second tab was refused for three minutes ("Wait
    three minutes, then press F5"). The page now sends {"release": <tab>} as it closes: the next tab loads at once.
    Only the holder can let go; a release naming another tab changes nothing."""
    url, app, root = night
    folder = {"path": str(root / "astro"), "load": True}
    assert _tab(url, "api/pick/use", folder, "A")[0] == 200
    code, doc = _tab(url, "api/pick/use", folder, "B")
    assert code == 409 and "close it and press F5 here" in doc["error"] and "three minutes" not in doc["error"]
    assert _tab(url, "api/local/tab", {"release": "B"}, "B")[0] == 200   # not the holder: nothing changes
    assert _tab(url, "api/pick/use", folder, "B")[0] == 409
    assert _tab(url, "api/local/tab", {"release": "A"}, "A")[0] == 200   # tab A closes
    assert _tab(url, "api/pick/use", folder, "B")[0] == 200
    assert app.holder["tab"] == "B"


def test_R2_14_program_errors_read_as_plain_sentences():
    """Bug hunt 2, R2-14: "LibRawFileUnsupportedError: b'Unsupported file format or not RAW file'" and
    "PermissionError: [WinError 5] Access is denied: ..." reached the page as they were."""
    from astro_id.facet.serve import plain_error
    LibRawFileUnsupportedError = type("LibRawFileUnsupportedError", (Exception,), {})
    assert plain_error(LibRawFileUnsupportedError(b"Unsupported file format or not RAW file")) == \
        "This RAW file cannot be read: its camera format is not supported."
    assert plain_error(PermissionError(13, "Access is denied", "C:/x")) == \
        "astro-id is not allowed to read this folder or file (access denied)."
    assert plain_error(ValueError("bad offset")) == "bad offset"


def test_R2_05_R2_07_solving_the_rest_adds_to_the_earlier_run_and_an_undo_drops_it(night, monkeypatch):
    """Review of the hunt-2 fixes (finding 2): "Solve the N left" ran only the rest and its kept run replaced the
    earlier one, so after F5 the photos solved before the Stop had no rows or culling. Finding 3: after every label
    file is gone (Undo) the old run was still handed back."""
    url, _app, root = night
    fake_session(monkeypatch)
    d = load(url, root / "astro")
    ps = [p["path"] for p in d["photos"]]
    _req(url + "api/solve", {"paths": ps[:1]}); wait_idle(url)
    _req(url + "api/solve", {"paths": ps[1:]}); done = wait_idle(url)["done"]
    assert done["total"] == 3 and done["solved"] == 3 and set(done["cull"]["frames"]) == set(ps)
    lr = load(url, root / "astro")["last_run"]
    assert set(lr["done"]["cull"]["frames"]) == set(ps) and len(lr["rows"]) == 3
    for p in ("s1.jpg", "s2.jpg", "s3.jpg"):
        sidecar_path(root / "astro" / p).unlink()
    assert "last_run" not in load(url, root / "astro")


def test_owner_2026_12_18_solve_again_one_photo_joins_the_folder_run_and_keeps_its_sky_fit(night, monkeypatch):
    """0.12.15 owner "also able to resolve a single photo": the viewer's Solve again sends api/solve with one path.
    The run joins the folder's earlier one (every row and the culling stay). A photo that pins no time keeps the
    folder's earlier sky fit (gui-tester round 2: a fit over the joined results added today's offset to deltas
    measured against another offset, -9h41m became -19h22m)."""
    url, _app, root = night
    d = load(url, root / "astro")
    ps = [p["path"] for p in d["photos"]]
    pin = lambda p: dict(result(), best_fit_delta_min=5.0) if p.endswith("s1.jpg") else result()  # noqa: E731
    fake_session(monkeypatch, outcome=pin)
    _req(url + "api/solve", {"paths": ps, "offset": "-9h41m"}); first = wait_idle(url)["done"]["time_fit"]
    assert first["frames"] == 1 and first["offset"] == "-9h36m"
    fake_session(monkeypatch)   # the photo solved again pins nothing
    _req(url + "api/solve", {"paths": [p for p in ps if p.endswith("s2.jpg")], "offset": "-9h41m"})
    end = wait_idle(url)
    done = end["done"]
    # 0.13.3: the earlier rows join after this run's events, so the page's read index (after=N) still points at the
    # events it has not seen; put first, they made its last read give this run's photo and row events again
    rows = [e["row"]["path"] for e in end["events"] if e.get("event") == "row"]
    assert rows[0].endswith("s2.jpg") and sorted(rows[1:]) == sorted(p for p in ps if not p.endswith("s2.jpg")), rows
    assert done["total"] == 3 and done["solved"] == 3 and set(done["cull"]["frames"]) == set(ps)
    assert done["time_fit"]["offset"] == "-9h36m" and done["time_fit"]["frames"] == 1, done["time_fit"]
    lr = load(url, root / "astro")["last_run"]
    assert len(lr["rows"]) == 3 and lr["done"]["time_fit"]["offset"] == "-9h36m"
    f5 = _req(url + "api/loaded")   # F5 gets it as well
    assert f5["last_run"]["done"]["time_fit"]["offset"] == "-9h36m" and len(f5["last_run"]["rows"]) == 3


def test_owner_2026_12_06_skip_choices_are_kept_with_the_folder(night):
    """0.4.0: "Skip" / "Solve it" on a row are saved in the folder's astro-id.json ("skip") and come back with the
    folder; names with a path in them are dropped."""
    url, app, root = night
    folder = {"path": str(root / "astro"), "load": True}
    assert _tab(url, "api/pick/use", folder, "A")[0] == 200
    paths = [str((root / "astro" / "s1.jpg").resolve().as_posix())]
    code, _ = _tab(url, "api/save-config", {"paths": paths, "skip": {"skip": ["s1.jpg", "../x.jpg"], "solve": ["s2.jpg"]}}, "A")
    assert code == 200
    saved = read_cfg(root / "astro" / "astro-id.json")
    assert saved["skip"] == {"skip": ["s1.jpg"], "solve": ["s2.jpg"]}
    assert app.folder_config(paths[0])["skip"] == {"skip": ["s1.jpg"], "solve": ["s2.jpg"]}


def test_owner_check_2026_12_06_a_parent_folder_keeps_its_subfolders_after_f5(night):
    """Machine check of 0.3.3 (2026-12-06): a parent folder with no photos of its own listed its subfolders on the
    first load, but after F5 (api/loaded) only "No photos in that folder." showed. api/loaded now names them too."""
    import urllib.request

    url, app, root = night
    code, doc = _tab(url, "api/pick/use", {"path": str(root), "load": True}, "A")
    assert code == 200
    first = {s["name"] for s in doc.get("subfolders") or []}
    rq = urllib.request.Request(url + "api/loaded", headers={**COOKIE, "X-Astro-Tab": "A"})
    with urllib.request.urlopen(rq, timeout=10) as r:
        again = json.loads(r.read())
    assert first and {s["name"] for s in again.get("subfolders") or []} == first, (app.loaded, list(again))


def test_issue_15_an_edit_time_reaches_the_page_as_one(night):
    """The page decides by ``edit_time`` which photo may set the folder's clock, so the server must send it."""
    from PIL import Image

    url, _app, root = night
    for name, taken in (("edited.jpg", False), ("taken.jpg", True)):
        ex = Image.Exif()
        ex[306] = "2026:08:12 23:00:00"
        if taken:
            ex[0x8769] = {36867: "2026:08:12 23:00:00"}
        Image.new("RGB", (32, 24)).save(root / "astro" / name, exif=ex)
    load(url, root / "astro")
    rows = {p["filename"]: p.get("edit_time") for p in _req(url + "api/loaded")["photos"]}
    assert rows["edited.jpg"] is True and rows["taken.jpg"] is None


def test_owner_2026_12_06_shot_settings_reach_the_photo_list(tmp_path):
    """0.5.0 owner "more metrics for sky identification": exposure, ISO, focal length and f-number are read with the
    EXIF, cached, and sent with each photo row (the list's Exposure / ISO / Lens columns sort on them)."""
    from PIL import Image

    from astro_id.sources.local import _capture_exif

    f = tmp_path / "night.jpg"
    ex = Image.Exif()
    ex[0x8769] = {36867: "2026:08:14 22:10:00", 33434: 13.0, 34855: 3200, 37386: 14.0, 33437: 2.8}
    Image.new("RGB", (64, 48)).save(f, "JPEG", exif=ex.tobytes())
    date, gps, exposure, shot = _capture_exif(f)
    assert (date, gps, exposure) == ("2026:08:14 22:10:00", None, 13.0)
    assert shot == {"iso": 3200, "focal_mm": 14.0, "f": 2.8}
    bare = tmp_path / "bare.jpg"
    Image.new("RGB", (8, 8)).save(bare, "JPEG")
    assert _capture_exif(bare) == (None, None, None, {})


# ------------------------------------------------- B-L2 (0.12.12): one solved count ---

def _counts(url: str, root: Path) -> tuple[int, int, int]:
    """(step 3's k after a load, the recents line's k, the parent's subfolder k) for ``root / "astro"``."""
    d = load(url, root / "astro")
    lr = d.get("last_run") or {}
    status = {(r.get("row") or {}).get("path"): (r.get("row") or {}).get("status") for r in lr.get("rows") or []}
    # step 3 (index.html rowInfo / drawSolveBadge): the last run's row word first, else the labels saved beside it
    step3 = sum(1 for p in d["photos"] if (status[p["path"]] != "failed" if p["path"] in status else bool(p.get("sky"))))
    recent = next(x for x in _req(url + "api/recent")["recent"] if x["label"] == "astro")["solved"]
    sub = next(x for x in load(url, root)["subfolders"] if x["name"] == "astro")["solved"]
    return step3, recent, sub


def test_B_L2_a_label_file_without_sky_labels_is_not_solved(night):
    """A sidecar with only status or user tags (plate-solve failed, an old empty one, a tag added by hand) and the
    label file of a RAW whose JPG is the listed photo are not solved photos."""
    url, _app, root = night
    a = root / "astro"
    (a / "s1.jpg.astro-id.json").write_text(json.dumps(LABELS), encoding="utf-8")
    (a / "s2.jpg.astro-id.json").write_text(json.dumps({"tags": ["plate-solve failed"]}), encoding="utf-8")
    (a / "s3.jpg.astro-id.json").write_text(json.dumps({"tags": ["keeper"], "annotations": {}}), encoding="utf-8")
    (a / "s1.arw").write_bytes(b"raw")                   # a RAW twin: the JPG is the listed photo
    (a / "s1.arw.astro-id.json").write_text(json.dumps(LABELS), encoding="utf-8")
    assert _counts(url, root) == (1, 1, 1)


def test_B_L2_a_photo_whose_latest_solve_failed_is_not_counted_by_its_earlier_labels(night, monkeypatch):
    """The 0.12.2 report: recents "solved 9 of 9", step 3 "6 / 9". A re-solve where a photo fails (another speed
    mode, a smaller copy) leaves its earlier labels beside it (a failed frame is never written); step 3 shows the
    latest run, "not solved", and the recents and subfolder counts said solved. All three now say the same, after
    the run, after a reload and after a restart."""
    url, _app, root = night
    fake_session(monkeypatch)
    solve(url, load(url, root / "astro"))
    assert _counts(url, root) == (3, 3, 3)
    fake_session(monkeypatch, outcome=lambda p: result(ok=not p.endswith("s3.jpg")))
    solve(url, load(url, root / "astro"))
    assert sidecar_path(root / "astro" / "s3.jpg").is_file()          # the earlier labels are still beside it
    assert _counts(url, root) == (2, 2, 2)
    server2, url2, app2 = _start([root])                             # a restart: the kept run says the same
    try:
        assert _counts(url2, root) == (2, 2, 2)
    finally:
        server2.shutdown(); server2.server_close(); app2.ctx.close(); app2.ledger.close(); src(app2).store.close()


def test_B_L2_the_sky_source_is_the_annotation_source():
    from astro_id.facet.sync import ANNOTATION_SOURCE
    from astro_id.sources.local import SKY_SOURCE

    assert SKY_SOURCE == ANNOTATION_SOURCE


def test_issue_31_after_a_restart_a_write_on_a_folder_no_longer_open_is_refused_before_it_starts(tree, tmp_path,  # noqa: F811
                                                                                                 monkeypatch):
    """GitHub #31 (0.17.1 GUI check): astro-id restarted while the page stayed open, no F5, then "Solve the N photos
    left": the photos solved but 14 of 18 ended "not saved". The folder had been chosen in the page, and a restart
    keeps only the command-line folders: the engine read the files, every save was refused ("not in Facet (or not
    visible)"). A write naming a photo astro-id no longer has open is now refused before anything starts, with
    words asking for F5; after F5 (the folder loaded again) the same solve saves every photo."""
    night = tmp_path / "night"
    for n in ("s1.jpg", "s2.jpg", "s3.jpg"):
        _img(night / n)

    def stop(s, a):
        s.shutdown(); s.server_close(); a.ctx.close(); a.ledger.close(); src(a).store.close()
    server, url, app = _start([])                                   # astro-id serve: the page chooses the folder
    fake_session(monkeypatch)
    try:
        ps = [p["path"] for p in load(url, night)["photos"]]
        _req(url + "api/solve", {"paths": ps[:1]}); wait_idle(url)  # one photo solved and saved, then a Stop
    finally:
        stop(server, app)
    server2, url2, app2 = _start([])                                # the restart: the page keeps its rows (no F5)
    try:
        for route, body in (("api/save-config", {"paths": ps[1:], "offset": "+00m"}), ("api/solve", {"paths": ps[1:]})):
            code, doc = _err(url2 + route, body)
            assert code == 409 and doc.get("reload") is True, (route, code, doc)
            assert "F5" in doc["error"] and "nothing was started or changed" in doc["error"], doc
        assert not app2.job.running and app2.job.events == []        # no solve started: no "solved, not saved" rows
        assert not sidecar_path(night / "s2.jpg").exists()
        ps2 = [p["path"] for p in load(url2, night)["photos"]]       # F5: the page loads the folder again
        _req(url2 + "api/solve", {"paths": ps2[1:]})
        rows = [e for e in wait_idle(url2)["events"] if e["event"] == "row"]
        assert sorted((Path(e["row"]["path"]).name, e["saved"]) for e in rows) == \
            [("s1.jpg", True), ("s2.jpg", True), ("s3.jpg", True)], rows
    finally:
        stop(server2, app2)


def test_issue_32_undo_removes_the_tags_an_earlier_run_wrote_and_says_so(night, monkeypatch):
    """GitHub #32 (0.17.1 GUI check): a folder whose sidecars an earlier run wrote (another ledger, another computer,
    an older version). Undo said it removed the tags and labels of every photo; after a reload the photos kept their
    tags, only the sky labels were gone. The ledger knew only the tags this run planned. On a local folder the
    sidecar is astro-id's own file (ANNOTATIONS.md): Undo removes every tag and the labels in it, and counts them."""
    url, app, root = night
    folder = root / "astro"
    for n in ("s1.jpg", "s2.jpg", "s3.jpg"):
        sidecar_path(folder / n).write_text(json.dumps(dict(LABELS, tags=["orion", "taurus", "plate-solved"])),
                                            encoding="utf-8")
    fake_session(monkeypatch)                     # this run names Orion only: taurus is the earlier run's
    d = load(url, folder)
    ps = [p["path"] for p in d["photos"]]
    _req(url + "api/solve", {"paths": ps[:2]}); wait_idle(url)   # s3 is never solved here: no ledger row at all
    dry = _req(url + "api/undo", {"paths": ps, "dry_run": True})
    assert (dry["photos"], dry["object_tags"], dry["status_tags"], dry["sky_labels"]) == (3, 6, 3, 3), dry
    out = _req(url + "api/undo", {"paths": ps})
    assert (out["photos"], out["object_tags"], out["status_tags"], out["sky_labels"]) == (3, 6, 3, 3), out
    assert out["not_removed"]["total"] == 0
    for n in ("s1.jpg", "s2.jpg", "s3.jpg"):
        assert not sidecar_path(folder / n).exists(), n             # nothing of astro-id's is left beside the photo
    again = load(url, folder)                                        # the reload the page does
    assert all(p.get("sky") is None for p in again["photos"])
    assert app.ledger.rows(app.ctx.library) == []
    assert _req(url + "api/undo", {"paths": ps, "dry_run": True})["photos"] == 0   # a second undo finds nothing
