"""Central bank documents, archive version 2 (``cb-text-v2``), for ai-ombra-v2.

Version 1 (:func:`fxnext.news.centralbanks.archive_banks`, source ``cb-text``) is
kept as it is: its records are the archived context of ai-ombra-v1. Version 2
fixes what the review of 2026-12-08 found in it:

- every record says what the document is (``doc_type``) and when the bank
  published it (``published_at``), next to the time the PC received it
  (``received_at``, the archive's own field);
- BoJ PDFs are turned into text (v1 stored the raw PDF bytes);
- Fed minutes are the minutes themselves, not the press release that links them;
- ECB decisions, press conferences and accounts are found on the ECB's own
  yearly index pages, because its press feed keeps only the last 15 items;
- one document has one canonical URL; reading it again with a different text
  writes a new ``version`` of it, never a rewrite;
- the raw bytes are kept, content addressed, in ``cb-raw/`` so any text can be
  re-derived and checked;
- each text is checked (:func:`fxnext.news.cbdocs.text_problems`) and the problems
  are stored with it: the AI context decides what to do with them.

Only the banks' own hosts are contacted, at low frequency.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fxnext.news import cbdocs
from fxnext.news.archive import Fetcher, Snapshot, SourceError, store
from fxnext.news.centralbanks import BANKS, parse_feed

SOURCE = "cb-text-v2"
RAW_FOLDER = "cb-raw"
ECB_INDEX_EVERY = timedelta(hours=2)
RETRY_AFTER = timedelta(hours=6)
ECB_INDEX_LOOKBACK = timedelta(days=120)
# ECB yearly lists (the index pages load them with JavaScript)
ECB_INDEXES = (
    "https://www.ecb.europa.eu/press/govcdec/mopo/{year}/html/index_include.en.html",
    "https://www.ecb.europa.eu/press/press_conference/monetary-policy-statement/{year}/html/index_include.en.html",
)
ECB_DOC_LINK = re.compile(
    r'href="((?:https://www\.ecb\.europa\.eu)?/press/[a-z_/\-]+/(?:\d{4}/)?html/'
    r'ecb\.(mp|is|mg)(\d{6})~[0-9a-f]+\.en\.html)"',
    re.I,
)
ECB_TITLES = {
    "mp": "Monetary policy decisions",
    "is": "Monetary policy statement",
    "mg": "Account of the monetary policy meeting",
}


@dataclass(frozen=True)
class Candidate:
    """A document to read: from a feed, an ECB index page or the v1 archive."""

    bank: str
    title: str
    url: str
    published: str  # as given by the source
    found_via: str  # feed | ecb-index | v1-archive | feed-archive
    published_precision: str = "second"  # second | day


# ---------------------------------------------------------------- reading the archive
def _records(root: Path, source: str) -> Iterator[dict[str, Any]]:
    folder = root / source
    if not folder.is_dir():
        return
    for path in sorted(folder.glob("*/*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                yield rec


def known_documents(root: Path) -> dict[str, dict[str, Any]]:
    """Last good v2 record per canonical URL (document URL and feed URL both point to it)."""

    out: dict[str, dict[str, Any]] = {}
    for rec in _records(root, SOURCE):
        body = rec.get("body")
        if rec.get("http_status") != 200 or not isinstance(body, dict):
            continue
        for key in (body.get("doc_url"), body.get("source_url")):
            if key:
                out[cbdocs.canonical_url(str(key))] = rec
    return out


def recent_failures(root: Path, now: datetime) -> set[str]:
    """URLs whose last download failed less than ``RETRY_AFTER`` ago: not asked again yet."""

    out: set[str] = set()
    for rec in _records(root, SOURCE):
        body = rec.get("body")
        if rec.get("http_status") == 200 or not isinstance(body, dict):
            continue
        try:
            at = datetime.fromisoformat(str(rec.get("received_at")))
        except ValueError:
            continue
        if now - at < RETRY_AFTER:
            out.add(str(body.get("source_url")))
    return out


def v1_candidates(root: Path) -> list[Candidate]:
    """Documents the v1 archive knew, to read again with the v2 extractor."""

    seen: dict[str, Candidate] = {}
    for rec in _records(root, "cb-text"):
        body = rec.get("body")
        if rec.get("http_status") != 200 or not isinstance(body, dict):
            continue
        url = cbdocs.canonical_url(str(rec.get("url", "")))
        seen[url] = Candidate(
            str(body.get("bank")),
            str(body.get("title", "")),
            url,
            str(body.get("published", "")),
            "v1-archive",
        )
    return list(seen.values())


def feed_history_candidates(root: Path, banks: tuple[str, ...], since: datetime) -> list[Candidate]:
    """Items of the feed snapshots already archived (``cb-feed-<bank>``) since ``since``.

    For documents the classification used to miss and that the live feed no longer
    lists: the item is taken from what we received at the time, the document is read now.
    """

    out: list[Candidate] = []
    for code in banks:
        bank = BANKS[code]
        for rec in _records(root, f"cb-feed-{code}"):
            if rec.get("http_status") != 200 or not isinstance(rec.get("body"), str):
                continue
            try:
                at = datetime.fromisoformat(str(rec.get("received_at")))
            except ValueError:
                continue
            if at < since:
                continue
            for item in parse_feed(bank, str(rec["body"]).encode("utf-8")):
                out.append(Candidate(code, item.title, item.url, item.published, "feed-archive"))
    return out


# ---------------------------------------------------------------- ECB index pages
def ecb_index_candidates(body: bytes, base: str, since: datetime) -> list[Candidate]:
    """Decisions (mp), statements (is) and accounts (mg) listed on an ECB index page.

    The date in the file name is the publication date (accounts: the day they were
    published, about four weeks after the meeting). Its time of day is unknown, so
    the record says ``published_precision = day``.
    """

    out: dict[str, Candidate] = {}
    for m in ECB_DOC_LINK.finditer(body.decode("utf-8", errors="replace")):
        href, kind, ymd = m.group(1), m.group(2).lower(), m.group(3)
        try:
            day = datetime.strptime(ymd, "%y%m%d").replace(tzinfo=UTC)
        except ValueError:
            continue
        if day < since:
            continue
        url = cbdocs.canonical_url(urllib.parse.urljoin(base, href))
        out[url] = Candidate(
            "ecb", ECB_TITLES[kind], url, day.date().isoformat(), "ecb-index", "day"
        )
    return list(out.values())


def _ecb_index_due(root: Path, now: datetime) -> bool:
    mark = root / SOURCE / ".ecb-index-checked"
    try:
        last = datetime.fromisoformat(mark.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return True
    return now - last >= ECB_INDEX_EVERY


def _ecb_index_mark(root: Path, now: datetime) -> None:
    mark = root / SOURCE / ".ecb-index-checked"
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text(now.astimezone(UTC).isoformat(), encoding="utf-8")


# ---------------------------------------------------------------- one document
def _save_raw(root: Path, body: bytes, content_type: str) -> str:
    import hashlib

    sha = hashlib.sha256(body).hexdigest()
    path = root / RAW_FOLDER / sha[:2] / f"{sha}.{'pdf' if content_type == 'pdf' else 'html'}"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(body)
        tmp.replace(path)
    return sha


def read_document(
    root: Path,
    get: Fetcher,
    cand: Candidate,
    doc_type: str,
    now: datetime,
    previous: dict[str, Any] | None,
) -> tuple[str, dict[str, Any] | None]:
    """Download, extract, check and store one document. Returns (outcome, record body)."""

    bank = BANKS[cand.bank]
    source_url = cbdocs.canonical_url(cand.url)
    status, page = get(source_url)
    doc_url = source_url
    if status == 200 and cand.bank == "fed" and doc_type == "minutes":
        link = cbdocs.fed_minutes_link(page, source_url)
        if link is None:
            status = 0  # the press release no longer links the minutes: retry later
        else:
            doc_url = cbdocs.canonical_url(link)
            status, page = get(doc_url)
    if status != 200:
        body: dict[str, Any] = {
            "schema": cbdocs.RECORD_SCHEMA,
            "bank": cand.bank,
            "title": cand.title,
            "doc_type": doc_type,
            "source_url": source_url,
            "doc_url": doc_url,
            "error": f"HTTP {status}" if status else "link alle minute non trovato",
        }
        payload = json.dumps(body, ensure_ascii=False, sort_keys=True).encode()
        store(root, Snapshot(SOURCE, doc_url, status or 404, payload), now)
        return f"HTTP {status}", None
    try:
        content_type, text = cbdocs.extract(page)
        problems = cbdocs.text_problems(cand.bank, doc_type, text)
    except RuntimeError as exc:
        content_type, text, problems = "pdf", "", [str(exc)]
    published = cbdocs.published_at(cand.published)
    text_sha = cbdocs.normalized_sha256(text)
    if previous is not None and previous.get("text_sha256") == text_sha:
        return "unchanged", None
    version = 1 if previous is None else int(previous.get("version", 1)) + 1
    body = {
        "schema": cbdocs.RECORD_SCHEMA,
        "extractor": cbdocs.EXTRACTOR_VERSION,
        "bank": cand.bank,
        "currency": bank.currency,
        "title": cand.title,
        "doc_type": doc_type,
        "published_at": published.isoformat() if published else None,
        "published_raw": cand.published,
        "published_precision": cand.published_precision,
        "found_via": cand.found_via,
        "source_url": source_url,
        "doc_url": doc_url,
        "content_type": content_type,
        "raw_sha256": _save_raw(root, page, content_type),
        "text_sha256": text_sha,
        "text_chars": len(text),
        "truncated": len(text) >= cbdocs.MAX_TEXT_CHARS,
        "version": version,
        "problems": problems,
        "text": text,
    }
    payload = json.dumps(body, ensure_ascii=False, sort_keys=True).encode()
    store(root, Snapshot(SOURCE, doc_url, 200, payload), now)
    return ("saved" if not problems else "saved with problems"), body


# ---------------------------------------------------------------- one run
def archive_banks_v2(
    root: Path,
    get: Fetcher,
    now: Callable[[], datetime],
    banks: tuple[str, ...] = tuple(BANKS),
    *,
    refetch_known: bool = False,
    feeds: dict[str, bytes] | None = None,
    feed_history_since: datetime | None = None,
) -> dict[str, str]:
    """Read the new monetary policy documents of each bank. Outcome per bank.

    ``feeds`` lets the caller pass the feed bodies it has just stored (v1 run),
    so a feed is downloaded once per run. ``refetch_known`` reads again, with the
    v2 extractor, every document the v1 archive knew (one-off backfill).
    ``feed_history_since`` also looks at the feed snapshots archived since then, for
    documents the live feed no longer lists (one-off recovery).
    """

    known = known_documents(root)
    at = now()
    failed = recent_failures(root, at)
    cands: dict[str, list[Candidate]] = {code: [] for code in banks}
    out: dict[str, str] = {}
    for code in banks:
        bank = BANKS[code]
        try:
            body = (feeds or {}).get(code)
            if body is None:
                status, body = get(bank.feed)
                if status != 200:
                    out[code] = f"error: HTTP {status} sul feed"
                    continue
            cands[code] += [
                Candidate(code, i.title, i.url, i.published, "feed") for i in parse_feed(bank, body)
            ]
        except SourceError as exc:
            out[code] = f"error: {exc}"
    if "ecb" in banks and "ecb" not in out and (refetch_known or _ecb_index_due(root, at)):
        years = sorted({at.year, (at - ECB_INDEX_LOOKBACK).year})
        try:
            for year in years:
                for pattern in ECB_INDEXES:
                    url = pattern.format(year=year)
                    status, page = get(url)
                    if status == 200:
                        cands["ecb"] += ecb_index_candidates(page, url, at - ECB_INDEX_LOOKBACK)
            _ecb_index_mark(root, at)
        except SourceError as exc:
            out["ecb"] = f"error: indice BCE {exc}"
    if feed_history_since is not None:
        for cand in feed_history_candidates(root, banks, feed_history_since):
            if cand.bank in cands and cand.bank not in out:
                cands[cand.bank].append(cand)
    if refetch_known:
        for cand in v1_candidates(root):
            if cand.bank in cands:
                cands[cand.bank].append(cand)
    for code in banks:
        if code in out:
            continue
        bank = BANKS[code]
        counts: dict[str, int] = {}
        done: set[str] = set()
        try:
            for cand in cands[code]:
                url = cbdocs.canonical_url(cand.url)
                host = urllib.parse.urlsplit(url).hostname or ""
                doc_type = cbdocs.classify(code, cand.title, url)
                if host not in bank.hosts or doc_type is None or url in done:
                    continue
                done.add(url)
                previous = known.get(url)
                if (previous is not None and not refetch_known) or url in failed:
                    continue
                prev_body = previous.get("body") if previous else None
                outcome, rec = read_document(
                    root,
                    get,
                    cand,
                    doc_type,
                    now(),
                    prev_body if isinstance(prev_body, dict) else None,
                )
                counts[outcome] = counts.get(outcome, 0) + 1
                if rec is not None:
                    fake = {"http_status": 200, "body": rec}
                    known[url] = known[str(rec["doc_url"])] = fake
            shown = {k: v for k, v in counts.items() if k != "unchanged"}
            out[code] = ", ".join(f"{k} {v}" for k, v in sorted(shown.items())) or "unchanged"
        except SourceError as exc:
            out[code] = f"error: {exc}"
    return out


__all__ = [
    "SOURCE",
    "Candidate",
    "archive_banks_v2",
    "ecb_index_candidates",
    "feed_history_candidates",
    "known_documents",
    "read_document",
    "recent_failures",
    "v1_candidates",
]
