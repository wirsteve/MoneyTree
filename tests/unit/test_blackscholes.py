"""Black-Scholes analytics: golden cross-check against an independent implementation, plus invariants."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from moneytree.analytics.blackscholes import Inputs, delta, implied_vol, price, vega

GOLDEN = json.loads((Path(__file__).parents[1] / "golden" / "tradingcalc_bs.json").read_text())


@pytest.mark.parametrize("case", GOLDEN["bs"])
def test_matches_tradingcalc(case: dict[str, Any]) -> None:
    x = Inputs(
        case["spot"],
        case["strike"],
        case["days"],
        case["vol_pct"] / 100,
        case["rate_pct"] / 100,
        case["q_pct"] / 100,
    )
    assert price(x, "call") == pytest.approx(case["call"], abs=1e-9)
    assert price(x, "put") == pytest.approx(case["put"], abs=1e-9)
    assert delta(x, "call") == pytest.approx(case["delta_call"], abs=1e-12)
    assert delta(x, "put") == pytest.approx(case["delta_put"], abs=1e-12)
    assert vega(x) / 100 == pytest.approx(case["vega_per_pct"], abs=1e-12)


@pytest.mark.parametrize("case", GOLDEN["iv"])
def test_iv_matches_tradingcalc(case: dict[str, Any]) -> None:
    iv = implied_vol(
        case["price"],
        case["spot"],
        case["strike"],
        case["days"],
        kind=case["kind"],
        rate=case["rate_pct"] / 100,
    )
    assert iv is not None and iv * 100 == pytest.approx(case["iv_pct"], abs=1e-4)


def test_iv_rejects_impossible_prices() -> None:
    assert implied_vol(0.0, 100, 90, 30, kind="put") is None
    assert implied_vol(95.0, 100, 90, 30, kind="put") is None  # above strike: impossible
    assert implied_vol(5.0, 100, 110, 30, kind="put") is None  # below intrinsic


def test_inputs_must_be_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        Inputs(100, 100, 0, 0.2)


inputs = st.builds(
    Inputs,
    spot=st.floats(5, 1000),
    strike=st.floats(5, 1000),
    days=st.floats(1, 400),
    vol=st.floats(0.05, 1.5),
    rate=st.floats(0, 0.08),
    div_yield=st.floats(0, 0.05),
)


@settings(max_examples=300)
@given(inputs)
def test_put_call_parity(x: Inputs) -> None:
    lhs = price(x, "call") - price(x, "put")
    rhs = x.spot * math.exp(-x.div_yield * x.t) - x.strike * math.exp(-x.rate * x.t)
    assert lhs == pytest.approx(rhs, abs=1e-8 * max(x.spot, x.strike))


@settings(max_examples=300)
@given(inputs)
def test_delta_bounds(x: Inputs) -> None:
    assert 0.0 <= delta(x, "call") <= 1.0
    assert -1.0 <= delta(x, "put") <= 0.0


@settings(max_examples=200)
@given(inputs)
def test_iv_round_trip(x: Inputs) -> None:
    p = price(x, "put")
    if vega(x) < 1e-3 or p < 0.01:
        return  # not identifiable: flat price in vol
    iv = implied_vol(p, x.spot, x.strike, x.days, kind="put", rate=x.rate, div_yield=x.div_yield)
    assert iv is not None and iv == pytest.approx(x.vol, abs=1e-4)
