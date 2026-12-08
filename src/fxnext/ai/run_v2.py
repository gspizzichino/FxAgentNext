"""ai-ombra-v2: same model, same frozen prompt, same M7 criteria, a checked context.

The series lives in ``<out>/ai-ombra-v2/``, next to v1 (``<out>/runs``), which is
never written again by this code:

- ``series.json``: identity of the series, written once by :func:`activate`
  (``fxnext ai activate-v2``). Nothing runs before it exists;
- ``runs/<YYYY>/<YYYY-MM-DD>.jsonl``: one line per run, as v1, plus
  ``series``, ``context_version``, the context checks and the timing fields
  ``as_of``, ``context_built_at``, ``request_sent_at``, ``response_at``, ``written_at``;
- ``context/<YYYY>/<YYYY-MM-DD>/<run_id>.json``: the exact system prompt hash,
  user message and sources sent to the model (or that would have been sent, when
  the checks stopped the run), with the documents chosen and why others were not.

Statuses: ``ok``, ``failed``, ``skipped`` (spending cap) and ``skipped_context``
(the checks found nothing usable; no call, no cost).
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from fxnext.ai.context import Trigger, user_message
from fxnext.ai.context_v2 import (
    CONTEXT_VERSION,
    Context,
    Doc,
    daily_context,
    event_context,
    pending_triggers_v2,
)
from fxnext.ai.judge import Judge, JudgeError, RawAnswer, cost_usd, worst_case_usd
from fxnext.ai.prompt import PROMPT_SHA, PROMPT_VERSION, SYSTEM_PROMPT
from fxnext.ai.run import CAP_USD, EVENT_WINDOW, LOCAL_TZ, Notify, RunResult, digest_text
from fxnext.ai.schema import ModelAnswer, answer_json_schema, check_answer
from fxnext.ai.store import AiStore

SERIES = "ai-ombra-v2"
FOLDER = "ai-ombra-v2"


class NotActivated(RuntimeError):
    pass


def series_root(out: Path) -> Path:
    return out / FOLDER


def series_info(out: Path) -> dict[str, Any] | None:
    try:
        info = json.loads((series_root(out) / "series.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) else None


def activate(out: Path, model: str, now: datetime) -> dict[str, Any]:
    """Write ``series.json`` once. Events published before ``started_at`` are never judged."""

    if series_info(out) is not None:
        raise FileExistsError("serie ai-ombra-v2 già attivata")
    info = {
        "series": SERIES,
        "context_version": CONTEXT_VERSION,
        "started_at": now.astimezone(UTC).isoformat(),
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha": PROMPT_SHA,
        "previous_series": {"name": "ai-ombra-v1", "folder": "runs", "status": "archiviata"},
    }
    root = series_root(out)
    root.mkdir(parents=True, exist_ok=True)
    (root / "series.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    return info


def month_spend_all(out: Path, now: datetime) -> float:
    """Spending of v1, v2 and every H-B id (hb-cbcomm-*) together: the monthly cap is one."""

    hb = sorted(p for p in out.glob("hb-cbcomm-*") if p.is_dir()) if out.is_dir() else []
    roots = (out, series_root(out), *hb)  # H-B files, not its code
    return sum(AiStore(root).month_spend_usd(now) for root in roots)


def _save_snapshot(out: Path, rec: dict[str, Any], ctx: Context, user: str) -> Path:
    day = ctx.as_of.astimezone(UTC)
    path = series_root(out) / "context" / f"{day:%Y}" / f"{day:%Y-%m-%d}" / f"{rec['run_id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    snap = {
        "run_id": rec["run_id"],
        "series": SERIES,
        "context_version": CONTEXT_VERSION,
        "kind": ctx.kind,
        "as_of": rec["as_of"],
        "model": rec["model"],
        "prompt_version": PROMPT_VERSION,
        "prompt_sha": PROMPT_SHA,
        "currencies_asked": list(ctx.currencies),
        "checks": ctx.check.as_dict(),
        "documents": ctx.documents,
        "sources": [
            {
                "id": s.id,
                "label": s.label,
                "received_at": s.received_at,
                "sha256": s.sha256,
                "excerpt": ctx.excerpts.get(s.id, False),
                "text": s.text,
            }
            for s in ctx.sources
        ],
        "user_message": user,
    }
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(snap, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(path)
    return path


def run_once_v2(
    kind: str,
    news_root: Path,
    out: Path,
    judge: Judge,
    now: Callable[[], datetime],
    trigger: Doc | None = None,
    cap_usd: float = CAP_USD,
) -> RunResult:
    info = series_info(out)
    if info is None:
        raise NotActivated("serie ai-ombra-v2 non attivata (fxnext ai activate-v2)")
    store = AiStore(series_root(out))
    as_of = now()
    ctx = event_context(news_root, as_of, trigger) if trigger else daily_context(news_root, as_of)
    rec: dict[str, Any] = {
        "run_id": uuid.uuid4().hex,
        "series": SERIES,
        "context_version": CONTEXT_VERSION,
        "kind": kind,
        "as_of": as_of.astimezone(UTC).isoformat(),
        "context_built_at": now().astimezone(UTC).isoformat(),
        "model": judge.model,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha": PROMPT_SHA,
        "currencies_asked": list(ctx.currencies),
        "context_checks": ctx.check.as_dict(),
        "sources": [
            {"id": s.id, "label": s.label, "received_at": s.received_at, "sha256": s.sha256}
            for s in ctx.sources
        ],
    }
    v1_trigger = None
    if trigger is not None:
        rec["trigger_doc_url"] = trigger.doc_url
        rec["trigger_sha256"] = trigger.sha256
        rec["trigger_title"] = trigger.title
        rec["trigger_published_at"] = trigger.published_at.isoformat()
        rec["trigger_received_at"] = trigger.received_at.isoformat()
        v1_trigger = Trigger(
            trigger.currency, trigger.bank, trigger.title, trigger.received_at, trigger.sha256
        )
    previous = store.last_views(PROMPT_SHA)
    user = user_message(kind, as_of, ctx.currencies, ctx.sources, previous, v1_trigger)  # type: ignore[arg-type]
    rec["context_file"] = str(_save_snapshot(out, rec, ctx, user).relative_to(out))

    def finish(status: str, message: str, answer: RawAnswer | None = None) -> RunResult:
        rec["status"] = status
        if status != "ok":
            rec["error"] = message
        rec["cost_usd"] = 0.0
        if answer is not None:
            rec["input_tokens"] = answer.input_tokens
            rec["output_tokens"] = answer.output_tokens
            rec["served_model"] = answer.model
            rec["cost_usd"] = round(
                cost_usd(judge.model, answer.input_tokens, answer.output_tokens), 6
            )
        rec["written_at"] = now().astimezone(UTC).isoformat()
        store.append(rec, as_of)
        return RunResult(status, rec, message)

    if ctx.check.blocking or not ctx.currencies:
        reasons = ctx.check.blocking or [
            f"{c}: {'; '.join(r)}" for c, r in sorted(ctx.check.failed.items())
        ]
        return finish("skipped_context", "contesto non utilizzabile: " + " | ".join(reasons))
    spent = month_spend_all(out, as_of)
    worst = worst_case_usd(judge.model, SYSTEM_PROMPT, user)
    if spent + worst > cap_usd:
        return finish(
            "skipped",
            f"tetto di spesa: spesi {spent:.2f} $ questo mese (v1+v2+H-B), la chiamata può costare "
            f"fino a {worst:.2f} $ (tetto {cap_usd:.2f} $)",
        )
    rec["request_sent_at"] = now().astimezone(UTC).isoformat()
    try:
        answer = judge.ask(SYSTEM_PROMPT, user, answer_json_schema())
    except JudgeError as exc:
        rec["response_at"] = now().astimezone(UTC).isoformat()
        return finish("failed", str(exc), exc.answer)
    rec["response_at"] = now().astimezone(UTC).isoformat()
    try:
        parsed = ModelAnswer.model_validate_json(answer.text)
        check_answer(parsed, kind, ctx.currencies, {s.id for s in ctx.sources})  # type: ignore[arg-type]
    except (ValidationError, ValueError) as exc:
        return finish("failed", f"risposta fuori schema: {exc}"[:600], answer)
    sha_of = {s.id: s.sha256 for s in ctx.sources}
    views = []
    for v in sorted(parsed.judgements, key=lambda x: x.currency):
        prev = previous.get(v.currency)
        row = v.model_dump()
        row["sources"] = list(v.sources)
        row["sources_sha256"] = [sha_of[i] for i in v.sources]
        row["tone_change"] = None if prev is None else v.tone - int(prev.get("tone", 0))
        views.append(row)
    rec["judgements"] = views
    return finish("ok", "", answer)


def run_daily_v2(
    news_root: Path,
    out: Path,
    judge: Judge,
    now: Callable[[], datetime],
    notify: Notify | None = None,
    cap_usd: float = CAP_USD,
    force: bool = False,
) -> RunResult | None:
    """Monday to Friday (Rome), once a day; a ``skipped_context`` day can be retried."""

    store = AiStore(series_root(out))
    local = now().astimezone(LOCAL_TZ)
    if not force and (local.weekday() >= 5 or store.has_daily(f"{now().astimezone(UTC):%Y-%m-%d}")):
        return None
    result = run_once_v2("daily", news_root, out, judge, now, cap_usd=cap_usd)
    if notify is not None:
        text = digest_text(result).replace("AI in ombra", "AI in ombra v2", 1)
        failed = result.record.get("context_checks", {}).get("failed", {})
        if result.status == "ok" and failed:
            text += "\n\nNon giudicate (contesto incompleto): " + ", ".join(sorted(failed))
        notify(text)
    return result


def run_events_v2(
    news_root: Path,
    out: Path,
    judge: Judge,
    now: Callable[[], datetime],
    notify: Notify | None = None,
    cap_usd: float = CAP_USD,
) -> list[RunResult]:
    """One event judgement per decision published after the series started."""

    info = series_info(out)
    if info is None:
        raise NotActivated("serie ai-ombra-v2 non attivata (fxnext ai activate-v2)")
    start = datetime.fromisoformat(str(info["started_at"]))
    store = AiStore(series_root(out))
    done = {
        str(r["trigger_doc_url"])
        for r in store.records()
        if r.get("kind") == "event" and r.get("trigger_doc_url")
    }
    results = []
    for doc in pending_triggers_v2(news_root, now(), done, EVENT_WINDOW, start):
        res = run_once_v2("event", news_root, out, judge, now, doc, cap_usd)
        results.append(res)
        if notify is not None and res.status != "ok":
            notify(f"AI in ombra v2: giudizio dopo {doc.bank.upper()} non scritto. {res.message}")
        elif notify is not None:
            for v in res.record.get("judgements", []):
                if abs(v.get("surprise") or 0) == 2:
                    notify(
                        f"AI in ombra v2: sorpresa {v['surprise']:+d} su {v['currency']} dopo "
                        f"{doc.bank.upper()} ({doc.title}). {v['rationale']}"
                    )
    return results


__all__ = [
    "FOLDER",
    "SERIES",
    "NotActivated",
    "activate",
    "month_spend_all",
    "run_daily_v2",
    "run_events_v2",
    "run_once_v2",
    "series_info",
    "series_root",
]
