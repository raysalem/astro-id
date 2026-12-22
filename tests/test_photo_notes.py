"""0.13.0 (plan 2026-12-20-photo-notes). Owner 2026-12-20: "how to change time per file or folder! concept missing";
"lets do this the notes and about per photo or folder time. can be saved toml, yaml or xml or md"; "let astro id support
both one file per image and one file per folder! can be auto read". One folder file ``astro-id.toml`` ([folder],
[settings], [photos."name"]), one optional photo file ``<photo>.astro-id.toml``, an XMP sidecar read only, and one
precedence rule per photo. Tiny generated images in tmp folders only."""
from __future__ import annotations

import json
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from astro_id import config as cfgmod
from astro_id import folderfile, photoinfo, pipeline
from astro_id.session import SessionOptions, save_folder_config
from astro_id.steps import site_step, time_steps

from test_local_serve import _err, _req, key, srv, tree  # noqa: F401  (fixtures)
from test_site_time import photo

FULL = {"notes": 'Desert trip "new moon"', "site": {"name": None, "lat": 33.25, "lon": -116.38, "elev_m": 240.0},
        "timezone": "America/Los_Angeles", "clock_offset": "", "clock_camera": "Canon EOS R6",
        "time_tolerance_min": 15, "solve_mode": "fast", "solve_source": "jpg", "min_confidence": 65,
        "sky_labels": {"groups": ["constellation", "planet"], "score": 52, "visible": True},
        "export": {"lines": True, "scores": False, "path": "C:\\out\\x"}, "skip": {"skip": ["b.jpg"], "solve": []},
        "cull": {"thresholds": {"fwhm": 4.5}, "on": True}, "tag_policy": {"levels": [1, 2, 3]},
        "photos": {"IMG 0001.jpg": {"notes": "Jupiter, 300mm", "time": "2024-06-23T23:30:01+02:00",
                                    "site": {"lat": 45.5, "lon": 6.5}},
                   'odd "name".jpg': {"notes": "quotes and \\ backslash"}}}


def _clean(d):
    if isinstance(d, dict):
        return {k: _clean(v) for k, v in d.items() if v is not None}
    return d


# ------------------------------------------------------------- the file ---

def test_toml_round_trip_keeps_every_value_and_the_header(tmp_path):
    text = folderfile.to_toml(FULL)
    assert text.startswith("# astro-id folder info. Optional: only used to name the Sun, Moon and planets.")
    assert "\n[folder]\n" in text and "\n[settings]\n" in text and '\n[photos."IMG 0001.jpg"]\n' in text
    assert "[settings.cull]" in text            # a nested setting is its own table (readable)
    tomllib.loads(text)                         # valid TOML
    assert folderfile.from_toml(text) == _clean(FULL)
    # written through config: the header stays, a second save is byte-identical
    t = cfgmod.write_config(tmp_path / "astro-id.toml", FULL)
    assert cfgmod.load_config(t) == _clean(FULL)
    before = t.read_bytes()
    cfgmod.write_config(t, cfgmod.load_config(t))
    assert t.read_bytes() == before


def test_a_hand_written_file_reads_unquoted_times_and_flat_keys(tmp_path):
    (tmp_path / "astro-id.toml").write_text(
        "# my own comment\nclock_offset = \"+3m\"\n[photos.\"a.jpg\"]\ntime = 2024-06-23T23:30:01+02:00\n", encoding="utf-8")
    d = cfgmod.load_config(cfgmod.find_config(tmp_path))
    assert d["clock_offset"] == "+3m" and d["photos"]["a.jpg"]["time"] == "2024-06-23T23:30:01+02:00"


