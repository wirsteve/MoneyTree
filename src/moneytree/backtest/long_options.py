"""Proxy backtest of buying ~30-day ATM SPY options (variants O1/O2, small-account study v1).

Prices come from Black-Scholes with IV = VIX/100 because no historical option quotes are available
without a paid data source (ADR-004). VIX is a 30-day, strike-weighted implied volatility, so this proxy
ignores skew. That understates OTM put cost and may misstate ATM prices by a few vol points; the
report discloses this. Total-return-adjusted SPY prices plus q = 1.5% slightly double-count dividends
over 3-week holds (negligible against the effects measured).

Rules (pre-registered): signal at month-end close t; enter at the t+1 open; mark at each close; exit at
the next open after the first close with mark >= 1.5x or <= 0.5x entry premium, or after 15 trading
days (GR-07: far from expiry). Fills: mid with adverse slippage `slip` (fraction of premium). Every
entry is routed through riskgate.guard.decide with the given limits; rejections are counted (gate G14).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from moneytree.analytics.blackscholes import Inputs, Kind, price
from moneytree.backtest.allocation import Prices
from moneytree.strategies.allocation import above_sma
from riskgate.guard import ET, Context, decide
from riskgate.limits import Limits

RATE, DIV_YIELD = 0.02, 0.015
DTE = 30
MAX_HOLD = 15
TAKE, STOP = 1.5, 0.5
PLACE = "mcp__robinhood__place_option_order"


@dataclass(frozen=True)
class Trade:
    entry_day: date
    exit_day: date
    kind: Kind
    entry: float  # premium per share paid
    exit: float  # premium per share received
    reason: str

    @property
    def ret(self) -> float:
        return self.exit / self.entry - 1


@dataclass
class OptionResult:
    trades: list[Trade] = field(default_factory=list)
    guard_rejections: int = 0
    guard_reasons: dict[str, int] = field(default_factory=dict)


def _bs(spot: float, strike: float, days: float, vix: float, kind: Kind) -> float:
    return price(Inputs(spot, strike, max(days, 1e-3), max(vix / 100, 0.01), RATE, DIV_YIELD), kind)


def _guard(
    kind: Kind, day: date, strike: float, *, premium: float, limits: Limits, res: OptionResult
) -> None:
    order = {
        "symbol": "SPY",
        "option_type": kind,
        "strike_price": f"{strike:.0f}",
        "expiration_date": (day + timedelta(days=DTE)).isoformat(),
        "action": "buy_to_open",
        "order_type": "limit",
        "limit_price": f"{premium:.2f}",
        "quantity": 1,
        "time_in_force": "gfd",
    }
    now = datetime.combine(day, time(10, 0), ET).astimezone(UTC)
    d = decide(PLACE, order, Context(limits=limits, now=now, guard_verified=True, desk_mode=True))
    if not d.allow:
        res.guard_rejections += 1
        for r in d.reasons:
            code = r.split(":")[0]
            res.guard_reasons[code] = res.guard_reasons.get(code, 0) + 1


def run(
    prices: Prices,
    vix: dict[date, float],
    calendar: list[date],
    kind: Kind,
    *,
    start: date,
    end: date,
    slip: float,
    limits: Limits,
) -> OptionResult:
    days = [d for d in calendar if start <= d <= end]
    res = OptionResult()
    i = 0
    while i < len(days) - 1:
        t = days[i]
        month_end = days[i + 1].month != t.month
        trend = above_sma(prices, "SPY", t) if month_end else None
        wanted = trend is not None and ((kind == "call") == trend)
        if not (wanted and t in vix):
            i += 1
            continue
        entry_day = days[i + 1]
        b = prices.bar("SPY", entry_day)
        if b is None:
            i += 1
            continue
        strike, expiry = b.open, entry_day + timedelta(days=DTE)
        paid = _bs(b.open, strike, DTE, vix[t], kind) * (1 + slip)
        _guard(kind, entry_day, strike, premium=paid, limits=limits, res=res)
        j, reason = i + 1, "time"
        while j < len(days) - 1:
            d = days[j]
            c = prices.bar("SPY", d)
            held = j - (i + 1) + 1
            if c is not None and d in vix:
                mark = _bs(c.close, strike, (expiry - d).days, vix[d], kind)
                if mark >= TAKE * paid:
                    reason = "take"
                elif mark <= STOP * paid:
                    reason = "stop"
                if reason != "time" or held >= MAX_HOLD:
                    break
            j += 1
        exit_day = days[j + 1] if j + 1 < len(days) else days[j]
        o = prices.bar("SPY", exit_day)
        v = vix.get(days[j], vix[t])
        spot = o.open if o is not None else strike
        got = _bs(spot, strike, (expiry - exit_day).days, v, kind) * (1 - slip)
        res.trades.append(Trade(entry_day, exit_day, kind, paid, got, reason))
        i = days.index(exit_day) + 1 if exit_day in days else len(days)
    return res


def limits_at(equity: Decimal) -> Limits:
    """Limits the guard would apply at this equity: GR-11 ceiling of 5% of equity per position."""
    return Limits(watchlist=("SPY",), max_premium_per_order_usd=equity * Decimal("0.05"))
