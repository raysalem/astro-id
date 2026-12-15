"""tools/golden.py: name matching, scoring, bands, monotonic checks, the CSV baseline and the Astrometry.net step.
Synthetic payloads only: no photos, no ASTAP, no network."""
from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("golden", ROOT / "tools" / "golden.py")
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)

DEFAULT = G.make_settings("default")[0]


def payload(items, centre=(10.0, 20.0), fov=(30.0, 20.0)):
    return {"version": 1, "image": {"width": 4000, "height": 3000},
            "groups": [{"id": g, "default": True} for g in ("constellation", "planet", "catalog", "asterism", "star")],
            "metrics": [{"key": "mag", "min": -5, "max": 15, "default": 15, "direction": "max"}],
            "score": {"min": 0, "max": 100, "default": 65}, "items": items,
            "calibration": {"center_ra_deg": centre[0], "center_dec_deg": centre[1], "fov_deg": list(fov)}}


def pt(id_, label, group, x, y, score=90, mag=None):
    it = {"id": id_, "label": label, "group": group, "score": score, "shape": "point", "x": x, "y": y}
    if mag is not None:
        it["values"] = {"mag": mag}
    return it


def gold(objs, solve=None):
    return {"photo": "p.jpg", "solve": solve, "time": None, "objects": objs}


def ob(name, kind, cls, x=None, y=None, tol=20):
    return {"name": name, "kind": kind, "class": cls, "x": x, "y": y, "tol_px": tol}


# --------------------------------------------------------------- matching ---

def test_name_keys_designation_and_common_name():
    k = G.name_keys("M45 Pleiades")
    assert G.same_name(k, G.name_keys("M45"))
    assert G.same_name(k, G.name_keys("pleiades"))
    assert G.same_name(k, G.name_keys("Messier 45"))
    assert G.same_name(G.name_keys("NGC 869 h Persei Cluster"), G.name_keys("h Persei"))
    assert G.same_name(G.name_keys("Aldebaran (87Tau)"), G.name_keys("aldebaran"))
    assert not G.same_name(G.name_keys("M45 Pleiades"), G.name_keys("M4"))
    assert G.same_name(G.name_keys("Part of the constellation Eridanus (Eri)"), G.name_keys("Eridanus"))


def test_gold_alternatives_with_bar():
    alt = G.name_keys("Io|Europa|Ganymede|Callisto")
    assert G.same_name(alt, G.name_keys("Europa"))
    assert not G.same_name(alt, G.name_keys("Jupiter"))


def test_score_matching_positions_and_unmatched():
    g = gold([ob("Jupiter", "planet", "must", 100, 100), ob("Pleiades|M45", "catalog", "must", 500, 500),
              ob("Taurus", "constellation", "must"), ob("Hyades", "catalog", "should", 900, 900),
              ob("Venus", "planet", "must_not")])
    items = [pt("jupiter", "Jupiter", "planet", 105, 100),
             pt("m45", "M45 Pleiades", "catalog", 560, 500),          # 60 px off: misplaced
             {"id": "taurus", "label": "Taurus", "group": "constellation", "score": 100, "shape": "lines",
              "segments": [[[0, 0], [10, 10]]], "label_at": [5, 5]},
             pt("sirius", "Sirius", "star", 10, 10, mag=-1.4)]
    r = G.score_setting(g, payload(items), DEFAULT)
    assert r["must_hit"] == 2 and r["must_total"] == 3 and r["ms_total"] == 4
    assert r["pos_err"] == {"Jupiter": 5.0}
    assert [m["name"] for m in r["misplaced"]] == ["Pleiades|M45"]
    assert r["unmatched"] == ["Sirius"] and r["must_not_named"] == []
    assert r["must_found"] == {"Jupiter": 1, "Pleiades|M45": 0, "Taurus": 1}


