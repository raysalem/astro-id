"""0.13.2 (plan 2026-12-21-capture-model; owner "go" 2026-12-21 to the combined review plan): one zone per photo for
every wall time, DST gap and fold warnings, the camera clock zone, Facet as the owner of time and position in Facet
mode (adapter + conflict line), the ``capture`` output block, no date-only XMP time, no coordinates in Copy solver
notes, a stale ``facet:DateState``, no online elevation lookup. Tiny files in tmp folders only."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from astro_id import capture as capturemod
from astro_id import config as cfgmod
from astro_id import photoinfo, steps, timeutil
from astro_id.facet import capture_write, sync
from astro_id.facet.client import FacetError
from astro_id.facet.serve import App

from test_photo_notes import CAM, XMP_FACET, _Exif, _r, _setup

PLUS_0545 = timedelta(hours=5, minutes=45)   # a zone no test PC is in


@pytest.fixture
def pc_in_tokyo(monkeypatch):
    """This PC's zone is +09:00, whatever the machine running the tests says."""
    monkeypatch.setattr(timeutil, "system_local", lambda naive: naive.replace(tzinfo=timezone(timedelta(hours=9))))


# ------------------------------------------------------------- one zone ---

def test_a_facet_hint_takes_the_exif_offset_not_the_pcs_zone(tmp_path, pc_in_tokyo):
    d, p = _setup(tmp_path)
    fc = _r(d, p, exif=_Exif(CAM, utc=PLUS_0545), hint_time="2024-06-23T23:33:01")
    assert fc.time_rule == "hint" and fc.zone_rule == "exif"
    assert fc.time_override.utcoffset() == PLUS_0545       # was +09:00 (this PC) before 0.13.2
    # with no zone anywhere it is this PC's, and the rule says so
    fc = _r(d, p, exif=_Exif(CAM), hint_time="2024-06-23T23:33:01")
    assert fc.zone_rule is None and fc.time_override.utcoffset() == timedelta(hours=9)


@pytest.mark.parametrize("where", ["photos", "own"])
def test_a_naive_photo_time_takes_the_exif_offset(tmp_path, pc_in_tokyo, where):
    kw = {where: {"time": "2024-06-23T23:40:00"}}
    d, p = _setup(tmp_path, **kw)
    fc = _r(d, p, exif=_Exif(CAM, utc=PLUS_0545))
    assert fc.zone_rule == "exif" and fc.time_override.utcoffset() == PLUS_0545


def test_a_naive_xmp_time_takes_the_exif_offset(tmp_path, pc_in_tokyo):
    xmp = XMP_FACET.format(time="2024-06-23T23:33:01", state="set")
    d, p = _setup(tmp_path, xmp=xmp)
    fc = _r(d, p, exif=_Exif(CAM, utc=PLUS_0545))
    assert fc.time_rule == "xmp" and fc.zone_rule == "exif" and fc.time_override.utcoffset() == PLUS_0545


def test_exif_offset_beats_the_folder_zone_and_the_photo_zone_beats_both(tmp_path):
    d, p = _setup(tmp_path, {"timezone": "America/Los_Angeles"})
    fc = _r(d, p, exif=_Exif(CAM, utc=PLUS_0545))
    assert fc.zone_rule == "exif" and not fc.timezone_set          # the camera's own record beats a folder guess
    d2, p2 = _setup(tmp_path / "b", {"timezone": "America/Los_Angeles"}, photos={"timezone": "Europe/Paris"})
    fc2 = _r(d2, p2, exif=_Exif(CAM, utc=PLUS_0545))
    assert fc2.zone_rule == "folder_photo" and fc2.timezone == "Europe/Paris"
    # the page sends the folder's own zone as the flag: still the folder's rule, still below EXIF
    fc3 = cfgmod.resolve(d, None, None, None, None, "America/Los_Angeles", photo=p, exif=_Exif(CAM, utc=PLUS_0545))
    assert fc3.zone_rule == "exif"


