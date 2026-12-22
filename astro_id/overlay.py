"""The labeled copy of a photo file. The drawing is :mod:`astro_id.core.overlay`; this old path also stands for every
name in it (see ``_moved``)."""
from __future__ import annotations

import dataclasses
from pathlib import Path

from ._moved import forward
from .core import overlay as _core
from .core.image import turn_point, turned_size, upright
from .imageio import load_rgb_preview, photo_orientation


def draw_overlay(src: Path, out: Path, width_full: int, objects, legend_lines: list[str], width: int = 3000,
                 scores: bool = False, lines: bool = True) -> Path:
    """The copy is turned the way a viewer shows the photo (EXIF Orientation), the objects with it."""
    im = load_rgb_preview(src, width)
    turn = photo_orientation(Path(src))
    if turn != 1:
        height_full = width_full * im.size[1] / im.size[0]
        objects = [_turned(o, width_full, height_full, turn) for o in objects]
        im = upright(im, turn)
        width_full = turned_size(width_full, height_full, turn)[0]
    _core.draw_objects(im, width_full, objects, legend_lines, scores, lines)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=88)
    return out


def _turned(o, w, h, turn: int):
    figure = [(*turn_point(x1, y1, w, h, turn), *turn_point(x2, y2, w, h, turn)) for x1, y1, x2, y2 in o.figure]
    if o.x is None:
        return dataclasses.replace(o, figure=figure)
    x, y = turn_point(o.x, o.y, w, h, turn)
    return dataclasses.replace(o, x=x, y=y, figure=figure)


forward(__name__, _core)