def test_object_never_matches_a_constellation_by_a_shared_word():
    # 05: "Orion Nebula" lost "Nebula" to the generic rule and matched the Orion figure's label, 630 px away
    g = gold([ob("Orion Nebula|M42", "catalog", "must", 1896, 680), ob("Andromeda Galaxy|M31", "catalog", "must",
                                                                        2573, 1019),
              ob("Orion", "constellation", "must")])
    items = [{"id": "ori", "label": "Orion", "group": "constellation", "score": 100, "shape": "lines",
              "segments": [[[0, 0], [10, 10]]], "label_at": [1500, 900]},
             {"id": "and", "label": "Andromeda", "group": "constellation", "score": 100, "shape": "lines",
              "segments": [[[0, 0], [10, 10]]], "label_at": [2500, 600]},
             pt("ngc1980", "NGC 1980 Lower Sword", "catalog", 1890, 720)]
    r = G.score_setting(g, payload(items), DEFAULT)
    assert r["misplaced"] == []
    assert sorted(m["name"] for m in r["missed"]) == ["Andromeda Galaxy|M31", "Orion Nebula|M42"]
    assert r["matched"] == ["Orion"]
    assert r["unmatched"] == ["Andromeda", "NGC 1980 Lower Sword"]
    # the designation or the whole common name still match an object
    r = G.score_setting(g, payload([pt("m42", "M42 Great Orion Nebula", "catalog", 1900, 690),
                                    pt("m31", "Andromeda Galaxy", "catalog", 2570, 1010)]), DEFAULT)
    assert sorted(r["matched"]) == ["Andromeda Galaxy|M31", "Orion Nebula|M42"]


def test_repeated_names_get_their_own_ids():
    g = gold([ob("Io|Europa", "moon", "should", 10, 10), ob("Io|Europa", "moon", "should", 300, 300)])
    r = G.score_setting(g, payload([pt("io", "Io", "planet", 302, 300)]), DEFAULT)
    assert r["matched"] == ["Io|Europa#2"] and r["pos_err"] == {"Io|Europa#2": 2.0}


def test_must_not_named_and_unsolved():
    g = gold([ob("Venus", "planet", "must_not"), ob("Mars", "planet", "must", 1, 1)])
    r = G.score_setting(g, payload([pt("venus", "Venus", "planet", 50, 50)]), DEFAULT)
    assert r["must_not_named"] == ["Venus"] and r["unmatched"] == []
    r = G.score_setting(g, None, DEFAULT)
    assert not r["solved"] and r["must_hit"] == 0


def test_settings_filter_like_the_viewer():
    items = [pt("a", "Vega", "star", 1, 1, score=90, mag=0.0), pt("b", "Faint", "star", 2, 2, score=90, mag=4.0),
             pt("c", "M13", "catalog", 3, 3, score=55)]
    s = {x["id"]: x for x in G.make_settings("sweep")}
    lab = lambda sid: [it["label"] for it in G.visible(payload(items), s[sid])]
    assert lab("c50-stars-m4.5") == ["Vega", "Faint", "M13"]
    assert lab("c65-stars-m4.5") == ["Vega", "Faint"]
    assert lab("c50-stars-m2") == ["Vega", "M13"]
    assert lab("c50-nostars-m4.5") == ["M13"]
    assert len(s) == 12


def test_solve_metrics_centre_and_field():
    g = gold([], solve={"ra_deg": 10.0, "dec_deg": 20.5, "fov_deg": [30.0, 20.0], "tol_arcmin": 10})
    sm = G.solve_metrics(g, payload([], centre=(10.0, 20.0), fov=(33.0, 22.0)))
    assert sm["centre_err_arcmin"] == pytest.approx(30.0, abs=0.01)
    assert sm["field_err_pct"] == pytest.approx(10.0)
    assert sm["centre_err_px"] is None   # no pixel scale: judged on tol_arcmin


