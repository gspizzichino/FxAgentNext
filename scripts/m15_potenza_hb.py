"""Power of hb-cbcomm-002 with the protocol's own code (``fxnext.ai.hb.evaluate``).

Same assumptions as the frozen document's simulation (section 8), plus what the code
does and that simulation did not: returns maturing one day later (warm-up on matured
events only), standardisation with earlier events only, a rate surprise that exists
only for decisions and is often zero, 10% abstentions, ISO-week clusters.

Sensitivity (pre-registration 002, section 8):
- ``week_share``: share of the noise variance due to a shock common to the ISO week
  (dependence between events of the same cluster); base case 0.20;
- ``corr``: correlation between the latent FG_AI and the benchmark Z. FG_AI is a
  discretised latent variable (-2..+2: 5/20/50/20/5%). The "true incremental R²" is
  the share of return variance explained by the part of FG_AI orthogonal to Z, so
  rows with different ``corr`` carry the same incremental information.

    python scripts/m15_potenza_hb.py [--reps 300] [--boot 1000] [--grid base|sens]
"""

from __future__ import annotations

import argparse
import time
from datetime import UTC, datetime, timedelta

import numpy as np

from fxnext.ai.hb import evaluate as ev

CUTS = (-1.6449, -0.6745, 0.6745, 1.6449)  # 5% / 20% / 50% / 20% / 5%
BENCH_R2 = 0.03  # share of return variance explained by the benchmark


def _discretise(x: np.ndarray) -> np.ndarray:
    out: np.ndarray = np.digitize(x, CUTS) - 2
    return out


def _fg_scale(corr: float, rng: np.random.Generator) -> tuple[float, float, float]:
    """Mean and sd of the discretised FG and its correlation with the benchmark."""

    b = rng.normal(size=200_000)
    fg = _discretise(corr * b + np.sqrt(1 - corr**2) * rng.normal(size=b.size)).astype(float)
    return float(fg.mean()), float(fg.std()), float(np.corrcoef(fg, b)[0, 1])


def simulate(
    n: int,
    r2_inc: float,
    rng: np.random.Generator,
    week_share: float = 0.2,
    corr: float = 0.0,
    scale: tuple[float, float, float] | None = None,
) -> list[ev.Row]:
    mu, sd, rho = scale or _fg_scale(corr, rng)
    a = np.sqrt(BENCH_R2)
    g = np.sqrt(r2_inc / max(1 - rho**2, 1e-6))  # incremental R² over Z = g²(1-ρ²)
    var_signal = a**2 + g**2 + 2 * a * g * rho
    rows = []
    t = datetime(2027, 1, 4, 13, tzinfo=UTC)
    week_shock: dict[tuple[int, int], float] = {}
    for i in range(n):
        decision = i % 7 < 4  # ~4 decisions every 7 events (32 + 24 a year)
        surprise = float(rng.choice([0.0, 0.0, 0.0, 25.0, -25.0])) if decision else None
        dict_change = float(rng.normal())
        if decision:  # unit variance: Var(0.5 s/25 + 0.5 d) = 0.25*0.4 + 0.25
            bench = (0.5 * (surprise or 0.0) / 25.0 + 0.5 * dict_change) / np.sqrt(0.35)
        else:
            bench = dict_change
        latent = corr * bench + np.sqrt(1 - corr**2) * rng.normal()
        fg_true = int(_discretise(np.array([latent]))[0])
        fg = None if rng.random() < 0.10 else fg_true  # abstention = missing
        week = t.isocalendar()[:2]
        week_shock.setdefault((week[0], week[1]), float(rng.normal()))
        noise = (
            np.sqrt(week_share) * week_shock[(week[0], week[1])]
            + np.sqrt(1 - week_share) * rng.normal()
        )
        r = a * bench + g * (fg_true - mu) / sd + np.sqrt(max(1 - var_signal, 0.01)) * noise
        rows.append(
            ev.Row(
                f"e{i}",
                t,
                t + timedelta(days=1, hours=2),
                float(r),
                fg,
                {"rate_surprise_bp": surprise, "dictionary_change": dict_change},
            )
        )
        t += timedelta(days=3, hours=12)  # two events a week
    return rows


def row(n: int, r2: float, week: float, corr: float, reps: int, boot: int, seed: int) -> str:
    rng = np.random.default_rng(seed)
    scale = _fg_scale(corr, rng)
    out, nf = [], []
    for k in range(reps):
        res = ev.evaluate(simulate(n, r2, rng, week, corr, scale), reps=boot, seed=k)
        out.append(res.outcome)
        nf.append(res.n_forecast)
    share = {o: out.count(o) / len(out) for o in ("PASSED", "FAILED", "INCONCLUSIVE")}
    return (
        f"| {n} | {r2:.2f} | {week:.1f} | {corr:.1f} | {share['PASSED']:.2f} | "
        f"{share['FAILED']:.2f} | {share['INCONCLUSIVE']:.2f} | {np.median(nf):.0f} |"
    )


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--reps", type=int, default=300)
    p.add_argument("--boot", type=int, default=1000)
    p.add_argument("--grid", choices=("base", "sens"), default="base")
    a = p.parse_args()
    if a.grid == "base":
        grid = [(n, r2, 0.2, 0.0) for n in (100, 150) for r2 in (0.0, 0.02, 0.05, 0.10)]
    else:
        grid = [
            (100, r2, w, c) for r2 in (0.0, 0.05) for w in (0.0, 0.2, 0.4) for c in (0.0, 0.3, 0.6)
        ]
    print(f"reps={a.reps} boot={a.boot} seed=20261208+riga grid={a.grid}")
    print(
        "| eventi | R² incr. vero | quota shock settimanale | corr FG-Z | PASSED | FAILED "
        "| INCONCLUSIVE | previsioni OOS (mediana) |"
    )
    print("|---|---|---|---|---|---|---|---|")
    t0 = time.time()
    for i, (n, r2, w, c) in enumerate(grid):
        print(row(n, r2, w, c, a.reps, a.boot, 20261208 + i), flush=True)
    print(f"durata {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
