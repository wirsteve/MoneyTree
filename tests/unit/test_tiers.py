"""Capital-tier framework (GR-10/GR-11; small-account study v1)."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from moneytree.strategies.tiers import MAX_LOSS_PCT, MarketInputs, active, ladder


def test_at_150_only_etf_allocation_is_feasible() -> None:
    feas = {f.structure: f.feasible for f in ladder(Decimal(150))}
    assert feas == {"etf_allocation": True, "long_option": False, "cash_secured_put": False}


def test_thresholds_follow_gr11() -> None:
    by = {f.structure: f.min_equity for f in ladder(Decimal(0))}
    assert by["long_option"] == Decimal(200)  # $10 contract / 5%
    assert by["cash_secured_put"] == Decimal(9_800)  # ($5 - $0.10) x 100 / 5%
    assert by["etf_allocation"] == Decimal(10)  # $1 / 10% max weight


def test_nothing_active_without_approval() -> None:  # charter: owner approves each strategy version
    assert active(Decimal(1_000_000), approved=set()) == []
    assert active(Decimal(150), approved={"long_option", "etf_allocation"}) == ["etf_allocation"]


@given(
    st.decimals(min_value=0, max_value=10**7, places=2), st.decimals(min_value=1, max_value=1000, places=2)
)
def test_feasible_iff_max_loss_within_ceiling(equity: Decimal, cost: Decimal) -> None:
    lo = next(
        f
        for f in ladder(equity, MarketInputs(cheapest_liquid_option_usd=cost))
        if f.structure == "long_option"
    )
    assert lo.feasible == (cost <= equity * MAX_LOSS_PCT)


@given(
    st.decimals(min_value=0, max_value=10**6, places=2), st.decimals(min_value=0, max_value=10**6, places=2)
)
def test_monotone_in_equity(a: Decimal, b: Decimal) -> None:  # more capital never removes a structure
    lo, hi = sorted((a, b))
    low = {f.structure for f in ladder(lo) if f.feasible}
    high = {f.structure for f in ladder(hi) if f.feasible}
    assert low <= high
