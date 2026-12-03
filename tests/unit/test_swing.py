"""Swing backtester (GR-05 settled cash, look-ahead) and pre-registered rules M1-M4 (study v2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pytest

from moneytree.backtest import swing
from moneytree.backtest.allocation import Prices
from moneytree.data.history import Bar
from moneytree.strategies import swing as rules


def weekdays(start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


@dataclass(frozen=True)
class OnDays:
    """Test rule: enter SYM on given decision days, exit after `hold` closes."""

    enter: frozenset[date]
    name: str = "T"
    universe: tuple[str, ...] = ("AAA",)
    max_hold: int = 2

    def entry_score(self, ctx: swing.Context, symbol: str) -> float | None:
        return 1.0 if ctx.today in self.enter else None

    def exit_reason(self, ctx: swing.Context, pos: swing.Position) -> str | None:
        return None


def flat_prices(days: list[date], opens: list[float], closes: list[float]) -> Prices:
    return Prices(
        {"AAA": [Bar(d, o, c, max(o, c), min(o, c)) for d, o, c in zip(days, opens, closes, strict=True)]}
    )


def test_entry_fills_next_open_not_signal_close() -> None:  # options-backtest-integrity rule 3
    days = weekdays(date(2024, 1, 1), 8)
    opens = [100, 101, 102, 103, 104, 105, 106, 107]
    closes = [100.5, 101.5, 102.5, 103.5, 104.5, 105.5, 106.5, 107.5]
    res = swing.run(flat_prices(days, opens, closes), days, OnDays(frozenset({days[1]})),
                    start=days[0], end=days[-1], slip=0.0)  # fmt: skip
    t = res.trades[0]
    assert t.entry_day == days[2] and t.entry_px == 102  # open after the signal day
    assert t.exit_day == days[5] and t.exit_px == 105  # time stop after 2 closes held, next open
    assert t.reason == "time"


def test_slippage_charged_both_sides() -> None:  # CG-03
    days = weekdays(date(2024, 1, 1), 6)
    p = flat_prices(days, [100.0] * 6, [100.0] * 6)
    res = swing.run(p, days, OnDays(frozenset({days[0]})), start=days[0], end=days[-1], slip=0.001)
    assert res.trades[0].ret == pytest.approx(0.999 / 1.001 - 1)
    assert res.equity[-1] == pytest.approx(150 * 0.999 / 1.001)


def test_buys_wait_for_settled_cash() -> None:  # GR-05: no buying with unsettled sale proceeds
    days = weekdays(date(2024, 1, 1), 10)
    p = flat_prices(days, [100.0] * 10, [100.0] * 10)
    p = Prices({"AAA": p.bars["AAA"], "BBB": [Bar(d, 50.0, 50.0, 50.0, 50.0) for d in days]})
    # AAA's exit decided on day 3's close fills at day 4's open; BBB signalled on day 3 would also fill day 4.
    rule = OnDays(frozenset({days[0], days[3]}), universe=("AAA", "BBB"))
    res = swing.run(p, days, rule, start=days[0], end=days[-1], slip=0.0)
    assert res.trades[0].exit_day == days[4]
    assert res.skipped_unsettled == 1  # proceeds unsettled at day 4's open: no re-entry that day


def test_fraction_keeps_cash_in_reserve() -> None:  # CG-05
    days = weekdays(date(2024, 1, 1), 6)
    p = flat_prices(days, [100.0] * 6, [110.0] * 6)
    res = swing.run(p, days, OnDays(frozenset({days[0]})), start=days[0], end=days[2],
                    slip=0.0, fraction=0.25)  # fmt: skip
    assert res.exposure[1] == pytest.approx(0.25 * 1.1 / (0.75 + 0.25 * 1.1))


def test_min_order_blocks_dust() -> None:  # Robinhood dollar orders start at USD 1
    days = weekdays(date(2024, 1, 1), 5)
    p = flat_prices(days, [100.0] * 5, [100.0] * 5)
    res = swing.run(p, days, OnDays(frozenset({days[0]})), start=days[0], end=days[-1],
                    capital=150.0, fraction=0.005, slip=0.0)  # fmt: skip
    assert not res.trades and res.skipped_min_order == 1


def test_rsi_wilder_extremes() -> None:
    assert rules.rsi([float(x) for x in range(1, 30)]) == 100.0
    falling = [float(x) for x in range(30, 1, -1)]
    assert rules.rsi(falling) == pytest.approx(0.0)
    assert rules.rsi([1.0, 2.0]) is None


def test_rsi_pullback_requires_uptrend_and_oversold() -> None:
    days = weekdays(date(2020, 1, 1), 260)
    closes = [100 + i * 0.5 for i in range(258)] + [220.0, 215.0]  # long uptrend, two sharp down days
    bars = [Bar(d, c, c, c, c) for d, c in zip(days, closes, strict=True)]
    ctx = swing.Context(Prices({"SPY": bars}), days, len(days) - 1)
    rule = rules.RULES["M1"]
    assert rule.entry_score(ctx, "SPY") is not None
    down = [Bar(d, 300 - i * 0.5, 300 - i * 0.5) for i, d in enumerate(days)]
    ctx2 = swing.Context(Prices({"SPY": down}), days, len(days) - 1)
    assert rule.entry_score(ctx2, "SPY") is None  # below the 200-day SMA


def test_ibs_needs_high_low() -> None:
    d = [date(2024, 1, 2)]
    ctx = swing.Context(Prices({"SPY": [Bar(d[0], 10, 10)]}), d, 0)
    assert rules.ibs(ctx, "SPY") is None
    ctx = swing.Context(Prices({"SPY": [Bar(d[0], 10, 11, 12, 10)]}), d, 0)
    assert rules.ibs(ctx, "SPY") == pytest.approx(0.5)


def test_turn_of_month_calendar() -> None:
    cal = weekdays(date(2024, 1, 22), 20)  # 2024-01-22 .. 2024-02-16
    p = Prices({"SPY": [Bar(d, 100.0, 100.0, 100.0, 100.0) for d in cal]})
    res = swing.run(p, cal, rules.RULES["M4"], start=cal[0], end=cal[-1], slip=0.0)
    t = res.trades[0]
    assert t.entry_day == date(2024, 1, 31)  # last trading day of January
    assert t.exit_day == date(2024, 2, 6)  # fourth trading day of February
