"""Moved to :mod:`astro_id.core.identify`; this old path stands for it (see ``_moved``)."""
from . import catalogs  # noqa: F401  (a first use downloads the catalogues, as it always did)
from ._moved import forward
from .core import identify as _core

forward(__name__, _core)
