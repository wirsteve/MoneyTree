"""Deterministic pre-trade guard for Robinhood MCP tool calls.

Pure function: (tool name, tool input, limits, clock, today's opening-order count, kill state) -> Decision.
Deny by default: any order whose fields cannot be read with certainty is blocked.
Requirement IDs refer to REQUIREMENTS.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from riskgate.limits import Limits

ET = ZoneInfo("America/New_York")
MARKET_OPEN, MARKET_CLOSE = time(9, 30), time(16, 0)
SATURDAY = 5
MCP_PARTS = 3  # mcp__<server>__<tool>
CONTRACT_MULTIPLIER = 100
READ_PREFIXES = ("get_", "list_", "search_", "review_", "lookup_", "fetch_", "find_")
FORBIDDEN = re.compile(r"exercise|transfer|withdraw|deposit|bank|ach_|wire|journal", re.IGNORECASE)
ORDERISH = re.compile(r"place|order|trade|buy|sell|submit|replace|modify", re.IGNORECASE)


@dataclass(frozen=True)
class Decision:
    allow: bool
    kind: str  # read | cancel | open | close | equity_sell | blocked | other
    reasons: list[str] = field(default_factory=list)


def _block(*reasons: str) -> Decision:
    return Decision(False, "blocked", list(reasons))


def _first(d: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def _dec(v: Any) -> Decimal | None:
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def split_tool(tool_name: str) -> tuple[str, str]:
    """'mcp__robinhood-trading__place_option_order' -> ('robinhood-trading', 'place_option_order')."""
    parts = tool_name.split("__")
    return (parts[1], parts[-1]) if len(parts) >= MCP_PARTS else ("", tool_name)


@dataclass(frozen=True)
class Context:
    """Facts the guard needs besides the order itself."""

    limits: Limits
    now: datetime
    opens_today: int = 0
    halted: bool = False  # kill switch (GR-16)
    duplicate: bool = False  # identical order sent recently (GR-13)
    guard_verified: bool = False  # guard code + limits match owner-merged main (SR-03)
    desk_mode: bool = False  # set only by the desk cloud environment, never by the session (ADR-014)
    state_known: bool = True  # cross-run guard history could be read (ADR-014); False blocks opens


def decide(tool_name: str, tool_input: dict[str, Any], ctx: Context) -> Decision:
    """Decide whether one MCP tool call may run."""
    server, tool = split_tool(tool_name)
    if FORBIDDEN.search(tool):
        return _block(f"GR-02/GR-07: tool '{tool}' is never allowed")
    if "robinhood" not in server.lower():
        if ORDERISH.search(tool) and not tool.startswith(READ_PREFIXES):
            return _block(f"BR-01: order-like tool '{tool}' on non-Robinhood server '{server}'")
        return Decision(True, "other")
    return _robinhood(tool, tool_input, ctx)


def _robinhood(tool: str, inp: dict[str, Any], ctx: Context) -> Decision:
    if tool.startswith(READ_PREFIXES):
        return Decision(True, "read")
    if not ctx.desk_mode:
        return _block(
            f"ADR-014: Robinhood tool '{tool}' only runs in a trading-desk session "
            "(MONEYTREE_DESK=1 on the desk environment); development sessions never trade"
        )
    return _robinhood_write(tool, inp, ctx)


def _robinhood_write(tool: str, inp: dict[str, Any], ctx: Context) -> Decision:
    if tool.startswith("cancel_"):
        return Decision(True, "cancel")  # cancelling only reduces risk
    if tool.startswith("place_") and ctx.duplicate:
        return _block("GR-13: an identical order was sent in the last few minutes (possible duplicate)")
    if tool == "place_equity_order":
        return _equity_order(inp)
    if tool == "place_option_order":
        return _option_order(inp, ctx)
    return _block(f"Deny by default: unknown Robinhood tool '{tool}'")


def _equity_order(inp: dict[str, Any]) -> Decision:
    if str(_first(inp, "side", "action") or "").lower() == "sell":
        return Decision(True, "equity_sell")  # e.g. selling shares after an unexpected assignment
    return _block("GR-06: buying stock is not part of this platform")


def _flatten_legs(inp: dict[str, Any]) -> dict[str, Any] | None:
    """Merge a single leg into the order. None if there is more than one leg."""
    legs = inp.get("legs")
    if not isinstance(legs, list):
        return inp
    if len(legs) != 1:
        return None
    return {**inp, **legs[0]} if isinstance(legs[0], dict) else inp


def _side_effect(inp: dict[str, Any]) -> tuple[str, str]:
    """('buy'|'sell'|'', 'open'|'close'). An unreadable effect is treated as 'open', the riskier case."""
    action = str(_first(inp, "action", "side") or "").lower()
    effect = str(_first(inp, "position_effect", "effect") or "").lower()
    side = "buy" if action.startswith("buy") else "sell" if action.startswith("sell") else ""
    if "open" in action:
        effect = "open"
    elif "close" in action:
        effect = "close"
    return side, effect if effect in ("open", "close") else "open"


def _order_terms(inp: dict[str, Any], limits: Limits) -> list[str]:
    """Checks for every option order, opening or closing."""
    reasons: list[str] = []
    account = _first(inp, "account_number", "account_id", "account")
    if limits.allowed_account_ids and str(account) not in limits.allowed_account_ids:
        reasons.append(f"GR-01: account '{account}' is not the approved agentic account")
    order_type = str(_first(inp, "order_type", "type") or "").lower()
    if order_type and order_type != "limit":
        reasons.append("GR-12: options orders must be limit orders")
    price = _dec(_first(inp, "limit_price", "price"))
    if price is None or price <= 0:
        reasons.append("GR-12: a positive limit price is required")
    qty = _dec(_first(inp, "quantity", "qty", "contracts"))
    if qty is None or qty <= 0 or qty != qty.to_integral_value():
        reasons.append("GR-13: quantity must be a positive whole number of contracts")
    elif qty > limits.max_contracts_per_order:
        reasons.append(f"GR-10: {qty} contracts exceeds limit {limits.max_contracts_per_order}")
    tif = str(_first(inp, "time_in_force", "tif") or "").lower()
    if tif and tif not in ("gfd", "day"):
        reasons.append("GR-12: time in force must be DAY")
    return reasons


def _session_checks(ctx: Context) -> list[str]:
    """Kill switch, daily cap and market hours: apply to opening orders only."""
    reasons: list[str] = []
    if not ctx.guard_verified:
        reasons.append("SR-03: guard code or limits differ from owner-merged main; opening orders disabled")
    if not ctx.state_known:
        reasons.append("GR-14: guard history from earlier desk runs is unreadable; opening orders disabled")
    if ctx.halted:
        reasons.append("GR-16: kill switch is on; only closing orders are allowed")
    if ctx.opens_today >= ctx.limits.max_opening_orders_per_day:
        reasons.append(
            f"GR-14: daily limit of {ctx.limits.max_opening_orders_per_day} opening orders reached"
        )
    local = ctx.now.astimezone(ET)
    if local.weekday() >= SATURDAY or not (MARKET_OPEN <= local.time() < MARKET_CLOSE):
        reasons.append("GR-15: opening orders only during regular market hours")
    return reasons


def _exposure_checks(
    side: str, opt_type: str, strike: Decimal, inp: dict[str, Any], limits: Limits
) -> list[str]:
    """Premium for buys, collateral for cash-secured puts; selling calls to open is refused."""
    price = _dec(_first(inp, "limit_price", "price")) or Decimal(0)
    qty = _dec(_first(inp, "quantity", "qty", "contracts")) or Decimal(0)
    if side == "buy":
        if not limits.allow_buy_to_open:
            return ["GR-06: buying options to open is disabled"]
        cost = price * CONTRACT_MULTIPLIER * qty
        if cost > limits.max_premium_per_order_usd:
            return [f"GR-10: premium ${cost} exceeds ${limits.max_premium_per_order_usd}"]
        return []
    if opt_type == "call":
        return ["GR-06: selling calls to open is not allowed (no covered or naked calls)"]
    return _put_checks(strike, qty, limits)


def _put_checks(strike: Decimal, qty: Decimal, limits: Limits) -> list[str]:
    if not limits.allow_cash_secured_puts:
        return ["GR-06: cash-secured puts are disabled"]
    collateral = strike * CONTRACT_MULTIPLIER * qty
    if collateral > limits.max_csp_collateral_usd:
        return [f"GR-04: put collateral ${collateral} exceeds ${limits.max_csp_collateral_usd}"]
    return []


def _option_order(raw: dict[str, Any], ctx: Context) -> Decision:
    inp = _flatten_legs(raw)
    if inp is None:
        return _block("GR-09: multi-leg orders are not allowed")
    side, effect = _side_effect(inp)
    if not side:
        return _block("GR-13: cannot read order side; schema must be pinned before trading")
    reasons = _order_terms(inp, ctx.limits)
    if effect == "close":
        return Decision(not reasons, "close" if not reasons else "blocked", reasons)

    reasons += _session_checks(ctx)
    symbol = str(_first(inp, "symbol", "underlying", "chain_symbol", "ticker") or "").upper()
    opt_type = str(_first(inp, "option_type", "call_put", "right") or "").lower()
    strike = _dec(_first(inp, "strike_price", "strike"))
    expiry_raw = _first(inp, "expiration_date", "expiration", "expiry")
    if not symbol or opt_type not in ("call", "put") or strike is None or not expiry_raw:
        return _block(*reasons, "GR-13: cannot read symbol/type/strike/expiration; schema must be pinned")
    if symbol not in ctx.limits.watchlist:  # an empty watchlist allows nothing
        reasons.append(f"FR-01: {symbol} is not on the watchlist")
    try:
        dte = (date.fromisoformat(str(expiry_raw)[:10]) - ctx.now.astimezone(ET).date()).days
    except ValueError:
        return _block(*reasons, f"GR-13: unreadable expiration '{expiry_raw}'")
    lo, hi = ctx.limits.min_dte_to_open, ctx.limits.max_dte_to_open
    if not lo <= dte <= hi:
        reasons.append(f"GR-07: {dte} days to expiry is outside {lo}-{hi}")
    reasons += _exposure_checks(side, opt_type, strike, inp, ctx.limits)
    return Decision(not reasons, "open" if not reasons else "blocked", reasons)
