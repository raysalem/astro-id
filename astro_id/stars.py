"""Moved to :mod:`astro_id.core.stars`; this old path stands for it (see ``_moved``)."""
from ._moved import forward
from .core import stars as _core

forward(__name__, _core)
