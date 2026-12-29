"""T23: ai-ombra-v2 (M14). Central bank documents v2, checked context, separate series.

Fake network and fake model only. Real documents are checked on the PC
(``docs/M14-ai-ombra-v2.md``, section "Verifica sui documenti reali").
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from fxnext.ai import context_v2 as c2
from fxnext.ai.judge import RawAnswer
from fxnext.ai.prompt import PROMPT_SHA, SYSTEM_PROMPT
from fxnext.ai.run_v2 import (
    NotActivated,
    activate,
    month_spend_all,
    run_daily_v2,
    run_events_v2,
    run_once_v2,
    series_root,
)
from fxnext.ai.store import AiStore
from fxnext.dashboard.ai_view import ai_context
from fxnext.news import cbarchive2 as a2
from fxnext.news import cbdocs
from fxnext.news.archive import Snapshot, store

T0 = datetime(2026, 12, 9, 6, 30, tzinfo=UTC)  # Wednesday, 07:30 in Rome


# ------------------------------------------------------------------ helpers
def _pdf(text: str) -> bytes:
    """A minimal valid one-page PDF with ``text`` in Helvetica."""

    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


WORDS = (
    "The Committee decided to maintain the target range for the federal funds rate. "
    "Inflation remains somewhat elevated and the Committee is attentive to the risks. "
)


def _html(text: str, chrome: str = "menu menu menu") -> bytes:
    return (
        f"<html><body><nav>{chrome}</nav><div id='article'><p>{text}</p></div>"
        f"<footer>Contact us</footer></body></html>"
    ).encode()


def _put_doc(
    root: Path,
    bank: str,
    ccy: str,
    doc_type: str,
    published: datetime,
    received: datetime,
    text: str = WORDS * 4,
    url: str | None = None,
    problems: list[str] | None = None,
    version: int = 1,
    precision: str = "second",
) -> None:
    url = url or f"https://www.example.org/{bank}/{doc_type}/{published:%Y%m%d}"
    body = {
        "schema": cbdocs.RECORD_SCHEMA,
        "bank": bank,
        "currency": ccy,
        "title": f"{bank} {doc_type} {published:%Y-%m-%d}",
        "doc_type": doc_type,
        "published_at": published.isoformat(),
        "published_precision": precision,
        "doc_url": url,
        "source_url": url,
        "version": version,
        "problems": problems or [],
        "text": text,
    }
    store(root, Snapshot("cb-text-v2", url, 200, json.dumps(body).encode()), received)


def _calendar(root: Path, at: datetime, events: list[dict[str, Any]] | None = None) -> None:
    evs = events or [
        {
            "country": "USD",
            "date": (T0 + timedelta(hours=8)).isoformat(),
            "title": "CPI m/m",
            "impact": "High",
            "forecast": "0.3%",
            "previous": "0.2%",
        }
    ]
    store(root, Snapshot("calendar", "u", 200, json.dumps(evs).encode()), at)


def _cot(root: Path, at: datetime) -> None:
    rows = [
        {
            "cftc_contract_market_code": "099741",
            "report_date_as_yyyy_mm_dd": "2026-12-02",
            "lev_money_positions_long": "1",
            "lev_money_positions_short": "0",
            "asset_mgr_positions_long": "1",
            "asset_mgr_positions_short": "0",
            "open_interest_all": "1",
        }
    ]
    store(root, Snapshot("cot", "c", 200, json.dumps(rows).encode()), at)


@pytest.fixture
def news(tmp_path: Path) -> Path:
    root = tmp_path / "news"
    _calendar(root, T0 - timedelta(hours=1))
    _cot(root, T0 - timedelta(days=4))
    got = T0 - timedelta(days=1)
    for bank, ccy, pub in (
        ("fed", "USD", datetime(2026, 10, 28, 18, tzinfo=UTC)),
        ("ecb", "EUR", datetime(2026, 10, 29, 13, 15, tzinfo=UTC)),
        ("boe", "GBP", datetime(2026, 11, 5, 12, tzinfo=UTC)),
        ("boj", "JPY", datetime(2026, 10, 30, 4, tzinfo=UTC)),
    ):
        _put_doc(root, bank, ccy, "decision", pub, got, text=_marker(bank) + WORDS * 3)
    return root


def _marker(bank: str) -> str:
    return {
        "fed": "federal funds rate ",
        "ecb": "deposit facility ",
        "boe": "Bank Rate ",
        "boj": "policy interest rate ",
    }[bank]


class FakeJudge:
    model = "claude-opus-5-5"

    def __init__(self, answers: list[Any] | None = None) -> None:
        self.answers = answers or []
        self.calls: list[str] = []

    def ask(self, system: str, user: str, schema: dict[str, Any]) -> RawAnswer:
        assert system == SYSTEM_PROMPT  # the frozen prompt, unchanged
        self.calls.append(user)
        ans = self.answers.pop(0)
        return RawAnswer(json.dumps(ans), self.model, 20_000, 1_000, "end_turn")


def _views(ccys: tuple[str, ...], surprise: int | None = None) -> dict[str, Any]:
    return {
        "judgements": [
            {
                "currency": c,
                "tone": 0,
                "surprise": surprise,
                "event_risk_24h": "basso",
                "bias_5d": 0,
                "confidence": 0.3,
                "sources": [],
                "rationale": "Le fonti non indicano una direzione.",
            }
            for c in ccys
        ]
    }


# ------------------------------------------------------------------ documents
def test_classify_uses_title_and_url() -> None:
    fed = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm"
    assert cbdocs.classify("fed", "Federal Reserve issues FOMC statement", fed) == "decision"
    assert (
        cbdocs.classify("fed", "Minutes of the Federal Open Market Committee, Oct 27-28", fed)
        == "minutes"
    )
    assert cbdocs.classify("fed", "Federal Reserve announces task forces", fed) is None
    acc = "https://www.ecb.europa.eu/press/accounts/2026/html/ecb.mg261126~abc.en.html"
    assert cbdocs.classify("ecb", "Meeting of 28-29 October 2026", acc) == "minutes"
    mp = "https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.mp261029~9a493adf17.en.html"
    assert cbdocs.classify("ecb", "Monetary policy decisions", mp) == "decision"
    st = (
        "https://www.ecb.europa.eu/press/press_conference/monetary-policy-statement/2026/html/"
        "ecb.is261029~5c5ffe99e5.en.html"
    )
    assert cbdocs.classify("ecb", "Monetary policy statement", st) == "press_conference"
    boe = "https://www.bankofengland.co.uk/monetary-policy-summary-and-minutes/2026/november-2026"
    assert cbdocs.classify("boe", "Bank rate increased to 4% - November 2026", boe) == "decision"
    boj = "https://www.boj.or.jp/en/mopo/outlook/gor2610b.pdf"
    assert (
        cbdocs.classify(
            "boj", "Outlook for Economic Activity and Prices (October 2026, full text)", boj
        )
        is None
    )
    assert (
        cbdocs.classify("boj", "Highlights of the Outlook for Economic Activity and Prices", boj)
        is None
    )
    assert (
        cbdocs.classify(
            "boj", "Outlook for Economic Activity and Prices (October 2026, The Bank's View)", boj
        )
        == "outlook"
    )


def test_canonical_url_and_publication_time() -> None:
    assert (
        cbdocs.canonical_url("http://WWW.boj.or.jp/en/a.pdf#p2") == "https://www.boj.or.jp/en/a.pdf"
    )
    at = cbdocs.published_at("Fri, 30 Oct 2026 13:00:00 +0900")
    assert at == datetime(2026, 10, 30, 4, tzinfo=UTC)
    assert cbdocs.published_at("Thu, 05 Nov 2026 12:00:00 Z") == datetime(
        2026, 11, 5, 12, tzinfo=UTC
    )
    assert cbdocs.published_at("2026-10-29") == datetime(2026, 10, 29, tzinfo=UTC)
    assert cbdocs.published_at("") is None and cbdocs.published_at("ieri") is None


def test_pdf_is_extracted_and_raw_pdf_is_rejected() -> None:
    body = _pdf("The Bank decided to keep the policy interest rate at 0.75 percent.")
    kind, text = cbdocs.extract(body)
    assert kind == "pdf" and "policy interest rate" in text
    raw = body.decode("latin-1")
    assert "contiene byte PDF non estratti" in cbdocs.text_problems("boj", "decision", raw)


def test_quality_is_not_length_alone() -> None:
    good = _marker("fed") + WORDS * 2
    assert cbdocs.text_problems("fed", "decision", good) == []
    long_menu = "Home | About | Contact | 2026 | 12 | 08 | " * 200
    problems = cbdocs.text_problems("fed", "decision", long_menu)
    assert any("manca il contenuto atteso" in p for p in problems)
    assert any("poche parole" in p for p in problems)
    garbled = (WORDS + "�" * 5) * 3 + "federal funds rate"
    assert any("codifica" in p for p in cbdocs.text_problems("fed", "decision", garbled))
    assert cbdocs.text_problems("fed", "decision", "") == ["testo vuoto"]


def test_html_main_region_without_chrome() -> None:
    text = cbdocs.html_main_text(_html(WORDS * 5, chrome="Skip to content Menu Search"))
    assert text.startswith("The Committee") and "Skip to content" not in text
    assert "Contact us" not in text


def test_fed_minutes_link() -> None:
    page = b'<a href="/monetarypolicy/fomcminutes20261028.htm">Minutes</a>'
    base = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm"
    assert (
        cbdocs.fed_minutes_link(page, base)
        == "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261028.htm"
    )
    assert cbdocs.fed_minutes_link(b"<p>no link</p>", base) is None


ECB_INCLUDE = b"""<div><dt>29 October 2026</dt><dd>
<a href="/press/pr/date/2026/html/ecb.mp261029~9a493adf17.en.html">Monetary policy decisions</a>
<a href="/press/pr/date/2026/html/ecb.mp261029~9a493adf17.de.html">DE</a>
<a href="/press/accounts/2026/html/ecb.mg261126~1111111111.en.html">Account</a>
<a href="/press/pr/date/2026/html/ecb.mp260205~2222222222.en.html">old</a>
</dd></div>"""


def test_ecb_index_lists_recent_english_documents() -> None:
    base = "https://www.ecb.europa.eu/press/govcdec/mopo/2026/html/index_include.en.html"
    cands = a2.ecb_index_candidates(ECB_INCLUDE, base, datetime(2026, 8, 1, tzinfo=UTC))
    urls = sorted(c.url for c in cands)
    assert urls == [
        "https://www.ecb.europa.eu/press/accounts/2026/html/ecb.mg261126~1111111111.en.html",
        "https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.mp261029~9a493adf17.en.html",
    ]
    acc = next(c for c in cands if "mg261126" in c.url)
    assert acc.published == "2026-11-26" and acc.published_precision == "day"


# ------------------------------------------------------------------ archive v2
FED_FEED = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Minutes of the Federal Open Market Committee, October 27-28, 2026</title>
<link>https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm</link>
<pubDate>Wed, 18 Nov 2026 19:00:00 GMT</pubDate></item>
<item><title>Federal Reserve issues FOMC statement</title>
<link>https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm</link>
<pubDate>Wed, 28 Oct 2026 18:00:00 GMT</pubDate></item>
</channel></rss>"""
BOJ_FEED = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Statement on Monetary Policy</title>
<link>http://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261030a.pdf</link>
<pubDate>Fri, 30 Oct 2026 13:00:00 +0900</pubDate></item></channel></rss>"""
MINUTES = _html(
    "Developments in Financial Markets. " + WORDS * 3 + " Participants' Views on Current "
    "Conditions and the Economic Outlook. participants federal funds rate " + WORDS
)


class FakeWeb:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.pages: dict[str, tuple[int, bytes]] = {
            "https://www.federalreserve.gov/feeds/press_monetary.xml": (200, FED_FEED),
            "https://www.boj.or.jp/en/rss/whatsnew.xml": (200, BOJ_FEED),
            "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm": (
                200,
                _html('See <a href="/monetarypolicy/fomcminutes20261028.htm">minutes</a>'),
            ),
            "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261028.htm": (
                200,
                MINUTES,
            ),
            "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm": (
                200,
                _html("federal funds rate " + WORDS * 3),
            ),
            "https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261030a.pdf": (
                200,
                _pdf("The Bank decided to keep the policy interest rate at 0.75 percent."),
            ),
        }

    def __call__(self, url: str) -> tuple[int, bytes]:
        self.calls.append(url)
        return self.pages.get(url, (404, b""))


def _v2(root: Path) -> list[dict[str, Any]]:
    return [r["body"] for r in a2._records(root, "cb-text-v2")]


def test_archive_v2_reads_minutes_pdf_and_never_twice(tmp_path: Path) -> None:
    web = FakeWeb()
    out = a2.archive_banks_v2(tmp_path, web, lambda: T0, ("fed", "boj"))
    # the test PDF holds one sentence: readable, but below the floor against empty pages
    assert out == {"fed": "saved 2", "boj": "saved with problems 1"}
    recs = {r["doc_type"] + "/" + r["bank"]: r for r in _v2(tmp_path)}
    minutes = recs["minutes/fed"]
    assert minutes["doc_url"].endswith("fomcminutes20261028.htm")
    assert minutes["source_url"].endswith("monetary20261118a.htm")
    assert "Participants' Views" in minutes["text"] and minutes["problems"] == []
    assert minutes["published_at"] == "2026-11-18T19:00:00+00:00"
    boj = recs["decision/boj"]
    assert boj["content_type"] == "pdf" and "policy interest rate" in boj["text"]
    assert boj["doc_url"].startswith("https://")  # canonical, whatever the feed says
    assert (tmp_path / "cb-raw" / boj["raw_sha256"][:2] / f"{boj['raw_sha256']}.pdf").is_file()
    web.calls.clear()
    assert a2.archive_banks_v2(tmp_path, web, lambda: T0, ("fed", "boj")) == {
        "fed": "unchanged",
        "boj": "unchanged",
    }
    assert all("feeds" in u or "rss" in u for u in web.calls)  # only the feeds


def test_boj_rate_change_statement_is_a_decision_its_reference_is_not() -> None:
    # 18/12/2026: when the rate changes the BoJ does not title it "Statement on ..."
    url = "https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261218a.pdf"
    title = "Change in the Guideline for Money Market Operations"
    assert cbdocs.classify("boj", title, url) == "decision"
    ref = "(Reference) Change in the Guideline for Money Market Operations (December 2026 MPM)"
    assert cbdocs.classify("boj", ref, url.replace("a.pdf", "b.pdf")) is None
    assert cbdocs.classify("boj", "Statement on Monetary Policy", url) == "decision"


BOJ_DEC = "https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261218a.pdf"
BOJ_FEED_DEC = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>(Reference) Change in the Guideline for Money Market Operations
 (December 2026 MPM)</title>
<link>http://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261218b.pdf</link>
<pubDate>Fri, 18 Dec 2026 11:53:00 +0900</pubDate></item>
<item><title>Change in the Guideline for Money Market Operations</title>
<link>http://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261218a.pdf</link>
<pubDate>Fri, 18 Dec 2026 11:53:00 +0900</pubDate></item></channel></rss>"""


