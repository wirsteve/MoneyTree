"""ETF desk plan: the M1 rule on SPY, sized for the USD 150 account (ADR-017, CR-2026-12-03-etf-buys).

Deterministic. Turns a snapshot (completed daily bars, quotes, positions, settled cash) into at most one
sell and one buy per run. Every order is pre-checked with the guard the hook runs (riskgate.guard.decide),
so the plan never asks for an order the guard would refuse on limits.

Rule (pre-registered in strategies/registry/candidates/small-account-v2.md, unchanged): M1, Connors RSI(2)
pullback on SPY: enter when close > 200-day SMA and RSI(2) < 10; exit when close > 5-day SMA, or after 10
closes held. Decisions use completed bars only (the last bar is the previous session); orders fill in
today's session, as in the study's next-open model.

Status: **unvalidated.** M1 failed the deflated-Sharpe gate (G4) in study v2
(evidence/strategies/small-account-v2/20261203T153732Z). The owner directed a live trial anyway (ADR-017).
Size is the study's ruin-constrained fraction, k = 0.33 of equity.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_DOWN, Decimal
from typing import Any

from moneytree.backtest.allocation import Prices
from moneytree.backtest.swing import Context as RuleContext
from moneytree.backtest.swing import Position as RulePosition
from moneytree.backtest.swing import Rule
from moneytree.common.snapshot import DailyBar, EquityPosition, Snapshot
from moneytree.data.history import Bar
from moneytree.positions.exits import ET
from moneytree.strategies.swing import RULES, TREND_DAYS
from riskgate.guard import Context, decide

RULE_ID = "M1"
SYMBOL = "SPY"
FRACTION = Decimal("0.33")  # study v2: largest k passing G8 + G16 for M1
STARTING_CAPITAL = Decimal(150)  # ADR-015
HALT_FRACTION = Decimal("0.80")  # G16: equity at or below 80% of the start halts new positions
MIN_ORDER = Decimal(1)
MIN_BARS = TREND_DAYS
MAX_BAR_GAP_DAYS = 4  # a weekend plus a holiday
MAX_LAST_BAR_AGE_DAYS = 5  # the previous session must be in the bars
MAX_DAILY_MOVE = Decimal("0.15")  # larger moves in SPY bars mean a copy error: fail closed
MAX_SPREAD = Decimal("0.005")  # 50 bps; SPY normally quotes about 0.2 bps (spread calibration)
MAX_GAP_FROM_CLOSE = Decimal("0.05")
CENT = Decimal("0.01")
PLACE_EQUITY = "mcp__robinhood__place_equity_order"


@dataclass
class EtfPlan:
    closes: list[dict[str, Any]]
    opens: list[dict[str, Any]]
    notes: list[str]
    exceptions: list[str]


def _bar_problem(prev: DailyBar | None, b: DailyBar) -> str | None:
    if not (0 < b.low <= min(b.open, b.close) and max(b.open, b.close) <= b.high):
        return f"bar {b.day} is inconsistent (low/high do not bracket open/close)"
    if prev is None:
        return None
    if b.day <= prev.day:
        return f"bars not in date order at {b.day}"
    if (b.day - prev.day).days > MAX_BAR_GAP_DAYS:
        return f"gap in bars between {prev.day} and {b.day}"
    if abs(b.close / prev.close - 1) > MAX_DAILY_MOVE:
        return f"implausible close-to-close move at {b.day} (copy error?)"
    return None


def check_bars(bars: tuple[DailyBar, ...], today: date) -> tuple[list[DailyBar], str | None]:
    """Completed bars only, validated. Returns (bars, problem); a problem means: do not act on them."""
    done = [b for b in bars if b.day < today]  # today's bar is still forming
    if len(done) < MIN_BARS:
        return done, f"need {MIN_BARS} completed daily bars, got {len(done)}"
    for prev, b in itertools.pairwise([None, *done]):
        problem = _bar_problem(prev, b)  # type: ignore[arg-type]
        if problem:
            return done, problem
    if (today - done[-1].day).days > MAX_LAST_BAR_AGE_DAYS:
        return done, f"last completed bar {done[-1].day} is stale"
    return done, None


def _rule_inputs(done: list[DailyBar]) -> tuple[Prices, list[date]]:
    bars = [Bar(b.day, float(b.open), float(b.close), float(b.high), float(b.low)) for b in done]
    return Prices({SYMBOL: bars}), [b.day for b in done]


def account_equity(snap: Snapshot) -> Decimal:
    """Total equity if the snapshot gives it; otherwise settled cash plus positions at the bid (lower)."""
    if snap.total_equity is not None:
        return snap.total_equity
    quotes = snap.equity_quotes or {}
    held = sum(
        (
            p.quantity * (quotes[p.symbol].bid if p.symbol in quotes else p.avg_price)
            for p in snap.equity_positions
        ),
        Decimal(0),
    )
    return snap.free_settled_cash + held


def buy_amount(equity: Decimal, settled: Decimal, cap: Decimal | None = None) -> Decimal:
    """FRACTION of equity, never more than settled cash (no good-faith violations) or the cap; cents down."""
    amount = min(FRACTION * equity, settled, cap if cap is not None else settled)
    return max(amount, Decimal(0)).quantize(CENT, rounding=ROUND_DOWN)


def _held_closes(pos: EquityPosition, done: list[DailyBar]) -> int | None:
    """Closes observed after the entry day, as in the backtest's time stop. None if the date is unknown."""
    if pos.opened_on is None:
        return None
    return sum(1 for b in done if b.day > pos.opened_on)