def test_a_set_time_with_its_own_offset_is_that_instant(tmp_path):
    d, p = _setup(tmp_path, {"timezone": "America/Los_Angeles"}, photos={"time": "2024-06-23T23:40:00+02:00"})
    fc = _r(d, p, exif=_Exif(CAM, utc=PLUS_0545))
    assert fc.zone_rule == "time" and fc.time_override.utcoffset() == timedelta(hours=2)


def test_camera_on_utc_the_folder_zone_beats_the_photos_own_site(tmp_path):
    # GPS from Paris, camera clock left on UTC: the folder says so; before 0.13.2 the site's zone (+02:00) won
    d, p = _setup(tmp_path, {"timezone": "UTC"})
    fc = _r(d, p, exif=_Exif(CAM, gps=[48.85, 2.35]))
    assert fc.site_rule == "exif_gps" and fc.zone_rule == "folder" and fc.timezone == "UTC"
    t = timeutil.true_time(CAM, fc.offset, fc.timezone, None, fc.timezone_set)
    assert t.utcoffset() == timedelta(0)
    # the same photo without a folder zone: the site's zone
    d2, p2 = _setup(tmp_path / "b")
    fc2 = _r(d2, p2, exif=_Exif(CAM, gps=[48.85, 2.35]))
    assert fc2.zone_rule == "site" and fc2.timezone == "Europe/Paris"


def test_a_fixed_offset_is_a_zone():
    assert timeutil.get_tz("+02:00").utcoffset(None) == timedelta(hours=2)
    assert timeutil.get_tz("UTC-7").utcoffset(None) == timedelta(hours=-7)
    assert timeutil.get_tz("+25:00") is None and timeutil.get_tz("Nowhere/Land") is None


# ------------------------------------------------------------------- DST ---

def test_dst_gap_and_fold_are_warned(tmp_path):
    la = "America/Los_Angeles"
    d, p = _setup(tmp_path, {"timezone": la})
    gap = _r(d, p, exif=_Exif(datetime(2026, 3, 8, 2, 30)))
    assert gap.zone_note == "gap" and "does not exist" in gap.zone_warning
    t = timeutil.true_time(datetime(2026, 3, 8, 2, 30), timedelta(0), la, None, True)
    assert (t.hour, t.minute, t.utcoffset()) == (3, 30, timedelta(hours=-7))
    fold = _r(d, p, exif=_Exif(datetime(2026, 11, 1, 1, 30)))
    assert fold.zone_note == "fold" and "twice" in fold.zone_warning
    assert timeutil.true_time(datetime(2026, 11, 1, 1, 30), timedelta(0), la, None, True).utcoffset() == timedelta(hours=-7)
    # a clock offset that lands in the gap is checked after it is added
    d2, p2 = _setup(tmp_path / "b", {"timezone": la, "clock_offset": "+1h"})
    assert _r(d2, p2, exif=_Exif(datetime(2026, 3, 8, 1, 30))).zone_note == "gap"
    # a set time in the gap
    d3, p3 = _setup(tmp_path / "c", {"timezone": la}, photos={"time": "2026-03-08T02:15:00"})
    fc3 = _r(d3, p3, exif=_Exif(CAM))
    assert fc3.zone_note == "gap" and fc3.time_override.utcoffset() == timedelta(hours=-7)
    # an ordinary night: none; a fixed EXIF offset never has one
    assert _r(d, p, exif=_Exif(CAM)).zone_note is None
    assert _r(d, p, exif=_Exif(datetime(2026, 3, 8, 2, 30), utc=timedelta(hours=-8))).zone_note is None


