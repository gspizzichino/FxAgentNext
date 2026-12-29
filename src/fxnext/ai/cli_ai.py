"""``fxnext ai ...``: the shadow AI from the command line (scheduled on the PC)."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

from fxnext.ai.store import AiStore


def add_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = sub.add_parser("ai", help="shadow AI: dated judgements, never used by the engine")
    ai = p.add_subparsers(dest="ai_cmd", required=True)
    for name, text in (
        ("daily", "morning judgement on EUR, GBP, JPY, USD (Monday to Friday, once a day)"),
        ("events", "one judgement after each new central bank decision in the archive"),
        ("preview", "print what the model would read, without calling it"),
        ("status", "last runs and this month's spending"),
        ("activate-v2", "start the ai-ombra-v2 series (once; events before now are never judged)"),
    ):
        q = ai.add_parser(name, help=text)
        q.add_argument("--news", type=Path, default=Path("data/news"))
        q.add_argument("--out", type=Path, default=Path("data/ai"))
        if name != "activate-v2":
            q.add_argument(
                "--series",
                choices=["v1", "v2"],
                default="v1",
                help="v1: archived series (context v1); v2: ai-ombra-v2 (checked context)",
            )
        if name == "preview":
            q.add_argument("--as-of", help="UTC time, ISO 8601 (default: now); v2 only")
            q.add_argument("--kind", choices=["daily", "event"], default="daily")
            q.add_argument(
                "--json", type=Path, help="v2: also write the context snapshot to this file"
            )
        if name in ("daily", "events"):
            q.add_argument("--cap-usd", type=float, default=10.0, help="monthly spending cap")
            q.add_argument("--no-telegram", action="store_true")
        if name == "daily":
            q.add_argument("--force", action="store_true", help="run even if done today")
    q = ai.add_parser(
        "check",
        help="periodic control of collection, H-B events, spending and integrity (no model call)",
    )
    q.add_argument("--news", type=Path, default=Path("data/news"))
    q.add_argument("--out", type=Path, default=Path("data/ai"))
    q.add_argument("--days", type=int, default=7, help="window for continuity and runs")
    q.add_argument("--repo", type=Path, help="repository folder, to hash the frozen H-B document")
    q.add_argument(
        "--telegram", action="store_true", help="send the anomalies, if any, on Telegram"
    )


def _notifier(enabled: bool):  # type: ignore[no-untyped-def]
    if not enabled:
        return None
    from fxnext.ops.telegram import TelegramConfig, TelegramError, send_message

    cfg = TelegramConfig.from_env()
    if cfg is None:
        return None

    def notify(text: str) -> None:
        try:
            send_message(cfg, text)
        except TelegramError as exc:
            print(f"Telegram: {exc}", file=sys.stderr)

    return notify


def main(args: argparse.Namespace) -> int:
    store = AiStore(args.out)

    def now() -> datetime:
        return datetime.now(tz=UTC)

    if args.ai_cmd == "activate-v2":
        from fxnext.ai.judge import MODEL
        from fxnext.ai.run_v2 import activate

        try:
            info = activate(args.out, MODEL, now())
        except FileExistsError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"Serie {info['series']} attivata il {info['started_at']}")
        return 0
    if args.ai_cmd == "check":
        from fxnext.ai.controllo import check, write

        report = check(args.news, args.out, now(), args.days, args.repo)
        path = write(report, args.out)
        an = report["anomalies"]
        print(f"Controllo scritto in {path}: {len(an)} anomalie")
        for a in an:
            print(f"- {a}")
        notify = _notifier(args.telegram)
        if notify is not None and an:
            notify("FxAgent Next, controllo raccolta:\n" + "\n".join(f"- {a}" for a in an[:15]))
        return 0
    if getattr(args, "series", "v1") == "v2":
        return _main_v2(args, now)
    if args.ai_cmd == "status":
        for r in list(store.records())[-10:]:
            line = f"{r.get('as_of', '')[:16]} {r.get('kind'):6} {r.get('status'):8}"
            line += f" {float(r.get('cost_usd') or 0):.3f} $"
            if r.get("error"):
                line += f"  {r['error']}"
            print(line)
        print(f"Spesa del mese: {store.month_spend_usd(now()):.2f} $")
        return 0
    if args.ai_cmd == "preview":
        from fxnext.ai.context import collect_sources, user_message
        from fxnext.ai.judge import MODEL, worst_case_usd
        from fxnext.ai.prompt import PROMPT_SHA, SYSTEM_PROMPT
        from fxnext.ai.schema import CURRENCIES

        at = now()
        sources = collect_sources(args.news, at)
        user = user_message("daily", at, CURRENCIES, sources, store.last_views(PROMPT_SHA))
        print(user)
        print(
            f"\n--- {len(sources)} fonti, {len(user)} caratteri, "
            f"costo massimo {worst_case_usd(MODEL, SYSTEM_PROMPT, user):.3f} $",
            file=sys.stderr,
        )
        return 0

    from fxnext.ai.judge import AnthropicJudge, JudgeError
    from fxnext.ai.run import run_daily, run_events

    try:
        judge = AnthropicJudge()
    except JudgeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    notify = _notifier(not args.no_telegram)
    if args.ai_cmd == "daily":
        res = run_daily(args.news, store, judge, now, notify, args.cap_usd, args.force)
        if res is None:
            print("Niente da fare: fine settimana o giudizio di oggi già scritto.")
            return 0
        print(f"{res.status}: {res.message or 'giudizio scritto'}")
        return 0 if res.status == "ok" else 1
    results = run_events(args.news, store, judge, now, notify, args.cap_usd)
    for res in results:
        print(f"{res.record.get('trigger_title')}: {res.status} {res.message}")
    if not results:
        print("Nessuna nuova decisione di banca centrale.")
    return 0 if all(res.status == "ok" for res in results) else 1


def _main_v2(args: argparse.Namespace, now) -> int:  # type: ignore[no-untyped-def]
    from fxnext.ai.run_v2 import (
        NotActivated,
        month_spend_all,
        run_daily_v2,
        run_events_v2,
        series_info,
        series_root,
    )

    if args.ai_cmd == "status":
        info = series_info(args.out)
        print(f"Serie: {info['series']} dal {info['started_at']}" if info else "v2 non attivata")
        for r in list(AiStore(series_root(args.out)).records())[-10:]:
            line = f"{r.get('as_of', '')[:16]} {r.get('kind'):6} {r.get('status'):15}"
            line += (
                f" {float(r.get('cost_usd') or 0):.3f} $ {','.join(r.get('currencies_asked', []))}"
            )
            if r.get("error"):
                line += f"  {r['error']}"
            print(line)
        print(f"Spesa del mese condivisa (v1+v2+H-B): {month_spend_all(args.out, now()):.2f} $")
        return 0
    if args.ai_cmd == "preview":
        return _preview_v2(args, now)
    from fxnext.ai.judge import AnthropicJudge, JudgeError

    try:
        judge = AnthropicJudge()
    except JudgeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    notify = _notifier(not args.no_telegram)
    try:
        if args.ai_cmd == "daily":
            res = run_daily_v2(args.news, args.out, judge, now, notify, args.cap_usd, args.force)
            if res is None:
                print("Niente da fare: fine settimana o giudizio di oggi già scritto.")
                return 0
            print(f"{res.status}: {res.message or 'giudizio scritto'}")
            return 0 if res.status == "ok" else 1
        results = run_events_v2(args.news, args.out, judge, now, notify, args.cap_usd)
    except NotActivated as exc:
        print(str(exc), file=sys.stderr)
        return 1
    for res in results:
        print(f"{res.record.get('trigger_title')}: {res.status} {res.message}")
    if not results:
        print("Nessuna nuova decisione di banca centrale.")
    return 0 if all(res.status == "ok" for res in results) else 1


def _preview_v2(args: argparse.Namespace, now) -> int:  # type: ignore[no-untyped-def]
    """Print the v2 context (checks, documents, message); never calls the model."""

    import json

    from fxnext.ai.context import Trigger, user_message
    from fxnext.ai.context_v2 import (
        available_documents,
        daily_context,
        event_context,
    )
    from fxnext.ai.judge import MODEL, worst_case_usd
    from fxnext.ai.prompt import PROMPT_SHA, SYSTEM_PROMPT
    from fxnext.ai.run_v2 import series_root

    at = datetime.fromisoformat(args.as_of) if args.as_of else now()
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    trigger = None
    if args.kind == "event":
        decisions = [d for d in available_documents(args.news, at) if d.doc_type == "decision"]
        if not decisions:
            print("Nessuna decisione disponibile a quell'ora.", file=sys.stderr)
            return 1
        trigger = decisions[-1]
        ctx = event_context(args.news, at, trigger)
    else:
        ctx = daily_context(args.news, at)
    v1_trigger = (
        Trigger(trigger.currency, trigger.bank, trigger.title, trigger.received_at, trigger.sha256)
        if trigger
        else None
    )
    previous = AiStore(series_root(args.out)).last_views(PROMPT_SHA)
    user = user_message(args.kind, at, ctx.currencies, ctx.sources, previous, v1_trigger)
    print(user)
    print("\n--- controlli del contesto", file=sys.stderr)
    print(json.dumps(ctx.check.as_dict(), ensure_ascii=False, indent=1), file=sys.stderr)
    for d in ctx.documents:
        print(
            f"{d['source_id']} {d['role']}: {d['bank']} {d['doc_type']} pubblicato "
            f"{d['published_at'][:16]} ricevuto {d['received_at'][:16]} "
            f"{d['text_chars']} caratteri{' (estratto)' if d['excerpt'] else ''}",
            file=sys.stderr,
        )
    print(
        f"--- {len(ctx.sources)} fonti, {len(user)} caratteri, "
        f"costo massimo {worst_case_usd(MODEL, SYSTEM_PROMPT, user):.3f} $",
        file=sys.stderr,
    )
    if args.json:
        snap = {
            "as_of": at.isoformat(),
            "kind": args.kind,
            "currencies_asked": list(ctx.currencies),
            "checks": ctx.check.as_dict(),
            "documents": ctx.documents,
            "sources": [
                {
                    "id": s.id,
                    "label": s.label,
                    "received_at": s.received_at,
                    "sha256": s.sha256,
                    "text": s.text,
                }
                for s in ctx.sources
            ],
            "user_message": user,
        }
        args.json.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


__all__ = ["add_parser", "main"]
