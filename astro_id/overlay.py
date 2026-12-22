"""The labeled copy of a photo file. The drawing is :mod:`astro_id.core.overlay`; this old path also stands for every
name in it (see ``_moved``)."""
from __future__ import annotations

from pathlib import Path

from ._moved import forward
from .core import overlay as _core
from .imageio import load_rgb_preview


def draw_overlay(src: Path, out: Path, width_full: int, objects, legend_lines: list[str], width: int = 3000,
                 scores: bool = False, lines: bool = True) -> Path:
    im = load_rgb_preview(src, width)
    _core.draw_objects(im, width_full, objects, legend_lines, scores, lines)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=88)
    return out


forward(__name__, _core)