def test_the_time_step_says_the_zone_rule_and_the_dst_note(tmp_path):
    d, p = _setup(tmp_path, {"timezone": "America/Los_Angeles"})
    ex = _Exif(datetime(2026, 3, 8, 2, 30))
    fc = _r(d, p, exif=ex)
    t = timeutil.true_time(ex.datetime_original, fc.offset, fc.timezone, None, fc.timezone_set)
    st = steps.time_steps(fc, ex, t)[0]
    assert st["data"]["zone_rule"] == "folder" and st["data"]["zone_note"] == "gap"
    assert "camera clock's zone" in st["text"] and "does not exist" in st["text"]


def test_a_date_alone_is_not_a_time():
    with pytest.raises(ValueError):
        cfgmod.parse_time_flag("2024-06-23", "UTC")


# --------------------------------------------------------------- XMP rules ---

XMP_DATE_ONLY = """<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" photoshop:DateCreated="{v}"/>
</rdf:RDF></x:xmpmeta>"""


@pytest.mark.parametrize("v", ["2024-06-23", "2024:06:23", "2024-06"])
def test_a_date_only_photoshop_datecreated_is_never_a_capture_time(tmp_path, v):
    d, p = _setup(tmp_path, {"clock_offset": "+10m"}, xmp=XMP_DATE_ONLY.format(v=v))
    assert photoinfo.read_xmp(p).time is None
    assert _r(d, p, exif=_Exif(CAM)).time_rule == "exif_offset"


def _facet_marked(v):
    return XMP_DATE_ONLY.format(v=v).replace(
        'photoshop:DateCreated=', 'xmlns:facet="https://github.com/ncoevoet/facet/ns/1.0/" '
                                  'facet:CameraDateTimeOriginal="2024-06-23T23:30:01" photoshop:DateCreated=')


@pytest.mark.parametrize("xmp", [XMP_DATE_ONLY.format(v="2024-06-23T23:50:00"),   # another tool's IPTC field
                                 _facet_marked("2024-06-23T00:00:00"), _facet_marked("2024-06-23T00:00")])   # a date as midnight
def test_photoshop_datecreated_outside_facet_or_at_midnight_is_never_a_time(tmp_path, xmp):
    d, p = _setup(tmp_path, xmp=xmp)
    assert photoinfo.read_xmp(p).time is None


def test_a_full_photoshop_datecreated_from_facet_is_a_lower_fallback(tmp_path):
    # Facet v0.6.12 writes it beside exif:DateTimeOriginal; exif:DateTimeOriginal still wins when both are there
    d, p = _setup(tmp_path, xmp=_facet_marked("2024-06-23T23:50:00"))
    assert photoinfo.read_xmp(p).time == datetime(2024, 6, 23, 23, 50)
    assert _r(d, p, exif=_Exif(CAM)).time_rule == "xmp"
    both = _facet_marked("2024-06-23T23:50:00").replace(
        'photoshop:DateCreated=', 'xmlns:exif="http://ns.adobe.com/exif/1.0/" exif:DateTimeOriginal="2024-06-23T23:40:00" photoshop:DateCreated=')
    d2, p2 = _setup(tmp_path / "b", xmp=both)
    assert photoinfo.read_xmp(p2).time == datetime(2024, 6, 23, 23, 40)


def test_a_stale_facet_datestate_is_a_plain_xmp_time(tmp_path):
    # consistent: camera 23:30:01 + 3 min = 23:33:01
    d, p = _setup(tmp_path, xmp=XMP_FACET.format(time="2024-06-23T23:33:01", state="set"))
    x = photoinfo.read_xmp(p)
    assert x.date_set and not x.stale
    # another editor moved exif:DateTimeOriginal and left Facet's fields: no longer trusted as a correction
    d2, p2 = _setup(tmp_path / "b", {"clock_offset": "+10m"}, xmp=XMP_FACET.format(time="2024-06-23T23:30:02", state="set"))
    x2 = photoinfo.read_xmp(p2)
    assert not x2.date_set and x2.stale
    assert _r(d2, p2, exif=_Exif(CAM)).time_rule == "exif_offset"        # 1 s from the camera's: its copy
    assert photoinfo.summary(p2, {})["xmp"].get("stale") is True
    # stale but clearly different from the camera's time: still a real XMP time, as any editor's
    d3, p3 = _setup(tmp_path / "c", xmp=XMP_FACET.format(time="2024-06-23T23:50:00", state="set"))
    assert photoinfo.read_xmp(p3).stale and _r(d3, p3, exif=_Exif(CAM)).time_rule == "xmp"


