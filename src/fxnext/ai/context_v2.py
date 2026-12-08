"""What ai-ombra-v2 reads, point in time, and whether it is good enough to judge.

Context version ``ctx-v2``. Differences from v1 (:mod:`fxnext.ai.context`, kept
unchanged as the record of what v1 read):

- central bank documents come from ``cb-text-v2``: typed (decision, press
  conference, minutes, outlook), dated by the bank (``published_at``) and
  extracted as text (BoJ PDFs, full Fed minutes, ECB);
- a document is *available* at ``as_of`` only if the PC had it by then
  (``received_at <= as_of``) and it was published by then (``published_at <= as_of``);
- documents are chosen by publication date, never by when the PC first saw them;
- a daily judgement and an event judgement need different things (see
  :func:`daily_context` and :func:`event_context`);
- before any call, deterministic checks decide whether each currency's context is
  fresh, readable and complete. A currency that fails is not asked about (no forced
  judgement) and the reason is recorded; when nothing usable is left the run is
  recorded as ``skipped_context`` and the model is not called.

The model, the frozen prompt and the M7 criteria do not change.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fxnext.ai.context import Source, calendar_text, cot_text
from fxnext.ai.schema import BANK_OF, CURRENCIES, Kind

CONTEXT_VERSION = "ctx-v2"
CB_SOURCE = "cb-text-v2"
# Longest gap between two rate decisions of these banks is about eight weeks
MAX_DECISION_AGE = timedelta(days=63)
CALENDAR_MAX_AGE = timedelta(hours=36)
COT_MAX_AGE = timedelta(days=11)  # Tuesday positions, published the Friday after
CALENDAR_HISTORY = timedelta(days=70)
# a scheduled release is "missing" only once the archive had time to read it
RELEASE_GRACE = timedelta(hours=3)
DECISION_CHARS = 8_000
OTHER_CHARS = 6_000
TRIGGER_CHARS = 12_000
LATER_TYPES = ("press_conference", "minutes", "outlook")
BANK_LABEL = {"fed": "Fed", "ecb": "BCE", "boe": "BoE", "boj": "BoJ"}
TYPE_LABEL = {
    "decision": "decisione",
    "press_conference": "conferenza stampa",
    "minutes": "verbale",
    "outlook": "rapporto previsioni",
}
# Forex Factory titles of each bank's scheduled releases
CAL_DECISION = {
    "USD": ("federal funds rate", "fomc statement"),
    "EUR": ("main refinancing rate", "monetary policy statement"),
    "GBP": ("official bank rate", "mpc official bank rate votes"),
    "JPY": ("boj policy rate", "monetary policy statement"),
}
CAL_MINUTES = {
    "USD": ("fomc meeting minutes",),
    "EUR": ("monetary policy meeting accounts",),
}
# Where the policy discussion is in long texts (the head is the staff review).
# (pattern, characters kept before the match): the Fed's "Committee Policy Actions"
# closes the participants' policy discussion, so the excerpt ends around it.
ANCHORS: dict[tuple[str, str], tuple[tuple[str, int], ...]] = {
    ("fed", "minutes"): (
        (r"Participants['’] Views on Current Conditions", 0),
        (r"Committee Policy Actions?", 4_500),
    ),
    # ECB accounts: the stance discussion comes after a long economic analysis
    ("ecb", "minutes"): (
        (r"Monetary policy stance and policy considerations", 0),
        (r"Monetary policy stance", 0),
        (r"Governing Council['’]s discussion", 0),
    ),
    ("boj", "minutes"): ((r"Opinions on Monetary Policy", 0),),
}


# ---------------------------------------------------------------- documents
@dataclass(frozen=True)
class Doc:
    bank: str
    currency: str
    doc_type: str
    title: str
    doc_url: str
    published_at: datetime
    received_at: datetime
    sha256: str  # of the archive record (as v1)
    version: int
    problems: tuple[str, ...]
    text: str
    published_precision: str = "second"

    @property
    def usable(self) -> bool:
        return not self.problems

    def describe(self) -> dict[str, Any]:
        return {
            "bank": self.bank,
            "doc_type": self.doc_type,
            "title": self.title,
            "doc_url": self.doc_url,
            "published_at": self.published_at.isoformat(),
            "received_at": self.received_at.isoformat(),
            "sha256": self.sha256,
            "version": self.version,
            "problems": list(self.problems),
            "text_chars": len(self.text),
        }


def _records(root: Path, source: str) -> Iterator[dict[str, Any]]:
    folder = root / source
    if not folder.is_dir():
        return
    for path in sorted(folder.glob("*/*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and rec.get("http_status") == 200:
                yield rec


def _time(value: Any) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(UTC)


def available_documents(root: Path, as_of: datetime) -> list[Doc]:
    """Latest version, as known at ``as_of``, of every document available at ``as_of``.

    Documents without a publication date are left out: they cannot be placed in time.
    """

    latest: dict[str, Doc] = {}
    for rec in _records(root, CB_SOURCE):
        body = rec.get("body")
        if not isinstance(body, dict) or body.get("currency") not in CURRENCIES:
            continue
        received, published = _time(rec.get("received_at")), _time(body.get("published_at"))
        if received is None or published is None or received > as_of or published > as_of:
            continue
        doc = Doc(
            str(body.get("bank")),
            str(body.get("currency")),
            str(body.get("doc_type")),
            str(body.get("title", "")),
            str(body.get("doc_url")),
            published,
            received,
            str(rec.get("sha256")),
            int(body.get("version", 1)),
            tuple(str(p) for p in body.get("problems") or ()),
            str(body.get("text", "")),
            str(body.get("published_precision", "second")),
        )
        old = latest.get(doc.doc_url)
        if old is None or (doc.version, doc.received_at) >= (old.version, old.received_at):
            latest[doc.doc_url] = doc
    return sorted(latest.values(), key=lambda d: (d.published_at, d.received_at))


def excerpt(doc: Doc, budget: int) -> tuple[str, bool]:
    """Text sent to the model: the head, or for long minutes the policy discussion.

    Returns (text, is_excerpt). The anchors are fixed per bank and document type.
    """

    text = doc.text
    if len(text) <= budget:
        return text, False
    for pattern, before in ANCHORS.get((doc.bank, doc.doc_type), ()):
        m = re.search(pattern, text, re.I)
        if m:
            start = max(0, m.start() - before)
            return text[start : start + budget], True
    return text[:budget], True


# ---------------------------------------------------------------- calendar
@dataclass(frozen=True)
class CalEvent:
    currency: str
    title: str
    at: datetime


def calendar_history(root: Path, as_of: datetime) -> list[CalEvent]:
    """Central bank releases scheduled in the calendar snapshots known at ``as_of``."""

    seen: dict[tuple[str, str, datetime], CalEvent] = {}
    for rec in _records(root, "calendar"):
        received = _time(rec.get("received_at"))
        if received is None or received > as_of or received < as_of - CALENDAR_HISTORY:
            continue
        body = rec.get("body")
        for ev in body if isinstance(body, list) else []:
            if not isinstance(ev, dict) or ev.get("country") not in CURRENCIES:
                continue
            title = str(ev.get("title") or "")
            at = _time(ev.get("date"))
            if at is None:
                continue
            seen[(str(ev["country"]), title.lower(), at)] = CalEvent(str(ev["country"]), title, at)
    return sorted(seen.values(), key=lambda e: e.at)


def _matches(ev: CalEvent, names: tuple[str, ...]) -> bool:
    low = ev.title.lower()
    return any(n in low for n in names)


def _latest(root: Path, source: str, as_of: datetime) -> tuple[datetime, dict[str, Any]] | None:
    best = None
    for rec in _records(root, source):
        at = _time(rec.get("received_at"))
        if at is not None and at <= as_of and (best is None or at >= best[0]):
            best = (at, rec)
    return best


# ---------------------------------------------------------------- quality
@dataclass
class Check:
    """Outcome of the context checks of one run."""

    ok_currencies: list[str] = field(default_factory=list)
    failed: dict[str, list[str]] = field(default_factory=dict)  # currency -> reasons
    blocking: list[str] = field(default_factory=list)  # reasons that stop the whole run
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok_currencies": self.ok_currencies,
            "failed": self.failed,
            "blocking": self.blocking,
            "warnings": self.warnings,
        }


def _bank_check(
    ccy: str, docs: list[Doc], cal: list[CalEvent], as_of: datetime
) -> tuple[list[str], Doc | None]:
    """Problems of one bank's context, and its latest usable decision."""

    bank = BANK_OF[ccy]
    mine = [d for d in docs if d.bank == bank]
    decisions = [d for d in mine if d.doc_type == "decision"]
    usable = [d for d in decisions if d.usable]
    problems: list[str] = []
    last = usable[-1] if usable else None
    if decisions and not decisions[-1].usable:
        problems.append(
            f"ultima decisione illeggibile ({decisions[-1].title}: "
            + "; ".join(decisions[-1].problems)
            + ")"
        )
    if last is None:
        problems.append("nessuna decisione leggibile in archivio")
        return problems, None
    age = as_of - last.published_at
    if age > MAX_DECISION_AGE:
        problems.append(f"ultima decisione vecchia di {age.days} giorni")
    since = last.published_at + timedelta(days=1)
    missed = [
        ev
        for ev in cal
        if ev.currency == ccy
        and _matches(ev, CAL_DECISION.get(ccy, ()))
        and since < ev.at <= as_of - RELEASE_GRACE
    ]
    if missed:
        problems.append(
            f"il calendario indica una decisione il {missed[0].at:%Y-%m-%d} che l'archivio non ha"
        )
    due = [
        ev
        for ev in cal
        if ev.currency == ccy
        and _matches(ev, CAL_MINUTES.get(ccy, ()))
        and as_of - MAX_DECISION_AGE <= ev.at <= as_of - RELEASE_GRACE
    ]
    if due:
        ev = due[-1]
        got = [
            d
            for d in mine
            if d.doc_type == "minutes" and d.published_at >= ev.at - timedelta(days=1)
        ]
        if not got:
            problems.append(
                f"il calendario indica un verbale il {ev.at:%Y-%m-%d} che l'archivio non ha"
            )
        elif not got[-1].usable:
            problems.append("verbale illeggibile: " + "; ".join(got[-1].problems))
    return problems, last