def test_feed_history_recovers_an_item_the_live_feed_dropped(tmp_path: Path) -> None:
    web = FakeWeb()
    feed = "https://www.boj.or.jp/en/rss/whatsnew.xml"
    received = datetime(2026, 12, 18, 3, 1, tzinfo=UTC)
    store(tmp_path, Snapshot("cb-feed-boj", feed, 200, BOJ_FEED_DEC), received)
    web.pages[BOJ_DEC] = (200, _pdf("The Bank decided to raise the policy interest rate."))
    later = datetime(2026, 12, 29, 11, 0, tzinfo=UTC)
    # the live feed (BOJ_FEED) no longer lists it: a normal run does not see it
    a2.archive_banks_v2(tmp_path, web, lambda: later, ("boj",))
    assert BOJ_DEC not in web.calls
    a2.archive_banks_v2(tmp_path, web, lambda: later, ("boj",), feed_history_since=received)
    recs = [r for r in _v2(tmp_path) if r["doc_url"] == BOJ_DEC]
    assert len(recs) == 1
    rec = recs[0]
    assert rec["doc_type"] == "decision" and rec["found_via"] == "feed-archive"
    assert rec["published_at"] == "2026-12-18T02:53:00+00:00"
    assert not any(u.endswith("k261218b.pdf") for u in web.calls)  # the reference is skipped
    # snapshots older than the date are ignored
    other = tmp_path / "other"
    store(other, Snapshot("cb-feed-boj", feed, 200, BOJ_FEED_DEC), received)
    a2.archive_banks_v2(
        other, web, lambda: later, ("boj",), feed_history_since=received + timedelta(days=1)
    )
    assert not [r for r in _v2(other) if r["doc_url"] == BOJ_DEC]


