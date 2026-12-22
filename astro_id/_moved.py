"""Old import paths of modules that moved to :mod:`astro_id.core`.

``astro_id/<name>.py`` stays importable and stands for the core module: reading, setting and deleting a name acts on
the core module itself. A copy of the names (``from .core.x import *``) would not do: a test that replaces
``astro_id.solve.solve_with_astap`` would change the copy, and the solver would go on calling the original.

New code imports :mod:`astro_id.core` (or its modules) directly; nothing inside astro-id uses the old paths.
"""
from __future__ import annotations

import sys
from types import ModuleType


_own = ModuleType.__dict__["__dict__"].__get__      # a module's real namespace, past the property below


class _Forwarder(ModuleType):
    @property
    def __dict__(self):
        """Its own names and the core's: pytest and mock look here to decide how to undo a patch (a name they do not
        find is deleted afterwards instead of set back)."""
        out: dict = {}
        for m in reversed(_own(self)["_targets"]):
            out.update(vars(m))
        return out | _own(self)

    def __getattr__(self, name):          # only for names this module does not define itself
        for m in _own(self)["_targets"]:
            if name in vars(m):
                return vars(m)[name]
        raise AttributeError(f"module {self.__name__!r} has no attribute {name!r}")

    def _holders(self, name):
        """The core modules a change of ``name`` goes to: all that hold it, so each caller there sees the new one."""
        return [] if name in _own(self) else [m for m in _own(self)["_targets"] if name in vars(m)]

    def __setattr__(self, name, value):
        for m in _own(self)["_deleted"].pop(name, None) or self._holders(name) or [super()]:
            m.__setattr__(name, value)

    def __delattr__(self, name):
        holders = self._holders(name)
        if holders:
            _own(self)["_deleted"][name] = holders      # where it goes when it is set again
        for m in holders or [super()]:
            m.__delattr__(name)

    def __dir__(self):
        return sorted(self.__dict__)


def forward(name: str, *targets: ModuleType) -> None:
    """Make the module ``name`` (the caller) stand for ``targets``; what it defines itself stays its own."""
    me = sys.modules[name]
    me._targets, me._deleted = targets, {}
    me.__class__ = _Forwarder
