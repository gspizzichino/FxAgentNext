"""Central bank documents, version 2: what a text is, when it was published, and its text.

``cb-text-v2`` records (written by :mod:`fxnext.news.centralbanks`) carry, besides the
text, everything the shadow AI needs to pick documents point in time:

- ``doc_type``: ``decision`` (rate decision / statement on monetary policy),
  ``press_conference``, ``minutes`` (Fed minutes, ECB account, BoJ summary of
  opinions), ``outlook`` (BoJ outlook, BoE report) or ``other``;
- ``published_at``: publication time from the bank's feed or page, UTC ISO 8601;
- ``doc_url``: canonical URL of the document actually read (for Fed minutes this is
  the minutes page linked from the press release);
- ``content_type`` (``html`` | ``pdf``), ``raw_sha256`` of the bytes downloaded and the
  ``extractor`` version, so that a text can be re-derived and compared.

``received_at`` stays the archive's own field: the time the PC had the bytes.

Text quality is judged by :func:`text_problems`, which never relies on length
alone: a short statement can be complete. See ``docs/M14-ai-ombra-v2.md``.
"""

from __future__ import annotations

import io
import re
import unicodedata
import urllib.parse
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

EXTRACTOR_VERSION = "cb-extract-v2"
RECORD_SCHEMA = "cb-text-v2"
MAX_TEXT_CHARS = 150_000  # ECB accounts exceed 60k: the policy part is at the end
DOC_TYPES = ("decision", "press_conference", "minutes", "outlook", "other")


# ---------------------------------------------------------------- identity and time
def canonical_url(url: str) -> str:
    """https, lower-case host, no fragment, no trailing spaces: one id per document."""

    parts = urllib.parse.urlsplit(url.strip())
    scheme = "https" if parts.scheme in ("http", "https", "") else parts.scheme
    path = re.sub(r"/{2,}", "/", parts.path)  # the ECB feed writes ".eu//press/..."
    return urllib.parse.urlunsplit((scheme, (parts.hostname or "").lower(), path, parts.query, ""))


def published_at(value: str) -> datetime | None:
    """Publication time from a feed or a page (RFC 822 or ISO 8601), in UTC."""

    value = (value or "").strip()
    if not value:
        return None
    try:
        at = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        try:
            at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(UTC)


# ---------------------------------------------------------------- what a document is
def classify(bank: str, title: str, url: str) -> str | None:
    """Document type of a feed item, or ``None`` when it is not monetary policy.

    Titles alone are not enough: the ECB titles its accounts "Meeting of 28-29
    October 2026", so the URL path is used as well.
    """

    low = " ".join(title.lower().split())
    path = urllib.parse.urlsplit(url).path.lower()
    if bank == "fed":
        if "fomc statement" in low:
            return "decision"
        if low.startswith("minutes of the federal open market committee"):
            return "minutes"
        return None
    if bank == "ecb":
        if "/press/accounts/" in path:
            return "minutes"
        if "/press/press_conference/monetary-policy-statement/" in path or low.startswith(
            "monetary policy statement"
        ):
            return "press_conference"
        if re.search(r"/ecb\.mp\d{6}", path) or low.startswith("monetary policy decision"):
            return "decision"
        if "account of the monetary policy meeting" in low:
            return "minutes"
        return None
    if bank == "boe":
        if "/monetary-policy-summary-and-minutes/" in path or (
            "monetary policy summary" in low and "bank rate" in low
        ):
            return "decision"
        if "/monetary-policy-report/" in path or low.startswith("monetary policy report"):
            return "outlook"
        return None
    if bank == "boj":
        # the full text and the highlights repeat "The Bank's View": keep that one only
        if low.startswith("highlights of") or "full text" in low:
            return None
        # "(Reference) ..." is the attachment of a decision, not the decision itself
        if low.startswith("(reference)"):
            return None
        if "statement on monetary policy" in low:
            return "decision"
        # when the policy rate changes the BoJ titles its statement differently
        # (e.g. 18/12/2026: "Change in the Guideline for Money Market Operations")
        if "guideline for money market operations" in low:
            return "decision"
        if "summary of opinions at the monetary policy meeting" in low:
            return "minutes"
        if "outlook for economic activity and prices" in low:
            return "outlook"
        return None
    return None