def test_a_damaged_file_is_never_overwritten(tmp_path):
    bad = tmp_path / "astro-id.toml"
    bad.write_text("[folder]\nnotes = \"unclosed\n", encoding="utf-8")
    assert cfgmod.load_config(bad) == {}
    assert "cannot be read" in cfgmod.config_problem(bad)
    with pytest.raises(ValueError, match="fix the file"):
        cfgmod.write_config(bad, {"clock_offset": "+1m"})
    with pytest.raises(ValueError, match="fix the file"):
        save_folder_config([str(tmp_path)], SessionOptions(offset="+1m"))
    assert "unclosed" in bad.read_text(encoding="utf-8")


def test_json_migrates_on_the_first_save_and_toml_wins(tmp_path):
    (tmp_path / "astro-id.json").write_text(json.dumps({"clock_offset": "+2m", "site": {"lat": 1.0, "lon": 2.0}}),
                                            encoding="utf-8")
    assert cfgmod.find_config(tmp_path).name == "astro-id.json"
    assert cfgmod.resolve(tmp_path, None, None, None).offset == timedelta(minutes=2)
    written = save_folder_config([str(tmp_path)], SessionOptions(tolerance_min=5))
    assert [Path(w).name for w in written] == ["astro-id.toml"]
    assert not (tmp_path / "astro-id.json").exists() and (tmp_path / "astro-id.json.bak").is_file()
    d = cfgmod.load_config(cfgmod.find_config(tmp_path))
    assert d["clock_offset"] == "+2m" and d["site"] == {"lat": 1.0, "lon": 2.0} and d["time_tolerance_min"] == 5
    # an older astro-id writing the JSON again: the TOML is still the one read; an existing .bak is never replaced
    (tmp_path / "astro-id.json").write_text(json.dumps({"clock_offset": "+9m"}), encoding="utf-8")
    assert cfgmod.find_config(tmp_path).name == "astro-id.toml"
    save_folder_config([str(tmp_path)], SessionOptions(tolerance_min=6))
    assert json.loads((tmp_path / "astro-id.json.bak").read_text(encoding="utf-8"))["clock_offset"] == "+2m"


def test_add_on_mode_never_renames_the_file_beside_the_photos(tmp_path):
    photos = tmp_path / "photos"
    photos.mkdir()
    (photos / "astro-id.json").write_text(json.dumps({"clock_offset": "+2m"}), encoding="utf-8")
    cfgmod.set_data_home(tmp_path / "home")
    try:
        written = save_folder_config([str(photos)], SessionOptions(tolerance_min=5))
        assert Path(written[0]).parent.parent.name == "folders" and Path(written[0]).name == "astro-id.toml"
        assert (photos / "astro-id.json").is_file() and not (photos / "astro-id.json.bak").exists()
        assert cfgmod.load_config(cfgmod.find_config(photos))["clock_offset"] == "+2m"
    finally:
        cfgmod.set_data_home(None)


# ------------------------------------------------------------------- XMP ---

XMP_ATTR = """<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:exif="http://ns.adobe.com/exif/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/"
 exif:DateTimeOriginal="{time}" exif:GPSLatitude="45,30.6N" exif:GPSLongitude="6,30.0E" exif:GPSAltitude="1200/1"
 exif:GPSAltitudeRef="0"><dc:description><rdf:Alt><rdf:li xml:lang="x-default">Milky Way core</rdf:li></rdf:Alt>
</dc:description></rdf:Description></rdf:RDF></x:xmpmeta>"""
XMP_ELEM = """<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:exif="http://ns.adobe.com/exif/1.0/"><exif:DateTimeOriginal>2024:06:23 21:00:00
</exif:DateTimeOriginal><exif:GPSLatitude>33.25</exif:GPSLatitude><exif:GPSLongitude>-116.38</exif:GPSLongitude>
</rdf:Description></rdf:RDF></x:xmpmeta>"""


