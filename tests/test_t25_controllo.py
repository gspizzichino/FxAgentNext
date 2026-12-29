"""Periodic control (``fxnext ai check``): no model call, only counts, times and hashes."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fxnext.ai import controllo
from fxnext.ai.hb.measure import folder
from fxnext.ai.store import AiStore
from fxnext.news import cbdocs
from fxnext.news.archive import Snapshot, store

START = datetime(2027, 1, 5, tzinfo=UTC)


def _doc(news: Path, bank: str, ccy: str, kind: str, pub: datetime, text: str) -> str:
    url = f"https://x/{bank}/{kind}/{pub:%Y%m%d%H%M}"
    body = {
        "schema": cbdocs.RECORD_SCHEMA,
        "bank": bank,
        "currency": ccy,
        "title": kind,
        "doc_type": kind,
        "published_at": pub.isoformat(),
        "published_precision": "second",
        "doc_url": url,
        "source_url": url,
        "version": 1,
        "problems": [],
        "text": text,
        "text_sha256": cbdocs.normalized_sha256(text),
    }
    payload = json.dumps(body, ensure_ascii=False, sort_keys=True).encode()
    store(news, Snapshot("cb-text-v2", url, 200, payload), pub + timedelta(minutes=5))
    return url


def _calendar(news: Path, items: list[dict[str, str]], at: datetime) -> None:
    store(news, Snapshot("calendar", "https://cal", 200, json.dumps(items).encode()), at)


def _activate(out: Path, at: datetime = START) -> None:
    folder(out).mkdir(parents=True, exist_ok=True)
    (folder(out) / "series.json").write_text(
        json.dumps({"experiment": "hb-cbcomm-002", "started_at": at.isoformat()}), encoding="utf-8"
    )


def test_event_failed_once_is_reported_as_not_reprocessed(tmp_path: Path) -> None:
    news, out = tmp_path / "news", tmp_path / "ai"
    _doc(news, "fed", "USD", "decision", datetime(2026, 12, 9, 19, tzinfo=UTC), "old text")
    _doc(news, "fed", "USD", "decision", datetime(2027, 1, 27, 19, tzinfo=UTC), "new text")
    _activate(out)
    AiStore(folder(out)).append(
        {
            "purpose": "event",
            "event_id": "fed-decision-2027-01-27",
            "status": "skipped",
            "error": "tetto condiviso: spesi 9.90 $, fino a 0.17 $",
            "cost_usd": 0.0,
            "written_at": "2027-01-27T19:10:00+00:00",
        },
        datetime(2027, 1, 27, 19, 10, tzinfo=UTC),
    )
    rep = controllo.hb_events(news, out, datetime(2027, 1, 28, tzinfo=UTC))
    assert rep["not_reprocessed"] == ["fed-decision-2027-01-27"]
    (ev,) = rep["events"]
    assert ev["state"] == "skipped" and "tetto" in ev["error"]
    assert ev["acquisition_delay_h"] == 0.1  # received 5 minutes after publication


def test_calendar_event_without_document_is_missing(tmp_path: Path) -> None:
    news, out = tmp_path / "news", tmp_path / "ai"
    _activate(out)
    items = [
        {"country": "GBP", "title": "Official Bank Rate", "date": "2027-02-04T07:00:00-05:00"},
        {"country": "GBP", "title": "MPC Member Pill Speaks", "date": "2027-02-04T09:00:00-05:00"},
        {"country": "USD", "title": "FOMC Meeting Minutes", "date": "2027-02-18T14:00:00-05:00"},
    ]
    _calendar(news, items, datetime(2027, 2, 1, tzinfo=UTC))
    rep = controllo.hb_events(news, out, datetime(2027, 2, 6, tzinfo=UTC))
    assert rep["expected_from_calendar"] == 1  # the minutes are not due yet, speeches never
    assert rep["missing_documents"][0]["event_id"] == "boe-decision-2027-02-04"


def test_integrity_finds_an_altered_record_and_a_changed_closed_day(tmp_path: Path) -> None:
    news, out = tmp_path / "news", tmp_path / "ai"
    out.mkdir()
    _doc(news, "boe", "GBP", "decision", datetime(2027, 1, 10, 12, tzinfo=UTC), "Bank Rate 4%")
    now = datetime(2027, 1, 20, tzinfo=UTC)
    first = controllo.integrity(news, out, now, None)
    assert first["problem_count"] == 0 and first["cb_text_records_checked"] == 1
    (path,) = list((news / "cb-text-v2").glob("*/*.jsonl"))
    path.write_text(path.read_text(encoding="utf-8").replace("4%", "5%"), encoding="utf-8")
    again = controllo.integrity(news, out, now, None)
    assert any("hash del record" in p for p in again["problems"])
    assert any("hash del testo" in p for p in again["problems"])
    assert again["closed_files_changed"] == ["news/cb-text-v2/2027/2027-01-10.jsonl"]


def test_continuity_reports_gaps_and_stale_sources(tmp_path: Path) -> None:
    news = tmp_path / "news"
    news.mkdir()
    log = [
        "== 2027-01-10T00:01:02Z",
        "calendar: saved",
        "== 2027-01-10T00:31:02Z",
        "cot: error: HTTP 503",
        "== 2027-01-10T04:01:02Z",
    ]
    (news / "archive.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    _calendar(news, [], datetime(2027, 1, 7, tzinfo=UTC))
    rep = controllo.continuity(news, datetime(2027, 1, 10, 4, 10, tzinfo=UTC), 1)
    assert rep["runs"] == 3 and rep["errors"] == {"cot": 1}
    assert [g["hours"] for g in rep["gaps"]] == [3.5]
    assert rep["sources"]["calendar"]["stale"] is True


def test_cap_is_back_to_ten_in_january(tmp_path: Path) -> None:
    out = tmp_path / "ai"
    out.mkdir()
    assert controllo.spending(out, datetime(2026, 12, 30, tzinfo=UTC))["cap_usd"] == 11.6
    assert controllo.spending(out, datetime(2027, 1, 1, tzinfo=UTC))["cap_usd"] == 10.0


def test_check_never_calls_the_model_and_writes_a_report(tmp_path: Path) -> None:
    news, out = tmp_path / "news", tmp_path / "ai"
    news.mkdir()
    out.mkdir()
    rep = controllo.check(news, out, datetime(2027, 1, 10, tzinfo=UTC), 7)
    assert rep["hb"] == {"active": False}
    md = controllo.write(rep, out)
    assert md.read_text(encoding="utf-8").startswith("# Controllo della raccolta")
    assert rep["integrity"]["prompt_sha"] == controllo.FROZEN_PROMPT_SHA
