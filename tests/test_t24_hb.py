"""T24: H-B (hb-cbcomm-002; 001 archived), implementation of the protocol. No network,
no real model: a fake judge. Section 10, point 1 of the pre-registration."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from fxnext.ai.hb import ARCHIVED, EXPERIMENT_ID, FROZEN_DOC_SHA
from fxnext.ai.hb import evaluate as ev
from fxnext.ai.hb.benchmarks import counts, decided_rate, net_tone, rate_expectation
from fxnext.ai.hb.collaudo import (
    FIXTURES,
    QUOTA,
    TRUNCATED,
    check_ok,
    fixture_ok,
    fixture_pair,
    quote_summary,
    repeatability,
    select_pairs,
    to_pair,
)
from fxnext.ai.hb.collect import NO_TIME, primary_exclusion, run_events
from fxnext.ai.hb.events import build_events, previous_event, ready
from fxnext.ai.hb.measure import Pair, check_components, folder, measure, month_spend_shared
from fxnext.ai.hb.prompt import COMPONENTS, PROMPT_SHA, SYSTEM_PROMPT, prompt_sha
from fxnext.ai.hb.returns import basket_return, window_return
from fxnext.ai.judge import RawAnswer
from fxnext.ai.store import AiStore
from fxnext.news import cbdocs
from fxnext.news.archive import Snapshot, store

DOCS = Path(__file__).resolve().parents[1] / "docs"
DOC_001 = DOCS / "M15-prereg-hb-cbcomm-001-congelato.md"
DOC = DOCS / "M15-prereg-hb-cbcomm-002.md"
PROMPT_SHA_002 = "12a7b23b07cb612e747ad610bed9e62a6a46ad03e6137e427f84b2e8f5b0e63e"
T0 = datetime(2026, 12, 9, 12, tzinfo=UTC)


def _appendix(text: str) -> str:
    start = text.index("```\n", text.index("Appendice A")) + 4
    return text[start : text.index("\n```", start)]


# ------------------------------------------------------------------ frozen material
def test_archived_001_document_is_unchanged() -> None:
    assert EXPERIMENT_ID == "hb-cbcomm-002"
    body = DOC_001.read_bytes()
    assert hashlib.sha256(body).hexdigest() == FROZEN_DOC_SHA == ARCHIVED["hb-cbcomm-001"][0]
    assert _appendix(body.decode("utf-8")) != SYSTEM_PROMPT  # 002 has its own prompt


FROZEN_DOC_SHA_002 = "8de8d83951b06a7cf8c6832f5c67c50e06dde5f37edc70d23179a977ab872c73"


def test_002_document_is_frozen() -> None:
    body = DOC.read_bytes()
    assert b"\r\n" not in body  # hashed with LF on every platform (.gitattributes)
    assert hashlib.sha256(body).hexdigest() == FROZEN_DOC_SHA_002
    deposited = (DOCS / "M15-prereg-hb-cbcomm-002.md.sha256").read_text(encoding="utf-8")
    assert deposited.split()[0] == FROZEN_DOC_SHA_002
    assert body.decode("utf-8").startswith(
        "# hb-cbcomm-002 — Specifica e pre-registrazione CONGELATA"
    )
    assert PROMPT_SHA == PROMPT_SHA_002  # prompt unchanged by the freeze


def test_002_prompt_is_the_document_appendix() -> None:
    assert _appendix(DOC.read_text(encoding="utf-8")) == SYSTEM_PROMPT  # byte for byte
    assert prompt_sha() == PROMPT_SHA == PROMPT_SHA_002
    assert ARCHIVED["hb-cbcomm-001"][1] != PROMPT_SHA


def test_schema_matches_appendix_a_and_api_union_limit() -> None:
    """Appendix A: {value: int|null, direction?: int, reason_if_null: str|null, quotes}.

    The API accepts at most 16 parameters with unions (anyOf or type arrays).
    """
    from fxnext.ai.hb.prompt import answer_schema

    schema = answer_schema()
    unions = 0
    for name in COMPONENTS:
        comp = schema["properties"][name]
        assert comp["additionalProperties"] is False
        assert set(comp["required"]) == {
            "value",
            "reason_if_null",
            "quotes_current",
            "quotes_previous",
        }
        direction = comp["properties"]["direction"]
        assert direction == {"type": "integer", "enum": [-1, 0, 1]}  # optional, never null
        unions += sum(1 for p in comp["properties"].values() if "anyOf" in p)
    assert unions == 12 <= 16


# ------------------------------------------------------------------ components and quotes
CUR = (
    "The Committee decided to keep the rate at 4 percent. "
    "It expects to keep rates higher for longer."
)
PREV = "The Committee decided to keep the rate at 4 percent. Further cuts may be appropriate."
PAIR = Pair("p", "fed", "decision", CUR, PREV, "")


def _comp(
    value: Any,
    qc: list[str] | None = None,
    qp: list[str] | None = None,
    reason: str | None = None,
    direction: int | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "value": value,
        "reason_if_null": reason,
        "quotes_current": qc or [],
        "quotes_previous": qp or [],
    }
    if direction is not None:
        out["direction"] = direction
    return out


def _answer(**over: Any) -> dict[str, Any]:
    base = {name: _comp(None, reason="not in text") for name in COMPONENTS}
    base.update(over)
    return base


def test_quotes_must_be_in_the_texts_and_abstention_is_not_zero() -> None:
    ans = _answer(
        forward_guidance_change=_comp(
            1, ["expects to keep  rates higher\nfor longer"], ["Further cuts may be appropriate"]
        ),
        tone_change=_comp(1, ["higher for longer"], ["cuts will happen soon"]),
        tone_level=_comp(1, []),
        dissent=_comp(0, ["The Committee decided"]),
        uncertainty=_comp(None, reason=""),
    )
    out = check_components(ans, PAIR)
    assert out["forward_guidance_change"]["status"] == "valid"  # whitespace folded
    assert out["tone_change"]["status"] == "invalid"  # previous quote invented
    assert out["tone_change"]["quotes_invalidate"] and out["tone_change"]["quotes_found"] == 1
    assert out["tone_level"]["status"] == "invalid"  # no quote
    assert out["dissent"]["status"] == "invalid"  # dissent needs a direction
    assert out["uncertainty"]["status"] == "invalid"  # abstention without reason
    assert out["surprise_vs_expectations"]["status"] == "abstained"
    assert out["surprise_vs_expectations"]["value"] is None


def test_every_quote_is_checked_and_dissent_rules() -> None:
    ans = _answer(
        # abstention with an invented quote: checked too, and not an abstention
        surprise_vs_expectations=_comp(None, ["invented"], reason="no forecast"),
        dissent=_comp(0, ["keep the rate at 4 percent"], direction=1),
        uncertainty=_comp(1, ["keep the rate"], direction=None),
    )
    out = check_components(ans, PAIR)
    assert out["surprise_vs_expectations"]["status"] == "invalid"
    assert out["surprise_vs_expectations"]["quotes_checked"] == 1
    assert out["dissent"]["status"] == "invalid"  # 0 needs direction 0
    ok = check_components(_answer(dissent=_comp(0, ["keep the rate"], direction=0)), PAIR)
    assert ok["dissent"]["status"] == "valid" and ok["dissent"]["value"] == 0
    missing = check_components(_answer(dissent=_comp(None, reason="vote not reported")), PAIR)
    assert missing["dissent"]["status"] == "abstained"  # missing, never 0
    assert out["uncertainty"]["status"] == "valid"  # direction only for dissent


class FakeJudge:
    model = "claude-opus-5-5"

    def __init__(self, answers: list[Any]) -> None:
        self.answers = answers
        self.calls: list[tuple[str, str]] = []

    def ask(self, system: str, user: str, schema: dict[str, Any]) -> RawAnswer:
        self.calls.append((system, user))
        a = self.answers.pop(0)
        return RawAnswer(
            a if isinstance(a, str) else json.dumps(a), self.model, 10_000, 800, "end_turn"
        )


def test_measure_archives_input_output_hashes_and_cost(tmp_path: Path) -> None:
    ans = _answer(
        forward_guidance_change=_comp(1, ["higher for longer"], ["Further cuts may be appropriate"])
    )
    judge = FakeJudge([ans, "not json"])
    rec = measure(PAIR, tmp_path, judge, lambda: T0, "repeat")
    assert rec["status"] == "ok" and rec["prompt_sha"] == PROMPT_SHA_002
    assert rec["experiment"] == "hb-cbcomm-002" and folder(tmp_path).name == "hb-cbcomm-002"
    assert judge.calls[0][0] == SYSTEM_PROMPT and "## CURRENT communication" in judge.calls[0][1]
    saved = json.loads((tmp_path / rec["input_file"]).read_text(encoding="utf-8"))
    assert saved["raw_output"] == json.dumps(ans) and CUR in saved["user_message"]
    for key in ("processing_started_at", "response_at", "available_at", "schema_sha"):
        assert rec[key]
    assert rec["cost_usd"] > 0
    bad = measure(PAIR, tmp_path, judge, lambda: T0, "repeat")
    assert bad["status"] == "failed" and bad["cost_usd"] > 0  # tokens spent anyway
    assert len(list(AiStore(folder(tmp_path)).records())) == 2


def test_budget_is_shared_with_the_shadow_ai(tmp_path: Path) -> None:
    AiStore(tmp_path).append({"cost_usd": 6.0, "written_at": T0.isoformat()}, T0)
    AiStore(tmp_path / "ai-ombra-v2").append({"cost_usd": 3.95, "written_at": T0.isoformat()}, T0)
    assert month_spend_shared(tmp_path, T0) == pytest.approx(9.95)
    rec = measure(PAIR, tmp_path, FakeJudge([]), lambda: T0, "repeat")
    assert rec["status"] == "skipped"
    from fxnext.ai.run_v2 import month_spend_all

    AiStore(folder(tmp_path)).append({"cost_usd": 0.5, "written_at": T0.isoformat()}, T0)
    old = tmp_path / "hb-cbcomm-001"  # the archived 001 test was paid this month too
    AiStore(old).append({"cost_usd": 0.25, "written_at": T0.isoformat()}, T0)
    assert month_spend_all(tmp_path, T0) == pytest.approx(10.7)  # M7 sees every H-B id
    assert month_spend_shared(tmp_path, T0) == pytest.approx(10.7)


# ------------------------------------------------------------------ events
def _doc(
    root: Path,
    bank: str,
    ccy: str,
    doc_type: str,
    pub: datetime,
    text: str,
    precision: str = "second",
    url: str | None = None,
) -> None:
    url = url or f"https://x/{bank}/{doc_type}/{pub:%Y%m%d%H%M}"
    body = {
        "schema": cbdocs.RECORD_SCHEMA,
        "bank": bank,
        "currency": ccy,
        "title": doc_type,
        "doc_type": doc_type,
        "published_at": pub.isoformat(),
        "published_precision": precision,
        "doc_url": url,
        "source_url": url,
        "version": 1,
        "problems": [],
        "text": text,
    }
    store(
        root,
        Snapshot("cb-text-v2", url, 200, json.dumps(body).encode()),
        pub + timedelta(minutes=5),
    )


def test_event_ids_joins_and_previous(tmp_path: Path) -> None:
    root = tmp_path / "news"
    _doc(root, "fed", "USD", "decision", datetime(2026, 10, 28, 18, tzinfo=UTC), "fed oct")
    _doc(root, "fed", "USD", "decision", datetime(2026, 12, 10, 19, tzinfo=UTC), "fed dec")
    _doc(root, "boj", "JPY", "decision", datetime(2026, 10, 30, 3, 30, tzinfo=UTC), "boj")
    _doc(root, "boj", "JPY", "outlook", datetime(2026, 10, 30, 4, tzinfo=UTC), "outlook")
    dec = datetime(2026, 12, 17, 13, 15, tzinfo=UTC)
    _doc(root, "ecb", "EUR", "decision", dec, "ecb decision")
    _doc(root, "ecb", "EUR", "press_conference", dec + timedelta(minutes=30), "ecb statement")
    events = build_events(root, datetime(2026, 12, 18, tzinfo=UTC))
    ids = [e.event_id for e in events]
    assert "fed-decision-2026-10-28" in ids and "boj-decision-2026-10-30" in ids
    boj = next(e for e in events if e.bank == "boj")
    assert [d.doc_type for d in boj.docs] == ["decision", "outlook"]  # one release
    ecb = next(e for e in events if e.bank == "ecb")
    assert [d.doc_type for d in ecb.docs] == ["decision", "press_conference"]
    fed_dec = next(e for e in events if e.event_id == "fed-decision-2026-12-10")
    prev = previous_event(events, fed_dec)
    assert prev is not None and prev.event_id == "fed-decision-2026-10-28"
    assert previous_event(events, ecb) is None  # not applicable, never zero


def test_ecb_decision_waits_for_its_statement(tmp_path: Path) -> None:
    root = tmp_path / "news"
    dec = datetime(2026, 12, 17, 13, 15, tzinfo=UTC)
    _doc(root, "ecb", "EUR", "decision", dec, "ecb decision")
    (e,) = build_events(root, dec + timedelta(minutes=10))
    assert not ready(e, dec + timedelta(minutes=30))
    assert ready(e, dec + timedelta(minutes=91)) and e.notes == ("statement BCE non disponibile",)


# ------------------------------------------------------------------ benchmarks
def test_dictionary_counts_and_net_tone() -> None:
    h, d = counts("Inflation is higher than expected. Lower oil prices weighed on growth.")
    assert (h, d) == (1, 1)  # "oil prices" counted once, "growth" has no adjective near
    assert net_tone("Inflation is higher. Wages are stronger.") == pytest.approx(math.log(3))
    assert net_tone("") == 0.0


def test_rate_forecast_is_the_one_archived_before_publication(tmp_path: Path) -> None:
    root = tmp_path / "news"
    pub = datetime(2026, 12, 10, 19, tzinfo=UTC)

    def cal(at: datetime, forecast: str, actual: str = "") -> None:
        ev_ = [
            {
                "country": "USD",
                "title": "Federal Funds Rate",
                "date": pub.isoformat(),
                "forecast": forecast,
                "actual": actual,
            }
        ]
        store(root, Snapshot("calendar", "u", 200, json.dumps(ev_).encode()), at)

    cal(pub - timedelta(days=2), "3.75%")
    cal(pub - timedelta(hours=1), "3.50%")
    cal(pub + timedelta(minutes=30), "3.25%", "3.25%")  # after publication: ignored
    text = (
        "The Committee decided to maintain the target range for the federal funds rate "
        "at 3-1/2 to 3-3/4 percent."
    )
    exp = rate_expectation(root, "USD", pub, text)
    assert exp.forecast == 3.5 and exp.actual == 3.75 and exp.surprise_bp == pytest.approx(25)
    assert exp.actual_source == "text"
    assert rate_expectation(root, "USD", pub).actual is None  # no actual from the calendar


def test_boj_forecast_written_with_less_than_is_read_as_the_number(tmp_path: Path) -> None:
    # the calendar wrote "<1.50%" for the BoJ of 18/12/2026 (decision 3 of 29/12/2026)
    root = tmp_path / "news"
    pub = datetime(2026, 12, 18, 2, 53, tzinfo=UTC)
    ev_ = [
        {
            "country": "JPY",
            "title": "BOJ Policy Rate",
            "date": "2026-12-17T21:53:00-05:00",
            "forecast": "<1.50%",
            "previous": "<1.25%",
        }
    ]
    store(root, Snapshot("calendar", "u", 200, json.dumps(ev_).encode()), pub - timedelta(hours=2))
    text = (
        "The Bank will encourage the uncollateralized overnight call rate to remain "
        "at around 1.5 percent."
    )
    exp = rate_expectation(root, "JPY", pub, text)
    assert exp.forecast == 1.5 and exp.actual == 1.5


def test_decided_rate_is_the_rate_the_calendar_forecasts() -> None:
    fed = (
        "The Committee decided to raise the target range for the federal funds rate by 1/4 "
        "percentage point to 3-3/4 to 4 percent. Voting against: Hammack, who preferred to "
        "raise the target range for the federal funds rate by 1/2 percentage point."
    )
    assert decided_rate("USD", fed) == 4.0  # upper bound, as the calendar quotes it
    ecb = (
        "The interest rates on the deposit facility, the main refinancing operations and "
        "the marginal lending facility will be increased to 2.25%, 2.40% and 2.65% "
        "respectively."
    )
    assert decided_rate("EUR", ecb) == 2.4  # main refinancing rate, not the deposit rate
    assert decided_rate("GBP", "Bank Rate maintained at 3.75% - July 2026") == 3.75
    boj = (
        "The Bank will encourage the uncollateralized overnight call rate to remain at "
        "around 0.75 percent. Nakagawa proposed that the Bank would encourage the "
        "uncollateralized overnight call rate to remain at around 1.0 percent."
    )
    assert decided_rate("JPY", boj) == 0.75  # a dissenter's proposal is not the decision
    assert decided_rate("GBP", "Bank Rate maintained at 4%. Bank Rate raised to 4.25%") is None
    assert decided_rate("USD", "no rate here") is None


# ------------------------------------------------------------------ returns
def _bars(
    start: datetime,
    n: int,
    eur: float = 1.10,
    gbp: float = 1.30,
    jpy: float = 150.0,
    skip: tuple[datetime, datetime] | None = None,
) -> dict[str, dict[int, float]]:
    out: dict[str, dict[int, float]] = {"EURUSD": {}, "GBPUSD": {}, "USDJPY": {}}
    t = start
    for i in range(n):
        if skip is None or not skip[0] <= t < skip[1]:
            k = int(t.timestamp())
            out["EURUSD"][k] = eur * (1 + 1e-6 * i)
            out["GBPUSD"][k] = gbp
            out["USDJPY"][k] = jpy
        t += timedelta(minutes=1)
    return out


def test_basket_return_formula() -> None:
    p0 = {"EURUSD": 1.10, "GBPUSD": 1.30, "USDJPY": 150.0}
    p1 = {"EURUSD": 1.10 * 1.01, "GBPUSD": 1.30, "USDJPY": 150.0}
    up = math.log(1.01)
    assert basket_return("EUR", p0, p1) == pytest.approx(up - 0.0)  # others: 0, 0, 0
    assert basket_return("USD", p0, p1) == pytest.approx(0 - up / 3)
    assert basket_return("GBP", p0, p1) == pytest.approx(0 - up / 3)


def test_window_skips_the_weekend_but_not_other_gaps() -> None:
    fri = datetime(2026, 12, 11, 12, tzinfo=UTC)  # Friday
    closed = (datetime(2026, 12, 11, 21, tzinfo=UTC), datetime(2026, 12, 13, 22, tzinfo=UTC))
    bars = _bars(fri, 4 * 1440, skip=closed)
    w = window_return("EUR", bars, fri)
    assert w.status == "ok" and w.end is not None and w.end > closed[1]  # window lengthened
    gap = (datetime(2026, 12, 15, 10, tzinfo=UTC), datetime(2026, 12, 15, 12, tzinfo=UTC))
    tue = datetime(2026, 12, 15, 0, tzinfo=UTC)
    assert window_return("EUR", _bars(tue, 3 * 1440, skip=gap), tue).status == "missing"
    assert window_return("EUR", _bars(tue, 600), tue).status == "pending"  # next days not here


# ------------------------------------------------------------------ evaluation
def _rows(n: int, beta: float, seed: int = 1, const_fg: bool = False) -> list[ev.Row]:
    rng = np.random.default_rng(seed)
    rows = []
    t = datetime(2027, 1, 4, 13, tzinfo=UTC)
    for i in range(n):
        fg = 0 if const_fg else int(rng.choice([-2, -1, 0, 0, 1, 2]))
        surprise = float(rng.normal())
        r = beta * fg + 0.1 * surprise + rng.normal()
        rows.append(
            ev.Row(
                f"e{i}",
                t,
                t + timedelta(days=1),
                r,
                fg,
                {"rate_surprise_bp": surprise, "dictionary_change": float(rng.normal())},
            )
        )
        t += timedelta(days=3, hours=12)
    return rows


def test_standardisation_uses_only_earlier_events_and_zero_variance_is_not_zero() -> None:
    t = datetime(2027, 1, 4, tzinfo=UTC)
    rows = [
        ev.Row(
            f"e{i}",
            t + timedelta(days=i),
            None,
            None,
            None,
            {"rate_surprise_bp": x, "dictionary_change": None},
        )
        for i, x in enumerate([0.0, 0.0, 0.0, 25.0, 0.0])
    ]
    z = ev.standardized_composite(rows)
    assert z[:4] == [None, None, None, None]  # <2 values, then zero variance: unavailable
    assert z[4] == pytest.approx((0 - 6.25) / np.std([0, 0, 0, 25], ddof=1))


def test_no_future_information_in_forecasts() -> None:
    rows = _rows(60, 0.3)
    base = ev.evaluate(rows, reps=200)
    changed = list(rows)
    last = rows[-1]
    changed[-1] = ev.Row(
        last.event_id, last.available_at, last.window_end, 1e6, last.fg, last.benchmarks
    )
    after = ev.evaluate(changed, reps=200)
    assert [f["fa"] for f in base.forecasts] == [f["fa"] for f in after.forecasts]
    assert [f["fb"] for f in base.forecasts] == [f["fb"] for f in after.forecasts]


def test_warmup_counts_only_matured_returns() -> None:
    rows = _rows(40, 0.0)
    # every window ends a week later: fewer events have matured at each forecast
    slow = [
        ev.Row(
            r.event_id, r.available_at, r.available_at + timedelta(days=7), r.r, r.fg, r.benchmarks
        )
        for r in rows
    ]
    fast_n = ev.evaluate(rows, reps=100).n_forecast
    slow_res = ev.evaluate(slow, reps=100)
    assert slow_res.n_forecast < fast_n
    assert all(int(f["n_train"]) >= ev.WARMUP for f in slow_res.forecasts)  # type: ignore[call-overload]


def test_constant_fg_makes_model_b_unidentifiable_and_equal_to_a() -> None:
    res = ev.evaluate(_rows(40, 0.0, const_fg=True), reps=100)
    assert res.forecasts and all(f["fa"] == f["fb"] for f in res.forecasts)
    assert any("non identificabile" in n for n in res.notes)
    assert res.r2_os == pytest.approx(0.0)


def test_outcomes_are_mutually_exclusive_and_strong_effect_passes() -> None:
    assert ev.classify(2.0, 0.05, (0.01, 0.09)) == "PASSED"
    assert ev.classify(2.0, 0.01, (-0.05, -0.01)) == "FAILED"
    assert ev.classify(1.0, 0.05, (-0.02, 0.1)) == "INCONCLUSIVE"
    assert ev.classify(None, None, None) == "INCONCLUSIVE"
    strong = ev.evaluate(_rows(120, 1.0, seed=3), reps=500)
    assert strong.outcome == "PASSED" and strong.weeks >= 2


def test_clark_west_on_known_data() -> None:
    f = np.array([1.0, 2.0, 3.0, 4.0])
    t = ev.clark_west(f, ["a", "a", "b", "b"])
    # clusters: sums of deviations -2 and +2, var = 2/1 * 8 / 16 = 1
    assert t == pytest.approx(2.5)
    assert ev.clark_west(f, ["a"] * 4) is None


# ------------------------------------------------------------------ acceptance helpers
FG = "forward_guidance_change"


def test_fixture_rules() -> None:
    assert len(FIXTURES) == 9
    by = {f.fixture_id: f for f in FIXTURES}
    zero = {"status": "valid", "value": 0}
    null = {"status": "abstained", "value": None}
    assert fixture_ok(by["F1-identico"], {FG: zero, "dissent": {**zero, "direction": 0}})
    assert not fixture_ok(by["F1-identico"], {FG: null, "dissent": zero})  # 002: 0, not null
    assert not fixture_ok(by["F2-piu-restrittivo"], {FG: zero})
    easier = {"status": "valid", "value": 1, "direction": -1}
    assert fixture_ok(
        by["F4-piu-espansivo"], {FG: {"status": "valid", "value": -1}, "dissent": easier}
    )
    assert not check_ok("dissent_easier", {"status": "valid", "value": 1, "direction": 1})
    assert not fixture_ok(by["F6-illeggibile"], {FG: zero})
    assert fixture_ok(by["F7-senza-guidance"], {FG: null, "dissent": null})
    assert not check_ok("null", {"status": "invalid", "value": None})  # invalid is not null
    pair = fixture_pair(by["F1-identico"])
    assert pair.current == pair.previous and "unanimous" in pair.current
    f7 = by["F7-senza-guidance"]
    assert "unanimous" not in f7.current and "Committee expects" not in f7.current
    for path_sentence in ("holdings of securities", "continue to monitor", "will "):
        assert path_sentence not in f7.current and path_sentence not in f7.previous
    f8, f9 = by["F8-incompleto"], by["F9-guidance-rimossa"]
    assert f8.current == TRUNCATED and f9.current.startswith(TRUNCATED)  # cut, not removed
    assert "for longer" in f9.previous and "for longer" not in f9.current
    assert f9.current.endswith("The vote was unanimous.")  # complete text


def test_repeatability_reports_numbers_abstentions_and_transitions() -> None:
    vals: dict[str, list[int | None]] = {f"p{i}": [1, 1, 0] for i in range(9)}
    vals["p9"] = [None, None, None]
    vals["p10"] = [None, None, 1]
    vals["p11"] = [-1, 1, 0]
    rep = repeatability(vals)
    assert rep["agree"] == 11 and rep["numeric_agree"] == 9 and rep["null_agree"] == 2
    assert rep["transitions"] == ["p10"] and rep["max_spread"] == 2 and not rep["passed"]
    vals["p11"] = [0, 0, 1]
    assert repeatability(vals)["passed"]  # 12 agree, spread 1


def _rec(**comps: dict[str, Any]) -> dict[str, Any]:
    return {"components": comps}


def _q(checked: int, found: int, status: str = "valid") -> dict[str, Any]:
    return {
        "quotes_returned": checked,
        "quotes_checked": checked,
        "quotes_found": found,
        "quotes_invalidate": found < checked,
        "status": "invalid" if found < checked else status,
    }


def test_quote_criteria() -> None:
    good = [_rec(forward_guidance_change=_q(4, 4), tone_level=_q(100, 100))]
    assert quote_summary(good)["passed"]
    one_secondary = [_rec(forward_guidance_change=_q(4, 4), tone_level=_q(100, 99))]
    s = quote_summary(one_secondary)
    assert s["passed"] and s["components_invalidated"]["secondary"] == 1  # 99% allowed
    two_secondary = [_rec(forward_guidance_change=_q(4, 4), tone_level=_q(100, 98))]
    assert not quote_summary(two_secondary)["passed"]
    fg_missing = [_rec(forward_guidance_change=_q(4, 3), tone_level=_q(100, 100))]
    assert not quote_summary(fg_missing)["passed"]  # forward guidance: 100%
    cheat = _q(2, 1)
    cheat["status"] = "valid"
    assert not quote_summary([_rec(forward_guidance_change=_q(2, 2), dissent=cheat)])["passed"]
    partial = _q(4, 4)
    partial["quotes_checked"] = 3
    assert not quote_summary([_rec(forward_guidance_change=partial)])["passed"]  # coverage


def test_pair_selection_follows_the_quota(tmp_path: Path) -> None:
    root = tmp_path / "news"
    for m in range(1, 6):
        _doc(root, "fed", "USD", "decision", datetime(2026, m * 2, 10, 18, tzinfo=UTC), f"f{m}")
    pairs, short = select_pairs(root, datetime(2026, 12, 1, tzinfo=UTC))
    assert [p.pair_id for p in pairs] == [
        "fed-decision-2026-10-10~fed-decision-2026-08-10",
        "fed-decision-2026-08-10~fed-decision-2026-06-10",
    ]
    assert len(short) == len(QUOTA) - 1


def test_official_collection_needs_activation(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="hb-cbcomm-002 non attivato"):
        run_events(tmp_path / "news", tmp_path / "ai", FakeJudge([]), lambda: T0)


def test_activation_needs_a_passed_technical_test(tmp_path: Path) -> None:
    import argparse

    from fxnext.ai.hb.cli_hb import main

    args = argparse.Namespace(hb_cmd="activate", out=tmp_path, news=tmp_path, cap_usd=10.0)
    assert main(args) == 1 and not (folder(tmp_path) / "series.json").exists()


def test_report_never_counts_001_or_another_prompt(tmp_path: Path) -> None:
    from fxnext.ai.hb.cli_hb import report

    comps = {FG: {"status": "valid", "value": 0, "quotes_checked": 2, "quotes_found": 2}}
    base = {"purpose": "repeat", "pair_id": "p", "status": "ok", "components": comps}
    AiStore(tmp_path / "hb-cbcomm-001").append(
        {**base, "experiment": "hb-cbcomm-001", "prompt_sha": ARCHIVED["hb-cbcomm-001"][1]}, T0
    )
    AiStore(folder(tmp_path)).append(
        {**base, "experiment": "hb-cbcomm-002", "prompt_sha": "another"}, T0
    )
    rep = report(tmp_path)
    assert rep["repeat_runs"] == 0 and not rep["technical_test_passed"]


# ------------------------------------------------------------------ publication times
def test_no_invented_time_and_unverifiable_delay_is_excluded(tmp_path: Path) -> None:
    root = tmp_path / "news"
    day = datetime(2026, 12, 17, tzinfo=UTC)
    _doc(root, "ecb", "EUR", "decision", day - timedelta(days=49), "old", precision="day")
    _doc(root, "ecb", "EUR", "decision", day, "new", precision="day")
    events = build_events(root, day + timedelta(days=1))
    ev_, prev = events[-1], events[0]
    pair = to_pair(ev_, prev)
    assert pair.published_at == "2026-12-17"  # the day only, no time made up
    rec = {"published_precision": "day", "published_at": pair.published_at}
    assert primary_exclusion({**rec, "available_at": "2026-12-17T14:00:00+00:00"}) == NO_TIME
    sec = {"published_precision": "second", "published_at": "2026-12-17T13:15:00+00:00"}
    assert primary_exclusion({**sec, "available_at": "2026-12-17T13:30:00+00:00"}) is None
    late = {**sec, "available_at": "2026-12-17T19:16:00+00:00"}
    assert primary_exclusion(late) == "ritardo oltre 6 ore"
    assert primary_exclusion({**sec}) == "tempi mancanti"


def test_report_counts_only_the_current_text_of_each_fixture(tmp_path: Path) -> None:
    from fxnext.ai.hb.cli_hb import report

    by = {f.fixture_id: f for f in FIXTURES}
    f7 = by["F7-senza-guidance"]
    null = _comp(None, reason="no guidance")
    ans = _answer(forward_guidance_change=null, dissent=null)
    old = Pair(f7.fixture_id, "fed", "decision", "old text", "old text", "")
    judge = FakeJudge([ans, ans])
    measure(old, tmp_path, judge, lambda: T0, "fixture")  # earlier version of F7
    measure(fixture_pair(f7), tmp_path, judge, lambda: T0, "fixture")
    rep = report(tmp_path)
    assert [f["fixture"] for f in rep["fixtures"]] == ["F7-senza-guidance"]
    assert rep["fixtures"][0]["ok"] and len(rep["fixtures_superseded"]) == 1
    assert rep["cost_usd"]["fixtures"] == pytest.approx(2 * 0.056)  # both runs were paid


def test_a_failed_rerun_of_the_same_fixture_text_is_never_ignored(tmp_path: Path) -> None:
    from fxnext.ai.hb.cli_hb import report

    f7 = {f.fixture_id: f for f in FIXTURES}["F7-senza-guidance"]
    null = _comp(None, reason="no guidance")
    good = _answer(forward_guidance_change=null, dissent=null)
    bad = _answer(forward_guidance_change=_comp(0, ["Committee"], ["Committee"]), dissent=null)
    for ans in (good, bad, good):  # passes, fails, passes again: still failed
        measure(fixture_pair(f7), tmp_path, FakeJudge([ans]), lambda: T0, "fixture")
    rep = report(tmp_path)
    (row,) = rep["fixtures"]
    assert len(row["runs"]) == 3 and not row["ok"] and rep["fixtures_ok"].startswith("0/")
    assert not rep["criteria"]["fixtures"]
