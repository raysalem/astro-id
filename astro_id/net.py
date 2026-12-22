"""The offline switch: with ``ASTRO_ID_OFFLINE=1`` (or ``astro-id --offline ...``) astro-id never uses the internet.

Every module that goes to the internet asks :func:`offline` first. A Facet library or the panel on this computer is not
the internet and is not affected. The setting is an environment variable, so worker processes follow it too."""
from __future__ import annotations

import os

ENV = "ASTRO_ID_OFFLINE"


def offline() -> bool:
    return os.environ.get(ENV, "").strip().lower() not in ("", "0", "false", "no", "off")
