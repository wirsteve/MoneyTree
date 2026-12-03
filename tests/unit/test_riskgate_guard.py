"""Guard for Robinhood MCP tool calls. Requirement IDs in comments map to REQUIREMENTS.md."""

from __future__ import annotations

import io
import json
import subprocess
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from riskgate import hook
from riskgate.guard import Context, Decision, decide, split_tool
from riskgate.limits import CEILINGS, Limits, load_limits

RH = "mcp__robinhood-trading__"
WED_10AM_ET = datetime(2026, 12, 2, 15, 0, tzinfo=UTC)
LIMITS = Limits(
    allowed_account_ids=("AGENT1",),
    watchlist=("SPY", "AAPL"),
    max_contracts_per_order=Decimal(2),
    max_premium_per_order_usd=Decimal(300),
    max_csp_collateral_usd=Decimal(3_000),
    max_opening_orders_per_day=Decimal(3),
)


def order(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "account_number": "AGENT1",
        "symbol": "SPY",
        "option_type": "call",
        "strike_price": "600",
        "expiration_date": "2026-12-31",
        "action": "buy_to_open",
        "order_type": "limit",
        "limit_price": "1.50",
        "quantity": 1,
        "time_in_force": "gfd",
    }
    base.update(over)
    return base


def ctx(**kw: Any) -> Context:
    args: dict[str, Any] = {"limits": LIMITS, "now": WED_10AM_ET, "guard_verified": True, "desk_mode": True}
    args.update(kw)
    return Context(**args)


def call(tool: str, inp: dict[str, Any] | None = None, **kw: Any) -> Decision:
    return decide(tool, inp or {}, ctx(**kw))


def place(inp: dict[str, Any], **kw: Any) -> Decision:
    return call(RH + "place_option_order", inp, **kw)


def test_split_tool() -> None:
    assert split_tool("mcp__robinhood-trading__get_portfolio") == ("robinhood-trading", "get_portfolio")
    assert split_tool("Bash") == ("", "Bash")


def test_reads_and_cancels_allowed() -> None:  # BR-01
    for tool in ("get_portfolio", "get_option_chains", "review_option_order"):
        assert call(RH + tool, halted=True).allow
    d = call(RH + "cancel_option_order", opens_today=99, halted=True)
    assert d.allow and d.kind == "cancel"  # GR-16: cancelling reduces risk, allowed even when halted


@pytest.mark.parametrize("tool", ["exercise_option", "transfer_funds", "withdraw", "deposit", "link_bank"])
def test_money_movement_and_exercise_always_blocked(tool: str) -> None:  # GR-02, GR-07
    assert not call(RH + tool, {}).allow
    assert not call(f"mcp__other__{tool}", {}).allow


def test_unknown_robinhood_tool_blocked() -> None:  # deny by default
    assert not call(RH + "place_crypto_order", {}).allow
    assert not call(RH + "replace_option_order", {}).allow


def test_other_servers() -> None:  # BR-01: no other broker can trade
    assert not call("mcp__somebroker__place_order", {}).allow
    d = call("mcp__notion__notion-search", {})
    assert d.allow and d.kind == "other"


def test_equity_sell_only() -> None:  # GR-06
    assert call(RH + "place_equity_order", {"side": "sell"}).allow
    assert not call(RH + "place_equity_order", {"side": "buy"}).allow


def test_buy_to_open_within_limits_allowed() -> None:
    d = place(order())
    assert d.allow and d.kind == "open", d.reasons


def test_premium_over_limit_blocked() -> None:  # GR-10
    d = place(order(limit_price="1.60", quantity=2))  # $320 > $300
    assert not d.allow and any("premium" in r for r in d.reasons)


def test_multi_leg_blocked() -> None:  # GR-09
    assert not place(order(legs=[{}, {}])).allow


def test_single_leg_list_is_read() -> None:
    inp = order()
    leg = {k: inp.pop(k) for k in ("symbol", "option_type", "strike_price", "expiration_date", "action")}
    assert place({**inp, "legs": [leg]}).allow


def test_sell_call_to_open_blocked() -> None:  # GR-06: no naked or covered calls
    d = place(order(action="sell_to_open", limit_price="2"))
    assert not d.allow and any("calls" in r for r in d.reasons)


def test_cash_secured_put_collateral() -> None:  # GR-04, GR-06
    assert place(order(action="sell_to_open", option_type="put", strike_price="25", symbol="AAPL")).allow
    d = place(order(action="sell_to_open", option_type="put", strike_price="31"))  # $3,100 > $3,000
    assert not d.allow and any("collateral" in r for r in d.reasons)


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("order_type", "market", "GR-12"),
        ("limit_price", "0", "GR-12"),
        ("time_in_force", "gtc", "GR-12"),
        ("quantity", "1.5", "GR-13"),
        ("quantity", 3, "GR-10"),
        ("account_number", "OTHER", "GR-01"),
        ("symbol", "TSLA", "FR-01"),
        ("expiration_date", "2026-12-04", "GR-07"),
        ("expiration_date", "2027-06-18", "GR-07"),
    ],
)
def test_order_field_rules(field: str, value: Any, code: str) -> None:
    d = place(order(**{field: value}))
    assert not d.allow
    assert any(r.startswith(code) for r in d.reasons), d.reasons


