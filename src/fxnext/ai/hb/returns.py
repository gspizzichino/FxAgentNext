"""Return of a currency against the equal-weighted basket of the other three
(pre-registration, section 4).

Prices: mid = (BID + ASK) / 2 of M1 bars of EURUSD, GBPUSD and USDJPY, keyed by the
bar's opening minute (epoch seconds, UTC). Value in dollars, in logs:
u_EUR = ln EURUSD, u_GBP = ln GBPUSD, u_JPY = -ln USDJPY, u_USD = 0, and
r_c = Δu_c - mean of Δu_k over the other three currencies.

The window starts at the close of the first bar opening at or after ``start`` and
ends after ``minutes`` minutes of open market (minutes with a bar on all three pairs).
Weekends and holidays without quotes do not count; any other gap longer than
``MAX_GAP`` makes the return missing. Holidays are the UTC days in ``HOLIDAYS``
(the pre-registration says they do not count, see docs/M15-hb.md).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

PAIRS = ("EURUSD", "GBPUSD", "USDJPY")
CURRENCIES = ("EUR", "GBP", "JPY", "USD")
WINDOW_MINUTES = 1440
MAX_GAP = timedelta(minutes=60)
HOLIDAYS = ((12, 25), (1, 1))


def usd_values(prices: Mapping[str, float]) -> dict[str, float]:
    return {
        "EUR": math.log(prices["EURUSD"]),
        "GBP": math.log(prices["GBPUSD"]),
        "JPY": -math.log(prices["USDJPY"]),
        "USD": 0.0,
    }


def basket_return(currency: str, p0: Mapping[str, float], p1: Mapping[str, float]) -> float:
    u0, u1 = usd_values(p0), usd_values(p1)
    d = {c: u1[c] - u0[c] for c in CURRENCIES}
    others = [d[k] for k in CURRENCIES if k != currency]
    return d[currency] - sum(others) / len(others)


def _closed(a: datetime, b: datetime) -> bool:
    """True when the gap a -> b is a weekend or a listed holiday (market closed)."""

    t = a
    while t < b:
        wd = t.weekday()
        weekend = (wd == 4 and t.hour >= 20) or wd == 5 or (wd == 6 and t.hour < 22)
        holiday = (t.month, t.day) in HOLIDAYS
        if not (weekend or holiday):
            return False
        t += timedelta(minutes=30)
    return True


@dataclass(frozen=True)
class WindowReturn:
    status: str  # ok | pending | missing
    value: float | None
    start: datetime | None
    end: datetime | None
    reason: str = ""


def window_return(
    currency: str,
    bars: Mapping[str, Mapping[int, float]],
    start: datetime,
    minutes: int = WINDOW_MINUTES,
) -> WindowReturn:
    """``bars[pair][epoch_minute_open] = mid close``. ``pending`` when the data do not
    reach the end of the window yet (prices of the following days not downloaded)."""

    common = sorted(set.intersection(*(set(bars.get(p, {})) for p in PAIRS)))
    t0 = start.timestamp()
    first = next((i for i, m in enumerate(common) if m >= t0), None)
    if first is None:
        return WindowReturn("pending", None, None, None, "nessuna barra dopo l'inizio")
    last = first + minutes
    if last >= len(common):
        return WindowReturn("pending", None, None, None, "finestra non ancora coperta dai dati")
    for a, b in zip(common[first:last], common[first + 1 : last + 1], strict=True):
        ta, tb = datetime.fromtimestamp(a, UTC), datetime.fromtimestamp(b, UTC)
        if tb - ta > MAX_GAP and not _closed(ta + timedelta(minutes=1), tb):
            return WindowReturn(
                "missing", None, None, None, f"buco di prezzi {ta:%Y-%m-%d %H:%M}-{tb:%H:%M} UTC"
            )
    m0, m1 = common[first], common[last]
    p0 = {p: bars[p][m0] for p in PAIRS}
    p1 = {p: bars[p][m1] for p in PAIRS}
    return WindowReturn(
        "ok",
        basket_return(currency, p0, p1),
        datetime.fromtimestamp(m0, UTC) + timedelta(minutes=1),
        datetime.fromtimestamp(m1, UTC) + timedelta(minutes=1),
    )


__all__ = [
    "PAIRS",
    "WINDOW_MINUTES",
    "WindowReturn",
    "basket_return",
    "usd_values",
    "window_return",
]
