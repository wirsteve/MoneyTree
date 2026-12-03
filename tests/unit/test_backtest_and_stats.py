"""Backtest engine and validation statistics (VALIDATION_PLAN §6.3; options-backtest-integrity rules 3-4)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from moneytree.backtest import allocation as alloc
from moneytree.backtest import long_options
from moneytree.data.history import Bar
from moneytree.strategies.allocation import above_sma, dual_momentum, momentum
from moneytree.validation import stats

R = [0.012, -0.004, 0.007, 0.015, -0.009, 0.003, 0.011, -0.002, 0.006, 0.009,
     -0.011, 0.014, 0.002, 0.005, -0.003, 0.010, 0.004, -0.006, 0.013, 0.001]  # fmt: skip


def weekdays(start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def series(days: list[date], f: object) -> list[Bar]:
    return [Bar(d, f(i), f(i)) for i, d in enumerate(days)]  # type: ignore[operator]


# ---------------- stats ----------------


def test_dsr_matches_tradingcalc() -> None:  # golden: TradingCalc 2.17.0 workflow.run_dsr, null_mean=true
    assert stats.deflated_sharpe(R, 5, [0.10, 0.25, 0.05, 0.30, 0.18]) == pytest.approx(
        0.928607272286201, abs=1e-9
    )


def test_drawdown_and_cagr() -> None:
    assert stats.max_drawdown([100, 120, 90, 130, 65]) == pytest.approx(0.5)
    assert stats.cagr([100, 121], [date(2020, 1, 1), date(2022, 1, 1)]) == pytest.approx(0.1, abs=1e-3)


def test_bootstrap_is_deterministic_and_bounded() -> None:
    a = stats.block_bootstrap_max_dd(R * 10, reps=200)
    assert a == stats.block_bootstrap_max_dd(R * 10, reps=200)
    assert 0 <= a < 1
    lo, hi = stats.bootstrap_sharpe_ci(R * 10, reps=200)
    assert lo < stats.sharpe(R * 10) < hi


# ---------------- allocation backtester ----------------


def test_no_lookahead_and_settlement_delay() -> None:
    days = weekdays(date(2020, 1, 1), 60)
    # Price jumps 10% at the open of the first trading day of February.
    feb = next(d for d in days if d.month == 2)
    bars = [Bar(d, 110.0 if d >= feb else 100.0, 110.0 if d >= feb else 100.0) for d in days]
    prices = alloc.Prices({"X": bars})
    res = alloc.run(prices, days, lambda p, t: {"X": 1.0}, start=days[0], end=days[-1], slip=0.0)
    # Signal at Jan 31 close -> sell leg on Feb 3 (nothing to sell) -> buy on Feb 4 at 110: no jump captured.
    assert res.equity[-1] == pytest.approx(150.0)


def test_costs_are_charged() -> None:
    days = weekdays(date(2020, 1, 1), 70)
    prices = alloc.Prices({"X": series(days, lambda i: 100.0)})
    res = alloc.run(prices, days, lambda p, t: {"X": 1.0}, start=days[0], end=days[-1], slip=0.001)
    assert res.equity[-1] == pytest.approx(150 / 1.001)
    assert res.costs > 0


def test_point_in_time_history() -> None:
    days = weekdays(date(2020, 1, 1), 10)
    p = alloc.Prices({"X": series(days, float)})
    assert [b.day for b in p.history("X", days[3])] == days[:4]


def test_signals_need_history() -> None:
    days = weekdays(date(2019, 1, 1), 300)
    p = alloc.Prices({"UP": series(days, lambda i: 100 + i), "DOWN": series(days, lambda i: 400 - i)})
    t = days[-1]
    assert above_sma(p, "UP", t) is True and above_sma(p, "DOWN", t) is False
    assert momentum(p, "UP", days[100], 12) is None  # < 273 trading days of history
    m = momentum(p, "UP", t, 12)
    assert m is not None and m > 0


def test_dual_momentum_goes_to_cash_when_all_negative(monkeypatch: pytest.MonkeyPatch) -> None:
    days = weekdays(date(2019, 1, 1), 300)
    p = alloc.Prices({"SPY": series(days, lambda i: 400 - i)})
    monkeypatch.setattr("moneytree.strategies.allocation.UNIVERSE", ("SPY",))
    assert dual_momentum(1, 12)(p, days[-1]) == {}


# ---------------- long-option proxy ----------------


def test_long_option_proxy_routes_through_riskgate() -> None:  # options-backtest-integrity rule 2
    days = weekdays(date(2019, 1, 1), 400)
    p = alloc.Prices({"SPY": series(days, lambda i: 300 + 0.2 * i)})
    vix = dict.fromkeys(days, 15.0)
    res = long_options.run(p, vix, days, "call", start=days[0], end=days[-1], slip=0.0025,
                           limits=long_options.limits_at(Decimal(150)))  # fmt: skip
    assert res.trades, "trend is up, calls should be opened"
    assert res.guard_rejections == len(res.trades)  # an ATM SPY call costs far more than 5% of $150
    assert "GR-10" in res.guard_reasons
    for t in res.trades:
        assert (t.exit_day - t.entry_day).days <= 30


def test_month_ends_cache_matches_reference() -> None:
    days = weekdays(date(2019, 1, 1), 400)
    p = alloc.Prices({"X": series(days, lambda i: 100 + i)})
    for asof in (days[50], days[199], days[-1]):
        assert p.month_ends("X", asof) == alloc.month_end_closes(p.history("X", asof))
