"""Desk CLI. `python -m moneytree.desk plan SNAPSHOT.json` prints the plan JSON and writes a report.

`python -m moneytree.desk targets` prints which chains the agent should fetch.
Exit codes: 0 plan produced, 3 snapshot unreadable (agent must not open anything).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from moneytree.common.snapshot import SnapshotError, parse
from moneytree.desk.plan import build
from moneytree.desk.report import render
from moneytree.positions.exits import ET
from moneytree.strategies.csp import MAX_DTE, MIN_DTE
from riskgate.limits import load_limits

REPO = Path(__file__).resolve().parents[3]
DESK = REPO / "trading-desk"
SNAPSHOT_UNREADABLE = 3
APPROVED = REPO / "strategies" / "registry" / "approved"


def approved_structures() -> frozenset[str]:
    """Structures with an owner-approved strategy version, e.g. approved/cash_secured_put-v1.toml."""
    return (
        frozenset(p.stem.split("-v")[0] for p in APPROVED.glob("*.toml"))
        if APPROVED.exists()
        else frozenset()
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m moneytree.desk")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("snapshot", type=Path)
    sub.add_parser("targets")
    args = ap.parse_args(argv)
    limits = load_limits(DESK / "limits.toml")
    now = datetime.now(UTC)
    if args.cmd == "targets":
        print(
            json.dumps({"symbols": list(limits.watchlist), "option_type": "put", "dte": [MIN_DTE, MAX_DTE]})
        )
        return 0
    try:
        raw = json.loads(args.snapshot.read_text())
        snap = parse(raw if isinstance(raw, dict) else {})
    except (OSError, json.JSONDecodeError, SnapshotError, TypeError, ValueError) as exc:
        print(json.dumps({"error": f"snapshot unreadable: {exc}", "opens": [], "closes": []}))
        return SNAPSHOT_UNREADABLE
    plan = build(snap, limits, now, halted=(DESK / "KILL").exists(), approved=approved_structures())
    report = DESK / "logs" / f"{now.astimezone(ET).date().isoformat()}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    with report.open("a") as f:
        f.write(render(plan, snap))
    print(json.dumps(plan.as_dict(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