# ---------------------------------------------------------------- contexts
@dataclass
class Context:
    kind: Kind
    as_of: datetime
    sources: list[Source]
    check: Check
    currencies: tuple[str, ...]  # the ones the model is asked about
    documents: list[dict[str, Any]]  # what was chosen, with dates and problems
    excerpts: dict[str, bool]  # source id -> text cut at an anchor or at the budget
    trigger: Doc | None = None


class _Builder:
    def __init__(self) -> None:
        self.sources: list[Source] = []
        self.docs: list[dict[str, Any]] = []
        self.excerpts: dict[str, bool] = {}

    def add(self, label: str, at: datetime, sha: str, text: str) -> str:
        sid = f"S{len(self.sources) + 1}"
        self.sources.append(Source(sid, label, at.isoformat(), sha, text))
        return sid

    def add_doc(self, doc: Doc, budget: int, role: str) -> str:
        text, cut = excerpt(doc, budget)
        when = (
            f"{doc.published_at:%Y-%m-%d}"
            if doc.published_precision == "day"
            else f"{doc.published_at:%Y-%m-%d %H:%M} UTC"
        )
        label = (
            f"{BANK_LABEL.get(doc.bank, doc.bank)} ({doc.currency}), "
            f"{TYPE_LABEL.get(doc.doc_type, doc.doc_type)}: {doc.title}, pubblicato {when}"
        )
        if cut:
            label += ", estratto"
        sid = self.add(label, doc.received_at, doc.sha256, text)
        self.excerpts[sid] = cut
        self.docs.append({"source_id": sid, "role": role, **doc.describe(), "excerpt": cut})
        return sid


