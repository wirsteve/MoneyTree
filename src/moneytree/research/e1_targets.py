"""Exploratory study E1 (small-account-v2.md): how profit targets, stops and time stops trade win rate against
expectancy and compounded growth. Descriptive only; development data (SPY 2005-2018); never used to pick
parameters.

    PYTHONPATH=src python -m moneytree.research.e1_targets

Simulation per entry (open of the entry day):
- Each later bar (the entry day included) is checked stop-first: if the low reaches the stop the trade
  exits at the stop (or at the open if it gapped through); otherwise if the high reaches the target it exits
  at the target (or at the open if it gapped through). Stop-first is conservative when both lie inside one
  daily bar (idea from jakeschincariol/day-trader-skill trader-timemachine @ 3d0f4ef6).
- If neither is hit within the time stop, exit at the next open.
- Cost: 10 bps round trip.
Growth per year assumes one position at a time, back to back, with one extra day for settlement:
trades/year = min(252 / (avg holding days + 1), signals per year); growth/year = trades/year * E[log(1 + r)].
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from moneytree.backtest.swing import Context
from moneytree.data import history
from moneytree.data.history import Bar
from moneytree.strategies.swing import RULES
from moneytree.validation import growth

TARGETS = (0.005, 0.01, 0.02, 0.03, 0.05)
STOPS: tuple[float | None, ...] = (0.005, 0.01, 0.02, 0.03, 0.05, None)
HOLDS = (5, 10, 20)
COST = 0.001
SPAN = (date(2005, 1, 1), date(2018, 12, 31))


@dataclass(frozen=True)
class Outcome:
    ret: float
    days: int


def simulate(bars: list[Bar], i: int, target: float, stop: float | None, hold: int) -> Outcome | None:
    """Enter at bars[i].open; returns None if the data ends before the trade resolves."""
    entry = bars[i].open
    up, down = entry * (1 + target), entry * (1 - stop) if stop is not None else -math.inf
    for j in range(i, min(i + hold, len(bars))):
        b = bars[j]
        if j > i and b.open <= down:
            return Outcome(b.open / entry - 1 - COST, j - i + 1)
        if b.low <= down:
            return Outcome(down / entry - 1 - COST, j - i + 1)
        if j > i and b.open >= up:
            return Outcome(b.open / entry - 1 - COST, j - i + 1)
        if b.high >= up:
            return Outcome(target - COST, j - i + 1)
    k = i + hold
    if k >= len(bars):
        return None
    return Outcome(bars[k].open / entry - 1 - COST, hold + 1)


def summarise(outs: list[Outcome], max_per_year: float) -> dict[str, float]:
    rets = [o.ret for o in outs]
    wins = sum(r > 0 for r in rets)
    avg_days = statistics.fmean(o.days for o in outs)
    g = growth.log_growth(rets, 1.0)
    per_year = min(252 / (avg_days + 1), max_per_year)  # signals cap frequency
    lo, hi = growth.wilson_interval(wins, len(rets))
    w = [r for r in rets if r > 0]
    lose = [-r for r in rets if r <= 0]
    aw, al = (statistics.fmean(w) if w else 0.0), (statistics.fmean(lose) if lose else 0.0)
    return {
        "n": len(rets),
        "win_rate": wins / len(rets),
        "win_ci_lo": lo,
        "win_ci_hi": hi,
        "breakeven_win_rate": al / (aw + al) if aw + al > 0 else float("nan"),
        "expectancy": statistics.fmean(rets),
        "avg_days": avg_days,
        "trades_per_year": per_year,
        "growth_per_year": math.exp(g * per_year) - 1 if g > -math.inf else -1.0,
    }


def main() -> int:
    bars = [b for b in history.load("SPY") if b.day <= SPAN[1]]
    first = next(i for i, b in enumerate(bars) if b.day >= SPAN[0])
    calendar = [b.day for b in bars]
    from moneytree.backtest.allocation import Prices  # noqa: PLC0415 - local to keep module import light

    prices = Prices({"SPY": bars})
    m1 = RULES["M1"]
    signal_days = {
        i + 1
        for i in range(first - 1, len(bars) - 1)
        if m1.entry_score(Context(prices, calendar, i), "SPY") is not None
    }
    years = (SPAN[1] - SPAN[0]).days / 365.25
    rows = []
    for hold in HOLDS:
        for stop in STOPS:
            for target in TARGETS:
                for name, entries in (
                    ("all_days", range(first, len(bars))),
                    ("m1_signal", sorted(signal_days)),
                ):
                    outs = [o for i in entries if (o := simulate(bars, i, target, stop, hold)) is not None]
                    rows.append(
                        {
                            "entries": name,
                            "target": target,
                            "stop": stop,
                            "hold": hold,
                            **summarise(outs, len(outs) / years),
                        }
                    )
    out = Path(__file__).resolve().parents[3] / "evidence" / "research" / "e1_targets.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=1))
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
