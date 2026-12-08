"""One H-B measurement: build the message, call the model, check, archive.

Archive ``<out>/<EXPERIMENT_ID>/`` (``hb-cbcomm-002``):
- ``runs/<YYYY>/<YYYY-MM-DD>.jsonl``: one line per call (purpose ``event``, ``fixture``
  or ``repeat``), never rewritten: components with their status, document hashes,
  model, prompt and schema hashes, the five times, tokens and cost;
- ``inputs/<run_id>.json``: the full message sent and the model's raw output.

Component status: ``valid``, ``abstained`` (null with a reason), ``invalid`` (quotes
not found in the texts, or rules broken). Only ``valid`` values are measurements;
``abstained`` and ``invalid`` are *missing* for the analysis, never zero.

Quotes (002): every quote returned is checked, in every component, abstentions
included (check coverage 100%). A component with a quote not found is never valid.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fxnext.ai.hb import EXPERIMENT_ID
from fxnext.ai.hb.prompt import (
    CHANGE_COMPONENTS,
    COMPONENTS,
    PROMPT_SHA,
    RANGES,
    SYSTEM_PROMPT,
    answer_schema,
    schema_sha,
)
from fxnext.ai.judge import Judge, JudgeError, RawAnswer, cost_usd, worst_case_usd
from fxnext.ai.store import AiStore

CAP_USD = 10.0  # shared with the shadow AI (v1 + v2): one monthly cap


def folder(out: Path) -> Path:
    return out / EXPERIMENT_ID


def hb_roots(out: Path) -> list[Path]:
    """Archives of every H-B id (001 tested, 002, ...): all count for the cap."""

    return sorted(p for p in out.glob("hb-cbcomm-*") if p.is_dir()) if out.is_dir() else []


def month_spend_shared(out: Path, now: datetime) -> float:
    """This month's spending of the shadow AI (v1, v2) and of every H-B id together."""

    roots = [out, out / "ai-ombra-v2", *hb_roots(out)]
    return sum(AiStore(root).month_spend_usd(now) for root in roots)


@dataclass(frozen=True)
class Pair:
    """What one call compares: CURRENT and PREVIOUS texts and the expectations given."""

    pair_id: str
    bank: str
    kind: str
    current: str
    previous: str
    expectations: str  # plain text, "" when none
    current_sha: tuple[str, ...] = ()
    previous_sha: tuple[str, ...] = ()
    published_at: str | None = None
    received_at: str | None = None


def user_message(pair: Pair) -> str:
    head = [f"Central bank: {pair.bank.upper()}", f"Kind: {pair.kind}"]
    exp = pair.expectations.strip() or "(none given)"
    return (
        "\n".join(head)
        + f"\n\n## Market expectations before publication\n{exp}"
        + f"\n\n## PREVIOUS communication\n{pair.previous}"
        + f"\n\n## CURRENT communication\n{pair.current}"
    )


def _norm(s: str) -> str:
    return " ".join(s.split())


def check_components(answer: dict[str, Any], pair: Pair) -> dict[str, dict[str, Any]]:
    """Status of each component; quotes must be exact (whitespace-normalised) substrings."""

    cur, prev = _norm(pair.current), _norm(pair.previous)
    out: dict[str, dict[str, Any]] = {}
    for name in COMPONENTS:
        c = answer.get(name) or {}
        value = c.get("value")
        row: dict[str, Any] = {
            "value": value,
            "direction": c.get("direction"),
            "reason_if_null": c.get("reason_if_null"),
            "quotes_current": list(c.get("quotes_current") or []),
            "quotes_previous": list(c.get("quotes_previous") or []),
            "problems": [],
        }
        probs: list[str] = row["problems"]
        qc, qp = row["quotes_current"], row["quotes_previous"]
        # every quote is checked, abstentions included: coverage 100%
        missing_c = [q for q in qc if not _norm(str(q)) or _norm(str(q)) not in cur]
        missing_p = [q for q in qp if not _norm(str(q)) or _norm(str(q)) not in prev]
        row["quotes_returned"] = len(qc) + len(qp)
        row["quotes_checked"] = len(qc) + len(qp)
        row["quotes_found"] = len(qc) + len(qp) - len(missing_c) - len(missing_p)
        row["quotes_invalidate"] = bool(missing_c or missing_p)
        if missing_c:
            probs.append(f"citazioni non trovate nel testo corrente: {len(missing_c)}")
        if missing_p:
            probs.append(f"citazioni non trovate nel testo precedente: {len(missing_p)}")
        if value is None:
            if not (c.get("reason_if_null") or "").strip():
                probs.append("astensione senza motivo")
            row["status"] = "invalid" if probs else "abstained"
            out[name] = row
            continue
        lo, hi = RANGES[name]
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            probs.append("valore fuori scala")
        if not 1 <= len(qc) <= 3:
            probs.append("servono da 1 a 3 citazioni del testo corrente")
        if name in CHANGE_COMPONENTS and not 1 <= len(qp) <= 3:
            probs.append("servono da 1 a 3 citazioni del testo precedente")
        if name == "dissent":
            direction = c.get("direction")
            if direction is None:
                probs.append("dissenso senza direzione")
            elif value == 0 and direction != 0:
                probs.append("dissenso 0 con direzione diversa da 0")
        row["status"] = "invalid" if probs else "valid"
        out[name] = row
    return out


