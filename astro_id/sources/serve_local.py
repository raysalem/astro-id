"""``astro-id serve --source local [FOLDER ...]``: the session panel on folders on disk, no Facet.

The same standalone server as ``astro-id facet serve`` (``facet/serve.py`` ``build``: 127.0.0.1 only, the address is
the bare port and the access secret an HttpOnly cookie set on a typed visit, a loopback Host, writes only as a JSON body with no foreign Origin), over a
:class:`~astro_id.sources.local.LocalSource` and the local sync ledger (``local-ledger.sqlite``). No Facet URL,
token or environment is read. Each FOLDER (or photo) on the command line is granted to the source
(``allow_root``); more are granted only by an explicit choice in the page (``api/pick/use``, an album load, a recent
"load again").
"""
from __future__ import annotations

import logging
import webbrowser

from .base import FacetError
from .local import LocalSource
from .localstore import open_ledger

log = logging.getLogger("astro_id.sources.serve_local")


def build_local(args, source: LocalSource | None = None, ledger=None, secret: str | None = None):
    """(server, url, app) for local folders; the caller runs ``server.serve_forever()``. Raises FacetError (404) for
    a folder argument that does not exist."""
    from ..facet import serve as SV

    db = getattr(args, "db", None)
    folders = getattr(args, "folders", None) or []
    ledger_file = getattr(args, "ledger", None)
    src: LocalSource = source if source is not None else LocalSource(db_path=db)
    for f in folders:
        root = src.allow_root(f)
        if src.start_folder is None:
            src.start_folder = root.as_posix()
    return SV.build(args, client=src, ledger=ledger or open_ledger(ledger_file), secret=secret)


def _local_source(app) -> LocalSource | None:
    """The app's source when it is a LocalSource (typed, instead of getattr on ``App.client``)."""
    client = app.client
    return client if isinstance(client, LocalSource) else None


def serve_local(args) -> int:
    try:
        server, url, app = build_local(args)
    except (FacetError, ValueError) as exc:
        log.error("%s", exc)
        return 2
    roots = app.source_info().get("roots") or []
    print(f"astro-id session UI: {url}\nSource: local folders ({len(roots)} chosen; choose more in the page); "
          "Ctrl+C to stop", flush=True)
    if not getattr(args, "no_browser", False):
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.ctx.close()
        app.ledger.close()
        src = _local_source(app)
        if src is not None:
            src.store.close()
    return 0


__all__ = ["build_local", "serve_local"]
