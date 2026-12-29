"""Events of hb-cbcomm-002 (pre-registration, section 2), built from ``cb-text-v2``.

An event is one scheduled communication: ``<bank>-<kind>-<YYYY-MM-DD>``, kind
``decision`` or ``minutes``, date of publication in the bank's time zone. The
documents of one release form one event; its comparison is the previous event of the
same bank and kind. Discovery and text quality come from the shadow AI v2 archive
(:func:`fxnext.ai.context_v2.available_documents`); nothing else is shared with M7.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fxnext.ai.context_v2 import Doc, available_documents

BANK_TZ = {
    "fed": ZoneInfo("America/New_York"),
    "ecb": ZoneInfo("Europe/Berlin"),
    "boe": ZoneInfo("Europe/London"),
    "boj": ZoneInfo("Asia/Tokyo"),
}
CURRENCY = {"fed": "USD", "ecb": "EUR", "boe": "GBP", "boj": "JPY"}
# documents that start an event, and documents that join it when in the same release
PRIMARY = {
    ("fed", "decision"): "decision",
    ("fed", "minutes"): "minutes",
    ("ecb", "decision"): "decision",
    ("ecb", "minutes"): "minutes",
    ("boe", "decision"): "decision",
    ("boj", "decision"): "decision",
    ("boj", "minutes"): "minutes",  # Summary of Opinions
}
JOINS = {("ecb", "decision"): "press_conference", ("boj", "decision"): "outlook"}
ECB_STATEMENT_WAIT = timedelta(minutes=90)
SAME_RELEASE = timedelta(hours=2)


@dataclass(frozen=True)
class Event:
    event_id: str
    bank: str
    currency: str
    kind: str  # decision | minutes
    published_at: datetime
    published_precision: str  # second | day
    docs: tuple[Doc, ...]  # primary first
    notes: tuple[str, ...] = ()

    @property
    def text(self) -> str:
        parts = []
        for d in self.docs:
            parts.append(f"[{d.doc_type}: {d.title}]\n{d.text}")
        return "\n\n".join(parts)

    @property
    def received_at(self) -> datetime:
        return max(d.received_at for d in self.docs)


def _local_date(doc: Doc) -> str:
    if doc.published_precision == "day":
        return f"{doc.published_at:%Y-%m-%d}"  # the bank's own date, no time known
    return f"{doc.published_at.astimezone(BANK_TZ[doc.bank]):%Y-%m-%d}"


def _same_day(a: Doc, b: Doc) -> bool:
    return _local_date(a) == _local_date(b)


def build_events(root: Path, as_of: datetime) -> list[Event]:
    """All events whose documents are available at ``as_of``, oldest first."""

    docs = [d for d in available_documents(root, as_of) if d.usable]
    out: dict[str, Event] = {}
    for d in docs:
        kind = PRIMARY.get((d.bank, d.doc_type))
        if kind is None:
            continue
        eid = f"{d.bank}-{kind}-{_local_date(d)}"
        if eid in out:
            continue
        joined: list[Doc] = [d]
        notes: list[str] = []
        join_type = JOINS.get((d.bank, d.doc_type))
        if join_type:
            mates = [
                m
                for m in docs
                if m.bank == d.bank
                and m.doc_type == join_type
                and _same_day(m, d)
                and (
                    m.published_precision == "day"
                    or d.published_precision == "day"
                    or abs(m.published_at - d.published_at) <= SAME_RELEASE
                )
            ]
            if mates:
                joined.append(mates[-1])
            elif d.bank == "ecb":
                notes.append("statement BCE non disponibile")
        out[eid] = Event(
            eid,
            d.bank,
            d.currency,
            kind,
            d.published_at,
            d.published_precision,
            tuple(joined),
            tuple(notes),
        )
    return sorted(out.values(), key=lambda e: (e.published_at, e.event_id))


def previous_event(events: list[Event], ev: Event) -> Event | None:
    """Previous event of the same bank and kind (comparison), or None (not applicable)."""

    earlier = [
        e
        for e in events
        if e.bank == ev.bank
        and e.kind == ev.kind
        and e.published_at < ev.published_at
        and e.event_id != ev.event_id
    ]
    return earlier[-1] if earlier else None


def ready(ev: Event, now: datetime) -> bool:
    """An ECB decision waits up to 90 minutes for its monetary policy statement."""

    if ev.bank == "ecb" and ev.kind == "decision" and len(ev.docs) == 1:
        return now - ev.published_at >= ECB_STATEMENT_WAIT
    return True


__all__ = ["Event", "build_events", "previous_event", "ready"]
