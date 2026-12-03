"""Statistics for strategy validation gates (VALIDATION_PLAN §6.3). Standard library only.

References:
- Deflated Sharpe ratio: Bailey & López de Prado (2014), "The Deflated Sharpe Ratio", J. Portfolio Mgmt.
  PSR(SR0) = Phi((SR - SR0) * sqrt(T-1) / sqrt(1 - skew*SR + (kurt-1)/4 * SR^2)), SR per period;
  SR0 = sqrt(Var[SR]) * ((1-g)*Phi^-1(1-1/N) + g*Phi^-1(1-1/(N*e))), g = Euler-Mascheroni constant.
- Block bootstrap: circular block bootstrap (Politis & Romano 1992), fixed seed for reproducibility.
"""

from __future__ import annotations

import itertools
import math
import random
import statistics
from collections.abc import Sequence
from datetime import date

NORMAL = statistics.NormalDist()
EULER_GAMMA = 0.5772156649015329
TRADING_DAYS = 252


def returns(equity: Sequence[float]) -> list[float]:
    return [b / a - 1 for a, b in itertools.pairwise(equity) if a > 0]


def sharpe(rets: Sequence[float], periods: int = TRADING_DAYS) -> float:
    """Annualised Sharpe with a 0% risk-free rate (cash earns 0% in the model)."""
    if len(rets) < 2:  # noqa: PLR2004
        return 0.0
    sd = statistics.stdev(rets)
    return statistics.fmean(rets) / sd * math.sqrt(periods) if sd > 0 else 0.0


def cagr(equity: Sequence[float], days: Sequence[date]) -> float:
    years = (days[-1] - days[0]).days / 365.25
    return (equity[-1] / equity[0]) ** (1 / years) - 1 if years > 0 and equity[0] > 0 else 0.0


def max_drawdown(equity: Sequence[float]) -> float:
    peak, worst = equity[0], 0.0
    for v in equity:
        peak = max(peak, v)
        worst = max(worst, 1 - v / peak)
    return worst


def moments(rets: Sequence[float]) -> tuple[float, float]:
    """(skewness, kurtosis) — population estimates; kurtosis is not excess (normal = 3)."""
    mu = statistics.fmean(rets)
    m2 = statistics.fmean([(r - mu) ** 2 for r in rets])
    if m2 == 0:
        return 0.0, 3.0
    m3 = statistics.fmean([(r - mu) ** 3 for r in rets])
    m4 = statistics.fmean([(r - mu) ** 4 for r in rets])
    return m3 / m2**1.5, m4 / m2**2


def probabilistic_sharpe(rets: Sequence[float], sr_benchmark: float = 0.0) -> float:
    """PSR: probability the true per-period Sharpe exceeds sr_benchmark (per-period units)."""
    n = len(rets)
    sd = statistics.stdev(rets)
    if n < 3 or sd == 0:  # noqa: PLR2004
        return 0.0
    sr = statistics.fmean(rets) / sd
    g3, g4 = moments(rets)
    denom = 1 - g3 * sr + (g4 - 1) / 4 * sr**2
    if denom <= 0:
        return 0.0
    return NORMAL.cdf((sr - sr_benchmark) * math.sqrt(n - 1) / math.sqrt(denom))


def expected_max_sharpe(n_trials: int, sr_variance: float) -> float:
    """SR* : expected maximum per-period Sharpe among n_trials unskilled strategies."""
    if n_trials < 2:  # noqa: PLR2004
        return 0.0
    a = NORMAL.inv_cdf(1 - 1 / n_trials)
    b = NORMAL.inv_cdf(1 - 1 / (n_trials * math.e))
    return math.sqrt(sr_variance) * ((1 - EULER_GAMMA) * a + EULER_GAMMA * b)


def deflated_sharpe(rets: Sequence[float], n_trials: int, trial_sharpes: Sequence[float]) -> float:
    """DSR (gate G4). trial_sharpes are per-period Sharpes of all variants tried."""
    var = statistics.variance(trial_sharpes) if len(trial_sharpes) > 1 else 0.0  # sample var, conservative
    return probabilistic_sharpe(rets, expected_max_sharpe(n_trials, var))


def block_bootstrap_max_dd(
    rets: Sequence[float], *, block: int = 21, reps: int = 2000, seed: int = 20261203, q: float = 0.95
) -> float:
    """q-quantile of max drawdown over circular-block-bootstrapped return paths (gate G8)."""
    rng = random.Random(seed)  # noqa: S311  # nosec B311 - reproducible resampling, not security
    n = len(rets)
    dds: list[float] = []
    for _ in range(reps):
        path, eq = [1.0], 1.0
        while len(path) <= n:
            start = rng.randrange(n)
            for j in range(block):
                eq *= 1 + rets[(start + j) % n]
                path.append(eq)
        dds.append(max_drawdown(path[: n + 1]))
    dds.sort()
    return dds[min(len(dds) - 1, int(q * len(dds)))]


def bootstrap_sharpe_ci(
    rets: Sequence[float], *, block: int = 21, reps: int = 2000, seed: int = 20261203
) -> tuple[float, float]:
    """95% circular-block-bootstrap confidence interval of the annualised Sharpe."""
    rng = random.Random(seed)  # noqa: S311  # nosec B311
    n = len(rets)
    out: list[float] = []
    for _ in range(reps):
        sample: list[float] = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample.extend(rets[(start + j) % n] for j in range(block))
        out.append(sharpe(sample[:n]))
    out.sort()
    return out[int(0.025 * reps)], out[int(0.975 * reps) - 1]


def yearly_returns(equity: Sequence[float], days: Sequence[date]) -> dict[int, float]:
    out: dict[int, float] = {}
    start_val: dict[int, float] = {}
    prev = equity[0]
    for v, d in zip(equity, days, strict=True):
        start_val.setdefault(d.year, prev)
        out[d.year] = v / start_val[d.year] - 1
        prev = v
    return out
