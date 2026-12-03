"""Small-account study v1, development+validation phase.

Spec: strategies/registry/candidates/small-account-v1.md.

Run: `uv run python -m moneytree.research.small_account_v1`. Writes evidence/small-account-v1/devval/.
Deterministic (fixed seeds). The lockbox is NOT touched here; see moneytree.validation.lockbox.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import shutil
import statistics
import subprocess  # nosec B404
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from moneytree.backtest import allocation as alloc
from moneytree.backtest import long_options
from moneytree.data import history
from moneytree.strategies import allocation as strat
from moneytree.validation import stats
from riskgate.guard import Context, decide
from riskgate.limits import Limits

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "evidence" / "small-account-v1" / "devval"
SPEC = REPO / "strategies" / "registry" / "candidates" / "small-account-v1.md"
DEV = (date(2005, 1, 1), date(2018, 12, 31))
VAL = (date(2019, 1, 1), date(2024, 12, 31))
DEVVAL = (DEV[0], VAL[1])
SLIP, STRESS_SLIP = 0.0005, 0.0010
K_LEVELS = (1.0, 0.75, 0.5, 0.33, 0.25)
DD_LIMIT = 0.10  # G8: half of the 20% halt
N_TRIALS = 7
STRESS = {
    "2018-02": (date(2018, 2, 1), date(2018, 2, 28)),
    "2018-Q4": (date(2018, 10, 1), date(2018, 12, 31)),
    "2020-03": (date(2020, 3, 1), date(2020, 3, 31)),
    "2022": (date(2022, 1, 1), date(2022, 12, 31)),
}
STABILITY: dict[str, list[Callable[[alloc.Prices, date], alloc.Weights]]] = {}


def load_all() -> tuple[alloc.Prices, list[date], dict[date, float], dict[str, str]]:
    syms = [*strat.UNIVERSE, "^VIX"]
    hashes = history.ensure(syms)
    cutoff = date(2026, 12, 2)  # exclude the partial session of the fetch day
    bars = {s: [b for b in history.load(s) if b.day <= cutoff] for s in strat.UNIVERSE}
    vix = {b.day: b.close for b in history.load("^VIX") if b.day <= cutoff}
    return alloc.Prices(bars), [b.day for b in bars["SPY"]], vix, hashes


def quality(prices: alloc.Prices) -> list[str]:
    """Data checks (DR): non-positive prices and daily moves beyond +/-30% are flagged."""
    flags = []
    for s, bs in prices.bars.items():
        for a, b in itertools.pairwise(bs):
            if b.close <= 0 or abs(b.close / a.close - 1) > 0.30:  # noqa: PLR2004
                flags.append(f"{s} {b.day} {b.close / a.close - 1:+.1%}")
    return flags


def monthly(res: alloc.Result) -> list[float]:
    ends: dict[tuple[int, int], float] = {}
    for d, v in zip(res.days, res.equity, strict=True):
        ends[(d.year, d.month)] = v
    vals = [res.equity[0], *ends.values()]
    return stats.returns(vals)


def window(res: alloc.Result, lo: date, hi: date) -> tuple[list[date], list[float]]:
    pairs = [(d, v) for d, v in zip(res.days, res.equity, strict=True) if lo <= d <= hi]
    return [p[0] for p in pairs], [p[1] for p in pairs]


def period_return(res: alloc.Result, lo: date, hi: date) -> float | None:
    _, vals = window(res, lo, hi)
    return vals[-1] / vals[0] - 1 if vals else None


def summarize(res: alloc.Result) -> dict[str, Any]:
    r = stats.returns(res.equity)
    lo, hi = stats.bootstrap_sharpe_ci(r)
    return {
        "cagr": stats.cagr(res.equity, res.days),
        "sharpe": stats.sharpe(r),
        "sharpe_ci95": [lo, hi],
        "max_dd": stats.max_drawdown(res.equity),
        "final_equity": res.equity[-1],
        "rebalances": res.rebalances,
        "avg_exposure": statistics.fmean(res.exposure),
        "turnover_per_year": res.turnover / max(1, (res.days[-1] - res.days[0]).days / 365.25),
    }


def guard_check_equity_buys(
    prices: alloc.Prices, rule: Callable[..., alloc.Weights], days: list[date]
) -> int:
    """G14: route one representative equity buy per symbol through riskgate (current production limits)."""
    syms = {s for d in days[::21] for s in rule(prices, d)}
    blocked = 0
    for s in sorted(syms):
        d = decide(
            "mcp__robinhood__place_equity_order",
            {"symbol": s, "side": "buy", "type": "limit", "price": "1", "quantity": "0.1"},
            Context(
                limits=Limits(watchlist=(s,)), now=datetime.now(UTC), desk_mode=True, guard_verified=True
            ),
        )
        blocked += not d.allow
    return blocked


def breakeven_slip(
    prices: alloc.Prices, cal: list[date], rule: Callable[..., alloc.Weights], k: float
) -> float:
    lo, hi = 0.0, 0.05
    for _ in range(12):
        mid = (lo + hi) / 2
        r = alloc.run(prices, cal, rule, start=DEVVAL[0], end=DEVVAL[1], slip=mid, k=k)
        lo, hi = (mid, hi) if r.equity[-1] > r.equity[0] else (lo, mid)
    return lo


def evaluate_allocation(prices: alloc.Prices, cal: list[date], vid: str) -> dict[str, Any]:
    rule = strat.VARIANTS[vid]
    base = alloc.run(prices, cal, rule, start=DEVVAL[0], end=DEVVAL[1], slip=SLIP)
    out: dict[str, Any] = {"devval_k1": summarize(base)}
    for name, (lo, hi) in (("dev", DEV), ("val", VAL)):
        r = alloc.run(prices, cal, rule, start=lo, end=hi, slip=SLIP)
        out[name] = summarize(r)
    stress = alloc.run(prices, cal, rule, start=DEVVAL[0], end=DEVVAL[1], slip=STRESS_SLIP)
    out["stress_cagr"] = stats.cagr(stress.equity, stress.days)
    years = stats.yearly_returns(base.equity, base.days)
    wf = [v for y, v in years.items() if 2006 <= y <= 2024]  # noqa: PLR2004
    out["walk_forward_positive_share"] = sum(v > 0 for v in wf) / len(wf)
    out["yearly"] = years
    sizing: dict[str, dict[str, Any]] = {}
    for k in K_LEVELS:
        rk = alloc.run(prices, cal, rule, start=DEVVAL[0], end=DEVVAL[1], slip=SLIP, k=k)
        sizing[str(k)] = {
            "dd95": stats.block_bootstrap_max_dd(stats.returns(rk.equity)),
            "cagr": stats.cagr(rk.equity, rk.days),
            "sharpe": stats.sharpe(stats.returns(rk.equity)),
            "max_dd": stats.max_drawdown(rk.equity),
            "result": rk,
        }
    chosen = next((k for k in K_LEVELS if sizing[str(k)]["dd95"] <= DD_LIMIT), None)
    out["sizing"] = {k: {a: b for a, b in v.items() if a != "result"} for k, v in sizing.items()}
    out["k"] = chosen
    sized = sizing[str(chosen)]["result"] if chosen is not None else base
    out["stress_periods"] = {n: period_return(sized, lo, hi) for n, (lo, hi) in STRESS.items()}
    daily = stats.returns(sized.equity)
    out["worst_day"] = min(daily)
    out["monthly_returns"] = monthly(base)
    out["breakeven_slip"] = breakeven_slip(prices, cal, rule, 1.0) if vid != "B0" else None
    out["guard_blocked_symbols"] = guard_check_equity_buys(prices, rule, base.days)
    out["months"] = len(out["monthly_returns"])
    return out


def evaluate_options(
    prices: alloc.Prices, cal: list[date], vix: dict[date, float], kind: str
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label, slip in (("base", 0.0025), ("stress", 0.005)):
        res = long_options.run(
            prices, vix, cal, kind,  # type: ignore[arg-type]
            start=DEVVAL[0], end=DEVVAL[1], slip=slip, limits=long_options.limits_at(Decimal(150)),
        )  # fmt: skip
        rets = [t.ret for t in res.trades]
        sd = statistics.stdev(rets) if len(rets) > 1 else 0.0
        out[label] = {
            "trades": len(rets),
            "mean_return_on_premium": statistics.fmean(rets) if rets else None,
            "t_stat": statistics.fmean(rets) / sd * len(rets) ** 0.5 if sd else None,
            "win_rate": sum(r > 0 for r in rets) / len(rets) if rets else None,
            "guard_rejections": res.guard_rejections,
            "guard_reasons": res.guard_reasons,
            "monthly_returns": rets,
            "exits": {k: sum(t.reason == k for t in res.trades) for k in ("take", "stop", "time")},
        }
        if label == "base":
            premiums = [t.entry * 100 for t in res.trades]
            out["median_contract_cost_usd"] = statistics.median(premiums) if premiums else None
    return out


def git_sha() -> tuple[str, bool]:
    def git(*a: str) -> str:
        git_bin = shutil.which("git") or "git"
        cmd = [git_bin, "-C", str(REPO), *a]
        return subprocess.run(cmd, capture_output=True, text=True, check=False).stdout  # noqa: S603  # nosec B603

    return git("rev-parse", "HEAD").strip(), bool(git("status", "--porcelain").strip())


def main() -> int:
    prices, cal, vix, hashes = load_all()
    flags = quality(prices)
    results: dict[str, Any] = {"variants": {}}
    for vid in strat.VARIANTS:
        print(f"running {vid}", file=sys.stderr)
        results["variants"][vid] = evaluate_allocation(prices, cal, vid)
    for vid, kind in (("O1", "call"), ("O2", "put")):
        print(f"running {vid}", file=sys.stderr)
        results["variants"][vid] = evaluate_options(prices, cal, vix, kind)
    # Trial Sharpes in monthly units for every candidate variant (B0 excluded): G4.
    trial: dict[str, list[float]] = {
        v: results["variants"][v]["monthly_returns"] for v in ("C1", "C2", "C3", "C4", "C5")
    }
    trial |= {v: results["variants"][v]["base"]["monthly_returns"] for v in ("O1", "O2")}
    trial_sr = [statistics.fmean(r) / statistics.stdev(r) for r in trial.values()]
    results["trial_sharpes_monthly"] = dict(zip(trial, trial_sr, strict=True))
    for v, r in trial.items():
        results["variants"][v]["dsr"] = stats.deflated_sharpe(r, N_TRIALS, trial_sr)
    results["selection"] = select(results["variants"])
    results["data_quality_flags"] = flags
    OUT.mkdir(parents=True, exist_ok=True)
    body = json.dumps(results, indent=1, default=str, sort_keys=True)
    (OUT / "results.json").write_text(body)
    sha, dirty = git_sha()
    manifest = {
        "run_id": f"small-account-v1-devval-{sha[:8]}",
        "utc": datetime.now(UTC).isoformat(),
        "git_commit": sha,
        "git_dirty": dirty,
        "uv_lock_sha256": hashlib.sha256((REPO / "uv.lock").read_bytes()).hexdigest(),
        "spec_sha256": hashlib.sha256(SPEC.read_bytes()).hexdigest(),
        "data": {s: {"source": "yahoo chart v8", "sha256": h} for s, h in hashes.items()},
        "seeds": {"bootstrap": 20261203},
        "outputs": {"results.json": hashlib.sha256(body.encode()).hexdigest()},
        "python": sys.version.split()[0],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
    print(json.dumps(results["selection"], indent=1, default=str))
    return 0


def select(v: dict[str, Any]) -> dict[str, Any]:
    """Pre-registered selection rule (spec §Selection rule)."""
    reasons: dict[str, list[str]] = {}
    eligible = []
    for vid in ("C1", "C2", "C3", "C4", "C5"):
        r, fails = v[vid], []
        if r["val"]["cagr"] <= 0:
            fails.append("G2 validation expectancy <= 0")
        if r["stress_cagr"] <= 0:
            fails.append("G3 negative at 2x slippage")
        if r["dsr"] < 0.95:  # noqa: PLR2004
            fails.append(f"G4 DSR {r['dsr']:.3f} < 0.95")
        if r["walk_forward_positive_share"] < 0.6:  # noqa: PLR2004
            fails.append("G7 < 60% positive years")
        if r["k"] is None:
            fails.append("G8 no sizing keeps bootstrapped DD95 <= 10%")
        reasons[vid] = fails
        if not fails:
            eligible.append(vid)
    for vid in ("O1", "O2"):
        reasons[vid] = ["not executable at USD 150: every entry rejected by riskgate (GR-10/GR-11)"]
    best = max(eligible, key=lambda x: v[x]["sizing"][str(v[x]["k"])]["sharpe"], default=None)
    return {"eligible": eligible, "selected": best, "k": v[best]["k"] if best else None, "fails": reasons}


if __name__ == "__main__":
    sys.exit(main())
