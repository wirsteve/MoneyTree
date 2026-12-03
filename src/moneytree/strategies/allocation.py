"""Pre-registered allocation rules for the small-account study (C1-C5). Deterministic; month-end data only."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from moneytree.backtest.allocation import Prices, Weights, month_end_closes

UNIVERSE = (
    *("SPY", "QQQ", "IWM", "MDY", "EFA", "EEM", "VGK", "EWJ", "TLT", "IEF", "SHY", "LQD", "HYG", "TIP"),
    *("GLD", "SLV", "DBC", "VNQ", "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY", "IYR"),
    *("USO", "AGG"),
)
GTAA5 = ("SPY", "EFA", "IEF", "DBC", "VNQ")
MIN_HISTORY_DAYS = 273
SMA_MONTHS = 10


def above_sma(prices: Prices, sym: str, asof: date) -> bool | None:
    m = month_end_closes(prices.history(sym, asof))
    if len(m) < SMA_MONTHS:
        return None
    return m[-1] > sum(m[-SMA_MONTHS:]) / SMA_MONTHS


def momentum(prices: Prices, sym: str, asof: date, lookback: int) -> float | None:
    """Return from month-end t-lookback to t-1 (skips the most recent month)."""
    hist = prices.history(sym, asof)
    if len(hist) < MIN_HISTORY_DAYS:
        return None
    m = month_end_closes(hist)
    if len(m) < lookback + 1:
        return None
    return m[-2] / m[-1 - lookback] - 1


def benchmark(prices: Prices, asof: date) -> Weights:
    return {"SPY": 1.0}


def spy_trend(prices: Prices, asof: date) -> Weights:
    return {"SPY": 1.0} if above_sma(prices, "SPY", asof) else {}


def gtaa5(prices: Prices, asof: date) -> Weights:
    return {s: 1 / len(GTAA5) for s in GTAA5 if above_sma(prices, s, asof)}


def dual_momentum(top: int, lookback: int) -> Callable[[Prices, date], Weights]:
    def rule(prices: Prices, asof: date) -> Weights:
        scored = sorted(
            ((m, s) for s in UNIVERSE if (m := momentum(prices, s, asof, lookback)) is not None),
            key=lambda x: (-x[0], x[1]),
        )
        return {s: 1 / top for m, s in scored[:top] if m > 0}

    return rule


VARIANTS: dict[str, Callable[[Prices, date], Weights]] = {
    "B0": benchmark,
    "C1": spy_trend,
    "C2": gtaa5,
    "C3": dual_momentum(1, 12),
    "C4": dual_momentum(3, 12),
    "C5": dual_momentum(3, 6),
}
