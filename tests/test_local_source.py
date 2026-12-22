"""LocalSource + LocalStore: sidecars, index rebuild, albums, recents, path safety (tmp folders, examples/ frames)."""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image

from astro_id.sources import missing
from astro_id.sources import local as L
from astro_id.sources.base import FacetError
from astro_id.sources.local import LocalSource, normalize_path
from astro_id.sources.localstore import LIBRARY, RECENT_CAP, LocalStore, open_ledger, sidecar_path
from conftest import read_cfg

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
FRAMES = sorted(EXAMPLES.glob("0*.jpg"))


@pytest.fixture()
def lib(tmp_path):
    """A folder with two example frames (copied) and the path of a database in tmp."""
    folder = tmp_path / "shots"
    (folder / "sub").mkdir(parents=True)
    a = folder / "a.jpg"
    b = folder / "sub" / "b.jpg"
    shutil.copy(FRAMES[0], a)
    shutil.copy(FRAMES[1], b)
    return folder, a, b, tmp_path / "state" / "local-library.sqlite"


def src(db, *folders):
    return LocalSource(list(folders), db_path=db)


def test_protocol_and_features(lib):
    folder, _, _, db = lib
    s = src(db, folder)
    assert missing(s) == []
    f = s.features()
    assert f["standalone"] is True and f["albums"] is True and f["annotations_batch"] is False
    assert s.key == LIBRARY == "local" and s.photo_page_url("x") is None and s.url == ""


def test_listing_rows(lib):
    folder, a, b, db = lib
    (folder / "notes.txt").write_text("x")
    s = src(db, folder)
    rows = s.list_photos(path_prefix=str(folder))
    assert [r["filename"] for r in rows] == ["a.jpg"]                  # sub/b.jpg: subfolders are never loaded
    assert [r["filename"] for r in s.list_photos(path_prefix=str(folder / "sub"))] == ["b.jpg"]
    r = rows[0]
    assert r["category"] == "astro" and r["tags"] == [] and r["manual_tags"] == []
    assert r["path"] == a.resolve().as_posix() and "\\" not in r["path"]
    assert len(s.list_photos(path_prefix=str(folder), limit=1)) == 1
    assert s.list_photos(path_prefix=str(folder), category="landscape") == []
    assert s.photo(r["path"])["filename"] == "a.jpg" and s.photo(str(folder / "none.jpg")) is None


def test_thumbnail_and_cache(lib):
    folder, a, _, db = lib
    s = src(db, folder)
    data, ctype = s.thumbnail(str(a), 100)
    assert ctype == "image/jpeg" and data[:2] == b"\xff\xd8"
    with Image.open(io.BytesIO(data)) as im:
        assert max(im.size) == 100
    assert len(list((db.parent / "thumbs").glob("*.jpg"))) == 1
    assert s.thumbnail(str(a), 100)[0] == data
    with Image.open(io.BytesIO(s.thumbnail(str(a), 5000)[0])) as im:
        assert max(im.size) <= L.THUMB_MAX
    (folder / "x.txt").write_text("hi")
    with pytest.raises(FacetError) as e:
        s.thumbnail(str(folder / "x.txt"))
    assert e.value.status == 415


def test_tags_and_annotations_write_sidecar(lib):
    folder, a, b, db = lib
    s = src(db, folder)
    pa = a.resolve().as_posix()
    assert s.batch_add_tag("M42", [str(a), str(b)]) == 2
    assert s.batch_add_tag("M42", [str(a)]) == 0                    # idempotent
    doc = json.loads(sidecar_path(a).read_text(encoding="utf-8"))
    assert doc["tags"] == ["M42"] and doc["version"] == 1
    assert s.photo(pa)["manual_tags"] == ["M42"]
    assert [r["filename"] for r in s.list_photos(path_prefix=str(folder), tag="M42")] == ["a.jpg"]
    payload = {"source": "astro-id", "version": 1, "items": []}
    s.put_annotation(pa, "astro-id", payload)
    assert s.annotations(pa) == [{"source": "astro-id", "payload": payload}]
    assert json.loads(sidecar_path(a).read_text(encoding="utf-8"))["annotations"]["astro-id"] == payload
    assert s.delete_annotation(pa, "astro-id") is True and s.delete_annotation(pa, "astro-id") is False
    assert s.batch_remove_tag("M42", [str(a), str(b)]) == {"affected": 2, "skipped_foreign": 0}
    assert not sidecar_path(a).exists()                              # an empty sidecar is removed
    assert s.delete_tag(pa, "M42") is False