def _common(b: _Builder, root: Path, as_of: datetime, check: Check, *, need_cot: bool) -> None:
    cal = _latest(root, "calendar", as_of)
    if cal is None or as_of - cal[0] > CALENDAR_MAX_AGE:
        check.blocking.append("calendario assente o più vecchio di 36 ore")
    else:
        text = calendar_text(cal[1], as_of)
        if text.startswith("(nessun evento"):
            check.blocking.append("il calendario non copre la settimana del giudizio")
        b.add("Calendario Forex Factory", cal[0], str(cal[1].get("sha256")), text)
    if not need_cot:
        return
    cot = _latest(root, "cot", as_of)
    if cot is None:
        check.warnings.append("COT assente")
        return
    dates = [
        str(r.get("report_date_as_yyyy_mm_dd", ""))[:10]
        for r in cot[1].get("body") or []
        if isinstance(r, dict)
    ]
    newest = _time(max(dates)) if dates else None
    if newest is None or as_of - newest > COT_MAX_AGE:
        check.warnings.append("COT non aggiornato (ultima settimana oltre 11 giorni fa)")
    b.add(
        "COT CFTC (Traders in Financial Futures)",
        cot[0],
        str(cot[1].get("sha256")),
        cot_text(cot[1]),
    )


def daily_context(root: Path, as_of: datetime) -> Context:
    """Global judgement on four currencies.

    Needs: a fresh calendar (else the run is skipped), the COT if available, and for
    each bank its latest readable decision plus at most one later document of each
    other kind (press conference, minutes, outlook) published from the decision day on.
    """

    b, check = _Builder(), Check()
    _common(b, root, as_of, check, need_cot=True)
    docs = available_documents(root, as_of)
    cal = calendar_history(root, as_of)
    for ccy in CURRENCIES:
        problems, last = _bank_check(ccy, docs, cal, as_of)
        if problems:
            check.failed[ccy] = problems
            continue
        assert last is not None
        check.ok_currencies.append(ccy)
        b.add_doc(last, DECISION_CHARS, "ultima decisione")
        bank = BANK_OF[ccy]
        for kind in LATER_TYPES:
            later = [
                d
                for d in docs
                if d.bank == bank
                and d.doc_type == kind
                and d.usable
                and d.published_at >= last.published_at - timedelta(days=1)
            ]
            if later:
                b.add_doc(later[-1], OTHER_CHARS, f"dopo la decisione: {kind}")
    return Context("daily", as_of, b.sources, check, tuple(check.ok_currencies), b.docs, b.excerpts)


