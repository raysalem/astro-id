import json

import pytest

from astro_id.config import Site, parse_site, resolve
from astro_id.site import merge_config, parse_latlon, parse_maps_url, run_site
from conftest import read_cfg

DMS = "32°36'23.0\"N 116°19'26.0\"W"


@pytest.mark.parametrize("text,lat,lon", [
    ("32.6064, -116.3239", 32.6064, -116.3239),
    ("(32.6064,-116.3239)", 32.6064, -116.3239),
    ("32.6064 -116.3239", 32.6064, -116.3239),
    ("https://www.google.com/maps/@32.6064,-116.3239,15z", 32.6064, -116.3239),
    ("https://www.google.com/maps/place/Somewhere/@32.60,-116.32,17z/data=!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d32.6064!4d-116.3239",
     32.6064, -116.3239),
    ("https://maps.google.com/?q=32.6064,-116.3239", 32.6064, -116.3239),
    (DMS, 32.606389, -116.323889),
])
def test_parse_latlon(text, lat, lon):
    a, b = parse_latlon(text)
    assert a == pytest.approx(lat, abs=1e-5) and b == pytest.approx(lon, abs=1e-5)


@pytest.mark.parametrize("bad", ["", "hello", "95, 10", "https://www.google.com/maps/search/coffee"])
def test_parse_latlon_rejects(bad):
    with pytest.raises(ValueError):
        parse_latlon(bad)


def test_maps_url_prefers_pin_over_view():
    url = "https://www.google.com/maps/place/X/@10.0,20.0,15z/data=!3m1!4b1!8m2!3d11.5!4d21.5"
    assert parse_maps_url(url) == (11.5, 21.5)
    assert parse_maps_url("no coords here") is None


def test_bp24_no_online_elevation_lookup_is_left():
    """B-P24 (0.15.1): the USGS lookup is gone everywhere, not only for --site."""
    import astro_id.site as S

    for name in ("EPQS", "parse_epqs", "fetch_elevation"):
        assert not hasattr(S, name)


def test_merge_keeps_time_settings():
    old = {"clock_offset": "+1h", "time_tolerance_min": 5, "timezone": "America/Denver", "extra": 1}
    out = merge_config(old, Site(1.0, 2.0, 3.0, "X"))
    assert out["clock_offset"] == "+1h" and out["time_tolerance_min"] == 5 and out["timezone"] == "America/Denver"
    assert out["site"] == {"name": "X", "lat": 1.0, "lon": 2.0, "elev_m": 3.0}
    assert out["extra"] == 1
    fresh = merge_config({}, Site(1.0, 2.0, 0.0, "Y"), offset="+2559d11h08m")
    assert fresh["clock_offset"] == "+2559d11h08m" and fresh["time_tolerance_min"] == 15


def _scripted(answers):
    it = iter(answers)
    return lambda prompt: next(it)


def test_run_site_non_interactive(tmp_path):
    rc = run_site(tmp_path, ask=_scripted(["https://www.google.com/maps/@45.5,7.25,15z", "1100", "Dark Site",
                                           "+2559d11h08m", "y"]),
                  say=lambda m: None, open_browser=lambda s: None)
    assert rc == 0
    cfg = read_cfg(tmp_path / "astro-id.json")
    assert cfg["site"]["name"] == "Dark Site" and cfg["site"]["elev_m"] == 1100.0
    assert cfg["clock_offset"] == "+2559d11h08m"
    # second run keeps the offset (no offset question) and takes a typed elevation
    rc = run_site(tmp_path, ask=_scripted(["10, 20", "1500", "", "y"]), say=lambda m: None,
                  open_browser=lambda s: None)
    cfg = read_cfg(tmp_path / "astro-id.json")
    assert rc == 0 and cfg["site"] == {"name": "Dark Site", "lat": 10.0, "lon": 20.0, "elev_m": 1500.0}
    assert cfg["clock_offset"] == "+2559d11h08m"


def test_bp24_site_command_elevation_is_typed_or_unknown(tmp_path, _isolated_last_site):
    """B-P24 (0.15.1): `astro-id site` never asks the internet; a blank elevation is unknown (saved as none, said as
    "unknown", never "0 m"), a typed one is kept, and a kept spot keeps the elevation typed before."""
    said = []
    rc = run_site(tmp_path, ask=_scripted(["45.5, 7.25", "", "Ridge", "+0m", "y"]), say=said.append,
                  open_browser=lambda s: None)
    cfg = read_cfg(tmp_path / "astro-id.toml")
    assert rc == 0 and cfg["site"].get("elev_m") is None
    assert any("elev unknown" in m for m in said) and not any(" 0 m" in m for m in said)
    rc = run_site(tmp_path, ask=_scripted(["", "812m", "", "y"]), say=said.append, open_browser=lambda s: None)
    assert rc == 0 and read_cfg(tmp_path / "astro-id.toml")["site"]["elev_m"] == 812.0
    asked = []
    run_site(tmp_path, ask=lambda q: (asked.append(q), {0: "", 1: "", 2: "", 3: "y"}[len(asked) - 1])[1],
             say=lambda m: None, open_browser=lambda s: None)
    assert "blank = 812 m" in asked[1] and read_cfg(tmp_path / "astro-id.toml")["site"]["elev_m"] == 812.0