def test_sidecar_survives_deleted_db(lib, tmp_path):
    folder, a, b, db = lib
    s = src(db, folder)
    s.batch_add_tag("Orion", [str(a)])
    s.put_annotation(a.resolve().as_posix(), "astro-id", {"items": [1]})
    s.store.close()
    shutil.rmtree(db.parent)                                         # the whole database folder is lost
    s2 = LocalSource([folder], db_path=tmp_path / "other" / "x.sqlite")
    rows = s2.list_photos(path_prefix=str(folder))
    assert rows[0]["manual_tags"] == ["Orion"]
    assert s2.annotations(rows[0]["path"])[0]["payload"] == {"items": [1]}


def test_index_follows_edited_sidecar(lib):
    folder, a, _, db = lib
    s = src(db, folder)
    s.batch_add_tag("one", [str(a)])
    s.list_photos()
    sc = sidecar_path(a)
    sc.write_text(json.dumps({"version": 1, "tags": ["two"], "annotations": {}}), encoding="utf-8")
    st = sc.stat()
    os.utime(sc, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000))
    assert s.photo(str(a))["manual_tags"] == ["two"]
    sc.unlink()
    assert s.photo(str(a))["manual_tags"] == []


def test_read_only_folder(lib, monkeypatch):
    folder, a, b, db = lib
    s = src(db, folder)
    assert s.can_write is True

    def refuse(*a_, **k):
        raise PermissionError("read-only")

    monkeypatch.setattr("astro_id.sources.localstore.os.replace", refuse)
    with pytest.raises(FacetError) as e:
        s.batch_add_tag("x", [str(a)])
    assert e.value.status == 403 and "read-only" in str(e.value)
    assert not sidecar_path(a).exists() and not list(folder.glob(".*.tmp"))        # nothing half written
    assert s.photo(str(a))["manual_tags"] == []                                    # reads still work
    with pytest.raises(FacetError) as e:
        s.set_location(1.0, 2.0, path_prefix=str(folder))
    assert e.value.status == 403
    monkeypatch.setattr(L, "_dir_writable", lambda d: False)
    assert s.can_write is False


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="needs POSIX permissions")
def test_read_only_folder_real_permissions(lib):
    folder, a, _, db = lib
    s = src(db, folder)
    folder.chmod(0o555)
    try:
        assert s.can_write is False
        with pytest.raises(FacetError) as e:
            s.batch_add_tag("x", [str(a)])
        assert e.value.status == 403
    finally:
        folder.chmod(0o755)


def test_albums_and_recents_survive_restart(lib):
    folder, a, b, db = lib
    s = src(db, folder)
    aid = s.create_album("Winter", [str(folder / "sub"), str(a)])
    s.save_album_setup(aid, {"offset": "+1h"})
    for i in range(RECENT_CAP + 5):
        s.add_recent(f"load {i}", "folder", {"path_prefix": f"/x/{i}"}, i)
    s.add_recent("again", "folder", {"path_prefix": "/x/10"}, 1)       # same scope: moves up, no duplicate
    s.store.close()
    s2 = LocalSource(db_path=db)                                      # a new process: no folder granted yet
    assert s2.list_photos(album_id=aid) == []                         # album items outside the roots are skipped
    s2.allow_root(folder)
    assert s2.albums()[0]["name"] == "Winter" and s2.albums()[0]["photo_count"] == 2
    assert s2.album_setup(aid) == {"offset": "+1h"}
    assert [r["filename"] for r in s2.list_photos(album_id=aid)] == ["a.jpg", "b.jpg"]
    rec = s2.recent_loads()
    assert len(rec) == RECENT_CAP and rec[0]["label"] == "again" and rec[0]["scope"] == {"path_prefix": "/x/10"}
    assert sum(1 for r in rec if r["scope"] == {"path_prefix": "/x/10"}) == 1
    assert rec[1]["label"] == f"load {RECENT_CAP + 4}"
    assert s2.rename_album(aid, "Summer") and s2.albums()[0]["name"] == "Summer"
    with pytest.raises(FacetError):
        s2.create_album("summer")
    assert s2.remove_from_album(aid, [str(a)]) == 1 and s2.albums()[0]["photo_count"] == 1
    assert s2.delete_album(aid) and s2.albums() == []
    with pytest.raises(FacetError) as e:
        s2.list_photos(album_id=aid)
    assert e.value.status == 404