def test_xmp_attribute_and_element_forms(tmp_path):
    p = photo(tmp_path / "a.jpg", when="2024:06:23 23:30:01")
    (tmp_path / "a.jpg.xmp").write_text(XMP_ATTR.format(time="2024-06-23T23:30:01.25+02:00"), encoding="utf-8")
    x = photoinfo.read_xmp(p)
    assert x.time == datetime(2024, 6, 23, 23, 30, 1, 250000, tzinfo=timezone(timedelta(hours=2)))
    assert x.gps == [45.51, 6.5, 1200.0] and x.notes == "Milky Way core"
    q = photo(tmp_path / "b.jpg")
    (tmp_path / "b.xmp").write_text(XMP_ELEM, encoding="utf-8")
    y = photoinfo.read_xmp(q)
    assert y.time == datetime(2024, 6, 23, 21, 0) and y.gps == [33.25, -116.38] and y.notes is None
    # name.jpg.xmp (darktable) before name.xmp (shared by a RAW twin)
    (tmp_path / "a.xmp").write_text(XMP_ELEM, encoding="utf-8")
    assert photoinfo.xmp_path(p).name == "a.jpg.xmp"
    # no entities, a broken file is skipped
    (tmp_path / "c.jpg.xmp").write_text('<!DOCTYPE x [<!ENTITY a "b">]><x/>', encoding="utf-8")
    assert photoinfo.read_xmp(photo(tmp_path / "c.jpg")) is None


def test_xmp_time_counts_only_when_it_is_not_the_cameras_own():
    cam = datetime(2024, 6, 23, 23, 30, 1)
    same = datetime(2024, 6, 23, 23, 30, 1, 500000, tzinfo=timezone(timedelta(hours=2)))   # a copy, with a zone
    assert not photoinfo.xmp_real_time(same, cam)
    assert photoinfo.xmp_zone(same, cam) == timedelta(hours=2)            # its zone only (Fable 2026-12-20)
    assert photoinfo.xmp_real_time(cam + timedelta(minutes=7), cam)        # corrected in an editor
    assert photoinfo.xmp_real_time(cam, None)                              # the photo has no time of its own
    assert not photoinfo.xmp_real_time(None, cam)


# ------------------------------------------------------------ precedence ---

# 0.13.1: a Facet-exported sidecar (Facet PLUGIN_BOUNDARY v0.6.10): the corrected time, the camera's own, the offset
XMP_FACET = """<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:exif="http://ns.adobe.com/exif/1.0/" xmlns:facet="https://github.com/ncoevoet/facet/ns/1.0/"
 exif:DateTimeOriginal="{time}" facet:DateState="{state}" facet:CameraDateTimeOriginal="2024-06-23T23:30:01"
 facet:TimeCorrection="+3m" exif:GPSLatitude="45,30.6N" exif:GPSLongitude="6,30.0E"/></rdf:RDF></x:xmpmeta>"""


def test_facet_xmp_corrected_time_is_the_xmp_time_and_keeps_the_camera_time(tmp_path):
    d, p = _setup(tmp_path, {"clock_offset": "+10m"}, xmp=XMP_FACET.format(time="2024-06-23T23:33:01", state="set"))
    x = photoinfo.read_xmp(p)
    assert x.date_set and x.camera_time == datetime(2024, 6, 23, 23, 30, 1) and x.correction == "+3m"
    fc = _r(d, p)
    assert fc.time_rule == "xmp" and fc.time_override == datetime(2024, 6, 23, 23, 33, 1, tzinfo=fc.time_override.tzinfo)
    s = photoinfo.summary(p, {})["xmp"]
    assert s["corrected"] and s["camera_time"] == "2024-06-23T23:30:01" and s["correction"] == "+3m"


