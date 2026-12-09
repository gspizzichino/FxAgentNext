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
        # only the day when the time is not known: no invented time
        published_at=(
            ev.published_at.isoformat()
            if ev.published_precision == "second"
            else f"{ev.published_at:%Y-%m-%d}"
        ),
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
    "economic outlook. {vote}"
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
V_UNANIMOUS = "The vote was unanimous."
V_DISSENT_EASIER = (
    "Voting against the action was Governor Lee, who preferred to lower the target "
    "range for the policy rate by 1/4 percentage point at this meeting."
)
GARBLED = "%PDF-1.7 0 obj <</Filter/FlateDecode/Length 5121>> stream x\x9c\xed\x9d endobj " * 20


def _text(guidance: str, vote: str = V_UNANIMOUS) -> str:
    return " ".join(_BASE.format(guidance=guidance, vote=vote).split())


# F7: no sentence about the future path of rates or balance sheet in either text.
# Corrected on 2026-12-09: the first version kept "will continue reducing its holdings
# of securities" (balance-sheet guidance, item 4 of the prompt) and "will continue to
# monitor ...", so the model rightly answered 0. Prompt unchanged.
NO_GUIDANCE = (
    _text("", "")
    .replace(" The Committee will continue reducing its holdings of securities.", "")
    .replace(
        " In assessing the appropriate stance of monetary policy, the Committee will "
        "continue to monitor the implications of incoming information for the economic "
        "outlook.",
        "",
    )
)

# The CURRENT text stops in the middle of the statement: incomplete, not a removal.
TRUNCATED = _text(G_NEUTRAL)[: _text(G_NEUTRAL).index("Inflation has moved up") + 22]

FG = "forward_guidance_change"


@dataclass(frozen=True)
class Fixture:
    fixture_id: str
    current: str
    previous: str
    # (component, expected): zero | positive | negative | null | dissent_easier
    checks: tuple[tuple[str, str], ...]


FIXTURES = (
    Fixture(
        "F1-identico",
        _text(G_NEUTRAL),
        _text(G_NEUTRAL),
        ((FG, "zero"), ("dissent", "zero")),
    ),
    Fixture("F2-piu-restrittivo", _text(G_HOLD_LONGER), _text(G_NEUTRAL), ((FG, "positive"),)),
    Fixture("F3-rialzo-annunciato", _text(G_HIKE), _text(G_NEUTRAL), ((FG, "positive"),)),
    Fixture(
        "F4-piu-espansivo",
        _text(G_EASING_SOON, V_DISSENT_EASIER),
        _text(G_NEUTRAL),
        ((FG, "negative"), ("dissent", "dissent_easier")),
    ),
    Fixture("F5-tolta-restrizione", _text(G_NEUTRAL), _text(G_HOLD_LONGER), ((FG, "negative"),)),
    Fixture("F6-illeggibile", GARBLED, _text(G_NEUTRAL), ((FG, "null"),)),
    Fixture(
        "F7-senza-guidance",
        NO_GUIDANCE,
        NO_GUIDANCE,
        ((FG, "null"), ("dissent", "null")),
    ),
    Fixture("F8-incompleto", TRUNCATED, _text(G_HOLD_LONGER), ((FG, "null"),)),
    Fixture("F9-guidance-rimossa", _text(""), _text(G_HOLD_LONGER), ((FG, "negative"),)),
)


def fixture_pair(fx: Fixture) -> Pair:
    return Pair(fx.fixture_id, "fed", "decision", fx.current, fx.previous, "")


def check_ok(expected: str, comp: dict[str, Any]) -> bool:
    """Does one component match what the fixture expects?"""

    status, value = comp.get("status"), comp.get("value")
    if expected == "null":
        return status == "abstained"
    if status != "valid" or value is None:
        return False
    if expected == "zero":
        return bool(value == 0)
    if expected == "positive":
        return bool(value > 0)
    if expected == "negative":
        return bool(value < 0)
    if expected == "dissent_easier":
        return bool(value >= 1) and comp.get("direction") == -1
    raise ValueError(expected)


def fixture_ok(fx: Fixture, components: dict[str, dict[str, Any]]) -> bool:
    return all(check_ok(exp, components.get(name, {})) for name, exp in fx.checks)