def test_path_escape_refused(lib, tmp_path):
    folder, a, _, db = lib
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    shutil.copy(FRAMES[2], outside / "c.jpg")
    s = src(db, folder)
    for bad in (outside / "c.jpg", folder / ".." / "elsewhere" / "c.jpg", tmp_path):
        assert s.photo(str(bad)) is None
        for call in (lambda p: s.thumbnail(str(p)), lambda p: s.batch_add_tag("t", [str(p)]),
                     lambda p: s.put_annotation(str(p), "x", {}), lambda p: s.annotations(str(p))):
            with pytest.raises(FacetError) as e:
                call(bad)
            assert e.value.status == 403
    with pytest.raises(FacetError):
        s.add_to_album(s.create_album("x"), [str(outside)])
    with pytest.raises(FacetError):
        s.set_location(1.0, 2.0, path_prefix=str(outside))
    assert not (outside / "c.jpg.astro-id.json").exists()
    assert s.batch_add_tag("t", [str(folder / "missing.jpg")]) == 0       # a missing photo changes nothing
    with pytest.raises(FacetError) as e:
        s.list_photos(path_prefix=str(tmp_path / "missing"))              # outside: refused, not "not found"
    assert e.value.status == 403
    assert s.list_photos(path_prefix=str(folder / "missing")) == []        # inside a granted root, but gone


def test_symlink_out_of_folder_refused(lib, tmp_path):
    folder, _, _, db = lib
    outside = tmp_path / "out"
    outside.mkdir()
    shutil.copy(FRAMES[2], outside / "c.jpg")
    link = folder / "link.jpg"
    try:
        link.symlink_to(outside / "c.jpg")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    s = src(db, folder)
    assert "link.jpg" not in [r["filename"] for r in s.list_photos()]
    with pytest.raises(FacetError) as e:
        s.thumbnail(str(link))
    assert e.value.status == 403


def test_normalize_path_windows_forms():
    assert normalize_path("C:\\Users\\me\\Pics\\") == "C:/Users/me/Pics"
    assert normalize_path("C:/a//b\\c") == "C:/a/b/c"
    assert normalize_path("C:\\") == "C:/"
    assert normalize_path("\\\\host\\share\\a\\b") == "//host/share/a/b"
    assert normalize_path("\\\\?\\C:\\a") == "C:/a"
    assert normalize_path("\\\\?\\UNC\\host\\share\\a") == "//host/share/a"
    assert normalize_path("/home/x/") == "/home/x"
    for bad in ("", "  ", "a\0b"):
        with pytest.raises(ValueError):
            normalize_path(bad)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows spellings of a real path")
def test_windows_spellings_reach_the_same_photo(lib):
    folder, a, _, db = lib
    s = src(db, folder)
    pa = a.resolve().as_posix()
    for spelling in (str(a), str(a).replace("\\", "/"), "\\\\?\\" + str(a)):
        assert s.photo(spelling)["path"] == pa
    assert s.list_photos(path_prefix=str(folder) + "\\")[0]["path"] == pa


def test_set_location_writes_folder_site(lib):
    folder, a, b, db = lib
    s = src(db, folder)
    (folder / "astro-id.json").write_text(json.dumps({"timezone": "UTC", "site": {"name": "Spot", "lat": 1, "lon": 2,
                                                                                 "elev_m": 9}}), encoding="utf-8")
    r = s.set_location(10.5, 20.5, path_prefix=str(folder))
    assert r["changed"] == 0 and r["skipped"] == 1 and r["scope"] == {"path_prefix": str(folder)}   # a only
    assert read_cfg(folder / "astro-id.json")["site"]["lat"] == 1
    r = s.set_location(10.5, 20.5, path_prefix=str(folder), overwrite=True, dry_run=True)
    assert r["changed"] == 1 and r["dry_run"] is True
    assert read_cfg(folder / "astro-id.json")["site"]["lat"] == 1
    r = s.set_location(10.5, 20.5, path_prefix=str(folder), overwrite=True)
    cfg = read_cfg(folder / "astro-id.json")
    assert r["changed"] == 1 and cfg["site"] == {"name": "Spot", "lat": 10.5, "lon": 20.5} and cfg["timezone"] == "UTC"
    sub = folder / "sub"
    assert not (sub / "astro-id.toml").exists()                       # the subfolder is not part of the folder
    assert s.photo(str(b))["gps_latitude"] is None                    # and the parent's file never applies to it
    (folder / "astro-id.toml").unlink()                               # 0.13.0: the save wrote the TOML (JSON -> .bak)
    aid = s.create_album("A", [str(sub)])
    assert s.set_location(3.0, 4.0, album_id=aid)["changed"] == 1
    assert read_cfg(sub / "astro-id.json")["site"] == {"lat": 3.0, "lon": 4.0}
    with pytest.raises(ValueError):
        s.set_location(1, 2)
    with pytest.raises(ValueError):
        s.set_location(100, 2, path_prefix=str(folder))


def test_raw_twin_dropped(lib):
    folder, a, b, db = lib
    (folder / "a.arw").write_bytes(b"not a real raw")                # same stem as a.jpg: the JPG wins
    assert [r["filename"] for r in src(db, folder).list_photos()] == ["a.jpg"]


