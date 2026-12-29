"""``fxnext hb ...``: H-B acceptance tests, and (only after activation) the collection.

fxnext hb fixtures     --out data/ai                      # 9 synthetic fixtures
fxnext hb fetch-extra  --news <work copy> --year 2026     # earlier docs, copy only
fxnext hb pairs        --news <archive>                   # the 12 pairs (no call)
fxnext hb repeat       --news <archive> --out data/ai     # 12 pairs x 3 runs
fxnext hb report       --out data/ai                      # acceptance summary
fxnext hb activate     --out data/ai                      # start of official collection
fxnext hb run          --news data/news --out data/ai     # events (needs activation)
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fxnext.ai.hb import EXPERIMENT_ID


def add_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = sub.add_parser("hb", help=f"H-B ({EXPERIMENT_ID}): central bank communication, AI")
    hb = p.add_subparsers(dest="hb_cmd", required=True)
    for name in ("fixtures", "fetch-extra", "pairs", "repeat", "report", "activate", "run"):
        q = hb.add_parser(name)
        q.add_argument("--news", type=Path, default=Path("data/news"))
        q.add_argument("--out", type=Path, default=Path("data/ai"))
        q.add_argument("--cap-usd", type=float, default=10.0)
        if name == "repeat":
            q.add_argument("--runs", type=int, default=3)
        if name == "fixtures":
            q.add_argument("--only", nargs="*", default=None, help="fixture ids (default: all)")
        if name == "fetch-extra":
            q.add_argument("--year", type=int, default=datetime.now(tz=UTC).year)
            q.add_argument("--since", default="2025-12-01")


def _now() -> datetime:
    return datetime.now(tz=UTC)


def _judge() -> Any:
    from fxnext.ai.judge import AnthropicJudge

    return AnthropicJudge()


def _runs(out: Path, purpose: str) -> list[dict[str, Any]]:
    """Runs of this id with this prompt only: results of another id or of another
    prompt never count for the acceptance test (001 never counts for 002)."""

    from fxnext.ai.hb.measure import folder
    from fxnext.ai.hb.prompt import PROMPT_SHA
    from fxnext.ai.store import AiStore

    return [
        r
        for r in AiStore(folder(out)).records()
        if r.get("purpose") == purpose
        and r.get("experiment") == EXPERIMENT_ID
        and r.get("prompt_sha") == PROMPT_SHA
    ]


def _same_fixture(out: Path, rec: dict[str, Any], fx: Any) -> bool:
    """Was this run made with the current text of the fixture? (archived message)"""

    from fxnext.ai.hb.collaudo import fixture_pair
    from fxnext.ai.hb.measure import user_message

    try:
        saved = json.loads((out / str(rec["input_file"])).read_text(encoding="utf-8"))
    except (KeyError, OSError, ValueError):
        return False
    return bool(saved.get("user_message") == user_message(fixture_pair(fx)))


def report(out: Path) -> dict[str, Any]:
    """Acceptance summary from the archive (section 10, points 2, 3 and 5)."""

    from fxnext.ai.hb.collaudo import FIXTURES, fixture_ok, quote_summary, repeatability
    from fxnext.ai.hb.prompt import PROMPT_SHA

    fx_by_id = {f.fixture_id: f for f in FIXTURES}
    fixtures: list[dict[str, Any]] = []
    superseded: list[dict[str, Any]] = []
    fx_runs = []
    for r in _runs(out, "fixture"):
        fx = fx_by_id.get(str(r.get("pair_id")))
        if fx is None or not _same_fixture(out, r, fx):
            # a run of an earlier version of the fixture: kept, listed, never counted
            superseded.append({"fixture": r.get("pair_id"), "run_id": r.get("run_id")})
            continue
        fx_runs.append(r)
    # every run with the current text counts: a fixture passes only if all of them
    # give the expected result (rerunning until it passes is not possible)
    by_fixture: dict[str, list[dict[str, Any]]] = {}
    for r in fx_runs:
        by_fixture.setdefault(str(r.get("pair_id")), []).append(r)
    for fid, runs in by_fixture.items():
        fx = fx_by_id[fid]
        rows = []
        for r in runs:
            comps = r.get("components") or {}
            rows.append(
                {
                    "run_id": r.get("run_id"),
                    "status": r.get("status"),
                    "checks": {
                        name: {
                            "expected": exp,
                            "value": comps.get(name, {}).get("value"),
                            "direction": comps.get(name, {}).get("direction"),
                            "status": comps.get(name, {}).get("status"),
                        }
                        for name, exp in fx.checks
                    },
                    "ok": r.get("status") == "ok" and fixture_ok(fx, comps),
                }
            )
        fixtures.append(
            {"fixture": fid, "runs": rows, "ok": bool(rows) and all(x["ok"] for x in rows)}
        )
    reps = _runs(out, "repeat")
    values: dict[str, list[int | None]] = {}
    schema_ok = 0
    comp_status: dict[str, int] = {}
    for r in reps:
        comp = (r.get("components") or {}).get("forward_guidance_change", {})
        val = comp.get("value") if comp.get("status") == "valid" else None
        values.setdefault(str(r.get("pair_id")), []).append(val)
        schema_ok += r.get("status") == "ok"
        for c in (r.get("components") or {}).values():
            comp_status[c.get("status", "?")] = comp_status.get(c.get("status", "?"), 0) + 1
    rep = repeatability(values)
    quotes = quote_summary(fx_runs + reps)
    cost_fx = sum(float(r.get("cost_usd") or 0) for r in _runs(out, "fixture"))  # all paid
    cost_rep = sum(float(r.get("cost_usd") or 0) for r in reps)
    ok_fx = sum(f["ok"] for f in fixtures)
    criteria = {
        "fixtures": ok_fx == len(FIXTURES) and len(fixtures) == len(FIXTURES),
        "repeatability": bool(rep["passed"]),
        "schema": bool(reps) and schema_ok == len(reps),
        "quotes": bool(quotes["passed"]),
        "cost_repeat_below_5": cost_rep < 5.0,
    }
    return {
        "experiment": EXPERIMENT_ID,
        "prompt_sha": PROMPT_SHA,
        "fixtures": fixtures,
        "fixtures_ok": f"{ok_fx}/{len(FIXTURES)}",
        "fixtures_superseded": superseded,
        "repeat": rep,
        "repeat_runs": len(reps),
        "schema_valid": f"{schema_ok}/{len(reps)}",
        "quotes": quotes,
        "component_status": comp_status,
        "cost_usd": {
            "fixtures": round(cost_fx, 4),
            "repeat": round(cost_rep, 4),
            "total": round(cost_fx + cost_rep, 4),
        },
        "criteria": criteria,
        "technical_test_passed": all(criteria.values()),
    }


def main(args: argparse.Namespace) -> int:
    from fxnext.ai.hb.measure import folder, measure

    if args.hb_cmd == "pairs":
        from fxnext.ai.hb.collaudo import select_pairs

        pairs, short = select_pairs(args.news, _now())
        for p in pairs:
            print(f"{p.pair_id}  ({len(p.current)} + {len(p.previous)} caratteri)")
        for s in short:
            print(f"quota non coperta: {s}", file=sys.stderr)
        return 0 if len(pairs) >= 12 else 1
    if args.hb_cmd == "fetch-extra":
        from fxnext.ai.hb.collaudo import fetch_extra
        from fxnext.news.archive import http_get

        since = datetime.fromisoformat(args.since).replace(tzinfo=UTC)
        print(fetch_extra(args.news, http_get, _now, args.year, since))
        return 0
    if args.hb_cmd == "report":
        print(json.dumps(report(args.out), ensure_ascii=False, indent=1))
        return 0
    if args.hb_cmd == "activate":
        path = folder(args.out) / "series.json"
        if path.exists():
            print(f"{EXPERIMENT_ID} già attivato", file=sys.stderr)
            return 1
        if not report(args.out)["technical_test_passed"]:
            print(f"{EXPERIMENT_ID}: collaudo tecnico non superato, niente avvio", file=sys.stderr)
            return 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"experiment": EXPERIMENT_ID, "started_at": _now().isoformat()}) + "\n",
            encoding="utf-8",
        )
        print(f"{EXPERIMENT_ID} attivato")
        return 0
    judge = _judge()
    if args.hb_cmd == "fixtures":
        from fxnext.ai.hb.collaudo import FIXTURES, fixture_pair

        only = set(getattr(args, "only", None) or [])
        unknown = only - {f.fixture_id for f in FIXTURES}
        if unknown:
            print("fixture sconosciute: " + ", ".join(sorted(unknown)), file=sys.stderr)
            return 2
        for fx in FIXTURES:
            if only and fx.fixture_id not in only:
                continue
            rec = measure(fixture_pair(fx), args.out, judge, _now, "fixture", args.cap_usd)
            print(
                f"{fx.fixture_id}: {rec['status']} "
                + " ".join(
                    f"{name}={(rec.get('components') or {}).get(name, {}).get('value')}"
                    f"/{(rec.get('components') or {}).get(name, {}).get('status')}"
                    for name, _ in fx.checks
                )
            )
        return 0
    if args.hb_cmd == "repeat":
        from fxnext.ai.hb.collaudo import select_pairs

        pairs, short = select_pairs(args.news, _now())
        if short:
            print("quota non coperta: " + "; ".join(short), file=sys.stderr)
        for run in range(args.runs):
            for p in pairs:
                rec = measure(p, args.out, judge, _now, "repeat", args.cap_usd, {"repeat": run})
                fg = (rec.get("components") or {}).get("forward_guidance_change", {})
                print(
                    f"run {run + 1} {p.pair_id}: {rec['status']} FG={fg.get('value')} "
                    f"{fg.get('status')} {rec.get('cost_usd')} $"
                )
        return 0
    if args.hb_cmd == "run":
        from fxnext.ai.hb.collect import run_events

        try:
            done = run_events(args.news, args.out, judge, _now, args.cap_usd)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        for rec in done:
            print(f"{rec.get('event_id')}: {rec.get('status')}")
        return 0
    return 2


__all__ = ["add_parser", "main", "report"]