def test_refetch_writes_a_new_version_only_when_text_changes(tmp_path: Path) -> None:
    web = FakeWeb()
    a2.archive_banks_v2(tmp_path, web, lambda: T0, ("fed",))
    a2.archive_banks_v2(tmp_path, web, lambda: T0, ("fed",), refetch_known=True)
    assert len(_v2(tmp_path)) == 2  # same texts: nothing new
    url = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm"
    web.pages[url] = (200, _html("federal funds rate changed " + WORDS * 3))
    a2.archive_banks_v2(
        tmp_path, web, lambda: T0 + timedelta(hours=1), ("fed",), refetch_known=True
    )
    versions = [r["version"] for r in _v2(tmp_path) if r["doc_url"] == url]
    assert versions == [1, 2]


def test_failed_download_is_retried_later_not_every_run(tmp_path: Path) -> None:
    web = FakeWeb()
    url = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm"
    web.pages[url] = (503, b"")
    a2.archive_banks_v2(tmp_path, web, lambda: T0, ("fed",))
    web.calls.clear()
    a2.archive_banks_v2(tmp_path, web, lambda: T0 + timedelta(hours=1), ("fed",))
    assert url not in web.calls
    a2.archive_banks_v2(tmp_path, web, lambda: T0 + timedelta(hours=7), ("fed",))
    assert url in web.calls