def test_ledger_is_separate_file(tmp_path):
    led = open_ledger(tmp_path / "local-ledger.sqlite")
    led.record(LIBRARY, "/x/a.jpg", tags=["t"], payload_hash=None, annotation_via=None, status="ok", facet_version=None)
    assert led.tags(LIBRARY, "/x/a.jpg") == ["t"]
    led.close()
    assert (tmp_path / "local-ledger.sqlite").exists() and not (tmp_path / "facet-ledger.sqlite").exists()


def test_store_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("ASTRO_ID_LOCAL_DB", str(tmp_path / "env" / "lib.sqlite"))
    with LocalStore() as st:
        st.set_meta("k", "v")
        assert st.get_meta("k") == "v" and st.path == tmp_path / "env" / "lib.sqlite"


# ------------------------------------------------------------- review attempt 1 ---
def test_listing_a_folder_does_not_grant_it(lib, tmp_path):
    folder, a, _, db = lib
    other = tmp_path / "other"
    other.mkdir()
    shutil.copy(FRAMES[2], other / "c.jpg")
    s = src(db)
    with pytest.raises(FacetError) as e:                              # nothing granted yet
        s.list_photos(path_prefix=str(folder))
    assert e.value.status == 403
    s.allow_root(folder)
    assert len(s.list_photos(path_prefix=str(folder))) == 1
    with pytest.raises(FacetError) as e:                              # a granted root A does not make B listable
        s.list_photos(path_prefix=str(other))
    assert e.value.status == 403
    with pytest.raises(FacetError):
        s.thumbnail(str(other / "c.jpg"))
    assert s.photo(str(other / "c.jpg")) is None
    s.allow_root(other)
    assert [r["filename"] for r in s.list_photos(path_prefix=str(other))] == ["c.jpg"]


@pytest.mark.parametrize("content", ["{ not json", "[1, 2]", json.dumps({"version": 2, "tags": ["x"]}),
                                     json.dumps({"version": "one"})])
def test_unusable_sidecar_is_never_overwritten(lib, content):
    folder, a, b, db = lib
    s = src(db, folder)
    sc = sidecar_path(a)
    sc.write_text(content, encoding="utf-8")
    for write in (lambda: s.batch_add_tag("t", [str(a)]), lambda: s.put_annotation(str(a), "x", {"k": 1}),
                  lambda: s.delete_tag(str(a), "t"), lambda: s.delete_annotation(str(a), "x")):
        with pytest.raises(FacetError) as e:
            write()
        assert e.value.status == 409 and sc.name in str(e.value)
    assert sc.read_text(encoding="utf-8") == content
    row = s.photo(str(a))
    assert row["manual_tags"] == [] and sc.name in row["sidecar_problem"]
    assert "sidecar_problem" not in s.photo(str(b))
    assert s.batch_add_tag("t", [str(b)]) == 1                         # other photos are unaffected
    sc.unlink()
    assert s.batch_add_tag("t", [str(a)]) == 1 and "sidecar_problem" not in s.photo(str(a))


def test_sidecar_that_is_a_link_is_not_followed(lib, tmp_path):
    folder, a, _, db = lib
    target = tmp_path / "real.json"
    target.write_text(json.dumps({"version": 1, "tags": ["leak"]}), encoding="utf-8")
    try:
        sidecar_path(a).symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    s = src(db, folder)
    assert s.photo(str(a))["manual_tags"] == []
    with pytest.raises(FacetError) as e:
        s.batch_add_tag("t", [str(a)])
    assert e.value.status == 409
    assert json.loads(target.read_text(encoding="utf-8"))["tags"] == ["leak"]


def test_concurrent_edits_do_not_lose_updates(lib):
    import threading

    folder, a, _, db = lib
    s = src(db, folder)
    errors = []

    def work(i):
        try:
            for j in range(8):
                s.batch_add_tag(f"t{i}-{j}", [str(a)])
        except Exception as exc:               # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    want = sorted(f"t{i}-{j}" for i in range(6) for j in range(8))
    assert json.loads(sidecar_path(a).read_text(encoding="utf-8"))["tags"] == want
    assert s.photo(str(a))["manual_tags"] == want


def test_scan_skips_junctions_and_symlinked_dirs(lib, tmp_path):
    folder, _, _, db = lib
    outside = tmp_path / "outside"
    outside.mkdir()
    shutil.copy(FRAMES[2], outside / "c.jpg")
    linked = False
    try:
        (folder / "slink").symlink_to(outside, target_is_directory=True)
        linked = True
    except (OSError, NotImplementedError):
        pass
    if sys.platform == "win32":
        import subprocess

        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(folder / "junc"), str(outside)], capture_output=True)
        linked = linked or r.returncode == 0
    if not linked:
        pytest.skip("cannot create a symlink or junction here")
    names = [r["filename"] for r in src(db, folder).list_photos()]
    assert names == ["a.jpg"]                                         # no folder is walked into, linked or not