def test_centre_judged_in_pixels_scaled_with_the_field():
    # a 28 deg frame at 23"/px (4320 px): 11.6' is 30 px, inside 1 % of the larger side (43 px), not red
    g = gold([], solve={"ra_deg": 10.0, "dec_deg": 20.0, "fov_deg": [27.7, 20.8], "pixscale": 23.1, "tol_arcmin": 10})
    sm = G.solve_metrics(g, payload([], centre=(10.0, 20.0 + 11.6 / 60), fov=(27.7, 20.8)))
    assert sm["centre_err_px"] == pytest.approx(30.1, abs=0.2) and sm["tol_px"] == pytest.approx(43.2, abs=0.1)
    assert G.judge_photo("p", g, {}, sm, {})["colour"] != "red"
    # a 1.5 deg frame at 2"/px (2700 px): tolerance 27 px, so 1.5' (45 px) is red
    g = gold([], solve={"ra_deg": 10.0, "dec_deg": 20.0, "fov_deg": [1.5, 1.5], "pixscale": 2.0})
    sm = G.solve_metrics(g, payload([], centre=(10.0, 20.0 + 1.5 / 60), fov=(1.5, 1.5)))
    assert sm["tol_px"] == pytest.approx(27.0) and sm["centre_err_px"] == pytest.approx(45.0, abs=0.1)
    assert G.judge_photo("p", g, {}, sm, {})["colour"] == "red"
    # a tiny frame keeps the 3 px floor
    g = gold([], solve={"ra_deg": 10.0, "dec_deg": 20.0, "fov_deg": 0.05, "pixscale": 1.0})
    assert G.solve_metrics(g, payload([], centre=(10.0, 20.0), fov=(0.05, 0.05)))["tol_px"] == 3.0


# --------------------------------------------------------------- monotonic ---

def test_monotonic_clean_and_violations():
    items = [pt("a", "Vega", "star", 1, 1, score=90, mag=0.0), pt("b", "Faint", "star", 2, 2, score=70, mag=4.0),
             pt("c", "M13", "catalog", 3, 3, score=55), pt("j", "Jupiter", "planet", 4, 4, score=60)]
    g = gold([])
    per = {s["id"]: G.score_setting(g, payload(items), s) for s in G.make_settings("sweep")}
    assert G.monotonic(per) == []
    # a broken filter: the higher cut draws an item the lower cut lost; Stars off drops a planet
    per["c50-stars-m4.5"]["_ids"].pop("b")
    per["c50-nostars-m4.5"]["_ids"].pop("j")
    bad = G.monotonic(per)
    assert any("names fewer" in b for b in bad)
    assert any("Stars off changed non-stars" in b for b in bad)


def test_monotonic_members_hidden_under_their_group_are_not_lost():
    star = pt("alcyone", "Alcyone", "star", 5, 5, score=90, mag=2.9)
    star["member_of"] = "m45"
    items = [star, pt("m45", "M45 Pleiades", "catalog", 6, 6, score=55)]
    per = {s["id"]: G.score_setting(gold([]), payload(items), s) for s in G.make_settings("sweep")}
    assert "alcyone" not in per["c50-stars-m4.5"]["_ids"] and "alcyone" in per["c65-stars-m4.5"]["_ids"]
    assert G.monotonic(per) == []


def test_monotonic_faintest_star_cuts_only_stars():
    per = {"c65-stars-m4.5": {"_ids": {"a": "star", "c": "catalog"}},
           "c65-stars-m2": {"_ids": {"a": "star"}}}
    assert any("Faintest star 2" in b for b in G.monotonic(per))


# ------------------------------------------------------------------- bands ---

def test_band_rules():
    assert G.band("ms_hit", 3, None) == ("green", "baseline")
    assert G.band("ms_hit", 3, 3)[0] == "green"
    assert G.band("ms_hit", 2, 3)[0] == "amber"
    assert G.band("ms_hit", 1, 3)[0] == "red"
    assert G.band("must_hit", 1, 2)[0] == "red"
    assert G.band("found:Jupiter", 0, 1)[0] == "red"
    assert G.band("pos:Jupiter", 6.0, 4.5)[0] == "amber"
    assert G.band("pos:Jupiter", 7.0, 4.5)[0] == "red"
    assert G.band("pos:Jupiter", 3.0, 4.5)[0] == "green"
    assert G.band("centre_err_arcmin", 2.5, 2.0)[0] == "amber"
    assert G.band("solved", 0, 1)[0] == "red"