def test_the_old_timeoffset_spelling_is_not_read(tmp_path):
    xmp = XMP_FACET.replace('facet:TimeCorrection="+3m"', 'facet:TimeOffset="+3m"').format(time="2024-06-23T23:33:01", state="set")
    d, p = _setup(tmp_path, xmp=xmp)
    x = photoinfo.read_xmp(p)
    assert x.correction is None and not x.date_set
    assert sync.facet_correction({"date_taken": "2024:06:23 23:33:01", "date_manually_set": 1,
                                  "date_taken_camera": "2024:06:23 23:30:01", "time_offset": "+3m"})["correction"] is None


# ------------------------------------------------------------- elevation ---

def test_a_site_flag_is_never_looked_up_online(tmp_path, monkeypatch):
    from astro_id import site as site_mod

    assert not hasattr(site_mod, "fetch_elevation")         # 0.15.1 (B-P24): no lookup left anywhere
    fc = cfgmod.resolve(tmp_path, None, None, "32.7,-117.0")
    assert fc.site.elev_m == 0.0 and fc.site_rule == "flag"
    assert cfgmod.resolve(tmp_path, None, None, "32.7,-117.0,140").site.elev_m == 140.0
    assert not hasattr(cfgmod, "site_with_elevation")


# ------------------------------------------------------ Copy solver notes ---

def test_solver_notes_carry_the_site_rule_never_the_position():
    fc = SimpleNamespace(site=cfgmod.Site(34.7123, -118.9876, 140.0, "Back yard"), site_rule="folder")
    st = steps.site_step(fc)
    assert "32.7" not in st["text"] and "from the folder" in st["text"]
    assert st["data"]["lat"] == 34.71                     # the viewer's Location tab still reads it
    old = {"text": "Site set (34.71, -118.98) from the folder: Sun, Moon and planets computed from it", "stage": "site",
           "data": {"site_set": True, "lat": 34.71, "lon": -118.98, "elev_m": 140, "site_rule": "folder"}}
    blob = steps.debug_info({"solved": True, "grade": "A", "steps": [old, st]}, "x")
    text = json.dumps(blob)
    assert "34.71" not in text and "-118.98" not in text and "Back yard" not in text
    sd = [s for s in blob["fine_details"]["step_data"] if s["stage"] == "site"]
    assert sd and all(s.get("site_rule") == "folder" and "lat" not in s for s in sd)


# ----------------------------------------------------------- capture block ---

def _fc(**kw):
    base = dict(zone_rule="exif", site_rule="folder", tolerance_min=15.0, timezone=None, zone_note=None,
                share_site=False, site=cfgmod.Site(32.7, -117.0, 140.0))
    base.update(kw)
    return SimpleNamespace(**base)


