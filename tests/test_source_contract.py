"""One contract every PhotoSource must pass (astro_id/sources/base.py: CORE / OPTIONAL / feature_on).

Sources are built by the factories in :data:`SOURCES` (the fixture factory registry). Each factory is a context
manager that yields an :class:`Env`: the live source plus the photos it serves, and ``reopen()`` for a second source
on the same data. Today: FacetClient against fake_facet, McpFacetClient against fake_facet_mcp.

ADDING A SOURCE (one line): once ``astro_id/sources/local.py`` merges, write ``local_env`` below (the stub is
already here, skipped through ``importorskip``) and it is picked up by every test in this file.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable

import pytest

from astro_id.facet.client import FacetClient, connect
from astro_id.sources import CORE, FacetError, feature_on, missing
from fake_facet import FakeFacet
from fake_facet_mcp import ANNOTATION_TOOLS, ASTRO_TOOLS
from test_facet_addon import P1, P2, P3, ROOT, TOKEN, photos

PAYLOAD = {"version": 1, "title": "Night sky", "image": {"width": 100, "height": 80}, "groups": [], "items": []}
GONE = ROOT + "/does-not-exist.jpg"


@dataclass
class Env:
    name: str
    source: object
    paths: list[str]          # every photo, date order
    folder: str               # path_prefix covering all of them
    gps_missing: list[str]    # photos without a location, inside `folder`
    gps_set: list[str]        # photos with a location
    album_id: int | None      # an album holding exactly `album_members` (None = source has no albums)
    album_members: list[str]
    reopen: Callable[[], object]    # a second source on the same data (persistence checks)
    fake: object = None             # the fake server, for sources that have one
    category: tuple | None = None   # (category, [paths]) filter expectation, None = source has no categories


# ------------------------------------------------------------------ factory registry ---------------------------
@contextmanager
def facet_api_env(tmp_path, *, annotations=True):
    with FakeFacet(photos(), annotations_put=annotations, annotations_read=annotations) as f:
        def make():
            return FacetClient(f.url, edition_password="pw")
        yield Env("facet-api", make(), [P1, P2, P3], ROOT, [P2, P3], [P1], 1, [P1], make, f,
                  ("landscape", [P3]))


@contextmanager
def facet_mcp_env(tmp_path, *, annotations=True):
    tools = ASTRO_TOOLS | (ANNOTATION_TOOLS if annotations else frozenset())
    with FakeFacet(photos(), addon_token=TOKEN, mcp_tools=tools) as f:
        def make():
            return connect(f.url, token=TOKEN)
        yield Env("facet-mcp", make(), [P1, P2, P3], ROOT, [P2, P3], [P1], 1, [P1], make, f,
                  ("landscape", [P3]))


@contextmanager
def local_env(tmp_path, *, annotations=True):
    """LocalSource over three generated tiny images: ``a`` (with a site, in a sub folder that has its own
    astro-id.json), ``b`` and ``c`` (no site), and an album holding ``a``. The source always has annotations."""
    import json

    from PIL import Image

    from astro_id.sources.local import LocalSource

    # A location is one per folder (its own astro-id.json, never a parent's or a subfolder's), so one folder
    # holding every photo starts with none set, and an album that sets one covers the whole folder.
    folder = tmp_path / "lib"
    folder.mkdir(parents=True)
    for rel in ("a.jpg", "b.jpg", "c.jpg"):
        Image.new("RGB", (64, 48), (20, 20, 40)).save(folder / rel)
    db = tmp_path / "state" / "local-library.sqlite"

    def make():
        return LocalSource([folder], db_path=db)

    src = make()
    pa, pb, pc = (src_path.resolve().as_posix() for src_path in (folder / "a.jpg", folder / "b.jpg",
                                                                  folder / "c.jpg"))
    aid = src.create_album("Contract album", [pa, pb, pc])
    try:
        yield Env("local", src, [pa, pb, pc], folder.resolve().as_posix(), [pa, pb, pc], [], aid, [pa, pb, pc],
                  make, None, None)
    finally:
        src.store.close()


SOURCES: dict[str, Callable] = {
    "facet-api": facet_api_env,
    "facet-mcp": facet_mcp_env,
    "local": local_env,                     # <- the one line that adds LocalSource
}


@pytest.fixture(params=list(SOURCES))
def env(request, tmp_path):
    with SOURCES[request.param](tmp_path) as e:
        yield e


@pytest.fixture(params=list(SOURCES))
def env_no_annotations(request, tmp_path):
    with SOURCES[request.param](tmp_path, annotations=False) as e:
        yield e


def tags_on(env):
    if not feature_on(env.source.features(), "tags"):
        pytest.skip("tags off")


# ------------------------------------------------------------------ protocol and shapes ------------------------
def test_meets_the_protocol(env):
    s = env.source
    feats = s.features()
    assert missing(s, feats) == []
    for n in CORE:
        assert hasattr(s, n), n
    assert isinstance(s.kind, str) and s.kind and isinstance(s.name, str) and s.name
    assert isinstance(s.key, str) and s.key and isinstance(s.url, str) and isinstance(s.can_write, bool)
    assert s.server_version() is None or isinstance(s.server_version(), str)
    for k, v in feats.items():
        assert isinstance(v, (bool, list)), k            # facet_features is the one list
    with s.job() as j:
        assert j is not None


def test_list_photos_rows(env):
    s = env.source
    rows = s.list_photos()
    assert [r["path"] for r in rows] == env.paths
    for r in rows:
        assert isinstance(r["path"], str) and r["path"]
        assert isinstance(r.get("filename"), str)
        assert "date_taken" in r
    assert [r["path"] for r in s.list_photos(path_prefix=env.folder)] == env.paths
    assert s.list_photos(path_prefix=env.folder + "/nowhere") == []
    assert len(s.list_photos(limit=2)) == 2
    if env.category:
        assert [r["path"] for r in s.list_photos(category=env.category[0])] == env.category[1]
    if env.album_id is not None:
        assert [r["path"] for r in s.list_photos(album_id=env.album_id)] == env.album_members


def test_photo_shape_and_missing(env):
    s = env.source
    p = s.photo(env.paths[0])
    assert p["path"] == env.paths[0] and isinstance(p["filename"], str)
    assert isinstance(p.get("manual_tags", []), list)
    assert s.photo(GONE) is None


def test_thumbnail(env):
    data, ctype = env.source.thumbnail(env.paths[0])
    assert isinstance(data, bytes) and data and ctype.startswith("image/")
    data2, _ = env.source.thumbnail(env.paths[0], 128)
    assert isinstance(data2, bytes) and data2


def test_thumbnail_unknown_photo_is_facet_error(env):
    with pytest.raises(FacetError):
        env.source.thumbnail(GONE)


def test_photo_page_url(env):
    u = env.source.photo_page_url(env.paths[0])
    assert u is None or (isinstance(u, str) and u)


def test_albums_shape(env):
    s = env.source
    if not feature_on(s.features(), "albums"):
        pytest.skip("source has no albums")
    rows = s.albums()
    assert isinstance(rows, list) and rows
    for a in rows:
        assert "id" in a and isinstance(a["name"], str)
    assert env.album_id in [a["id"] for a in rows]


# ------------------------------------------------------------------ tags ---------------------------------------
def test_tag_add_remove_idempotent(env):
    tags_on(env)
    s, two = env.source, env.paths[:2]
    assert s.batch_add_tag("contract-x", two) == 2
    assert s.batch_add_tag("contract-x", two) == 0                       # second add changes nothing
    assert all("contract-x" in (s.photo(p).get("manual_tags") or []) for p in two)
    assert [r["path"] for r in s.list_photos(tag="contract-x")] == two
    out = s.batch_remove_tag("contract-x", two)
    assert out["affected"] == 2 and out["skipped_foreign"] == 0
    assert s.batch_remove_tag("contract-x", two) == {"affected": 0, "skipped_foreign": 0}
    assert s.list_photos(tag="contract-x") == []


def test_delete_tag_returns_whether_it_removed(env):
    tags_on(env)
    s, p = env.source, env.paths[0]
    assert s.batch_add_tag("contract-y", [p]) == 1
    assert s.delete_tag(p, "contract-y") is True
    assert s.delete_tag(p, "contract-y") is False


def test_tag_on_unknown_photo_changes_nothing(env):
    tags_on(env)
    assert env.source.batch_add_tag("contract-z", [GONE]) == 0


# ------------------------------------------------------------------ annotations --------------------------------
def test_annotation_round_trip(env):
    s, p = env.source, env.paths[0]
    feats = s.features()
    if not (feature_on(feats, "annotations_put") and feature_on(feats, "annotations_read")):
        pytest.skip("annotations off")
    assert s.annotations(p) == []
    s.put_annotation(p, "astro-id", PAYLOAD)
    got = s.annotations(p)
    assert [a["source"] for a in got] == ["astro-id"] and got[0]["payload"] == PAYLOAD
    s.put_annotation(p, "astro-id", {**PAYLOAD, "title": "again"})      # overwrite, still one overlay
    assert [a["payload"]["title"] for a in s.annotations(p)] == ["again"]
    assert [a["source"] for a in env.reopen().annotations(p)] == ["astro-id"]       # stored, not cached
    assert s.annotations(env.paths[1]) == []
    assert s.delete_annotation(p, "astro-id") is True
    assert s.annotations(p) == []
    assert s.delete_annotation(p, "astro-id") is False                   # idempotent


def test_annotation_feature_off(env_no_annotations):
    e = env_no_annotations
    s = e.source
    feats = s.features()
    if feature_on(feats, "annotations_put"):
        pytest.skip("this source always has annotations")
    assert not feature_on(feats, "annotations_read")
    assert not feature_on(feats, "annotations_batch") and not feature_on(feats, "annotation_summary")
    assert missing(s, feats) == []                       # the off group need not have its methods
    with pytest.raises(FacetError):                      # a caller that ignores the gate gets FacetError, not a crash
        s.put_annotation(e.paths[0], "astro-id", PAYLOAD)


def test_feature_off_does_not_hide_core(env_no_annotations):
    e = env_no_annotations
    assert [r["path"] for r in e.source.list_photos()] == e.paths
    assert e.source.photo(e.paths[0])["path"] == e.paths[0]


# ------------------------------------------------------------------ set_location -------------------------------
def loc(s, p):
    r = s.photo(p)
    return (r.get("gps_latitude"), r.get("gps_longitude"))


def test_set_location_scope_rules(env):
    s = env.source
    with pytest.raises(ValueError):
        s.set_location(1.0, 2.0)                                         # neither
    with pytest.raises(ValueError):
        s.set_location(1.0, 2.0, path_prefix=env.folder, album_id=env.album_id or 1)   # both


def test_set_location_dry_run_changes_nothing(env):
    s = env.source
    before = {p: loc(s, p) for p in env.paths}
    r = s.set_location(10.5, -20.25, path_prefix=env.folder, dry_run=True)
    assert r["changed"] == len(env.gps_missing) and r["skipped"] == len(env.gps_set)
    assert {p: loc(s, p) for p in env.paths} == before


def test_set_location_fills_missing_only_then_overwrite(env):
    s = env.source
    kept = {p: loc(s, p) for p in env.gps_set}
    r = s.set_location(10.5, -20.25, path_prefix=env.folder)
    assert r["changed"] == len(env.gps_missing)
    assert all(loc(s, p) == (10.5, -20.25) for p in env.gps_missing)
    assert {p: loc(s, p) for p in env.gps_set} == kept                  # existing location kept
    assert s.set_location(10.5, -20.25, path_prefix=env.folder)["changed"] == 0     # idempotent
    r = s.set_location(1.5, 2.5, path_prefix=env.folder, overwrite=True)
    assert r["changed"] == len(env.paths)
    assert all(loc(s, p) == (1.5, 2.5) for p in env.paths)


def test_set_location_album_scope(env):
    s = env.source
    if env.album_id is None or not feature_on(s.features(), "albums"):
        pytest.skip("source has no albums")
    r = s.set_location(7.0, 8.0, album_id=env.album_id, overwrite=True)
    assert r["changed"] == len(env.album_members)
    assert all(loc(s, p) == (7.0, 8.0) for p in env.album_members)
    assert all(loc(s, p) != (7.0, 8.0) for p in env.paths if p not in env.album_members)


# ------------------------------------------------------------------ errors -------------------------------------
def test_unreachable_source_raises_facet_error():
    c = FacetClient("http://127.0.0.1:9", edition_password="pw", timeout=2)
    with pytest.raises(FacetError):
        c.list_photos()


# ------------------------------------------------------------------ LocalSource sync round trip (skeleton) -----
def test_local_sync_round_trip_skeleton(tmp_path):
    """save -> re-read from a fresh source -> undo, against LocalSource. Skips until it exists; then replace the
    TODO with the real SyncContext calls (tests/test_facet_sync*.py patterns)."""
    pytest.importorskip("astro_id.sources.local")
    with local_env(tmp_path) as e:
        s, p = e.source, e.paths[0]
        s.put_annotation(p, "astro-id", PAYLOAD)                                   # save
        assert [a["payload"] for a in e.reopen().annotations(p)] == [PAYLOAD]      # survives a new source
        s.batch_add_tag("astro:moon", [p])
        assert "astro:moon" in (e.reopen().photo(p).get("manual_tags") or [])
        # TODO(sync): run astro_id.facet.sync.SyncContext(client=s, ledger=Ledger(tmp_path / "l.sqlite")).prepare()
        # on this photo, assert the ledger row, then undo and assert tags and the overlay are gone.
        s.batch_remove_tag("astro:moon", [p])                                       # undo
        s.delete_annotation(p, "astro-id")
        assert e.reopen().annotations(p) == []
        assert "astro:moon" not in (e.reopen().photo(p).get("manual_tags") or [])