def event_context(root: Path, as_of: datetime, trigger: Doc) -> Context:
    """Judgement on one currency right after its bank's decision.

    Needs: the decision itself, readable (else skipped); the calendar (expectations);
    the bank's previous readable decision and its latest minutes, for comparison.
    """

    b, check = _Builder(), Check()
    _common(b, root, as_of, check, need_cot=False)
    ccy = trigger.currency
    if not trigger.usable:
        check.blocking.append("decisione illeggibile: " + "; ".join(trigger.problems))
    docs = available_documents(root, as_of)
    b.add_doc(trigger, TRIGGER_CHARS, "decisione appena pubblicata")
    earlier = [
        d
        for d in docs
        if d.bank == trigger.bank
        and d.doc_type == "decision"
        and d.usable
        and d.published_at < trigger.published_at - timedelta(days=1)
    ]
    if earlier:
        b.add_doc(earlier[-1], DECISION_CHARS, "decisione precedente")
    else:
        check.warnings.append("decisione precedente non disponibile")
    for kind in LATER_TYPES:
        same = [
            d
            for d in docs
            if d.bank == trigger.bank
            and d.doc_type == kind
            and d.usable
            and d.doc_url != trigger.doc_url
        ]
        if same:
            b.add_doc(same[-1], OTHER_CHARS, f"ultimo documento: {kind}")
    if not check.blocking:
        check.ok_currencies.append(ccy)
    else:
        check.failed[ccy] = list(check.blocking)
    return Context(
        "event", as_of, b.sources, check, tuple(check.ok_currencies), b.docs, b.excerpts, trigger
    )


def pending_triggers_v2(
    root: Path, as_of: datetime, done: set[str], window: timedelta, series_start: datetime
) -> list[Doc]:
    """Decisions published in the last ``window`` and after the series started.

    A decision published before the v2 series began is never judged as an event:
    it would be a judgement made after the fact (the v1 runs of 18/11 did this).
    """

    out = []
    for doc in available_documents(root, as_of):
        if doc.doc_type != "decision" or doc.doc_url in done:
            continue
        if doc.published_at < series_start or doc.published_at < as_of - window:
            continue
        out.append(doc)
    return out


__all__ = [
    "CONTEXT_VERSION",
    "Check",
    "Context",
    "Doc",
    "available_documents",
    "calendar_history",
    "daily_context",
    "event_context",
    "excerpt",
    "pending_triggers_v2",
]
