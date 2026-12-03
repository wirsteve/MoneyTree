"""Turn a snapshot into the exact list of desk actions. No AI judgment: the agent executes this plan.

Every proposed order is pre-checked with the same guard the hook runs (riskgate.guard.decide), so the
plan never asks the agent for an order the guard would refuse on limits. The hook still decides at
call time (kill switch, daily count across runs, owner-merged code).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_UP, Decimal
from typing import Any

from moneytree.common.snapshot import Position, Snapshot
from moneytree.positions.exits import ET, Exit, evaluate_all
from moneytree.strategies.csp import NICKEL, PENNY, PENNY_LIMIT, Candidate, select, tick_round_down
from moneytree.strategies.tiers import MarketInputs
from moneytree.strategies.tiers import cash_secured_put as csp_feasibility
from riskgate.guard import MARKET_CLOSE, MARKET_OPEN, SATURDAY, Context, decide
from riskgate.limits import Limits

MAX_SNAPSHOT_AGE = timedelta(minutes=10)
STALE_ORDER_AGE = timedelta(minutes=15)
PLACE_OPTION = "mcp__robinhood__place_option_order"


@dataclass
class Plan:
    generated_at: datetime
    cancels: list[dict[str, Any]] = field(default_factory=list)
    closes: list[dict[str, Any]] = field(default_factory=list)
    opens: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)  # things the owner should see

    def as_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at.isoformat(),
            "cancels": self.cancels,
            "closes": self.closes,
            "opens": self.opens,
            "notes": self.notes,
            "exceptions": self.exceptions,
        }


def tick_round_up(price: Decimal) -> Decimal:
    tick = PENNY if price < PENNY_LIMIT else NICKEL
    return (price / tick).to_integral_value(rounding=ROUND_UP) * tick


def _order(
    p_symbol: str, opt: str, strike: Decimal, exp: str, *, action: str, price: Decimal, qty: int
) -> dict[str, Any]:
    return {
        "symbol": p_symbol,
        "option_type": opt,
        "strike_price": str(strike),
        "expiration_date": exp,
        "action": action,
        "order_type": "limit",
        "limit_price": str(price),
        "quantity": qty,
        "time_in_force": "gfd",
    }


def _close_order(e: Exit) -> tuple[dict[str, Any] | None, str | None]:
    p: Position = e.position
    q = p.quote
    if p.direction == "long":
        price = tick_round_down(q.mid) if q.bid > 0 and q.ask >= q.bid else Decimal(0)
        action = "sell_to_close"
        if price <= 0:
            return (
                None,
                f"{q.symbol} {q.strike}{q.option_type[0].upper()} {q.expiration}: no bid to sell into",
            )
    else:
        if q.ask <= 0:
            return None, f"{q.symbol} {q.strike}P {q.expiration}: no ask; cannot buy to close"
        price = tick_round_up(q.mid) if q.bid > 0 else tick_round_up(q.ask)
        action = "buy_to_close"
    o = _order(
        q.symbol,
        q.option_type,
        q.strike,
        q.expiration.isoformat(),
        action=action,
        price=price,
        qty=p.quantity,
    )
    o["reason"] = f"{e.rule}: {e.reason}"
    return o, None


def market_open(now: datetime) -> bool:
    local = now.astimezone(ET)
    return local.weekday() < SATURDAY and MARKET_OPEN <= local.time() < MARKET_CLOSE


def build(
    snap: Snapshot, limits: Limits, now: datetime, *, halted: bool, approved: frozenset[str] = frozenset()
) -> Plan:
    plan = Plan(generated_at=now)
    for o in snap.open_orders:
        if now - o.created_at >= STALE_ORDER_AGE:
            plan.cancels.append({"id": o.id, "reason": f"stale: open since {o.created_at.isoformat()}"})

    check_ctx = Context(limits=limits, now=now, halted=halted, guard_verified=True, desk_mode=True)
    for e in evaluate_all(snap.positions, now):
        order, problem = _close_order(e)
        if order is None:
            plan.exceptions.append(problem or "close order could not be built")
            continue
        d = decide(PLACE_OPTION, order, check_ctx)
        if d.allow:
            plan.closes.append(order)
        else:
            plan.exceptions.append(f"close refused by guard pre-check: {d.reasons}")

    _plan_opens(plan, snap, limits, now, halted=halted, ctx=check_ctx, approved=approved)
    return plan


def _plan_opens(
    plan: Plan,
    snap: Snapshot,
    limits: Limits,
    now: datetime,
    *,
    halted: bool,
    ctx: Context,
    approved: frozenset[str],
) -> None:
    if halted:
        plan.notes.append("kill switch on: no new positions")
        return
    if not market_open(now):
        plan.notes.append("outside regular market hours: no new positions")
        return
    if now - snap.as_of > MAX_SNAPSHOT_AGE or snap.as_of > now + timedelta(minutes=1):
        plan.exceptions.append(
            f"snapshot is stale or from the future ({snap.as_of.isoformat()}): no new positions"
        )
        return
    if not limits.allow_cash_secured_puts:
        plan.notes.append("cash-secured puts disabled in limits")
        return
    if "cash_secured_put" not in approved:
        plan.notes.append("cash_secured_put is not a validated, owner-approved strategy: no new positions")
        return
    feas = csp_feasibility(snap.equity, MarketInputs())
    if not feas.feasible:
        plan.notes.append(
            f"cash_secured_put needs equity >= ${feas.min_equity} ({feas.detail}): no new positions"
        )
        return
    held = {p.quote.symbol for p in snap.positions}
    unaffordable = sorted(
        s
        for s in limits.watchlist
        if (px := snap.underlyings.get(s)) and px * 70 > limits.max_csp_collateral_usd
    )
    if unaffordable:
        plan.notes.append(
            f"CSPs impossible within ${limits.max_csp_collateral_usd} collateral for: "
            f"{', '.join(unaffordable)} "
            "(a 0.25-delta strike is ~70-95% of spot)"
        )
    chosen: list[Candidate] = select(
        snap.chains,
        snap.underlyings,
        limits.watchlist,
        today=now.astimezone(ET).date(),
        rate=snap.rate,
        budget=snap.free_settled_cash,
        max_collateral=limits.max_csp_collateral_usd,
        exclude=held,
        max_new=int(limits.max_opening_orders_per_day),
    )
    for c in chosen:
        q = c.quote
        order = _order(
            q.symbol,
            "put",
            q.strike,
            q.expiration.isoformat(),
            action="sell_to_open",
            price=c.limit_price,
            qty=1,
        )
        d = decide(PLACE_OPTION, order, ctx)
        if not d.allow:
            plan.notes.append(f"{q.symbol} {q.strike}P skipped by guard pre-check: {d.reasons}")
            continue
        order["reason"] = (
            f"CSP: {c.dte} DTE, delta {c.delta:.2f}, IV {c.iv:.0%}, yield {c.annual_yield:.1%}/yr "
            f"on ${c.collateral} collateral"
        )
        plan.opens.append(order)
    if not plan.opens:
        plan.notes.append("no qualifying new trade; doing nothing is a valid outcome")
