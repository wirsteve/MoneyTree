"""Compounding, expectancy and risk-of-ruin calculations (REQUIREMENTS CG-01..CG-05; VALIDATION_PLAN G16-G18).

MoneyTree optimises long-run compounded account growth, not per-trade profit. The quantities that matter:

- Account return vs position return (CG-02): if a position with return r holds a fraction f of the account,
  the account moves f * r.
- Expectancy after costs (CG-03): E = p*W - (1-p)*L - c for a win/loss trade with round-trip cost c.
  The break-even win rate is p* = (L + c) / (W + L). A high win rate with a small target and a wide
  stop is not an edge unless p > p*.
- Growth rate (CG-01): wealth after n trades is prod(1 + f*r_i), so the per-trade growth rate is
  E[log(1 + f*r)], which is below f*E[r] by roughly f^2*Var(r)/2 (volatility drag).
- Kelly fraction: f* maximises E[log(1 + f*r)]. For a binary bet paying +W or -L on the stake,
  f* = p/L - (1-p)/W (Kelly 1956; Thorp 2006). A cash account caps f at 1 (no leverage).
- Growth-security frontier (MacLean, Ziemba & Blazenko 1992): betting a fraction lambda of full Kelly in
  continuous time, P(wealth ever falls to alpha of its start) = alpha^(2/lambda - 1).
- Ruin and halt probabilities (CG-04) are estimated by resampling the empirical trade returns.

Standard library only; deterministic for a given seed.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

HALT_FRACTION = 0.80  # charter: halt when equity falls 20% below starting capital (OI-2)
RUIN_FRACTION = 0.50  # "exhausted": half the capital gone; recovery needs +100%


def compound(capital: float, account_returns: Sequence[float]) -> float:
    for r in account_returns:
        capital *= 1 + r
    return capital


def account_return(position_return: float, fraction: float) -> float:
    """Account-level return of a position that held `fraction` of the account (CG-02)."""
    return position_return * fraction


def breakeven_win_rate(win: float, loss: float, cost: float) -> float:
    """Minimum win probability for zero expectancy with gain `win`, loss `loss` (both > 0), cost per trade."""
    return (loss + cost) / (win + loss)


def expectancy(p: float, win: float, loss: float, cost: float) -> float:
    return p * win - (1 - p) * loss - cost


def kelly_binary(p: float, win: float, loss: float) -> float:
    """Kelly fraction for a bet returning +win or -loss on the stake; 0 when there is no edge."""
    return max(0.0, p / loss - (1 - p) / win)


def log_growth(returns: Sequence[float], fraction: float) -> float:
    """Mean log growth per trade, E[log(1 + f*r)]; -inf if any trade would wipe out the account."""
    total = 0.0
    for r in returns:
        x = 1 + fraction * r
        if x <= 0:
            return -math.inf
        total += math.log(x)
    return total / len(returns)


def kelly_empirical(returns: Sequence[float], *, f_max: float = 1.0, tol: float = 1e-6) -> float:
    """Fraction in [0, f_max] maximising mean log growth of empirical returns (concave: golden section)."""
    if statistics.fmean(returns) <= 0:
        return 0.0
    worst = min(returns)
    hi = min(f_max, (-1 / worst) * (1 - 1e-9)) if worst < 0 else f_max
    lo = 0.0
    inv = (math.sqrt(5) - 1) / 2
    a, b = hi - inv * (hi - lo), lo + inv * (hi - lo)
    while hi - lo > tol:
        if log_growth(returns, a) < log_growth(returns, b):
            lo, a = a, b
            b = lo + inv * (hi - lo)
        else:
            hi, b = b, a
            a = hi - inv * (hi - lo)
    return (lo + hi) / 2


def prob_ever_below(alpha: float, kelly_multiple: float) -> float:
    """Growth-security frontier: P(wealth ever falls to alpha * start) at kelly_multiple of full Kelly."""
    if kelly_multiple >= 2:  # noqa: PLR2004
        return 1.0
    return float(alpha ** (2 / kelly_multiple - 1))


def kelly_fraction_for_ruin(alpha: float, max_probability: float) -> float:
    """Largest multiple of full Kelly whose P(ever falling to alpha * start) is at most max_probability."""
    return 2 / (1 + math.log(max_probability) / math.log(alpha))


@dataclass(frozen=True)
class Simulation:
    n_trades: int
    fraction: float
    median: float
    p05: float
    p95: float
    p_halt: float  # equity ever <= HALT_FRACTION * capital
    p_drawdown: float  # peak-to-trough drawdown ever >= 1 - HALT_FRACTION
    p_ruin: float  # equity ever <= RUIN_FRACTION * capital (if trading continued through the halt)
    p_loss: float  # ends below starting capital


def simulate(
    trade_returns: Sequence[float],
    *,
    fraction: float,
    n_trades: int,
    capital: float,
    reps: int = 2000,
    seed: int = 20261203,
    block: int = 1,
) -> Simulation:
    """Resample position returns (circular blocks of `block` trades) into n_trades-long account paths."""
    rng = random.Random(seed)  # noqa: S311  # nosec B311 - reproducible resampling, not security
    n = len(trade_returns)
    halt_level, ruin_level = HALT_FRACTION * capital, RUIN_FRACTION * capital
    ends: list[float] = []
    halts = dds = ruins = losses = 0
    for _ in range(reps):
        eq, peak, low, worst_dd = capital, capital, capital, 0.0
        done = 0
        while done < n_trades:
            start = rng.randrange(n)
            for j in range(min(block, n_trades - done)):
                eq = max(0.0, eq * (1 + fraction * trade_returns[(start + j) % n]))
                peak = max(peak, eq)
                low = min(low, eq)
                worst_dd = max(worst_dd, 1 - eq / peak if peak > 0 else 1.0)
            done += block
        ends.append(eq)
        halts += low <= halt_level
        ruins += low <= ruin_level
        dds += worst_dd >= 1 - HALT_FRACTION
        losses += eq < capital
    ends.sort()

    def q(p: float) -> float:
        return ends[min(reps - 1, int(p * reps))]

    return Simulation(
        n_trades, fraction, q(0.5), q(0.05), q(0.95), halts / reps, dds / reps, ruins / reps, losses / reps
    )


def largest_safe_fraction(
    trade_returns: Sequence[float],
    *,
    n_trades: int,
    capital: float,
    max_p_halt: float,
    reps: int = 2000,
    seed: int = 20261203,
    block: int = 1,
    f_max: float = 1.0,
) -> float:
    """Largest account fraction per trade (to 0.01) with positive log growth and P(halt) <= max_p_halt."""

    def ok(f: float) -> bool:
        if log_growth(trade_returns, f) <= 0:
            return False
        sim = simulate(
            trade_returns, fraction=f, n_trades=n_trades, capital=capital, reps=reps, seed=seed, block=block
        )
        return sim.p_halt <= max_p_halt

    best = 0.0
    for step in range(round(f_max * 100), 0, -1):  # descending grid; first passing value wins
        f = step / 100
        if ok(f):
            best = f
            break
    return best


def wilson_interval(wins: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson score interval for a win rate (Wilson 1927); (0, 1) when n == 0."""
    if n == 0:
        return 0.0, 1.0
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return centre - half, centre + half