def test_open_gap_is_amber_until_a_run_found_it():
    g = gold([ob("Antares", "star", "must", 10, 10)])
    per = {DEFAULT["id"]: G.score_setting(g, payload([]), DEFAULT)}
    v = G.judge_photo("p.jpg", g, per, G.solve_metrics(g, payload([])), {})
    assert v["colour"] == "amber" and "open gap" in v["worst"]
    best = {("p.jpg", DEFAULT["id"], "found:Antares"): 1.0, ("p.jpg", DEFAULT["id"], "must_hit"): 1.0}
    v = G.judge_photo("p.jpg", g, per, G.solve_metrics(g, payload([])), best)
    assert v["colour"] == "red" and "must lost" in v["worst"]


# -------------------------------------------------------------- CLI + CSV ---

def _gold_dir(tmp_path, objs):
    (tmp_path / "p.jpg").write_bytes(b"x")
    (tmp_path / "p.jpg.gold.json").write_text(json.dumps(gold(objs)), encoding="utf-8")
    return tmp_path


def test_cli_baseline_then_regression(tmp_path):
    d = _gold_dir(tmp_path, [ob("Jupiter", "planet", "must", 100, 100), ob("Mars", "planet", "should", 300, 300),
                             ob("Venus", "planet", "must_not")])
    good = payload([pt("jupiter", "Jupiter", "planet", 101, 100), pt("mars", "Mars", "planet", 300, 300)])
    lines = []
    eng = lambda paths: {str(p): good for p in paths}
    assert G.main([str(d)], engine=eng, out=lines.append) == 0
    rows = list(csv.DictReader((d / "golden-history.csv").open(encoding="utf-8")))
    assert {r["metric"] for r in rows} >= {"solved", "must_hit", "ms_hit", "pos:Jupiter", "found:Jupiter"}
    rep = json.loads((d / "golden-report.json").read_text(encoding="utf-8"))
    assert rep["photos"][0]["colour"] == "green" and "_ids" not in rep["photos"][0]["settings"][DEFAULT["id"]]
    # same again: green; position 3 px worse: amber; Jupiter lost: red, exit 1
    assert G.main([str(d)], engine=eng, out=lines.append) == 0
    worse = payload([pt("jupiter", "Jupiter", "planet", 103, 100), pt("mars", "Mars", "planet", 300, 300)])
    lines.clear()
    assert G.main([str(d)], engine=lambda ps: {str(p): worse for p in ps}, out=lines.append) == 0
    assert "amber" in lines[0]
    lost = payload([pt("mars", "Mars", "planet", 300, 300), pt("venus", "Venus", "planet", 5, 5)])
    lines.clear()
    assert G.main([str(d)], engine=lambda ps: {str(p): lost for p in ps}, out=lines.append) == 1
    assert "red" in lines[0]


def test_cli_rejects_a_bad_gold_file(tmp_path):
    d = _gold_dir(tmp_path, [{"name": "X", "kind": "comet", "class": "must"}])
    out = []
    assert G.main([str(d)], engine=lambda ps: {}, out=out.append) == 2 and "kind" in out[0]


# ----------------------------------------------------------- astrometry.net ---

class FakeNova:
    def __init__(self, status="success"):
        self.calls, self.status, self.polls = [], status, 0

    def login(self):
        self.calls.append("login")

    def upload(self, photo):
        self.calls.append("upload")
        return 7

    def submission(self, subid):
        self.polls += 1
        return {"jobs": [] if self.polls < 2 else [42]}

    def job(self, job_id):
        return {"status": self.status}

    def calibration(self, job_id):
        self.calls.append("calibration")
        return {"ra": 56.8, "dec": 24.1, "radius": 9.0, "pixscale": 30.0, "orientation": 12.0,
                "width_arcsec": 36000.0, "height_arcsec": 24000.0}

    def objects(self, job_id):
        return ["M 45", "The star Alcyone (25Tau)", "NGC 1432"]


