"""Old import paths of modules that moved to :mod:`astro_id.core`.

``astro_id/<name>.py`` stays importable and stands for the core module: reading, setting and deleting a name acts on
the core module itself. A copy of the names (``from .core.x import *``) would not do: a test that replaces
``astro_id.solve.solve_with_astap`` would change the copy, and the solver would go on calling the original.

New code imports :mod:`astro_id.core` (or its modules) directly; nothing inside astro-id uses the old paths.
"""
from __future__ import annotations

import sys
from types import ModuleType


class _Forwarder(ModuleType):
    def __getattr__(self, name):          # only for names this module does not define itself
        for m in self.__dict__.get("_targets", ()):
            if hasattr(m, name):
                return getattr(m, name)
        raise AttributeError(f"module {self.__name__!r} has no attribute {name!r}")

    def __setattr__(self, name, value):
        holders = [] if name in self.__dict__ else [m for m in self._targets if name in vars(m)]
        for m in holders:                 # every core module that holds the name, so each caller sees the new one
            setattr(m, name, value)
        if not holders:
            super().__setattr__(name, value)

    def __delattr__(self, name):
        if name in self.__dict__:
            super().__delattr__(name)
            return
        for m in self._targets:
            if name in vars(m):
                delattr(m, name)

    def __dir__(self):
        return sorted(set(super().__dir__()).union(*(dir(m) for m in self._targets)))


def forward(name: str, *targets: ModuleType) -> None:
    """Make the module ``name`` (the caller) stand for ``targets``; what it defines itself stays its own."""
    me = sys.modules[name]
    me.__dict__["_targets"] = targets
    me.__class__ = _Forwarder