def test_unreadable_schema_blocked() -> None:  # GR-13 deny by default
    assert not place(order(strike_price=None)).allow
    assert not place(order(action="", side=None)).allow
    assert not place(order(expiration_date="soon")).allow


def test_unknown_effect_treated_as_open() -> None:
    d = place(order(action="buy", expiration_date="2026-12-04"))
    assert not d.allow  # DTE check applied, i.e. treated as opening


def test_kill_switch_blocks_opens_allows_closes() -> None:  # GR-16
    assert not place(order(), halted=True).allow
    d = place(order(action="sell_to_close"), halted=True)
    assert d.allow and d.kind == "close"


def test_closes_allowed_outside_watchlist_and_hours() -> None:
    sat = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    assert place(order(action="sell_to_close", symbol="TSLA"), now=sat, opens_today=99).allow


def test_market_hours() -> None:  # GR-15
    assert not place(order(), now=datetime(2026, 12, 2, 14, 0, tzinfo=UTC)).allow  # 09:00 ET
    assert not place(order(), now=datetime(2026, 12, 2, 21, 0, tzinfo=UTC)).allow  # 16:00 ET
    assert not place(order(), now=datetime(2026, 12, 5, 15, 0, tzinfo=UTC)).allow  # Saturday


def test_daily_cap() -> None:  # GR-14
    assert place(order(), opens_today=2).allow
    assert not place(order(), opens_today=3).allow


def test_duplicate_blocked() -> None:  # GR-13
    assert not place(order(), duplicate=True).allow


def test_unverified_guard_blocks_opens_not_closes() -> None:  # SR-03
    d = place(order(), guard_verified=False)
    assert not d.allow and any(r.startswith("SR-03") for r in d.reasons)
    assert place(order(action="sell_to_close"), guard_verified=False).allow


def test_empty_watchlist_allows_no_opens() -> None:  # FR-01, fail closed
    assert not decide(
        RH + "place_option_order", order(), Context(Limits(), WED_10AM_ET, guard_verified=True)
    ).allow


@given(
    price=st.decimals(min_value=Decimal("0.01"), max_value=Decimal(10), places=2),
    qty=st.integers(min_value=1, max_value=5),
)
def test_buy_premium_property(price: Decimal, qty: int) -> None:  # GR-10
    d = place(order(limit_price=str(price), quantity=qty))
    within = price * 100 * qty <= LIMITS.max_premium_per_order_usd and qty <= LIMITS.max_contracts_per_order
    assert d.allow == within


def test_load_limits_clamps_to_ceilings(tmp_path: Path) -> None:  # GR-11
    p = tmp_path / "limits.toml"
    p.write_text(
        '[account]\nallowed_account_ids = ["A1"]\n[universe]\nwatchlist = ["spy"]\n'
        "[size]\nmax_contracts_per_order = 500\nmax_premium_per_order_usd = 150\nbogus = 1\n"
    )
    lim = load_limits(p)
    assert lim.max_contracts_per_order == CEILINGS["max_contracts_per_order"]
    assert lim.max_premium_per_order_usd == Decimal(150)
    assert lim.watchlist == ("SPY",)
    assert lim.allowed_account_ids == ("A1",)


# ---------------- hook ----------------


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "limits.toml").write_text('[universe]\nwatchlist = ["SPY"]\n')
    monkeypatch.setattr(hook, "DESK", tmp_path)
    monkeypatch.setattr(hook, "LOG", tmp_path / "logs" / "guard.jsonl")
    monkeypatch.setattr(hook, "guard_matches_main", lambda: True)
    return tmp_path


def run_hook(monkeypatch: pytest.MonkeyPatch, payload: str) -> int:
    monkeypatch.setattr("sys.stdin", io.StringIO(payload))
    return hook.main()


