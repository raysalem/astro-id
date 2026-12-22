"""Moved to :mod:`astro_id.core.tagpolicy`; this old path stands for it (see ``_moved``)."""
from ._moved import forward
from .core import tagpolicy as _core

forward(__name__, _core)