def _sell(pos: EquityPosition, reason: str) -> dict[str, Any]:
    return {
        "tool": "place_equity_order",
        "symbol": pos.symbol,
        "side": "sell",
        "type": "market",
        "quantity": str(pos.quantity),
        "time_in_force": "gfd",
        "extended_hours": False,
        "reason": reason,
    }


def _quote_problem(snap: Snapshot, last_close: Decimal) -> str | None:
    q = (snap.equity_quotes or {}).get(SYMBOL)
    if q is None or q.bid <= 0 or q.ask < q.bid:
        return f"no two-sided {SYMBOL} quote"
    mid = (q.bid + q.ask) / 2
    if (q.ask - q.bid) / mid > MAX_SPREAD:
        return f"{SYMBOL} spread {(q.ask - q.bid) / mid:.2%} is too wide"
    if abs(mid / last_close - 1) > MAX_GAP_FROM_CLOSE:
        return f"{SYMBOL} quote {mid} is more than {MAX_GAP_FROM_CLOSE:.0%} from the last close {last_close}"
    return None


def plan_etf(snap: Snapshot, now: datetime, *, ctx: Context, opens_allowed: bool) -> EtfPlan:
    """Exits first (always allowed), then at most one entry. `opens_allowed` carries the session checks
    already made by the caller (kill switch, market hours, snapshot age)."""
    out = EtfPlan([], [], [], [])
    if snap.bars is None:
        out.notes.append("ETF desk: no bars in snapshot; nothing evaluated")
        return out
    today = now.astimezone(ET).date()
    done, problem = check_bars(snap.bars.get(SYMBOL, ()), today)
    if problem:
        out.exceptions.append(f"ETF desk: {SYMBOL} bars unusable ({problem}); no ETF orders this run")
        return out
    prices, calendar = _rule_inputs(done)
    rule = RULES[RULE_ID]
    rctx = RuleContext(prices, calendar, len(calendar) - 1)
    holding = [p for p in snap.equity_positions if p.symbol == SYMBOL]
    for p in snap.equity_positions:
        if p.symbol != SYMBOL:
            out.notes.append(f"ETF desk: {p.symbol} is not managed by {RULE_ID}; left alone")
    for p in holding:
        held = _held_closes(p, done)
        rp = RulePosition(
            SYMBOL, p.opened_on or done[-1].day, float(p.avg_price), float(p.quantity), held or 0
        )
        reason = rule.exit_reason(rctx, rp)
        if reason is None and held is not None and held >= rule.max_hold:
            reason = "time"
        if held is None:
            out.exceptions.append(
                f"ETF desk: {SYMBOL} position has no opened_on date; the time stop cannot apply"
            )
        if reason is not None:
            order = _sell(p, f"{RULE_ID} exit: {reason}")
            d = decide(PLACE_EQUITY, order, ctx)
            if d.allow:
                out.closes.append(order)
            else:
                out.exceptions.append(f"ETF sell refused by guard pre-check: {d.reasons}")
    if holding or not opens_allowed:
        return out
    _plan_entry(out, snap, rule, rctx, done, ctx)
    return out


def _plan_entry(  # noqa: PLR0917 - private helper, called once
    out: EtfPlan, snap: Snapshot, rule: Rule, rctx: RuleContext, done: list[DailyBar], ctx: Context
) -> None:
    equity = account_equity(snap)
    if equity <= HALT_FRACTION * STARTING_CAPITAL:
        out.exceptions.append(
            f"OWNER ACTION: equity ${equity} is at or below {HALT_FRACTION:.0%} of the ${STARTING_CAPITAL} "
            "start (G16 halt). No new positions until the owner reviews."
        )
        return
    if rule.entry_score(rctx, SYMBOL) is None:
        out.notes.append(f"ETF desk: no {RULE_ID} signal on {done[-1].day}; staying in cash")
        return
    problem = _quote_problem(snap, done[-1].close)
    if problem:
        out.exceptions.append(f"ETF desk: {RULE_ID} signal but {problem}; no entry")
        return
    cap = getattr(ctx.limits, "max_equity_order_usd", None)  # present once CR-2026-12-03-etf-buys merges
    amount = buy_amount(equity, snap.free_settled_cash, cap if isinstance(cap, Decimal) else None)
    if amount < MIN_ORDER:
        out.notes.append(f"ETF desk: {RULE_ID} signal but only ${amount} of settled cash to use; no entry")
        return
    order = {
        "tool": "place_equity_order",
        "symbol": SYMBOL,
        "side": "buy",
        "type": "market",
        "dollar_amount": str(amount),
        "time_in_force": "gfd",
        "extended_hours": False,
    }
    d = decide(PLACE_EQUITY, order, ctx)
    if not d.allow:
        out.notes.append(
            f"ETF desk: {RULE_ID} buy ${amount} {SYMBOL} skipped by guard pre-check: {d.reasons}"
        )
        return
    order["reason"] = (
        f"{RULE_ID}: close {done[-1].close:.2f} above 200-day SMA, RSI(2) oversold; "
        f"{FRACTION:.0%} of ${equity} equity, from settled cash"
    )
    out.opens.append(order)
