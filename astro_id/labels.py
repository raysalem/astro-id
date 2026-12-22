"""Moved to :mod:`astro_id.core.labels`; this old path stands for it (see ``_moved``)."""
from ._moved import forward
from .core import labels as _core

forward(__name__, _core)