def test_v1_archive_documents_are_read_again(tmp_path: Path) -> None:
    v1 = {
        "bank": "boj",
        "currency": "JPY",
        "title": "Statement on Monetary Policy",
        "published": "Fri, 30 Oct 2026 13:00:00 +0900",
        "decision": True,
        "text": "%PDF-1.4",
    }
    store(
        tmp_path,
        Snapshot(
            "cb-text",
            "http://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261030a.pdf",
            200,
            json.dumps(v1).encode(),
        ),
        T0 - timedelta(days=30),
    )
    web = FakeWeb()
    web.pages["https://www.boj.or.jp/en/rss/whatsnew.xml"] = (200, b"<rss><channel/></rss>")
    a2.archive_banks_v2(tmp_path, web, lambda: T0, ("boj",), refetch_known=True)
    (rec,) = _v2(tmp_path)
    assert rec["found_via"] == "v1-archive" and "policy interest rate" in rec["text"]


# ------------------------------------------------------------------ context v2
def test_documents_are_chosen_by_publication_not_reception(tmp_path: Path) -> None:
    root = tmp_path / "news"
    got = T0 - timedelta(days=2)
    sep = datetime(2026, 9, 16, 18, tzinfo=UTC)
    octo = datetime(2026, 10, 28, 18, tzinfo=UTC)
    # the feed lists newest first, so v1 stored October before September
    _put_doc(root, "fed", "USD", "decision", octo, got, text="federal funds rate OCT " + WORDS)
    _put_doc(root, "fed", "USD", "decision", sep, got, text="federal funds rate SEP " + WORDS)
    docs = [d for d in c2.available_documents(root, T0) if d.doc_type == "decision"]
    assert docs[-1].published_at == octo


