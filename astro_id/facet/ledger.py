"""Old path of :mod:`astro_id.ledger` (see ``_moved``)."""
from .. import ledger as _ledger
from .._moved import forward

forward(__name__, _ledger)