def test_run_site_declined_writes_nothing(tmp_path):
    rc = run_site(tmp_path, ask=_scripted(["1, 2", "", "N", "", "n"]), say=lambda m: None,
                  open_browser=lambda s: None)
    assert rc == 1 and not (tmp_path / "astro-id.json").exists() and not (tmp_path / "astro-id.toml").exists()


def test_config_resolution_flags_override(tmp_path):
    sub = tmp_path / "night" / "frames"
    sub.mkdir(parents=True)
    (tmp_path / "night" / "astro-id.json").write_text(json.dumps(
        {"clock_offset": "+1h", "time_tolerance_min": 10, "timezone": "UTC", "site": {"lat": 1, "lon": 2, "elev_m": 3}}))
    assert resolve(sub, None, None, None).site is None                 # a parent's file never applies
    (sub / "astro-id.json").write_text((tmp_path / "night" / "astro-id.json").read_text())
    fc = resolve(sub, None, None, None)
    assert fc.time_source == "config" and fc.tolerance_min == 10 and fc.site.lat == 1 and fc.offset.seconds == 3600
    fc = resolve(sub, "+2h", "20m", "5,6,7")
    assert fc.offset.seconds == 7200 and fc.tolerance_min == 20
    assert (fc.site.lat, fc.site.lon, fc.site.elev_m) == (5, 6, 7)
    assert parse_site("1,2").elev_m == 0.0
    with pytest.raises(ValueError):
        parse_site("1")


def test_no_config_means_exif_time(tmp_path, monkeypatch):
    import astro_id.config as cfg

    monkeypatch.setattr(cfg, "find_config", lambda folder: None)
    fc = resolve(tmp_path, None, None, None)
    assert fc.time_source == "exif" and fc.offset.total_seconds() == 0 and fc.site is None
    assert fc.tolerance_min == 15


# ---- R-LOC: the add-on's location input (PLUGIN_BOUNDARY.md v0.3 §6a) ----

from astro_id.site import parse_location  # noqa: E402

DMS_N = "32°36'23\"N 116°19'26\"W"


@pytest.mark.parametrize("text,want", [
    ("https://earth.google.com/web/@32.60642,-116.32391,1103.8521a,780.2d,35y,0h,0t,0r/data=CgRCAggB",
     (32.60642, -116.32391, 1103.8521)),
    ("https://earth.google.com/web/search/Tierra+del+Sol/@32.6064,-116.3239,1100a,500d,35y,0h,0t,0r",
     (32.6064, -116.3239, 1100.0)),
    ("https://earth.google.com/web/@-33.9,18.4,-12.5a,100d,35y,0h,0t,0r", (-33.9, 18.4, -12.5)),
    ("https://www.google.com/maps/@32.61,-116.32,15z", (32.61, -116.32, None)),
    ("https://www.google.com/maps/@32.61,-116.32,800m/data=!3m1!1e3", (32.61, -116.32, None)),
    ("https://www.google.com/maps/place/X/@32.6,-116.3,17z/data=!4m6!3m5!1s0!8m2!3d32.6064!4d-116.3239",
     (32.6064, -116.3239, None)),
    ("32.6064, -116.3239", (32.6064, -116.3239, None)),
    ("32.6064, -116.3239, 1100", (32.6064, -116.3239, 1100.0)),
    ("(32.6064 -116.3239 1100.5m)", (32.6064, -116.3239, 1100.5)),
    ("-33.8568, 151.2153", (-33.8568, 151.2153, None)),
])
def test_parse_location_urls_and_decimal(text, want):
    lat, lon, elev = parse_location(text)
    assert (round(lat, 6), round(lon, 6), elev) == want


@pytest.mark.parametrize("text,elev", [(DMS_N, None), (DMS_N + " 1100 m", 1100.0), (DMS_N + ", 1100m", 1100.0),
                                       ("32 36 23N 116 19 26W", None)])
def test_parse_location_dms(text, elev):
    if text.startswith("32 36"):
        with pytest.raises(ValueError):       # DMS needs degree marks; bare numbers are three decimals
            parse_location(text)
        return
    lat, lon, e = parse_location(text)
    assert abs(lat - 32.606389) < 1e-5 and abs(lon + 116.323889) < 1e-5 and e == elev


@pytest.mark.parametrize("bad", ["", "hello", "https://earth.google.com/web/", "https://www.google.com/maps/place/X",
                                 "95, 10", "10, 190", "1, 2, 3, 4", "32°36'23\"N"])
def test_parse_location_rejects(bad):
    with pytest.raises(ValueError):
        parse_location(bad)


# ---- no personal default site; suggestion order: folder -> last saved on this machine -> none