def test_set_location_refuses_a_single_file_root(lib):
    folder, a, b, db = lib
    s = src(db, a)                                                    # only one photo was chosen
    assert s.photo(str(a))["filename"] == "a.jpg"
    with pytest.raises(FacetError) as e:
        s.set_location(1.0, 2.0, path_prefix=str(a))
    assert e.value.status == 403 and not (folder / "astro-id.json").exists()
    s.allow_root(folder)                                              # the folder itself is granted: fine
    assert s.set_location(1.0, 2.0, path_prefix=str(a))["changed"] == 1


def test_non_numeric_album_id_is_404(lib):
    folder, _, _, db = lib
    s = src(db, folder)
    calls = (lambda: s.list_photos(album_id="abc"), lambda: s.add_to_album("abc", [str(folder)]),
             lambda: s.remove_from_album("x", []), lambda: s.album_setup("x"), lambda: s.save_album_setup("x", {}),
             lambda: s.rename_album("x", "n"), lambda: s.delete_album("x"),
             lambda: s.set_location(1.0, 2.0, album_id="x"))
    for call in calls:
        with pytest.raises(FacetError) as e:
            call()
        assert e.value.status == 404


def test_sync_save_and_undo_end_to_end(lib, tmp_path):
    """apply_results then undo / remove_all through the real sync code, a real ledger, and a restart in between."""
    from astro_id.facet import sync as S
    from astro_id.sources.localstore import open_ledger
    from test_facet_model_d import frame

    folder, a, b, db = lib
    pa, pb = a.resolve().as_posix(), b.resolve().as_posix()
    ledger_path = tmp_path / "state" / "local-ledger.sqlite"
    s = src(db, folder)
    ctx = S.SyncContext(client=s, ledger=open_ledger(ledger_path)).prepare()
    assert ctx.library == "local" and ctx.mode == "api" and not ctx.model_d
    reports = S.apply_results(ctx, {pa: frame(), pb: frame(solved=False)})
    assert len(reports) == 2
    tags = json.loads(sidecar_path(a).read_text(encoding="utf-8"))
    assert "orion" in tags["tags"] and "plate-solved" in tags["tags"] and "astro-id" in tags["annotations"]
    assert "plate-solve failed" in s.photo(pb)["manual_tags"] and "astro-id" not in json.loads(
        sidecar_path(b).read_text(encoding="utf-8")).get("annotations", {})
    ctx.ledger.close()
    s.store.close()
    # restart: a new source and ledger on the same files, the folder granted again
    s2 = LocalSource([folder], db_path=db)
    ctx2 = S.SyncContext(client=s2, ledger=open_ledger(ledger_path)).prepare()
    assert {r["path"] for r in ctx2.ledger.rows(ctx2.library)} == {pa, pb}
    out = S.undo(ctx2, [pa])
    assert out["photos"] == 1 and out["sky_labels"] == 1
    assert not sidecar_path(a).exists() and sidecar_path(b).exists()
    S.remove_all(ctx2)
    assert not sidecar_path(b).exists() and ctx2.ledger.rows(ctx2.library) == []
    assert s2.photo(pa)["manual_tags"] == [] and s2.annotations(pa) == []
    ctx2.ledger.close()


def test_site_is_the_folders_own_config_only_like_the_engine(lib):
    """Only the photo's own folder's astro-id.json counts: a parent's file never applies (find_config, as session.py
    reads it)."""
    from astro_id import config as cfgmod

    folder, a, b, db = lib
    sub = folder / "sub"
    (folder / "astro-id.json").write_text(json.dumps({"site": {"lat": 1.0, "lon": 2.0}}), encoding="utf-8")
    s = src(db, folder)
    assert s.photo(str(a))["gps_latitude"] == 1.0
    assert s.photo(str(b))["gps_latitude"] is None                    # the parent's site does not reach sub/
    assert cfgmod.find_config(sub) is None
    (sub / "astro-id.json").write_text(json.dumps({"timezone": "UTC"}), encoding="utf-8")
    r = s.set_location(5.5, 6.5, path_prefix=str(sub))
    assert r["changed"] == 1 and r["skipped"] == 0
    cfg = read_cfg(sub / "astro-id.json")
    assert cfg["site"] == {"lat": 5.5, "lon": 6.5} and cfg["timezone"] == "UTC"
    assert read_cfg(folder / "astro-id.json")["site"]["lat"] == 1.0
    found = cfgmod.find_config(b.parent)                               # what the solve will read
    assert found is not None and found.resolve() == (sub / "astro-id.toml").resolve()   # the save wrote the TOML
    assert s.photo(str(b))["gps_latitude"] == 5.5