def _write_input(out: Path, run_id: str, at: datetime, payload: dict[str, Any]) -> str:
    path = folder(out) / "inputs" / f"{at:%Y}" / f"{run_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(path)
    return str(path.relative_to(out))


def measure(
    pair: Pair,
    out: Path,
    judge: Judge,
    now: Callable[[], datetime],
    purpose: str,
    cap_usd: float = CAP_USD,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One call, archived whatever happens. Returns the run record."""

    store = AiStore(folder(out))
    started = now()
    run_id = uuid.uuid4().hex
    user = user_message(pair)
    rec: dict[str, Any] = {
        "run_id": run_id,
        "experiment": EXPERIMENT_ID,
        "purpose": purpose,
        "pair_id": pair.pair_id,
        "bank": pair.bank,
        "kind": pair.kind,
        "model": judge.model,
        "prompt_sha": PROMPT_SHA,
        "schema_sha": schema_sha(),
        "current_sha256": list(pair.current_sha),
        "previous_sha256": list(pair.previous_sha),
        "published_at": pair.published_at,
        "received_at": pair.received_at,
        "processing_started_at": started.astimezone(UTC).isoformat(),
        **(extra or {}),
    }
    raw: RawAnswer | None = None

    def finish(status: str, message: str = "") -> dict[str, Any]:
        rec["status"] = status
        if message:
            rec["error"] = message
        rec["cost_usd"] = 0.0
        if raw is not None:
            rec["input_tokens"], rec["output_tokens"] = raw.input_tokens, raw.output_tokens
            rec["served_model"] = raw.model
            rec["cost_usd"] = round(cost_usd(judge.model, raw.input_tokens, raw.output_tokens), 6)
        rec["input_file"] = _write_input(
            out,
            run_id,
            started,
            {
                "run_id": run_id,
                "system_prompt_sha": PROMPT_SHA,
                "user_message": user,
                "raw_output": raw.text if raw else None,
            },
        )
        rec["written_at"] = rec.get("available_at") or now().astimezone(UTC).isoformat()
        store.append(rec, started)
        return rec

    worst = worst_case_usd(judge.model, SYSTEM_PROMPT, user)
    spent = month_spend_shared(out, started)
    if spent + worst > cap_usd:
        return finish("skipped", f"tetto condiviso: spesi {spent:.2f} $, fino a {worst:.2f} $")
    try:
        raw = judge.ask(SYSTEM_PROMPT, user, answer_schema())
    except JudgeError as exc:
        raw = exc.answer
        rec["response_at"] = now().astimezone(UTC).isoformat()
        return finish("failed", str(exc))
    rec["response_at"] = now().astimezone(UTC).isoformat()
    try:
        answer = json.loads(raw.text)
        if not isinstance(answer, dict) or set(answer) != set(COMPONENTS):
            raise ValueError("componenti attese " + ", ".join(COMPONENTS))
    except ValueError as exc:
        return finish("failed", f"risposta fuori schema: {exc}"[:400])
    rec["components"] = check_components(answer, pair)
    rec["available_at"] = now().astimezone(UTC).isoformat()
    return finish("ok")


__all__ = [
    "CAP_USD",
    "Pair",
    "check_components",
    "folder",
    "hb_roots",
    "measure",
    "month_spend_shared",
    "user_message",
]
