"""Monthly-rebalanced allocation backtester for fractional ETF positions in a cash account.

Execution model (pre-registered, strategies/registry/candidates/small-account-v1.md):
- Target weights are computed from data up to and including the month-end close t.
- Sells fill at the open of t+1; buys at the open of t+2, using only settled cash (T+1).
- Slippage `slip` per side as a fraction of price; commission 0; orders below `min_order` are skipped.
- Cash earns 0%. Equity is marked at each close.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from moneytree.data.history import Bar

Weights = dict[str, float]


class Prices:
    """Point-in-time accessor: only data at or before `asof` is visible to strategies."""

    def __init__(self, bars: dict[str, list[Bar]]) -> None:
        self.bars = bars
        self.idx = {s: {b.day: i for i, b in enumerate(bs)} for s, bs in bars.items()}
        self._me: dict[str, list[Bar]] = {
            s: [b for i, b in enumerate(bs) if i + 1 == len(bs) or bs[i + 1].day.month != b.day.month]
            for s, bs in bars.items()
        }

    def count(self, sym: str, asof: date) -> int:
        """Number of bars at or before asof."""
        return len(self.history(sym, asof))

    def month_ends(self, sym: str, asof: date) -> list[float]:
        """Month-end adjusted closes up to asof; the last entry is the close on or before asof."""
        me = self._me.get(sym, [])
        lo, hi = 0, len(me)
        while lo < hi:
            mid = (lo + hi) // 2
            if me[mid].day <= asof:
                lo = mid + 1
            else:
                hi = mid
        out = [b.close for b in me[:lo]]
        hist = self.history(sym, asof)
        if hist and (lo == 0 or me[lo - 1].day != hist[-1].day):
            out.append(hist[-1].close)  # asof is mid-month: current month's close so far
        return out

    def history(self, sym: str, asof: date) -> list[Bar]:
        bs = self.bars.get(sym, [])
        lo, hi = 0, len(bs)
        while lo < hi:  # first index with day > asof
            mid = (lo + hi) // 2
            if bs[mid].day <= asof:
                lo = mid + 1
            else:
                hi = mid
        return bs[:lo]

    def bar(self, sym: str, day: date) -> Bar | None:
        i = self.idx.get(sym, {}).get(day)
        return None if i is None else self.bars[sym][i]


def month_end_closes(hist: list[Bar]) -> list[float]:
    """Adjusted close on the last available trading day of each month (the current month included)."""
    out: list[float] = []
    for i, b in enumerate(hist):
        if i + 1 == len(hist) or hist[i + 1].day.month != b.day.month:
            out.append(b.close)
    return out


@dataclass
class Result:
    days: list[date] = field(default_factory=list)
    equity: list[float] = field(default_factory=list)
    rebalances: int = 0  # rebalances that changed holdings (G1 "trades")
    turnover: float = 0.0  # sum of traded value / equity
    costs: float = 0.0
    exposure: list[float] = field(default_factory=list)  # invested fraction at each close


DUST = 1e-12
REBALANCE_BAND = 0.02  # ignore weight drifts below 2 percentage points


class _Sim:
    def __init__(self, prices: Prices, capital: float, slip: float, min_order: float) -> None:
        self.prices, self.slip, self.min_order = prices, slip, min_order
        self.shares: dict[str, float] = {}
        self.cash, self.unsettled = capital, 0.0
        self.last_px: dict[str, float] = {}
        self.res = Result()

    def equity(self) -> float:
        return self.cash + self.unsettled + sum(q * self.last_px[s] for s, q in self.shares.items())

    def buy(self, d: date, target: Weights) -> None:
        eq = self.equity()
        for s, w in sorted(target.items()):
            b = self.prices.bar(s, d)
            if b is None:
                continue
            spend = min(w * eq - self.shares.get(s, 0.0) * b.open, self.cash)
            if spend >= self.min_order:
                self.shares[s] = self.shares.get(s, 0.0) + spend / (b.open * (1 + self.slip))
                self.cash -= spend
                self.res.costs += spend * self.slip / (1 + self.slip)
                self.res.turnover += spend / eq

    def sell(self, d: date, target: Weights) -> None:
        eq = self.equity()
        for s in sorted(self.shares):
            b = self.prices.bar(s, d)
            if b is None:
                continue
            goal = target.get(s, 0.0) * eq
            excess = self.shares[s] * b.open - goal
            if excess >= self.min_order or (goal == 0 and self.shares[s] > 0):
                qty = min(self.shares[s], excess / b.open)
                self.shares[s] -= qty
                self.unsettled += qty * b.open * (1 - self.slip)
                self.res.costs += qty * b.open * self.slip
                self.res.turnover += qty * b.open / eq
        self.shares = {s: q for s, q in self.shares.items() if q > DUST}

    def mark(self, d: date) -> None:
        for s in self.prices.bars:
            b = self.prices.bar(s, d)
            if b is not None:
                self.last_px[s] = b.close
        eq = self.equity()
        self.res.days.append(d)
        self.res.equity.append(eq)
        self.res.exposure.append((eq - self.cash - self.unsettled) / eq if eq > 0 else 0.0)

    def needs_rebalance(self, target: Weights) -> bool:
        eq = self.equity()
        current = {s: q * self.last_px[s] / eq for s, q in self.shares.items()}
        return set(target) != set(current) or any(
            abs(target[s] - current.get(s, 0.0)) > REBALANCE_BAND for s in target
        )


def run(
    prices: Prices,
    calendar: list[date],
    strategy: Callable[[Prices, date], Weights],
    *,
    start: date,
    end: date,
    capital: float = 150.0,
    slip: float = 0.0005,
    k: float = 1.0,
    min_order: float = 1.0,
) -> Result:
    days = [d for d in calendar if start <= d <= end]
    month_end = {d for i, d in enumerate(days) if i + 1 == len(days) or days[i + 1].month != d.month}
    sim = _Sim(prices, capital, slip, min_order)
    to_sell: Weights | None = None
    to_buy: Weights | None = None
    for d in days:
        sim.cash, sim.unsettled = sim.cash + sim.unsettled, 0.0  # T+1: yesterday's proceeds settle
        if to_buy is not None:
            sim.buy(d, to_buy)
            to_buy = None
        if to_sell is not None:
            sim.sell(d, to_sell)
            to_sell, to_buy = None, to_sell
        sim.mark(d)
        if d in month_end and d != days[-1]:
            target = {s: w * k for s, w in strategy(prices, d).items() if w > 0}
            if sim.needs_rebalance(target):
                sim.res.rebalances += 1
                to_sell = target
    return sim.res
