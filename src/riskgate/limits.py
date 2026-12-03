"""Owner-set trading limits, clamped by hard ceilings that only a code change can raise (GR-10, GR-11)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from decimal import Decimal
from pathlib import Path
from typing import Any

# Hard ceilings (GR-11). Config values above these are clamped down, never honoured.
CEILINGS: dict[str, Decimal] = {
    "max_contracts_per_order": Decimal(10),
    "max_premium_per_order_usd": Decimal(2_000),
    "max_csp_collateral_usd": Decimal(25_000),
    "max_opening_orders_per_day": Decimal(20),
}


@dataclass(frozen=True)
class Limits:
    allowed_account_ids: tuple[str, ...] = ()
    watchlist: tuple[str, ...] = ()
    allow_buy_to_open: bool = True
    allow_cash_secured_puts: bool = True
    max_contracts_per_order: Decimal = Decimal(1)
    max_premium_per_order_usd: Decimal = Decimal(200)
    max_csp_collateral_usd: Decimal = Decimal(2_500)
    max_opening_orders_per_day: Decimal = Decimal(3)
    min_dte_to_open: int = 7
    max_dte_to_open: int = 60


def load_limits(path: Path) -> Limits:
    """Load limits from TOML. Unknown keys are ignored; numeric limits are clamped to CEILINGS."""
    raw: dict[str, Any] = {}
    for section in tomllib.loads(path.read_text()).values():
        if isinstance(section, dict):
            raw.update(section)
    known = {f.name: f for f in fields(Limits)}
    values: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in known:
            continue
        if key in ("allowed_account_ids", "watchlist"):
            values[key] = tuple(str(v).upper() if key == "watchlist" else str(v) for v in value)
        elif key in CEILINGS:
            values[key] = min(Decimal(str(value)), CEILINGS[key])
        else:
            values[key] = value
    return Limits(**values)