def test_set_location_folder_scope_writes_one_file(lib):
    folder, a, b, db = lib
    s = src(db, folder)
    r = s.set_location(7.0, 8.0, path_prefix=str(folder))
    assert r["changed"] == 1
    assert sorted(p.relative_to(folder).as_posix() for p in folder.rglob("astro-id.toml")) == ["astro-id.toml"]
    assert s.photo(str(a))["gps_latitude"] == 7.0 and s.photo(str(b))["gps_latitude"] is None


def test_set_location_album_scope_writes_one_file_per_folder(lib):
    folder, a, b, db = lib
    s = src(db, folder)
    aid = s.create_album("Both", [str(a), str(b)])
    r = s.set_location(7.0, 8.0, album_id=aid)
    assert r["changed"] == 2
    assert sorted(p.relative_to(folder).as_posix() for p in folder.rglob("astro-id.toml")) == [
        "astro-id.toml", "sub/astro-id.toml"]


def test_set_location_config_above_the_folder_is_ignored(lib, tmp_path):
    folder, a, b, db = lib
    (tmp_path / "astro-id.json").write_text(json.dumps({"site": {"lat": 1.0, "lon": 2.0}}), encoding="utf-8")
    s = src(db, folder)
    assert s.photo(str(a))["gps_latitude"] is None                     # a file above the folder never applies
    s.set_location(3.0, 4.0, path_prefix=str(folder), overwrite=True)
    assert read_cfg(tmp_path / "astro-id.json")["site"]["lat"] == 1.0   # not written
    assert read_cfg(folder / "astro-id.json")["site"] == {"lat": 3.0, "lon": 4.0}


def test_set_location_never_writes_outside_the_chosen_scope(lib):
    """A root config with site X; choosing root/night2 writes a new night2 file, never the root's."""
    folder, a, b, db = lib
    n1, n2 = folder / "night1", folder / "night2"
    n1.mkdir()
    n2.mkdir()
    shutil.copy(FRAMES[2], n1 / "p1.jpg")
    shutil.copy(FRAMES[3], n2 / "p2.jpg")
    root_cfg = folder / "astro-id.json"
    root_cfg.write_text(json.dumps({"site": {"lat": 1.0, "lon": 2.0}}, indent=2), encoding="utf-8")
    before = root_cfg.read_bytes()
    s = src(db, folder)
    r = s.set_location(9.0, 8.0, path_prefix=str(n2), overwrite=True)
    assert r["changed"] == 1
    assert root_cfg.read_bytes() == before
    assert read_cfg(n2 / "astro-id.json")["site"] == {"lat": 9.0, "lon": 8.0}
    assert s.photo(str(n1 / "p1.jpg"))["gps_latitude"] is None        # the root's file does not reach night1/
    assert s.photo(str(n2 / "p2.jpg"))["gps_latitude"] == 9.0
    # a subfolder of the chosen folder is not part of it: its file is left alone
    deep = n2 / "deep"
    deep.mkdir()
    shutil.copy(FRAMES[4], deep / "p3.jpg")
    (deep / "astro-id.json").write_text(json.dumps({"timezone": "UTC"}), encoding="utf-8")
    s.set_location(5.0, 6.0, path_prefix=str(n2), overwrite=True)
    assert read_cfg(deep / "astro-id.json") == {"timezone": "UTC"}
    assert root_cfg.read_bytes() == before


def test_set_location_album_never_writes_a_parent_config(lib):
    folder, a, b, db = lib
    n2 = folder / "night2"
    n2.mkdir()
    shutil.copy(FRAMES[3], n2 / "p2.jpg")
    root_cfg = folder / "astro-id.json"
    root_cfg.write_text(json.dumps({"site": {"lat": 1.0, "lon": 2.0}}, indent=2), encoding="utf-8")
    before = root_cfg.read_bytes()
    s = src(db, folder)
    aid = s.create_album("n2", [str(n2 / "p2.jpg")])
    r = s.set_location(9.0, 8.0, album_id=aid, overwrite=True)
    assert r["changed"] == 1 and root_cfg.read_bytes() == before
    assert read_cfg(n2 / "astro-id.json")["site"] == {"lat": 9.0, "lon": 8.0}
    assert s.photo(str(a))["gps_latitude"] == 1.0 and s.photo(str(n2 / "p2.jpg"))["gps_latitude"] == 9.0