def test_astrometry_fills_solve_and_caches(tmp_path):
    d = _gold_dir(tmp_path, [ob("Pleiades|M45", "catalog", "must", 10, 10)])
    nova, out = FakeNova(), []
    assert G.main([str(d), "--astrometry", "web", "--fetch-only"], client=nova, out=out.append) == 0
    g = json.loads((d / "p.jpg.gold.json").read_text(encoding="utf-8"))
    assert g["solve"]["source"] == "astrometry.net" and g["solve"]["job_id"] == 42
    assert g["solve"]["fov_deg"] == [10.0, 6.667] and g["solve"]["ra_deg"] == 56.8
    assert g["astrometry_objects"][0] == "M 45" and nova.calls.count("upload") == 1
    # solved: never uploaded again, also with --refresh (it re-reads the cached job)
    nova2 = FakeNova()
    G.main([str(d), "--astrometry", "web", "--fetch-only", "--refresh"], client=nova2, out=out.append)
    assert "upload" not in nova2.calls and "calibration" in nova2.calls


def test_astrometry_failure_is_cached(tmp_path):
    d = _gold_dir(tmp_path, [])
    out = []
    G.main([str(d), "--astrometry", "web", "--fetch-only"], client=FakeNova("failure"), out=out.append)
    nova = FakeNova()
    G.main([str(d), "--astrometry", "web", "--fetch-only"], client=nova, out=out.append)
    assert "upload" not in nova.calls and "could not solve" in out[-1]


def test_astrometry_without_key_skips(tmp_path, monkeypatch):
    monkeypatch.delenv(G.KEY_ENV, raising=False)
    d = _gold_dir(tmp_path, [])
    out = []
    assert G.main([str(d), "--astrometry", "web", "--fetch-only"], out=out.append) == 0
    assert len(out) == 1 and G.KEY_ENV in out[0]


def test_astrometry_misses_at_the_loosest_setting():
    g = gold([])
    g["astrometry_objects"] = ["M 45", "NGC 1432", "The star Alcyone (25Tau)"]
    items = [pt("m45", "M45 Pleiades", "catalog", 1, 1, score=55)]
    per = {s["id"]: G.score_setting(g, payload(items), s) for s in G.make_settings("sweep")}
    assert G.astrometry_misses(g, per) == ["NGC 1432", "The star Alcyone (25Tau)"]


def test_nova_client_uploads_privately():
    sent = []

    class Resp:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(self.body).encode()

    def opener(req, timeout=None):
        sent.append(req)
        return Resp({"status": "success", "session": "s1"} if req.full_url.endswith("login") else
                    {"status": "success", "subid": 9})

    c = G.NovaClient("k", opener=opener)
    c.login()
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "a.jpg"
        f.write_bytes(b"\xff\xd8")
        assert c.upload(f) == 9
    body = sent[1].data.decode("latin-1")
    rj = json.loads(body.split('name="request-json"\r\n\r\n', 1)[1].split("\r\n", 1)[0])
    assert rj == {"session": "s1", "publicly_visible": "n", "allow_commercial_use": "n", "allow_modifications": "n"}
    assert sent[0].full_url.startswith("https://nova.astrometry.net/api/")


# ------------------------------------------------------ local astrometry.net ---

WCSINFO = """crpix0 1000
ra_center 149.366
dec_center 69.271
orientation 178.2
pixscale 2.7
imagew 2000
imageh 1990
fieldunits degrees
"""


class FakeRun:
    """Stands in for subprocess.run on ``wsl -d astrometry -- bash -c ...``; writes img.wcs like solve-field."""

    def __init__(self, solves=True, distro=True):
        self.cmds, self.solves, self.distro = [], solves, distro

    def __call__(self, argv, **kw):
        import subprocess
        import re as _re
        cmd = argv[-1]
        self.cmds.append(cmd)
        assert argv[:5] == ["wsl", "-d", "astrometry", "--", "bash"] and kw["env"]["MSYS_NO_PATHCONV"] == "1"
        out, rc = "", 0
        if "--version" in cmd:
            out, rc = ("0.93\n", 0) if self.distro else ("", 1)
        elif cmd.lstrip().startswith("cd ") and "solve-field" in cmd:
            m = _re.match(r"cd '/mnt/([a-z])/([^']*)'", cmd)
            folder = Path(f"{m.group(1).upper()}:/{m.group(2)}")
            if self.solves:
                (folder / "img.wcs").write_text("wcs")
        elif "wcsinfo" in cmd:
            out = WCSINFO
        elif "plot-constellations" in cmd:
            out = "NGC 3031 / Bode's Galaxy / M 81\nNGC 3034 / Cigar Galaxy / M 82\nNGC 3077\n"
        return subprocess.CompletedProcess(argv, rc, out, "")


