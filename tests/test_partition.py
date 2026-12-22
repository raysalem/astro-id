"""The allowed-imports table in docs/DETAILS.md ("Parts and what they may import"), held for every module."""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
PKG = REPO / "astro_id"


def _table() -> dict[str, tuple[list[str], set[str]]]:
    """{part: (module patterns, parts it may import)} from the table."""
    text = (REPO / "docs" / "DETAILS.md").read_text(encoding="utf-8").split("## Parts and what they may import", 1)[1]
    out = {}
    for row in re.findall(r"^\| (\w[\w ]*) \| (`.+?) \| (.+?) \| .+ \|$", text.split("\n## ", 1)[0], re.M):
        out[row[0]] = (re.findall(r"`([^`]+)`", row[1]), set() if row[2] == "-" else set(row[2].split(", ")))
    return out


TABLE = _table()
#: one import that goes against the table, inside a function: `astro-id check --facet URL` asks a real Facet
EXCEPTIONS = {("requirements", "facet.client")}


def _name(p: Path) -> str:
    return ".".join(p.relative_to(PKG).with_suffix("").parts).removesuffix(".__init__")


MODULES = {_name(p): p for p in sorted(PKG.rglob("*.py")) if p != PKG / "__init__.py"}


def _part(mod: str) -> str | None:
    """The most specific pattern wins: `sources.serve_local` before `sources.*`."""
    hits = [(p != mod, part) for part, (pats, _) in TABLE.items() for p in pats
            if p == mod or (p.endswith(".*") and (mod + ".").startswith(p[:-1]))]
    best = [part for loose, part in hits if loose == min(h[0] for h in hits)] if hits else []
    assert len(best) <= 1, f"{mod} is in several parts: {best}"
    return best[0] if best else None


def _imports(mod: str) -> set[str]:
    """astro_id modules ``mod`` imports, at the top or inside a function."""
    path, found = MODULES[mod], set()
    package = ["astro_id", *mod.split(".")]
    if path.name != "__init__.py":
        package = package[:-1]
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            names = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            base = ".".join(package[:len(package) - n.level + 1] if n.level else []) if n.level else ""
            base = ".".join(x for x in (base, n.module) if x)
            names = [f"{base}.{a.name}" for a in n.names] + [base]
        else:
            continue
        for full in names:
            if full.startswith("astro_id."):
                m = full.removeprefix("astro_id.")
                found |= {m} & set(MODULES)
    return found - {mod}


def test_every_module_has_one_part_and_every_name_in_the_table_exists():
    assert {m for m in MODULES if _part(m) is None} == set(), "add the module to the table in docs/DETAILS.md"
    for pats, _ in TABLE.values():
        for p in pats:
            assert p in MODULES or (p.endswith(".*") and p[:-2] in MODULES), f"{p} is in the table but not in the code"


@pytest.mark.parametrize("mod", MODULES)
def test_module_imports_only_what_its_part_may(mod):
    part = _part(mod)
    bad = {m: _part(m) for m in _imports(mod)
           if _part(m) != part and _part(m) not in TABLE[part][1] and (mod, m) not in EXCEPTIONS}
    assert not bad, f"{mod} ({part}) may import only {sorted(TABLE[part][1])}"


def test_the_exceptions_are_still_needed():
    assert all(m in _imports(mod) for mod, m in EXCEPTIONS)


def test_the_table_has_no_cycle():
    left = {part: set(may) for part, (_, may) in TABLE.items()}
    assert set().union(*left.values()) <= set(left)
    while left:
        free = [p for p, may in left.items() if not may & set(left)]
        assert free, f"cycle among {sorted(left)}"
        for p in free:
            del left[p]
