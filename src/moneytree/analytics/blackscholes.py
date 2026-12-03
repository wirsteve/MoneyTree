"""Black-Scholes-Merton price, delta and implied volatility (European, continuous dividend yield).

Floats are used here (numerical analytics, CLAUDE.md); callers convert to Decimal at the order boundary.
Conventions: time in years = calendar days / 365; rates and yields are continuous, as decimals.
Reference: Hull, *Options, Futures and Other Derivatives*, ch. 15 and 17 (generalised BSM with yield q).
Cross-checked against TradingCalc 2.17.0 (tests/golden/tradingcalc_bs.json).

American options (all US equity/ETF options) are worth at least the European value; for the short-dated,
out-of-the-money puts this platform trades the early-exercise premium is small, so BSM delta is used
as a screening estimate only, never as a price to trade at.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

Kind = Literal["call", "put"]
DAYS_PER_YEAR = 365.0
IV_LOW, IV_HIGH = 1e-4, 5.0  # 0.01% .. 500% annualised
IV_TOL = 1e-7
IV_MAX_ITER = 200


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


@dataclass(frozen=True)
class Inputs:
    spot: float
    strike: float
    days: float
    vol: float  # annualised, decimal (0.22 = 22%)
    rate: float = 0.0
    div_yield: float = 0.0

    def __post_init__(self) -> None:
        if min(self.spot, self.strike, self.days, self.vol) <= 0:
            raise ValueError("spot, strike, days and vol must be positive")

    @property
    def t(self) -> float:
        return self.days / DAYS_PER_YEAR


def d1_d2(x: Inputs) -> tuple[float, float]:
    sig_rt = x.vol * math.sqrt(x.t)
    d1 = (math.log(x.spot / x.strike) + (x.rate - x.div_yield + 0.5 * x.vol**2) * x.t) / sig_rt
    return d1, d1 - sig_rt


def price(x: Inputs, kind: Kind) -> float:
    d1, d2 = d1_d2(x)
    df_q, df_r = math.exp(-x.div_yield * x.t), math.exp(-x.rate * x.t)
    if kind == "call":
        return x.spot * df_q * norm_cdf(d1) - x.strike * df_r * norm_cdf(d2)
    return x.strike * df_r * norm_cdf(-d2) - x.spot * df_q * norm_cdf(-d1)


def delta(x: Inputs, kind: Kind) -> float:
    d1, _ = d1_d2(x)
    df_q = math.exp(-x.div_yield * x.t)
    return df_q * norm_cdf(d1) if kind == "call" else -df_q * norm_cdf(-d1)


def vega(x: Inputs) -> float:
    """Price change per 1.00 (100 vol points) change in volatility."""
    d1, _ = d1_d2(x)
    return x.spot * math.exp(-x.div_yield * x.t) * norm_pdf(d1) * math.sqrt(x.t)


def no_arbitrage_bounds(
    spot: float, strike: float, days: float, *, rate: float, q: float, kind: Kind
) -> tuple[float, float]:
    t = days / DAYS_PER_YEAR
    s, k = spot * math.exp(-q * t), strike * math.exp(-rate * t)
    return (max(s - k, 0.0), s) if kind == "call" else (max(k - s, 0.0), k)


def implied_vol(
    target: float,
    spot: float,
    strike: float,
    days: float,
    *,
    kind: Kind,
    rate: float = 0.0,
    div_yield: float = 0.0,
) -> float | None:
    """Volatility that reproduces `target`, by bisection (monotone in vol, always converges).

    Returns None when the price is outside no-arbitrage bounds or not identifiable in [IV_LOW, IV_HIGH].
    """
    if min(target, spot, strike, days) <= 0:
        return None
    lo_b, hi_b = no_arbitrage_bounds(spot, strike, days, rate=rate, q=div_yield, kind=kind)
    if not lo_b < target < hi_b:
        return None

    def f(v: float) -> float:
        return price(Inputs(spot, strike, days, v, rate, div_yield), kind) - target

    lo, hi = IV_LOW, IV_HIGH
    if f(lo) > 0 or f(hi) < 0:
        return None
    for _ in range(IV_MAX_ITER):
        mid = 0.5 * (lo + hi)
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid
        if hi - lo < IV_TOL:
            break
    return 0.5 * (lo + hi)