@pytest.mark.skipif(not str(ROOT).startswith(tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ")), reason="drive-letter paths")
def test_local_astrometry_fills_solve_in_a_temp_copy(tmp_path):
    d = _gold_dir(tmp_path, [])
    run = FakeRun()
    out = []
    assert G.main([str(d), "--astrometry", "--fetch-only"], solver=G.LocalAstrometry(run=run), out=out.append) == 0
    g = json.loads((d / "p.jpg.gold.json").read_text(encoding="utf-8"))
    assert g["solve"]["source"] == "astrometry.net local 0.93" and g["solve"]["ra_deg"] == 149.366
    assert g["solve"]["fov_deg"] == [1.5, 1.492] and g["solve"]["job_id"] is None
    assert g["astrometry_objects"] == ["NGC 3031|Bode's Galaxy|M81", "NGC 3034|Cigar Galaxy|M82", "NGC 3077"]
    assert sorted(x.name for x in d.iterdir()) == [".astrometry-cache", "p.jpg", "p.jpg.gold.json"]
    solve_cmd = next(c for c in run.cmds if "solve-field --overwrite" in c)
    assert str(d).replace("\\", "/") not in solve_cmd and "--downsample 2 --cpulimit 120" in solve_cmd
    # cached: never solved again, also after the gold's solve is cleared
    g["solve"] = None
    (d / "p.jpg.gold.json").write_text(json.dumps(g), encoding="utf-8")
    run2 = FakeRun()
    G.main([str(d), "--astrometry", "--fetch-only"], solver=G.LocalAstrometry(run=run2), out=out.append)
    assert not any("solve-field --overwrite" in c for c in run2.cmds)
    assert json.loads((d / "p.jpg.gold.json").read_text(encoding="utf-8"))["solve"]["ra_deg"] == 149.366


@pytest.mark.skipif(not str(ROOT).startswith(tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ")), reason="drive-letter paths")
def test_local_astrometry_failure_cached(tmp_path):
    d = _gold_dir(tmp_path, [])
    out = []
    G.main([str(d), "--astrometry", "--fetch-only"], solver=G.LocalAstrometry(run=FakeRun(solves=False)),
           out=out.append)
    assert "could not solve" in out[-1]
    run = FakeRun()
    G.main([str(d), "--astrometry", "--fetch-only"], solver=G.LocalAstrometry(run=run), out=out.append)
    assert "cached" in out[-1] and not any("solve-field --overwrite" in c for c in run.cmds)


def test_local_astrometry_missing_skips_in_one_line(tmp_path):
    d = _gold_dir(tmp_path, [])
    out = []

    def no_wsl(argv, **kw):
        raise FileNotFoundError("wsl")
    assert G.main([str(d), "--astrometry", "--fetch-only"], solver=G.LocalAstrometry(run=no_wsl),
                  out=out.append) == 0
    assert len(out) == 1 and "skipped" in out[0]
    out.clear()
    G.main([str(d), "--astrometry", "local", "--fetch-only"], solver=G.LocalAstrometry(run=FakeRun(distro=False)),
           out=out.append)
    assert len(out) == 1 and "astrometry" in out[0]


def test_local_parsers():
    assert G.wsl_path(Path("C:/a b/c")) == "/mnt/c/a b/c"
    assert G.parse_wcsinfo(WCSINFO)["ra_center"] == 149.366
    assert G.parse_objects("M 45\nThe Pleiades / M 45\n") == ["M45", "The Pleiades|M45"]
