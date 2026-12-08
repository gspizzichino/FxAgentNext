"""Power of hb-cbcomm-001 with the protocol's own code (``fxnext.ai.hb.evaluate``).

Same assumptions as the frozen document's simulation (section 8), plus what the code
does and that simulation did not: returns maturing one day later (warm-up on matured
events only), standardisation with earlier events only, a rate surprise that exists
only for decisions and is often zero, 10% abstentions, ISO-week clusters.

    python scripts/m15_potenza_hb.py [--reps 300] [--boot 1000]
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta

import numpy as np

from fxnext.ai.hb import evaluate as ev


def simulate(n: int, r2_inc: float, rng: np.random.Generator) -> list[ev.Row]:
    rows = []
    t = datetime(2027, 1, 4, 13, tzinfo=UTC)
    week_shock = {}
    for i in range(n):
        decision = i % 7 < 4  # ~4 decisions every 7 events (32 + 24 a year)
        surprise = float(rng.choice([0.0, 0.0, 0.0, 25.0, -25.0])) if decision else None
        dict_change = float(rng.normal())
        fg_true = int(rng.choice([-2, -1, 0, 1, 2], p=[0.05, 0.2, 0.5, 0.2, 0.05]))
        fg = None if rng.random() < 0.10 else fg_true  # abstention = missing
        week = t.isocalendar()[:2]
        week_shock.setdefault(week, rng.normal())
        bench = 0.5 * (surprise or 0.0) / 25.0 + 0.5 * dict_change
        noise = np.sqrt(0.2) * week_shock[week] + np.sqrt(0.8) * rng.normal()
        fg_std = fg_true / np.sqrt(0.5)  # unit variance
        r = (
            np.sqrt(0.03) * bench / np.sqrt(0.5)
            + np.sqrt(r2_inc) * fg_std
            + np.sqrt(max(1 - 0.03 - r2_inc, 0.01)) * noise
        )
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


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--reps", type=int, default=300)
    p.add_argument("--boot", type=int, default=1000)
    a = p.parse_args()
    rng = np.random.default_rng(20261208)
    print("eventi | R2 incrementale vero | PASSED | FAILED | INCONCLUSIVE | previsioni OOS")
    for n in (100, 150):
        for r2 in (0.0, 0.02, 0.05, 0.10):
            out = []
            nf = []
            for k in range(a.reps):
                res = ev.evaluate(simulate(n, r2, rng), reps=a.boot, seed=k)
                out.append(res.outcome)
                nf.append(res.n_forecast)
            share = {o: out.count(o) / len(out) for o in ("PASSED", "FAILED", "INCONCLUSIVE")}
            print(
                f"{n} | {r2:.2f} | {share['PASSED']:.2f} | {share['FAILED']:.2f} | "
                f"{share['INCONCLUSIVE']:.2f} | {np.median(nf):.0f}"
            )


if __name__ == "__main__":
    main()