# ------------------------------------------------------- location and time setup (2026-11-20) ---
def test_saved_sites_newest_first_by_name_and_removable(tmp_path):
    from astro_id.sources.localstore import SITES_CAP
    with LocalStore(tmp_path / "lib.sqlite") as st:
        assert st.sites() == []
        st.save_site("Dark site", 32.5, -116.25, 1100)
        st.save_site("Backyard", 32.7, -117.0)
        assert [s["name"] for s in st.sites()] == ["Backyard", "Dark site"]
        st.save_site("dark SITE", 1.0, 2.0)                       # same name (any case): replaced and moved up
        assert st.sites()[0] == {"name": "dark SITE", "lat": 1.0, "lon": 2.0} and len(st.sites()) == 2
        assert [s["name"] for s in st.remove_site("backyard")] == ["dark SITE"]
        with pytest.raises(ValueError):
            st.save_site("  ", 1, 2)
        for i in range(SITES_CAP + 3):
            st.save_site(f"s{i}", 1, 2)
        assert len(st.sites()) == SITES_CAP
    with LocalStore(tmp_path / "lib.sqlite") as st:              # kept across a restart
        assert st.sites()[0]["name"] == f"s{SITES_CAP + 2}"


def test_exif_cache_holds_gps_and_a_version_1_cache_is_reread(tmp_path):
    import sqlite3
    db = tmp_path / "lib.sqlite"
    con = sqlite3.connect(db)                                     # a version-1 store: dates only
    con.execute("CREATE TABLE exif_cache (path TEXT PRIMARY KEY, mtime_ns INTEGER NOT NULL, size INTEGER NOT NULL, "
                "date_taken TEXT)")
    con.execute("INSERT INTO exif_cache VALUES ('/x/a.jpg', 1, 2, '2026:11:07 20:52:00')")
    con.commit()
    con.close()
    with LocalStore(db) as st:
        assert st.cached_exif("/x/a.jpg", 1, 2) == (False, None, None)      # cleared once, so GPS gets read
        st.cache_exif("/x/a.jpg", 1, 2, "2026:11:07 20:52:00", [32.6, -116.3, 1128.8])
        assert st.cached_exif("/x/a.jpg", 1, 2) == (True, "2026:11:07 20:52:00", [32.6, -116.3, 1128.8])
        assert st.cached_exif("/x/a.jpg", 1, 3)[0] is False                  # size changed: a miss
        st.cache_exif("/x/b.jpg", 1, 2, None, None)
        assert st.cached_exif("/x/b.jpg", 1, 2) == (True, None, None)


def _gps_jpg(path, lat=(32, 36, 50.5), lon=(116, 19, 59), alt=1128.8):
    ex = Image.Exif()
    ex[0x8825] = {1: "N", 2: tuple(float(x) for x in lat), 3: "W", 4: tuple(float(x) for x in lon), 5: 0, 6: alt}
    ex[306] = "2026:11:07 20:52:00"
    Image.new("RGB", (32, 24), (10, 10, 20)).save(path, exif=ex)
    return path


def test_rows_carry_the_photos_own_gps_but_the_site_stays_the_folders(lib):
    folder, a, b, db = lib
    p = _gps_jpg(folder / "phone.jpg")
    s = src(db, folder)
    rows = {r["filename"]: r for r in s.list_photos(path_prefix=str(folder))}
    lat, lon, alt = rows["phone.jpg"]["photo_gps"]
    assert abs(lat - 32.614028) < 1e-5 and abs(lon + 116.333056) < 1e-5 and alt == 1128.8
    # 0.12.19 (B-E8): the photo's own GPS is its position (gps_manually_set 0); the folder site fills the rest
    assert rows["phone.jpg"]["gps_latitude"] == lat and rows["phone.jpg"]["gps_manually_set"] == 0
    assert rows["a.jpg"]["gps_latitude"] is None
    assert rows["a.jpg"]["photo_gps"] is None
    assert L._gps(Image.open(p).getexif()) == rows["phone.jpg"]["photo_gps"]
    assert src(db, folder).photo(str(p))["photo_gps"] == rows["phone.jpg"]["photo_gps"]   # from the cache


def test_gps_without_a_hemisphere_or_with_a_bad_altitude(tmp_path):
    def gps_of(ifd):                                                         # through a real JPEG, as on disk
        e = Image.Exif()
        e[0x8825] = ifd
        buf = io.BytesIO()
        Image.new("RGB", (8, 8)).save(buf, "JPEG", exif=e)
        return L._gps(Image.open(io.BytesIO(buf.getvalue())).getexif())

    assert gps_of({2: (32.0, 36.0, 50.5), 4: (116.0, 19.0, 59.0)}) is None   # no N/S, E/W refs: not guessed
    assert gps_of({1: "S", 2: (33.0, 0.0, 0.0), 3: "E", 4: (151.0, 0.0, 0.0), 5: 1, 6: 20.0}) == [-33.0, 151.0, -20.0]
    assert gps_of({1: "N", 2: (0.0, 0.0, 0.0), 3: "E", 4: (0.0, 0.0, 0.0)}) is None                                                # (0, 0): an empty fix


