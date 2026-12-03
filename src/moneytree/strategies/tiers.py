"""Capital-tier framework: which strategy structures are feasible at the current equity.

Nothing here is a fixed dollar ladder. Feasibility is derived from the account's equity, the GR-11
per-position max-loss ceiling (5% of equity) and current market inputs, so new structures unlock
automatically as equity grows. A structure may open positions only when it is BOTH feasible AND
listed in strategies/registry/approved/ (validated through VALIDATION_PLAN §6 and approved by the owner).

Max loss per position, by structure:
- long option: the premium paid (contract cost);
- cash-secured put: (strike - credit) x 100 (assignment and the stock going to zero);
- ETF position: position value x stress loss (the worst-case decline assumed for that asset class).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

MAX_LOSS_PCT = Decimal("0.05")  # GR-11 hard ceiling per position
MIN_FRACTIONAL_ORDER = Decimal(1)  # Robinhood fractional minimum, USD


@dataclass(frozen=True)
class MarketInputs:
    """Observed from live data each run. Defaults are the 2026-12-03 observations (study v1 report)."""

    cheapest_liquid_option_usd: Decimal = Decimal(10)  # contract cost at mid >= $0.10, spread <= 10%
    lowest_liquid_put_strike: Decimal = Decimal(5)
    typical_csp_credit: Decimal = Decimal("0.10")
    etf_stress_loss: Decimal = Decimal("0.50")  # equity ETFs fell ~55% in 2007-09


@dataclass(frozen=True)
class Feasibility:
    structure: str
    feasible: bool
    min_equity: Decimal
    detail: str


def long_option(equity: Decimal, m: MarketInputs) -> Feasibility:
    need = m.cheapest_liquid_option_usd / MAX_LOSS_PCT
    return Feasibility(
        "long_option",
        equity >= need,
        need,
        f"one contract costs >= ${m.cheapest_liquid_option_usd}; max loss must be <= 5% of equity",
    )


def cash_secured_put(equity: Decimal, m: MarketInputs) -> Feasibility:
    max_loss = (m.lowest_liquid_put_strike - m.typical_csp_credit) * 100
    need = max(max_loss / MAX_LOSS_PCT, m.lowest_liquid_put_strike * 100)
    return Feasibility(
        "cash_secured_put",
        equity >= need,
        need,
        f"max loss ${max_loss} (assignment, stock to zero) must be <= 5% of equity",
    )


def etf_allocation(equity: Decimal, m: MarketInputs, positions: int = 5) -> Feasibility:
    """Max weight per ETF so that weight x stress loss <= 5%; each slice must reach the $1 minimum."""
    max_weight = MAX_LOSS_PCT / m.etf_stress_loss
    need = MIN_FRACTIONAL_ORDER / max_weight
    return Feasibility(
        "etf_allocation",
        equity >= need and positions >= 1,
        need,
        f"each ETF capped at {max_weight:.0%} of equity (stress loss {m.etf_stress_loss:.0%}); "
        f"remainder in cash",
    )


def ladder(equity: Decimal, m: MarketInputs | None = None) -> list[Feasibility]:
    m = m or MarketInputs()
    return [etf_allocation(equity, m), long_option(equity, m), cash_secured_put(equity, m)]


def active(equity: Decimal, approved: set[str], m: MarketInputs | None = None) -> list[str]:
    """Structures allowed to open new positions: feasible AND owner-approved after validation."""
    return [f.structure for f in ladder(equity, m) if f.feasible and f.structure in approved]