def test_facet_xmp_without_a_correction_is_the_cameras_own_time(tmp_path):
    # DateState absent: exif:DateTimeOriginal is the camera's copy, so the folder's offset still applies (as before)
    d, p = _setup(tmp_path, {"clock_offset": "+10m"}, xmp=XMP_FACET.replace('facet:DateState="{state}"', "").format(time="2024-06-23T23:30:01"))
    x = photoinfo.read_xmp(p)
    assert not x.date_set and x.camera_time is not None
    assert _r(d, p).time_rule == "exif_offset"
    # a correction of under 2 s still counts when Facet says it was set (and it adds up: 0.13.2)
    d2, p2 = _setup(tmp_path / "b", xmp=XMP_FACET.replace('"+3m"', '"+1s"').format(time="2024-06-23T23:30:02", state="set"))
    assert _r(d2, p2).time_rule == "xmp"
    # an older sidecar (no facet fields) reads as before
    y = photoinfo.read_xmp(_setup(tmp_path / "c", xmp=XMP_ATTR.format(time="2024-06-23T23:35:00"))[1])
    assert not y.date_set and y.camera_time is None and y.correction is None


class _Exif:
    def __init__(self, when=None, gps=None, utc=None, camera=None):
        self.datetime_original, self.gps, self.utc_offset, self.camera = when, gps, utc, camera


CAM = datetime(2024, 6, 23, 23, 30, 1)


def _setup(tmp_path, folder=None, photos=None, own=None, xmp=None):
    d = tmp_path / "f"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "a.jpg"
    p.write_bytes(b"")
    cfg = dict(folder or {})
    if photos:
        cfg["photos"] = {"a.jpg": photos}
    cfgmod.write_config(d / "astro-id.toml", cfg)
    if own is not None:
        photoinfo.photo_file(p).write_text(folderfile.photo_toml(own), encoding="utf-8")
    if xmp is not None:
        (d / "a.jpg.xmp").write_text(xmp, encoding="utf-8")
    return d, p


def _r(d, p, exif=None, **kw):
    return cfgmod.resolve(d, kw.pop("offset", None), None, kw.pop("site", None), kw.pop("time", None), None, None,
                          photo=p, exif=exif or _Exif(CAM), **kw)


@pytest.mark.parametrize("layers,rule,when", [
    ({}, "exif", "2024-06-23T23:30:01"),
    ({"folder": {"clock_offset": "+10m"}}, "exif_offset", "2024-06-23T23:40:01"),
    ({"folder": {"clock_offset": "+10m"}, "xmp": XMP_ATTR.format(time="2024-06-23T23:30:01")}, "exif_offset", "2024-06-23T23:40:01"),
    ({"folder": {"clock_offset": "+10m"}, "xmp": XMP_ATTR.format(time="2024-06-23T23:35:00+02:00")}, "xmp", "2024-06-23T23:35:00+02:00"),
    ({"photos": {"time": "2024-06-23T23:36:00+02:00"}, "xmp": XMP_ATTR.format(time="2024-06-23T23:35:00+02:00")},
     "folder_photo", "2024-06-23T23:36:00+02:00"),
    ({"photos": {"time": "2024-06-23T23:36:00+02:00"}, "own": {"time": "2024-06-23T23:37:00+02:00"}}, "photo_file",
     "2024-06-23T23:37:00+02:00"),
    ({"folder": {"clock_offset": "+10m"}, "own": {"clock_offset": "-5m"}}, "photo_file", "2024-06-23T23:25:01"),
])
def test_time_precedence(tmp_path, layers, rule, when):
    d, p = _setup(tmp_path, layers.get("folder"), layers.get("photos"), layers.get("own"), layers.get("xmp"))
    fc = _r(d, p)
    assert fc.time_rule == rule
    t = fc.time_override if fc.time_override is not None else CAM + fc.offset
    got = t.isoformat() if t.tzinfo is not None and fc.time_override is not None else t.replace(tzinfo=None).isoformat()
    assert got == when


