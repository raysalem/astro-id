"""Plate-solve a night-sky picture, name what is in it, and draw or export the names.

This package is the part of astro-id other programs can use. It imports nothing else of astro-id, never uses the
network, and does nothing at import. The public names are the ones in ``__all__``::

    from astro_id import core

    sol = core.plate_solve("frame.jpg", focal_mm=20)            # a path, a Pillow image or an array
    if sol.solved:
        found = core.identify_objects(sol, when, site=core.Site(32.6, -116.3, 1100))
        payload = core.annotation_payload(sol, found, time=when)   # JSON, ANNOTATIONS.md v1
        core.draw_labels("frame.jpg", payload).save("labeled.jpg")

Needs the ASTAP program with a star database, and the catalogue files (:func:`missing_catalogs`; README.md here).

**Versioning.** ``__version__`` is the version of these names only, by semantic versioning, apart from astro-id's own
version: while it is 0.x a minor bump may break a caller and a patch bump never does. Every other module and name in
this package is internal and can change at any time.
"""
from importlib import import_module   # no `from __future__ import annotations` here: it would hide core.annotations

__version__ = "0.2.0"

_PUBLIC = {
    "plate_solve": "api", "identify_objects": "api", "annotation_payload": "api", "draw_labels": "api",
    "Site": "observer", "Solution": "solve", "Obj": "identify", "Identification": "identify", "TagPolicy": "tagpolicy",
    "find_astap": "solve", "missing_catalogs": "data", "set_fetcher": "data", "CatalogMissing": "data",
}
__all__ = [*_PUBLIC, "__version__"]


def __getattr__(name):   # looked up on first use, so importing one light module does not load astropy and scipy
    if name in _PUBLIC:
        value = globals()[name] = getattr(import_module(f".{_PUBLIC[name]}", __name__), name)
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted([*globals(), *_PUBLIC])
