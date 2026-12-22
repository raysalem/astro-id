"""Facet owns a photo's time and position in Facet mode (0.13.2, review 2026-12-21: "one owner per mode").

"Set for this photo" in the viewer writes the time and the position to Facet when Facet lets this client do it, so
there is one truth: Facet's ``date_taken`` (with its camera time and correction) and its GPS. When it cannot, the
caller keeps writing the photo's ``[photos]`` entry (or photo file) as before and the viewer shows the conflict line
"yours / Facet's, using yours".

Everything Facet-specific is in this one adapter, so matching Facet's final names is a small change here:

- password HTTP client (``facet/client.py``): Facet's own routes. Time: ``POST /api/photos/capture_date/preview``
  then ``.../apply`` with ``photo_paths`` = [path] and ``offset_seconds`` (new minus current ``date_taken``), or
  ``set_date`` for a photo with no date; reset: ``DELETE /api/photo/capture_date``. Position: ``PUT /api/photo/gps``
  (``path``, ``gps_latitude``, ``gps_longitude``); reset: ``DELETE /api/photo/gps``. Detected by a probe that writes
  nothing (422 = the route exists).
- add-on MCP client (``facet/mcp_client.py``): Facet PLUGIN_BOUNDARY v0.6.12 (permission ``capture.write``, change
  kind ``capture``, MCP only): ``set_capture_time(path, time)`` with the photo's local wall time (no zone), and
  ``set_photo_gps(path, latitude, longitude, overwrite=false)``; a camera position is kept unless ``overwrite``
  (``skipped_reason`` "has_position" / "same_position"). Used only when ``tools/list`` offers them (the add-on was
  granted ``capture.write``). There is no per-photo reset tool: Clear then removes astro-id's own copy only.

All times are Facet's: local wall time, no zone ("YYYY-MM-DDTHH:MM:SS"). The zone stays in astro-id's own files.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from .client import FacetError

log = logging.getLogger("astro_id")

# Facet PLUGIN_BOUNDARY v0.6.12 (capture.write). Reset tools are not in the contract: left empty, so a clear in add-on
# mode never touches Facet (kept as tuples so a later contract only adds names here).
MCP_TIME_TOOLS = ("set_capture_time",)
# v0.6.12 (Facet c530f95d6): one set_capture_time call moves the time at most 366 days from its current value
# (beyond: invalid_input "shift_too_large"); a camera clock years off is set in several absolute steps
MAX_STEP = timedelta(days=366)
MCP_GPS_TOOLS = ("set_photo_gps",)
MCP_TIME_RESET_TOOLS: tuple[str, ...] = ()
MCP_GPS_RESET_TOOLS: tuple[str, ...] = ()


def _first(tools: set[str], names) -> str | None:
    return next((n for n in names if n in tools), None)


def _wall(t: datetime) -> str:
    return t.replace(tzinfo=None, microsecond=0).strftime("%Y-%m-%dT%H:%M:%S")


class CaptureWriter:
    """``can()`` -> ``{"time", "site", "time_reset", "site_reset"}`` (bools); ``set_time``, ``set_site``,
    ``clear_time``, ``clear_site`` raise :class:`FacetError` on a refusal (the caller falls back to astro-id's own
    file). ``set_site`` returns Facet's answer; ``skipped_reason`` "has_position" means Facet kept the photo's own
    position."""

    def __init__(self, client):
        self.client = client
        self._can: dict | None = None

    @property
    def mcp(self) -> bool:
        return hasattr(self.client, "call") and hasattr(self.client, "tools")

    def can(self) -> dict:
        if self._can is not None:
            return self._can
        out = {"time": False, "site": False, "time_reset": False, "site_reset": False}
        try:
            if self.mcp:
                t = self.client.tools()
                out = {"time": _first(t, MCP_TIME_TOOLS) is not None, "site": _first(t, MCP_GPS_TOOLS) is not None,
                       "time_reset": _first(t, MCP_TIME_RESET_TOOLS) is not None,
                       "site_reset": _first(t, MCP_GPS_RESET_TOOLS) is not None}
            elif hasattr(self.client, "_probe") and getattr(self.client, "can_write", False):
                ok = (422,) if getattr(self.client, "scoped", False) else (401, 403, 422)
                tm = self.client._probe("POST", "/api/photos/capture_date/preview", json={}) in ok
                gp = self.client._probe("PUT", "/api/photo/gps", json={}) in ok
                out = {"time": tm, "site": gp, "time_reset": tm, "site_reset": gp}
        except Exception as exc:  # noqa: BLE001 - detection never fails a save: it falls back
            log.info("Facet capture writes not detected (%s)", exc)
            out = {"time": False, "site": False, "time_reset": False, "site_reset": False}
        self._can = out
        return out

    # ------------------------------------------------------------------ time ---
    def set_time(self, path: str, wall: datetime, current: datetime | None) -> dict:
        """Make Facet's ``date_taken`` of ``path`` this wall time (Facet keeps the camera time beside it)."""
        if self.mcp:
            tool = _first(self.client.tools(), MCP_TIME_TOOLS)
            if tool is None:
                raise FacetError("Facet offers no per-photo time write", 404)
            # v0.6.12: ``time`` is the photo's local wall time with no zone (a zone is invalid_input); the caller has
            # put it in the camera clock's zone. Each call is absolute (idempotent) and at most MAX_STEP from the last
            target = wall.replace(tzinfo=None, microsecond=0)
            steps, at = [], current.replace(tzinfo=None) if current is not None else None
            while at is not None and abs(target - at) > MAX_STEP:
                at = at + (MAX_STEP if target > at else -MAX_STEP)
                steps.append(at)
            steps.append(target)
            said: dict = {}
            for i, t in enumerate(steps, 1):
                try:
                    said = self.client.call(tool, {"path": path, "time": _wall(t)}) or {}
                except FacetError as exc:
                    if i == 1:
                        raise
                    raise FacetError(f"stopped at step {i} of {len(steps)} ({exc}); Facet's time for this photo is "
                                     f"now {_wall(steps[i - 2])}", getattr(exc, "status", 409)) from exc
            return {**said, "steps": len(steps)}
        if current is None:
            body = {"photo_paths": [path], "set_date": _wall(wall)}
        else:
            secs = int(round((wall.replace(tzinfo=None) - current.replace(tzinfo=None)).total_seconds()))
            if secs == 0:
                return {"changed": 0}
            body = {"photo_paths": [path], "offset_seconds": secs}
        prev = self.client.request("POST", "/api/photos/capture_date/preview", json=body).json()
        if not prev.get("changed"):
            raise FacetError("Facet did not change this photo's date (read-only, or no date to shift)", 409)
        return self.client.request("POST", "/api/photos/capture_date/apply",
                                   json={**body, "preview_token": prev.get("preview_token")}).json()

    def clear_time(self, path: str) -> dict:
        """Back to the camera's own time in Facet."""
        if self.mcp:
            tool = _first(self.client.tools(), MCP_TIME_RESET_TOOLS)
            if tool is None:
                raise FacetError("Facet offers no per-photo time reset", 404)
            return self.client.call(tool, {"path": path}) or {}
        return self.client.request("DELETE", "/api/photo/capture_date", params={"path": path}).json()

    # ------------------------------------------------------------------ site ---
    def set_site(self, path: str, lat: float, lon: float) -> dict:
        if self.mcp:
            tool = _first(self.client.tools(), MCP_GPS_TOOLS)
            if tool is None:
                raise FacetError("Facet offers no per-photo position write", 404)
            return self.client.call(tool, {"path": path, "latitude": lat, "longitude": lon, "overwrite": False}) or {}
        return self.client.request("PUT", "/api/photo/gps",
                                   json={"path": path, "gps_latitude": lat, "gps_longitude": lon}).json() or {}

    def clear_site(self, path: str) -> dict:
        if self.mcp:
            tool = _first(self.client.tools(), MCP_GPS_RESET_TOOLS)
            if tool is None:
                raise FacetError("Facet offers no per-photo position reset", 404)
            return self.client.call(tool, {"path": path}) or {}
        return self.client.request("DELETE", "/api/photo/gps", params={"path": path}).json()