def test_flags_and_hints_have_their_rank(tmp_path):
    d, p = _setup(tmp_path, {"clock_offset": "+10m"}, {"time": "2024-06-23T23:36:00+02:00"})
    assert _r(d, p, time="2024-06-23T20:00:00+00:00").time_rule == "flag"          # --time wins
    assert _r(d, p, hint_time="2024-06-23T20:00:00+00:00").time_rule == "folder_photo"   # [photos] beats Facet's date
    d2, p2 = _setup(tmp_path / "x", {"clock_offset": "+10m"})
    assert _r(d2, p2, hint_time="2024-06-23T20:00:00+00:00").time_rule == "hint"
    # a photo's own clock_offset beats the folder's correction, even sent as --offset by the panel
    d3, p3 = _setup(tmp_path / "y", {"clock_offset": "+10m"}, own={"clock_offset": "-5m"})
    fc = _r(d3, p3, offset="+1h")
    assert fc.offset == timedelta(minutes=-5) and fc.photo_offset and fc.clock_camera is None


@pytest.mark.parametrize("layers,rule,lat", [
    ({"folder": {"site": {"lat": 10.0, "lon": 10.0}}}, "folder", 10.0),
    ({"folder": {"site": {"lat": 10.0, "lon": 10.0}}, "gps": [20.0, 20.0, 5.0]}, "exif_gps", 20.0),
    ({"gps": [20.0, 20.0], "xmp": XMP_ATTR.format(time="x")}, "xmp", 45.51),
    ({"gps": [20.0, 20.0], "photos": {"site": {"lat": 30.0, "lon": 30.0}}}, "folder_photo", 30.0),
    ({"photos": {"site": {"lat": 30.0, "lon": 30.0}}, "own": {"site": {"lat": 40.0, "lon": 40.0}}}, "photo_file", 40.0),
])
def test_site_precedence(tmp_path, layers, rule, lat):
    d, p = _setup(tmp_path, layers.get("folder"), layers.get("photos"), layers.get("own"), layers.get("xmp"))
    fc = _r(d, p, _Exif(CAM, gps=layers.get("gps")))
    assert fc.site_rule == rule and fc.site.lat == pytest.approx(lat)
    assert site_step(fc)["data"]["site_rule"] == rule


def test_hint_site_ranks_below_the_files_and_above_xmp(tmp_path):
    d, p = _setup(tmp_path, xmp=XMP_ATTR.format(time="x"), photos={"site": {"lat": 30.0, "lon": 30.0}})
    assert _r(d, p, hint_site="1,2").site_rule == "folder_photo"
    d2, p2 = _setup(tmp_path / "z", xmp=XMP_ATTR.format(time="x"))
    fc = _r(d2, p2, hint_site="1,2")
    assert fc.site_rule == "hint" and fc.site.elev_m == 0.0                 # never looked up online


def test_a_photo_with_its_own_site_takes_the_folders_camera_clock_zone(tmp_path, monkeypatch):
    """0.13.2 (review 2026-12-21, owner "go"): the folder's ``timezone`` is the zone the camera clock was set to, so it
    outranks a photo's own site (a camera left on home time or UTC abroad); replaces the 2026-12-20 rule. Without a
    folder zone the photo's own site gives it."""
    monkeypatch.setattr(cfgmod, "infer_timezone", lambda lat, lon: "Europe/Paris" if lat > 40 else "America/Los_Angeles")
    d, p = _setup(tmp_path, {"timezone": "America/Los_Angeles", "site": {"lat": 33.0, "lon": -116.0}},
                  own={"site": {"lat": 47.6, "lon": 6.9}})
    fc = _r(d, p)
    assert fc.timezone == "America/Los_Angeles" and fc.zone_rule == "folder" and fc.timezone_set
    d2, p2 = _setup(tmp_path / "b", {"site": {"lat": 33.0, "lon": -116.0}}, own={"site": {"lat": 47.6, "lon": 6.9}})
    fc2 = _r(d2, p2)
    assert fc2.timezone == "Europe/Paris" and fc2.zone_rule == "site" and not fc2.timezone_set


