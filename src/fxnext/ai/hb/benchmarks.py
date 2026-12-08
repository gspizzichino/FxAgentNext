"""Deterministic benchmarks of model A (pre-registration, section 5).

1. Rate surprise: decided rate minus the calendar forecast archived *before*
   publication, in basis points (decisions only; not applicable to minutes).
2. Dictionary tone change: hawkish-minus-dovish score of the current document minus
   that of the previous one, with the noun/adjective combinations of Apel and Blix
   Grimaldi (2012, Riksbank WP 261, main list), the same for the four banks.

Implementation choices where the paper is not explicit (see docs/M15-hb.md):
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
    actual: float | None  # percent, decided
    forecast_received_at: str | None

    @property
    def surprise_bp(self) -> float | None:
        if self.forecast is None or self.actual is None:
            return None
        return round((self.actual - self.forecast) * 100, 6)


def _pct(value: Any) -> float | None:
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*%\s*", str(value or ""))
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


RATE_TITLES = {
    "USD": ("federal funds rate",),
    "EUR": ("main refinancing rate",),
    "GBP": ("official bank rate",),
    "JPY": ("boj policy rate",),
}


def rate_expectation(root: Path, currency: str, published_at: datetime) -> RateExpectation:
    """Forecast from the last calendar snapshot received before publication; actual
    from the first snapshot after it that reports one. Same calendar day (UTC) of the
    event only, so that an older meeting is never taken."""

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
            if at >= published_at and actual is None and _pct(ev.get("actual")) is not None:
                actual = _pct(ev.get("actual"))
    return RateExpectation(forecast, actual, fc_at)


__all__ = [
    "DOVISH",
    "HAWKISH",
    "NOUNS",
    "RateExpectation",
    "counts",
    "dictionary_sha",
    "net_tone",
    "rate_expectation",
    "tone_change",
]
