"""Profile ladder for gate 3 spec k: the state an older build leaves behind (its library and ledger databases and the
folder files it wrote), made by that build itself on a copy of the real-shape tree.

    uv run python tools/make_profile.py <ref> <tree> <out>

``<ref>``: a commit of this repo (e.g. the last build handed to the owner). ``<tree>``: a real-shape tree
(tests/live/standalone-gui/fixtures/realshape.py) that the old build works on; the caller passes a copy. ``<out>``:
where the profile's databases go (``local-library.sqlite``, ``local-ledger.sqlite``, ``ledger.sqlite``).

The old build runs from a temporary ``git worktree`` of ``<ref>`` with every state file pointed at ``<out>``
(never the user's %LOCALAPPDATA%\\astro-id), on a free port, and is driven through its own HTTP API the way its page
would: load the parent (recursive in old builds), load the night, set the location, solve two frames, save, make an
album "Best" (the location's name is its saved site), load a second night. A step the old build does not have is skipped and logged.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def make(ref: str, tree: Path, out: Path) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    log: list[str] = []
    wt = Path(tempfile.mkdtemp(prefix="astro-profile-"))
    subprocess.run(["git", "-C", str(REPO), "worktree", "add", "--detach", "-f", str(wt), ref], check=True,
                   capture_output=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("FACET_")}
    env.update(PYTHONPATH=str(wt), PYTHONUNBUFFERED="1", ASTRO_ID_LOCAL_DB=str(out / "local-library.sqlite"),
               ASTRO_ID_LOCAL_LEDGER=str(out / "local-ledger.sqlite"), ASTRO_ID_LEDGER=str(out / "ledger.sqlite"))
    port = _port()
    proc = subprocess.Popen([sys.executable, "-c", "import sys; from astro_id.cli import main; sys.exit(main())",
                             "serve", "--source", "local", "--no-browser", "--port", str(port)],
                            cwd=str(wt), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        url = ""
        t0 = time.time()
        while not url and time.time() - t0 < 90:
            line = proc.stdout.readline() if proc.stdout else ""
            m = re.search(r"astro-id session UI: (\S+)", line)
            url = m.group(1) if m else ""
        if not url:
            raise SystemExit(f"{ref}: the old server did not start")
        cookie = {}
        if url.rstrip("/").count("/") == 2:           # a build that prints the bare port: take the cookie once
            r = urllib.request.urlopen(urllib.request.Request(url, headers={
                "Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}))
            cookie = {"Cookie": (r.headers.get("Set-Cookie") or "").split(";")[0]}

        def api(route: str, body: dict | None = None) -> dict | None:
            req = urllib.request.Request(url + route, data=None if body is None else json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json", **cookie})
            try:
                with urllib.request.urlopen(req, timeout=600) as f:
                    return json.loads(f.read())
            except urllib.error.HTTPError as e:
                log.append(f"{route}: HTTP {e.code} {e.read()[:160]!r} (skipped)")
                return None

        night = tree / "tds-like" / "astro"
        api("api/pick/use", {"path": str(tree / "tds-like"), "load": True})
        d = api("api/pick/use", {"path": str(night), "load": True}) or {"photos": []}
        photos = [p["path"] for p in d.get("photos") or []]
        folder = photos[0].rsplit("/", 1)[0] if photos else night.as_posix()   # the folder as the server keys it
        api("api/location", {"scope": {"folder": folder}, "text": "32.6064, -116.3239, 1100",
                             "confirm": True, "name": "Tierra del Sol"})              # also saves the named site
        if photos:
            api("api/solve", {"paths": photos[:2], "offset": "+2559d11h08m", "tolerance_min": 15})
            t0 = time.time()
            while (api("api/job?after=0") or {}).get("running") and time.time() - t0 < 900:
                time.sleep(1)
            api("api/save", {})
            api("api/local/albums", {"action": "create", "name": "Best", "paths": photos[:2]})
        api("api/pick/use", {"path": str(tree / "blood moon"), "load": True})
        log.append(f"{ref}: profile made at {out}")
    finally:
        try:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        except OSError:
            proc.kill()
        proc.wait(timeout=20)
        subprocess.run(["git", "-C", str(REPO), "worktree", "remove", "--force", str(wt)], capture_output=True)
        shutil.rmtree(wt, ignore_errors=True)
    return log


if __name__ == "__main__":
    for line in make(sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()):
        print(line)
