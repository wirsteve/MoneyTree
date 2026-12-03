"""Runner for small-account study v2 (strategies/registry/candidates/small-account-v2.md). Deterministic.

    PYTHONPATH=src python -m moneytree.validation.study_v2 [--evidence evidence/]

Order of work follows the pre-registration: every variant on development + validation, gates, derived
sizing, compounding-first selection, then the lockbox exactly once for the selected variant (access is
appended to evidence/lockbox-access.log). Writes results.json and manifest.json; the human report.md
is written from results.json and stored beside them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess  # nosec B404 - fixed git commands for the evidence manifest
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from moneytree.analytics.blackscholes import Kind
from moneytree.backtest import allocation as alloc
from moneytree.backtest import long_options, swing
from moneytree.data import history
from moneytree.strategies import allocation as c_rules
from moneytree.strategies import swing as m_rules
from moneytree.validation import growth, stats

ROOT = Path(__file__).resolve().parents[3]
CAPITAL = 150.0
SLIP, SLIP_STRESS = 0.0005, 0.0010
DEV = (date(2005, 1, 1), date(2018, 12, 31))
VAL = (date(2019, 1, 1), date(2024, 12, 31))
LOCK = (date(2025, 1, 1), date(2026, 11, 30))
N_TRIALS = 11
K_GRID = (1.0, 0.75, 0.5, 0.33, 0.25)
HORIZON = 756  # three years of trading days
MAX_P_HALT, MAX_DD95 = 0.05, 0.10
MIN_TRADES, MIN_LOCK_TRADES, MIN_YEARS_POSITIVE = 100, 30, 0.60
SEED, REPS, BLOCK = 20261203, 2000, 21
STRESS = {
    "2008": (date(2008, 1, 1), date(2008, 12, 31)),
    "Feb 2018": (date(2018, 1, 26), date(2018, 2, 28)),
    "Q4 2018": (date(2018, 10, 1), date(2018, 12, 31)),
    "Mar 2020": (date(2020, 2, 19), date(2020, 3, 31)),
    "2022": (date(2022, 1, 1), date(2022, 12, 31)),
}
CANDIDATES = ("C1", "C2", "C3", "C4", "C5", "O1", "O2", "M1", "M2", "M3", "M4")


@dataclass
class Curve:
    days: list[date]
    equity: list[float]
    trade_returns: list[float] = field(default_factory=list)  # position-level, net of slippage
    holds: list[int] = field(default_factory=list)
    n_trades: int = 0
    exposure: float = 0.0
    notes: dict[str, Any] = field(default_factory=dict)


def load_prices(symbols: Sequence[str]) -> tuple[alloc.Prices, dict[date, float], list[date], dict[str, str]]:
    hashes = history.ensure([*symbols, "^VIX"])
    bars = {s: history.load(s) for s in symbols}
    vix = {b.day: b.close for b in history.load("^VIX")}
    calendar = [b.day for b in bars["SPY"]]
    return alloc.Prices(bars), vix, calendar, hashes


def run_variant(
    vid: str,
    prices: alloc.Prices,
    vix: dict[date, float],
    cal: list[date],
    *,
    span: tuple[date, date],
    slip: float,
) -> Curve:
    start, end = span
    if vid.startswith(("B", "C")):
        r = alloc.run(prices, cal, c_rules.VARIANTS[vid], start=start, end=end, capital=CAPITAL, slip=slip)
        return Curve(r.days, r.equity, n_trades=r.rebalances, exposure=statistics.fmean(r.exposure))
    if vid.startswith("M"):
        s = swing.run(prices, cal, m_rules.RULES[vid], start=start, end=end, capital=CAPITAL, slip=slip)
        rets = [t.ret for t in s.trades]
        return Curve(
            s.days,
            s.equity,
            rets,
            [t.held for t in s.trades],
            len(rets),
            statistics.fmean(s.exposure),
            {"skipped_unsettled": s.skipped_unsettled, "skipped_min_order": s.skipped_min_order},
        )
    kind: Kind = "call" if vid == "O1" else "put"
    o = long_options.run(
        prices, vix, cal, kind, start=start, end=end, slip=slip * 10,  # 0.5% of premium per side (v1)
        limits=long_options.limits_at(Decimal(int(CAPITAL))),
    )  # fmt: skip
    days = [d for d in cal if start <= d <= end]
    pnl_on: dict[date, list[float]] = {}
    for t in o.trades:
        pnl_on.setdefault(t.exit_day, []).append(t.ret)
    eq, curve = CAPITAL, []
    for d in days:  # proxy account: each trade risks 5% of equity (GR-11 ceiling), booked at exit
        for tr in pnl_on.get(d, []):
            eq *= 1 + 0.05 * tr
        curve.append(eq)
    rets = [t.ret for t in o.trades]
    return Curve(
        days, curve, rets, [(t.exit_day - t.entry_day).days for t in o.trades], len(rets), 0.05,
        {"guard_rejections": o.guard_rejections, "guard_reasons": o.guard_reasons},
    )  # fmt: skip


def period_return(c: Curve, span: tuple[date, date]) -> float:
    pts = [(d, v) for d, v in zip(c.days, c.equity, strict=True) if span[0] <= d <= span[1]]
    if len(pts) < 2:  # noqa: PLR2004
        return 0.0
    i = c.days.index(pts[0][0])
    base = c.equity[i - 1] if i > 0 else pts[0][1]
    return pts[-1][1] / base - 1


def size(daily: Sequence[float]) -> dict[str, Any]:
    """Largest exposure k in K_GRID passing G16 and G8 (CG-05), with the compounding summary at that k."""
    tried: list[dict[str, Any]] = []
    for k in K_GRID:
        scaled = [k * r for r in daily]
        sim = growth.simulate(
            scaled, fraction=1.0, n_trades=HORIZON, capital=CAPITAL, reps=REPS, seed=SEED, block=BLOCK
        )
        row: dict[str, Any] = {"k": k, "p_halt_3y": sim.p_halt, "median_3y": sim.median,
                               "p05_3y": sim.p05, "p95_3y": sim.p95, "p_ruin_3y": sim.p_ruin}  # fmt: skip
        if sim.p_halt <= MAX_P_HALT:
            row["dd95"] = stats.block_bootstrap_max_dd(scaled, block=BLOCK, reps=REPS, seed=SEED)
            if row["dd95"] <= MAX_DD95:
                return {"chosen": row, "tried": tried}
        tried.append(row)
    return {"chosen": None, "tried": tried}


def trade_stats(c: Curve, years: float, slip: float) -> dict[str, Any]:
    r = c.trade_returns
    if not r:
        return {"position_level": "n/a (allocation rule: holdings change monthly)"}
    wins = [x for x in r if x > 0]
    losses = [-x for x in r if x <= 0]
    avg_w = statistics.fmean(wins) if wins else 0.0
    avg_l = statistics.fmean(losses) if losses else 0.0
    lo, hi = growth.wilson_interval(len(wins), len(r))
    return {
        "win_rate": len(wins) / len(r),
        "win_rate_ci95": [lo, hi],
        "avg_win": avg_w,
        "avg_loss": avg_l,
        "breakeven_win_rate": (avg_l / (avg_w + avg_l)) if avg_w + avg_l > 0 else None,
        "expectancy_per_trade": statistics.fmean(r),
        "median_trade": statistics.median(r),
        "worst_trade": min(r),
        "best_trade": max(r),
        "trades_per_year": len(r) / years,
        "avg_hold_days": statistics.fmean(c.holds) if c.holds else None,
        "kelly_fraction_cash_capped": growth.kelly_empirical(r, f_max=1.0),
        "round_trip_cost": 2 * slip,
    }


def evaluate(prices: alloc.Prices, vix: dict[date, float], cal: list[date]) -> dict[str, Any]:
    span = (DEV[0], VAL[1])
    years = (span[1] - span[0]).days / 365.25
    curves = {v: run_variant(v, prices, vix, cal, span=span, slip=SLIP) for v in ("B0", *CANDIDATES)}
    daily = {v: stats.returns(c.equity) for v, c in curves.items()}
    trial_sr = [statistics.fmean(daily[v]) / statistics.stdev(daily[v]) for v in CANDIDATES]
    out: dict[str, Any] = {}
    for v in ("B0", *CANDIDATES):
        c = curves[v]
        stressed = run_variant(v, prices, vix, cal, span=span, slip=SLIP_STRESS) if v != "B0" else c
        free = run_variant(v, prices, vix, cal, span=span, slip=0.0) if v.startswith(("C", "M")) else c
        yearly = {y: x for y, x in stats.yearly_returns(c.equity, c.days).items() if 2006 <= y <= 2024}  # noqa: PLR2004
        executable = not v.startswith("O")
        row: dict[str, Any] = {
            "trades": c.n_trades,
            "exposure_mean": c.exposure,
            "cagr": stats.cagr(c.equity, c.days),
            "cagr_no_costs": stats.cagr(free.equity, free.days),
            "sharpe": stats.sharpe(daily[v]),
            "sharpe_ci95": stats.bootstrap_sharpe_ci(daily[v]),
            "max_dd": stats.max_drawdown(c.equity),
            "dev_return": period_return(c, DEV),
            "val_return": period_return(c, VAL),
            "stress_return_10bps": stressed.equity[-1] / CAPITAL - 1,
            "dsr": stats.deflated_sharpe(daily[v], N_TRIALS, trial_sr) if v != "B0" else None,
            "years_positive": sum(x > 0 for x in yearly.values()) / len(yearly),
            "stress": {k: period_return(c, s) for k, s in STRESS.items()},
            "trade_stats": trade_stats(c, years, SLIP),
            "notes": c.notes,
            "executable_at_150": executable,
        }
        if v == "B0":
            out[v] = row
            continue
        sizing = size(daily[v]) if executable else {"chosen": None, "tried": []}
        chosen = sizing["chosen"]
        row["sizing"] = sizing
        row["gates"] = {
            "G1": c.n_trades >= MIN_TRADES,
            "G2": row["dev_return"] > 0 and row["val_return"] > 0,
            "G3": row["stress_return_10bps"] > 0,
            "G4": row["dsr"] >= 0.95,  # noqa: PLR2004
            "G7": row["years_positive"] >= MIN_YEARS_POSITIVE,
            "G8": chosen is not None,
            "G13": True,  # universe = the most liquid US ETFs, by construction
            "G16": chosen is not None,
            "G17": chosen is not None and chosen["median_3y"] > CAPITAL,
            "G18": executable,
        }
        row["eligible"] = all(row["gates"].values())
        out[v] = row
    return out


def select(results: dict[str, Any]) -> str | None:
    eligible = [v for v in CANDIDATES if results[v]["eligible"]]
    if not eligible:
        return None
    key: Callable[[str], tuple[float, float, int]] = lambda v: (  # noqa: E731
        -results[v]["sizing"]["chosen"]["median_3y"],
        results[v]["sizing"]["chosen"]["p_halt_3y"],
        results[v]["trades"],
    )
    return sorted(eligible, key=key)[0]


def lockbox(
    vid: str, k: float, prices: alloc.Prices, vix: dict[date, float], cal: list[date]
) -> dict[str, Any]:
    log = ROOT / "evidence" / "lockbox-access.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as f:
        f.write(f"{datetime.now(UTC).isoformat()} study=small-account-v2 variant={vid} k={k} once\n")
    c = run_variant(vid, prices, vix, cal, span=LOCK, slip=SLIP)
    daily = [k * r for r in stats.returns(c.equity)]
    eq = [CAPITAL]
    for r in daily:
        eq.append(eq[-1] * (1 + r))
    res = {"trades": c.n_trades, "net_return": eq[-1] / CAPITAL - 1, "max_dd": stats.max_drawdown(eq)}
    res["pass"] = res["net_return"] > 0 and res["max_dd"] <= MAX_DD95
    res["sufficient_evidence"] = c.n_trades >= MIN_LOCK_TRADES
    return res


def sensitivity_close_fill(prices: alloc.Prices, cal: list[date]) -> dict[str, Any]:
    out = {}
    for v in ("M1", "M2", "M3", "M4"):
        s = swing.run(prices, cal, m_rules.RULES[v], start=DEV[0], end=VAL[1], capital=CAPITAL, slip=SLIP,
                      fill="close")  # fmt: skip
        out[v] = {"cagr": stats.cagr(s.equity, s.days), "trades": len(s.trades),
                  "max_dd": stats.max_drawdown(s.equity)}  # fmt: skip
    return out


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()  # noqa: S603, S607  # nosec B603 B607


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", type=Path, default=ROOT / "evidence" / "strategies" / "small-account-v2")
    args = ap.parse_args(argv)
    symbols = sorted(set(c_rules.UNIVERSE) | set(m_rules.INDEX_ETFS))
    prices, vix, cal, hashes = load_prices(symbols)
    results = evaluate(prices, vix, cal)
    chosen = select(results)
    lock = None
    if chosen is not None:
        lock = lockbox(chosen, results[chosen]["sizing"]["chosen"]["k"], prices, vix, cal)
    payload = {
        "study": "small-account-v2",
        "selected": chosen,
        "lockbox": lock,
        "variants": results,
        "sensitivity_close_fill": sensitivity_close_fill(prices, cal),
        "illustrations": {
            "25_x_2pct": growth.compound(CAPITAL, [0.02] * 25),
            "1_x_50pct": growth.compound(CAPITAL, [0.5]),
            "kelly_multiple_for_5pct_halt_risk": growth.kelly_fraction_for_ruin(0.8, 0.05),
        },
    }
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    outdir = args.evidence / run_id
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "results.json").write_text(json.dumps(payload, indent=2, default=str))
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(outdir.iterdir())}
    manifest = {
        "run_id": run_id,
        "created_utc": datetime.now(UTC).isoformat(),
        "git_sha": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain")),
        "uv_lock_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "preregistration_sha256": hashlib.sha256(
            (ROOT / "strategies/registry/candidates/small-account-v2.md").read_bytes()
        ).hexdigest(),
        "data_sha256": hashes,
        "seed": SEED,
        "bootstrap": {"reps": REPS, "block": BLOCK, "horizon_days": HORIZON},
        "outputs_sha256": files,
    }
    (outdir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({"run_id": run_id, "selected": chosen, "lockbox": lock}, default=str))
    print(outdir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
