"""Downloads of the reference catalogues, for the core's :mod:`astro_id.core.data`.

The core never uses the network: it asks a fetcher for a file it does not have. Importing this module sets that
fetcher, so every astro-id module that reads catalogues imports it and the first use downloads them, as always.
"""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from .core import data
from .net import offline

log = logging.getLogger("astro_id")


def fetch(urls: list[str], dest: Path, timeout: int = 600) -> Path:
    """Download the first of ``urls`` that answers with a sound file (``data.check_file``) to ``dest``. The file gets
    its name only when it is whole, so a broken or foreign answer is never kept and parallel first runs do not mix.
    Raises RuntimeError when none does, CatalogMissing when astro-id is offline."""
    if offline():
        raise data.CatalogMissing(f"{dest.name} is not in {dest.parent}, or is damaged, and astro-id is offline "
                                  "(run `astro-id setup` once with the internet on)")
    last = None
    with tempfile.TemporaryDirectory(prefix=".download-", dir=dest.parent, ignore_cleanup_errors=True) as td:
        for url in urls:
            tmp = Path(td) / dest.name
            try:
                log.info("downloading %s", url)
                if dest.name == data.EPHEMERIS:       # skyfield knows where the JPL files live
                    from skyfield.api import Loader

                    Loader(td, verbose=False).download(data.EPHEMERIS)
                else:
                    _get(url, tmp, timeout)
                data.check_file(tmp)
                _keep(tmp, dest)
                return dest
            except Exception as exc:  # try next mirror
                last = exc
                log.warning("download failed from %s: %s", url, exc)
    raise RuntimeError(f"could not download {dest.name}: {last}")


def _keep(tmp: Path, dest: Path) -> None:
    """Name the finished file ``tmp`` ``dest``, unless another first run was quicker: a whole file is left alone, since
    that run may be reading it."""
    if not dest.exists():
        try:
            tmp.rename(dest)
            return
        except FileExistsError:     # Windows; elsewhere the rename replaces it, which readers do not notice
            pass
    try:
        data.check_file(dest)
        if dest.stat().st_size:
            return
    except (OSError, ValueError):
        pass
    data.put_file(tmp, dest)


def _get(url: str, dest: Path, timeout: int) -> None:
    import requests

    r = requests.get(url, timeout=(20, timeout), stream=True)
    r.raise_for_status()
    with open(dest, "wb") as fh:
        for chunk in r.iter_content(1 << 20):
            fh.write(chunk)
    want = getattr(r, "headers", {}).get("Content-Length")
    got = r.raw.tell() if want else 0       # bytes on the wire: the answer may be compressed
    if want and got != int(want):
        raise OSError(f"only {got} of {want} bytes arrived")


data.set_fetcher(fetch)