def test_capture_block_shape_and_site_opt_in():
    fr = {"true_time": "2024-06-23T23:40:01+05:45", "time_rule": "exif_offset", "time_source": "config",
          "capture": capturemod.base(_fc(), _Exif(CAM))}
    c = capturemod.finish(fr)
    assert list(c) == ["time_utc", "utc_offset_min", "zone", "time_rule", "zone_rule", "camera_time", "correction_s",
                       "tolerance_min", "confirmed", "site_rule"]
    assert c["time_utc"] == "2024-06-23T17:55:01Z" and c["utc_offset_min"] == 345 and c["zone"] == "+05:45"
    assert c["correction_s"] == 600 and c["confirmed"] is True and c["tolerance_min"] == 15 and "site" not in c
    on = capturemod.finish({**fr, "capture": capturemod.base(_fc(share_site=True, timezone="Asia/Kathmandu"), _Exif(CAM))})
    assert on["site"] == {"lat": 32.7, "lon": -117.0, "elev_m": 140.0} and on["zone"] == "Asia/Kathmandu"
    # an unconfirmed camera time, a sky date, the PC clock
    assert capturemod.finish({**fr, "time_source": "exif", "time_rule": "exif"})["confirmed"] is False
    sky = capturemod.finish({**fr, "time_source": "sky", "time_rule": "sky"})
    assert sky["confirmed"] is False and sky["correction_s"] is None
    clock = capturemod.finish({"true_time": None, "time_rule": "clock", "time_source": "clock",
                               "capture": capturemod.base(_fc(), _Exif(None))})
    assert clock["time_utc"] is None and clock["zone_rule"] is None and clock["camera_time"] is None
    # a second finish keeps the zone name
    assert capturemod.finish({**fr, "capture": on})["zone"] == "Asia/Kathmandu"


def test_share_site_is_a_folder_setting(tmp_path):
    d, p = _setup(tmp_path, {"share_site": True, "site": {"lat": 32.7, "lon": -117.0}})
    assert _r(d, p, exif=_Exif(CAM)).share_site is True
    d2, p2 = _setup(tmp_path / "b", {"site": {"lat": 32.7, "lon": -117.0}})
    assert _r(d2, p2, exif=_Exif(CAM)).share_site is False


def test_the_annotation_payload_carries_capture_beside_quality():
    result = {"solved": True, "annotations": {"version": 1, "items": []}, "quality": {"version": 1},
              "capture": {"time_utc": "2024-06-23T17:55:01Z", "zone_rule": "exif"}}
    out = sync.annotation_payload(result)
    assert out["quality"] == {"version": 1} and out["capture"]["zone_rule"] == "exif"
    assert "capture" not in sync.annotation_payload({**result, "capture": None})


def test_the_position_goes_to_facet_only_when_the_folder_shares_it():
    site = steps.site_step(SimpleNamespace(site=cfgmod.Site(34.7123, -118.9876, 140.0), site_rule="folder"))
    result = {"solved": True, "annotations": {"version": 1, "items": []}, "steps": [site],
              "capture": {"site_rule": "folder"}}
    sent = sync.annotation_payload(result)["calibration"]["steps"][0]
    assert "lat" not in sent["data"] and "lon" not in sent["data"] and sent["data"]["site_rule"] == "folder"
    assert "32.7" not in json.dumps(sync.annotation_payload(result))
    # the standalone sidecar stays on this computer: the viewer's Location tab still reads the position
    assert sync.annotation_payload(result, local=True)["calibration"]["steps"][0]["data"]["lat"] == 34.71
    # the folder opted in (share_site): the capture block and the step carry it
    shared = {**result, "capture": {"site_rule": "folder", "site": {"lat": 34.7123, "lon": -118.9876, "elev_m": 140.0}}}
    assert sync.annotation_payload(shared)["calibration"]["steps"][0]["data"]["lat"] == 34.71


def test_the_frame_result_carries_capture(tmp_path, monkeypatch):
    from astro_id import pipeline
    from test_site_time import photo

    p = photo(tmp_path / "a.jpg", when="2024:06:23 23:30:01", offset_time="+05:45")
    fr = pipeline.empty_frame(p)
    pipeline._frame_time(p, fr, "+10m", None, None, None, None, None)
    pipeline._explain(fr)
    c = fr["capture"]
    assert c["zone_rule"] == "exif" and c["utc_offset_min"] == 345 and c["correction_s"] == 600
    assert c["camera_time"] == "2024-06-23T23:30:01" and c["time_rule"] == "exif_offset"