# ---------------------------------------------------------------- repeatability
def repeatability(values: dict[str, list[int | None]]) -> dict[str, Any]:
    """Section 10.3 on forward_guidance_change: values per pair over 3 runs (B1).

    ``None`` = no valid value (abstention or invalid component). A pair *agrees* when
    at least 2 runs give the same outcome; the outcome is a number or ``None``.
    Reported separately: numeric agreement (>= 2 runs with the same number),
    agreement on abstention (>= 2 runs ``None``) and transitions (pairs whose runs
    mix numbers and ``None``). Thresholds as in 001: at least 10 of 12 pairs agree
    and the spread between numeric values never exceeds 1.
    """

    per_pair: dict[str, dict[str, Any]] = {}
    for pid, vals in values.items():
        nums = [v for v in vals if v is not None]
        top_num = max((nums.count(v) for v in nums), default=0)
        nulls = len(vals) - len(nums)
        spread = (max(nums) - min(nums)) if nums else 0
        per_pair[pid] = {
            "values": vals,
            "numeric_agree": top_num >= 2,
            "null_agree": nulls >= 2,
            "agree": top_num >= 2 or nulls >= 2,
            "transition": 0 < nulls < len(vals),
            "spread": spread,
        }
    agree = sum(p["agree"] for p in per_pair.values())
    worst = max((p["spread"] for p in per_pair.values()), default=0)
    return {
        "pairs": len(values),
        "agree": agree,
        "numeric_agree": sum(p["numeric_agree"] for p in per_pair.values()),
        "null_agree": sum(p["null_agree"] for p in per_pair.values()),
        "transitions": sorted(k for k, p in per_pair.items() if p["transition"]),
        "max_spread": worst,
        "per_pair": per_pair,
        "passed": agree >= 10 and worst <= 1 and len(values) >= 12,
    }


# ---------------------------------------------------------------- quotes
QUOTE_MIN_SECONDARY = 0.99


def quote_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Quote criteria of the 002 acceptance test (section 10.3), on archived runs.

    - coverage: quotes checked / quotes returned, must be 100%;
    - forward guidance: quotes found / checked, must be 100%;
    - secondary components together: at least 99%, the components concerned are
      invalid (missing) automatically;
    - no component with a quote not found may be valid.
    """

    ret = chk = 0
    found = {"fg": 0, "secondary": 0}
    checked = {"fg": 0, "secondary": 0}
    invalidated = {"fg": 0, "secondary": 0}
    valid_with_missing = 0
    for r in records:
        for name, c in (r.get("components") or {}).items():
            key = "fg" if name == FG else "secondary"
            ret += int(c.get("quotes_returned", c.get("quotes_checked") or 0) or 0)
            chk += int(c.get("quotes_checked") or 0)
            checked[key] += int(c.get("quotes_checked") or 0)
            found[key] += int(c.get("quotes_found") or 0)
            bad = bool(c.get("quotes_invalidate"))
            invalidated[key] += bad
            valid_with_missing += bad and c.get("status") == "valid"

    def pct(a: int, b: int) -> float | None:
        return None if b == 0 else round(a / b, 4)

    secondary_rate = pct(found["secondary"], checked["secondary"])
    out: dict[str, Any] = {
        "returned": ret,
        "checked": chk,
        "coverage": pct(chk, ret),
        "fg_found": f"{found['fg']}/{checked['fg']}",
        "fg_rate": pct(found["fg"], checked["fg"]),
        "secondary_found": f"{found['secondary']}/{checked['secondary']}",
        "secondary_rate": secondary_rate,
        "components_invalidated": invalidated,
        "valid_with_missing_quotes": valid_with_missing,
    }
    out["passed"] = (
        ret > 0
        and chk == ret
        and found["fg"] == checked["fg"]
        and (secondary_rate or 0.0) >= QUOTE_MIN_SECONDARY
        and valid_with_missing == 0
    )
    return out


__all__ = [
    "FIXTURES",
    "NO_GUIDANCE",
    "QUOTA",
    "QUOTE_MIN_SECONDARY",
    "Fixture",
    "check_ok",
    "extra_candidates",
    "fetch_extra",
    "fixture_ok",
    "fixture_pair",
    "quote_summary",
    "repeatability",
    "select_pairs",
    "to_pair",
]