def test_frame_time_records_rule_notes_and_the_camera_time(tmp_path):
    d = tmp_path / "n"
    p = photo(d / "a.jpg", make="Canon", model="Canon EOS R6", when="2024:06:23 23:30:01")
    cfgmod.write_config(d / "astro-id.toml", {"clock_offset": "+10m", "photos": {"a.jpg": {"notes": "folder note"}}})
    photoinfo.photo_file(p).write_text(folderfile.photo_toml(
        {"notes": "my note", "camera_time": "2024-06-23T23:30:01", "time": "2024-06-23T21:31:00+02:00"}), encoding="utf-8")
    fr = pipeline.empty_frame(p)
    fc, exif, t = pipeline._frame_time(p, fr, None, None, None, None, None, None)
    assert t.isoformat() == "2024-06-23T21:31:00+02:00" and fr["time_source"] == "facet"
    assert fr["time_rule"] == "photo_file" and fr["notes"] == "my note"
    st = time_steps(fc, exif, t)[0]
    assert "from this photo's own astro-id.toml" in st["text"] and "the camera said 2024-06-23 23:30:01" in st["text"]
    assert st["data"]["exif_raw"] == "2024-06-23T23:30:01" and st["data"]["time_rule"] == "photo_file"


def test_cli_solve_reads_the_toml(tmp_path, monkeypatch):
    """``astro-id solve`` reads the same file: the folder offset and a photo's own time."""
    from astro_id import cli

    d = tmp_path / "c"
    a = photo(d / "a.jpg", when="2024:06:23 23:30:01")
    b = photo(d / "b.jpg", when="2024:06:23 23:40:01")
    cfgmod.write_config(d / "astro-id.toml", {"clock_offset": "+10m", "solve_mode": "fast",
                                               "photos": {"b.jpg": {"time": "2024-06-23T20:00:00+00:00"}}})
    seen = {}

    def fake_process(f, *args, **kw):
        fr = pipeline.empty_frame(f)
        fc, exif, t = pipeline._frame_time(f, fr, args[0], args[1], args[2], args[6], args[7], args[8],
                                           args[12], args[15], hint_time=args[16], hint_site=args[17])
        seen[f.name] = (fr["time_rule"], t.replace(tzinfo=None) if fr["time_rule"] != "folder_photo" else t, fc.solve_mode)
        return fr, []
    monkeypatch.setattr(pipeline, "process", fake_process)
    monkeypatch.setenv("ASTRO_ID_WORKERS", "1")
    args = cli.build_parser().parse_args(["solve", str(d), "--no-overlay"])
    args.no_report = True
    cli.solve_files([a, b], args, cfgmod.stack_config(d))
    assert seen["a.jpg"] == ("exif_offset", datetime(2024, 6, 23, 23, 40, 1), "fast")
    assert seen["b.jpg"][0] == "folder_photo" and seen["b.jpg"][1].isoformat() == "2024-06-23T20:00:00+00:00"


# ------------------------------------------------- the panel: one photo ---