def test_availability_needs_reception_and_publication(tmp_path: Path) -> None:
    root = tmp_path / "news"
    pub = datetime(2026, 10, 28, 18, tzinfo=UTC)
    _put_doc(root, "fed", "USD", "decision", pub, T0 + timedelta(minutes=1))
    assert c2.available_documents(root, T0) == []
    _put_doc(root, "boe", "GBP", "decision", T0 + timedelta(hours=1), T0 - timedelta(hours=1))
    assert c2.available_documents(root, T0) == []


def test_daily_context_all_banks_and_later_documents(news: Path) -> None:
    _put_doc(
        news,
        "fed",
        "USD",
        "minutes",
        datetime(2026, 11, 18, 19, tzinfo=UTC),
        T0 - timedelta(days=1),
        text="participants federal funds rate " + WORDS * 3,
    )
    _put_doc(
        news,
        "fed",
        "USD",
        "minutes",
        datetime(2026, 10, 8, 18, tzinfo=UTC),
        T0 - timedelta(days=1),
        text="participants OLD " + WORDS * 3,
    )
    ctx = c2.daily_context(news, T0)
    assert ctx.currencies == ("EUR", "GBP", "JPY", "USD")
    assert ctx.check.blocking == [] and ctx.check.failed == {}
    roles = [(d["bank"], d["doc_type"]) for d in ctx.documents]
    assert ("fed", "minutes") in roles
    minutes = [d for d in ctx.documents if d["doc_type"] == "minutes"]
    assert minutes[0]["published_at"].startswith("2026-11-18")  # not the minutes before


