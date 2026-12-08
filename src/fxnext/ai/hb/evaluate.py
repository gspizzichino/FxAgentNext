"""Primary endpoint of hb-cbcomm-001 (pre-registration, sections 5-7).

Model A: r = a + b·Z. Model B: r = a + b·Z + g·FG. OLS on an expanding window: the
forecast of event i uses only events whose return window closed before event i's
``available_at``; the first ``WARMUP`` valid events are used only to estimate.
Clark-West (2007) statistic with standard error clustered by ISO week of
``available_at``; R²_OS with a 90% percentile interval from a bootstrap over weeks.

The same function is used by the power simulation (``scripts/m15_potenza_hb.py``).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

WARMUP = 24
T_CRIT = 1.645  # one-sided 5%
MIN_EFFECT = 0.02  # R²_OS, minimum informative effect
FAIL_BELOW = 0.0  # FAILED when the upper 90% bound of R²_OS is below this
BOOTSTRAP = 10_000
SEED = 20261208
BENCHMARKS = ("rate_surprise_bp", "dictionary_change")


@dataclass(frozen=True)
class Row:
    """One event as the analysis sees it. ``None`` = missing or not applicable."""

    event_id: str
    available_at: datetime
    window_end: datetime | None
    r: float | None
    fg: int | None
    benchmarks: dict[str, float | None]


@dataclass
class Result:
    n_events: int = 0
    n_primary: int = 0  # events with r, FG and Z
    n_forecast: int = 0  # out-of-sample forecasts (after warm-up)
    weeks: int = 0
    t_cw: float | None = None
    p_one_sided: float | None = None
    r2_os: float | None = None
    ci90: tuple[float, float] | None = None
    outcome: str = "INCONCLUSIVE"
    notes: list[str] = field(default_factory=list)
    forecasts: list[dict[str, object]] = field(default_factory=list)


def standardized_composite(rows: Sequence[Row]) -> list[float | None]:
    """Z per event: mean of the components standardised with the events *before* it.

    A component is unavailable for an event when it is missing/not applicable, when
    fewer than two earlier values exist, or when their standard deviation is zero
    (no scale: the value is not turned into zero). Z is None when no component is
    available.
    """

    order = sorted(range(len(rows)), key=lambda i: rows[i].available_at)
    history: dict[str, list[float]] = {k: [] for k in BENCHMARKS}
    out: list[float | None] = [None] * len(rows)
    for i in order:
        zs = []
        for k in BENCHMARKS:
            x = rows[i].benchmarks.get(k)
            past = history[k]
            if x is not None and len(past) >= 2:
                sd = float(np.std(past, ddof=1))
                if sd > 0 and math.isfinite(sd):
                    zs.append((x - float(np.mean(past))) / sd)
        out[i] = float(np.mean(zs)) if zs else None
        for k in BENCHMARKS:
            x = rows[i].benchmarks.get(k)
            if x is not None:
                history[k].append(float(x))
    return out


def _ols_forecast(x: np.ndarray, y: np.ndarray, x_new: np.ndarray) -> float | None:
    """OLS forecast, or None when the design is rank deficient (not identifiable)."""

    if x.shape[0] <= x.shape[1] or np.linalg.matrix_rank(x) < x.shape[1]:
        return None
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    return float(x_new @ beta)


def _iso_week(at: datetime) -> str:
    y, w, _ = at.isocalendar()
    return f"{y}-W{w:02d}"


def clark_west(f: np.ndarray, clusters: Sequence[str]) -> float | None:
    labels = sorted(set(clusters))
    g = len(labels)
    if g < 2:
        return None
    n = len(f)
    fbar = f.mean()
    sums = np.array([sum(f[i] - fbar for i in range(n) if clusters[i] == lab) for lab in labels])
    var = g / (g - 1) * float((sums**2).sum()) / n**2
    if var <= 0:
        return None
    return float(fbar / math.sqrt(var))


def r2_os(e_a: np.ndarray, e_b: np.ndarray) -> float | None:
    den = float(e_a.sum())
    return None if den <= 0 else 1.0 - float(e_b.sum()) / den


def bootstrap_ci(
    e_a: np.ndarray,
    e_b: np.ndarray,
    clusters: Sequence[str],
    reps: int = BOOTSTRAP,
    seed: int = SEED,
) -> tuple[float, float] | None:
    labels = sorted(set(clusters))
    if len(labels) < 2:
        return None
    idx = {lab: [i for i, c in enumerate(clusters) if c == lab] for lab in labels}
    sa = np.array([e_a[idx[lab]].sum() for lab in labels])
    sb = np.array([e_b[idx[lab]].sum() for lab in labels])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(labels), size=(reps, len(labels)))
    num, den = sb[pick].sum(axis=1), sa[pick].sum(axis=1)
    vals = 1.0 - num[den > 0] / den[den > 0]
    lo, hi = np.percentile(vals, [5, 95])
    return float(lo), float(hi)


def classify(t: float | None, r2: float | None, ci: tuple[float, float] | None) -> str:
    """Mutually exclusive: PASSED needs R²_OS >= 0.02, FAILED an upper bound < 0."""

    if t is not None and r2 is not None and t > T_CRIT and r2 >= MIN_EFFECT:
        return "PASSED"
    if ci is not None and ci[1] < FAIL_BELOW:
        return "FAILED"
    return "INCONCLUSIVE"


def evaluate(rows: Sequence[Row], reps: int = BOOTSTRAP, seed: int = SEED) -> Result:
    res = Result(n_events=len(rows))
    z = standardized_composite(rows)
    prim = [
        (row, zz)
        for row, zz in zip(rows, z, strict=True)
        if row.r is not None and row.fg is not None and zz is not None
    ]
    prim.sort(key=lambda p: p[0].available_at)
    res.n_primary = len(prim)
    f_list, ea_list, eb_list, weeks = [], [], [], []
    for i, (row, zi) in enumerate(prim):
        train = [
            (r, zz)
            for r, zz in prim[:i]
            if r.window_end is not None and r.window_end < row.available_at
        ]
        if len(train) < WARMUP:
            continue
        y = np.array([r.r for r, _ in train], dtype=float)
        xa: np.ndarray = np.column_stack([np.ones(len(train)), [float(zz) for _, zz in train]])
        xb: np.ndarray = np.column_stack([xa, [float(r.fg or 0) for r, _ in train]])
        fa = _ols_forecast(xa, y, np.array([1.0, zi]))
        if fa is None:
            fa = float(y.mean())
            res.notes.append(f"{row.event_id}: modello A non identificabile, media")
        fb = _ols_forecast(xb, y, np.array([1.0, zi, float(row.fg)]))  # type: ignore[arg-type]
        if fb is None:
            fb = fa
            res.notes.append(f"{row.event_id}: modello B non identificabile (FG costante), B = A")
        r = float(row.r)  # type: ignore[arg-type]
        ea, eb = (r - fa) ** 2, (r - fb) ** 2
        f_list.append(ea - (eb - (fa - fb) ** 2))
        ea_list.append(ea)
        eb_list.append(eb)
        weeks.append(_iso_week(row.available_at))
        res.forecasts.append(
            {
                "event_id": row.event_id,
                "r": r,
                "fa": fa,
                "fb": fb,
                "week": weeks[-1],
                "n_train": len(train),
            }
        )
    res.n_forecast = len(f_list)
    res.weeks = len(set(weeks))
    if not f_list:
        res.notes.append("nessuna previsione fuori campione (riscaldamento non completato)")
        return res
    f, ea_arr, eb_arr = np.array(f_list), np.array(ea_list), np.array(eb_list)
    res.t_cw = clark_west(f, weeks)
    if res.t_cw is not None:
        res.p_one_sided = 0.5 * math.erfc(res.t_cw / math.sqrt(2))
    res.r2_os = r2_os(ea_arr, eb_arr)
    res.ci90 = bootstrap_ci(ea_arr, eb_arr, weeks, reps, seed)
    res.outcome = classify(res.t_cw, res.r2_os, res.ci90)
    return res


__all__ = [
    "Result",
    "Row",
    "bootstrap_ci",
    "clark_west",
    "classify",
    "evaluate",
    "r2_os",
    "standardized_composite",
]