def test_photo_info_writes_the_photo_file_and_never_a_results_sidecar(srv):
    url, app, (lib, *_rest) = srv
    p = photo(lib / "night" / "a.jpg", make="Canon", model="Canon EOS R6", when="2024:06:23 23:30:01")
    photo(lib / "night" / "b.jpg", when="2024:06:23 23:31:01")
    _req(url + "api/photos", {"path_prefix": str(lib / "night")})
    r = _req(url + "api/photo-info", {"path": key(p), "time": "2024-06-23T21:31:00+02:00", "notes": "Jupiter",
                                       "site": {"lat": 47.6, "lon": 6.9}})
    f = lib / "night" / "a.jpg.astro-id.toml"
    assert r["file"].endswith("a.jpg.astro-id.toml") and f.is_file()
    own = folderfile.photo_from_toml(f.read_text(encoding="utf-8"))
    assert own == {"notes": "Jupiter", "camera_time": "2024-06-23T23:30:01", "time": "2024-06-23T21:31:00+02:00",
                   "site": {"lat": 47.6, "lon": 6.9}}
    assert f.read_text(encoding="utf-8").startswith("# astro-id info for one photo.")
    assert r["info"]["time"]["rule"] == "photo_file" and r["info"]["notes"]["text"] == "Jupiter"
    assert not (lib / "night" / "a.jpg.astro-id.json").exists()          # the results sidecar is a different file
    # the listing: two photos, never the info file; the row carries the info and its site rule
    rows = {x["filename"]: x for x in _req(url + "api/photos", {"path_prefix": str(lib / "night")})["photos"]}
    assert set(rows) == {"a.jpg", "b.jpg"}
    assert rows["a.jpg"]["gps_source"] == "note" and rows["a.jpg"]["info"]["site"]["rule"] == "photo_file"
    # an offset replaces the time (never both); clearing everything removes the file
    _req(url + "api/photo-info", {"path": key(p), "clock_offset": "+5m"})
    own = folderfile.photo_from_toml(f.read_text(encoding="utf-8"))
    assert own["clock_offset"] == "+05m" and "time" not in own
    _req(url + "api/photo-info", {"path": key(p), "clear": ["notes", "site", "clock_offset", "time", "timezone"]})
    assert not f.exists()
    code, _ = _err(url + "api/photo-info", {"path": key(p), "time": "not a time"})
    assert code == 400
    code, _ = _err(url + "api/photo-info", {"path": str(lib.parent / "other" / "c.jpg"), "notes": "x"})
    assert code == 403


def test_folder_notes_save_through_save_config(srv):
    url, app, (lib, *_rest) = srv
    p = photo(lib / "trip" / "a.jpg", when="2024:06:23 23:30:01")
    _req(url + "api/photos", {"path_prefix": str(lib / "trip")})
    _req(url + "api/save-config", {"paths": [key(p)], "notes": "Desert, new moon", "offset": "+00m"})
    text = (lib / "trip" / "astro-id.toml").read_text(encoding="utf-8")
    assert 'notes = "Desert, new moon"' in text and text.startswith("# astro-id folder info.")
    fc = _req(url + "api/photos", {"path_prefix": str(lib / "trip")})["folders"]
    f = next(iter(fc.values()))
    assert f["notes"] == "Desert, new moon" and f["file"].endswith("astro-id.toml") and f["problem"] is None


def test_standalone_sends_no_site_hints_the_engine_reads_the_photo(srv):
    """The photo's own GPS, its XMP and its files are read by the engine (one rule), so the panel sends no hint that
    would outrank them."""
    url, app, (lib, *_rest) = srv
    p = photo(lib / "g" / "a.jpg", when="2024:06:23 23:30:01", gps=(47.6, 6.9, 365.0))
    _req(url + "api/photos", {"path_prefix": str(lib / "g")})
    opts = app.session_opts({}, [key(p)])
    assert opts.hints == {}
    from astro_id.session import preview_one
    pv = preview_one(app.local(key(p)), opts)
    assert pv["site_rule"] == "exif_gps" and pv["site"]["elev_m"] == 365.0


def test_photo_info_in_addon_mode_writes_the_folder_home_file(srv, tmp_path):
    """Add-on mode writes nothing beside the photos: "Set for this photo" goes to the photo's [photos] entry in the
    folder's data-home file, is removed when empty, and is refused while that file does not parse (review
    2026-12-20)."""
    url, app, (lib, *_rest) = srv
    p = photo(lib / "home" / "a.jpg", when="2024:06:23 23:30:01")
    _req(url + "api/photos", {"path_prefix": str(lib / "home")})
    cfgmod.set_data_home(tmp_path / "data")                  # conftest turns it off again
    r = _req(url + "api/photo-info", {"path": key(p), "notes": "Jupiter", "time": "2024-06-23T21:31:00+02:00"})
    home = cfgmod.config_target(lib / "home")
    assert Path(r["file"]) == home and home.is_file()
    assert not (lib / "home" / "a.jpg.astro-id.toml").exists() and not (lib / "home" / "astro-id.toml").exists()
    entry = cfgmod.read_config(home)["photos"]["a.jpg"]
    # 0.13.2: the camera's time beside the entry, so a later change in Facet can be seen
    assert entry == {"notes": "Jupiter", "time": "2024-06-23T21:31:00+02:00", "camera_time": "2024-06-23T23:30:01"}
    assert r["info"]["time"]["rule"] == "folder_photo"
    _req(url + "api/photo-info", {"path": key(p), "clear": ["notes", "time"]})
    assert "photos" not in cfgmod.read_config(home)
    home.write_text("[folder\nnotes = 1", encoding="utf-8")   # a hand edit with a typo
    code, _ = _err(url + "api/photo-info", {"path": key(p), "notes": "x"})
    assert code in (400, 409) and home.read_text(encoding="utf-8") == "[folder\nnotes = 1"


