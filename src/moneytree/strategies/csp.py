"""Cash-secured put selection (trading-desk/CLAUDE.md "Look for new trades").

Filters (all must hold): put, 30-45 days to expiry, two-sided market with spread <= 10% of mid,
volume > 0, strike below spot, |delta| in [0.20, 0.30] from implied vol of the mid, collateral
(strike x 100) within the remaining budget. Ranked by annualised premium yield on collateral, then
by lower |delta|, then by symbol/strike for determinism. One candidate per underlying.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, Decimal

from moneytree.analytics.blackscholes import Inputs, delta, implied_vol
from moneytree.common.snapshot import Quote

MIN_DTE, MAX_DTE = 30, 45
MIN_ABS_DELTA, MAX_ABS_DELTA = 0.20, 0.30
MAX_SPREAD_RATIO = Decimal("0.10")
MULTIPLIER = 100
PENNY, NICKEL, PENNY_LIMIT = Decimal("0.01"), Decimal("0.05"), Decimal(3)


@dataclass(frozen=True)
class Candidate:
    quote: Quote
    dte: int
    iv: float
    delta: float
    limit_price: Decimal
    collateral: Decimal
    annual_yield: float

    def sort_key(self) -> tuple[float, float, str, Decimal]:
        return (-self.annual_yield, abs(self.delta), self.quote.symbol, self.quote.strike)


def tick_round_down(price: Decimal) -> Decimal:
    """Round a sell price down to a valid tick (penny-program rule: 0.01 under $3, 0.05 at/above)."""
    tick = PENNY if price < PENNY_LIMIT else NICKEL
    return (price / tick).to_integral_value(rounding=ROUND_DOWN) * tick


def assess(q: Quote, spot: Decimal, today: date, rate: float) -> Candidate | str:  # noqa: PLR0911 - filter chain
    """A Candidate, or the reason the contract is rejected."""
    dte = (q.expiration - today).days
    if q.option_type != "put":
        return "not a put"
    if not MIN_DTE <= dte <= MAX_DTE:
        return f"{dte} DTE outside {MIN_DTE}-{MAX_DTE}"
    ratio = q.spread_ratio
    if ratio is None or ratio > MAX_SPREAD_RATIO:
        return "no two-sided market or spread > 10% of mid"
    if q.volume <= 0:
        return "no volume"
    if q.strike >= spot:
        return "strike not below spot"
    iv = implied_vol(float(q.mid), float(spot), float(q.strike), float(dte), kind="put", rate=rate)
    if iv is None:
        return "implied volatility not identifiable"
    d = delta(Inputs(float(spot), float(q.strike), float(dte), iv, rate), "put")
    if not MIN_ABS_DELTA <= abs(d) <= MAX_ABS_DELTA:
        return f"delta {d:.2f} outside -{MAX_ABS_DELTA:.2f}..-{MIN_ABS_DELTA:.2f}"
    limit = tick_round_down(q.mid)
    if limit <= 0:
        return "premium rounds to zero"
    collateral = q.strike * MULTIPLIER
    annual = float(limit / q.strike) * 365.0 / dte
    return Candidate(q, dte, iv, d, limit, collateral, annual)


def select(
    chains: dict[str, tuple[Quote, ...]],
    spots: dict[str, Decimal],
    symbols: Iterable[str],
    *,
    today: date,
    rate: float,
    budget: Decimal,
    max_collateral: Decimal,
    exclude: set[str],
    max_new: int,
) -> list[Candidate]:
    """Best candidate per symbol, greedily within budget, at most `max_new`."""
    best: list[Candidate] = []
    for sym in sorted(set(symbols) - exclude):
        spot = spots.get(sym)
        if spot is None or spot <= 0:
            continue
        ok = [
            c
            for q in chains.get(sym, ())
            if isinstance(c := assess(q, spot, today, rate), Candidate) and c.collateral <= max_collateral
        ]
        if ok:
            best.append(min(ok, key=Candidate.sort_key))
    chosen: list[Candidate] = []
    for c in sorted(best, key=Candidate.sort_key):
        if len(chosen) >= max_new:
            break
        if c.collateral <= budget:
            chosen.append(c)
            budget -= c.collateral
    return chosen