def _run(tmp_path, answers, opened=None, **kw):
    said = []
    rc = run_site(tmp_path, ask=_scripted(answers), say=said.append,
                  open_browser=(opened.append if opened is not None else (lambda s: None)), **kw)
    return rc, said


def test_no_default_site_constant():
    import astro_id.site as S

    assert not hasattr(S, "DEFAULT_SITE")


def test_enter_alone_saves_nothing(tmp_path, _isolated_last_site):
    opened = []
    # Enter at the coordinates prompt is refused (asked again), then Enter at "Save?" declines: nothing written
    rc, said = _run(tmp_path, ["", "", "5, 6", "", "", "", ""], opened)
    assert opened == [None]                       # the map opens on a neutral world view, not on any site
    assert rc == 1                                # Save? [y/N] answered blank = no
    assert not (tmp_path / "astro-id.toml").exists() and not _isolated_last_site.exists()
    assert any("required" in m for m in said)


def test_neutral_map_url():
    from astro_id.site import maps_url

    assert "32.6" not in maps_url(None) and "116.3" not in maps_url(None)


def test_last_used_site_is_suggested(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(); b.mkdir()
    rc, _ = _run(a, ["10, 20", "", "Camp", "+0m", "y"])
    assert rc == 0
    opened = []
    rc, said = _run(b, ["", "", "", "+0m", "y"], opened)         # blank keeps the suggestion (= folder a's site)
    assert rc == 0 and (opened[0].lat, opened[0].lon, opened[0].name) == (10.0, 20.0, "Camp")
    cfg = read_cfg(b / "astro-id.json")
    assert (cfg["site"]["lat"], cfg["site"]["lon"], cfg["site"]["name"]) == (10.0, 20.0, "Camp")


def test_folder_site_beats_last_used(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(); b.mkdir()
    _run(a, ["10, 20", "", "Camp", "+0m", "y"])
    (b / "astro-id.json").write_text(json.dumps({"clock_offset": "", "site": {"name": "Own", "lat": 1, "lon": 2, "elev_m": 3}}))
    opened = []
    _run(b, ["", "", "", "n"], opened)
    assert opened[0].name == "Own"


def test_declined_save_does_not_remember(tmp_path, _isolated_last_site):
    _run(tmp_path, ["10, 20", "", "Camp", "+0m", "n"])
    assert not _isolated_last_site.exists()


def test_owner_2026_12_06_place_search_parses_nominatim_and_sends_only_the_text(monkeypatch):
    """Owner 2026-12-06: "type grand palisades". The place search asks OpenStreetMap Nominatim with the typed text and
    a generic application name, and returns name and coordinates; a failed lookup is one plain sentence."""
    import requests

    from astro_id import site

    seen = {}

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return [{"lat": "37.0983", "lon": "-118.5165", "name": "The Palisades",
                     "display_name": "The Palisades, Inyo County, California, United States"},
                    {"lat": "bad", "lon": "0"}, {"lat": "95", "lon": "0", "name": "off the globe"}]

    def get(url, params=None, headers=None, timeout=None):
        seen.update(url=url, params=params, headers=headers)
        return R()

    monkeypatch.setattr(requests, "get", get)
    out = site.geocode("grand palisades")
    assert out == [{"name": "The Palisades, Inyo County, California, United States", "short": "The Palisades",
                    "lat": 37.0983, "lon": -118.5165}]
    assert seen["url"] == site.NOMINATIM and seen["params"]["q"] == "grand palisades"
    assert seen["headers"] == {"User-Agent": site.GEOCODE_AGENT} and "viewbox" not in seen["params"]
    site.geocode("grand palisades", near=(32.6, -116.3))
    assert seen["params"]["viewbox"] == "-122.3,37.6,-110.3,27.6"     # nearby ranks first; not a limit

    def down(*a, **k):
        raise requests.ConnectionError("x")

    monkeypatch.setattr(requests, "get", down)
    import pytest
    with pytest.raises(ValueError, match="did not answer"):
        site.geocode("grand palisades")
    with pytest.raises(ValueError, match="type a place name"):
        site.geocode("  ")


def test_bp24_an_unknown_elevation_is_never_shown_as_0_m(tmp_path):
    """B-P24 (0.15.1): a site with no elevation is computed at 0 m but reported as unknown: the site step the
    viewer's Location tab reads carries no elev_m (the tab said "0 m"); a typed 0 stays 0."""
    from types import SimpleNamespace

    from astro_id.config import parse_site, site_from_dict
    from astro_id.steps import site_step

    for s in (parse_site("45.5,7.25"), site_from_dict({"lat": 45.5, "lon": 7.25})):
        assert s.elev_m == 0.0 and s.elev_known is False
        assert site_step(SimpleNamespace(site=s, site_rule="folder"))["data"].get("elev_m") is None
    typed = site_from_dict({"lat": 45.5, "lon": 7.25, "elev_m": 0})
    assert typed.elev_known and site_step(SimpleNamespace(site=typed, site_rule="folder"))["data"]["elev_m"] == 0
    assert parse_site("45.5,7.25") == parse_site("45.5,7.25,0")      # the sums are the same