# ---------------------------------------------------------------- text extraction
class _Html(HTMLParser):
    SKIP = frozenset({"script", "style", "nav", "header", "footer", "noscript", "svg", "form"})
    BLOCK = frozenset(
        {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "tr", "section", "table"}
    )
    MAIN_IDS = frozenset({"article", "content", "contents", "main", "main-content", "maincontent"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.all: list[str] = []
        self.main: list[str] = []
        self.skip = 0
        self.stack: list[tuple[str, bool]] = []  # (tag, opened a main region)
        self.in_main = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("br", "img", "meta", "link", "input", "hr"):
            if tag == "br":
                self._add("\n")
            return
        a = dict(attrs)
        main = tag in ("main", "article") or (a.get("id") or "").lower() in self.MAIN_IDS
        self.stack.append((tag, main))
        if main:
            self.in_main += 1
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self._add("\n")

    def handle_endtag(self, tag: str) -> None:
        while self.stack:
            t, main = self.stack.pop()
            if main:
                self.in_main -= 1
            if t in self.SKIP and self.skip:
                self.skip -= 1
            if t == tag:
                break
        if tag in self.BLOCK:
            self._add("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self._add(data)

    def _add(self, s: str) -> None:
        self.all.append(s)
        if self.in_main:
            self.main.append(s)


def _tidy(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.replace("﻿", "").splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def html_main_text(body: bytes) -> str:
    """Text of the page's main region (``<main>``, ``<article>``, ``#article``...).

    Falls back to the whole page when no main region has real text, so that an
    unknown layout loses site chrome filtering, never content.
    """

    parser = _Html()
    parser.feed(body.decode("utf-8", errors="replace"))
    parser.close()
    main = _tidy("".join(parser.main))
    whole = _tidy("".join(parser.all))
    text = main if len(re.findall(r"[A-Za-z]{3,}", main)) >= 40 else whole
    return text[:MAX_TEXT_CHARS]


def is_pdf(body: bytes) -> bool:
    return body.lstrip()[:5] == b"%PDF-"


def pdf_text(body: bytes) -> str:
    """Text of a PDF with ``pypdf`` (extra ``ai``). Raises ``RuntimeError`` if unreadable."""

    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - depends on the extra
        raise RuntimeError("pypdf non installato (uv pip install 'fxnext[ai]')") from exc
    try:
        reader = PdfReader(io.BytesIO(body))
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:  # noqa: BLE001 - pypdf raises many types on bad files
        raise RuntimeError(f"PDF illeggibile: {type(exc).__name__}") from None
    # pypdf keeps hard line breaks of the layout: join wrapped lines, keep paragraphs
    text = "\n".join(pages)
    text = re.sub(r"-\n(?=[a-z])", "", text)
    text = re.sub(r"(?<![.:;\n])\n(?!\n)", " ", text)
    return _tidy(text)[:MAX_TEXT_CHARS]


def extract(body: bytes) -> tuple[str, str]:
    """(content_type, text) of a downloaded document."""

    if is_pdf(body):
        return "pdf", pdf_text(body)
    return "html", html_main_text(body)


FED_MINUTES_LINK = re.compile(r'href="(/monetarypolicy/fomcminutes\d{8}\.htm)"', re.I)


def fed_minutes_link(press_release: bytes, base: str) -> str | None:
    """The full minutes page linked from a Fed press release, if any."""

    m = FED_MINUTES_LINK.search(press_release.decode("utf-8", errors="replace"))
    return urllib.parse.urljoin(base, m.group(1)) if m else None


# ---------------------------------------------------------------- quality of a text
# Words that a real text of that kind contains (lower case). One is enough: they test
# that the extractor kept the policy content, not how long the text is.
CONTENT_MARKERS: dict[str, dict[str, tuple[str, ...]]] = {
    "fed": {
        "decision": ("federal funds rate",),
        "minutes": ("federal funds rate", "participants"),
    },
    "ecb": {
        "decision": ("deposit facility", "key ecb interest rates", "interest rates"),
        "press_conference": ("interest rates", "inflation"),
        "minutes": ("governing council", "inflation"),
    },
    "boe": {
        "decision": ("bank rate",),
        "outlook": ("bank rate", "inflation"),
    },
    "boj": {
        "decision": ("policy interest rate", "uncollateralized overnight call rate"),
        "minutes": ("policy", "inflation"),
        "outlook": ("inflation", "prices"),
    },
}
MIN_CHARS = 200  # floor against empty pages only; never the main quality test


def text_problems(bank: str, doc_type: str, text: str) -> list[str]:
    """Why a text is not usable (empty list = usable).

    Checks: binary or PDF bytes left in the text, unprintable characters, replacement
    characters from a wrong encoding, share of real words, and at least one content
    marker of that kind of document. Length is only a floor against empty pages.
    """

    problems: list[str] = []
    if not text.strip():
        return ["testo vuoto"]
    head = text[:2000]
    if "%PDF-" in head or "endobj" in head or "/FlateDecode" in head:
        problems.append("contiene byte PDF non estratti")
    printable = sum(1 for c in text if c.isprintable() or c in "\n\t")
    if printable / len(text) < 0.98:
        problems.append(f"caratteri non stampabili {1 - printable / len(text):.1%}")
    bad = text.count("�")
    if bad / len(text) > 0.001:
        problems.append(f"caratteri sostituiti per codifica errata: {bad}")
    tokens = text.split()
    words = [t for t in tokens if re.fullmatch(r"[A-Za-z][A-Za-z'’\-]*[.,;:]?", t)]
    if tokens and len(words) / len(tokens) < 0.55:
        problems.append(f"poche parole riconoscibili ({len(words) / len(tokens):.0%})")
    if len(text) < MIN_CHARS:
        problems.append(f"testo quasi vuoto ({len(text)} caratteri)")
    low = unicodedata.normalize("NFKC", text).lower()
    markers = CONTENT_MARKERS.get(bank, {}).get(doc_type, ())
    if markers and not any(m in low for m in markers):
        problems.append("manca il contenuto atteso (" + " / ".join(markers) + ")")
    return problems


def normalized_sha256(text: str) -> str:
    """Hash of the text with whitespace folded: the same document read twice matches."""

    import hashlib

    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


__all__ = [
    "CONTENT_MARKERS",
    "DOC_TYPES",
    "EXTRACTOR_VERSION",
    "RECORD_SCHEMA",
    "canonical_url",
    "classify",
    "extract",
    "fed_minutes_link",
    "html_main_text",
    "is_pdf",
    "normalized_sha256",
    "pdf_text",
    "published_at",
    "text_problems",
]
