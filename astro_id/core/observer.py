"""Where and when a photo was taken, as the solver's checks need it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass
class Site:
    lat: float
    lon: float
    elev_m: float = 0.0
    name: str | None = None
    # 0.15.1 (B-P24): False when no elevation was given; the sums use 0 m, the words say "unknown" (never "0 m")
    elev_known: bool = field(default=True, compare=False)


def window(t: datetime, tol_min: float, steps: int = 5) -> list[datetime]:
    """Evenly spaced samples over [t - tol, t + tol] (always includes the ends and t)."""
    if tol_min <= 0:
        return [t]
    n = max(3, steps | 1)
    return [t + timedelta(minutes=tol_min * (2 * i / (n - 1) - 1)) for i in range(n)]