def test_stale_or_unreadable_bank_is_not_asked(news: Path) -> None:
    _calendar(
        news,
        T0 - timedelta(hours=1),
        [
            {
                "country": "EUR",
                "date": "2026-12-04T13:15:00+00:00",
                "title": "Main Refinancing Rate",
                "impact": "High",
            },
            {
                "country": "USD",
                "date": (T0 + timedelta(hours=8)).isoformat(),
                "title": "CPI m/m",
                "impact": "High",
            },
        ],
    )
    _put_doc(
        news,
        "boj",
        "JPY",
        "decision",
        datetime(2026, 11, 20, 4, tzinfo=UTC),
        T0 - timedelta(hours=2),
        text="%PDF-1.4 endobj",
        problems=["contiene byte PDF"],
    )
    ctx = c2.daily_context(news, T0)
    assert ctx.currencies == ("GBP", "USD")
    assert "calendario indica una decisione" in ctx.check.failed["EUR"][0]
    assert "illeggibile" in ctx.check.failed["JPY"][0]


def test_long_minutes_are_cut_at_the_policy_discussion(tmp_path: Path) -> None:
    root = tmp_path / "news"
    text = "Staff review " * 2000 + "Participants' Views on Current Conditions " + WORDS * 200
    _put_doc(
        root, "fed", "USD", "minutes", T0 - timedelta(days=5), T0 - timedelta(days=5), text=text
    )
    (doc,) = c2.available_documents(root, T0)
    cut, is_cut = c2.excerpt(doc, 6000)
    assert is_cut and cut.startswith("Participants' Views") and len(cut) == 6000


# ------------------------------------------------------------------ series v2
def test_nothing_runs_before_activation(news: Path, tmp_path: Path) -> None:
    out = tmp_path / "ai"
    with pytest.raises(NotActivated):
        run_once_v2("daily", news, out, FakeJudge(), lambda: T0)
    activate(out, "claude-opus-5-5", T0)
    with pytest.raises(FileExistsError):
        activate(out, "claude-opus-5-5", T0)


def test_daily_v2_run_snapshot_and_v1_untouched(news: Path, tmp_path: Path) -> None:
    out = tmp_path / "ai"
    activate(out, "claude-opus-5-5", T0 - timedelta(days=1))
    judge = FakeJudge([_views(("EUR", "GBP", "JPY", "USD"))])
    res = run_daily_v2(news, out, judge, lambda: T0)
    assert res is not None and res.status == "ok"
    rec = res.record
    assert rec["series"] == "ai-ombra-v2" and rec["context_version"] == "ctx-v2"
    assert rec["prompt_sha"] == PROMPT_SHA
    for key in ("as_of", "context_built_at", "request_sent_at", "response_at", "written_at"):
        assert rec[key]
    snap = json.loads((out / rec["context_file"]).read_text(encoding="utf-8"))
    assert snap["user_message"] == judge.calls[0]  # exactly what the model read
    assert {s["id"] for s in snap["sources"]} == {s["id"] for s in rec["sources"]}
    assert not (out / "runs").exists()  # v1 series never written
    assert run_daily_v2(news, out, judge, lambda: T0 + timedelta(hours=1)) is None  # once a day


def test_bad_context_skips_without_calling_the_model(tmp_path: Path) -> None:
    root = tmp_path / "news"  # no calendar at all
    out = tmp_path / "ai"
    activate(out, "claude-opus-5-5", T0 - timedelta(days=1))
    judge = FakeJudge()
    res = run_once_v2("daily", root, out, judge, lambda: T0)
    assert res.status == "skipped_context" and judge.calls == []
    assert res.record["cost_usd"] == 0.0 and "calendario" in res.message
    assert (out / res.record["context_file"]).is_file()


def test_only_currencies_with_good_context_are_asked(news: Path, tmp_path: Path) -> None:
    out = tmp_path / "ai"
    activate(out, "claude-opus-5-5", T0 - timedelta(days=1))
    _put_doc(
        news,
        "ecb",
        "EUR",
        "decision",
        datetime(2026, 12, 4, 13, tzinfo=UTC),
        T0 - timedelta(hours=3),
        text="nav menu",
        problems=["testo quasi vuoto"],
    )
    judge = FakeJudge([_views(("GBP", "JPY", "USD"))])
    res = run_once_v2("daily", news, out, judge, lambda: T0)
    assert res.status == "ok" and res.record["currencies_asked"] == ["GBP", "JPY", "USD"]
    assert "Valute da giudicare: GBP, JPY, USD" in judge.calls[0]
    assert "EUR" in res.record["context_checks"]["failed"]


