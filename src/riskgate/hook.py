"""Claude Code PreToolUse hook: every MCP tool call passes through riskgate.guard.decide.

Exit 0 = allow, exit 2 = block (the reason is shown to Claude). Fails closed: any error while
checking a Robinhood tool blocks it. Standard library only, so it runs with any python3 >= 3.11.
Wire it with `... || exit 2` so a missing interpreter also blocks (Claude Code only blocks on exit 2).
"""

from __future__ import annotations

import json
import shutil
import subprocess  # nosec B404
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from riskgate.guard import ET, Context, decide  # noqa: E402
from riskgate.limits import load_limits  # noqa: E402

DESK = REPO / "trading-desk"
LOG = DESK / "logs" / "guard.jsonl"
DUPLICATE_WINDOW = timedelta(minutes=5)
# Opening orders need these to match origin/main, which only the owner merges (SR-03).
GUARDED_PATHS = ("src/riskgate", "trading-desk/limits.toml", ".claude/settings.json")


def guard_matches_main() -> bool:
    """True if the guard code, limits and settings in the working tree equal origin/main.

    Runs git with a fixed argument list and no shell.
    """
    git = shutil.which("git")
    if git is None:
        return False
    result = subprocess.run(  # noqa: S603  # nosec B603
        [git, "-C", str(REPO), "diff", "--quiet", "origin/main", "--", *GUARDED_PATHS],
        capture_output=True,
        timeout=10,
        check=False,
    )
    return result.returncode == 0


def _records() -> list[dict[str, Any]]:
    if not LOG.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in LOG.read_text().splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def redact(value: Any) -> Any:
    """Mask account identifiers before anything is written to disk (CLAUDE.md rule 2)."""
    if isinstance(value, dict):
        return {k: "***" if "account" in str(k).lower() else redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def opens_today(records: list[dict[str, Any]], now: datetime) -> int:
    """Opening orders the guard allowed today (ET). Counts attempts, not fills: conservative."""
    today = now.astimezone(ET).date().isoformat()
    return sum(1 for r in records if r.get("allow") and r.get("kind") == "open" and r.get("date_et") == today)


def is_duplicate(records: list[dict[str, Any]], tool: str, tool_input: Any, now: datetime) -> bool:
    """True if the same order (same tool, same input) was allowed within DUPLICATE_WINDOW (GR-13)."""
    for r in records:
        if not (r.get("allow") and r.get("tool") == tool and r.get("input") == redact(tool_input)):
            continue
        try:
            when = datetime.fromisoformat(str(r.get("ts")))
        except ValueError:
            continue
        if now - when < DUPLICATE_WINDOW:
            return True
    return False


def main() -> int:
    tool_name = ""
    try:
        event = json.load(sys.stdin)
        tool_name = str(event.get("tool_name", ""))
        tool_input = event.get("tool_input") or {}
        now = datetime.now(UTC)
        records = _records()
        ctx = Context(
            limits=load_limits(DESK / "limits.toml"),
            now=now,
            opens_today=opens_today(records, now),
            halted=(DESK / "KILL").exists(),
            duplicate=is_duplicate(records, tool_name, tool_input, now),
            guard_verified=guard_matches_main(),
        )
        d = decide(tool_name, tool_input, ctx)
        if d.kind != "other":
            LOG.parent.mkdir(parents=True, exist_ok=True)
            with LOG.open("a") as f:
                f.write(
                    json.dumps(
                        {
                            "ts": now.isoformat(),
                            "date_et": now.astimezone(ET).date().isoformat(),
                            "tool": tool_name,
                            "input": redact(tool_input),
                            "allow": d.allow,
                            "kind": d.kind,
                            "reasons": d.reasons,
                        },
                        default=str,
                    )
                    + "\n"
                )
        if d.allow:
            return 0
        print("MoneyTree guard blocked this call: " + "; ".join(d.reasons), file=sys.stderr)
        return 2
    except Exception as exc:  # fail closed for anything touching Robinhood
        if "robinhood" in tool_name.lower() or not tool_name:
            print(f"MoneyTree guard error, blocking for safety: {exc!r}", file=sys.stderr)
            return 2
        return 0


if __name__ == "__main__":
    sys.exit(main())
