"""ETF desk plan (moneytree.desk.etf): M1 on SPY with completed bars, settled cash and the G16 halt."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from moneytree.common.snapshot import DailyBar, parse
from moneytree.desk import etf
from moneytree.desk.plan import build
from riskgate.guard import Context
from riskgate.limits import Limits

WED_10AM_ET = datetime(2026, 12, 2, 15, 0, tzinfo=UTC)
TODAY = date(2026, 12, 2)


def weekdays_before(day: date, n: int) -> list[date]:
    out: list[date] = []
    d = day - timedelta(days=1)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def bars(*, dip: bool, n: int = 230) -> list[dict[str, Any]]:
    """A steady uptrend; with dip=True the last two sessions fall ~1.5% each (RSI(2) < 10, above SMA200)."""
    days = weekdays_before(TODAY, n)
    closes = [500 * (1.001**i) for i in range(n)]
    if dip:
        closes[-2] = closes[-3] * 0.985
        closes[-1] = closes[-2] * 0.985
    rows = []
    for d, c in zip(days, closes, strict=True):
        rows.append({"date": d.isoformat(), "open": c, "high": c * 1.004, "low": c * 0.996, "close": c})
    return rows


def snap(**over: Any) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "as_of": WED_10AM_ET.isoformat(),
        "free_settled_cash": "150.00",
        "total_equity": "150.00",
        "underlyings": {},
        "chains": {},
        "bars": {"SPY": bars(dip=True)},
    }
    last = raw["bars"]["SPY"][-1]["close"]
    raw["equity_quotes"] = {"SPY": {"bid": f"{last:.2f}", "ask": f"{last + 0.02:.2f}"}}
    raw.update(over)
    return raw


def guard_ctx(limits: Limits | None = None, **kw: Any) -> Context:
    return Context(limits=limits or Limits(), now=WED_10AM_ET, guard_verified=True, desk_mode=True, **kw)


def test_signal_without_guard_approval_plans_nothing() -> None:  # GR-06 still blocks buys today
    out = etf.plan_etf(parse(snap()), WED_10AM_ET, ctx=guard_ctx(), opens_allowed=True)
    assert out.opens == []
    assert any("GR-06" in n for n in out.notes)


def test_no_signal_in_steady_uptrend() -> None:
    out = etf.plan_etf(
        parse(snap(bars={"SPY": bars(dip=False)})), WED_10AM_ET, ctx=guard_ctx(), opens_allowed=True
    )
    assert out.opens == [] and any("no M1 signal" in n for n in out.notes)


def test_buy_amount_uses_fraction_settled_cash_and_cap() -> None:  # CG-05, GR-10
    assert etf.buy_amount(Decimal(150), Decimal(150)) == Decimal("49.50")
    assert etf.buy_amount(Decimal(150), Decimal(20)) == Decimal("20.00")  # unsettled cash is not used
    assert etf.buy_amount(Decimal(150), Decimal(150), Decimal(40)) == Decimal("40.00")
    assert etf.buy_amount(Decimal("100.03"), Decimal(150)) == Decimal("33.00")  # cents round down


def test_halt_at_80_percent_of_start() -> None:  # G16
    out = etf.plan_etf(
        parse(snap(total_equity="120.00", free_settled_cash="120.00")),
        WED_10AM_ET,
        ctx=guard_ctx(),
        opens_allowed=True,
    )
    assert out.opens == [] and any(e.startswith("OWNER ACTION") for e in out.exceptions)


def test_todays_forming_bar_is_ignored() -> None:  # completed-bar rule
    rows = bars(dip=True)
    rows.append({"date": TODAY.isoformat(), "open": 1, "high": 1, "low": 1, "close": 1})
    done, problem = etf.check_bars(parse(snap(bars={"SPY": rows})).bars["SPY"], TODAY)  # type: ignore[index]
    assert problem is None and done[-1].day < TODAY


def test_bad_bars_fail_closed() -> None:
    good = bars(dip=True)
    cases = {
        "need 200": good[-150:],
        "inconsistent": [*good[:-1], {**good[-1], "low": good[-1]["close"] * 1.01}],
        "implausible": [
            *good[:-1],
            {**good[-1], "close": good[-1]["close"] * 1.3, "high": good[-1]["close"] * 1.3},
        ],
        "gap": good[:100] + good[110:],
        "stale": [
            {**b, "date": (date.fromisoformat(b["date"]) - timedelta(days=14)).isoformat()} for b in good
        ],
    }
    for expected, rows in cases.items():
        out = etf.plan_etf(parse(snap(bars={"SPY": rows})), WED_10AM_ET, ctx=guard_ctx(), opens_allowed=True)
        assert out.opens == [] and any(expected in e for e in out.exceptions), (expected, out)


def test_exit_when_close_above_sma5_and_sell_allowed_when_halted() -> None:  # GR-16: closing always works
    rows = bars(dip=False)
    pos = [{"symbol": "SPY", "quantity": "0.0800", "avg_price": "600", "opened_on": rows[-3]["date"]}]
    out = etf.plan_etf(
        parse(snap(bars={"SPY": rows}, equity_positions=pos)),
        WED_10AM_ET,
        ctx=guard_ctx(halted=True),
        opens_allowed=False,
    )
    assert len(out.closes) == 1
    sell = out.closes[0]
    assert sell["side"] == "sell" and sell["quantity"] == "0.0800" and "sma5" in sell["reason"]


def test_time_stop_after_ten_closes() -> None:
    rows = bars(dip=True)  # close below SMA5: the rule's own exit does not fire
    for held, expect in ((9, 0), (10, 1)):
        opened = rows[-(held + 1)]["date"]
        pos = [{"symbol": "SPY", "quantity": "0.08", "avg_price": "600", "opened_on": opened}]
        out = etf.plan_etf(
            parse(snap(equity_positions=pos)), WED_10AM_ET, ctx=guard_ctx(), opens_allowed=True
        )
        assert len(out.closes) == expect, held
        assert out.opens == []  # never adds while holding


def test_missing_open_date_is_flagged() -> None:
    pos = [{"symbol": "SPY", "quantity": "0.08", "avg_price": "600"}]
    out = etf.plan_etf(parse(snap(equity_positions=pos)), WED_10AM_ET, ctx=guard_ctx(), opens_allowed=True)
    assert any("no opened_on" in e for e in out.exceptions)


def test_quote_checks_block_entry_before_the_guard() -> None:
    wide = {"SPY": {"bid": "500", "ask": "510"}}
    far = {"SPY": {"bid": "400", "ask": "400.02"}}
    for quotes, text in ((wide, "spread"), (far, "from the last close"), ({}, "no two-sided")):
        out = etf.plan_etf(
            parse(snap(equity_quotes=quotes)), WED_10AM_ET, ctx=guard_ctx(), opens_allowed=True
        )
        assert out.opens == [] and any(text in e for e in out.exceptions), text


def test_build_merges_etf_plan_and_respects_session() -> None:
    plan = build(parse(snap()), Limits(), WED_10AM_ET, halted=True)
    assert plan.opens == [] and "kill switch on: no new positions" in plan.notes
    old = parse(snap(as_of=(WED_10AM_ET - timedelta(hours=1)).isoformat()))
    assert build(old, Limits(), WED_10AM_ET, halted=False).opens == []


def test_snapshot_without_etf_fields_still_parses() -> None:
    s = parse({"as_of": WED_10AM_ET.isoformat(), "free_settled_cash": "10"})
    assert s.bars is None and s.equity_positions == ()
    out = etf.plan_etf(s, WED_10AM_ET, ctx=guard_ctx(), opens_allowed=True)
    assert out.opens == [] and out.closes == []


def test_robinhood_style_bar_keys() -> None:
    b = parse(
        snap(
            bars={
                "SPY": [
                    {
                        "begins_at": "2026-12-01T00:00:00Z",
                        "open_price": "1",
                        "high_price": "2",
                        "low_price": "0.5",
                        "close_price": "1.5",
                    }
                ]
            }
        )
    ).bars
    assert b is not None and b["SPY"][0] == DailyBar(
        date(2026, 12, 1), Decimal(1), Decimal(2), Decimal("0.5"), Decimal("1.5")
    )


def test_equity_estimate_without_total() -> None:
    s = parse(
        snap(
            total_equity=None,
            free_settled_cash="100",
            equity_positions=[{"symbol": "SPY", "quantity": "0.1", "avg_price": "500"}],
        )
    )
    q = s.equity_quotes["SPY"].bid  # type: ignore[index]
    assert etf.account_equity(replace(s)) == Decimal(100) + Decimal("0.1") * q
