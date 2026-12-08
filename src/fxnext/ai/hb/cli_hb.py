"""``fxnext hb ...``: H-B acceptance tests, and (only after activation) the collection.

fxnext hb fixtures     --out data/ai                      # 6 synthetic fixtures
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
    p = sub.add_parser("hb", help="H-B (hb-cbcomm-001): central bank communication, AI")
    hb = p.add_subparsers(dest="hb_cmd", required=True)
    for name in ("fixtures", "fetch-extra", "pairs", "repeat", "report", "activate", "run"):
        q = hb.add_parser(name)
        q.add_argument("--news", type=Path, default=Path("data/news"))
        q.add_argument("--out", type=Path, default=Path("data/ai"))
        q.add_argument("--cap-usd", type=float, default=10.0)
        if name == "repeat":
            q.add_argument("--runs", type=int, default=3)
        if name == "fetch-extra":
            q.add_argument("--year", type=int, default=datetime.now(tz=UTC).year)
            q.add_argument("--since", default="2025-12-01")


def _now() -> datetime:
    return datetime.now(tz=UTC)


def _judge() -> Any:
    from fxnext.ai.judge import AnthropicJudge

    return AnthropicJudge()


def _runs(out: Path, purpose: str) -> list[dict[str, Any]]:
    from fxnext.ai.hb.measure import folder
    from fxnext.ai.store import AiStore

    return [r for r in AiStore(folder(out)).records() if r.get("purpose") == purpose]


def report(out: Path) -> dict[str, Any]:
    """Acceptance summary from the archive (section 10, points 2, 3 and 5)."""

    from fxnext.ai.hb.collaudo import FIXTURES, fixture_ok, repeatability

    fx_by_id = {f.fixture_id: f for f in FIXTURES}
    fixtures = []
    for r in _runs(out, "fixture"):
        fx = fx_by_id.get(str(r.get("pair_id")))
        comp = (r.get("components") or {}).get("forward_guidance_change", {})
        fixtures.append(
            {
                "fixture": r.get("pair_id"),
                "status": r.get("status"),
                "fg": comp.get("value"),
                "fg_status": comp.get("status"),
                "ok": bool(fx and r.get("status") == "ok" and fixture_ok(fx, comp)),
            }
        )
    reps = _runs(out, "repeat")
    values: dict[str, list[int | None]] = {}
    quotes_checked = quotes_found = schema_ok = 0
    comp_status: dict[str, int] = {}
    for r in reps:
        comp = (r.get("components") or {}).get("forward_guidance_change", {})
        val = comp.get("value") if comp.get("status") == "valid" else None
        values.setdefault(str(r.get("pair_id")), []).append(val)
        schema_ok += r.get("status") == "ok"
        for c in (r.get("components") or {}).values():
            quotes_checked += int(c.get("quotes_checked") or 0)
            quotes_found += int(c.get("quotes_found") or 0)
            comp_status[c.get("status", "?")] = comp_status.get(c.get("status", "?"), 0) + 1
    all_runs = _runs(out, "fixture") + reps
    return {
        "fixtures": fixtures,
        "fixtures_ok": sum(f["ok"] for f in fixtures),
        "repeat": repeatability(values),
        "repeat_runs": len(reps),
        "schema_valid": f"{schema_ok}/{len(reps)}",
        "quotes": f"{quotes_found}/{quotes_checked}",
        "component_status": comp_status,
        "cost_usd": round(sum(float(r.get("cost_usd") or 0) for r in all_runs), 4),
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
            print("hb-cbcomm-001 già attivato", file=sys.stderr)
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

        for fx in FIXTURES:
            rec = measure(fixture_pair(fx), args.out, judge, _now, "fixture", args.cap_usd)
            print(
                f"{fx.fixture_id}: {rec['status']} "
                f"{(rec.get('components') or {}).get('forward_guidance_change', {})}"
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
