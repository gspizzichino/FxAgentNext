"""``fxnext ai check``: periodic control of the collection, without any model call.

Reads the news archive, the shadow AI v2 archive and the hb-cbcomm-002 archive and
reports, for a window of days:

- continuity of the 30-minute collection and freshness of each source;
- H-B events expected from the calendar and acquired, missing documents, delays;
- runs ok / failed / skipped, abstentions and invalidated components, exclusions;
- events never reprocessed after a temporary error or the spending cap (the
  protocol keeps one attempt per event: they are reported, never retried here);
- actual spending against the shared monthly cap;
- integrity of the archives (hashes, inputs, frozen prompt, closed day files).

Nothing is written outside ``<out>/controlli``; no H-B predictive evaluation is
computed (no returns, no scores): only counts, times and hashes.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fxnext.ai.store import AiStore

FROZEN_PROMPT_SHA = "12a7b23b07cb612e747ad610bed9e62a6a46ad03e6137e427f84b2e8f5b0e63e"
FROZEN_PREREG_SHA = "8de8d83951b06a7cf8c6832f5c67c50e06dde5f37edc70d23179a977ab872c73"
CAP_USD = 10.0
CAP_EXCEPTIONS = {"2026-12": 11.6}  # Giacomo, 29/12/2026: one-off, December only
CALENDAR_TZ = ZoneInfo("America/New_York")
GAP_ALERT = timedelta(hours=1, minutes=30)
STALE = {  # a source unchanged for longer than this is reported
    "calendar": timedelta(hours=48),
    "sentiment": timedelta(hours=6),
    "cot": timedelta(days=10),
}
GRACE = timedelta(hours=12)  # a calendar event becomes "expected" this long after its time
# calendar titles of the H-B events (pre-registration, section 2)
CALENDAR_EVENTS = {
    ("USD", "Federal Funds Rate"): ("fed", "decision"),
    ("USD", "FOMC Statement"): ("fed", "decision"),
    ("USD", "FOMC Meeting Minutes"): ("fed", "minutes"),
    ("EUR", "Main Refinancing Rate"): ("ecb", "decision"),
    ("EUR", "Monetary Policy Statement"): ("ecb", "decision"),
    ("EUR", "ECB Monetary Policy Meeting Accounts"): ("ecb", "minutes"),
    ("GBP", "Official Bank Rate"): ("boe", "decision"),
    ("JPY", "BOJ Policy Rate"): ("boj", "decision"),
    ("JPY", "Monetary Policy Statement"): ("boj", "decision"),
    ("JPY", "BOJ Summary of Opinions"): ("boj", "minutes"),
}


def _time(value: Any) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def _lines(path: Path) -> Iterator[tuple[int, dict[str, Any] | None]]:
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            yield i, None
            continue
        yield i, rec if isinstance(rec, dict) else None


def _records(news: Path, source: str) -> Iterator[dict[str, Any]]:
    for path in sorted((news / source).glob("*/*.jsonl")):
        for _, rec in _lines(path):
            if rec is not None:
                yield rec


def _hours(delta: timedelta) -> float:
    return round(delta.total_seconds() / 3600, 1)


# ------------------------------------------------------------------ continuity
def continuity(news: Path, now: datetime, days: int) -> dict[str, Any]:
    since = now - timedelta(days=days)
    starts: list[datetime] = []
    errors: Counter[str] = Counter()
    log = news / "archive.log"
    current: datetime | None = None
    if log.exists():
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("== "):
                current = _time(line[3:].strip())
                if current is not None and current >= since:
                    starts.append(current)
            elif current is not None and current >= since and ": error" in line:
                errors[line.split(":", 1)[0].strip()] += 1
    gaps = [
        {"from": a.isoformat(), "to": b.isoformat(), "hours": _hours(b - a)}
        for a, b in zip(starts, starts[1:], strict=False)
        if b - a > GAP_ALERT
    ]
    if starts and now - starts[-1] > GAP_ALERT:
        gaps.append({"from": starts[-1].isoformat(), "to": None, "hours": _hours(now - starts[-1])})
    sources: dict[str, Any] = {}
    for d in sorted(p for p in news.iterdir() if p.is_dir() and not p.name.startswith("cb-raw")):
        last = None
        for path in sorted(d.glob("*/*.jsonl"))[-3:]:
            for _, rec in _lines(path):
                t = _time(rec.get("received_at")) if rec else None
                if t is not None and (last is None or t > last):
                    last = t
        stale = STALE.get(d.name)
        sources[d.name] = {
            "last_saved": last.isoformat() if last else None,
            "stale": bool(stale and (last is None or now - last > stale)),
        }
    expected = int(days * 48)
    return {
        "runs": len(starts),
        "runs_expected": expected,
        "gaps": gaps,
        "errors": dict(errors),
        "sources": sources,
    }


# ------------------------------------------------------------------ H-B events
def _calendar_expected(news: Path, start: datetime, now: datetime) -> dict[str, datetime]:
    from fxnext.ai.hb.events import BANK_TZ

    out: dict[str, datetime] = {}
    for rec in _records(news, "calendar"):
        body = rec.get("body")
        if not isinstance(body, list):
            continue
        for item in body:
            if not isinstance(item, dict):
                continue
            key = CALENDAR_EVENTS.get((str(item.get("country")), str(item.get("title"))))
            at = _time(item.get("date"))
            if key is None or at is None or not (start <= at <= now - GRACE):
                continue
            bank, kind = key
            event_id = f"{bank}-{kind}-{at.astimezone(BANK_TZ[bank]):%Y-%m-%d}"
            out.setdefault(event_id, at)
    return out


def hb_events(news: Path, out: Path, now: datetime) -> dict[str, Any]:
    from fxnext.ai.hb.collect import primary_exclusion, started_at
    from fxnext.ai.hb.events import build_events, ready
    from fxnext.ai.hb.measure import folder

    start = started_at(out)
    if start is None:
        return {"active": False}
    recs: dict[str, list[dict[str, Any]]] = {}
    for r in AiStore(folder(out)).records():
        if r.get("purpose") == "event":
            recs.setdefault(str(r.get("event_id")), []).append(r)
    events = [e for e in build_events(news, now) if e.published_at >= start]
    rows = []
    for ev in events:
        rs = recs.get(ev.event_id, [])
        statuses = [str(r.get("status")) for r in rs]
        row: dict[str, Any] = {
            "event_id": ev.event_id,
            "published_at": ev.published_at.isoformat(),
            "published_precision": ev.published_precision,
            "received_at": ev.received_at.isoformat(),
            "acquisition_delay_h": _hours(ev.received_at - ev.published_at),
            "statuses": statuses,
        }
        if not rs:
            row["state"] = "in attesa" if not ready(ev, now) else "da misurare"
        else:
            last = rs[-1]
            row["state"] = statuses[-1]
            started = _time(last.get("processing_started_at"))
            if started is not None:
                row["processing_delay_h"] = _hours(started - ev.published_at)
            if last.get("error"):
                row["error"] = str(last["error"])[:200]
            if last.get("not_applicable"):
                row["not_applicable"] = last["not_applicable"]
            if statuses[-1] == "ok":
                why = primary_exclusion(last)
                if why:
                    row["primary_excluded"] = why
            if all(s in ("failed", "skipped") for s in statuses):
                row["not_reprocessed"] = True
        rows.append(row)
    acquired = {e.event_id for e in events}
    expected = _calendar_expected(news, start, now)
    missing = [
        {"event_id": k, "calendar_time": v.isoformat()}
        for k, v in sorted(expected.items())
        if k not in acquired
    ]
    orphans = sorted(set(recs) - acquired)
    return {
        "active": True,
        "started_at": start.isoformat(),
        "events": rows,
        "expected_from_calendar": len(expected),
        "missing_documents": missing,
        "records_without_event": orphans,
        "not_reprocessed": [r["event_id"] for r in rows if r.get("not_reprocessed")],
    }


# ------------------------------------------------------------------ runs
def _components(r: dict[str, Any]) -> Counter[str]:
    c: Counter[str] = Counter()
    for comp in (r.get("components") or {}).values():
        if isinstance(comp, dict):
            c[str(comp.get("status"))] += 1
    return c


def runs(out: Path, now: datetime, days: int) -> dict[str, Any]:
    from fxnext.ai.hb.measure import folder

    since = now - timedelta(days=days)
    result: dict[str, Any] = {}
    for name, root in (("ai-ombra-v2", out / "ai-ombra-v2"), ("hb-cbcomm-002", folder(out))):
        status: Counter[str] = Counter()
        reasons: Counter[str] = Counter()
        comps: Counter[str] = Counter()
        fg: Counter[str] = Counter()
        for r in AiStore(root).records():
            at = _time(r.get("written_at")) or _time(r.get("as_of"))
            if at is None or at < since:
                continue
            if name == "hb-cbcomm-002" and r.get("purpose") != "event":
                continue
            s = str(r.get("status"))
            status[s] += 1
            if s != "ok":
                reasons[re.sub(r"\d+(\.\d+)?", "#", str(r.get("error") or s))[:120]] += 1
            comps += _components(r)
            fgc = (r.get("components") or {}).get("forward_guidance_change")
            if isinstance(fgc, dict):
                fg[str(fgc.get("status"))] += 1
        result[name] = {
            "status": dict(status),
            "reasons": dict(reasons),
            "components": dict(comps),
            "forward_guidance": dict(fg),
        }
    return result


# ------------------------------------------------------------------ spending
def spending(out: Path, now: datetime) -> dict[str, Any]:
    from fxnext.ai.hb.measure import hb_roots, month_spend_shared

    month = f"{now.astimezone(UTC):%Y-%m}"
    parts = {"v1": AiStore(out).month_spend_usd(now)}
    parts["ai-ombra-v2"] = AiStore(out / "ai-ombra-v2").month_spend_usd(now)
    for root in hb_roots(out):
        parts[root.name] = AiStore(root).month_spend_usd(now)
    total = month_spend_shared(out, now)
    cap = CAP_EXCEPTIONS.get(month, CAP_USD)
    return {
        "month": month,
        "by_series": {k: round(v, 4) for k, v in parts.items() if v},
        "total_usd": round(total, 4),
        "cap_usd": cap,
        "share_of_cap": round(total / cap, 3),
    }


# ------------------------------------------------------------------ integrity
def _sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def integrity(news: Path, out: Path, now: datetime, repo: Path | None) -> dict[str, Any]:
    from fxnext.ai.hb.measure import folder
    from fxnext.ai.hb.prompt import PROMPT_SHA
    from fxnext.news.cbdocs import normalized_sha256

    problems: list[str] = []
    bad_lines = 0
    for root in (news, out):
        for path in root.rglob("*.jsonl"):
            if "controlli" in path.parts:
                continue
            for i, rec in _lines(path):
                if rec is None:
                    bad_lines += 1
                    problems.append(f"riga illeggibile: {path.relative_to(root.parent)}:{i}")
    cb_shas: set[str] = set()
    cb_checked = 0
    for rec in _records(news, "cb-text-v2"):
        body = rec.get("body")
        if not isinstance(body, dict):
            continue
        cb_checked += 1
        sha = str(rec.get("sha256"))
        cb_shas.add(sha)
        again = hashlib.sha256(
            json.dumps(body, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()
        if again != sha:
            problems.append(f"cb-text-v2: hash del record diverso ({body.get('doc_url')})")
        if normalized_sha256(str(body.get("text", ""))) != body.get("text_sha256"):
            problems.append(f"cb-text-v2: hash del testo diverso ({body.get('doc_url')})")
        raw = body.get("raw_sha256")
        if raw:
            hits = list((news / "cb-raw" / str(raw)[:2]).glob(f"{raw}.*"))
            if not hits:
                problems.append(f"cb-raw mancante: {raw}")
            elif _sha_file(hits[0]) != raw:
                problems.append(f"cb-raw alterato: {hits[0].name}")
    if PROMPT_SHA != FROZEN_PROMPT_SHA:
        problems.append(f"prompt H-B diverso dal congelato: {PROMPT_SHA}")
    prereg = None
    if repo is not None:
        p = repo / "docs" / "M15-prereg-hb-cbcomm-002.md"
        if p.exists():
            prereg = _sha_file(p)
            if prereg != FROZEN_PREREG_SHA:
                problems.append(f"pre-registrazione H-B diversa dalla congelata: {prereg}")
    hb_checked = 0
    for r in AiStore(folder(out)).records():
        if r.get("purpose") != "event" or r.get("status") == "not_applicable":
            continue
        hb_checked += 1
        rid = r.get("run_id")
        if r.get("prompt_sha") != FROZEN_PROMPT_SHA:
            problems.append(f"H-B {rid}: prompt_sha diverso")
        for sha in [*(r.get("current_sha256") or []), *(r.get("previous_sha256") or [])]:
            if sha not in cb_shas:
                problems.append(f"H-B {rid}: documento {sha[:12]} non trovato in cb-text-v2")
        inp = out / str(r.get("input_file", ""))
        try:
            data = json.loads(inp.read_text(encoding="utf-8"))
            if data.get("run_id") != rid or data.get("system_prompt_sha") != FROZEN_PROMPT_SHA:
                problems.append(f"H-B {rid}: input non coerente")
        except (OSError, ValueError):
            problems.append(f"H-B {rid}: input mancante o illeggibile")
    changed = _closed_files(news, out, now)
    problems += [f"file di un giorno chiuso modificato: {c}" for c in changed]
    return {
        "bad_lines": bad_lines,
        "cb_text_records_checked": cb_checked,
        "hb_records_checked": hb_checked,
        "prompt_sha": PROMPT_SHA,
        "prereg_sha": prereg,
        "closed_files_changed": changed,
        "problems": problems[:50],
        "problem_count": len(problems),
    }


def _closed_files(news: Path, out: Path, now: datetime) -> list[str]:
    """Day files older than yesterday must never change: compare with the last check."""

    manifest = out / "controlli" / "manifest.json"
    try:
        old: dict[str, str] = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    cutoff = f"{(now - timedelta(days=1)).astimezone(UTC):%Y-%m-%d}"
    new: dict[str, str] = {}
    for root in (news, out):
        for path in root.rglob("*.jsonl"):
            if "controlli" in path.parts or path.stem >= cutoff:
                continue
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", path.stem):
                continue
            new[path.relative_to(root.parent).as_posix()] = _sha_file(path)
    changed = sorted(k for k, v in new.items() if k in old and old[k] != v)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({**old, **new}, indent=0, sort_keys=True), encoding="utf-8")
    return changed


# ------------------------------------------------------------------ report
def _section(fn: Any, *args: Any) -> dict[str, Any]:
    try:
        return fn(*args)  # type: ignore[no-any-return]
    except Exception as exc:  # noqa: BLE001 - one broken section never hides the others
        return {"check_error": f"{type(exc).__name__}: {exc}"}


def check(
    news: Path, out: Path, now: datetime, days: int = 7, repo: Path | None = None
) -> dict[str, Any]:
    report = {
        "checked_at": now.astimezone(UTC).isoformat(),
        "window_days": days,
        "continuity": _section(continuity, news, now, days),
        "hb": _section(hb_events, news, out, now),
        "runs": _section(runs, out, now, days),
        "spending": _section(spending, out, now),
        "integrity": _section(integrity, news, out, now, repo),
    }
    report["anomalies"] = anomalies(report)
    return report


def anomalies(report: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for name, sec in report.items():
        if isinstance(sec, dict) and "check_error" in sec:
            out.append(f"controllo {name} non riuscito: {sec['check_error']}")
    c = report.get("continuity", {})
    for g in c.get("gaps", []):
        out.append(f"raccolta ferma {g['hours']} h dalle {g['from'][:16]}")
    for src, info in (c.get("sources") or {}).items():
        if info.get("stale"):
            out.append(f"{src}: nessun dato nuovo dal {str(info.get('last_saved'))[:16]}")
    hb = report.get("hb", {})
    for m in hb.get("missing_documents", []):
        out.append(
            f"H-B: documento mancante per {m['event_id']} (calendario {m['calendar_time'][:16]})"
        )
    for e in hb.get("not_reprocessed", []):
        out.append(f"H-B: {e} non riprocessato dopo errore o tetto (un solo tentativo per evento)")
    for e in hb.get("events", []):
        if e.get("acquisition_delay_h", 0) > 6:
            out.append(
                f"H-B: {e['event_id']} acquisito con {e['acquisition_delay_h']} h di ritardo"
            )
    for name, sec in (report.get("runs") or {}).items():
        if isinstance(sec, dict):
            bad = {k: v for k, v in (sec.get("status") or {}).items() if k != "ok"}
            if name == "hb-cbcomm-002":
                bad.pop("not_applicable", None)
            if bad:
                out.append(f"{name}: run non riusciti {bad}")
    sp = report.get("spending", {})
    if sp.get("share_of_cap", 0) >= 0.8:
        out.append(f"spesa {sp['total_usd']} $ su un tetto di {sp['cap_usd']} $")
    integ = report.get("integrity", {})
    if integ.get("problem_count"):
        out.append(f"integrità: {integ['problem_count']} problemi")
    return out


def to_markdown(report: dict[str, Any]) -> str:
    lines = [f"# Controllo della raccolta, {report['checked_at'][:16]} UTC", ""]
    an = report["anomalies"]
    lines += ["## Anomalie", ""] + ([f"- {a}" for a in an] or ["- nessuna"]) + [""]
    c = report["continuity"]
    if "runs" in c:
        lines += [
            f"## Raccolta (ultimi {report['window_days']} giorni)",
            "",
            f"- Giri: {c['runs']} su circa {c['runs_expected']}; "
            f"buchi oltre 1,5 h: {len(c['gaps'])}",
            f"- Errori per fonte: {c['errors'] or 'nessuno'}",
        ]
        for src, info in c["sources"].items():
            mark = " (fermo)" if info["stale"] else ""
            lines.append(f"- {src}: ultimo dato {str(info['last_saved'])[:16]}{mark}")
        lines.append("")
    hb = report["hb"]
    if hb.get("active"):
        lines += [
            f"## H-B (attivo dal {hb['started_at'][:16]})",
            "",
            f"Eventi acquisiti: {len(hb['events'])}; attesi dal calendario: "
            f"{hb['expected_from_calendar']}; documenti mancanti: {len(hb['missing_documents'])}; "
            f"non riprocessati: {len(hb['not_reprocessed'])}",
            "",
        ]
        if hb["events"]:
            lines += [
                "| Evento | Stato | Ritardo acquisizione (h) | Ritardo misura (h) | Note |",
                "|---|---|---|---|---|",
            ]
            for e in hb["events"]:
                note = e.get("primary_excluded") or e.get("not_applicable") or e.get("error") or ""
                lines.append(
                    f"| {e['event_id']} | {e['state']} | {e['acquisition_delay_h']} | "
                    f"{e.get('processing_delay_h', '')} | {note} |"
                )
            lines.append("")
    for name, sec in report["runs"].items():
        if isinstance(sec, dict) and "status" in sec:
            lines += [
                f"## Run {name}",
                "",
                f"- Esiti: {sec['status'] or 'nessun run'}",
                f"- Motivi: {sec['reasons'] or 'nessuno'}",
                f"- Componenti: {sec['components'] or '—'}; "
                f"forward guidance: {sec['forward_guidance'] or '—'}",
                "",
            ]
    sp = report["spending"]
    if "total_usd" in sp:
        lines += [
            f"## Spesa {sp['month']}",
            "",
            f"- Totale {sp['total_usd']} $ su un tetto di {sp['cap_usd']} $ ({sp['by_series']})",
            "",
        ]
    integ = report["integrity"]
    if "problem_count" in integ:
        lines += [
            "## Integrità",
            "",
            f"- Righe illeggibili: {integ['bad_lines']}; record cb-text-v2 verificati: "
            f"{integ['cb_text_records_checked']}; "
            f"run H-B verificati: {integ['hb_records_checked']}",
            f"- Prompt H-B: {integ['prompt_sha'][:12]}…; pre-registrazione: "
            f"{(integ['prereg_sha'] or 'non controllata')[:12]}",
            f"- File di giorni chiusi modificati: {len(integ['closed_files_changed'])}",
        ]
        lines += [f"- {p}" for p in integ["problems"]]
    return "\n".join(lines) + "\n"


def write(report: dict[str, Any], out: Path) -> Path:
    folder = out / "controlli"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = report["checked_at"][:10]
    (folder / f"{stamp}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    md = folder / "ultimo.md"
    md.write_text(to_markdown(report), encoding="utf-8")
    return md


__all__ = ["anomalies", "check", "to_markdown", "write"]
