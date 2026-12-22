"""Downloads of the reference catalogues, for the core's :mod:`astro_id.core.data`.

The core never uses the network: it asks a fetcher for a file it does not have. Importing this module sets that
fetcher, so every astro-id module that reads catalogues imports it and the first use downloads them, as always.
"""
from __future__ import annotations

import logging
from pathlib import Path

from .core import data

log = logging.getLogger("astro_id")


def fetch(urls: list[str], dest: Path, timeout: int = 600) -> Path:
    """Download the first of ``urls`` that answers to ``dest``. Raises RuntimeError when none does."""
    if dest.name == data.EPHEMERIS:       # skyfield knows where the JPL files live and how to check them
        from skyfield.api import Loader

        Loader(str(dest.parent), verbose=False).download(data.EPHEMERIS)
        return dest
    import requests

    last = None
    for url in urls:
        try:
            log.info("downloading %s", url)
            r = requests.get(url, timeout=(20, timeout), stream=True)
            r.raise_for_status()
            tmp = dest.with_suffix(dest.suffix + ".part")
            with open(tmp, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
            tmp.replace(dest)
            return dest
        except Exception as exc:  # try next mirror
            last = exc
            log.warning("download failed from %s: %s", url, exc)
    raise RuntimeError(f"could not download {dest.name}: {last}")


data.set_fetcher(fetch)
