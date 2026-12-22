"""Moved to :mod:`astro_id.core.annotations`; this old path stands for it (see ``_moved``)."""
from ._moved import forward
from .core import annotations as _core

forward(__name__, _core)