# ------------------------------------------------- Facet owns time and site ---

class _Http:
    """A password Facet client: capture_date preview/apply and PUT /api/photo/gps."""
    can_write, scoped = True, False

    def __init__(self, routes=True, refuse=False):
        self.routes, self.refuse, self.calls = routes, refuse, []

    def _probe(self, method, path, **kw):
        return 422 if self.routes else 404

    def request(self, method, path, *, params=None, json=None, ok=(200,)):
        self.calls.append((method, path, json or params))
        if self.refuse:
            raise FacetError("read-only photo", 403)
        body = {"changed": 1, "preview_token": "tok"} if path.endswith("preview") else {"changed": 1}
        return SimpleNamespace(json=lambda: body)

    def photo(self, path):
        return {"path": path, "date_taken": "2024:06:23 23:40:01", "date_manually_set": 1}


class _Mcp:
    def __init__(self, tools, answer=None):
        self._t, self.calls, self.answer = set(tools), [], answer or {}

    def tools(self):
        return self._t

    def call(self, tool, args=None):
        self.calls.append((tool, args))
        return self.answer.get(tool, {})

    def photo(self, path):
        return {"path": path}


def test_the_adapter_feature_detects_and_shifts_by_the_difference():
    h = _Http()
    w = capture_write.CaptureWriter(h)
    assert w.can() == {"time": True, "site": True, "time_reset": True, "site_reset": True}
    w.set_time("/lib/a.jpg", datetime(2024, 6, 23, 23, 40, 1), datetime(2024, 6, 23, 23, 30, 1))
    assert h.calls[0] == ("POST", "/api/photos/capture_date/preview", {"photo_paths": ["/lib/a.jpg"], "offset_seconds": 600})
    assert h.calls[1][2]["preview_token"] == "tok"
    w.set_site("/lib/a.jpg", 32.7, -117.0)
    assert h.calls[-1] == ("PUT", "/api/photo/gps", {"path": "/lib/a.jpg", "gps_latitude": 32.7, "gps_longitude": -117.0})
    none = {"time": False, "site": False, "time_reset": False, "site_reset": False}
    assert capture_write.CaptureWriter(_Http(routes=False)).can() == none
    assert capture_write.CaptureWriter(_Mcp({"search_photos", "set_gps"})).can() == none   # no capture.write
    m2 = _Mcp({"set_capture_time", "set_photo_gps"})          # Facet PLUGIN_BOUNDARY v0.6.12 (capture.write)
    w2 = capture_write.CaptureWriter(m2)
    assert w2.can() == {"time": True, "site": True, "time_reset": False, "site_reset": False}
    w2.set_time("/lib/a.jpg", datetime(2024, 6, 23, 23, 40, 1, tzinfo=timezone(timedelta(hours=2))), None)
    assert m2.calls[0] == ("set_capture_time", {"path": "/lib/a.jpg", "time": "2024-06-23T23:40:01"})   # wall time, no zone
    w2.set_site("/lib/a.jpg", 32.7, -117.0)
    assert m2.calls[1] == ("set_photo_gps", {"path": "/lib/a.jpg", "latitude": 32.7, "longitude": -117.0, "overwrite": False})


def _app(client, tmp_path, photos_cfg=None, folder_tz="+02:00"):
    a = SimpleNamespace(client=client, photos={"/lib/a.jpg": {"path": "/lib/a.jpg", "date_taken": "2024:06:23 23:30:01"}},
                        folder_config=lambda path: {"photos": photos_cfg or {}, **({"timezone": folder_tz} if folder_tz else {})})
    a._capture_writer = lambda: App._capture_writer(a)
    a._camera_zone = lambda *args: App._camera_zone(a, *args)
    return a