def test_events_only_after_series_start_and_once(news: Path, tmp_path: Path) -> None:
    out = tmp_path / "ai"
    start = T0 - timedelta(hours=10)
    activate(out, "claude-opus-5-5", start)
    # published before the start (retroactive) and inside the 36 h window: never judged
    _put_doc(
        news,
        "boe",
        "GBP",
        "decision",
        start - timedelta(hours=1),
        start,
        text="Bank Rate " + WORDS * 3,
        url="https://boe/old",
    )
    _put_doc(
        news,
        "ecb",
        "EUR",
        "decision",
        T0 - timedelta(hours=2),
        T0 - timedelta(hours=2),
        text="deposit facility " + WORDS * 3,
        url="https://ecb/new",
    )
    judge = FakeJudge([_views(("EUR",), surprise=0)])
    results = run_events_v2(news, out, judge, lambda: T0)
    assert [r.record["trigger_doc_url"] for r in results] == ["https://ecb/new"]
    assert results[0].status == "ok"
    assert "Decisione appena pubblicata: S" in judge.calls[0]
    assert run_events_v2(news, out, judge, lambda: T0 + timedelta(minutes=30)) == []


def test_spending_cap_counts_both_series(news: Path, tmp_path: Path) -> None:
    out = tmp_path / "ai"
    activate(out, "claude-opus-5-5", T0 - timedelta(days=1))
    AiStore(out).append({"cost_usd": 9.9, "written_at": T0.isoformat()}, T0)
    assert month_spend_all(out, T0) == pytest.approx(9.9)
    res = run_once_v2("daily", news, out, FakeJudge(), lambda: T0)
    assert res.status == "skipped" and "v1+v2" in res.message


def test_dashboard_shows_v2_once_active(news: Path, tmp_path: Path) -> None:
    out = tmp_path / "ai"
    AiStore(out).append(
        {
            "status": "ok",
            "kind": "daily",
            "as_of": T0.isoformat(),
            "judgements": [],
            "cost_usd": 0.5,
            "written_at": T0.isoformat(),
        },
        T0,
    )
    assert ai_context(out, T0)["series"] == "ai-ombra-v1"
    activate(out, "claude-opus-5-5", T0)
    run_once_v2("daily", news, out, FakeJudge([_views(("EUR", "GBP", "JPY", "USD"))]), lambda: T0)
    view = ai_context(out, T0)
    assert view["series"] == "ai-ombra-v2" and len(view["views"]) == 4
    assert view["spent"] == pytest.approx(0.5 + 0.1)
    assert series_root(out).is_dir()


def test_ecb_account_excerpt_starts_at_the_policy_stance(tmp_path: Path) -> None:
    root = tmp_path / "news"
    text = (
        "Governing Council’s discussion and monetary policy decisions. Economic analysis "
        + WORDS * 100
        + "Monetary policy stance and policy considerations. Members agreed "
        + WORDS * 100
    )
    _put_doc(
        root, "ecb", "EUR", "minutes", T0 - timedelta(days=5), T0 - timedelta(days=5), text=text
    )
    (doc,) = c2.available_documents(root, T0)
    cut, is_cut = c2.excerpt(doc, 6000)
    assert is_cut and cut.startswith("Monetary policy stance and policy considerations")


def test_fed_minutes_without_views_header_end_at_policy_actions(tmp_path: Path) -> None:
    root = tmp_path / "news"
    text = (
        "Staff review " * 2000
        + "policy discussion " * 300
        + "Committee Policy Actions "
        + "Attendance list " * 1000
    )
    _put_doc(
        root, "fed", "USD", "minutes", T0 - timedelta(days=5), T0 - timedelta(days=5), text=text
    )
    (doc,) = c2.available_documents(root, T0)
    cut, _ = c2.excerpt(doc, 6000)
    assert "policy discussion" in cut and cut.index("Committee Policy Actions") == 4500


def test_canonical_url_folds_double_slashes() -> None:
    assert (
        cbdocs.canonical_url("https://www.ecb.europa.eu//press/accounts/x.en.html")
        == "https://www.ecb.europa.eu/press/accounts/x.en.html"
    )
