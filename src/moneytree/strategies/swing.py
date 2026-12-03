"""Pre-registered short-horizon ETF rules for small-account study v2 (M1-M4). Deterministic, daily bars.

Each rule uses only bars dated on or before the decision day (completed-bar discipline) plus the exchange
calendar, which is known in advance. Parameters come from the cited literature and were fixed before any
backtest (strategies/registry/candidates/small-account-v2.md); they are not tuned.

- M1/M2 Connors RSI(2) pullback in an uptrend (Connors & Alvarez 2009, "Short Term Trading Strategies
  That Work"): close > 200-day SMA and RSI(2) < 10; exit when close > 5-day SMA; 10-day time stop.
- M3 Internal bar strength (Pagonidis 2013, "The IBS Effect"): IBS = (C - L) / (H - L) < 0.2 and
  close > 200-day SMA; exit when IBS > 0.8; 5-day time stop.
- M4 Turn of the month (Lakonishok & Smidt 1988; McConnell & Xu 2008): hold SPY from the open of the
  last trading day of a month to the open of the fourth trading day of the next month.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

from moneytree.backtest.swing import Context, Position, Rule

INDEX_ETFS = ("SPY", "QQQ", "IWM", "MDY", "DIA", "EFA", "EEM")
TREND_DAYS = 200
RSI_WARMUP = 100  # bars used to seed Wilder smoothing (RSI(2) converges within a few dozen bars)


def sma(closes: list[float], n: int) -> float | None:
    return sum(closes[-n:]) / n if len(closes) >= n else None


def rsi(closes: list[float], n: int = 2) -> float | None:
    """Wilder RSI over the last RSI_WARMUP + 1 closes (Wilder 1978)."""
    window = closes[-(RSI_WARMUP + 1) :]
    if len(window) < n + 1:
        return None
    changes = [b - a for a, b in itertools.pairwise(window)]
    gain = sum(max(c, 0.0) for c in changes[:n]) / n
    loss = sum(max(-c, 0.0) for c in changes[:n]) / n
    for c in changes[n:]:
        gain = (gain * (n - 1) + max(c, 0.0)) / n
        loss = (loss * (n - 1) + max(-c, 0.0)) / n
    if loss == 0:
        return 100.0
    return 100 - 100 / (1 + gain / loss)


def _closes(ctx: Context, sym: str, need: int) -> list[float]:
    return [b.close for b in ctx.prices.history(sym, ctx.today)[-need:]]


@dataclass(frozen=True)
class RsiPullback:
    name: str
    universe: tuple[str, ...]
    max_hold: int = 10
    threshold: float = 10.0

    def entry_score(self, ctx: Context, symbol: str) -> float | None:
        closes = _closes(ctx, symbol, max(TREND_DAYS, RSI_WARMUP + 1))
        trend = sma(closes, TREND_DAYS)
        r = rsi(closes)
        if trend is None or r is None or closes[-1] <= trend or r >= self.threshold:
            return None
        return -r  # most oversold first

    def exit_reason(self, ctx: Context, pos: Position) -> str | None:
        closes = _closes(ctx, pos.symbol, 5)
        fast = sma(closes, 5)
        return "sma5" if fast is not None and closes[-1] > fast else None


def ibs(ctx: Context, sym: str) -> float | None:
    hist = ctx.prices.history(sym, ctx.today)
    if not hist:
        return None
    b = hist[-1]
    if math.isnan(b.high) or math.isnan(b.low) or b.high <= b.low:
        return None
    return (b.close - b.low) / (b.high - b.low)


@dataclass(frozen=True)
class IbsReversion:
    name: str
    universe: tuple[str, ...]
    max_hold: int = 5

    def entry_score(self, ctx: Context, symbol: str) -> float | None:
        closes = _closes(ctx, symbol, TREND_DAYS)
        trend = sma(closes, TREND_DAYS)
        x = ibs(ctx, symbol)
        if trend is None or x is None or closes[-1] <= trend or x >= 0.2:  # noqa: PLR2004
            return None
        return -x

    def exit_reason(self, ctx: Context, pos: Position) -> str | None:
        x = ibs(ctx, pos.symbol)
        return "ibs" if x is not None and x > 0.8 else None  # noqa: PLR2004


@dataclass(frozen=True)
class TurnOfMonth:
    name: str
    universe: tuple[str, ...] = ("SPY",)
    max_hold: int = 10  # safety net; the calendar exit fires first

    def entry_score(self, ctx: Context, symbol: str) -> float | None:
        cal, i = ctx.calendar, ctx.i
        # Decide on the day before the last trading day of the month, so the fill is that day's open.
        if i + 2 < len(cal) and cal[i + 1].month == cal[i].month and cal[i + 2].month != cal[i].month:
            return 0.0
        return None

    def exit_reason(self, ctx: Context, pos: Position) -> str | None:
        cal, i = ctx.calendar, ctx.i
        if cal[i].month == pos.entry_day.month:
            return None
        nth = sum(1 for d in cal[: i + 1] if d.month == cal[i].month and d.year == cal[i].year)
        return "tom" if nth >= 3 else None  # noqa: PLR2004  # decide on day 3, fill at day 4's open


RULES: dict[str, Rule] = {
    "M1": RsiPullback("M1", ("SPY",)),
    "M2": RsiPullback("M2", INDEX_ETFS),
    "M3": IbsReversion("M3", ("SPY", "QQQ")),
    "M4": TurnOfMonth("M4"),
}
