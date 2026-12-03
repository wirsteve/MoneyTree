"""Daily-bar backtester for short-horizon ETF trades in a cash account (study v2, CG-03, GR-05).

Timeline for each trading day d (all fills at the open, so no signal fills on the bar that produced it):
1. Proceeds of yesterday's sells settle (T+1). Buys use settled cash only, so no good-faith violations.
2. Pending exits fill at d's open less slippage; proceeds are unsettled until d+1.
3. Pending entries fill at d's open plus slippage, each sized to `fraction` x equity / slots, capped by
   settled cash and skipped below `min_order` (Robinhood dollar orders, fractional shares).
4. Positions are marked at d's close.
5. Exit rules and the time stop are evaluated on d's close; triggered exits fill at d+1's open.
6. Entry signals are evaluated on d's close for free slots; the best scores fill at d+1's open.

The optional `fill="close"` mode fills entries and exits at the signal bar's close instead. It assumes
the order is sent just before the close using a near-close snapshot; it is a sensitivity analysis only
(options-backtest-integrity rule 3) and is never used for selection.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Protocol

from moneytree.backtest.allocation import Prices


@dataclass(frozen=True)
class Context:
    prices: Prices
    calendar: list[date]  # exchange trading days (known in advance; not price data)
    i: int  # index of the decision day in calendar

    @property
    def today(self) -> date:
        return self.calendar[self.i]


@dataclass
class Position:
    symbol: str
    entry_day: date
    entry_px: float  # fill price incl. slippage
    shares: float
    held: int = 0  # closes observed since entry


class Rule(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def universe(self) -> tuple[str, ...]: ...
    @property
    def max_hold(self) -> int: ...

    def entry_score(self, ctx: Context, symbol: str) -> float | None: ...  # higher is better; None: no entry

    def exit_reason(self, ctx: Context, pos: Position) -> str | None: ...


@dataclass(frozen=True)
class Trade:
    symbol: str
    entry_day: date
    exit_day: date
    entry_px: float
    exit_px: float
    held: int
    reason: str

    @property
    def ret(self) -> float:
        """Position return net of slippage (both prices already include it)."""
        return self.exit_px / self.entry_px - 1


@dataclass
class SwingResult:
    days: list[date] = field(default_factory=list)
    equity: list[float] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)
    exposure: list[float] = field(default_factory=list)
    skipped_unsettled: int = 0  # signals not taken because cash had not settled
    skipped_min_order: int = 0


def run(  # noqa: PLR0912, PLR0915 - one linear day loop is easier to audit than split helpers
    prices: Prices,
    calendar: list[date],
    rule: Rule,
    *,
    start: date,
    end: date,
    capital: float = 150.0,
    slip: float = 0.0005,
    fraction: float = 1.0,
    slots: int = 1,
    min_order: float = 1.0,
    fill: Literal["open", "close"] = "open",
) -> SwingResult:
    idx = [i for i, d in enumerate(calendar) if start <= d <= end]
    res = SwingResult()
    cash, unsettled = capital, 0.0
    positions: dict[str, Position] = {}
    pending_exit: dict[str, str] = {}
    pending_entry: list[str] = []
    last_px: dict[str, float] = {}

    def equity() -> float:
        return cash + unsettled + sum(p.shares * last_px[p.symbol] for p in positions.values())

    def sell(sym: str, d: date, px: float, reason: str) -> None:
        nonlocal unsettled
        p = positions.pop(sym)
        out = px * (1 - slip)
        unsettled += p.shares * out
        res.trades.append(Trade(sym, p.entry_day, d, p.entry_px, out, p.held, reason))

    def buy(sym: str, d: date, px: float) -> None:
        nonlocal cash
        size = min(fraction * equity() / slots, cash)
        if size < min_order:
            if cash < min_order <= fraction * equity() / slots and unsettled > 0:
                res.skipped_unsettled += 1
            else:
                res.skipped_min_order += 1
            return
        fill_px = px * (1 + slip)
        positions[sym] = Position(sym, d, fill_px, size / fill_px)
        last_px[sym] = px
        cash -= size

    def decide(ctx: Context) -> tuple[dict[str, str], list[str]]:
        exits: dict[str, str] = {}
        for sym, p in positions.items():
            reason = rule.exit_reason(ctx, p)
            if reason is None and p.held >= rule.max_hold:
                reason = "time"
            if reason is not None:
                exits[sym] = reason
        free = slots - len(positions) + len(exits)
        scored: list[tuple[float, str]] = []
        for sym in rule.universe:
            if sym in positions or prices.bar(sym, ctx.today) is None:
                continue
            s = rule.entry_score(ctx, sym)
            if s is not None:
                scored.append((s, sym))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return exits, [s for _, s in scored[: max(0, free)]]

    for n, i in enumerate(idx):
        d = calendar[i]
        cash, unsettled = cash + unsettled, 0.0  # T+1 settlement
        if fill == "open":
            for sym, reason in sorted(pending_exit.items()):
                b = prices.bar(sym, d)
                if b is not None and sym in positions:
                    sell(sym, d, b.open, reason)
            pending_exit = {s: r for s, r in pending_exit.items() if s in positions}  # retry if no bar
            for sym in pending_entry:
                b = prices.bar(sym, d)
                if b is not None and sym not in positions:
                    buy(sym, d, b.open)
            pending_entry = []
        for p in positions.values():
            b = prices.bar(p.symbol, d)
            if b is not None:
                last_px[p.symbol] = b.close
                p.held += p.entry_day != d or fill == "close"
        if n + 1 < len(idx):
            ctx = Context(prices, calendar, i)
            exits, entries = decide(ctx)
            if fill == "open":
                pending_exit.update(exits)
                pending_entry = entries
            else:
                for sym, reason in sorted(exits.items()):
                    b = prices.bar(sym, d)
                    if b is not None:
                        sell(sym, d, b.close, reason)
                for sym in entries:
                    b = prices.bar(sym, d)
                    if b is not None:
                        buy(sym, d, b.close)
        else:
            for sym in sorted(positions):
                sell(sym, d, last_px[sym], "end")
        eq = equity()
        res.days.append(d)
        res.equity.append(eq)
        invested = sum(p.shares * last_px[p.symbol] for p in positions.values())
        res.exposure.append(invested / eq if eq > 0 else 0.0)
    return res


RuleFactory = Callable[[], Rule]
