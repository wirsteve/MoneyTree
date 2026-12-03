"""Compounding and risk-of-ruin engine (CG-01 .. CG-05, VALIDATION_PLAN G16-G18)."""

from __future__ import annotations

import math

import pytest

from moneytree.validation import growth as g


def test_charter_example_25_gains_of_2pct_beat_one_50pct_gain() -> None:  # CG-02
    assert g.compound(150.0, [0.02] * 25) == pytest.approx(246.09, abs=0.01)
    assert g.compound(150.0, [0.50]) == pytest.approx(225.0)


def test_account_return_is_fraction_times_position_return() -> None:  # CG-02
    # A +10% position holding 30% of the account moves the account +3%.
    assert g.account_return(0.10, 0.30) == pytest.approx(0.03)


def test_breakeven_win_rate_includes_costs() -> None:  # CG-03
    # +2% target, -2% stop, 0.1% round-trip cost: need (0.02+0.001)/(0.04) = 52.5% wins.
    assert g.breakeven_win_rate(0.02, 0.02, 0.001) == pytest.approx(0.525)
    # High win rate is not edge: +1% target vs -4% stop needs > 80% wins before costs.
    assert g.breakeven_win_rate(0.01, 0.04, 0.0) == pytest.approx(0.80)


def test_expectancy_net_of_costs() -> None:
    assert g.expectancy(0.6, 0.02, 0.02, 0.001) == pytest.approx(0.6 * 0.02 - 0.4 * 0.02 - 0.001)


def test_kelly_binary_closed_form() -> None:  # CG-05
    # Even-money bet, p = 0.55: f* = p - q = 0.10. Here as returns +W / -L on the stake.
    assert g.kelly_binary(0.55, 1.0, 1.0) == pytest.approx(0.10)
    assert g.kelly_binary(0.40, 1.0, 1.0) == 0.0  # no edge: bet nothing


def test_empirical_kelly_matches_binary_closed_form() -> None:
    rets = [0.02] * 60 + [-0.02] * 40  # p = 0.6, W = L = 2% -> f* = (p - q)/0.02 = 10
    assert g.kelly_empirical(rets, f_max=20.0) == pytest.approx(10.0, abs=1e-3)
    assert g.kelly_empirical(rets, f_max=1.0) == pytest.approx(1.0)  # cash account: no leverage


def test_log_growth_and_volatility_drag() -> None:
    # +10% then -10% is a loss: geometric growth < arithmetic mean (volatility drag).
    assert g.log_growth([0.10, -0.10], 1.0) < 0
    assert g.log_growth([0.10, -0.10], 1.0) == pytest.approx(0.5 * math.log(1.1 * 0.9))
    assert g.log_growth([0.5, -1.0], 1.0) == -math.inf  # a total loss ends compounding


def test_kelly_frontier_matches_tradingcalc() -> None:  # golden: TradingCalc 2.17.0 kelly_frontier
    assert g.prob_ever_below(0.8, 0.5) == pytest.approx(0.512, abs=1e-12)
    assert g.kelly_fraction_for_ruin(0.8, 0.05) == pytest.approx(0.1386468838532139, abs=1e-12)


def test_simulation_is_reproducible_and_bounded() -> None:  # CG-04
    rets = [0.01] * 7 + [-0.015] * 3
    a = g.simulate(rets, fraction=1.0, n_trades=50, capital=150.0, reps=500, seed=7)
    b = g.simulate(rets, fraction=1.0, n_trades=50, capital=150.0, reps=500, seed=7)
    assert a == b
    assert 0.0 <= a.p_halt <= 1.0 and 0.0 <= a.p_ruin <= a.p_halt
    assert a.p05 <= a.median <= a.p95


def test_simulation_detects_ruin_for_negative_edge() -> None:
    rets = [0.01] * 5 + [-0.03] * 5  # negative expectancy
    s = g.simulate(rets, fraction=1.0, n_trades=200, capital=150.0, reps=400, seed=1)
    assert s.p_halt > 0.95 and s.median < 150.0


def test_smaller_fraction_lowers_halt_probability() -> None:
    rets = [0.02] * 55 + [-0.02] * 45
    full = g.simulate(rets, fraction=1.0, n_trades=100, capital=150.0, reps=600, seed=3)
    tenth = g.simulate(rets, fraction=0.1, n_trades=100, capital=150.0, reps=600, seed=3)
    assert tenth.p_halt < full.p_halt


def test_largest_safe_fraction_respects_halt_budget() -> None:  # CG-05
    rets = [0.02] * 55 + [-0.02] * 45
    f = g.largest_safe_fraction(rets, n_trades=100, capital=150.0, max_p_halt=0.05, reps=600, seed=3)
    assert 0.0 < f <= 1.0
    assert g.simulate(rets, fraction=f, n_trades=100, capital=150.0, reps=600, seed=3).p_halt <= 0.05


def test_no_positive_fraction_when_expectancy_negative() -> None:
    rets = [0.01] * 5 + [-0.03] * 5
    assert g.largest_safe_fraction(rets, n_trades=100, capital=150.0, max_p_halt=0.05, reps=200) == 0.0


def test_wilson_interval_known_value() -> None:
    z2 = 1.959963984540054**2
    assert g.wilson_interval(0, 10) == pytest.approx((0.0, z2 / (10 + z2)))  # analytic: x = 0
    lo, hi = g.wilson_interval(13, 33)  # trader-timemachine example: 13 targets in 33 triggers
    assert lo == pytest.approx(0.24683, abs=1e-5) and hi == pytest.approx(0.56317, abs=1e-5)
    assert g.wilson_interval(0, 0) == (0.0, 1.0)
