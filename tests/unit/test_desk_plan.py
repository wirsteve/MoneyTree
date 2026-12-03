"""Desk planner: snapshot parsing, exit rules, CSP selection and the plan (ADR-014, GR-07, FR-01)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from moneytree.analytics.blackscholes import Inputs, price
from moneytree.common.snapshot import Position, Quote, SnapshotError, parse
from moneytree.desk import __main__ as cli
from moneytree.desk.plan import build, tick_round_up
from moneytree.positions.exits import evaluate, last_weekday_before, past_expiry_deadline
from moneytree.strategies.csp import Candidate, assess, select, tick_round_down
from riskgate.limits import Limits

WED_11AM_ET = datetime(2026, 12, 2, 16, 0, tzinfo=UTC)
CSP = frozenset({"cash_secured_put"})
TODAY = date(2026, 12, 2)
EXP = TODAY + timedelta(days=37)  # 2027-01-08, a Friday
LIMITS = Limits(
    watchlist=("SOFI", "F", "SPY"),
    max_csp_collateral_usd=Decimal(2_500),
    max_opening_orders_per_day=Decimal(3),
)


def chain(
    symbol: str, spot: float, strikes: list[float], vol: float = 0.5, days: int = 37
) -> list[dict[str, Any]]:
    rows = []
    for k in strikes:
        p = price(Inputs(spot, k, days, vol, 0.04), "put")
        rows.append(
            {
                "option_type": "put",
                "strike": str(k),
                "expiration": (TODAY + timedelta(days=days)).isoformat(),
                "bid": f"{p * 0.97:.2f}",
                "ask": f"{p * 1.03:.2f}",
                "volume": 50,
            }
        )
    return rows


def snapshot(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "as_of": (WED_11AM_ET - timedelta(minutes=2)).isoformat(),
        "free_settled_cash": "5000",
        "equity": "20000",
        "positions": [],
        "open_orders": [],
        "underlyings": {"SOFI": "20", "F": "11", "SPY": "600"},
        "chains": {
            "SOFI": chain("SOFI", 20, [14, 15, 16, 17, 17.5, 18, 19]),
            "F": chain("F", 11, [8, 9, 9.5, 10, 10.5], vol=0.5),
            "SPY": chain("SPY", 600, [550, 560, 570], vol=0.18),
        },
    }
    base.update(over)
    return base


def pos(direction: str, avg: str, bid: str, ask: str, *, exp: date = EXP, opt: str = "put") -> Position:
    q = Quote("SOFI", "put" if opt == "put" else "call", Decimal(17), exp, Decimal(bid), Decimal(ask))
    return Position(q, 1, "short" if direction == "short" else "long", Decimal(avg))


# ---------------- snapshot ----------------


def test_snapshot_parses() -> None:
    s = parse(snapshot())
    assert s.underlyings["SOFI"] == Decimal(20) and len(s.chains["SOFI"]) == 7


@pytest.mark.parametrize(
    "bad",
    [
        {"as_of": "2026-12-02T10:00:00"},  # naive timestamp
        {"free_settled_cash": "-1"},
        {"free_settled_cash": "NaN"},
        {
            "positions": [
                {
                    "symbol": "X",
                    "option_type": "put",
                    "strike": "1",
                    "expiration": "2027-01-01",
                    "quantity": 1,
                    "direction": "sideways",
                    "avg_price": "1",
                }
            ]
        },
        {"chains": {"X": [{"option_type": "straddle", "strike": "1", "expiration": "2027-01-01"}]}},
    ],
)
def test_snapshot_fails_closed(bad: dict[str, Any]) -> None:
    with pytest.raises(SnapshotError):
        parse(snapshot(**bad))


# ---------------- exits (GR-07) ----------------


def test_last_weekday_before() -> None:
    assert last_weekday_before(date(2027, 1, 8)) == date(2027, 1, 7)  # Fri -> Thu
    assert last_weekday_before(date(2027, 1, 11)) == date(2027, 1, 8)  # Mon -> Fri


def test_expiry_deadline() -> None:
    exp = date(2026, 12, 4)  # Friday; deadline Thu 2026-12-03 15:30 ET (20:30 UTC)
    assert not past_expiry_deadline(exp, datetime(2026, 12, 3, 20, 29, tzinfo=UTC))
    assert past_expiry_deadline(exp, datetime(2026, 12, 3, 20, 30, tzinfo=UTC))
    assert past_expiry_deadline(exp, datetime(2026, 12, 4, 15, 0, tzinfo=UTC))
    e = evaluate(pos("long", "1.00", "1.00", "1.04", exp=exp), datetime(2026, 12, 3, 21, 0, tzinfo=UTC))
    assert e is not None and e.rule == "GR-07-expiry"


def test_short_put_rules() -> None:
    assert evaluate(pos("short", "1.00", "0.70", "0.74"), WED_11AM_ET) is None
    e = evaluate(pos("short", "1.00", "0.45", "0.50"), WED_11AM_ET)
    assert e is not None and e.rule == "short-profit"
    e = evaluate(pos("short", "1.00", "0.90", "0.95", exp=TODAY + timedelta(days=21)), WED_11AM_ET)
    assert e is not None and e.rule == "short-21dte"


def test_long_rules() -> None:
    assert evaluate(pos("long", "1.00", "1.10", "1.20"), WED_11AM_ET) is None
    take = evaluate(pos("long", "1.00", "1.50", "1.56"), WED_11AM_ET)
    stop = evaluate(pos("long", "1.00", "0.45", "0.50"), WED_11AM_ET)
    assert take is not None and take.rule == "long-take-profit"
    assert stop is not None and stop.rule == "long-stop"
    assert evaluate(pos("long", "1.00", "0", "0.05"), WED_11AM_ET) is None  # no trustworthy mark


# ---------------- CSP selection ----------------


def test_ticks() -> None:
    assert tick_round_down(Decimal("1.237")) == Decimal("1.23")
    assert tick_round_down(Decimal("3.07")) == Decimal("3.05")
    assert tick_round_up(Decimal("1.231")) == Decimal("1.24")
    assert tick_round_up(Decimal("3.01")) == Decimal("3.05")


def test_assess_rejections() -> None:
    q = parse(snapshot()).chains["SOFI"][0]
    assert assess(q, Decimal(20), TODAY + timedelta(days=20), 0.04) == "17 DTE outside 30-45"
    wide = Quote("SOFI", "put", Decimal(17), EXP, Decimal("0.30"), Decimal("0.60"), volume=10)
    assert "spread" in str(assess(wide, Decimal(20), TODAY, 0.04))
    novol = Quote("SOFI", "put", Decimal(17), EXP, Decimal("0.50"), Decimal("0.52"), volume=0)
    assert assess(novol, Decimal(20), TODAY, 0.04) == "no volume"


def test_select_respects_delta_band_and_budget() -> None:
    s = parse(snapshot())
    chosen = select(
        s.chains,
        s.underlyings,
        LIMITS.watchlist,
        today=TODAY,
        rate=0.04,
        budget=Decimal(5000),
        max_collateral=Decimal(2500),
        exclude=set(),
        max_new=3,
    )
    assert {c.quote.symbol for c in chosen} == {"SOFI", "F"}  # SPY collateral far above the cap
    for c in chosen:
        assert isinstance(c, Candidate) and 0.20 <= abs(c.delta) <= 0.30
        assert c.collateral <= Decimal(2500)
    tight = select(
        s.chains,
        s.underlyings,
        LIMITS.watchlist,
        today=TODAY,
        rate=0.04,
        budget=Decimal(1000),
        max_collateral=Decimal(2500),
        exclude=set(),
        max_new=3,
    )
    assert [c.quote.symbol for c in tight] == ["F"]  # only F's strike fits $1,000
    assert (
        select(
            s.chains,
            s.underlyings,
            LIMITS.watchlist,
            today=TODAY,
            rate=0.04,
            budget=Decimal(5000),
            max_collateral=Decimal(2500),
            exclude={"SOFI", "F"},
            max_new=3,
        )
        == []
    )


# ---------------- plan ----------------


def test_plan_opens_csps_with_guard_compliant_orders() -> None:
    plan = build(parse(snapshot()), LIMITS, WED_11AM_ET, halted=False, approved=CSP)
    assert {o["symbol"] for o in plan.opens} == {"SOFI", "F"}
    for o in plan.opens:
        assert o["action"] == "sell_to_open" and o["order_type"] == "limit" and o["quantity"] == 1
        assert Decimal(o["strike_price"]) * 100 <= LIMITS.max_csp_collateral_usd
    assert any("SPY" in n and "impossible" in n for n in plan.notes)


def test_plan_halted_closes_but_never_opens() -> None:  # GR-16
    raw = snapshot(
        positions=[
            {
                "symbol": "SOFI",
                "option_type": "put",
                "strike": "17",
                "direction": "short",
                "expiration": EXP.isoformat(),
                "quantity": 1,
                "avg_price": "1.00",
                "bid": "0.40",
                "ask": "0.44",
            }
        ]
    )
    plan = build(parse(raw), LIMITS, WED_11AM_ET, halted=True, approved=CSP)
    assert plan.opens == []
    assert plan.closes and plan.closes[0]["action"] == "buy_to_close"
    assert plan.closes[0]["limit_price"] == "0.42"


def test_plan_no_opens_on_stale_snapshot_or_closed_market() -> None:
    stale = snapshot(as_of=(WED_11AM_ET - timedelta(minutes=30)).isoformat())
    plan = build(parse(stale), LIMITS, WED_11AM_ET, halted=False, approved=CSP)
    assert plan.opens == [] and plan.exceptions
    saturday = datetime(2026, 12, 5, 16, 0, tzinfo=UTC)
    sat_snap = snapshot(as_of=saturday.isoformat())
    assert build(parse(sat_snap), LIMITS, saturday, halted=False, approved=CSP).opens == []


def test_plan_cancels_stale_orders() -> None:
    raw = snapshot(
        open_orders=[
            {"id": "old", "created_at": (WED_11AM_ET - timedelta(hours=1)).isoformat()},
            {"id": "new", "created_at": (WED_11AM_ET - timedelta(minutes=1)).isoformat()},
        ]
    )
    assert [c["id"] for c in build(parse(raw), LIMITS, WED_11AM_ET, halted=False, approved=CSP).cancels] == [
        "old"
    ]


def test_plan_skips_held_symbols() -> None:
    raw = snapshot(
        positions=[
            {
                "symbol": "SOFI",
                "option_type": "put",
                "strike": "17",
                "direction": "short",
                "expiration": EXP.isoformat(),
                "quantity": 1,
                "avg_price": "0.60",
                "bid": "0.55",
                "ask": "0.58",
            }
        ]
    )
    plan = build(parse(raw), LIMITS, WED_11AM_ET, halted=False, approved=CSP)
    assert "SOFI" not in {o["symbol"] for o in plan.opens}


def test_cli_unreadable_snapshot_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "limits.toml").write_text('[universe]\nwatchlist = ["SOFI"]\n')
    monkeypatch.setattr(cli, "DESK", tmp_path)
    bad = tmp_path / "snap.json"
    bad.write_text("{not json")
    assert cli.main(["plan", str(bad)]) == cli.SNAPSHOT_UNREADABLE
    assert json.loads(capsys.readouterr().out)["opens"] == []
    good = tmp_path / "good.json"
    good.write_text(json.dumps(snapshot()))
    assert cli.main(["plan", str(good)]) == 0
    assert list((tmp_path / "logs").glob("*.md"))


def test_no_opens_without_approval_or_capital() -> None:  # small-account study v1; charter approvals
    unapproved = build(parse(snapshot()), LIMITS, WED_11AM_ET, halted=False)
    assert unapproved.opens == [] and any("not a validated" in n for n in unapproved.notes)
    small = build(parse(snapshot(equity="150")), LIMITS, WED_11AM_ET, halted=False, approved=CSP)
    assert small.opens == [] and any("needs equity" in n for n in small.notes)