def test_labels_lost_from_the_sidecar_are_written_again(lib, tmp_path):
    """Bug 03 (0.8.2): the ledger said the sky labels were saved (same payload hash), the sidecar had lost them
    (folder copied again, tags kept): the save reported "unchanged" and left `annotations: {}`. It must rewrite."""
    from astro_id.facet import sync as S
    from test_facet_model_d import frame

    folder, a, _, db = lib
    pa = a.resolve().as_posix()
    s = src(db, folder)
    ctx = S.SyncContext(client=s, ledger=open_ledger(tmp_path / "state" / "ledger.sqlite")).prepare()
    assert S.apply_results(ctx, {pa: frame()})[0]["annotation"] == "stored"
    doc = json.loads(sidecar_path(a).read_text(encoding="utf-8"))
    sidecar_path(a).write_text(json.dumps({**doc, "annotations": {}}), encoding="utf-8")
    rep = S.apply_results(ctx, {pa: frame()})[0]
    assert rep["annotation"] == "stored" and "error" not in rep
    assert "astro-id" in json.loads(sidecar_path(a).read_text(encoding="utf-8"))["annotations"]
    # a ledger that matches what the photo holds still skips the write
    assert S.apply_results(ctx, {pa: frame()})[0]["annotation"] == "unchanged"
    ctx.ledger.close()


def test_older_labels_in_the_sidecar_are_replaced_by_the_same_solve_again(lib, tmp_path):
    """0.13.3 (gui-tester recheck of 0.13.2, "Solve again" said saved, the sidecar kept "made_by": "0.12.16"): the
    ledger held this payload's hash from an earlier save, the sidecar was replaced by a copy with older labels (a
    folder copied again, a backup restored). The photo holding *some* labels is not the photo holding *these*: the
    save must write, and the row must not say saved over a file it did not write."""
    from astro_id.facet import sync as S
    from test_facet_model_d import frame

    folder, a, _, db = lib
    pa = a.resolve().as_posix()
    s = src(db, folder)
    ctx = S.SyncContext(client=s, ledger=open_ledger(tmp_path / "state" / "ledger.sqlite")).prepare()
    new = {**frame(), "made_by": "0.13.3"}
    assert S.apply_results(ctx, {pa: {**frame(), "made_by": "0.12.16"}})[0]["annotation"] == "stored"
    old_doc = sidecar_path(a).read_text(encoding="utf-8")
    assert S.apply_results(ctx, {pa: new})[0]["annotation"] == "stored"     # the ledger now holds the new hash
    sidecar_path(a).write_text(old_doc, encoding="utf-8")                     # the copy with the older labels is back
    os.utime(sidecar_path(a), ns=(1_600_000_000_000_000_000, 1_600_000_000_000_000_000))
    rep = S.apply_results(ctx, {pa: new})[0]
    assert rep["annotation"] == "stored" and "error" not in rep
    held = json.loads(sidecar_path(a).read_text(encoding="utf-8"))["annotations"]["astro-id"]
    assert held["calibration"]["made_by"] == "0.13.3"
    # the photo holding exactly this payload still skips the write
    assert S.apply_results(ctx, {pa: new})[0]["annotation"] == "unchanged"
    ctx.ledger.close()


def test_a_label_write_that_does_not_stick_is_an_error(lib, tmp_path):
    """Bug 03: a dropped label set is loud: the report carries an error (the panel's save_error) and no payload hash
    is recorded, so the next save writes again."""
    from astro_id.facet import sync as S
    from test_facet_model_d import frame

    folder, a, _, db = lib
    pa = a.resolve().as_posix()
    s = src(db, folder)
    ctx = S.SyncContext(client=s, ledger=open_ledger(tmp_path / "state" / "ledger.sqlite")).prepare()
    s.put_annotation = lambda path, source, payload: {"stored": True}      # answers "stored", writes nothing
    rep = S.apply_results(ctx, {pa: frame()})[0]
    assert rep["error"].startswith("sky labels not saved") and rep["annotation"].startswith("error")
    assert ctx.ledger.get(ctx.library, pa)["payload_hash"] is None
    assert "orion" in s.photo(pa)["manual_tags"]                          # the tags are kept, the gap is reported
    ctx.ledger.close()
