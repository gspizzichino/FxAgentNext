"""M14: verify ai-ombra-v2 on real documents, before activation. Never calls the model.

Usage (on the PC, from a separate worktree with its own venv):

    python scripts/m14_verifica_v2.py --samples <review-samples dir> \
        --news <live data/news, read only> --work <empty folder> [--fetch]

1. Every sample file listed in ``manifest.jsonl``: extraction, document type, quality
   checks; ECB index pages and the Fed minutes link are parsed as the archive does.
2. The live news archive is copied to ``<work>/news`` (the original is only read).
   With ``--fetch`` the v2 archive then reads the banks' feeds, the ECB index pages and
   every document the v1 archive knew (``refetch_known``), into the copy only.
3. The v1 context and the v2 context are built at the same time on the copy and
   written side by side: ``contesto-v1.txt``, ``contesto-v2.txt``, ``report.json``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fxnext.ai.context import collect_sources, user_message
from fxnext.ai.context_v2 import available_documents, daily_context
from fxnext.ai.schema import CURRENCIES
from fxnext.news import cbdocs
from fxnext.news.archive import http_get
from fxnext.news.cbarchive2 import archive_banks_v2, ecb_index_candidates

BANK_HOST = {
    "www.federalreserve.gov": "fed",
    "www.ecb.europa.eu": "ecb",
    "www.bankofengland.co.uk": "boe",
    "www.boj.or.jp": "boj",
}
SAMPLE_TITLES = {  # titles as the feeds give them, for classification of single pages
    "monetary2026": "Federal Reserve issues FOMC statement",
    "fomcminutes": "Minutes of the Federal Open Market Committee",
    "ecb.mp": "Monetary policy decisions",
    "ecb.is": "Monetary policy statement",
    "ecb.mg": "Account of the monetary policy meeting",
    "monetary-policy-summary": "Bank Rate - Monetary Policy Summary and Minutes",
    "k261030a": "Statement on Monetary Policy",
    "opi26": "Summary of Opinions at the Monetary Policy Meeting",
    "gor2610a": "Outlook for Economic Activity and Prices (The Bank's View)",
}


def _title(url: str) -> str:
    return next((t for k, t in SAMPLE_TITLES.items() if k in url), "")


def check_samples(folder: Path) -> list[dict[str, Any]]:
    rows = []
    for line in (folder / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        m = json.loads(line)
        url, path = str(m["url"]), folder / str(m["file"])
        body = path.read_bytes()
        host = url.split("/")[2]
        bank = BANK_HOST.get(host, "?")
        row: dict[str, Any] = {"url": url, "file": m["file"], "bytes": len(body), "bank": bank}
        if "index_include" in url:
            cands = ecb_index_candidates(body, url, datetime(2026, 1, 1, tzinfo=UTC))
            row["ecb_index"] = sorted(c.url.rsplit("/", 1)[-1] for c in cands)
        elif "monetary20261118a" in url:
            row["fed_minutes_link"] = cbdocs.fed_minutes_link(body, url)
        doc_type = cbdocs.classify(bank, _title(url), url) if _title(url) else None
        row["doc_type"] = doc_type
        if doc_type is None:
            rows.append(row)
            continue
        try:
            kind, text = cbdocs.extract(body)
        except RuntimeError as exc:
            row["error"] = str(exc)
            rows.append(row)
            continue
        row.update(
            content_type=kind,
            chars=len(text),
            problems=cbdocs.text_problems(bank, doc_type, text),
            head=text[:300],
            tail=text[-200:],
        )
        rows.append(row)
    return rows


def context_report(news: Path, as_of: datetime) -> dict[str, Any]:
    v1 = collect_sources(news, as_of)
    v1_msg = user_message("daily", as_of, CURRENCIES, v1, {})
    ctx = daily_context(news, as_of)
    v2_msg = user_message("daily", as_of, ctx.currencies, ctx.sources, {})
    docs = available_documents(news, as_of)
    per_bank: dict[str, Any] = {}
    for d in docs:
        b = per_bank.setdefault(d.bank, {"documents": []})
        b["documents"].append(
            {
                "doc_type": d.doc_type,
                "title": d.title,
                "published_at": d.published_at.isoformat(),
                "received_at": d.received_at.isoformat(),
                "age_days": round((as_of - d.published_at).total_seconds() / 86400, 1),
                "chars": len(d.text),
                "problems": list(d.problems),
                "version": d.version,
                "url": d.doc_url,
            }
        )
    return {
        "as_of": as_of.isoformat(),
        "v1": {
            "sources": [
                {
                    "id": s.id,
                    "label": s.label,
                    "received_at": s.received_at,
                    "chars": len(s.text),
                    "head": s.text[:160],
                }
                for s in v1
            ],
            "chars": len(v1_msg),
        },
        "v2": {
            "currencies_asked": list(ctx.currencies),
            "checks": ctx.check.as_dict(),
            "documents": ctx.documents,
            "chars": len(v2_msg),
        },
        "archive_v2_by_bank": per_bank,
        "_messages": (v1_msg, v2_msg),
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--samples", type=Path, required=True)
    p.add_argument("--news", type=Path, required=True, help="live archive, only read")
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--fetch", action="store_true", help="read the banks' sites into the copy")
    a = p.parse_args()
    a.work.mkdir(parents=True, exist_ok=True)
    samples = check_samples(a.samples)
    (a.work / "campioni.json").write_text(
        json.dumps(samples, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    copy = a.work / "news"
    if not copy.exists():
        shutil.copytree(a.news, copy)
    outcome = {}
    if a.fetch:
        outcome = archive_banks_v2(copy, http_get, lambda: datetime.now(tz=UTC), refetch_known=True)
    rep = context_report(copy, datetime.now(tz=UTC))
    v1_msg, v2_msg = rep.pop("_messages")
    rep["fetch_outcome"] = outcome
    (a.work / "contesto-v1.txt").write_text(v1_msg, encoding="utf-8")
    (a.work / "contesto-v2.txt").write_text(v2_msg, encoding="utf-8")
    (a.work / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "fetch": outcome,
                "asked": rep["v2"]["currencies_asked"],
                "checks": rep["v2"]["checks"],
                "v1_chars": rep["v1"]["chars"],
                "v2_chars": rep["v2"]["chars"],
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    bad = [s for s in samples if s.get("problems") or s.get("error")]
    print(f"campioni: {len(samples)}, con problemi: {len(bad)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
