"""Photo sources: where the session panel and sync read photos from and write tags and sky labels to.

- ``base``: the :class:`~astro_id.sources.base.PhotoSource` protocol (a core every source has, plus optional groups
  a source switches on in ``features()``), and the helpers that check a source against it.

Facet's two clients (:class:`astro_id.facet.client.FacetClient`, :class:`astro_id.facet.mcp_client.McpFacetClient`)
are sources. ``local.LocalSource`` (with ``localstore.LocalStore``) is the folder-on-disk source for standalone
mode; import it from ``astro_id.sources.local`` (it is not imported here, so Facet mode never loads it).
"""
from .base import CORE, OPTIONAL, FacetError, PhotoSource, feature_on, missing

__all__ = ["CORE", "OPTIONAL", "FacetError", "PhotoSource", "feature_on", "missing"]