def test_hook_blocks_exercise_and_logs(desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rc = run_hook(monkeypatch, json.dumps({"tool_name": RH + "exercise_option", "tool_input": {}}))
    assert rc == 2
    rec = json.loads((desk / "logs" / "guard.jsonl").read_text().splitlines()[0])
    assert rec["allow"] is False


def test_hook_allows_reads(desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert run_hook(monkeypatch, json.dumps({"tool_name": RH + "get_portfolio", "tool_input": {}})) == 0


def test_hook_kill_file(desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # GR-16
    (desk / "KILL").write_text("")
    payload = json.dumps({"tool_name": RH + "place_option_order", "tool_input": order()})
    assert run_hook(monkeypatch, payload) == 2


def test_hook_fails_closed(desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert run_hook(monkeypatch, "not json") == 2
    (desk / "limits.toml").write_text("not = [valid toml")
    assert run_hook(monkeypatch, json.dumps({"tool_name": RH + "get_portfolio"})) == 2


def test_hook_duplicate_and_daily_count(desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 12, 2, 15, 0, tzinfo=UTC)
    log = desk / "logs" / "guard.jsonl"
    log.parent.mkdir()
    inp = order()
    rec = {
        "ts": now.isoformat(),
        "date_et": "2026-12-02",
        "tool": RH + "place_option_order",
        "input": hook.redact(inp),
        "allow": True,
        "kind": "open",
    }
    log.write_text(json.dumps(rec) + "\n")
    records = hook._records()
    assert hook.opens_today(records, now) == 1
    assert hook.is_duplicate(records, RH + "place_option_order", inp, now)
    assert not hook.is_duplicate(records, RH + "place_option_order", order(quantity=2), now)


def test_guard_matches_main_false_outside_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hook, "REPO", tmp_path)  # not a git repo: fail closed
    assert hook.guard_matches_main() is False


def test_log_redacts_accounts() -> None:  # CLAUDE.md rule 2
    assert hook.redact({"account_number": "123", "legs": [{"account": "9", "x": 1}]}) == {
        "account_number": "***",
        "legs": [{"account": "***", "x": 1}],
    }


# ---------------- cloud desk (ADR-014) ----------------


def test_writes_blocked_outside_desk_mode() -> None:  # ADR-014, CLAUDE.md rule 1
    assert call(RH + "get_portfolio", desk_mode=False).allow
    for tool in ("place_option_order", "cancel_option_order", "place_equity_order"):
        d = call(RH + tool, order(action="sell_to_close"), desk_mode=False)
        assert not d.allow and "ADR-014" in d.reasons[0]


def test_unknown_state_blocks_opens_not_closes() -> None:  # GR-14, ADR-014
    d = place(order(), state_known=False)
    assert not d.allow and any("history" in r for r in d.reasons)
    assert place(order(action="sell_to_close"), state_known=False).allow


def test_hook_desk_mode_from_env_only(desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = json.dumps({"tool_name": RH + "cancel_option_order", "tool_input": {}})
    monkeypatch.delenv("MONEYTREE_DESK", raising=False)
    assert run_hook(monkeypatch, payload) == 2
    monkeypatch.setenv("MONEYTREE_DESK", "1")
    assert run_hook(monkeypatch, payload) == 0


def test_hook_counts_remote_opens(desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # GR-14
    monkeypatch.setenv("MONEYTREE_DESK", "1")
    today = datetime.now(UTC).astimezone(hook.ET).date().isoformat()
    remote = [
        {"ts": f"{today}T00:00:0{i}+00:00", "date_et": today, "allow": True, "kind": "open"} for i in range(5)
    ]
    monkeypatch.setattr(hook, "remote_records", lambda: (remote, True))
    payload = json.dumps({"tool_name": RH + "place_option_order", "tool_input": order()})
    assert run_hook(monkeypatch, payload) == 2
    rec = json.loads((desk / "logs" / "guard.jsonl").read_text().splitlines()[-1])
    assert any("GR-14" in r for r in rec["reasons"])


def test_hook_unreadable_remote_blocks_open(desk: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MONEYTREE_DESK", "1")
    monkeypatch.setattr(hook, "remote_records", lambda: ([], False))
    payload = json.dumps({"tool_name": RH + "place_option_order", "tool_input": order()})
    assert run_hook(monkeypatch, payload) == 2


def test_merge_records_dedupes_and_sorts() -> None:
    a = {"ts": "2026-12-02T15:00:00+00:00", "x": 1}
    b = {"ts": "2026-12-01T15:00:00+00:00", "x": 2}
    assert hook.merge_records([a, b], [a]) == [b, a]


def _git_repo(path: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)  # noqa: S603,S607


def test_publish_and_read_back_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    origin.mkdir()
    work.mkdir()
    _git_repo(origin, "init", "--bare", "-q")
    _git_repo(work, "init", "-q")
    _git_repo(work, "remote", "add", "origin", str(origin))
    logs = work / "trading-desk" / "logs"
    logs.mkdir(parents=True)
    monkeypatch.setattr(hook, "REPO", work)
    monkeypatch.setattr(hook, "LOG", logs / "guard.jsonl")
    assert hook.remote_records() == ([], True)  # branch absent yet: known-empty
    (logs / "guard.jsonl").write_text(json.dumps({"ts": "1", "kind": "open"}) + "\n")
    (logs / "2026-12-02.md").write_text("run 1\n")
    assert hook.publish() == 0
    (logs / "guard.jsonl").write_text(json.dumps({"ts": "2", "kind": "open"}) + "\n")
    assert hook.publish() == 0
    records, ok = hook.remote_records()
    assert ok and [r["ts"] for r in records] == ["1", "2"]
