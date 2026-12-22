"""Export: burn the sky labels a panel view shows into a JPG copy, from the stored annotations payload.

No re-solve: everything comes from the payload (ANNOTATIONS.md v1) a solve already produced. What shows and how it is
drawn is :mod:`astro_id.core.view` and :mod:`astro_id.core.render`; this old path also stands for every name in them
(see ``_moved``)."""
from __future__ import annotations

from pathlib import Path

from ._moved import forward
from .core import render as _render, view as _view
from .imageio import load_rgb_preview


def render(src: Path, out: Path, payload: dict, view: dict | None = None, *, lines: bool = True,
           scores: bool = False, legend: bool = True, width: int = 3000) -> dict:
    """Draw what ``view`` shows of ``payload`` on a copy of ``src``; returns {"out", "items"}.

    ``lines``: constellation / asterism stick figures; ``scores``: the confidence after each name; ``legend``: an
    info box with the payload's legend line (date, time, solver, stars; the solve grade is left out)."""
    im = load_rgb_preview(Path(src), width)
    n = _render.render_image(im, payload, view, lines=lines, scores=scores, legend=legend)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=90)
    return {"out": str(out).replace("\\", "/"), "items": n}


forward(__name__, _render, _view)
