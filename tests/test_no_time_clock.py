"""B-E6 (0.12.12): a photo with no time of its own stays unconfirmed, whatever clock offset its folder states.

Before the fix, a folder whose ``astro-id.json`` states a ``clock_offset`` (the standalone page always saves ``+0m``)
made ``identify`` treat the PC clock as a confirmed time: the Sun, Moon and planets were not capped at candidate and,
with a site, the horizon check ran at today's clock and dropped catalogue objects the fit did not see (here 3 of 25
at a PC clock 60 days after the photo). The steps said "not capped, because the folder states a clock offset"."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from PIL import Image

import test_synthetic as T
from test_synthetic import stub_astap  # noqa: F401  (fixture)
from astro_id import pipeline

SITE = {"lat": 32.6064, "lon": -116.3239, "elev_m": 1100}


def _clock(t: datetime):
    class Clock(datetime):
        """``datetime.now`` frozen at ``t``: the PC clock a photo with no time is computed at."""

        @classmethod
        def now(cls, tz=None):
            return t if tz is None else t.astimezone(tz)
    return Clock


@pytest.fixture(scope="module")
def no_time_frame(tmp_path_factory):
    d = tmp_path_factory.mktemp("notime")
    p = d / "SYN0007.JPG"
    T.render(p, "2026:11:08 05:15:00")
    im = Image.open(p)
    exif = im.getexif()
    del exif.get_ifd(0x8769)[36867]      # no DateTimeOriginal: the photo has no time of its own
    im.load()
    im.save(p, "JPEG", quality=95, exif=exif)
    return p


def _solve(capsys, monkeypatch, p, folder_cfg: dict, days: float) -> dict:
    (p.parent / "astro-id.json").write_text(json.dumps(folder_cfg), encoding="utf-8")
    monkeypatch.setattr(pipeline, "datetime", _clock(T.T_TRUE + timedelta(days=days)))
    monkeypatch.setattr(pipeline, "_date_fit", lambda *a, **k: None)   # no planet date: the PC clock is used
    return T.run_cli(capsys, ["solve", str(p), "--json", "--no-overlay", "--no-fallback", "--no-results-file",
                              "--no-quality", "--overlay-dir", str(p.parent / "out")])["results"][0]


def _named(fr) -> list[tuple]:
    return sorted((o["name"], o["confidence"], o.get("placed")) for o in fr["objects"])


@pytest.mark.parametrize("days", [-60, 1])
@pytest.mark.parametrize("offset", ["+0m", "+2h"])
def test_a_stated_offset_changes_nothing_for_a_photo_with_no_time(no_time_frame, stub_astap, capsys, monkeypatch,
                                                                  days, offset):
    """The same photo, the same PC clock: a folder offset (any value) gives exactly what no offset gives."""
    stated = _solve(capsys, monkeypatch, no_time_frame, {"clock_offset": offset, "site": SITE}, days)
    plain = _solve(capsys, monkeypatch, no_time_frame, {"site": SITE}, days)
    assert stated["solved"] and stated["time_source"] == "clock" and stated["true_time"] is None
    assert _named(stated) == _named(plain)
    time_step = next(s for s in stated["steps"] if s["stage"] == "time")
    assert "held (shown, not tagged)" in time_step["text"]


def test_no_photo_time_drops_nothing_by_the_horizon_and_caps_the_bodies(no_time_frame, stub_astap, capsys,
                                                                       monkeypatch):
    """At a PC clock far from the photo's night (60 days on), with a site and +0m: every catalogue object named
    without a site is still named, and no Sun, Moon or planet the photo does not show scores above candidate."""
    with_site = _solve(capsys, monkeypatch, no_time_frame, {"clock_offset": "+0m", "site": SITE}, -60)
    no_site = _solve(capsys, monkeypatch, no_time_frame, {"clock_offset": "+0m"}, -60)
    fixed = lambda fr: {o["name"] for o in fr["objects"] if o["kind"] not in ("planet", "moon", "sun")}  # noqa: E731
    assert fixed(with_site) == fixed(no_site)
    bodies = [o for o in with_site["objects"] if o["kind"] in ("planet", "moon", "sun") and o.get("placed") != "photo"]
    assert bodies and all(o.get("held") == "clock" and o["taggable"] is False for o in bodies)