def test_photo_info_site_needs_numbers(srv):
    url, app, (lib, *_rest) = srv
    p = photo(lib / "s" / "a.jpg", when="2024:06:23 23:30:01")
    _req(url + "api/photos", {"path_prefix": str(lib / "s")})
    for bad in ({"lat": 1}, {"lon": 2}, {"lat": "x", "lon": 2}, {"lat": "nan", "lon": 2}, {"lat": 95, "lon": 2}):
        code, _ = _err(url + "api/photo-info", {"path": key(p), "site": bad})
        assert code == 400, bad
    assert not (lib / "s" / "a.jpg.astro-id.toml").exists()


def test_writer_escapes_what_toml_forbids():
    """TOML forbids a raw DEL (0x7f); a lone surrogate cannot be written as UTF-8 (review 2026-12-20)."""
    cfg = {"notes": "a\x7fb", "photos": {"we\x7fird.jpg": {"notes": "x\ud800y"}}}
    back = folderfile.from_toml(folderfile.to_toml(cfg))
    assert back["notes"] == "a\x7fb" and back["photos"] == {"we\x7fird.jpg": {"notes": "x\ufffdy"}}
    folderfile.to_toml(cfg).encode("utf-8")


def test_folder_info_names_the_file_the_next_save_writes_and_the_older_file_read_until_then(srv):
    """B-P25 (plan 2026-12-22-panel-polish): with an older astro-id.json only, the panel named it as where changes
    are saved, and kept naming it after the first save moved it to .bak (a reload fixed it). ``target`` is the
    astro-id.toml the next save writes; ``read_from`` names the other file read until then, and nothing more after."""
    url, app, (lib, *_rest) = srv
    a = photo(lib / "night" / "a.jpg")
    (lib / "night" / "astro-id.json").write_text(json.dumps({"clock_offset": "+2m"}), encoding="utf-8")
    _req(url + "api/photos", {"path_prefix": str(lib / "night")})
    fc = app.folder_config(key(a))
    assert fc["file"].endswith("/astro-id.json") and fc["target"].endswith("/night/astro-id.toml")
    assert fc["read_from"] == fc["file"]
    assert not (lib / "night" / "astro-id.toml").exists(), "reading the target never creates it"
    _req(url + "api/save-config", {"paths": [key(a)], "offset": "+2m", "notes": "first save"})
    fc = app.folder_config(key(a))
    assert fc["file"] == fc["target"] and fc["read_from"] is None
    assert (lib / "night" / "astro-id.json.bak").is_file()


def test_target_file_in_add_on_mode_is_the_home_entry_and_is_not_created(tmp_path, monkeypatch):
    """B-P25: ``config.target_file`` is ``config_target`` without creating the data-home entry."""
    home, photos = tmp_path / "home", tmp_path / "photos"
    photos.mkdir()
    monkeypatch.setattr(cfgmod, "_DATA_HOME", home)
    t = cfgmod.target_file(photos)
    assert t.name == "astro-id.toml" and t.parent == cfgmod.home_dir(photos) and not t.parent.exists()
    assert cfgmod.config_target(photos) == t
