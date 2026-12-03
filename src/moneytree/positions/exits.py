"""Exit rules for open option positions (trading-desk/CLAUDE.md "Manage open positions first").

Deterministic: same snapshot and clock give the same exits. Rules, in priority order:
1. GR-07 expiry: close by 15:30 ET on the last weekday before expiration (never hold into expiry).
   Exchange holidays are not modelled; the weekday rule closes at the latest one trading day early
   when that weekday is a trading day, and a holiday only makes the deadline pass sooner (fail safe:
   once the deadline has passed the rule keeps firing).
2. Short puts: close at 21 days to expiry or when the mark is <= 50% of the credit received.
3. Long options: close at +50% or -50% of the premium paid.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from moneytree.common.snapshot import Position

ET = ZoneInfo("America/New_York")
EXPIRY_CUTOFF = time(15, 30)
SHORT_DTE_EXIT = 21
SHORT_PROFIT_TAKE = Decimal("0.5")  # close when mark <= 50% of credit
LONG_TAKE, LONG_STOP = Decimal("1.5"), Decimal("0.5")
FRIDAY = 4


@dataclass(frozen=True)
class Exit:
    position: Position
    rule: str
    reason: str


def last_weekday_before(d: date) -> date:
    prev = d - timedelta(days=1)
    while prev.weekday() > FRIDAY:
        prev -= timedelta(days=1)
    return prev


def past_expiry_deadline(expiration: date, now: datetime) -> bool:
    local = now.astimezone(ET)
    deadline = last_weekday_before(expiration)
    return local.date() > deadline or (local.date() == deadline and local.time() >= EXPIRY_CUTOFF)


def mark(p: Position) -> Decimal | None:
    """Mid of a two-sided quote; None if the quote cannot be trusted."""
    q = p.quote
    if q.bid <= 0 or q.ask < q.bid:
        return None
    return q.mid


def evaluate(p: Position, now: datetime) -> Exit | None:
    exp = p.quote.expiration
    if past_expiry_deadline(exp, now):
        return Exit(p, "GR-07-expiry", f"expires {exp}; close by 15:30 ET on {last_weekday_before(exp)}")
    dte = (exp - now.astimezone(ET).date()).days
    return _short_exit(p, dte) if p.direction == "short" else _long_exit(p)


def _short_exit(p: Position, dte: int) -> Exit | None:
    if dte <= SHORT_DTE_EXIT:
        return Exit(p, "short-21dte", f"{dte} days to expiry (<= {SHORT_DTE_EXIT})")
    m = mark(p)
    if m is not None and p.avg_price > 0 and m <= p.avg_price * SHORT_PROFIT_TAKE:
        return Exit(p, "short-profit", f"mark {m} <= 50% of credit {p.avg_price}")
    return None


def _long_exit(p: Position) -> Exit | None:
    m = mark(p)
    if m is None or p.avg_price <= 0:
        return None
    if m >= p.avg_price * LONG_TAKE:
        return Exit(p, "long-take-profit", f"mark {m} >= +50% of cost {p.avg_price}")
    if m <= p.avg_price * LONG_STOP:
        return Exit(p, "long-stop", f"mark {m} <= -50% of cost {p.avg_price}")
    return None


def evaluate_all(positions: tuple[Position, ...], now: datetime) -> list[Exit]:
    return [e for p in positions if (e := evaluate(p, now)) is not None]
