"""Snapshot the desk agent writes from Robinhood read tools. Pure types + strict parsing (fail closed).

Schema (JSON, all prices as strings or numbers in USD, dates ISO):
{
  "as_of": "2026-12-03T15:05:00+00:00",        # when the data was read (UTC)
  "free_settled_cash": "1800.00",              # settled cash not already reserved as put collateral
  "rate": 0.04,                                # optional risk-free rate (decimal), default 0.04
  "positions": [{"symbol": "IWM", "option_type": "put", "strike": "220", "expiration": "2027-01-15",
                 "quantity": 1, "direction": "short"|"long", "avg_price": "1.10",
                 "bid": "0.40", "ask": "0.45"}],
  "open_orders": [{"id": "abc", "created_at": "2026-12-03T14:40:00+00:00"}],
  "underlyings": {"IWM": "230.12"},
  "chains": {"IWM": [{"option_type": "put", "strike": "215", "expiration": "2027-01-15",
                      "bid": "1.10", "ask": "1.20", "volume": 120, "open_interest": 3000}]},
  # ETF desk (optional; moneytree.desk.etf):
  "total_equity": "150.00",                    # account value: cash (settled or not) + positions
  "equity_positions": [{"symbol": "SPY", "quantity": "0.0812", "avg_price": "601.20",
                        "opened_on": "2026-12-01"}],   # opened_on: acquisition date of the lot
  "equity_quotes": {"SPY": {"bid": "604.10", "ask": "604.14"}},
  "bars": {"SPY": [{"date": "2026-12-02", "open": "600.1", "high": "605.0", "low": "598.7",
                    "close": "604.2"}]}       # daily bars, oldest first, as Robinhood returns them
}
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

OptionType = Literal["call", "put"]
DEFAULT_RATE = 0.04


class SnapshotError(ValueError):
    """The snapshot cannot be read with certainty; the desk must not open positions."""


def _dec(v: Any, what: str) -> Decimal:
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError) as exc:
        raise SnapshotError(f"{what}: not a number: {v!r}") from exc
    if not d.is_finite() or d < 0:
        raise SnapshotError(f"{what}: must be a finite non-negative number: {v!r}")
    return d


def _type(v: Any, what: str) -> OptionType:
    s = str(v).lower()
    if s == "call":
        return "call"
    if s == "put":
        return "put"
    raise SnapshotError(f"{what}: option_type must be call or put: {v!r}")


def _date(v: Any, what: str) -> date:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError as exc:
        raise SnapshotError(f"{what}: bad date {v!r}") from exc


def _ts(v: Any, what: str) -> datetime:
    try:
        t = datetime.fromisoformat(str(v))
    except ValueError as exc:
        raise SnapshotError(f"{what}: bad timestamp {v!r}") from exc
    if t.tzinfo is None:
        raise SnapshotError(f"{what}: timestamp needs a timezone: {v!r}")
    return t


@dataclass(frozen=True)
class Quote:
    symbol: str
    option_type: OptionType
    strike: Decimal
    expiration: date
    bid: Decimal
    ask: Decimal
    volume: int = 0
    open_interest: int = 0

    @property
    def mid(self) -> Decimal:
        return (self.bid + self.ask) / 2

    @property
    def spread_ratio(self) -> Decimal | None:
        """(ask - bid) / mid; None when there is no two-sided market."""
        if self.bid <= 0 or self.ask < self.bid:
            return None
        return (self.ask - self.bid) / self.mid


@dataclass(frozen=True)
class Position:
    quote: Quote
    quantity: int
    direction: Literal["long", "short"]
    avg_price: Decimal


@dataclass(frozen=True)
class OpenOrder:
    id: str
    created_at: datetime


@dataclass(frozen=True)
class EquityPosition:
    symbol: str
    quantity: Decimal  # fractional shares allowed
    avg_price: Decimal
    opened_on: date | None


@dataclass(frozen=True)
class EquityQuote:
    bid: Decimal
    ask: Decimal


@dataclass(frozen=True)
class DailyBar:
    day: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True)
class Snapshot:
    as_of: datetime
    free_settled_cash: Decimal
    rate: float
    positions: tuple[Position, ...]
    open_orders: tuple[OpenOrder, ...]
    underlyings: dict[str, Decimal]
    chains: dict[str, tuple[Quote, ...]]
    total_equity: Decimal | None = None
    equity_positions: tuple[EquityPosition, ...] = ()
    equity_quotes: dict[str, EquityQuote] | None = None
    bars: dict[str, tuple[DailyBar, ...]] | None = None


def _quote(symbol: str, raw: dict[str, Any], what: str) -> Quote:
    return Quote(
        symbol=symbol.upper(),
        option_type=_type(raw.get("option_type"), what),
        strike=_dec(raw.get("strike"), f"{what}.strike"),
        expiration=_date(raw.get("expiration"), f"{what}.expiration"),
        bid=_dec(raw.get("bid", 0), f"{what}.bid"),
        ask=_dec(raw.get("ask", 0), f"{what}.ask"),
        volume=int(raw.get("volume") or 0),
        open_interest=int(raw.get("open_interest") or 0),
    )


def _equity_position(raw: dict[str, Any], what: str) -> EquityPosition:
    qty = _dec(raw.get("quantity"), f"{what}.quantity")
    if qty <= 0:
        raise SnapshotError(f"{what}.quantity must be positive")
    opened = raw.get("opened_on")
    return EquityPosition(
        symbol=str(raw.get("symbol", "")).upper(),
        quantity=qty,
        avg_price=_dec(raw.get("avg_price"), f"{what}.avg_price"),
        opened_on=_date(opened, f"{what}.opened_on") if opened else None,
    )


def _bar(raw: dict[str, Any], what: str) -> DailyBar:
    return DailyBar(
        day=_date(raw.get("date") or raw.get("begins_at"), f"{what}.date"),
        open=_dec(raw.get("open") or raw.get("open_price"), f"{what}.open"),
        high=_dec(raw.get("high") or raw.get("high_price"), f"{what}.high"),
        low=_dec(raw.get("low") or raw.get("low_price"), f"{what}.low"),
        close=_dec(raw.get("close") or raw.get("close_price"), f"{what}.close"),
    )


def _equity_fields(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if data.get("total_equity") is not None:
        out["total_equity"] = _dec(data["total_equity"], "total_equity")
    out["equity_positions"] = tuple(
        _equity_position(p, f"equity_positions[{i}]")
        for i, p in enumerate(data.get("equity_positions") or [])
    )
    if data.get("equity_quotes") is not None:
        out["equity_quotes"] = {
            k.upper(): EquityQuote(
                _dec(q.get("bid"), f"equity_quotes.{k}.bid"), _dec(q.get("ask"), f"equity_quotes.{k}.ask")
            )
            for k, q in data["equity_quotes"].items()
        }
    if data.get("bars") is not None:
        out["bars"] = {
            k.upper(): tuple(_bar(b, f"bars.{k}[{i}]") for i, b in enumerate(rows))
            for k, rows in data["bars"].items()
        }
    return out


def parse(data: dict[str, Any]) -> Snapshot:
    positions = []
    for i, p in enumerate(data.get("positions") or []):
        what = f"positions[{i}]"
        direction = str(p.get("direction", "")).lower()
        if direction not in ("long", "short"):
            raise SnapshotError(f"{what}.direction must be long or short")
        qty = int(p.get("quantity") or 0)
        if qty <= 0:
            raise SnapshotError(f"{what}.quantity must be a positive whole number")
        positions.append(
            Position(
                _quote(str(p.get("symbol", "")), p, what),
                qty,
                "long" if direction == "long" else "short",
                _dec(p.get("avg_price"), f"{what}.avg_price"),
            )
        )
    chains = {
        sym.upper(): tuple(_quote(sym, q, f"chains.{sym}[{i}]") for i, q in enumerate(rows))
        for sym, rows in (data.get("chains") or {}).items()
    }
    return Snapshot(
        as_of=_ts(data.get("as_of"), "as_of"),
        free_settled_cash=_dec(data.get("free_settled_cash"), "free_settled_cash"),
        rate=float(data.get("rate", DEFAULT_RATE)),
        positions=tuple(positions),
        open_orders=tuple(
            OpenOrder(str(o.get("id")), _ts(o.get("created_at"), f"open_orders[{i}].created_at"))
            for i, o in enumerate(data.get("open_orders") or [])
        ),
        underlyings={
            k.upper(): _dec(v, f"underlyings.{k}") for k, v in (data.get("underlyings") or {}).items()
        },
        chains=chains,
        **_equity_fields(data),
    )