def test_set_for_this_photo_goes_to_facet_when_it_can(tmp_path):
    local = tmp_path / "a.jpg"
    local.write_bytes(b"")
    h = _Http()
    a = _app(h, tmp_path)
    change, clear = {"time": "2024-06-23T23:40:01+02:00", "clock_offset": None, "site": {"lat": 32.7, "lon": -117.0}}, []
    out = App._facet_capture(a, "/lib/a.jpg", local, change, clear)
    assert out == {"time": "set", "site": "set"}
    assert change == {}                                        # the folder's camera clock zone stays with astro-id
    assert set(clear) == {"time", "clock_offset", "site"}      # no copy left in astro-id's file
    assert h.calls[0][2]["offset_seconds"] == 600 and a.photos["/lib/a.jpg"]["date_manually_set"] == 1


def test_a_time_typed_with_an_offset_goes_to_facet_as_the_camera_clocks_wall_time(tmp_path):
    """Facet v0.6.12 takes a wall time with no zone, in the camera clock's zone: a camera left on UTC (folder zone),
    a time typed in local summer time (+02:00) is sent as the UTC wall time; with no known zone it stays local."""
    local = tmp_path / "a.jpg"
    local.write_bytes(b"")
    m = _Mcp({"set_capture_time", "set_photo_gps"})
    App._facet_capture(_app(m, tmp_path, folder_tz="UTC"), "/lib/a.jpg", local, {"time": "2024-06-23T23:40:01+02:00"}, [])
    assert m.calls[0] == ("set_capture_time", {"path": "/lib/a.jpg", "time": "2024-06-23T21:40:01"})
    # a zone set for this photo beats the folder's
    m2 = _Mcp({"set_capture_time"})
    App._facet_capture(_app(m2, tmp_path, folder_tz="UTC"), "/lib/a.jpg", local,
                       {"time": "2024-06-23T23:40:01+02:00", "timezone": "America/Los_Angeles"}, [])
    assert m2.calls[0][1]["time"] == "2024-06-23T14:40:01"
    # no zone known: not sent to Facet (it would land off by the zone difference); kept in astro-id's file
    m3 = _Mcp({"set_capture_time"})
    change, clear = {"time": "2024-06-23T23:40:01+02:00"}, []
    assert App._facet_capture(_app(m3, tmp_path, folder_tz=None), "/lib/a.jpg", local, change, clear) == {}
    assert m3.calls == [] and change == {"time": "2024-06-23T23:40:01+02:00"} and clear == []
    # a time with no zone is the photo's own wall time already
    m4 = _Mcp({"set_capture_time"})
    App._facet_capture(_app(m4, tmp_path, folder_tz=None), "/lib/a.jpg", local, {"time": "2024-06-23T23:40:01"}, [])
    assert m4.calls[0][1]["time"] == "2024-06-23T23:40:01"


def test_set_for_this_photo_falls_back_to_astro_ids_file(tmp_path):
    local = tmp_path / "a.jpg"
    local.write_bytes(b"")
    # an older Facet: no routes, nothing written to Facet, the change is left for astro-id's file
    change = {"time": "2024-06-23T23:40:01"}
    assert App._facet_capture(_app(_Http(routes=False), tmp_path), "/lib/a.jpg", local, change, []) == {}
    assert change == {"time": "2024-06-23T23:40:01"}
    # Facet refuses: said, and the change is left too
    change, clear = {"time": "2024-06-23T23:40:01"}, []
    out = App._facet_capture(_app(_Http(refuse=True), tmp_path), "/lib/a.jpg", local, change, clear)
    assert out["time"] == "refused" and "read-only" in out["message"] and change == {"time": "2024-06-23T23:40:01"}


