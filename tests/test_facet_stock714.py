"""astro-id as an add-on of stock Facet master with #714 (1.0.1), against the MCP stub (tests/fake_facet_mcp.py).

- gps.write is ``set_location`` (filters + ``expected_count``, ``only_missing``, a dry run with a single-use
  ``confirm``); ``set_gps`` stays for older add-on builds; ``features()["gps"]`` is on with either.
- Tags go one ``add_tags`` / ``remove_tags`` call per photo with all its tags (at most 10 per call), not one per tag.
- ``rate_limited`` (30 writes a minute per add-on token) is waited out, so a long save loses nothing.
- An interrupted save leaves intents in the ledger; the next save or undo takes them back, and a tag the user typed
  is never removed.
- The status tool's empty ``server_version`` (stock Facet run from a clone) falls back to ``GET /api/config``.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from astro_id.facet import mcp_client as M
from astro_id.facet import sync as S
from astro_id.facet.client import FacetError, connect
from astro_id.ledger import Ledger
from fake_facet import FakeFacet
from fake_facet_mcp import STOCK_TOOLS, TAGS_CAP
from test_facet_addon import P1, P2, P3, ROOT, TOKEN, photos
from test_facet_model_d import calls, frame


@pytest.fixture()
def stock():
    with FakeFacet(photos(), addon_token=TOKEN, mcp_tools=set(STOCK_TOOLS)) as f:
        yield f


def ctx_for(fake, tmp_path, ledger=None) -> S.SyncContext:
    return S.SyncContext(client=connect(fake.url, token=TOKEN), ledger=ledger or Ledger(tmp_path / "l.sqlite"),
                         addon=True).prepare()


def big_frame(n: int) -> dict:
    """A solved frame naming ``n`` constellation-level objects, each saved as a tag at the default cut."""
    objs = [{"name": f"Object {i}", "tag": f"object {i:02d}", "confidence": 90, "level": 1, "taggable": True}
            for i in range(n)]
    items = [{"id": f"o{i}", "label": f"Object {i}", "group": "constellation", "score": 90, "shape": "point",
              "x": 1, "y": 1} for i in range(n)]
    return {"solved": True, "objects": objs,
            "annotations": {"version": 1, "image": {"width": 10, "height": 10}, "items": items}}


def user_tag(fake, path, tag):
    p = fake.photos[path]
    p["manual_tags"] = sorted(set(p["manual_tags"]) | {tag})
    p.setdefault("tag_created_by", {})[tag] = "user"


# ------------------------------------------------------------- set_location ---

def test_set_location_dry_run_then_confirm_on_stock_facet(stock):
    c = connect(stock.url, token=TOKEN)
    assert c.features()["gps"] is True and "set_gps" not in c.tools()
    d = c.set_location(32.6, -116.3, path_prefix=ROOT, dry_run=True)
    assert (d["changed"], d["skipped"]) == (2, 1)                    # P1 keeps its camera GPS (only_missing)
    assert stock.photos[P2].get("gps_latitude") is None              # a dry run writes nothing
    a = calls(stock, "set_location")
    assert len(a) == 1 and a[0]["dry_run"] is True and a[0]["only_missing"] is True and a[0]["confirm"] is None
    assert a[0]["filters"]["path_prefix"] == ROOT and a[0]["expected_count"] == 3
    assert a[0]["filters"]["hide_bursts"] is False                   # every frame of the folder
    d = c.set_location(32.6, -116.3, path_prefix=ROOT)
    assert (d["changed"], d["skipped"]) == (2, 1)
    real = calls(stock, "set_location")[-1]
    assert real["dry_run"] is False and real["confirm"]               # the dry run's confirm went back
    assert stock.photos[P2]["gps_latitude"] == 32.6 and stock.photos[P1]["gps_latitude"] == 32.5
    d = c.set_location(32.7, -116.4, path_prefix=ROOT, overwrite=True)
    assert d["changed"] == 3 and calls(stock, "set_location")[-1]["only_missing"] is False
    assert stock.photos[P1]["gps_latitude"] == 32.7
    # an album; nothing to change answers without a second call
    n = len(calls(stock, "set_location"))
    d = c.set_location(32.7, -116.4, album_id=1)
    assert d["changed"] == 0 and len(calls(stock, "set_location")) == n + 1
    assert calls(stock, "set_location")[-1]["filters"]["album_id"] == "1"
    assert not calls(stock, "set_gps")


def test_set_gps_stays_for_older_builds_and_gps_feature_needs_either():
    with FakeFacet(photos(), addon_token=TOKEN) as old:          # the add-on branch: set_gps
        c = connect(old.url, token=TOKEN)
        assert c.features()["gps"] is True
        assert c.set_location(32.6, -116.3, path_prefix=ROOT)["changed"] == 2
        assert calls(old, "set_gps") and not calls(old, "set_location")
    with FakeFacet(photos(), addon_token=TOKEN, mcp_tools=set(STOCK_TOOLS) - {"set_location"}) as none:
        c = connect(none.url, token=TOKEN)
        assert c.features()["gps"] is False
        with pytest.raises(FacetError) as e:
            c.set_location(1.0, 2.0, path_prefix=ROOT)
        assert e.value.code == "forbidden_level"


def test_set_location_empty_folder_writes_nothing(stock):
    c = connect(stock.url, token=TOKEN)
    assert c.set_location(1.0, 2.0, path_prefix="//nas/none")["changed"] == 0
    assert not calls(stock, "set_location")


# ------------------------------------------------------------- tag batching ---

def test_one_add_tags_call_per_photo_and_at_most_ten_tags(stock, tmp_path):
    ctx = ctx_for(stock, tmp_path)
    S.apply_results(ctx, {P1: big_frame(14), P2: frame(), P3: frame(solved=False)})
    adds = calls(stock, "add_tags")
    assert all(len(a["tags"]) <= TAGS_CAP for a in adds)
    by_photo: dict = {}
    for a in adds:
        for p in a["paths"]:
            by_photo.setdefault(p, []).append(a["tags"])
    # P1: plate-solved + 14 objects = 15 tags in two calls; P2 and P3 one call each
    assert len(by_photo[P1]) == 2 and len(by_photo[P2]) == 1 and len(by_photo[P3]) == 1
    assert sum(len(t) for t in by_photo[P1]) == 15
    assert len(adds) == 4                                            # was one call per distinct tag (17)
    row = ctx.ledger.get(ctx.library, P1)
    assert len(row["tags"]) == 15 and ctx.ledger.pending_paths(ctx.library) == []
    out = S.undo(ctx)
    removes = calls(stock, "remove_tags")
    assert all(len(r["tags"]) <= TAGS_CAP for r in removes) and len(removes) == 4
    assert out["photos"] == 3 and stock.photos[P1]["manual_tags"] == [] and stock.photos[P2]["manual_tags"] == ["night"]


def test_photos_with_the_same_tags_share_one_call(stock, tmp_path):
    ctx = ctx_for(stock, tmp_path)
    S.apply_results(ctx, {P1: frame(solved=False), P3: frame(solved=False)})
    adds = calls(stock, "add_tags")
    assert len(adds) == 1 and sorted(adds[0]["paths"]) == sorted([P1, P3]) and adds[0]["tags"] == ["plate-solve failed"]


# ------------------------------------------------------------- rate limit ---

def test_rate_limit_is_waited_out_and_nothing_is_lost(stock, tmp_path, monkeypatch):
    waits = []
    ctx = ctx_for(stock, tmp_path)
    ctx.client._sleep = waits.append
    stock.rate_limit = [50.0, 40.0, 30.0, 20.0, 10.0]      # more refusals in a row than the old 3 retries
    S.apply_results(ctx, {P1: frame(), P2: frame()})
    assert waits == [50.0, 40.0, 30.0, 20.0, 10.0]
    assert "plate-solved" in stock.photos[P1]["manual_tags"] and "plate-solved" in stock.photos[P2]["manual_tags"]
    assert ctx.ledger.get(ctx.library, P1)["tags"] and ctx.ledger.get(ctx.library, P2)["tags"]


def test_rate_limit_gives_up_after_the_wait_budget():
    waits = []
    c = M.McpFacetClient("http://127.0.0.1:9", token=TOKEN, sleep=waits.append)
    refusal = '{"ok": false, "error": "rate_limited", "message": "slow down", "retry_after_s": 60}'
    c._session = lambda op: SimpleNamespace(content=[SimpleNamespace(type="text", text=refusal)])
    with pytest.raises(FacetError) as e:
        c.call("add_tags", {"tags": ["x"], "paths": [P1]})
    assert e.value.code == "rate_limited" and sum(waits) == M.RATE_WAIT_BUDGET_S and max(waits) == 60.0


# ------------------------------------------------------------- interrupted runs ---

def _interrupted_save(fake, ctx, results):
    """A save that stops after its writes and before any photo is recorded (the process killed)."""
    real_record, real_settle = ctx.ledger.record, ctx.ledger.settle
    ctx.ledger.record = lambda *a, **k: None
    ctx.ledger.settle = lambda *a, **k: None
    try:
        S.apply_results(ctx, results)
    finally:
        ctx.ledger.record, ctx.ledger.settle = real_record, real_settle


def test_undo_after_an_interrupted_save_removes_only_astro_ids_tags(stock, tmp_path):
    user_tag(stock, P1, "orion")                          # typed by the user before the save
    user_tag(stock, P1, "my trip")
    ctx = ctx_for(stock, tmp_path)
    _interrupted_save(stock, ctx, {P1: frame(), P2: frame(solved=False)})
    assert ctx.ledger.rows(ctx.library) == []             # nothing recorded ...
    assert sorted(ctx.ledger.pending_paths(ctx.library)) == sorted([P1, P2])   # ... but the intents are on disk
    assert "plate-solved" in stock.photos[P1]["manual_tags"] and (P1, "astro-id") in stock.annotations
    out = S.undo(ctx)
    assert stock.photos[P1]["manual_tags"] == ["my trip", "orion"]       # the user's tags survive
    assert stock.photos[P2]["manual_tags"] == ["night"]
    assert (P1, "astro-id") not in stock.annotations                    # the sky labels it stored go too
    assert out["status_tags"] == 2 and out["sky_labels"] == 1 and out["not_removed"]["total"] == 0
    assert ctx.ledger.rows(ctx.library) == [] and ctx.ledger.pending_paths(ctx.library) == []
    removed = {t for r in calls(stock, "remove_tags") for t in r["tags"]}
    assert "orion" not in removed and "my trip" not in removed


def test_next_save_takes_back_what_an_interrupted_save_wrote(stock, tmp_path):
    user_tag(stock, P1, "orion")
    ctx = ctx_for(stock, tmp_path)
    _interrupted_save(stock, ctx, {P1: big_frame(3)})
    written = set(stock.photos[P1]["manual_tags"]) - {"orion"}
    reports = S.apply_results(ctx, {P1: frame()})                   # the next save of the same photo
    rep = reports[0]
    assert set(rep["recovered"]) == written
    assert set(rep["removed"]) == written - {"plate-solved"}        # the old objects go, plate-solved stays
    assert stock.photos[P1]["manual_tags"] == ["orion", "plate-solved"]
    assert ctx.ledger.get(ctx.library, P1)["tags"] == ["plate-solved"] and ctx.ledger.pending_paths(ctx.library) == []
    S.undo(ctx)
    assert stock.photos[P1]["manual_tags"] == ["orion"]


def test_a_pending_tag_facet_does_not_hold_is_dropped(stock, tmp_path):
    ctx = ctx_for(stock, tmp_path)
    ctx.ledger.intend(ctx.library, [P2], ["plate-solved"], annotation=True)   # the write never landed
    out = S.undo(ctx)
    assert stock.photos[P2]["manual_tags"] == ["night"] and out["status_tags"] == 0
    assert not calls(stock, "remove_tags") and not calls(stock, "clear_annotations")
    assert ctx.ledger.pending_paths(ctx.library) == [] and ctx.ledger.rows(ctx.library) == []


def test_intent_is_written_before_each_add(stock, tmp_path):
    ctx = ctx_for(stock, tmp_path)
    seen = []
    real = ctx.client.add_tags

    def check(tags, paths, plugin=False):
        seen.append({p: ctx.ledger.pending(ctx.library, p) for p in paths})
        return real(tags, paths, plugin=plugin)
    ctx.client.add_tags = check
    S.apply_results(ctx, {P1: big_frame(12)})                       # 13 tags: two add_tags calls
    adds = calls(stock, "add_tags")
    assert len(adds) == 2 and len(seen) == 1         # the photo's whole tag set is on disk before its first call
    assert set(seen[0][P1]["tags"]) == {t for a in adds for t in a["tags"]} == set(stock.photos[P1]["manual_tags"])
    assert ctx.ledger.pending(ctx.library, P1) is None              # settled once recorded


def test_an_intent_for_a_photo_facet_no_longer_holds_is_dropped(stock, tmp_path):
    ctx = ctx_for(stock, tmp_path)
    gone = ROOT + "/GONE.JPG"
    ctx.ledger.intend(ctx.library, [gone], ["plate-solved"], annotation=True)
    assert S.undo(ctx, dry_run=True)["errors"] == 0 and ctx.ledger.pending_paths(ctx.library) == [gone]
    out = S.undo(ctx)
    assert out["errors"] == 0 and ctx.ledger.pending_paths(ctx.library) == []


def test_ledger_intents_survive_a_reopen(tmp_path):
    with Ledger(tmp_path / "l.sqlite") as led:
        led.intend("lib", ["/a.jpg"], ["x", "y"])
        led.intend("lib", ["/a.jpg"], ["z"], annotation=True)
    with Ledger(tmp_path / "l.sqlite") as led:
        assert led.pending("lib", "/a.jpg") == {"tags": ["x", "y", "z"], "annotation": True}
        assert led.known_paths("lib") == set()                       # an intent is not a recorded photo
        led.settle("lib", "/a.jpg", keep_annotation=True)
        assert led.pending("lib", "/a.jpg") == {"tags": [], "annotation": True}
        led.forget("lib", "/a.jpg")
        assert led.pending("lib", "/a.jpg") is None


# ------------------------------------------------------------- version + CLI ---

def test_server_version_falls_back_to_api_config(stock):
    stock.status_version = ""                    # stock Facet from a clone: its MCP status says ""
    stock.version = "1.35.0"
    c = connect(stock.url, token=TOKEN)
    assert c.server_version() == "1.35.0"
    cfg = [x for x in stock.calls if x[1] == "/api/config"]
    assert cfg                                    # asked once, without the add-on token (it is refused on /api)
    stock.version = "0.0.0"                       # Facet's own "unknown"
    assert connect(stock.url, token=TOKEN).server_version() == "unknown"


def test_cli_undo_uses_the_panels_undo(stock, tmp_path, monkeypatch, capsys):
    user_tag(stock, P1, "orion")
    led = tmp_path / "l.sqlite"
    ctx = ctx_for(stock, tmp_path, Ledger(led))
    _interrupted_save(stock, ctx, {P1: frame()})
    ctx.ledger.close()
    monkeypatch.setenv("FACET_URL", stock.url)
    monkeypatch.setenv("FACET_TOKEN", TOKEN)
    from astro_id import cli
    assert cli.main(["facet", "undo", "--ledger", str(led), "--path-prefix", ROOT]) == 0
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    rep = next(x for x in lines if x.get("path") == P1)
    assert "plate-solved" in rep["remove"] and rep["annotation"] == "deleted"
    assert lines[-1]["status_tags"] == 1 and lines[-1]["errors"] == 0
    assert stock.photos[P1]["manual_tags"] == ["orion"]
