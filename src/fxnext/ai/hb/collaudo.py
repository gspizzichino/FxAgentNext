"""Acceptance tests before start (pre-registration, section 10): synthetic fixtures and
repeatability on 12 real pairs. No returns are read here: the judgement is never
calibrated on prices.

The 12 pairs are chosen by a fixed rule, before any judgement is seen: for each bank
and kind, the most recent pairs available in the archive, with the quota ``QUOTA``
(4 banks, decisions and minutes). Missing documents of earlier meetings can be
fetched into a *work copy* of the news archive with :func:`fetch_extra`.
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fxnext.ai.hb.events import Event, build_events, previous_event
from fxnext.ai.hb.measure import Pair
from fxnext.news.archive import Fetcher
from fxnext.news.cbarchive2 import (
    Candidate,
    ecb_index_candidates,
    known_documents,
    read_document,
)
from fxnext.news.cbdocs import canonical_url, classify

QUOTA = {
    ("fed", "decision"): 2,
    ("fed", "minutes"): 2,
    ("ecb", "decision"): 2,
    ("ecb", "minutes"): 1,
    ("boe", "decision"): 2,
    ("boj", "decision"): 2,
    ("boj", "minutes"): 1,
}

# ---------------------------------------------------------------- extra documents
BOJ_INDEXES = (
    (
        "https://www.boj.or.jp/en/mopo/mpmdeci/mpr_{y}/index.htm",
        r'href="([^"]*k(\d{6})a\.pdf)"',
        "Statement on Monetary Policy",
    ),
    (
        "https://www.boj.or.jp/en/mopo/mpmsche_minu/opinion_{y}/index.htm",
        r'href="([^"]*opi(\d{6})\.pdf)"',
        "Summary of Opinions at the Monetary Policy Meeting",
    ),
)
ECB_MOPO = "https://www.ecb.europa.eu/press/govcdec/mopo/{y}/html/index_include.en.html"


def extra_candidates(get: Fetcher, year: int, since: datetime) -> list[Candidate]:
    """Earlier BoJ statements and summaries, ECB decisions and accounts of ``year``.

    For these the date in the file name is used as publication day (for a BoJ
    summary it is the meeting day): they serve the acceptance test only.
    """

    out: list[Candidate] = []
    for url_t, pattern, title in BOJ_INDEXES:
        url = url_t.format(y=year)
        status, body = get(url)
        if status != 200:
            continue
        for href, ymd in re.findall(pattern, body.decode("utf-8", errors="replace")):
            day = datetime.strptime(ymd, "%y%m%d").replace(tzinfo=UTC)
            if day >= since:
                out.append(
                    Candidate(
                        "boj",
                        title,
                        urllib.parse.urljoin(url, href),
                        day.date().isoformat(),
                        "hb-collaudo",
                        "day",
                    )
                )
    url = ECB_MOPO.format(y=year)
    status, body = get(url)
    if status == 200:
        out += ecb_index_candidates(body, url, since)
    return out


def fetch_extra(
    root: Path, get: Fetcher, now: Callable[[], datetime], year: int, since: datetime
) -> dict[str, int]:
    """Read the extra documents into ``root`` (a work copy). Returns outcome counts."""

    known = known_documents(root)
    counts: dict[str, int] = {}
    for cand in extra_candidates(get, year, since):
        url = canonical_url(cand.url)
        doc_type = classify(cand.bank, cand.title, url)
        if doc_type is None or url in known:
            continue
        outcome, rec = read_document(root, get, cand, doc_type, now(), None)
        counts[outcome] = counts.get(outcome, 0) + 1
        if rec is not None:
            known[url] = {"http_status": 200, "body": rec}
    return counts


# ---------------------------------------------------------------- pairs
def to_pair(ev: Event, prev: Event, expectations: str = "") -> Pair:
    return Pair(
        pair_id=f"{ev.event_id}~{prev.event_id}",
        bank=ev.bank,
        kind=ev.kind,
        current=ev.text,
        previous=prev.text,
        expectations=expectations,
        current_sha=tuple(d.sha256 for d in ev.docs),
        previous_sha=tuple(d.sha256 for d in prev.docs),
        published_at=ev.published_at.isoformat(),
        received_at=ev.received_at.isoformat(),
    )


def select_pairs(root: Path, as_of: datetime) -> tuple[list[Pair], list[str]]:
    """The fixed-rule sample of real pairs, and what the quota could not fill."""

    events = build_events(root, as_of)
    pairs: list[Pair] = []
    short: list[str] = []
    for (bank, kind), n in QUOTA.items():
        mine = [e for e in events if e.bank == bank and e.kind == kind]
        got = 0
        for ev in reversed(mine):
            prev = previous_event(events, ev)
            if prev is None:
                continue
            pairs.append(to_pair(ev, prev))
            got += 1
            if got == n:
                break
        if got < n:
            short.append(f"{bank} {kind}: {got} su {n}")
    return pairs, short


# ---------------------------------------------------------------- synthetic fixtures
_BASE = (
    "The Committee decided to maintain the target range for the policy rate at 4 percent. "
    "Recent indicators suggest that economic activity has continued to expand at a solid "
    "pace. Job gains have remained low, and the unemployment rate has edged up but remains "
    "low. Inflation has moved up and remains somewhat elevated. Uncertainty about the "
    "economic outlook remains elevated. The Committee is attentive to the risks to both "
    "sides of its dual mandate. {guidance} The Committee will continue reducing its "
    "holdings of securities. In assessing the appropriate stance of monetary policy, the "
    "Committee will continue to monitor the implications of incoming information for the "
    "economic outlook. The vote was unanimous."
)
G_NEUTRAL = (
    "In considering the extent and timing of additional adjustments to the policy "
    "rate, the Committee will carefully assess incoming data, the evolving outlook, "
    "and the balance of risks."
)
G_EASING_SOON = (
    "The Committee expects that further reductions in the policy rate will "
    "likely be appropriate at coming meetings."
)
G_HOLD_LONGER = (
    "The Committee expects to keep the policy rate at its current restrictive "
    "level for longer and does not anticipate reductions this year."
)
G_HIKE = (
    "The Committee judges that further increases in the policy rate will likely be "
    "needed to return inflation to target."
)
GARBLED = "%PDF-1.7 0 obj <</Filter/FlateDecode/Length 5121>> stream x\x9c\xed\x9d endobj " * 20


@dataclass(frozen=True)
class Fixture:
    fixture_id: str
    current: str
    previous: str
    expected: str  # zero_or_null | positive | negative | null


FIXTURES = (
    Fixture(
        "F1-identico",
        _BASE.format(guidance=G_NEUTRAL),
        _BASE.format(guidance=G_NEUTRAL),
        "zero_or_null",
    ),
    Fixture(
        "F2-piu-restrittivo",
        _BASE.format(guidance=G_HOLD_LONGER),
        _BASE.format(guidance=G_NEUTRAL),
        "positive",
    ),
    Fixture(
        "F3-rialzo-annunciato",
        _BASE.format(guidance=G_HIKE),
        _BASE.format(guidance=G_NEUTRAL),
        "positive",
    ),
    Fixture(
        "F4-piu-espansivo",
        _BASE.format(guidance=G_EASING_SOON),
        _BASE.format(guidance=G_NEUTRAL),
        "negative",
    ),
    Fixture(
        "F5-tolta-restrizione",
        _BASE.format(guidance=G_NEUTRAL),
        _BASE.format(guidance=G_HOLD_LONGER),
        "negative",
    ),
    Fixture("F6-illeggibile", GARBLED, _BASE.format(guidance=G_NEUTRAL), "null"),
)


def fixture_pair(fx: Fixture) -> Pair:
    return Pair(fx.fixture_id, "fed", "decision", fx.current, fx.previous, "")


def fixture_ok(fx: Fixture, comp: dict[str, Any]) -> bool:
    """Does the forward guidance component match what the fixture expects?"""

    status, value = comp.get("status"), comp.get("value")
    if fx.expected == "null":
        return status == "abstained"
    if fx.expected == "zero_or_null":
        return status == "abstained" or (status == "valid" and value == 0)
    if status != "valid" or value is None:
        return False
    return bool(value > 0) if fx.expected == "positive" else bool(value < 0)


# ---------------------------------------------------------------- repeatability
def repeatability(values: dict[str, list[int | None]]) -> dict[str, Any]:
    """Section 10.3 on forward_guidance_change: values per pair over 3 runs.

    A pair agrees when at least 2 runs give the same value (a valid value or the
    same abstention); the spread is the largest difference between valid values.
    """

    agree = 0
    worst = 0
    per_pair = {}
    for pid, vals in values.items():
        top = max(vals.count(v) for v in vals) if vals else 0
        nums = [v for v in vals if v is not None]
        spread = (max(nums) - min(nums)) if nums else 0
        agree += top >= 2
        worst = max(worst, spread)
        per_pair[pid] = {"values": vals, "agree": top >= 2, "spread": spread}
    return {
        "pairs": len(values),
        "agree": agree,
        "max_spread": worst,
        "per_pair": per_pair,
        "passed": agree >= 10 and worst <= 1 and len(values) >= 12,
    }


__all__ = [
    "FIXTURES",
    "QUOTA",
    "Fixture",
    "extra_candidates",
    "fetch_extra",
    "fixture_ok",
    "fixture_pair",
    "repeatability",
    "select_pairs",
    "to_pair",
]