def test_clear_resets_facet_only_when_astro_ids_file_has_no_copy(tmp_path):
    local = tmp_path / "a.jpg"
    local.write_bytes(b"")
    h = _Http()
    clear = ["time"]
    out = App._facet_capture(_app(h, tmp_path, {"a.jpg": {"time": "2024-06-23T23:40:01"}}), "/lib/a.jpg", local, {}, clear)
    assert out == {} and clear == ["time"] and not h.calls             # the copy in [photos] is cleared first
    clear = ["time"]
    out = App._facet_capture(_app(h, tmp_path), "/lib/a.jpg", local, {}, clear)
    assert out == {"time": "reset"} and clear == [] and h.calls[-1][:2] == ("DELETE", "/api/photo/capture_date")


def test_add_on_mode_keeps_yours_when_facet_keeps_the_photos_own_gps(tmp_path):
    local = tmp_path / "a.jpg"
    local.write_bytes(b"")
    m = _Mcp({"set_capture_time", "set_photo_gps"}, {"set_photo_gps": {"changed": 0, "skipped_reason": "has_position"}})
    change, clear = {"site": {"lat": 32.7, "lon": -117.0}}, []
    out = App._facet_capture(_app(m, tmp_path), "/lib/a.jpg", local, change, clear)
    assert out == {"site": "kept", "site_skipped": "has_position"} and change["site"] == {"lat": 32.7, "lon": -117.0}
    # add-on mode has no reset tool: Clear only removes astro-id's own copy
    clear = ["time", "site"]
    assert App._facet_capture(_app(m, tmp_path), "/lib/a.jpg", local, {}, clear) == {} and clear == ["time", "site"]


def test_install_asks_for_capture_write_only_when_told(tmp_path):
    from astro_id.facet import install

    base = install.manifest(Path("uv"), tmp_path)
    assert "capture.write" not in base["permissions"]           # an older Facet refuses a permission it does not know
    assert install.manifest(Path("uv"), tmp_path, capture_write=True)["permissions"][-1] == "capture.write"
    assert "capture.write" not in install.manifest(Path("uv"), tmp_path, older_facet=True, capture_write=True)["permissions"]


def test_a_seven_year_clock_error_goes_to_facet_in_steps_of_at_most_366_days():
    """Facet c530f95d6: one set_capture_time moves at most 366 days (else invalid_input "shift_too_large"); a camera
    clock years off is set in absolute steps, the last one the target."""
    m = _Mcp({"set_capture_time"})
    cam, target = datetime(2017, 6, 23, 23, 30, 1), datetime(2024, 6, 23, 23, 40, 1)
    out = capture_write.CaptureWriter(m).set_time("/lib/a.jpg", target, cam)
    sent = [datetime.fromisoformat(a["time"]) for _tool, a in m.calls]
    assert sent[-1] == target and out["steps"] == len(sent) == 7          # 2557 days: 6 steps of 366 + the rest
    prev = cam
    for t in sent:
        assert timedelta(0) < t - prev <= capture_write.MAX_STEP
        prev = t
    # backwards too; within 366 days it is one call
    m2 = _Mcp({"set_capture_time"})
    capture_write.CaptureWriter(m2).set_time("/lib/a.jpg", cam, target)
    assert datetime.fromisoformat(m2.calls[-1][1]["time"]) == cam and len(m2.calls) == 7
    m3 = _Mcp({"set_capture_time"})
    capture_write.CaptureWriter(m3).set_time("/lib/a.jpg", target, target - timedelta(days=366))
    assert len(m3.calls) == 1


def test_a_stepped_shift_stops_on_the_first_refusal_and_says_where_facet_is():
    class _Refuse(_Mcp):
        def call(self, tool, args=None):
            self.calls.append((tool, args))
            if len(self.calls) == 3:
                raise FacetError("not_found", 404, code="not_found")
            return {}
    m = _Refuse({"set_capture_time"})
    with pytest.raises(FacetError) as e:
        capture_write.CaptureWriter(m).set_time("/lib/a.jpg", datetime(2024, 6, 23), datetime(2017, 6, 23))
    assert len(m.calls) == 3 and "step 3 of" in str(e.value) and m.calls[1][1]["time"] in str(e.value)
