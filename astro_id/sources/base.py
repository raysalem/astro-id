"""The photo-source protocol: what the session panel (``facet/serve.py``) and sync (``facet/sync.py``) call.

A source is any object with the **core** below. **Optional groups** are switched on by a ``features()`` key; the
caller checks the key before it calls a method of that group, so a source without a group need not have its methods.

Core (every source):

==================  ===================================================================================
``kind``            short machine name of the source type (``"facet"``, later ``"local"``)
``name``            what the panel calls it in wording ("Facet")
``key``             the library id the ledger keys rows by (Facet: its base URL, lowercased)
``url``             display only; may be ``""``
``can_write``       False = read-only (no credential, or a folder that cannot be written)
``server_version``  ``() -> str | None``
``features``        ``() -> dict`` of bool keys (plus Facet's ``facet_features`` list), see :data:`OPTIONAL`
``job``             context manager; one connection held for a batch of calls (no-op where none is needed)
``list_photos``     ``(*, path_prefix, category, tag, album_id, date_from, limit, extra) -> list[dict]``
``photo``           ``(path) -> dict | None``
``thumbnail``       ``(path, size=None) -> (bytes, content type)``
``photo_page_url``  ``(path) -> str | None``; None = the source has no page for a photo
``set_location``    ``(lat, lon, *, path_prefix=None, album_id=None, overwrite=False, dry_run=False) -> dict``
==================  ===================================================================================

Feature keys (``features()``), and the group of methods each one switches on:

==========================  =========================================================  ============================
key                         meaning                                                    methods
==========================  =========================================================  ============================
``albums``                  the source lists albums                                    ``albums``
``tags``                    tags can be written (absent = on: the ``/api`` client       ``batch_add_tag``,
                            predates the key and always writes manual tags)            ``batch_remove_tag``,
                                                                                       ``delete_tag``
``annotations_put``         sky labels can be written                                  ``put_annotation``,
                                                                                       ``delete_annotation``
``annotations_read``        sky labels can be read back                                ``annotations``
``annotations_batch``       many sky labels in one call (model D)                      ``put_annotations_batch``
``annotation_summary``      the indexed detections behind the labels (model D)         ``annotations_summary``
``plugin_tags``             tags owned by the add-on (``batch_add_tag(plugin=True)``)  -
``model_d``                 Facet's add-on contract: summary tags + indexed detections -
``gps``                     GPS can be set (absent = on, same reason as ``tags``)      -
``uncertain``               the source could not tell yet; ask ``features()`` again    -
``facet_features``          Facet's own feature list (``status``), list not bool       -
==========================  =========================================================  ============================

``FacetError`` stays the one error type a source raises (status = HTTP-like code).
"""
from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Protocol

__all__ = ["CORE", "OPTIONAL", "DEFAULT_ON", "FacetError", "PhotoSource", "feature_on", "missing"]

#: attributes and methods every source has
CORE = ("kind", "name", "key", "url", "can_write", "server_version", "features", "job", "list_photos", "photo",
        "thumbnail", "photo_page_url", "set_location")

#: feature key -> the methods it switches on
OPTIONAL = {
    "albums": ("albums",),
    "tags": ("batch_add_tag", "batch_remove_tag", "delete_tag"),
    "annotations_put": ("put_annotation", "delete_annotation"),
    "annotations_read": ("annotations",),
    "annotations_batch": ("put_annotations_batch",),
    "annotation_summary": ("annotations_summary",),
}

#: keys that count as on when a source does not report them (older clients that always had the group)
DEFAULT_ON = frozenset({"tags", "gps"})


class FacetError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, *, code: str | None = None, issues=None):
        super().__init__(message)
        self.status = status
        self.code = code          # the MCP envelope's error code, when the call went over MCP
        self.issues = issues


class PhotoSource(Protocol):
    """Static description of the core; optional groups are checked at run time with :func:`feature_on`."""

    kind: str
    name: str
    url: str

    @property
    def key(self) -> str: ...

    @property
    def can_write(self) -> bool: ...

    def server_version(self) -> str | None: ...

    def features(self) -> dict: ...

    def job(self) -> AbstractContextManager: ...

    def list_photos(self, *, path_prefix: str | None = None, category: str | None = None, tag: str | None = None,
                    album_id: int | str | None = None, date_from: str | None = None, limit: int | None = None,
                    extra: dict | None = None) -> list[dict]: ...

    def photo(self, path: str) -> dict | None: ...

    def thumbnail(self, path: str, size: int | None = None) -> tuple[bytes, str]: ...

    def photo_page_url(self, path: str) -> str | None: ...

    def set_location(self, lat: float, lon: float, *, path_prefix: str | None = None, album_id: int | None = None,
                     overwrite: bool = False, dry_run: bool = False) -> dict: ...


def feature_on(features: dict, key: str) -> bool:
    """True when ``key`` is on in a ``features()`` answer (keys in :data:`DEFAULT_ON` count as on when absent)."""
    if key in features:
        return bool(features[key])
    return key in DEFAULT_ON


def missing(source, features: dict | None = None) -> list[str]:
    """Names the source lacks: every core name, plus each method of a group its ``features()`` switches on.
    Empty = the source meets the protocol. Pass ``features`` to avoid calling ``features()`` (it may do I/O)."""
    out = [n for n in CORE if not hasattr(type(source), n) and not hasattr(source, n)]
    feats = source.features() if features is None else features
    for key, methods in OPTIONAL.items():
        if feature_on(feats, key):
            out += [m for m in methods if not callable(getattr(source, m, None))]
    return out
