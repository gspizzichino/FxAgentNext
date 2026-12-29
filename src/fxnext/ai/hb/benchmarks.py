"""Deterministic benchmarks of model A (pre-registration, section 5).

1. Rate surprise: decided rate minus the calendar forecast archived *before*
   publication, in basis points (decisions only; not applicable to minutes). The
   calendar feed archived by the project has no ``actual`` field (checked on the
   archive 2026-11-16..12-08: 5,565 records, none with an actual), so the decided rate
   is read from the bank's own decision text (:func:`decided_rate`), the same rate
   the calendar forecasts (see ``RATE_TITLES``).
2. Dictionary tone change: hawkish-minus-dovish score of the current document minus
   that of the previous one, with the noun/adjective combinations of Apel and Blix
   Grimaldi (2012, Riksbank WP 261, main list), the same for the four banks.

Implementation choices where the paper is not explicit (frozen in
docs/M15-prereg-hb-cbcomm-002.md, section 5, with ``dictionary_sha``):
- a combination counts when an adjective form is within ``WINDOW`` words of a noun,
  in the same sentence;
- net score = ln((1 + hawkish) / (1 + dovish)), the "+1" form the paper attributes
  to Birz and Lott (2011) (the exact formula is not legible in the paper's text).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Apel and Blix Grimaldi (2012), main list. Multi-word nouns are matched as phrases.
NOUNS = (
    "inflation",
    "cyclical position",
    "growth",
    "price",
    "prices",
    "wage",
    "wages",
    "oil price",
    "oil prices",
    "development",
    "developments",
)
HAWKISH = (
    "high",
    "higher",
    "increase",
    "increased",
    "increases",
    "increasing",
    "fast",
    "faster",
    "strong",
    "stronger",
)
DOVISH = (
    "low",
    "lower",
    "decrease",
    "decreased",
    "decreases",
    "decreasing",
    "slow",
    "slower",
    "weak",
    "weaker",
)
WINDOW = 3


def dictionary_sha() -> str:
    material = json.dumps(
        {"nouns": NOUNS, "hawkish": HAWKISH, "dovish": DOVISH, "window": WINDOW}, sort_keys=True
    )
    return hashlib.sha256(material.encode()).hexdigest()


_WORD = re.compile(r"[a-z]+(?:-[a-z]+)?")


def _sentences(text: str) -> list[list[str]]:
    return [_WORD.findall(s) for s in re.split(r"(?<=[.!?;])\s+|\n+", text.lower())]


def counts(text: str) -> tuple[int, int]:
    """(hawkish, dovish) noun/adjective combinations in ``text``."""

    # longest noun first, so "oil prices" is one occurrence, not also "prices"
    nouns = sorted((n.split() for n in NOUNS), key=len, reverse=True)
    hawk = dove = 0
    for words in _sentences(text):
        i = 0
        while i < len(words):
            n = next((n for n in nouns if words[i : i + len(n)] == n), None)
            if n is None:
                i += 1
                continue
            lo, hi = max(0, i - WINDOW), min(len(words), i + len(n) + WINDOW)
            near = words[lo:i] + words[i + len(n) : hi]
            hawk += any(w in HAWKISH for w in near)
            dove += any(w in DOVISH for w in near)
            i += len(n)
    return hawk, dove


def net_tone(text: str) -> float:
    h, d = counts(text)
    return math.log((1 + h) / (1 + d))


def tone_change(current: str, previous: str) -> float:
    return net_tone(current) - net_tone(previous)


# ---------------------------------------------------------------- rate surprise
@dataclass(frozen=True)
class RateExpectation:
    forecast: float | None  # percent, from the last calendar record before publication
    actual: float | None  # percent, decided (from the decision text)
    forecast_received_at: str | None
    actual_source: str = ""  # text | ""

    @property
    def surprise_bp(self) -> float | None:
        if self.forecast is None or self.actual is None:
            return None
        return round((self.actual - self.forecast) * 100, 6)


def _pct(value: Any) -> float | None:
    # the calendar writes some BoJ forecasts as "<1.50%": read as 1.50 (decision of
    # Giacomo, 29/12/2026, docs/M15-hb-cbcomm-002-decisioni.md, item 3)
    m = re.fullmatch(r"\s*<?\s*(-?\d+(?:\.\d+)?)\s*%\s*", str(value or ""))
    return float(m.group(1)) if m else None


def _records(root: Path) -> list[tuple[datetime, Any]]:
    out = []
    folder = root / "calendar"
    for path in sorted(folder.glob("*/*.jsonl")) if folder.is_dir() else []:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
                at = datetime.fromisoformat(str(rec["received_at"])).astimezone(UTC)
            except (ValueError, KeyError):
                continue
            if rec.get("http_status") == 200:
                out.append((at, rec.get("body")))
    return sorted(out, key=lambda x: x[0])


# Calendar title of each bank's rate, and the rate read from the decision text: the
# two must be the same rate. Fed: upper bound of the target range (the calendar
# quotes the upper bound). ECB: main refinancing operations rate (NOT the deposit
# facility rate, although the deposit rate is the one that steers the market; the
# three move together). BoE: Bank Rate. BoJ: uncollateralized overnight call rate.
RATE_TITLES = {
    "USD": ("federal funds rate",),
    "EUR": ("main refinancing rate",),
    "GBP": ("official bank rate",),
    "JPY": ("boj policy rate",),
}

_NUM = r"(\d+(?:\.\d+)?(?:-\d/\d)?)"


def _number(token: str) -> float:
    """``3-3/4`` -> 3.75, ``4`` -> 4.0, ``2.15`` -> 2.15."""

    whole, _, frac = token.partition("-")
    value = float(whole)
    if frac:
        num, den = frac.split("/")
        value += int(num) / int(den)
    return value


_RATE_PATTERNS = {
    "USD": re.compile(
        r"target range for the federal funds rate (?:by [\d/ -]+percentage points? )?"
        rf"(?:at|to) {_NUM} to {_NUM} percent",
        re.I,
    ),
    "EUR": re.compile(
        r"interest rates on the deposit facility, the main refinancing operations and the "
        r"marginal lending facility will (?:remain unchanged at|be (?:increased|decreased|"
        rf"reduced|lowered|raised) to) {_NUM} ?%, {_NUM} ?% and {_NUM} ?%",
        re.I,
    ),
    "GBP": re.compile(
        rf"Bank Rate (?:maintained at|increased to|reduced to|cut to|raised to) {_NUM} ?%",
        re.I,
    ),
    "JPY": re.compile(
        rf"will encourage the uncollateralized overnight call rate to (?:remain|be) at around "
        rf"{_NUM} percent",
        re.I,
    ),
}
_RATE_GROUP = {"USD": 2, "EUR": 2, "GBP": 1, "JPY": 1}


def decided_rate(currency: str, text: str) -> float | None:
    """The decided rate (percent) from the bank's decision text, or None.

    None when the sentence is not found or when the text gives two different values
    (never a guess)."""

    pat = _RATE_PATTERNS.get(currency)
    if pat is None:
        return None
    flat = " ".join(text.split())
    values = {_number(m.group(_RATE_GROUP[currency])) for m in pat.finditer(flat)}
    return values.pop() if len(values) == 1 else None


def rate_expectation(
    root: Path, currency: str, published_at: datetime, text: str = ""
) -> RateExpectation:
    """Forecast from the last calendar snapshot received before publication (same
    calendar day, UTC, of the event only, so that an older meeting is never taken);
    actual from the decision ``text``. When only the publication day is known,
    ``published_at`` is midnight UTC: only snapshots of the day before count."""

    titles = RATE_TITLES.get(currency, ())
    forecast = actual = None
    fc_at = None
    for at, body in _records(root):
        for ev in body if isinstance(body, list) else []:
            if not isinstance(ev, dict) or ev.get("country") != currency:
                continue
            if not any(t in str(ev.get("title", "")).lower() for t in titles):
                continue
            try:
                when = datetime.fromisoformat(str(ev.get("date"))).astimezone(UTC)
            except ValueError:
                continue
            if when.date() != published_at.date():
                continue
            if at < published_at and _pct(ev.get("forecast")) is not None:
                forecast, fc_at = _pct(ev.get("forecast")), at.isoformat()
    actual = decided_rate(currency, text) if text else None
    return RateExpectation(forecast, actual, fc_at, "text" if actual is not None else "")


__all__ = [
    "DOVISH",
    "HAWKISH",
    "NOUNS",
    "RateExpectation",
    "counts",
    "decided_rate",
    "dictionary_sha",
    "net_tone",
    "rate_expectation",
    "tone_change",
]
