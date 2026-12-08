"""Official collection of hb-cbcomm-001 (only after ``fxnext hb activate``).

One measurement per event published after the start, once its documents are ready;
the comparison is the previous event of the same bank and kind. Returns and the
evaluation are computed later (``evaluate.py``), never here.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fxnext.ai.hb.benchmarks import rate_expectation
from fxnext.ai.hb.collaudo import to_pair
from fxnext.ai.hb.events import build_events, previous_event, ready
from fxnext.ai.hb.measure import CAP_USD, folder, measure
from fxnext.ai.judge import Judge
from fxnext.ai.store import AiStore

MAX_DELAY = timedelta(hours=6)


def started_at(out: Path) -> datetime | None:
    try:
        info = json.loads((folder(out) / "series.json").read_text(encoding="utf-8"))
        return datetime.fromisoformat(str(info["started_at"]))
    except (OSError, ValueError, KeyError):
        return None


def run_events(
    news: Path, out: Path, judge: Judge, now: Callable[[], datetime], cap_usd: float = CAP_USD
) -> list[dict[str, Any]]:
    start = started_at(out)
    if start is None:
        raise RuntimeError("hb-cbcomm-001 non attivato: raccolta ufficiale non avviata")
    at = now()
    done = {
        str(r.get("event_id"))
        for r in AiStore(folder(out)).records()
        if r.get("purpose") == "event"
    }
    events = build_events(news, at)
    results = []
    for ev in events:
        if ev.published_at < start or ev.event_id in done or not ready(ev, at):
            continue
        prev = previous_event(events, ev)
        extra: dict[str, Any] = {
            "event_id": ev.event_id,
            "event_notes": list(ev.notes),
            "published_precision": ev.published_precision,
        }
        if prev is None:
            extra["not_applicable"] = "manca la comunicazione precedente"
            rec = {"purpose": "event", **extra, "status": "not_applicable"}
            AiStore(folder(out)).append(rec, at)
            results.append(rec)
            continue
        expectations = ""
        if ev.kind == "decision":
            exp = rate_expectation(news, ev.currency, ev.published_at)
            extra["rate_forecast"] = exp.forecast
            extra["rate_forecast_received_at"] = exp.forecast_received_at
            if exp.forecast is not None:
                expectations = f"Calendar forecast for the policy rate: {exp.forecast}%"
        rec = measure(to_pair(ev, prev, expectations), out, judge, now, "event", cap_usd, extra)
        results.append(rec)  # delay = available_at - published_at, checked at evaluation
    return results


__all__ = ["run_events", "started_at"]
