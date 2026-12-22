"""The nova.astrometry.net fallback: uploads a downscaled copy of the photo. Only when ASTAP found nothing, the caller
allows it and ``ASTROMETRY_API_KEY`` is set."""
from __future__ import annotations

import io
import json
import os
import time
import warnings

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS, FITSFixedWarning
from PIL import Image

from .core.solve import NO_LIMITS, Limits, SolveStopped, wcs_to_full
from .net import offline

warnings.simplefilter("ignore", FITSFixedWarning)

NOVA = "https://nova.astrometry.net/api"


def solve_with_astrometry_net(gray, full_w, full_h, api_key: str, attempts_log: list[str],
                              scale_full: float | None = None, timeout_s: int = 600,
                              limits: Limits = NO_LIMITS) -> list[WCS]:
    """Upload a downscaled JPG privately; return candidate full-res WCSs (both row conventions)."""
    import requests

    if offline():
        attempts_log.append("astrometry.net: skipped (offline)")
        return []
    rh, rw = gray.shape
    width = min(2000, rw)
    k = rw / width
    img = Image.fromarray(np.clip(gray, 0, 255).astype(np.uint8)).resize((width, round(rh / k)), Image.BOX)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    try:
        r = requests.post(f"{NOVA}/login", data={"request-json": json.dumps({"apikey": api_key})}, timeout=limits.wait_s(60))
        session = r.json().get("session")
        if not session:
            attempts_log.append("astrometry.net: login failed")
            return []
        args = {"session": session, "publicly_visible": "n", "allow_commercial_use": "n",
                "allow_modifications": "n"}
        if scale_full:
            sc = scale_full * 3600 * full_w / width
            args.update({"scale_units": "arcsecperpix", "scale_type": "ev", "scale_est": sc, "scale_err": 20})
        r = requests.post(f"{NOVA}/upload", files={"file": ("frame.jpg", buf.getvalue(), "image/jpeg")},
                          data={"request-json": json.dumps(args)}, timeout=limits.wait_s(120))
        subid = r.json().get("subid")
        t0 = time.time()
        job = None
        while time.time() - t0 < timeout_s:
            for _ in range(25):
                limits.check()
                time.sleep(0.2)
            s = requests.get(f"{NOVA}/submissions/{subid}", timeout=limits.wait_s(60)).json()
            jobs = [j for j in (s.get("jobs") or []) if j]
            if jobs:
                job = jobs[0]
                st = requests.get(f"{NOVA}/jobs/{job}", timeout=limits.wait_s(60)).json().get("status")
                if st == "success":
                    break
                if st == "failure":
                    attempts_log.append("astrometry.net: job failed")
                    return []
        else:
            attempts_log.append("astrometry.net: timeout")
            return []
        wr = requests.get(f"https://nova.astrometry.net/wcs_file/{job}", timeout=limits.wait_s(60))
        hdr = fits.Header.fromstring(wr.content.decode("ascii", errors="replace"))
    except SolveStopped:
        raise
    except Exception as exc:  # network, JSON, ...
        limits.check()        # a call cut short by the time limit is a stop, not a network fault
        attempts_log.append(f"astrometry.net: {type(exc).__name__}")
        return []
    sub = WCS(hdr, naxis=2)
    sub = sub.celestial if sub.has_celestial else sub
    nx, ny = img.size
    attempts_log.append("astrometry.net: ok")
    sx, sy = full_w / nx, full_h / ny

    def top_down(uu, vv):
        return (np.asarray(uu) + 0.5) * sx - 0.5, (np.asarray(vv) + 0.5) * sy - 0.5

    def bottom_up(uu, vv):
        return (np.asarray(uu) + 0.5) * sx - 0.5, (ny - 1 - np.asarray(vv) + 0.5) * sy - 0.5

    return [wcs_to_full(sub, nx, ny, top_down), wcs_to_full(sub, nx, ny, bottom_up)]


def available() -> bool:
    """May a photo be uploaded: a key is set and astro-id is not offline."""
    return bool(os.environ.get("ASTROMETRY_API_KEY")) and not offline()


def fallback(gray, full_w: int, full_h: int, attempts: list[str], scale_full: float | None,
             limits: Limits = NO_LIMITS) -> list[tuple[str, WCS]]:
    """The core solver's ``fallback`` hook (``core.solve.solve_gray``)."""
    if offline():
        attempts.append("astrometry.net: skipped (offline)")
        return []
    key = os.environ.get("ASTROMETRY_API_KEY")
    if not key:
        attempts.append("astrometry.net: skipped (no ASTROMETRY_API_KEY)")
        return []
    more = {} if limits is NO_LIMITS else {"limits": limits}
    return [("astrometry.net", c)
            for c in solve_with_astrometry_net(gray, full_w, full_h, key, attempts, scale_full, **more)]
